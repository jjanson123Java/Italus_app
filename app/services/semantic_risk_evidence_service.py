"""Entity-aware exact-passage discovery for semantic rules.

Candidate discovery is review assistance only; it never decides PASS or FAIL.
"""
from __future__ import annotations

import re
from typing import Any

_DURATION = re.compile(r"\b(?:(?:one|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand)[ -]?)+(?:years?|centur(?:y|ies)|decades?)\b|\b\d+\s+(?:years?|centur(?:y|ies)|decades?)\b", re.I)
_GUARDIAN = re.compile(r"\bguardian(?:s|ship)?\b|\bsuccession\s+authorit(?:y|ies)\b", re.I)
_CONNECTION = re.compile(r"\btelepath\w*\b|\bprophe\w*\b|\bremote[ -]vision\b|\bshared (?:knowledge|mind|thoughts?)\b|\blinguistic\w*\b", re.I)
_REF_LABEL = re.compile(r"(?:^|[{@;])\s*label=([^;}]+)", re.I)
_PRONOUN = re.compile(r"\b(?:he|she|they|him|her|them|his|hers|their)\b", re.I)


def _labels(authority: dict[str, Any]) -> list[str]:
    contract = authority.get("chapter_execution_contract")
    contract = contract if isinstance(contract, dict) else {}
    values: list[Any] = []
    for key in ("required_participant_refs", "pov_refs"):
        item = contract.get(key)
        values.extend(item if isinstance(item, list) else [])
    labels: list[str] = []
    for value in values:
        if isinstance(value, dict):
            label = str(value.get("label") or "").strip()
        else:
            match = _REF_LABEL.search(str(value or ""))
            label = match.group(1).strip() if match else ""
        if label and label.casefold() not in {item.casefold() for item in labels}:
            labels.append(label)
    return labels


def _patterns(instruction: str) -> list[tuple[str, re.Pattern[str]]]:
    lowered = instruction.casefold()
    result: list[tuple[str, re.Pattern[str]]] = []
    if re.search(r"\b(?:age|aged|ages|lifespans?|longevity|centuries|century|immortality)\b", lowered):
        result.append(("age_or_lifespan", _DURATION))
    if re.search(r"\b(?:guardian(?:s|ship)?|succession)\b", lowered):
        result.append(("guardian_or_succession", _GUARDIAN))
    if re.search(r"\b(?:telepath\w*|prophe\w*|linguistic\w*|language|remote[ -]vision|shared knowledge)\b", lowered):
        result.append(("connection_interpretation", _CONNECTION))
    if re.search(r"\b(?:alias(?:es)?|(?:later|cover|future) identit(?:y|ies))\b", lowered):
        result.append(("later_identity", re.compile(r"\b(?:alias(?:es)?|under the (?:assumed )?name|assumed the identity|known later as)\b", re.I)))
    if re.search(r"\b(?:later|future|later-book) interventions?\b", lowered):
        result.append(("later_intervention", re.compile(r"\b(?:would later|years later|in (?:his|her|their) later years)\b[^.!?]*\binterven(?:e|ed|tion)\b", re.I)))
    if re.search(r"\b(?:final(?:-series)? fate|final death)\b", lowered):
        result.append(("final_fate", re.compile(r"\b(?:final death|ultimate fate|would (?:eventually )?die)\b", re.I)))
    # A planner can forbid an explicit assertion in any genre. Treat the
    # exact configured proposition as a candidate for semantic evaluation.
    literal = re.fullmatch(r"\s*(?:do not|never)\s+(?:reveal|disclose|state|say|show)\s+that\s+([^.!?]+)[.!?]?\s*",
                           instruction, re.I)
    if literal:
        words = literal.group(1).strip().split()
        if len(words) >= 3:
            pattern = r"(?<!\w)" + r"\s+".join(re.escape(w) for w in words) + r"(?!\w)"
            result.append(("configured_assertion", re.compile(pattern, re.I)))
    return result


def rule_risk_evidence(rule: dict[str, Any], candidate_text: str, *, semantic_authority: dict[str, Any] | None = None, limit: int = 12) -> list[dict[str, Any]]:
    instruction = str(rule.get("instruction") or rule.get("message") or "")
    if re.search(r"\bstory[ -]controls?\b", instruction, re.I) or rule.get("rule_type") == "STORY_CONTROL_COMPLIANCE":
        for control in (semantic_authority or {}).get("story_controls") or []:
            if not isinstance(control, dict):
                continue
            subject = str((control.get("subject_ref") or {}).get("label") or "").strip()
            control_id = str(control.get("control_id") or "")
            linked = control_id and control_id in str(rule.get("rule_id") or "")
            if linked or (subject and re.search(r"(?<!\w)" + re.escape(subject) + r"(?!\w)", instruction, re.I)):
                instruction += " " + " ".join(str(label) for label in control.get("forbidden_assertions") or [])
    patterns = _patterns(instruction)
    if not patterns:
        return []
    labels = _labels(semantic_authority if isinstance(semantic_authority, dict) else {})
    lowered = instruction.casefold()
    targets = [label for label in labels if re.search(r"(?<!\w)" + re.escape(label.casefold()) + r"(?!\w)", lowered)]
    target_keys = {target.casefold() for target in targets}
    previous_entities: list[str] = []
    evidence: list[dict[str, Any]] = []
    for sentence in re.finditer(r"[^.!?\n]+(?:[.!?]+|$)", str(candidate_text or "")):
        raw = sentence.group(0)
        left = len(raw) - len(raw.lstrip())
        excerpt = raw.strip()
        if not excerpt:
            continue
        start = sentence.start() + left
        explicit = [label for label in labels if re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", excerpt, re.I)]
        resolved = explicit or (previous_entities if _PRONOUN.search(excerpt) else [])
        if explicit:
            previous_entities = explicit
        matched = [(category, pattern.search(excerpt)) for category, pattern in patterns]
        matched = [(category, match) for category, match in matched if match]
        if not matched:
            continue
        if targets and resolved and not any(entity.casefold() in target_keys for entity in resolved):
            continue
        category, match = matched[0]
        entity = next((item for item in resolved if item.casefold() in target_keys), targets[0] if len(targets) == 1 else "Unresolved subject")
        evidence.append({
            "evidence_type": "entity_aware_candidate_risk", "rule_id": str(rule.get("rule_id") or ""),
            "entity": entity, "risk_category": category, "matched_text": match.group(0),
            "excerpt": excerpt, "start_offset": start, "end_offset": start + len(excerpt),
            "context_start_offset": start, "context_end_offset": start + len(excerpt),
        })
        if len(evidence) >= max(1, int(limit)):
            break
    return evidence


def author_summary(rule: dict[str, Any], evidence: list[dict[str, Any]]) -> str:
    first = evidence[0] if evidence else {}
    subject = str(first.get("entity") or "This subject")
    category = first.get("risk_category")
    descriptions = {
        "age_or_lifespan": "restricted age or lifespan",
        "guardian_or_succession": "restricted title or succession role",
        "connection_interpretation": "restricted interpretation of the connection",
        "later_identity": "later identity or alias",
        "later_intervention": "later intervention",
        "final_fate": "final fate",
    }
    if category in descriptions:
        return f"Review the highlighted passage for {subject}'s {descriptions[category]}."
    return "Review the highlighted passage against the configured reveal restriction."
