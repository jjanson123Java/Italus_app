"""Entity-aware exact-passage discovery for semantic rules.

Candidate discovery is review assistance only; it never decides PASS or FAIL.
"""
from __future__ import annotations

import re
from typing import Any

from app.services import semantic_rule_pipeline_service

_DURATION = re.compile(r"\b(?:(?:one|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand)[ -]?)+(?:years?|centur(?:y|ies)|decades?)\b|\b\d+\s+(?:years?|centur(?:y|ies)|decades?)\b", re.I)
_GUARDIAN = re.compile(r"\bguardian(?:s|ship)?\b|\bsuccession\s+authorit(?:y|ies)\b", re.I)
_CONNECTION = re.compile(r"\btelepath\w*\b|\bprophe\w*\b|\bremote[ -]vision\b|\bshared (?:knowledge|mind|thoughts?)\b|\blinguistic\w*\b", re.I)
_SPEECH_VERB = re.compile(
    r"\b(?:said|asked|answered|replied|whispered|murmured|called|shouted|"
    r"spoke|told|remarked|added|insisted|explained)\b",
    re.I,
)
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
    if re.search(r"\b(?:no\s+speech|never\s+speaks?|cannot\s+speak|non-linguistic|no\s+language)\b", lowered):
        result.append(("prohibited_speech", _SPEECH_VERB))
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
    # POV has its own subject/access audit. Generic restriction vocabulary
    # (for example "follow/follows") is not viewpoint evidence and must never
    # be allowed to downgrade a grounded POV result.
    if str(rule.get("rule_type") or "").strip().upper() == "POV_CONTRACT":
        return []
    instruction = str(rule.get("instruction") or rule.get("message") or "")
    control_subjects: list[str] = []
    if re.search(r"\bstory[ -]controls?\b", instruction, re.I) or rule.get("rule_type") == "STORY_CONTROL_COMPLIANCE":
        for control in (semantic_authority or {}).get("story_controls") or []:
            if not isinstance(control, dict):
                continue
            subject = str((control.get("subject_ref") or {}).get("label") or "").strip()
            control_id = str(control.get("control_id") or "")
            linked = control_id and control_id in str(rule.get("rule_id") or "")
            if linked or (subject and re.search(r"(?<!\w)" + re.escape(subject) + r"(?!\w)", instruction, re.I)):
                instruction += " " + " ".join(str(label) for label in control.get("forbidden_assertions") or [])
                if subject and subject.casefold() not in {value.casefold() for value in control_subjects}:
                    control_subjects.append(subject)
    patterns = _patterns(instruction)
    labels = _labels(semantic_authority if isinstance(semantic_authority, dict) else {})
    entity_presentations: list[list[str]] = []
    for entity in (rule.get("grounding_contract") or {}).get("closed_entity_map") or []:
        if not isinstance(entity, dict):
            continue
        presentations: list[str] = []
        for value in [entity.get("label"), *(entity.get("aliases") or []), *(entity.get("authorized_presentations") or [])]:
            label = str(value or "").strip()
            if label and label.casefold() not in {item.casefold() for item in presentations}:
                presentations.append(label)
            if label and label.casefold() not in {item.casefold() for item in labels}:
                labels.append(label)
        if presentations:
            entity_presentations.append(presentations)
    lowered = instruction.casefold()
    targets = control_subjects or [
        label for label in labels
        if re.search(r"(?<!\w)" + re.escape(label.casefold()) + r"(?!\w)", lowered)
    ]
    if not control_subjects:
        for presentations in entity_presentations:
            if any(
                re.search(r"(?<!\w)" + re.escape(value.casefold()) + r"(?!\w)", lowered)
                for value in presentations
            ):
                for value in presentations:
                    if value.casefold() not in {item.casefold() for item in targets}:
                        targets.append(value)
    target_keys = {target.casefold() for target in targets}
    previous_entities: list[str] = []
    evidence: list[dict[str, Any]] = []
    for sentence in re.finditer(
        r"\S(?:.*?)(?:[.!?](?=\s|$)|$)",
        str(candidate_text or ""),
        re.DOTALL,
    ):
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
        matched = [
            (category, match)
            for category, match in matched
            if category != "prohibited_speech"
            or not targets
            or any(
                re.search(
                    r"(?<!\w)" + re.escape(target) +
                    r"(?!\w)(?:\s+\w+){0,2}\s+" + _SPEECH_VERB.pattern,
                    excerpt,
                    re.I,
                )
                or re.search(
                    _SPEECH_VERB.pattern + r"\s+(?<!\w)" + re.escape(target) + r"(?!\w)",
                    excerpt,
                    re.I,
                )
                for target in targets
            )
        ]
        generic_risk = semantic_rule_pipeline_service.negative_rule_edit_has_candidate_risk(
            rule,
            excerpt,
        )
        structural_candidate = bool(
            (
                re.search(r"\b(?:repeat|replay|re-narrat|restate|reintroduc)\w*\b", instruction, re.I)
                and re.search(r"\b(?:recount\w*|re-enact\w*|replay\w*|repeat\w*|restat\w*|retold|retell\w*)\b", excerpt, re.I)
            )
            or (
                re.search(r"\b(?:remain(?:s)?|stays?)\b[^.!?]*\b(?:stable|fixed|stationary)\b|\bno\s+(?:second|further|additional)?\s*movement\b", instruction, re.I)
                and re.search(r"\b(?:displac\w*|mov(?:e|ed|es|ing)|relocat\w*|shift(?:ed|s|ing)?)\b", excerpt, re.I)
            )
            or (
                re.search(r"\b(?:non-linguistic|no\s+(?:speech|telepathy|prophecy)|must not speak|never speaks?)\b", instruction, re.I)
                and (
                    (
                        not targets
                        and re.search(
                            r"\b(?:prophes\w*|said|says|speak\w*|spoke|telepath\w*|voice|whisper\w*)\b|\b(?:into|inside)\s+\w+(?:'s)?\s+mind\b",
                            excerpt,
                            re.I,
                        )
                    )
                    or any(
                        re.search(
                            r"(?<!\w)" + re.escape(target)
                            + r"(?!\w)(?:\s+\w+){0,2}\s+(?:prophes\w*|said|says|speak\w*|spoke|telepath\w*|whisper\w*)\b",
                            excerpt,
                            re.I,
                        )
                        or re.search(
                            r"\b(?:prophes\w*|said|says|speak\w*|spoke|telepath\w*|whisper\w*)\s+(?<!\w)"
                            + re.escape(target) + r"(?!\w)",
                            excerpt,
                            re.I,
                        )
                        or re.search(
                            r"(?<!\w)" + re.escape(target)
                            + r"(?!\w)[^.!?]{0,80}\b(?:into|inside)\s+\w+(?:'s)?\s+mind\b",
                            excerpt,
                            re.I,
                        )
                        for target in targets
                    )
                )
            )
            or (
                re.search(r"\b(?:does not|do not|must not|cannot|can not)\s+(?:know|understand|learn)\b[^.!?]*\bwhy\b", instruction, re.I)
                and re.search(r"\b(?:knew|knows?|learned|understood|understands?)\b[^.!?]{0,80}\bwhy\b", excerpt, re.I)
            )
            or (
                re.search(r"\b(?:do not|must not|never)\s+show\b[^.!?]*\b(?:reaction|response)\b", instruction, re.I)
                and re.search(r"\b(?:burn\w*|convuls\w*|flare\w*|jerk\w*|react\w*|spasm\w*|tingl\w*|twitch\w*)\b", excerpt, re.I)
            )
            or (
                re.search(r"\b(?:do not|must not|never)\s+bring\b[^.!?]*\bonstage\b", instruction, re.I)
                and re.search(r"\b(?:appear\w*|arriv\w*|came|enter\w*|follow\w*|return\w*|said|spoke|stood|walk\w*|watch\w*)\b", excerpt, re.I)
            )
        )
        if (
            not matched
            and re.search(r"\b(?:non-linguistic|no\s+(?:speech|telepathy|prophecy)|must not speak|never speaks?)\b", instruction, re.I)
            and not structural_candidate
        ):
            # Shared vocabulary is not enough for an entity-bound communication
            # prohibition.  A different speaker may appear in the same sentence
            # as the governed subject without making that subject speak.
            generic_risk = False
        if not matched and (generic_risk or structural_candidate):
            matched = [("configured_restriction", None)]
        if not matched:
            continue
        if targets and resolved and not any(entity.casefold() in target_keys for entity in resolved):
            continue
        category, match = matched[0]
        entity = next((item for item in resolved if item.casefold() in target_keys), targets[0] if len(targets) == 1 else "Unresolved subject")
        normalized_instruction = re.sub(r"[-_/`'’]+", " ", instruction.casefold())
        normalized_excerpt = re.sub(r"[-_/`'’]+", " ", excerpt.casefold())
        content_terms = {
            token
            for token in re.findall(r"[a-z][a-z]{2,}", normalized_instruction)
            if token not in semantic_rule_pipeline_service._SEMANTIC_STOPWORDS
            and token not in {
                "avoid", "bring", "call", "confirm", "keep", "never", "preserve",
                "repeat", "reveal", "show", "state", "treat",
            }
        }
        excerpt_terms = set(re.findall(r"[a-z][a-z]{2,}", normalized_excerpt))
        normalized_content_terms = set(content_terms)
        normalized_excerpt_terms = set(excerpt_terms)
        for source, destination in (
            (content_terms, normalized_content_terms),
            (excerpt_terms, normalized_excerpt_terms),
        ):
            for token in source:
                if len(token) > 4 and token.endswith("ies"):
                    destination.add(token[:-3] + "y")
                if len(token) > 4 and token.endswith("es"):
                    destination.add(token[:-2])
                if len(token) > 3 and token.endswith("s"):
                    destination.add(token[:-1])
        shared_terms = normalized_content_terms & normalized_excerpt_terms
        subject_present = not targets or any(
            re.search(r"(?<!\w)" + re.escape(target) + r"(?!\w)", excerpt, re.I)
            for target in targets
        ) or any(
            entity.casefold() in target_keys
            for entity in resolved
        )
        deterministic_violation = False
        if re.search(r"\b(?:repeat|replay|re-narrat|restate|reintroduc)\w*\b", instruction, re.I):
            deterministic_violation = bool(
                re.search(r"\b(?:again|recount\w*|re-enact\w*|replay\w*|repeat\w*|restat\w*|retold|retell\w*)\b", excerpt, re.I)
                and len(shared_terms) >= 1
            )
        elif re.search(r"\b(?:remain(?:s)?|stays?)\b[^.!?]*\b(?:stable|fixed|stationary)\b|\bno\s+(?:second|further|additional)?\s*movement\b", instruction, re.I):
            deterministic_violation = bool(
                subject_present
                and re.search(r"\b(?:displac\w*|mov(?:e|ed|es|ing)|relocat\w*|shift(?:ed|s|ing)?)\b", excerpt, re.I)
            )
        elif re.search(r"\b(?:non-linguistic|no\s+(?:speech|telepathy|prophecy)|must not speak|never speaks?)\b", instruction, re.I):
            deterministic_violation = bool(
                subject_present
                and (
                    (
                        not targets
                        and re.search(
                            r"\b(?:prophes\w*|said|says|speak\w*|spoke|telepath\w*|voice|whisper\w*)\b|\b(?:into|inside)\s+\w+(?:'s)?\s+mind\b",
                            excerpt,
                            re.I,
                        )
                    )
                    or any(
                        re.search(
                            r"(?<!\w)" + re.escape(target)
                            + r"(?!\w)(?:\s+\w+){0,2}\s+(?:prophes\w*|said|says|speak\w*|spoke|telepath\w*|whisper\w*)\b",
                            excerpt,
                            re.I,
                        )
                        or re.search(
                            r"\b(?:prophes\w*|said|says|speak\w*|spoke|telepath\w*|whisper\w*)\s+(?<!\w)"
                            + re.escape(target) + r"(?!\w)",
                            excerpt,
                            re.I,
                        )
                        or re.search(
                            r"(?<!\w)" + re.escape(target)
                            + r"(?!\w)[^.!?]{0,80}\b(?:into|inside)\s+\w+(?:'s)?\s+mind\b",
                            excerpt,
                            re.I,
                        )
                        for target in targets
                    )
                )
            )
        elif re.search(r"\b(?:does not|do not|must not|cannot|can not)\s+(?:know|understand|learn)\b[^.!?]*\bwhy\b", instruction, re.I):
            deterministic_violation = bool(
                subject_present
                and re.search(r"\b(?:knew|knows?|learned|understood|understands?)\b[^.!?]{0,80}\bwhy\b", excerpt, re.I)
            )
        elif re.search(r"\b(?:do not|must not|never)\s+show\b[^.!?]*\b(?:reaction|response)\b", instruction, re.I):
            deterministic_violation = bool(
                subject_present
                and len(shared_terms) >= 1
                and re.search(r"\b(?:burn\w*|convuls\w*|flare\w*|jerk\w*|react\w*|spasm\w*|tingl\w*|twitch\w*)\b", excerpt, re.I)
            )
        elif re.search(r"\b(?:do not|must not|never)\s+bring\b[^.!?]*\bonstage\b", instruction, re.I):
            deterministic_violation = bool(
                subject_present
                and re.search(r"\b(?:appear\w*|arriv\w*|came|enter\w*|follow\w*|return\w*|said|spoke|stood|walk\w*|watch\w*)\b", excerpt, re.I)
            )
        if deterministic_violation and re.search(
            r"\b(?:did\s+not|does\s+not|do\s+not|never|no\s+longer|without)\b",
            excerpt,
            re.I,
        ):
            deterministic_violation = False
        evidence.append({
            "evidence_type": "entity_aware_candidate_risk", "rule_id": str(rule.get("rule_id") or ""),
            "entity": entity, "risk_category": category,
            "matched_text": match.group(0) if match is not None else " ".join(sorted(shared_terms)),
            "deterministic_violation": deterministic_violation,
            "excerpt": excerpt, "start_offset": start, "end_offset": start + len(excerpt),
            "context_start_offset": start, "context_end_offset": start + len(excerpt),
        })
    evidence.sort(
        key=lambda item: (
            0 if item.get("deterministic_violation") is True else 1,
            int(item.get("start_offset") or 0),
        )
    )
    return evidence[:max(1, int(limit))]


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
        "prohibited_speech": "prohibited speech or linguistic communication",
    }
    if category in descriptions:
        return f"Review the highlighted passage for {subject}'s {descriptions[category]}."
    return "Review the highlighted passage against the configured reveal restriction."
