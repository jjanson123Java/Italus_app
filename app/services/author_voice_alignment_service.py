"""Nonblocking editorial insights derived from accepted Author Voice evidence."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from app.services import author_voice_projection_service, author_voice_signature_service


AUTHOR_VOICE_INSIGHT_SCHEMA_VERSION = "author_voice_editorial_insight_v1"


def build_editorial_insight(
    *,
    project_id: str,
    book_number: int,
    chapter_number: int,
    text: str | None = None,
    projection: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Describe accepted and provisional voice evidence without producing a verdict."""
    active_projection = projection or author_voice_projection_service.build_author_voice_projection(
        project_id=project_id,
        book_number=book_number,
        chapter_number=chapter_number,
    )
    tendency = dict(active_projection.get("current_book_tendency") or {})
    baseline = dict(active_projection.get("project_book_baseline") or {})
    chapter_count = int(tendency.get("chapter_count") or 0)
    reference = dict((baseline.get("metrics") if baseline else tendency.get("metrics")) or {})
    confidence = _evidence_confidence(chapter_count, bool(baseline))
    accepted = {
        "chapter_count": chapter_count,
        "through_chapter": int(tendency.get("through_chapter") or 0),
        "creative_tendencies": _creative_tendencies(reference),
        "message": _accepted_message(chapter_count, confidence["label"]),
    }
    provisional = None
    current_metrics: dict[str, Any] = {}
    if text is not None and str(text).strip():
        current_metrics = author_voice_signature_service.derive_signature_metrics(str(text))
        provisional = {
            "chapter_number": int(chapter_number),
            "included_in_accepted_voice": False,
            "creative_observations": _provisional_observations(reference, current_metrics),
            "message": (
                f"Chapter {int(chapter_number)} is a provisional draft. These are optional creative "
                "observations, not validation problems. This chapter will not affect the accepted "
                "voice until it enters Approved Continuity."
            ),
        }
    return {
        "schema_version": AUTHOR_VOICE_INSIGHT_SCHEMA_VERSION,
        "project_id": str(project_id),
        "book_number": int(book_number),
        "evidence_confidence": confidence,
        "accepted_voice": accepted,
        "provisional_draft": provisional,
        "technical_details": {
            "raw_prose_stored": False,
            "projection_sha256": str(active_projection.get("projection_sha256") or ""),
            "accepted_metrics": deepcopy(reference),
            "provisional_metrics": deepcopy(current_metrics),
        },
    }


def _evidence_confidence(chapter_count: int, completed_baseline: bool) -> dict[str, Any]:
    if completed_baseline:
        return {
            "code": "ESTABLISHED",
            "label": "Established evidence",
            "consistency_judgment": True,
            "message": "A completed book supplies the project baseline; later books may still adapt to genre and story needs.",
        }
    if chapter_count <= 0:
        return {
            "code": "NOT_ESTABLISHED",
            "label": "Voice not established",
            "consistency_judgment": False,
            "message": "No chapter from this book has entered Approved Continuity yet.",
        }
    if chapter_count <= 2:
        return {
            "code": "EARLY",
            "label": "Early evidence",
            "consistency_judgment": False,
            "message": "There is not enough accepted material for a reliable consistency judgment.",
        }
    return {
        "code": "EMERGING",
        "label": "Emerging evidence",
        "consistency_judgment": True,
        "message": "Several accepted chapters now reveal recurring creative tendencies; these remain guidance, not rules.",
    }


def _accepted_message(chapter_count: int, confidence_label: str) -> str:
    if chapter_count <= 0:
        return "Accepted voice will appear after this book has an Approved Continuity chapter."
    noun = "chapter" if chapter_count == 1 else "chapters"
    return f"{confidence_label} from {chapter_count} accepted {noun}. The finished prose you approve defines the book's voice."


def _creative_tendencies(metrics: dict[str, Any]) -> list[dict[str, str]]:
    if not metrics:
        return []
    average = float(metrics.get("average_sentence_words") or 0)
    variation = float(metrics.get("sentence_length_variation") or 0)
    paragraph = float(metrics.get("average_paragraph_words") or 0)
    quotes = float(metrics.get("quote_marks_per_1000_words") or 0)
    punctuation = sum(float(metrics.get(key) or 0) for key in (
        "em_dash_per_1000_words", "semicolon_per_1000_words", "colon_per_1000_words"
    ))
    return [
        {
            "label": "Sentence rhythm",
            "description": (
                ("Longer, flowing sentences" if average > 22 else "Balanced, medium-length sentences" if average > 12 else "Concise, direct sentences")
                + (" with pronounced rhythmic variation." if variation >= .55 else " with moderate rhythmic variation." if variation > .25 else " with a relatively steady cadence.")
            ),
        },
        {
            "label": "Paragraph movement",
            "description": "Extended narrative paragraphs." if paragraph >= 100 else "Compact paragraphs and frequent visual turns." if paragraph <= 45 else "Moderate paragraphs with clear thought boundaries.",
        },
        {
            "label": "Dialogue balance",
            "description": "Dialogue-forward presentation." if quotes >= 70 else "A blend of dialogue and narration." if quotes >= 25 else "Narration-led presentation with selective dialogue.",
        },
        {
            "label": "Punctuation texture",
            "description": "Layered punctuation supports complex phrasing." if punctuation >= 8 else "Restrained punctuation keeps the prose visually clean.",
        },
    ]


def _provisional_observations(reference: dict[str, Any], current: dict[str, Any]) -> list[str]:
    if not reference:
        return ["This draft is available for observation, but the book has no accepted chapter to compare it with yet."]
    observations: list[str] = []
    expected_sentence = float(reference.get("average_sentence_words") or 0)
    current_sentence = float(current.get("average_sentence_words") or 0)
    if expected_sentence and current_sentence >= expected_sentence * 1.2:
        observations.append("The draft uses a slower, more extended sentence rhythm than the accepted chapters.")
    elif expected_sentence and current_sentence <= expected_sentence * .8:
        observations.append("The draft uses a quicker, more compact sentence rhythm than the accepted chapters.")
    else:
        observations.append("The draft's sentence rhythm is broadly similar to the accepted chapters.")
    expected_paragraph = float(reference.get("average_paragraph_words") or 0)
    current_paragraph = float(current.get("average_paragraph_words") or 0)
    if expected_paragraph and current_paragraph >= expected_paragraph * 1.35:
        observations.append("The draft sustains longer narrative blocks before visual breaks.")
    elif expected_paragraph and current_paragraph <= expected_paragraph * .65:
        observations.append("The draft introduces more frequent paragraph breaks.")
    expected_quotes = float(reference.get("quote_marks_per_1000_words") or 0)
    current_quotes = float(current.get("quote_marks_per_1000_words") or 0)
    if abs(current_quotes - expected_quotes) >= 20:
        observations.append("The dialogue-to-narration balance differs noticeably from the accepted chapters.")
    return observations
