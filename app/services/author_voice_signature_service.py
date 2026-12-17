"""Deterministic compact Author Voice signatures from Approved Continuity."""

from __future__ import annotations

import hashlib
import json
import math
import re
from typing import Any


AUTHOR_VOICE_SIGNATURE_SCHEMA_VERSION = "author_voice_chapter_signature_v2"
_WORD_RE = re.compile(r"\b[\w\u2019'-]+\b", re.UNICODE)
_SENTENCE_RE = re.compile(r"[^.!?]+(?:[.!?]+|$)", re.UNICODE)


class AuthorVoiceSignatureError(RuntimeError):
    pass


def extract_signature(
    *,
    project_id: str,
    generation_id: str,
    continuity_commit: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(continuity_commit, dict):
        raise AuthorVoiceSignatureError("continuity_commit must be an object")
    project = str(project_id or "").strip()
    generation = str(generation_id or "").strip()
    if str(continuity_commit.get("project_id") or "") != project:
        raise AuthorVoiceSignatureError("continuity commit project mismatch")
    if str(continuity_commit.get("generation_id") or "") != generation:
        raise AuthorVoiceSignatureError("continuity commit generation mismatch")
    text = str(continuity_commit.get("accepted_content") or "")
    expected_sha = str(continuity_commit.get("accepted_content_sha256") or "").lower()
    actual_sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if not text or actual_sha != expected_sha:
        raise AuthorVoiceSignatureError("continuity accepted prose hash mismatch")
    book_number = int(continuity_commit.get("book_number") or 0)
    chapter_number = int(continuity_commit.get("chapter_number") or 0)
    if book_number < 1 or chapter_number < 1:
        raise AuthorVoiceSignatureError("continuity chapter position is invalid")

    metrics = _derive_metrics(text)
    core = {
        "schema_version": AUTHOR_VOICE_SIGNATURE_SCHEMA_VERSION,
        "project_id": project,
        "generation_id": generation,
        "book_number": book_number,
        "chapter_number": chapter_number,
        "approved_continuity_commit_id": str(continuity_commit.get("commit_id") or ""),
        "accepted_version_id": str(continuity_commit.get("accepted_version_id") or ""),
        "accepted_content_sha256": expected_sha,
        "metrics": metrics,
        "guidance": _guidance(metrics),
        "raw_prose_included": False,
    }
    core["signature_sha256"] = _sha256_json(core)
    return core


def derive_signature_metrics(text: str) -> dict[str, Any]:
    """Public deterministic metric boundary; never persists the supplied prose."""
    return _derive_metrics(str(text or ""))


def _derive_metrics(text: str) -> dict[str, Any]:
    words = _WORD_RE.findall(text)
    lower_words = [word.casefold() for word in words]
    sentence_lengths = [
        len(_WORD_RE.findall(match.group(0)))
        for match in _SENTENCE_RE.finditer(text)
        if _WORD_RE.findall(match.group(0))
    ]
    paragraph_lengths = [
        len(_WORD_RE.findall(block))
        for block in re.split(r"\n\s*\n", text)
        if block.strip()
    ]
    count = len(words)
    quote_chars = text.count('"') + text.count("\u201c") + text.count("\u201d")
    return {
        "word_count": count,
        "sentence_count": len(sentence_lengths),
        "paragraph_count": len(paragraph_lengths),
        "average_sentence_words": _mean(sentence_lengths),
        "sentence_length_variation": _cv(sentence_lengths),
        "average_paragraph_words": _mean(paragraph_lengths),
        "lexical_diversity": round(len(set(lower_words)) / count, 4) if count else 0.0,
        "quote_marks_per_1000_words": _per_thousand(quote_chars, count),
        "em_dash_per_1000_words": _per_thousand(text.count("\u2014"), count),
        "semicolon_per_1000_words": _per_thousand(text.count(";"), count),
        "colon_per_1000_words": _per_thousand(text.count(":"), count),
        "question_per_1000_words": _per_thousand(text.count("?"), count),
        "exclamation_per_1000_words": _per_thousand(text.count("!"), count),
    }


def _guidance(metrics: dict[str, Any]) -> list[str]:
    average = float(metrics["average_sentence_words"])
    rhythm = (
        "Favor concise sentences and direct rhythmic movement."
        if average <= 12
        else "Favor medium-length sentences with a balanced narrative rhythm."
        if average <= 22
        else "Favor longer, flowing sentences while preserving clarity."
    )
    variation = float(metrics["sentence_length_variation"])
    variation_text = (
        "Mix noticeably short and long sentences to preserve rhythmic variation."
        if variation >= 0.55
        else "Keep sentence rhythm relatively steady rather than highly jagged."
        if variation <= 0.25
        else "Use moderate sentence-length variation."
    )
    paragraph = float(metrics["average_paragraph_words"])
    paragraph_text = (
        "Prefer compact paragraphs and frequent visual breaks."
        if paragraph <= 45
        else "Allow extended paragraphs when the narrative thought remains coherent."
        if paragraph >= 100
        else "Use moderate paragraph length with clear thought boundaries."
    )
    return [rhythm, variation_text, paragraph_text]


def _mean(values: list[int]) -> float:
    return round(sum(values) / len(values), 2) if values else 0.0


def _cv(values: list[int]) -> float:
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    if mean <= 0:
        return 0.0
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    return round(math.sqrt(variance) / mean, 4)


def _per_thousand(count: int, words: int) -> float:
    return round(count * 1000.0 / words, 3) if words else 0.0


def _sha256_json(value: Any) -> str:
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
