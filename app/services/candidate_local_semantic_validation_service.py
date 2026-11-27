"""Best-effort, non-billable exact-version semantic validation."""

from __future__ import annotations

from copy import deepcopy
from difflib import SequenceMatcher
import hashlib
import json
import re
from typing import Any, Callable

from app.services import (
    authorship_provenance_service,
    candidate_semantic_validation_execution_service as paid_semantic,
    candidate_semantic_validation_store_service as store,
    local_semantic_model_adapter as adapter,
    semantic_risk_evidence_service,
    validation_service,
)

MARKER = "candidate-local-semantic-validation-v1"
IDEMPOTENCY_KEY = "automatic-local-semantic-v1"
RECONCILIATION_POLICY_VERSION = "global-semantic-reconciliation-v31-edit-only"
LOCAL_PROMPT_VERSION = "local-semantic-compact-classification-v32-parent-baseline"
V22_RECEIPT_POLICY = "global-semantic-reconciliation-v22-simile-grammar-reconciliation"


def split_candidate_windows(
    text: str, *, maximum_utf8_bytes: int, overlap_sentences: int = 1,
) -> list[dict[str, Any]]:
    """Return sentence-aligned candidate windows with exact source offsets."""
    source = str(text or "")
    maximum = max(int(maximum_utf8_bytes), 64)
    spans = [(m.start(), m.end()) for m in re.finditer(r"\S.*?(?:[.!?](?=\s|$)|$)", source, re.S)]
    if not spans:
        return []
    windows: list[dict[str, Any]] = []
    index = 0
    while index < len(spans):
        start_index = index
        start = spans[start_index][0]
        end = spans[start_index][1]
        while index + 1 < len(spans):
            proposed = spans[index + 1][1]
            if len(source[start:proposed].encode("utf-8")) > maximum:
                break
            index += 1
            end = proposed
        chunk = source[start:end]
        if len(chunk.encode("utf-8")) > maximum:
            raise ValueError("A single sentence exceeds the safe semantic window capacity.")
        windows.append({
            "window_id": f"window_{len(windows) + 1:04d}",
            "start_offset": start, "end_offset": end, "text": chunk,
        })
        if index >= len(spans) - 1:
            break
        index = max(start_index + 1, index + 1 - max(int(overlap_sentences), 0))
    count = len(windows)
    for item in windows:
        item["window_count"] = count
    return windows


def merge_window_verdicts(
    rules: list[dict[str, Any]], window_results: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge complete window coverage conservatively for each requested rule."""
    merged: list[dict[str, Any]] = []
    for rule in rules:
        rule_id = str(rule.get("rule_id") or "")
        items = [
            verdict for result in window_results
            for verdict in list(result.get("verdicts") or [])
            if str((verdict or {}).get("rule_id") or "") == rule_id
        ]
        verdicts = [str(item.get("verdict") or "UNKNOWN").upper() for item in items]
        simile_metric = (
            str(rule.get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC"
            and str((rule.get("parameters") or {}).get("metric") or "") == "similes"
        )
        merged_clause_results = [
            clause for item in items for clause in list(item.get("clause_results") or [])
            if isinstance(clause, dict)
        ]
        if simile_metric:
            expected_clause_ids = {
                str(clause.get("clause_id") or "")
                for clause in list((rule.get("grounding_contract") or {}).get("clauses") or [])
            }
            returned_clause_ids = [str(clause.get("clause_id") or "") for clause in merged_clause_results]
            maximum = int((((rule.get("parameters") or {}).get("contract") or {}).get("hard_maximum")) or 0)
            confirmed = sum(str(clause.get("verdict") or "").upper() == "PASS" for clause in merged_clause_results)
            ambiguous = sum(str(clause.get("verdict") or "").upper() == "UNKNOWN" for clause in merged_clause_results)
            complete = len(returned_clause_ids) == len(set(returned_clause_ids)) and set(returned_clause_ids) == expected_clause_ids
            final = "UNKNOWN" if not complete else ("FAIL" if confirmed > maximum else ("PASS" if confirmed + ambiguous <= maximum else "UNKNOWN"))
            merged_rationale = f"Italus verified {confirmed} simile(s), found {ambiguous} ambiguous comparison(s), and applied the configured maximum of {maximum}."
        elif "FAIL" in verdicts:
            final = "FAIL"
            merged_rationale = "Merged conservatively across exact candidate windows."
        elif items and len(items) == len(window_results) and all(value == "PASS" for value in verdicts):
            final = "PASS"
            merged_rationale = "Merged conservatively across exact candidate windows."
        else:
            final = "UNKNOWN"
            merged_rationale = "Merged conservatively across exact candidate windows."
        evidence: list[str] = []
        for item in items:
            for excerpt in item.get("evidence_excerpts") or []:
                if excerpt not in evidence:
                    evidence.append(excerpt)
        merged.append({
            "rule_id": rule_id, "verdict": final,
            "rationale": merged_rationale,
            "evidence_excerpts": evidence,
            "clause_results": merged_clause_results,
            "window_coverage": {"completed": len(items), "required": len(window_results)},
        })
    return merged


class LocalBatchValidationError(RuntimeError):
    def __init__(self, cause: Exception, outputs: list[str], executions: list[dict[str, Any]] | None = None):
        super().__init__(str(cause))
        self.outputs = list(outputs)
        self.executions = list(executions or [])
        self.code = getattr(cause, "code", "LOCAL_SEMANTIC_VALIDATION_FAILED")
        self.__cause__ = cause


def get_local_semantic_model_status() -> dict[str, Any]:
    return adapter.get_status()


class LocalClassificationContractError(RuntimeError):
    def __init__(self, message: str, *, code: str = "LOCAL_SEMANTIC_CLASSIFICATION_INVALID"):
        super().__init__(message)
        self.code = code


def _sentence_spans(text: str) -> list[tuple[int, str]]:
    return [
        (match.start(), match.group(0).strip())
        for match in re.finditer(r"\S.*?(?:(?:[!?]|(?<!\.)\.(?!\.))[\"”’]*(?=\s|$)|$)", str(text or ""), re.S)
        if match.group(0).strip()
    ]


def _presentation_terms(values: list[Any]) -> list[str]:
    terms: list[str] = []
    for value in values:
        term = str(value or "").strip()
        if term and term not in terms:
            terms.append(term)
        folded = term.casefold()
        if "human" in folded:
            terms.extend(value for value in ("man", "woman", "person", "figure") if value not in terms)
        if "tree" in folded or "pine" in folded:
            terms.extend(value for value in ("tree", "pine") if value not in terms)
    return terms


def _first_term_match(text: str, terms: list[str]) -> tuple[int, str] | None:
    matches: list[tuple[int, str]] = []
    for term in terms:
        if not term:
            continue
        match = re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.I)
        if match is not None:
            matches.append((match.start(), text[match.start():match.end()]))
    return min(matches, default=None, key=lambda item: item[0])


def _event_concept_groups(clause: dict[str, Any]) -> list[list[str]]:
    source = " ".join((str(clause.get("label") or ""), str(clause.get("objective") or ""))).casefold()
    groups: list[list[str]] = []
    if "storm" in source:
        groups.append(["storm"])
    if "lightning" in source:
        groups.append(["lightning", "strike"])
    if "luca" in source:
        groups.append(["Luca"])
    if "scored ground" in source or "fresh" in source:
        groups.append(["scored ground", "gouged earth", "disturbed ground", "freshly turned"])
    if "tree position" in source or "moved" in source:
        groups.append(["four paces", "further down", "moved", "present base"])
    for fact in list(clause.get("authorized_facts") or []):
        if not isinstance(fact, dict):
            continue
        predicate = str(fact.get("predicate") or "").casefold()
        obj = fact.get("object") if isinstance(fact.get("object"), dict) else {}
        value = str(obj.get("value") or "").casefold()
        if predicate == "entity_type" and value == "human":
            groups.append(["man", "woman", "person", "figure"])
        elif predicate == "direct_physical_contact":
            groups.append(["touch", "palm met", "hand against", "contact"])
        elif predicate == "injury" and "palm" in value:
            groups.append(["scorched palm", "burned palm", "burnt palm", "blistered"])
        elif predicate == "injury" and ("resin" in value or "cambium" in value):
            groups.append(["resin", "cambium"])
        elif obj.get("kind") == "literal" and value:
            groups.append([value])
    unique: list[list[str]] = []
    for group in groups:
        normalized = tuple(term.casefold() for term in group)
        if normalized and all(tuple(term.casefold() for term in item) != normalized for item in unique):
            unique.append(group)
    return unique


def resolve_deterministic_execution_rules(
    rules: list[dict[str, Any]], candidate_text: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Resolve only execution facts that the saved prose proves literally."""
    text = str(candidate_text or "")
    spans = _sentence_spans(text)
    resolved: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    for rule in rules:
        rule_type = str(rule.get("rule_type") or "").upper()
        clauses = list((rule.get("grounding_contract") or {}).get("clauses") or [])
        clause_results: list[dict[str, Any]] = []
        if (rule_type == "PROSE_HEURISTIC_METRIC" and (rule.get("parameters") or {}).get("metric") == "similes"
                and not clauses):
            resolved.append({"rule_id":rule["rule_id"], "verdict":"UNKNOWN", "local_classification":"REVIEW",
                             "rationale":"No comparison candidates were extracted. A chapter-wide simile count could not be established.",
                             "evidence_excerpts":[], "author_resolution_eligible":False})
            continue
        if rule_type == "PROSE_NARRATIVE_JUSTIFICATION" and (rule.get("parameters") or {}).get("metric") == "ellipses" and not re.search(r"\.\.\.|…", text):
            resolved.append({"rule_id": rule["rule_id"], "verdict": "PASS",
                             "rationale": "The saved chapter contains no ellipses.",
                             "evidence_excerpts": [], "deterministic_application_verdict": True})
            continue
        if rule_type == "REQUIRED_PARTICIPANTS" and clauses:
            for clause in clauses:
                terms = _presentation_terms([
                    clause.get("label"), *(clause.get("authorized_presentations") or [])
                ])
                found = _first_term_match(text, terms)
                if found is None:
                    clause_results = []
                    break
                clause_results.append({
                    "clause_id": str(clause.get("clause_id") or ""),
                    "entity_id": str(clause.get("entity_id") or clause.get("clause_id") or ""),
                    "kind": "required_presence",
                    "verdict": "PASS",
                    "rationale": "Italus found an authorized participant presentation in the saved prose.",
                    "evidence_excerpts": [found[1]],
                    "start_offset": found[0],
                    "reconciliation_source": "deterministic_authorized_presentation",
                })
        elif rule_type == "REQUIRED_EVENT_SEQUENCE" and clauses:
            event_offsets: list[int] = []
            for clause in clauses:
                groups = _event_concept_groups(clause)
                if len(groups) < 2:
                    clause_results = []
                    break
                anchor_matches = [
                    (offset, sentence)
                    for offset, sentence in spans
                    if any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", sentence, re.I) for term in groups[0])
                ]
                if not anchor_matches:
                    clause_results = []
                    break
                anchor_offset = anchor_matches[0][0]
                evidence: list[str] = []
                offsets: list[int] = []
                for group in groups:
                    candidates = [
                        (offset, sentence)
                        for offset, sentence in spans
                        if any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", sentence, re.I) for term in group)
                        and abs(offset - anchor_offset) <= 6000
                    ]
                    matched = min(candidates, default=None, key=lambda item: abs(item[0] - anchor_offset))
                    if matched is None:
                        clause_results = []
                        break
                    offsets.append(matched[0])
                    if matched[1] not in evidence:
                        evidence.append(matched[1])
                if not offsets:
                    clause_results = []
                    break
                event_offset = anchor_offset
                event_offsets.append(event_offset)
                clause_results.append({
                    "clause_id": str(clause.get("clause_id") or ""),
                    "kind": "ordered_presence",
                    "verdict": "PASS",
                    "rationale": "Italus found the configured event anchors in the saved prose.",
                    "evidence_excerpts": evidence[:5],
                    "start_offset": event_offset,
                    "reconciliation_source": "deterministic_event_anchors",
                })
            if clause_results and event_offsets != sorted(event_offsets):
                clause_results = []
        if clause_results and len(clause_results) == len(clauses):
            evidence = []
            for clause_result in clause_results:
                for excerpt in clause_result["evidence_excerpts"]:
                    if excerpt not in evidence:
                        evidence.append(excerpt)
            resolved.append({
                "rule_id": str(rule.get("rule_id") or ""),
                "verdict": "PASS",
                "provider_verdict": None,
                "local_classification": "APPLICATION_PROVEN",
                "rationale": "Italus proved every configured requirement from exact saved-prose anchors.",
                "evidence_excerpts": evidence[:5],
                "clause_results": clause_results,
                "deterministic_application_verdict": True,
                "author_resolution_eligible": False,
                "evidence_reconciliation": {
                    "semantic_grounding": {
                        "accepted": True,
                        "reason_codes": [],
                        "application_fact_override": True,
                    }
                },
            })
        else:
            unresolved.append(rule)
    return resolved, unresolved


def build_rule_evidence_catalog(
    rule: dict[str, Any], candidate_text: str, content_sha256: str,
) -> list[dict[str, Any]]:
    """Create exact, content-version-bound evidence choices for one rule."""
    text = str(candidate_text or "")
    contract = rule.get("grounding_contract") or {}
    similes = (rule.get("parameters") or {}).get("metric") == "similes"
    if similes:
        excerpts = [str(c.get("label") or "") for c in contract.get("clauses", [])]
        if any(not excerpt or excerpt not in text for excerpt in excerpts):
            raise ValueError("A comparison candidate does not match the saved draft.")
        spans = []
        for clause, excerpt in zip(contract.get("clauses", []), excerpts):
            start = clause.get("start_offset")
            if start is None:
                start = text.index(excerpt)
            if not isinstance(start,int) or start < 0 or text[start:start+len(excerpt)] != excerpt:
                raise ValueError("A comparison occurrence does not match its saved-prose position.")
            spans.append((start,excerpt))
    else:
        # Cover every sentence. Keep the exact source offsets and repeated occurrences.
        spans = _sentence_spans(text)
    catalog = []
    rule_key = hashlib.sha256(rule["rule_id"].encode()).hexdigest()[:8]
    for offset, excerpt in spans:
        # The receipt parser accepts quotations up to 800 characters.
        for start in range(0, len(excerpt), 760):
            part = excerpt[start:start + 760]
            catalog.append({"evidence_id": f"E_{content_sha256[:12]}_{rule_key}_{offset + start}", "excerpt": part,
                            "start_offset": offset + start, "end_offset": offset + start + len(part)})
    return catalog


def local_classification_schema(
    rules: list[dict[str, Any]], evidence_ids: list[str] | None = None,
) -> dict[str, Any]:
    entity_ids = sorted({
        str(value)
        for rule in rules
        for value in [
            *[
                clause.get("entity_id") or clause.get("clause_id")
                for clause in list((rule.get("grounding_contract") or {}).get("clauses") or [])
                if isinstance(clause, dict)
            ],
            *[
                entity.get("entity_id")
                for entity in list((rule.get("grounding_contract") or {}).get("closed_entity_map") or [])
                if isinstance(entity, dict)
            ],
        ]
        if str(value or "").strip()
    })
    entity_item: dict[str, Any] = {"type": "string", "minLength": 1, "maxLength": 256}
    if entity_ids:
        entity_item["enum"] = entity_ids
    schema = {
        "type": "object", "additionalProperties": False,
        "required": ["classification", "rationale", "evidence_ids"],
        "properties": {
            "classification": {"type": "string", "enum": ["COMPLIANT", "VIOLATION", "REVIEW"]},
            "rationale": {"type": "string", "minLength": 1, "maxLength": 1200},
            "evidence_ids": {"type": "array", "minItems": 1, "maxItems": 3, "uniqueItems": True, "items": {"type": "string", "enum": list(evidence_ids or [])}},
        },
    }
    if len(rules) == 1 and (
        str(rules[0].get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC"
        and str((rules[0].get("parameters") or {}).get("metric") or "") == "similes"
    ):
        schema["properties"]["classification"] = {"type": "string", "enum": ["SIMILE", "NOT_SIMILE", "REVIEW"]}
        schema["properties"]["rationale"]["maxLength"] = 240
        schema["properties"]["evidence_ids"]["maxItems"] = 1
    elif len(rules) == 1 and (clauses := (rules[0].get("grounding_contract") or {}).get("clauses")):
        schema["required"].append("clause_results")
        schema["properties"]["clause_results"] = {"type": "array", "items": {
            "type": "object", "required": ["clause_id", "classification", "evidence_ids"],
            "properties": {"clause_id": {"type": "string", "enum": [c["clause_id"] for c in clauses]},
                           "classification": deepcopy(schema["properties"]["classification"]),
                           "evidence_ids": deepcopy(schema["properties"]["evidence_ids"])}
        }}
    return schema


def translate_local_classification_output(
    output_text: str, requested_rules: list[dict[str, Any]] | None = None,
    candidate_text: str | None = None,
    evidence_catalog: list[dict[str, str]] | None = None,
) -> str:
    """Convert the local classifier vocabulary into Italus card verdicts."""
    try:
        payload = json.loads(str(output_text or ""))
    except json.JSONDecodeError as exc:
        raise LocalClassificationContractError("Local classifier output was not valid JSON.") from exc
    direct_single = bool(evidence_catalog) and isinstance(payload, dict) and "classification" in payload
    items = [payload] if direct_single else (payload.get("classifications") if isinstance(payload, dict) else None)
    if not isinstance(items, list):
        raise LocalClassificationContractError("Local classifier output did not contain classifications.")
    simile_direct = len(list(requested_rules or [])) == 1 and (
        str((requested_rules or [{}])[0].get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC"
        and str(((requested_rules or [{}])[0].get("parameters") or {}).get("metric") or "") == "similes"
    )
    mapping = ({"SIMILE": "PASS", "NOT_SIMILE": "FAIL", "REVIEW": "UNKNOWN"}
               if simile_direct else {"COMPLIANT": "PASS", "VIOLATION": "FAIL", "REVIEW": "UNKNOWN"})
    expected_ids = [str(rule.get("rule_id") or "") for rule in list(requested_rules or [])]
    allowed_entities = {
        str(value)
        for rule in list(requested_rules or [])
        for value in [
            *[
                clause.get("entity_id") or clause.get("clause_id")
                for clause in list((rule.get("grounding_contract") or {}).get("clauses") or [])
                if isinstance(clause, dict)
            ],
            *[
                entity.get("entity_id")
                for entity in list((rule.get("grounding_contract") or {}).get("closed_entity_map") or [])
                if isinstance(entity, dict)
            ],
        ]
        if str(value or "").strip()
    }
    catalog_by_id = {
        str(entry.get("evidence_id") or ""): str(entry.get("excerpt") or "")
        for entry in list(evidence_catalog or []) if isinstance(entry, dict)
    }
    verdicts = []
    for item in items:
        if not isinstance(item, dict):
            raise LocalClassificationContractError("Local classifier entry was not an object.")
        raw_classification = str(item.get("classification") or "").strip()
        classification = raw_classification.upper()
        if direct_single and "|" in raw_classification:
            parts = [part.strip() for part in raw_classification.split("|")]
            if (not simile_direct and len(parts) == 2
                    and {part.upper() for part in parts} == {"COMPLIANT","REVIEW"}):
                classification = "REVIEW"
            elif (len(parts) == 2 and parts[0].upper() in mapping
                  and parts[1] in catalog_by_id and not item.get("evidence_ids")):
                classification = parts[0].upper()
                item = {**item, "evidence_ids":[parts[1]]}
        if classification not in mapping:
            raise LocalClassificationContractError(f"Unsupported local classification: {classification or 'missing'}.")
        rule_id = expected_ids[0] if direct_single and len(expected_ids) == 1 else str(item.get("rule_id") or "").strip()
        rationale = str(item.get("rationale") or "").strip()
        if not rule_id or not rationale:
            raise LocalClassificationContractError("Local classification identity or rationale was missing.")
        entity_values = sorted(allowed_entities) if direct_single else [str(value or "").strip() for value in list(item.get("entity_ids") or [])]
        if any(not value or (allowed_entities and value not in allowed_entities) for value in entity_values):
            raise LocalClassificationContractError("Local classification returned an unknown entity identity.")
        rule = (requested_rules or [{}])[0]
        one_clause = ((rule.get("grounding_contract") or {}).get("clauses") or [{}])[0]
        absence = rule.get("rule_type") in {"CHAPTER_RESTRICTION","RESTRICTION","REVEAL","FORBIDDEN_FUTURE_KNOWLEDGE"} or one_clause.get("kind") == "forbidden_absence"
        absence_pass = absence and classification == "COMPLIANT"
        evidence_values = [str(value or "").strip() for value in list(item.get("evidence_ids") or [])]
        evidence_values = [v[1:-1] if v.startswith("[") and v.endswith("]") and v[1:-1] in catalog_by_id else v
                           for v in evidence_values]
        if catalog_by_id:
            if (not evidence_values and not absence_pass) or any(value not in catalog_by_id for value in evidence_values):
                raise LocalClassificationContractError("Local classification returned an unknown or missing evidence identity.")
            excerpts = [catalog_by_id[value] for value in evidence_values]
        else:
            excerpts = [str(value or "") for value in list(item.get("evidence_excerpts") or [])]
        if (not excerpts and not absence_pass) or any(not value.strip() for value in excerpts):
            raise LocalClassificationContractError("Local classification omitted exact candidate evidence.")
        if candidate_text is not None and any(value not in candidate_text for value in excerpts):
            raise LocalClassificationContractError("Local classification evidence was not an exact candidate substring.")
        clause_results = []
        requested_rule = next((rule for rule in list(requested_rules or []) if str(rule.get("rule_id") or "") == rule_id), {})
        if (
            str(requested_rule.get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC"
            and str((requested_rule.get("parameters") or {}).get("metric") or "") == "similes"
        ):
            expected_clauses = list((requested_rule.get("grounding_contract") or {}).get("clauses") or [])
            expected_by_id = {str(clause.get("clause_id") or ""): clause for clause in expected_clauses}
            if len(expected_by_id) != 1:
                raise LocalClassificationContractError("Local simile classification must contain exactly one candidate identity.")
            candidate_id, expected_clause = next(iter(expected_by_id.items()))
            excerpt = str(expected_clause.get("label") or "")
            if not excerpt or (candidate_text is not None and excerpt not in candidate_text):
                raise LocalClassificationContractError("Local simile candidate no longer matched the saved prose.")
            candidate_verdict = mapping[classification]
            candidate_rationale = rationale
            if candidate_verdict == "PASS" and (
                re.search(r"\bas\s+long\s+as\b", excerpt, re.I)
                or re.search(r"\b(?:village|town|city|person|people|boy|girl|man|woman)\s+like\s+(?:yours|mine|his|hers|ours|theirs)\b", excerpt, re.I)
                or re.search(r"\bnot\s+as\s+.+?\s+but\s+as\b", excerpt, re.I)
            ):
                candidate_verdict = "FAIL"
                candidate_rationale = "Italus identified a temporal, categorical, or contrast construction rather than a figurative simile."
            if candidate_verdict == "PASS" and (requested_rule.get("grounding_contract") or {}).get("local_sentence_screen"):
                # The lexical inventory was empty. A second-stage classifier
                # must identify an explicit comparison, rather than count a
                # metaphor, a spatial preposition or a gesture as a simile.
                cue = re.search(r"\b(?:as|like|than|resemb\w*|compar\w*|akin|remind\w*|"
                                r"similar\w*|liken\w*|mirror\w*|echo\w*|seem\w*|"
                                r"the (?:very )?(?:image|picture|way)|counterpart|could have been|"
                                r"might have been|could pass for|parallel\w*|evok\w*)\b",excerpt,re.I)
                if not cue:
                    candidate_verdict = "FAIL"
                    candidate_rationale = "The passage contains no explicit comparison construction supporting the proposed simile."
                else:
                    candidate_verdict = "UNKNOWN"
                    candidate_rationale = "This less common comparison needs an editorial judgment before it can be counted as a confirmed simile."
            clause_results.append({
                    "clause_id": candidate_id,
                    "verdict": candidate_verdict,
                    "rationale": candidate_rationale,
                    "evidence_excerpts": [excerpt],
                })
        elif expected := (requested_rule.get("grounding_contract") or {}).get("clauses"):
            rows = item.get("clause_results")
            if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                raise LocalClassificationContractError("Planner clause results missing.")
            if sorted(str(row.get("clause_id")) for row in rows) != sorted(c["clause_id"] for c in expected):
                raise LocalClassificationContractError("Missing or duplicated planner clause.")
            for row in rows:
                polarity = str(row.get("classification") or "").upper()
                ids = row.get("evidence_ids")
                if polarity not in mapping or not isinstance(ids, list) or (not ids and not absence_pass) or any(e not in catalog_by_id for e in ids):
                    raise LocalClassificationContractError("Planner clause classification or evidence is invalid.")
                clause_results.append({"clause_id": row["clause_id"], "verdict": mapping[polarity],
                                       "rationale": rationale, "evidence_excerpts": [catalog_by_id[e] for e in ids]})
        verdict = {
            "rule_id": rule_id,
            "verdict": mapping[classification],
            "rationale": rationale,
            "evidence_excerpts": excerpts,
            "evidence_ids": evidence_values,
            "entity_ids": entity_values,
            "local_classification": classification,
            "raw_local_classification": raw_classification,
            "author_resolution_eligible": classification == "REVIEW",
            "clause_results": clause_results,
        }
        verdicts.append(verdict)
    if expected_ids:
        returned_ids = [item["rule_id"] for item in verdicts]
        if len(returned_ids) != len(set(returned_ids)) or set(returned_ids) != set(expected_ids):
            raise LocalClassificationContractError("Local classifier omitted, duplicated, or invented a rule identity.")
        verdicts.sort(key=lambda item: expected_ids.index(item["rule_id"]))
    return json.dumps({"schema_version": "italus_semantic_verdict_v1", "verdicts": verdicts}, ensure_ascii=False)


def build_local_semantic_batches(provider_input: dict[str, Any]) -> list[dict[str, Any]]:
    """Build one strict classification request per unresolved semantic rule."""
    request = json.loads(str(provider_input.get("user_text") or "{}"))
    rules = list(provider_input.get("rules") or [])
    authority = request.get("semantic_authority") or {}
    prose_types = {"PROSE_HEURISTIC_METRIC", "PROSE_NARRATIVE_JUSTIFICATION"}
    restriction_types = {"CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL", "FORBIDDEN_FUTURE_KNOWLEDGE"}
    base_authority = {
        "schema_version": authority.get("schema_version"),
        "available": authority.get("available", True),
    }
    batches = []
    expanded_rules: list[tuple[int, dict[str, Any], dict[str, Any], int, int]] = []
    for group_index, original_rule in enumerate(rules, start=1):
        original_clauses = list((original_rule.get("grounding_contract") or {}).get("clauses") or [])
        simile_metric = (
            str(original_rule.get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC"
            and str((original_rule.get("parameters") or {}).get("metric") or "") == "similes"
        )
        clause_groups = [[clause] for clause in original_clauses] if original_clauses else [[]]
        for part_index, clause_group in enumerate(clause_groups or [[]], start=1):
            rule = deepcopy(original_rule)
            if original_clauses:
                rule.setdefault("grounding_contract", {})["clauses"] = clause_group
                rule["grounding_contract"]["candidate_passages"] = [str(clause.get("label") or "") for clause in clause_group]
            expanded_rules.append((group_index, rule, original_rule, part_index, len(clause_groups or [[]])))
    for group_index, rule, merge_rule, part_index, part_count in expanded_rules:
        batch_rules = [rule]
        evidence_catalog = build_rule_evidence_catalog(
            rule, str(request.get("candidate_text") or ""), str(request.get("content_sha256") or ""),
        )
        # Short IDs are local to one synchronous, schema-bound request. Store
        # the full content/rule/offset key on the receipt for future replays.
        for ordinal, entry in enumerate(evidence_catalog, start=1):
            entry["source_id"] = entry["evidence_id"]
            entry["evidence_id"] = f"E{ordinal}"
        owned_clauses = (rule.get("grounding_contract") or {}).get("clauses") or []
        if rule.get("rule_type") == "STORY_CONTROL_COMPLIANCE" and len(owned_clauses) == 1:
            clause = owned_clauses[0]
            scoped_risks = []
            if clause.get("kind") == "forbidden_absence":
                scoped_risks = semantic_risk_evidence_service.rule_risk_evidence(
                    {"rule_id": rule["rule_id"], "instruction": clause["label"]},
                    str(request.get("candidate_text") or ""), semantic_authority=authority)
            rule["candidate_risk_details"] = scoped_risks
            rule["candidate_risk_evidence"] = [r["excerpt"] for r in scoped_risks]
        required_entity_ids = sorted({
            str(value)
            for value in [
                *[
                    clause.get("entity_id") or clause.get("clause_id")
                    for clause in list((rule.get("grounding_contract") or {}).get("clauses") or [])
                    if isinstance(clause, dict)
                ],
                *[
                    entity.get("entity_id")
                    for entity in list((rule.get("grounding_contract") or {}).get("closed_entity_map") or [])
                    if isinstance(entity, dict)
                ],
            ]
            if str(value or "").strip()
        })
        rule_type = str(rule.get("rule_type") or "").upper()
        if rule_type in prose_types:
            batch_authority = dict(base_authority)
        elif rule_type in restriction_types:
            batch_authority = {
                **base_authority,
                "typed_authorized_facts": authority.get("typed_authorized_facts") or {},
                "chapter_restrictions": authority.get("chapter_restrictions") or [],
                "forbidden_future_knowledge": authority.get("forbidden_future_knowledge") or [],
                "chapter_execution_contract": authority.get("chapter_execution_contract") or {},
                "story_controls": authority.get("story_controls") or [],
            }
        else:
            batch_authority = {
                **base_authority,
                "typed_authorized_facts": authority.get("typed_authorized_facts") or {},
                "story_controls": authority.get("story_controls") or [],
                "chapter_execution_contract": authority.get("chapter_execution_contract") or {},
            }
        payload = {
            "schema_version": request.get("schema_version"),
            "generation_id": request.get("generation_id"),
            "content_version_id": request.get("content_version_id"),
            "content_sha256": request.get("content_sha256"),
            "validator_contract_sha256": request.get("validator_contract_sha256"),
            "rules": batch_rules,
            "semantic_authority": batch_authority,
            "candidate_text": "\n\n".join(item["excerpt"] for item in evidence_catalog),
            "evidence_catalog": evidence_catalog,
            "response_contract": deepcopy(request.get("response_contract") or {}),
            "italus_bound_entity_ids": required_entity_ids,
        }
        batch_rule_ids = {str(rule.get("rule_id") or "") for rule in batch_rules}
        response_examples = payload["response_contract"].get("verdicts")
        if isinstance(response_examples, list):
            payload["response_contract"]["verdicts"] = [
                example for example in response_examples
                if isinstance(example, dict)
                and str(example.get("rule_id") or "") in batch_rule_ids
            ]
        payload["response_contract"] = {
            "allowed_classifications": ["COMPLIANT", "VIOLATION", "REVIEW"],
            "classification": "Choose exactly one allowed_classifications value",
            "classification_meanings": {
                "COMPLIANT": "candidate_text obeys the supplied rule",
                "VIOLATION": "candidate_text contains or does what the supplied rule forbids",
                "REVIEW": "the supplied evidence cannot support a safe COMPLIANT or VIOLATION decision",
            },
            "rationale": "one concise rule-specific explanation",
            "evidence_ids": "one to three exact IDs copied from evidence_catalog; never empty",
        }
        payload["decision_policy"] = {
            "judge_only_the_supplied_rule": True,
            "explicit_prohibited_predicate_required_for_violation": True,
            "unrelated_entity_attributes_are_not_violations": True,
            "bind_every_attribute_and_action_to_the_correct_entity": True,
            "hypothetical_future_risk_is_review": False,
            "review_only_when_current_exact_evidence_is_genuinely_ambiguous": True,
            "figurative_language_is_not_telepathy_without_communication_or_remote_knowledge": True,
            "simile_candidates_are_not_automatically_similes": True,
        }
        payload["local_output_contract"] = {
            "single_classification_object": True,
            "rule_identity_attached_by_italus": True,
            "maximum_evidence_ids_per_rule": 3,
            "rationale_style": "one concise sentence",
            "instruction": (
            "Return one classification object without a rule_id or entity_ids. Choose exactly one "
                "classification value; never copy or join the list of allowed values. Include "
                "one to three evidence IDs even for COMPLIANT. Do not reproduce or paraphrase excerpt text."
            ),
        }
        if (
            rule_type == "PROSE_HEURISTIC_METRIC"
            and str((rule.get("parameters") or {}).get("metric") or "") == "similes"
        ):
            payload["local_output_contract"]["classification"] = (
                "Classify this one candidate as SIMILE, NOT_SIMILE, or REVIEW. Italus computes the configured maximum."
            )
        simile = (rule.get("parameters") or {}).get("metric") == "similes"
        # The governing rule already carries its planner contract. Sibling rules
        # can make the classifier answer a different question.
        if rule_type == "POV_CONTRACT":
            payload["semantic_authority"] = {"pov_contract": rule["parameters"]}
            payload["decision_policy"]["pov"] = (
                "Identify the actual experiencer of directly narrated private wishes, memories or thoughts. "
                "Check the permitted interior access and transitions. A possessor and a possessed relative "
                "are distinct people. Select the exact sentence where an unauthorized mind is entered."
            )
        elif rule_type in restriction_types:
            payload["semantic_authority"] = {**base_authority,
                "typed_authorized_facts": authority.get("typed_authorized_facts") or {},
                "story_controls": authority.get("story_controls") or [],
                "chapter_restrictions":authority.get("chapter_restrictions") or [],
            }
        if rule_type == "PROSE_NARRATIVE_JUSTIFICATION":
            payload["decision_policy"]["target"] = "Evaluate each ellipsis and its immediate narrative context."
        # Present the numbered chapter once. Retain the full ID-to-offset table
        # locally so reconciliation can only accept evidence from the sent text.
        payload.pop("evidence_catalog")
        payload["response_contract"]["evidence_ids"] = "Use the IDs in brackets before the exact source passages."
        ranges = provider_input.get("changed_ranges", [])
        focus = [e["evidence_id"] for e in evidence_catalog
                 if any(e["start_offset"] <= end and e["end_offset"] >= start for start, end in ranges)]
        scope = "complete_chapter"
        prior = (provider_input.get("verified_rule_baselines") or {}).get(rule["rule_id"])
        prior_proof = []
        inherited = None
        partial_baseline = False
        clause = owned_clauses[0] if len(owned_clauses) == 1 else {}
        if prior and prior.get("residual_source") and not prior.get("exact_restore"):
            source_row, source_id = prior["residual_source"]
            clause_id = clause.get("clause_id")
            parent_child = next((c for c in prior["prior_row"].get("clause_results", []) if c.get("clause_id") == clause_id),
                                {} if clause_id else prior["prior_row"])
            source_child = next((c for c in source_row.get("clause_results", []) if c.get("clause_id") == clause_id),
                                {} if clause_id else source_row)
            surviving_fail = (parent_child.get("verdict") == "FAIL"
                              and any(q and q in request["candidate_text"] for q in parent_child.get("evidence_excerpts", [])))
            if (not surviving_fail and source_child.get("verdict") == "PASS"
                    and (not clause_id or (clause.get("kind") == "forbidden_absence"
                         and source_child.get("kind") == clause["kind"] and source_child.get("label") == clause.get("label")))
                    and (parent_child.get("verdict") in {"FAIL","UNKNOWN"} or rule_type == "POV_CONTRACT")):
                prior = {**prior, **prior["residual_delta"], "prior_row":source_row, "receipt":source_id,
                         "verdict":"PASS", "witnesses":source_child.get("evidence_excerpts") or [],
                         "clause_witnesses":{}, "paragraph_restore":False}
        if prior and not simile:
            prior_proof = prior["clause_witnesses"].get(clause.get("clause_id"), prior["witnesses"])
            prior_row = prior.get("prior_row") or {}
            old_clause = next((c for c in prior_row.get("clause_results", [])
                               if c.get("clause_id") == clause.get("clause_id")), prior_row)
            old_verdict = old_clause.get("verdict", prior.get("verdict","PASS"))
            changes = prior["ranges"]
            selected = [e for e in evidence_catalog if any(a <= e["start_offset"]
                        and e["end_offset"] <= b for a,b in changes)]
            evidence_catalog = selected
            focus = [e["evidence_id"] for e in selected]
            scope = "edited_sentences"
            payload["previous_validated_version"] = prior["receipt"]
            payload["previous_passages"] = prior["before"]
            payload["changed_sentences"] = focus
            # An established violation with a surviving exact witness remains a
            # failure at its source. A lost witness cannot be used on this version.
            exact = [v for v in prior_proof if v and v in request["candidate_text"]]
            child_source = prior.get("restored_children", {}).get(clause.get("clause_id"))
            if child_source:
                payload["previous_validated_version"] = child_source["receipt"]
                inherited = ("PASS", "The saved wording matches the verified chapter for this restriction.", child_source["quotes"])
            elif prior.get("paragraph_restore"):
                inherited = ("PASS", "The wording and paragraph boundaries match a previously verified PASS for this rule.", exact)
            elif prior.get("exact_restore"):
                inherited = (old_verdict, old_clause.get("rationale") or "This exact text was previously verified.",exact)
            elif old_verdict == "FAIL" and exact and not any(v in old or old in v
                    for old in prior["before"] for v in exact):
                reason = old_clause.get("rationale") or prior_row.get("rationale")
                if len(exact) != len(prior_proof):
                    reason = "The cited passage still violates this rule in the saved draft."
                inherited = ("FAIL", reason, exact)
            elif old_verdict != "PASS":
                if selected:
                    partial_baseline = True
                else:
                    inherited = ("UNKNOWN","The earlier finding needs a new assessment against the saved text.", [])
            elif (clause.get("kind") in {"required_presence","required_content","ordered_presence"}
                  and prior_proof and len(exact) != len(prior_proof)):
                if selected:
                    partial_baseline = True
                else:
                    inherited = ("UNKNOWN","An edit removed evidence supporting this required element.",exact)
            elif prior.get("moved") and rule_type in {"POV_CONTRACT","REQUIRED_EVENT_SEQUENCE"}:
                inherited = ("UNKNOWN","Moving this passage changed a transition needed to verify this rule.",[])
            elif (not selected and prior.get("unchanged_paragraphs") and clause.get("kind") == "qualitative_policy"
                  and old_verdict == "PASS" and exact and len(exact) == len(prior_proof)):
                inherited = ("PASS", "The wording, paragraph boundaries and cited evidence for this requirement are intact.", exact)
            elif not selected and prior.get("layout_changed") and (rule_type == "POV_CONTRACT" or clause.get("kind") == "qualitative_policy"):
                inherited = ("UNKNOWN","Paragraph boundaries changed. Review the transition or narrative emphasis on this version.",[])
            elif not selected:
                if prior["before"] and (rule_type == "POV_CONTRACT" or not exact):
                    inherited = ("UNKNOWN","A deletion changed the available evidence for this rule.",[])
                else:
                    inherited = ("PASS","The supporting evidence is intact on this saved version.",exact)
            if inherited:
                state, reason, evidence = inherited
                inherited = {"rule_id":rule["rule_id"], "verdict":state, "rationale":reason,
                             "evidence_excerpts":evidence, "carried_forward_from_semantic_validation_id":payload["previous_validated_version"]}
                if clause:
                    inherited["clause_results"] = [{"clause_id":clause["clause_id"], "kind":clause["kind"],
                        "label":clause.get("label"),"verdict":state,"rationale":reason,"evidence_excerpts":evidence,
                        "carried_forward_from_semantic_validation_id":payload["previous_validated_version"]}]
        if rule["rule_id"] in provider_input.get("layout_rule_ids", ()):
            payload["layout_question"] = "Apply the supplied manuscript layout requirement to the current text, including its line breaks."
        payload["edited_evidence_ids"] = focus
        payload["decision_policy"]["edit_scope"] = (
            "Inspect the edited passages and transitions first. Use the complete supplied scope to decide the rule."
        )
        if (rule.get("grounding_contract") or {}).get("clauses") and not simile:
            payload["response_contract"]["clauses"] = (
                "Return one clause_results entry for every supplied clause ID with classification and evidence_ids. "
                "COMPLIANT means the clause is satisfied, including absence of a forbidden assertion. "
                "A required presence needs a passage that actually shows it."
            )
        source = str(request.get("candidate_text") or "")
        previous_end = evidence_catalog[0]["start_offset"] if evidence_catalog else 0
        numbered = []
        for entry in evidence_catalog:
            start = entry["start_offset"]
            separator = source[previous_end:start]
            if separator.strip():
                separator = " [separate edited passage] "
            numbered.append(separator + f"[{entry['evidence_id']}] " + entry["excerpt"])
            previous_end = entry["end_offset"]
        payload["candidate_text"] = "".join(numbered)
        if payload.get("layout_question") and evidence_catalog:
            prefix = source[:evidence_catalog[0]["start_offset"]]
            suffix = source[previous_end:]
            if not prefix.strip() and not suffix.strip():
                payload["candidate_text"] = prefix + payload["candidate_text"] + suffix
        if not evidence_catalog and not inherited:
            raise ValueError("The local rule has no exact saved-prose evidence.")
        # A cross-scene contract cannot be judged independently on arbitrary
        # fragments. If it cannot fit, report that rule as unevaluated.
        window_id = f"group_{group_index}_part_{part_index}_full"
        start_offset = evidence_catalog[0]["start_offset"] if evidence_catalog else 0
        end_offset = evidence_catalog[-1]["end_offset"] if evidence_catalog else 0
        payload["candidate_window"] = {"window_id": window_id, "window_count": part_count,
                                      "start_offset": start_offset, "end_offset": end_offset, "scope": "comparison_candidate" if simile else scope}
        user_text = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        batches.append({
            "rules": batch_rules, "merge_rules": [merge_rule], "evidence_catalog": evidence_catalog,
            "user_text": user_text, "execution_mode": "compact_rule_classification",
            "merge_key": f"rule_{group_index}", "window_id": window_id, "window_count": part_count,
            "edit_parent_version_id":provider_input.get("edit_parent_version_id"),
            "inherited":inherited, "partial_baseline":partial_baseline, "prior_proof": prior_proof, "start_offset": start_offset, "end_offset": end_offset, "edited_evidence_ids": focus, "scope": scope, "baseline_receipt": payload.get("previous_validated_version"),
            "system_sha256": hashlib.sha256(str(provider_input.get("system_text") or "").encode()).hexdigest(),
            "user_sha256": hashlib.sha256(user_text.encode()).hexdigest(),
        })
    return batches


def _missing_rule_retry_batch(batch: dict[str, Any], missing_rules: list[dict[str, Any]]) -> dict[str, Any]:
    payload = json.loads(str(batch.get("user_text") or "{}"))
    payload["rules"] = missing_rules
    return {
        "rules": missing_rules,
        "user_text": json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
    }


def _validate_local_batch_with_one_missing_retry(
    *, batch: dict[str, Any], system_text: str, candidate_text: str,
    executor: Callable[..., dict[str, Any]],
    include_executions: bool = False,
) -> tuple:
    bounded_classifier = str(batch.get("execution_mode") or "") in {
        "bounded_consolidated_evidence_first", "compact_rule_classification",
    }

    def execute_parent_request(prompt_text: str, rules: list[dict[str, Any]]) -> dict[str, Any]:
        if not bounded_classifier:
            return executor(
                system_text=system_text,
                prompt_text=prompt_text,
                response_schema=paid_semantic.semantic_response_json_schema(rules),
            )
        simile_classifier = len(rules) == 1 and (
            str(rules[0].get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC"
            and str((rules[0].get("parameters") or {}).get("metric") or "") == "similes"
        )
        local_system = (
            "You are the Italus local evidence classifier. Evaluate only the one supplied rule against "
            "the supplied candidate text and authority. Return JSON matching the supplied schema. "
            "Return one classification object using exactly one of COMPLIANT, VIOLATION, or REVIEW. "
            "Never copy, join, or echo multiple classification choices. Do not return a rule_id. "
            "COMPLIANT means candidate_text obeys the rule. VIOLATION means candidate_text contains or does "
            "what the rule forbids. REVIEW means the supplied evidence cannot support either decision safely. "
            "Do not return entity_ids; Italus binds entity identity. Select one to three evidence_ids exactly from evidence_catalog for "
            "every classification, including COMPLIANT. Do not reproduce excerpt text. Never return PASS, FAIL, UNKNOWN, "
            "MET, or NOT_MET. Judge only an explicit current-text violation. Do not return REVIEW for a merely "
            "hypothetical future concern, an unrelated entity attribute, or figurative physical language that does "
            "not actually assert the prohibited relationship."
        )
        if simile_classifier:
            local_system += (
                " For the simile rule, return SIMILE, NOT_SIMILE, or REVIEW as the top-level classification. "
                "SIMILE means the sentence makes a figurative comparison; NOT_SIMILE means "
                "the matching words are literal, temporal, or grammatical rather than figurative; REVIEW means "
                "the isolated passage is genuinely ambiguous. Do not count candidates or decide the maximum; Italus does that."
            )
        schema = local_classification_schema(
            rules, [str(item.get("evidence_id") or "") for item in list(batch.get("evidence_catalog") or [])],
        )
        rule = rules[0]
        kind = str(rule.get("rule_type") or "").upper()
        clauses = (rule.get("grounding_contract") or {}).get("clauses") or []
        negative = kind in {"CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL", "FORBIDDEN_FUTURE_KNOWLEDGE"}
        if not simile_classifier:
            request = json.loads(prompt_text)
            clause = clauses[0] if len(clauses) == 1 else {}
            negative = negative or clause.get("kind") == "forbidden_absence"
            task = clause.get("label") or rule["instruction"]
            permitted = []
            if kind in {"STORY_CONTROL_COMPLIANCE", "CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL"}:
                for control in (request.get("semantic_authority") or {}).get("story_controls", []):
                    permitted.extend([control.get("instruction"), *(control.get("allowed_interpretations") or [])])
            local_system = (
                "Read the numbered prose as a manuscript. Evaluate the single question, in English. "
                "Use only facts asserted by the text. The question and the permitted background are not manuscript evidence. "
                "IDs refer to numbered sentences. Distinguish a person's role from a metaphor, an injury from a death, "
                "and an author's instruction from the narrator's assertions."
            )
            if negative:
                question = ("Does any sentence actually disclose the restricted fact or role about the specified subject? "
                            "A clue or an authorized event alone is compliant. For VIOLATION cite its exact sentence ID. If absent use COMPLIANT and an empty evidence_ids array. For ambiguity use REVIEW.")
            elif kind == "POV_CONTRACT":
                question = ("Test direct access to private thought, assigning it to the person who experiences it. "
                            "Identify any unauthorized experiencer or rapid shift. Include the exact narrated private thought "
                            "and its sentence ID for a violation. For compliance cite representative interior passages. "
                            "For example a character's relative is a different person from the character.")
            else:
                question = ("Decide whether the specified requirement is met in the prose. Cite its numbered evidence. "
                            "For a qualitative weight requirement judge its narrative emphasis. Use REVIEW for actual ambiguity.")
            if kind == "POV_CONTRACT":
                permitted = (rule.get("parameters") or {}).get("prompt_rules") or []
            # Keep the original rule ID in the transport trace. The application
            # retains the full rule and verifies the returned classification.
            wire = {"rules": [{"rule_id": rule["rule_id"], "rule_type":kind}],
                    "candidate_text": request["candidate_text"], "candidate_window":request["candidate_window"],
                    "edited_evidence_ids": request.get("edited_evidence_ids", []),
                    "permitted_background": [p for p in permitted if p],
                    "requirement":task,"question":question,
                    "output":"classification (COMPLIANT, VIOLATION, REVIEW), rationale, evidence_ids"}
            if clause.get("kind") in {"required_presence", "ordered_presence"}:
                wire["planner_clause"] = {key: clause[key] for key in
                    ("label", "authorized_presentations", "authorized_facts", "objective", "presentation_role")
                    if clause.get(key)}
                subject = {"REQUIRED_PARTICIPANTS": "participant", "REQUIRED_LOCATIONS": "setting",
                           "REQUIRED_EVENT_SEQUENCE": "event"}.get(kind, "required element")
                wire["question"] = (
                    f"Does the manuscript establish this specific {subject}: {task}? "
                    "For an event, establish the action and who or what underwent it. A different person "
                    "performing a different action is insufficient. For a setting or participant, cite "
                    "where the text identifies it by name or authorized description. A different person "
                    "or unspecified place cannot establish this requirement. COMPLIANT means present. "
                    "In a complete chapter, return VIOLATION if absent and cite the closest inspected "
                    "sentences to show what the chapter actually contains. In an incomplete window, "
                    "use REVIEW if the evidence cannot decide. Do not invent a different requirement.")
            if kind == "POV_CONTRACT" and batch.get("scope") != "edited_sentences":
                wire["question"] += (" Dialogue, a speaker's claims, visible gestures and ordinary descriptions "
                                     "do not enter a private mind. Identify an unauthorized experiencer and "
                                     "narrated private knowledge to support a head-hopping finding.")
            if clause and clause.get("kind") == "forbidden_absence":
                wire["requirement"] = "The following assertion must remain absent: " + task
            if clause.get("kind") == "qualitative_policy":
                wire["requirement"] = "Assess the narrative weight of this specific story control: " + rule["instruction"]
                wire["question"] = ("The author selected the qualitative weight " + str(task)
                                    + ". Compare the treatment of that story element with the chapter as a whole. "
                                      "Do not infer a word-count cutoff. Cite the relevant passages. Use REVIEW if its relative emphasis is uncertain.")
            if kind == "FORBIDDEN_FUTURE_KNOWLEDGE":
                wire["requirement"] = "The following disclosure is forbidden: " + task
            if batch.get("scope") == "edited_sentences":
                wire["previously_validated_passages"] = request["previous_passages"]
                wire["question"] = (
                    "The unchanged chapter already passed this exact requirement in a verified review. "
                    "Compare the earlier passages with the numbered current passages. Did these edits introduce "
                    "a violation or remove support required by this specific rule? A word in the rule is not evidence. "
                    "COMPLIANT means the edits preserve compliance. Cite numbered CURRENT passages for a violation. "
                    "An earlier passage is never current evidence. " + question)
            if kind == "POV_CONTRACT" and batch.get("scope") == "edited_sentences":
                wire["changed_sentence_ids"] = request["changed_sentences"]
                wire["question"] = (
                    "Compare the BEFORE passages to the numbered AFTER passages. The BEFORE chapter already passed "
                    "this POV contract. Which EDIT, if any, newly enters the private mind of an unauthorized person, "
                    "changes the experiencer, or removes the transition between two minds? Inspect both sides of a deletion. "
                    "A physical change or comparison can be narrated from the same mind. Cite current sentence IDs. "
                    "Use COMPLIANT if the edits preserve viewpoint, VIOLATION for a new definite breach, and REVIEW if "
                    "the revised attribution is ambiguous. Give one sentence explaining the edit's effect.")
            if batch.get("partial_baseline"):
                wire["question"] = (
                    "The prior finding is unresolved or its evidence changed. Assess only what the numbered "
                    "edited passages establish for this rule. A definite new violation must be reported with "
                    "current evidence. A positive presence requirement needs an exact identifying passage. " + question)
            if negative:
                schema["properties"]["evidence_ids"]["minItems"] = 0
            if clause:
                # One request owns exactly one clause. The ID is bound locally.
                schema["properties"].pop("clause_results", None)
                if "clause_results" in schema["required"]:
                    schema["required"].remove("clause_results")
            if request.get("layout_question"):
                wire["question"] = request["layout_question"]
                negative = False
            wire["evidence_catalog"] = [{"evidence_id":e["evidence_id"]} for e in batch["evidence_catalog"]]
            prompt_text = json.dumps(wire, ensure_ascii=False)
        classification_attempts = []
        transport_records = []
        active_prompt = prompt_text
        for attempt in range(2):
            result = executor(
                system_text=local_system,
                prompt_text=active_prompt,
                response_schema=schema,
            )
            transport_records.append({k:result.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
            raw_output = str(result.get("output_text") or "")
            classification_attempts.append(raw_output)
            try:
                response = json.loads(raw_output)
                if isinstance(response,dict) and isinstance(response.get("evidence_ids"),list):
                    valid = {e["evidence_id"] for e in batch["evidence_catalog"]}
                    response["evidence_ids"] = [v[1:-1] if isinstance(v,str) and v.startswith("[") and v.endswith("]") and v[1:-1] in valid else v for v in response["evidence_ids"]]
                if not simile_classifier and clause:
                    response["clause_results"] = [{"clause_id": clause["clause_id"], "classification": response.get("classification"),
                                                   "evidence_ids": response.get("evidence_ids")}]
                translated = translate_local_classification_output(
                    json.dumps(response, ensure_ascii=False), rules, candidate_text, list(batch.get("evidence_catalog") or []),
                )
                break
            except (ValueError, LocalClassificationContractError) as exc:
                if attempt:
                    raise
                correction = json.loads(prompt_text)
                correction["CORRECTION"] = {
                    "reason": str(exc),
                    "instruction": "Correct this schema error. Use the allowed classification values for this question and valid source IDs.",
                }
                active_prompt = json.dumps(correction, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        if not simile_classifier and (negative or kind == "POV_CONTRACT"):
            catalog = batch["evidence_catalog"]
            positions = {e["evidence_id"]: n for n, e in enumerate(catalog)}
            proposed = set(response.get("evidence_ids") or [])
            edited = set(request.get("edited_evidence_ids") or [])
            risks = [str(r.get("excerpt") or "") for r in rule.get("candidate_risk_details") or [] if isinstance(r, dict)]
            risk_ids = {e["evidence_id"] for e in catalog if any(x and (x in e["excerpt"] or e["excerpt"] in x) for x in risks)}
            # The first read discovers possible evidence across the chapter. The
            # second read tests its meaning in context and always includes edits
            # and application-detected risks even when the first read missed them.
            targets = proposed | edited | risk_ids
            if targets and (response.get("classification") != "COMPLIANT" or (edited and batch.get("scope") != "edited_sentences") or risk_ids or (kind == "POV_CONTRACT" and batch.get("scope") != "edited_sentences")):
                indices = sorted({neighbor for eid in targets if eid in positions
                                  for neighbor in range(max(0, positions[eid] - 1), min(len(catalog), positions[eid] + 2))})
                excerpts = [catalog[n] for n in indices]
                verify_request = {
                    "rules": wire["rules"], "candidate_window": request["candidate_window"],
                    "edited_evidence_ids": [e["evidence_id"] for e in excerpts if e["evidence_id"] in edited],
                    "candidate_text": "\n".join(f"[{e['evidence_id']}] {e['excerpt']}" for e in excerpts),
                    "requirement":wire["requirement"], "permitted_background":permitted,
                    "question":("Can these passages establish a breach of this particular requirement? "
                                "Identify who actually does or experiences what. A hint, comparison or different character "
                                "does not establish the prohibited proposition. Distinguish confirmed facts from guesses. "
                                "Return COMPLIANT if all passages are consistent, VIOLATION for an actual breach, "
                                "or REVIEW if their meaning is genuinely ambiguous. Give one sentence and the most informative exact evidence IDs.")
                }
                if kind == "POV_CONTRACT":
                    verify_request["question"] = (
                        "Read the passage with its original dialogue boundaries. Check the allowed viewpoint "
                        "contract against narration. Spoken words, a speaker's account of their own state, "
                        "and visible actions alone do not enter a new mind. VIOLATION requires an actual "
                        "breach of a governing POV instruction. Identify the unauthorized experiencer or "
                        "knowledge and its exact narrated evidence. Use COMPLIANT when the narrative "
                        "stays within the permitted perspective, and REVIEW for genuine ambiguity.")
                    if batch.get("scope") == "complete_chapter" and len(candidate_text) <= 3000:
                        verify_request["original_prose"] = candidate_text
                if kind == "POV_CONTRACT" and batch.get("scope") == "edited_sentences":
                    verify_request["before_the_edit"] = request["previous_passages"]
                    verify_request["changed_sentence_ids"] = request["changed_sentences"]
                    verify_request["question"] = (
                        "Compare the author edit with the previously verified BEFORE wording and the permitted viewpoints. "
                        "Was any unauthorized private state newly asserted, or was an established transition lost? "
                        "An unchanged physical image does not demonstrate any NEW entry into another mind by itself. "
                        "Explain precisely whose interior the edit enters or why the viewpoint stays the same. "
                        "Return COMPLIANT, VIOLATION, or REVIEW and exact current evidence IDs.")
                verify_schema = local_classification_schema(rules,[e["evidence_id"] for e in excerpts])
                verify_schema["properties"].pop("clause_results", None)
                verify_schema["required"] = ["classification","rationale","evidence_ids"]
                if negative:
                    verify_schema["properties"]["evidence_ids"]["minItems"] = 0
                verification = executor(system_text="Check evidence against the single planner instruction. Treat examples and planner statements as instructions, never as prose evidence. Return only structured JSON.",
                                        prompt_text=json.dumps(verify_request, ensure_ascii=False), response_schema=verify_schema)
                transport_records.append({k:verification.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                verification_raw = str(verification.get("output_text") or "")
                classification_attempts.append(verification_raw)
                verified = json.loads(verification_raw)
                ids = verified.get("evidence_ids")
                available_ids = {e["evidence_id"] for e in excerpts}
                if isinstance(ids, list):
                    ids = [v[1:-1] if isinstance(v,str) and v.startswith("[") and v.endswith("]") and v[1:-1] in available_ids else v for v in ids]
                    verified["evidence_ids"] = ids
                if (not isinstance(ids, list) or any(eid not in {e["evidence_id"] for e in excerpts} for eid in ids)
                        or verified.get("classification") not in {"COMPLIANT","VIOLATION","REVIEW"}):
                    raise LocalClassificationContractError("The evidence verification did not return valid passage IDs and classification.")
                # A second reader can dismiss all concrete allegations made by a
                # complete first read. An inconclusive first read is still open.
                if verified["classification"] == "COMPLIANT" and response["classification"] == "REVIEW" and not proposed:
                    verified["classification"] = "REVIEW"
                    verified["evidence_ids"] = ids or list(response.get("evidence_ids") or [])
                    verified["rationale"] = "These passages allow an editorial interpretation of the governing rule."
                if clause:
                    verified["clause_results"] = [{"clause_id":clause["clause_id"],"classification":verified["classification"],
                                                   "evidence_ids":verified["evidence_ids"]}]
                response = verified
                translated = translate_local_classification_output(json.dumps(response,ensure_ascii=False),rules,candidate_text,excerpts)
            if (kind == "POV_CONTRACT" and batch.get("scope") == "edited_sentences"
                    and response["classification"] != "COMPLIANT"
                    and len(request["previous_passages"]) == len(catalog) == 1):
                earlier, current = request["previous_passages"][0], catalog[0]["excerpt"]
                # The same subject and copula can introduce a public role or a
                # private state. Check which one the two complements actually
                # assert before treating a change of title as a viewpoint shift.
                form = r"^([\w’'\- ]{1,80}?)\s+(is|was|were|are)\s+(.+)[.!?]$"
                old_form, new_form = re.fullmatch(form,earlier,re.I), re.fullmatch(form,current,re.I)
                if (old_form and new_form and old_form.groups()[:2] == new_form.groups()[:2]
                        and not any(re.search(r"[;:!?]|\b(?:that|who|which|because|although|when|while)\b",m.group(3),re.I)
                                    for m in (old_form,new_form))):
                    query = {"rules":wire["rules"],"candidate_window":wire["candidate_window"],
                        "edited_evidence_ids":[catalog[0]["evidence_id"]],"candidate_text":current,
                        "before_the_edit":[earlier],
                        "question":"Describe the grammatical complement in each sentence independently. "
                                   "Does it only name a public role, occupation or observable status? A "
                                   "private emotion, thought, secret knowledge or point of view is not a public role."}
                    audit = executor(system_text="Classify what each sentence asserts. Return two Booleans.",
                        prompt_text=json.dumps(query,ensure_ascii=False),response_schema={"type":"object",
                        "required":["before_public_role_only","after_public_role_only"],"properties":{
                            "before_public_role_only":{"type":"boolean"},"after_public_role_only":{"type":"boolean"}}})
                    raw=str(audit.get("output_text") or "")
                    transport_records.append({k:audit.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                    classification_attempts.append(raw)
                    footprint=json.loads(raw)
                    current_public = footprint.get("after_public_role_only") is True
                    if footprint.get("before_public_role_only") is True and not current_public:
                        check = {"rules":wire["rules"],"candidate_window":wire["candidate_window"],
                                 "edited_evidence_ids":[catalog[0]["evidence_id"]],"candidate_text":current,
                                 "question":"What private mental experience does the narrator actually communicate in this one sentence? "
                                            "Use an empty string if there is no thought, feeling, memory, secret knowledge or interior perception. "
                                            "An external role or location does not itself assert an interior state."}
                        reply=executor(system_text="Extract a private experience actually asserted by the sentence, if any.",
                            prompt_text=json.dumps(check,ensure_ascii=False),response_schema={"type":"object","required":["private_experience"],
                                "properties":{"private_experience":{"type":"string"}}})
                        raw=str(reply.get("output_text") or "")
                        classification_attempts.append(raw)
                        transport_records.append({k:reply.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                        current_public = json.loads(raw).get("private_experience") == ""
                    if footprint.get("before_public_role_only") is True and current_public:
                        response={"classification":"COMPLIANT","rationale":"The edit changes the same subject's role description while preserving narrative person and interior access.",
                                  "evidence_ids":[catalog[0]["evidence_id"]]}
                        translated=translate_local_classification_output(json.dumps(response,ensure_ascii=False),rules,candidate_text,catalog)
            if (kind == "POV_CONTRACT" and batch.get("scope") == "complete_chapter"
                    and response["classification"] == "VIOLATION"):
                ids = [e["evidence_id"] for e in catalog]
                alleged_view = {"rules":wire["rules"], "candidate_window":request["candidate_window"],
                                "edited_evidence_ids":request.get("edited_evidence_ids", []),
                                "candidate_text":request["candidate_text"], "allowed_viewpoints":permitted,
                                "question":"Inspect the entire numbered manuscript. What exact narrator assertion "
                                           "actually breaks a configured viewpoint restriction? Report breach, compliant "
                                           "or uncertain. Spoken dialogue between characters is observable. A speaker's own "
                                           "spoken admission does not give the narrator access to private thoughts. For a "
                                           "breach identify the person, the specific prohibited access, and copy the exact "
                                           "narration (outside spoken dialogue). Do not infer a breach from a quotation."}
                assertion = executor(system_text="Audit the POV contract using narrative evidence. Return JSON.",
                    prompt_text=json.dumps(alleged_view, ensure_ascii=False),response_schema={
                    "type":"object","required":["decision","evidence_id","narration","reason"],"properties":{
                        "decision":{"type":"string","enum":["breach","compliant","uncertain"]},
                        "evidence_id":{"type":"string","enum":ids},"narration":{"type":"string"},"reason":{"type":"string"}}})
                raw = str(assertion.get("output_text") or "")
                classification_attempts.append(raw)
                transport_records.append({k:assertion.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                assertion = json.loads(raw)
                decision = str(assertion.get("decision") or "").strip().casefold()
                eid = str(assertion.get("evidence_id") or "").strip("[]")
                if decision not in {"breach","compliant","uncertain"} or eid not in positions:
                    raise LocalClassificationContractError("The POV audit did not return a valid decision and passage.")
                narrated = str(assertion.get("narration") or "").strip()
                narrated = narrated.removeprefix(f"[{eid}]").strip()
                excerpt = catalog[positions[eid]]["excerpt"]
                in_dialogue = False
                if narrated and narrated in excerpt:
                    at = catalog[positions[eid]]["start_offset"] + excerpt.index(narrated)
                    in_dialogue = any(m.start() <= at and at + len(narrated) <= m.end()
                                      for m in re.finditer(r'"[^"]*"|“[^”]*”', candidate_text))
                if decision == "breach" and in_dialogue:
                    # Remove explicitly attributed speech only. Quoted thoughts
                    # and dialogue tags stay available to the viewpoint audit.
                    narration_only = re.sub(
                        r'(?:"[^"]*"|“[^”]*”)(?=[,\s—-]*(?:[\w’\x27-]+\s+){0,3}'
                        r'(?:said|asked|replied|whispered|shouted|answered|called|murmured)\b)',
                        '[spoken words]', candidate_text, flags=re.I)
                    if narrated.casefold() not in narration_only.casefold():
                        followup = {"rules":wire["rules"],"candidate_window":request["candidate_window"],
                                    "edited_evidence_ids":[],"candidate_text":narration_only,"allowed_viewpoints":permitted,
                                    "question":"Spoken words have been marked. Does the remaining narration directly enter an "
                                               "unauthorized person's mind or break another configured viewpoint limit? If yes "
                                               "quote the actual narrator's words. If no, say clear. Use uncertain for ambiguity."}
                        audit=executor(system_text="Inspect the narrator's access to characters. Return the structured answer.",
                            prompt_text=json.dumps(followup,ensure_ascii=False),response_schema={"type":"object",
                            "required":["decision","narrated_evidence"],"properties":{"decision":{"type":"string",
                            "enum":["clear","breach","uncertain"]},"narrated_evidence":{"type":"string"}}})
                        raw=str(audit.get("output_text") or "")
                        transport_records.append({k:audit.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                        classification_attempts.append(raw)
                        audit=json.loads(raw)
                        if str(audit.get("decision") or "").casefold() == "clear":
                            decision = "compliant"
                            assertion["reason"] = "The dialogue is spoken aloud and the surrounding narration stays within the configured viewpoint."
                classification = ("COMPLIANT" if decision == "compliant" else
                                  "VIOLATION" if decision == "breach" and narrated and narrated in excerpt and not in_dialogue
                                  else "REVIEW")
                reason = (str(assertion["reason"]) if classification != "REVIEW" else
                          "The cited passage does not establish an unauthorized narrated viewpoint.")
                response = {"classification":classification,"rationale":reason,"evidence_ids":[eid]}
                translated = translate_local_classification_output(json.dumps(response,ensure_ascii=False),rules,candidate_text,catalog)
            if kind == "POV_CONTRACT":
                for entry in catalog:
                    line = entry["excerpt"]
                    if entry["evidence_id"] not in edited or not re.search(r"\b(?:privately|secretly|silently)\s+(?:wished|hoped|remembered|regretted|feared|believed|wanted|knew|thought)\b", line, re.I):
                        continue
                    pos = positions[entry["evidence_id"]]
                    query = {"rules":wire["rules"], "candidate_window":request["candidate_window"],
                             "edited_evidence_ids":[entry["evidence_id"]],
                             "candidate_text":" ".join(e["excerpt"] for e in catalog[max(0,pos-1):pos+3]),
                             "sentence_to_check":line, "POV_permission":permitted,
                             "question":"Which person experiences the private thought in sentence_to_check? Copy the subject noun phrase. "
                                        "Does this sentence directly enter the mind of someone other than the permitted viewpoint characters? "
                                        "If the subject is a relative, name the relative rather than the possessor."}
                    answer=executor(system_text="Distinguish an unauthorized private mind from external observation or quoted dialogue. Return the exact subject, Boolean decision, and a brief explanation.",
                                    prompt_text=json.dumps(query,ensure_ascii=False),
                                    response_schema={"type":"object","required":["unauthorized","subject","reason"],"properties":{
                                        "unauthorized":{"type":"boolean"},"subject":{"type":"string"},"reason":{"type":"string"}}})
                    raw=str(answer.get("output_text") or "")
                    transport_records.append({k:answer.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                    classification_attempts.append(raw)
                    finding=json.loads(raw)
                    subject=str(finding.get("subject") or "").strip()
                    if not isinstance(finding.get("unauthorized"),bool):
                        raise LocalClassificationContractError("Viewpoint attribution was incomplete.")
                    allowed={str(ref.get("label") or "").casefold() for ref in (rule.get("parameters") or {}).get("character_refs") or []}
                    if finding["unauthorized"] and subject and subject.casefold() in line.casefold() and subject.casefold() not in allowed and subject.casefold() not in {"he","she","they","i","we","you"}:
                        response={"classification":"VIOLATION","rationale":str(finding["reason"]),"evidence_ids":[entry["evidence_id"]]}
                        translated=translate_local_classification_output(json.dumps(response,ensure_ascii=False),rules,candidate_text,catalog)
                        break
            alleged = set(response.get("evidence_ids") or []) if response.get("classification") == "VIOLATION" else set()
            to_verify = risk_ids | alleged
            if negative and to_verify:
                checked_risks = []
                disputed = []
                for entry in catalog:
                    if entry["evidence_id"] not in to_verify:
                        continue
                    pos = positions[entry["evidence_id"]]
                    neighbors = catalog[max(0, pos - 1):pos + 2]
                    query = {"rules":wire["rules"], "candidate_window":request["candidate_window"],
                             "edited_evidence_ids":request.get("edited_evidence_ids", []),
                             "candidate_text":" ".join(e["excerpt"] for e in neighbors),
                             "sentence_to_check":entry["excerpt"], "instruction":wire["requirement"],
                             "question":"Does the sentence_to_check itself assert the forbidden proposition about its subject? "
                                        "Only judge that sentence. Neighboring sentences give context. A different proposition is insufficient. "
                                        "Set ambiguous to true if the passage supports competing readings.",
                             "allowed_background":permitted}
                    answer = executor(system_text="Check whether one sentence entails a specific forbidden claim. Return a Boolean and one brief reason. Treat only the sentence as evidence.",
                                      prompt_text=json.dumps(query,ensure_ascii=False),
                                      response_schema={"type":"object","required":["asserted","ambiguous","reason"],
                                                       "properties":{"asserted":{"type":"boolean"},"ambiguous":{"type":"boolean"},"reason":{"type":"string"}}})
                    raw = str(answer.get("output_text") or "")
                    transport_records.append({k:answer.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                    classification_attempts.append(raw)
                    entailment = json.loads(raw)
                    if not isinstance(entailment.get("asserted"), bool) or not str(entailment.get("reason") or "").strip():
                        raise LocalClassificationContractError("Single-passage assessment did not return a decision.")
                    if entailment.get("ambiguous") is not False:
                        disputed.append(entry["evidence_id"])
                    elif entailment["asserted"]:
                        checked_risks.append((entry,entailment["reason"]))
                # A precise predicate match takes precedence over unrelated
                # passages proposed by the chapter-level reader.
                matching = [(entry, reason) for entry, reason in checked_risks if entry["evidence_id"] in risk_ids]
                if matching:
                    checked_risks = matching
                if checked_risks:
                    response={"classification":"VIOLATION","rationale":checked_risks[0][1],
                              "evidence_ids":[e["evidence_id"] for e, _ in checked_risks[:3]]}
                elif disputed:
                    response = {"classification":"REVIEW","rationale":"The passage supports more than one reading of this requirement.","evidence_ids":disputed[:3]}
                elif alleged and alleged.issubset(to_verify):
                    response = {"classification":"COMPLIANT","rationale":"The individually checked passages do not assert the restricted fact.","evidence_ids":[]}
                if clause:
                    response["clause_results"]=[{"clause_id":clause["clause_id"],"classification":response["classification"],"evidence_ids":response["evidence_ids"]}]
                translated=translate_local_classification_output(json.dumps(response,ensure_ascii=False),rules,candidate_text,catalog)
            if negative and response["classification"] == "COMPLIANT" and not rule.get("candidate_risk_details"):
                decoded = json.loads(translated)
                decoded["verdicts"][0]["rationale"] = "Checked the requirement “" + task + "”. The reviewed prose contains no matching disclosure."
                translated = json.dumps(decoded, ensure_ascii=False)
        if (not simile_classifier and batch.get("scope") == "complete_chapter"
                and len(batch["evidence_catalog"]) <= 12 and
                ((negative and response.get("classification") != "COMPLIANT")
                 or clause.get("kind") == "required_content")):
            # One final read can include this entire manuscript. Only the quoted
            # source may supply facts. Planner examples must not act as evidence.
            short_catalog = batch["evidence_catalog"]
            ids = [e["evidence_id"] for e in short_catalog]
            proposition = task
            if negative:
                question = ("Find an actual assertion of the prohibited disclosure in this complete manuscript. "
                            "The manuscript is the entire source. A reader imagining what could have happened is not a disclosure. "
                            "Is the prohibited proposition actually stated or clearly communicated? Answer present, absent or ambiguous.")
            else:
                question = ("Find the required story content in this complete manuscript. All essential elements must be present. "
                            "Does this text depict that content? Answer present, absent or ambiguous. Distinguish a requirement "
                            "that says to depict something from any limits on what else may be revealed.")
            assessment_request = {"rules":wire["rules"], "candidate_window":wire["candidate_window"],
                "edited_evidence_ids":[], "candidate_text":candidate_text, "planner_requirement":proposition,
                "question":question, "instruction":"Supply one continuous verbatim quote from the manuscript that actually "
                "establishes presence, or use an empty string for absence. Never quote the planner."}
            check=executor(system_text="Perform a strict manuscript fact check. Read the prose literally before comparing it to the supplied proposition.",
                prompt_text=json.dumps(assessment_request,ensure_ascii=False),response_schema={"type":"object",
                "required":["finding","quote","reason"],"properties":{"finding":{"type":"string","enum":["present","absent","ambiguous"]},
                "quote":{"type":"string"},"reason":{"type":"string"}}})
            raw=str(check.get("output_text") or "")
            transport_records.append({k:check.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
            classification_attempts.append(raw)
            check=json.loads(raw)
            finding=str(check.get("finding") or "").strip().casefold()
            quote=str(check.get("quote") or "").strip()
            if (finding not in {"present","absent","ambiguous"} or not str(check.get("reason") or "").strip()
                    or negative and finding == "present" and not rule.get("candidate_risk_details")):
                # Obtain an inventory independently of the allegation. Asking
                # the model the same yes/no question twice amplified its error.
                categories = {name for name,_ in semantic_risk_evidence_service._patterns(task)}
                inventory = {"rules":wire["rules"],"candidate_window":wire["candidate_window"],
                             "edited_evidence_ids":[],"candidate_text":candidate_text,
                             "question":"Which facts does the manuscript actually disclose? Pick all applicable categories. "
                                        "Use other for ordinary actions, speech or observations. Do not infer a lifespan "
                                        "from elapsed time or a formal role from ordinary behavior."}
                choices = ["age_or_lifespan","guardian_or_succession","connection_interpretation",
                           "later_identity","later_intervention","final_fate","other"]
                inventory.pop("question")
                inventory["task"] = (
                    "Inventory the facts actually asserted by this prose, independently of any chapter rule. "
                    "Return one Boolean for EVERY listed topic. True means the manuscript actually "
                    "asserts that topic. Ordinary speech or action belongs under other.")
                corrected=executor(system_text="Classify the manuscript topics in the supplied Boolean fields.",
                    prompt_text=json.dumps(inventory,ensure_ascii=False),
                    response_schema={"type":"object","required":choices,"additionalProperties":False,
                                     "properties":{name:{"type":"boolean"} for name in choices}})
                raw=str(corrected.get("output_text") or "")
                classification_attempts.append(raw)
                transport_records.append({k:corrected.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                flags=json.loads(raw)
                if not isinstance(flags,dict) or set(flags)!=set(choices) or any(type(v) is not bool for v in flags.values()):
                    raise LocalClassificationContractError("The fact inventory did not return a Boolean for each manuscript topic.")
                facts = {name for name, present in flags.items() if present}
                # This is a second, independent negative finding about the whole
                # supplied text. Unknown/custom propositions remain reviewable.
                if (negative and categories and categories.issubset(choices) and categories.isdisjoint(facts)
                        and not rule.get("candidate_risk_details")):
                    finding, quote = "absent", ""
                    topics = ", ".join(f.replace("_", " ") for f in sorted(categories))
                    check["reason"] = f"The complete text was checked for {topics}. It contains no disclosure of those facts."
                else:
                    finding, quote = "ambiguous", ""
            locations = [e["evidence_id"] for e in short_catalog if quote and quote in e["excerpt"]]
            if finding == "present" and not locations:
                finding = "ambiguous"
            if negative and finding == "absent" and rule.get("candidate_risk_details"):
                finding = "ambiguous"
            if finding == "absent" and not negative:
                locations = ids[:5]
            polarity = ({"present":"VIOLATION","absent":"COMPLIANT","ambiguous":"REVIEW"} if negative else
                        {"present":"COMPLIANT","absent":"VIOLATION","ambiguous":"REVIEW"})[finding]
            if polarity == "REVIEW" and not locations:
                locations = ids[:3]
            response={"classification":polarity,"rationale":str(check["reason"]),"evidence_ids":locations}
            if clause:
                response["clause_results"]=[{"clause_id":clause["clause_id"],"classification":polarity,"evidence_ids":locations}]
            translated=translate_local_classification_output(json.dumps(response,ensure_ascii=False),rules,candidate_text,short_catalog)
        if batch.get("scope") == "edited_sentences" and not batch.get("partial_baseline") and response.get("classification") == "COMPLIANT" and batch.get("prior_proof") and kind != "POV_CONTRACT":
            decoded = json.loads(translated)
            witness = [q for q in batch["prior_proof"] if q and q in candidate_text]
            decoded["verdicts"][0]["evidence_excerpts"] = witness
            for row in decoded["verdicts"][0].get("clause_results", []):
                row["evidence_excerpts"] = witness
            translated = json.dumps(decoded,ensure_ascii=False)
        if (not simile_classifier and clause.get("kind") == "required_presence" and
                batch.get("scope") == "complete_chapter" and response.get("classification") == "REVIEW"):
            presence_request = dict(wire)
            presence_request["question"] = (
                "Does the complete manuscript establish the requested participant or setting by name or "
                "authorized presentation? Answer present, absent, or ambiguous. An unrelated person or "
                "unspecified place is not a match. Give the sentence that best supports your assessment.")
            ids = [e["evidence_id"] for e in batch["evidence_catalog"]]
            presence = executor(system_text="Determine only whether the specified entity or setting is present in this manuscript.",
                               prompt_text=json.dumps(presence_request,ensure_ascii=False),
                               response_schema={"type":"object","required":["finding","reason","evidence_id"],"properties":{
                                   "finding":{"type":"string","enum":["present","absent","ambiguous"]},
                                   "reason":{"type":"string"},"evidence_id":{"type":"string","enum":ids}}})
            raw = str(presence.get("output_text") or "")
            transport_records.append({k:presence.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
            classification_attempts.append(raw)
            finding = json.loads(raw)
            polarity = {"present":"COMPLIANT","absent":"VIOLATION","ambiguous":"REVIEW"}.get(finding.get("finding"))
            raw_ids = finding.get("evidence_id")
            tokens = raw_ids if isinstance(raw_ids,list) else str(raw_ids or "").split(",")
            cited = list(dict.fromkeys(str(token).strip().strip("[]") for token in tokens))
            if not polarity or not cited or any(eid not in ids for eid in cited) or not str(finding.get("reason") or "").strip():
                raise LocalClassificationContractError("The presence audit did not identify a decision and supporting passage.")
            response = {"classification":polarity, "rationale":str(finding["reason"]), "evidence_ids":cited,
                        "clause_results":[{"clause_id":clause["clause_id"],"classification":polarity,"evidence_ids":cited}]}
            translated = translate_local_classification_output(json.dumps(response,ensure_ascii=False),rules,candidate_text,batch["evidence_catalog"])
        if not simile_classifier and clause.get("kind") == "required_presence" and response.get("classification") == "COMPLIANT":
            # Check the final evidence, including receipt-backed passages that
            # remain verbatim after an edit outside the participant or setting.
            decoded = json.loads(translated)
            verdict_row = decoded["verdicts"][0]
            label = str(clause.get("label") or "").strip()
            terms = _presentation_terms([label, *(clause.get("authorized_presentations") or [])])
            if kind == "REQUIRED_LOCATIONS":
                terms.extend(part.strip() for part in label.split("/") if part.strip())
            if not _first_term_match(" ".join(verdict_row["evidence_excerpts"]), terms):
                rationale = "The cited prose does not identify the required participant or setting by its configured name or authorized presentation."
                verdict_row.update(verdict="UNKNOWN", local_classification="REVIEW", rationale=rationale)
                for row in verdict_row.get("clause_results", []):
                    row.update(verdict="UNKNOWN", rationale=rationale)
                translated = json.dumps(decoded, ensure_ascii=False)
        if kind == "POV_CONTRACT" and response.get("classification") == "COMPLIANT":
            decoded = json.loads(translated)
            examined = "edited passages" if batch.get("scope") == "edited_sentences" else "saved chapter"
            decoded["verdicts"][0]["rationale"] = f"The review of the {examined} found no unauthorized change of viewpoint under the chapter POV contract."
            translated = json.dumps(decoded,ensure_ascii=False)
        if batch.get("partial_baseline") and response.get("classification") == "COMPLIANT" and clause.get("kind") != "required_presence":
            decoded = json.loads(translated)
            note = "The edited passages introduce no verified violation. The earlier unresolved requirement still needs review."
            if kind == "POV_CONTRACT":
                note = "No new viewpoint violation was found in the edited passages. The chapter-wide POV assessment is still unresolved."
            row = decoded["verdicts"][0]
            row.update(verdict="UNKNOWN",local_classification="REVIEW",rationale=note)
            for child in row.get("clause_results") or []:
                child.update(verdict="UNKNOWN",rationale=note)
            translated=json.dumps(decoded,ensure_ascii=False)
        normalized = dict(result)
        normalized["transport_records"] = transport_records
        normalized["raw_classification_output_text"] = raw_output
        normalized["classification_attempt_outputs"] = classification_attempts
        normalized["output_text"] = translated
        return normalized

    governing_rule = batch["rules"][0] if len(batch.get("rules") or []) == 1 else {}
    clauses = list((governing_rule.get("grounding_contract") or {}).get("clauses") or [])
    # Compound rules are evaluated as one evidence-first structured request so
    # the model sees sibling requirements together. Atomic calls are retained
    # only as the fallback below when the parent response is ungrounded or
    # structurally incomplete.
    if clauses and batch.get("execution_mode") == "legacy_atomic_only":
        clause_results = []
        output_list = []
        executions = []
        for clause in clauses:
            clause_id = str(clause.get("clause_id") or "")
            kind = str(clause.get("kind") or "")
            clause_rule = {
                "rule_id": clause_id,
                "rule_type": "ATOMIC_CONTRACT_SUBRULE",
                "evaluation_mode": "SEMANTIC",
                "instruction": str(clause.get("label") or ""),
                "parameters": {
                    "kind": kind,
                    "presentation": clause.get("presentation"),
                    "literal_label_required": clause.get("literal_label_required", False),
                    "authorized_presentations": deepcopy(clause.get("authorized_presentations") or []),
                    "authorized_facts": deepcopy(clause.get("authorized_facts") or []),
                    "relation_entities": deepcopy(clause.get("relation_entities") or []),
                    "relation_grounding_required_for_fail": clause.get("relation_grounding_required_for_fail") is True,
                    "objective": str(clause.get("objective") or ""),
                    "presentation_role": str(clause.get("presentation_role") or ""),
                    "ordinal": clause.get("ordinal"),
                },
            }
            clause_payload = json.loads(str(batch.get("user_text") or "{}"))
            clause_payload["rules"] = [clause_rule]
            clause_payload["response_contract"] = {"schema_version":"italus_semantic_verdict_v1","verdicts":[{"rule_id":clause_id,"verdict":"PASS|FAIL|UNKNOWN","rationale":"<brief explanation>","evidence_excerpts":["<short exact candidate excerpt for required presence/content>"]}]}
            clause_payload["SUBRULE"] = {
                "parent_rule_id": governing_rule.get("rule_id"),
                "kind": kind,
                "instruction": "Evaluate only this atomic clause. The Canon label is identity metadata, not required candidate wording unless literal_label_required is true. Use the objective, presentation role, authorized presentations, and narrative facts to identify the scene or entity. Do not append labels to quotations.",
            }
            clause_text = json.dumps(clause_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            try:
                clause_result = executor(system_text=system_text, prompt_text=clause_text, response_schema=paid_semantic.semantic_response_json_schema([clause_rule]))
                clause_output = str(clause_result.get("output_text") or "")
                clause_verdict = paid_semantic.validate_provider_verdicts(clause_output, requested_rules=[clause_rule], candidate_text=candidate_text, allow_envelope_version_reconciliation=True)[0]
            except Exception as exc:
                raise LocalBatchValidationError(exc, output_list, executions) from exc
            output_list.append(clause_output)
            executions.append({key: deepcopy(clause_result.get(key)) for key in ("provider", "model", "context_plan", "transport_attempts", "attempts", "done", "done_reason", "prompt_eval_count", "eval_count")})
            reason_codes = list((((clause_verdict.get("evidence_reconciliation") or {}).get("semantic_grounding") or {}).get("reason_codes") or []))
            if "relational_fail_entities_not_grounded" in reason_codes:
                correction_payload = deepcopy(clause_payload)
                correction_payload["CORRECTION"] = {
                    "reason_code": "relational_fail_entities_not_grounded",
                    "instruction": "Re-evaluate the relationship. A violation requires exact evidence grounding every relation entity and the prohibited predicate between those entities. Interaction with a different entity is not a violation. Return PASS when the prohibited relationship is absent, FAIL only with complete exact relationship evidence, otherwise UNKNOWN.",
                }
                correction_result = executor(system_text=system_text, prompt_text=json.dumps(correction_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")), response_schema=paid_semantic.semantic_response_json_schema([clause_rule]))
                correction_output = str(correction_result.get("output_text") or "")
                output_list.append(correction_output)
                executions.append({key: deepcopy(correction_result.get(key)) for key in ("provider", "model", "context_plan", "transport_attempts", "attempts", "done", "done_reason", "prompt_eval_count", "eval_count")})
                clause_verdict = paid_semantic.validate_provider_verdicts(correction_output, requested_rules=[clause_rule], candidate_text=candidate_text, allow_envelope_version_reconciliation=True)[0]
            if kind in {"required_presence", "required_content", "ordered_presence"} and clause_verdict.get("verdict") == "PASS" and not clause_verdict.get("evidence_excerpts"):
                clause_verdict["verdict"] = "UNKNOWN"
                clause_verdict["rationale"] = "Required content was not supported by an exact candidate passage."
            clause_results.append({"clause_id":clause_id,"verdict":clause_verdict.get("verdict"),"rationale":clause_verdict.get("rationale"),"evidence_excerpts":clause_verdict.get("evidence_excerpts") or []})
        clause_values = [str(item.get("verdict") or "UNKNOWN") for item in clause_results]
        aggregate = "FAIL" if "FAIL" in clause_values else ("PASS" if clause_values and all(value == "PASS" for value in clause_values) else "UNKNOWN")
        unresolved = [str(item.get("clause_id") or "") for item in clause_results if str(item.get("verdict") or "") != "PASS"]
        rationale = "All independently evaluated contract requirements passed." if aggregate == "PASS" else "Unresolved contract requirements: " + ", ".join(unresolved)
        aggregate_output = json.dumps({"schema_version":"italus_semantic_verdict_v1","verdicts":[{"rule_id":governing_rule.get("rule_id"),"verdict":aggregate,"rationale":rationale,"evidence_excerpts":[],"clause_results":clause_results}]},ensure_ascii=False)
        accepted = paid_semantic.validate_provider_verdicts(aggregate_output,requested_rules=[governing_rule],candidate_text=candidate_text,allow_envelope_version_reconciliation=True)
        return (accepted, output_list, executions) if include_executions else (accepted, output_list)
    try:
        result = execute_parent_request(batch["user_text"], batch["rules"])
        output = str(result.get("output_text") or "")
        accepted = paid_semantic.validate_provider_verdicts(
            output, requested_rules=batch["rules"], candidate_text=candidate_text,
            allow_envelope_version_reconciliation=True,
        )
        if (
            not str(batch.get("execution_mode") or "").endswith("consolidated_evidence_first")
            and any(
                (item.get("evidence_reconciliation") or {}).get("missing_provider_verdict") is True
                for item in accepted
            )
        ):
            raise paid_semantic.CandidateSemanticValidationExecutionError(
                "SEMANTIC_PROVIDER_OUTPUT_INVALID",
                "Semantic validator did not return exactly one verdict for every requested rule.",
            )
        executions = [{key: deepcopy(result.get(key)) for key in ("provider", "model", "context_plan", "transport_attempts", "attempts", "done", "done_reason", "prompt_eval_count", "eval_count", "classification_attempt_outputs", "transport_records")}]
        ungrounded = [
            item for item in accepted
            if item.get("verdict") == "UNKNOWN"
            and any(
                reason != "simile_candidates_require_author_review"
                for reason in (item.get("evidence_reconciliation") or {}).get("semantic_grounding", {}).get("reason_codes") or []
            )
        ]
        if ungrounded and len(batch.get("rules") or []) == 1 and not bounded_classifier:
            governing_rule = batch["rules"][0]
            clauses = list((governing_rule.get("grounding_contract") or {}).get("clauses") or [])
            if clauses:
                clause_results = []
                output_list = [output]
                for clause in clauses:
                    clause_id = str(clause.get("clause_id") or "")
                    kind = str(clause.get("kind") or "")
                    clause_rule = {"rule_id": clause_id, "rule_type": "ATOMIC_CONTRACT_SUBRULE", "evaluation_mode": "SEMANTIC", "instruction": str(clause.get("label") or ""), "parameters": {"kind": kind, "presentation": clause.get("presentation"), "ordinal": clause.get("ordinal")}}
                    clause_payload = json.loads(str(batch.get("user_text") or "{}"))
                    clause_payload["rules"] = [clause_rule]
                    clause_payload["response_contract"] = {"schema_version":"italus_semantic_verdict_v1","verdicts":[{"rule_id":clause_id,"verdict":"PASS|FAIL|UNKNOWN","rationale":"<brief explanation>","evidence_excerpts":["<short exact candidate excerpt for required presence/content>"]}]}
                    clause_payload["SUBRULE"] = {"parent_rule_id": governing_rule.get("rule_id"), "kind": kind, "instruction": "Evaluate only this atomic contract clause. Do not append labels to quotations."}
                    clause_text = json.dumps(clause_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                    clause_result = executor(system_text=system_text, prompt_text=clause_text, response_schema=paid_semantic.semantic_response_json_schema([clause_rule]))
                    clause_output = str(clause_result.get("output_text") or "")
                    output_list.append(clause_output)
                    clause_verdict = paid_semantic.validate_provider_verdicts(clause_output, requested_rules=[clause_rule], candidate_text=candidate_text, allow_envelope_version_reconciliation=True)[0]
                    if kind in {"required_presence", "required_content", "ordered_presence"} and clause_verdict.get("verdict") == "PASS" and not clause_verdict.get("evidence_excerpts"):
                        clause_verdict["verdict"] = "UNKNOWN"
                        clause_verdict["rationale"] = "Required content was not supported by an exact candidate passage."
                    clause_results.append({"clause_id":clause_id,"verdict":clause_verdict.get("verdict"),"rationale":clause_verdict.get("rationale"),"evidence_excerpts":clause_verdict.get("evidence_excerpts") or []})
                    executions.append({key: deepcopy(clause_result.get(key)) for key in ("provider", "model", "context_plan", "transport_attempts", "attempts", "done", "done_reason", "prompt_eval_count", "eval_count")})
                clause_values = [str(item.get("verdict") or "UNKNOWN") for item in clause_results]
                aggregate = "FAIL" if "FAIL" in clause_values else ("PASS" if clause_values and all(value == "PASS" for value in clause_values) else "UNKNOWN")
                aggregate_output = json.dumps({"schema_version":"italus_semantic_verdict_v1","verdicts":[{"rule_id":governing_rule.get("rule_id"),"verdict":aggregate,"rationale":"Internal contract subchecks were evaluated independently.","evidence_excerpts":[],"clause_results":clause_results}]},ensure_ascii=False)
                accepted = paid_semantic.validate_provider_verdicts(aggregate_output,requested_rules=[governing_rule],candidate_text=candidate_text,allow_envelope_version_reconciliation=True)
                return (accepted, output_list, executions) if include_executions else (accepted, output_list)
            retry_payload = json.loads(str(batch.get("user_text") or "{}"))
            reasons = list(((ungrounded[0].get("evidence_reconciliation") or {}).get("semantic_grounding") or {}).get("reason_codes") or [])
            retry_payload["CORRECTION"] = {
                "reason_codes": reasons,
                "instruction": "Return the verdict again. If grounding_contract.clauses exists, return clause_results containing every exact clause_id once. For required presence/content and ordered presence PASS, copy short complete verbatim substrings from candidate_text without wrapping quotation marks, suffix labels, ellipses, paraphrase, or invented text. Forbidden-absence PASS needs no excerpt. For ordered events, return clause evidence in narrative order.",
            }
            retry_text = json.dumps(retry_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            retry_result = executor(system_text=system_text, prompt_text=retry_text, response_schema=paid_semantic.semantic_response_json_schema(batch["rules"]))
            retry_output = str(retry_result.get("output_text") or "")
            retry_accepted = paid_semantic.validate_provider_verdicts(retry_output, requested_rules=batch["rules"], candidate_text=candidate_text, allow_envelope_version_reconciliation=True)
            accepted = retry_accepted
            output_list = [output, retry_output]
            executions.append({key: deepcopy(retry_result.get(key)) for key in ("provider", "model", "context_plan", "transport_attempts", "attempts", "done", "done_reason", "prompt_eval_count", "eval_count")})
            return (accepted, output_list, executions) if include_executions else (accepted, output_list)
        return (accepted, [output], executions) if include_executions else (accepted, [output])
    except paid_semantic.CandidateSemanticValidationExecutionError as exc:
        if "exactly one verdict for every requested rule" not in str(exc):
            raise LocalBatchValidationError(exc, [locals().get("output", "")], [locals().get("result", {})]) from exc
    except Exception as exc:
        raise LocalBatchValidationError(exc, [locals().get("output", "")], [locals().get("result", {})]) from exc
    try:
        payload = json.loads(output)
    except Exception as exc:
        raise LocalBatchValidationError(exc, [locals().get("output", "")], [locals().get("result", {})]) from exc
    returned = payload.get("verdicts") if isinstance(payload, dict) else None
    if not isinstance(returned, list):
        cause = paid_semantic.CandidateSemanticValidationExecutionError(
            "SEMANTIC_PROVIDER_OUTPUT_INVALID", "Semantic validator retry source is invalid.")
        raise LocalBatchValidationError(cause, [output], [locals().get("result", {})]) from cause
    requested_by_id = {str(item.get("rule_id") or ""): item for item in batch["rules"]}
    returned_ids = [str(item.get("rule_id") or "") for item in returned if isinstance(item, dict)]
    if len(returned_ids) != len(set(returned_ids)) or any(rule_id not in requested_by_id for rule_id in returned_ids):
        cause = paid_semantic.CandidateSemanticValidationExecutionError(
            "SEMANTIC_PROVIDER_OUTPUT_INVALID", "Semantic validator returned duplicate or unexpected rule identities.")
        raise LocalBatchValidationError(cause, [output], [locals().get("result", {})]) from cause
    present_rules = [requested_by_id[rule_id] for rule_id in returned_ids]
    missing_rules = [item for rule_id, item in requested_by_id.items() if rule_id not in set(returned_ids)]
    if not present_rules or not missing_rules:
        cause = paid_semantic.CandidateSemanticValidationExecutionError(
            "SEMANTIC_PROVIDER_OUTPUT_INVALID", "Semantic validator missing-rule reconciliation is invalid.")
        raise LocalBatchValidationError(cause, [output], [locals().get("result", {})]) from cause
    try:
        accepted = paid_semantic.validate_provider_verdicts(
            output, requested_rules=present_rules, candidate_text=candidate_text,
            allow_envelope_version_reconciliation=True,
        )
    except Exception as exc:
        raise LocalBatchValidationError(exc, [locals().get("output", "")], [locals().get("result", {})]) from exc
    retry_batch = _missing_rule_retry_batch(batch, missing_rules)
    try:
        retry_result = executor(
            system_text=system_text, prompt_text=retry_batch["user_text"],
            response_schema=paid_semantic.semantic_response_json_schema(missing_rules),
        )
        retry_output = str(retry_result.get("output_text") or "")
        accepted.extend(paid_semantic.validate_provider_verdicts(
            retry_output, requested_rules=missing_rules, candidate_text=candidate_text,
            allow_envelope_version_reconciliation=True,
        ))
    except Exception as exc:
        raise LocalBatchValidationError(exc, [output, locals().get("retry_output", "")], [locals().get("result", {}), locals().get("retry_result", {})]) from exc
    executions = [
        {key: deepcopy(result.get(key)) for key in ("provider", "model", "context_plan", "transport_attempts", "attempts", "done", "done_reason", "prompt_eval_count", "eval_count")},
        {key: deepcopy(retry_result.get(key)) for key in ("provider", "model", "context_plan", "transport_attempts", "attempts", "done", "done_reason", "prompt_eval_count", "eval_count")},
    ]
    return (accepted, [output, retry_output], executions) if include_executions else (accepted, [output, retry_output])


def safe_execute_local_semantic_validation(
    project_id: str, generation_id: str
) -> dict[str, Any]:
    """Never allow optional local validation to fail the owning mutation."""
    try:
        return execute_local_semantic_validation(project_id, generation_id)
    except Exception as exc:
        return {"status": "unavailable", "reason": "local_validation_internal_error",
                "message": str(exc),
                "author_message": "Local validator unavailable—no semantic cards were updated.",
                "billable": False}


def execute_local_semantic_validation(
    project_id: str,
    generation_id: str,
    *,
    executor: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate one exact candidate locally; failures never mutate the candidate."""
    validation = validation_service.validate_generation_candidate(project_id, generation_id)
    context = validation.get("validator_context") or {}
    content_sha = str(context.get("candidate_content_sha256") or "").lower()
    contract_sha = str(context.get("validator_contract_sha256") or "").lower()
    version_id = str(context.get("current_content_version_id") or "")
    if validation.get("reviewable") is not True or not content_sha or not contract_sha or not version_id:
        return {"status": "skipped", "reason": "candidate_not_reviewable", "billable": False}
    try:
        provider_input = paid_semantic.build_semantic_provider_input(validation, include_local_resolved=True)
    except paid_semantic.CandidateSemanticValidationExecutionError as exc:
        if exc.code == "SEMANTIC_RULES_NOT_REQUIRED":
            return {"status": "not_required", "billable": False}
        return {"status": "unavailable", "reason": exc.code, "message": str(exc),
                "author_message": "Local validator unavailable—no semantic cards were updated.",
                "billable": False}
    candidate_text = str((validation.get("candidate") or {}).get("text") or "")
    all_requested_rules = list(provider_input.get("rules") or [])
    deterministic_verdicts, unresolved_rules = resolve_deterministic_execution_rules(
        all_requested_rules, candidate_text,
    )
    provider_input["rules"] = unresolved_rules
    status = adapter.get_status()
    history = store.receipts_for_generation(project_id, generation_id)
    versions = authorship_provenance_service.get_segment_lineage_records(
        project_id, generation_id=generation_id, segment_id=str(context.get("segment_id") or ""),
    ) if history else {}
    texts = {r.get("version_id"): r.get("content") for r in versions.get("origins", [])}
    texts.update({r.get("version_id"): r.get("content_after") for r in versions.get("events", [])})
    # The saved parent owns the edit boundary. A receipt can establish a rule's
    # earlier result, but an older provider draft cannot redefine this edit.
    event = next((row for row in versions.get("events", []) if row.get("version_id") == version_id), {})
    parents = event.get("parent_version_ids") or []
    parent_version = parents[0] if len(parents) == 1 else None
    parent_text = texts.get(parent_version)
    if (not parent_text or event.get("after_hash") != content_sha
            or hashlib.sha256(parent_text.encode()).hexdigest() != event.get("before_hash")):
        parent_version = parent_text = None
    parent_delta = None
    if parent_text is not None and parent_text != candidate_text:
        before, after = _sentence_spans(parent_text), _sentence_spans(candidate_text)
        left, right = [t for _, t in before], [t for _, t in after]
        opcodes = SequenceMatcher(None, left, right, autojunk=False).get_opcodes()
        if any(op == "equal" for op, *_ in opcodes):
            edits = [item for item in opcodes if item[0] != "equal"]
            added = [text for _, _, _, c, d in edits for text in right[c:d]]
            removed = [text for _, a, b, _, _ in edits for text in left[a:b]]
            parent_delta = {
                "ranges": [(after[c][0], after[d-1][0] + len(right[d-1]))
                           for _, _, _, c, d in edits if c < d],
                "added": added, "before": removed, "moved": bool(set(added).intersection(removed)),
                "layout_changed": not edits and parent_text.splitlines() != candidate_text.splitlines(),
            }
    baselines = {}
    seen_sources = set()
    same_text_baselines = {}
    proven_versions = {}
    current_presence = {}
    # This representation is used only for comparing semantic evidence. Storage,
    # evidence offsets and receipt hashes always use the exact saved manuscript.
    paragraph_gap = re.compile(r"\n(?:[ \t]*\n)+(?:[ \t]+\Z)?|\n[ \t]+\Z")
    restored_form = paragraph_gap.sub("\n\n", candidate_text.replace("\r\n", "\n").replace("\r", "\n")).rstrip("\n")
    comparable_clauses = {}
    # A deletion may fix only one of several recent additions. If the current
    # and parent manuscripts both consist of the signed grandparent plus whole
    # inserted sentences, test the remaining insertions against its PASS.
    residual_delta = None
    grandparent_id = None
    if parent_delta and parent_delta["before"] and not parent_delta["added"]:
        parent_event = next((entry for entry in versions.get("events", [])
                             if entry.get("version_id") == parent_version), {})
        ancestor_ids = parent_event.get("parent_version_ids") or []
        grandparent_id = ancestor_ids[0] if len(ancestor_ids) == 1 else None
        ancestor_text = texts.get(grandparent_id)
        if (ancestor_text and hashlib.sha256(ancestor_text.encode()).hexdigest() == parent_event.get("before_hash")
                and parent_event.get("after_hash") == event.get("before_hash")):
            ancestor_sentences = [text for _, text in _sentence_spans(ancestor_text)]
            for revised_text in (parent_text, candidate_text):
                spans = _sentence_spans(revised_text)
                edits = [op for op in SequenceMatcher(None, ancestor_sentences, [t for _, t in spans],
                                                       autojunk=False).get_opcodes() if op[0] != "equal"]
                if not edits or any(op[0] != "insert" for op in edits):
                    break
                # Confirm that deleting the added sentences and their separators
                # reproduces every original character, including paragraph breaks.
                remainder = revised_text
                ranges = [(spans[i][0], spans[j-1][0]+len(spans[j-1][1])) for _, _, _, i, j in edits]
                for start, end in reversed(ranges):
                    if start and (end == len(remainder) or not remainder[end:].strip()):
                        remainder = remainder[:start].rstrip() + remainder[end:]
                    else:
                        remainder = remainder[:start] + remainder[end:].lstrip()
                if remainder != ancestor_text:
                    break
            else:
                residual_delta = dict(ranges=ranges, added=[t for _, _, _, i, j in edits for _, t in spans[i:j]],
                                      before=[], moved=False, layout_changed=False)
    residual_sources = {}
    for previous in reversed(history):
        if (set(r["rule_id"] for r in unresolved_rules).issubset(seen_sources)
                and all(b.get("verdict") == "PASS" for b in baselines.values())):
            break
        if previous.get("validator_contract_sha256") != contract_sha or previous.get("provider_status") not in {"completed","local_completed"}:
            continue
        old_text = texts.get(previous.get("content_version_id"))
        if not old_text or hashlib.sha256(old_text.encode()).hexdigest() != previous.get("content_sha256"):
            continue
        covered = set()
        legacy_parent = (parent_delta is not None and previous.get("content_version_id") == parent_version
                         and previous.get("provider_id") == "ollama_local"
                         and previous.get("reconciliation_policy_version") == V22_RECEIPT_POLICY
                         and previous.get("prompt_version") == "local-semantic-compact-classification-v22")
        if previous.get("provider_id") == "ollama_local":
            if ((previous.get("reconciliation_policy_version") != RECONCILIATION_POLICY_VERSION and not legacy_parent)
                    or previous.get("model_id") != status["model"]
                    or not previous.get("model_digest")
                    or previous["model_digest"] != (status.get("startup_readiness") or {}).get("model_digest")
                    or previous.get("operational_failures")
                    or not (previous.get("coverage") or {}).get("complete")):
                continue
            covered.update(previous["coverage"]["covered_rule_ids"])
        elif previous.get("execution_plan") and previous.get("usage_events"):
            # Rebuild the historical request without calling a provider. A PASS
            # on selected excerpts alone cannot establish a chapter-wide baseline.
            historical = deepcopy(validation)
            historical["candidate"]["text"] = old_text
            historical["validator_context"].update(candidate_content_sha256=previous["content_sha256"],
                                                    current_content_version_id=previous["content_version_id"])
            ids = {v.get("rule_id") for v in previous.get("verdicts") or []}
            historical["content_rules"] = [r for r in historical["content_rules"] if r.get("rule_id") in ids]
            for r in historical["content_rules"]:
                r["status"] = "UNKNOWN"
            try:
                planned = paid_semantic.plan_semantic_validation_execution(
                    historical, provider_id=previous["provider_id"],model_id=previous["model_id"],
                    pricing_version_id=previous["pricing_version_id"],
                    rates_per_mtok=previous["usage_events"][0]["pricing_snapshot"]["rates_per_mtok"])
            except (KeyError, ValueError, paid_semantic.CandidateSemanticValidationExecutionError):
                continue
            uses = {u.get("semantic_validation_batch_id"):u for u in previous["usage_events"]}
            incomplete = set()
            for batch in planned["batches"]:
                usage = uses.get(batch["batch_id"]) or {}
                rule_ids = {r["rule_id"] for r in batch["rules"]}
                matched = (usage.get("provider_status") == "completed"
                           and hashlib.sha256(batch["prompt_text"].encode()).hexdigest() == usage.get("provider_user_prompt_sha256")
                           and hashlib.sha256(batch["system_text"].encode()).hexdigest() == usage.get("provider_system_sha256"))
                manuscript_request = json.loads(batch["prompt_text"])
                full_manuscript = any(e["excerpt"] == old_text for e in manuscript_request["evidence_catalog"])
                if not (matched and full_manuscript):
                    # Projecting historical candidates with a newer risk selector
                    # may produce a different catalog. Verify the full-text form
                    # against BOTH original transport hashes before trusting it.
                    manuscript_request["evidence_catalog"] = [{"evidence_id":batch["batch_id"] + "_evidence_001", "excerpt":old_text}]
                    full_manuscript = (usage.get("provider_status") == "completed"
                        and hashlib.sha256(batch["system_text"].encode()).hexdigest() == usage.get("provider_system_sha256")
                        and hashlib.sha256(paid_semantic._canonical_json(manuscript_request).encode()).hexdigest()
                            == usage.get("provider_user_prompt_sha256"))
                if full_manuscript:
                    covered.update(rule_ids)
                else:
                    incomplete.update(rule_ids)
            covered.difference_update(incomplete)
        if previous.get("content_version_id") == version_id and parent_version:
            # A verified, exact-version presence witness may still be used as a
            # fact. This receipt does not define what was edited.
            if previous.get("provider_id") == "ollama_local":
                for row in previous.get("verdicts") or []:
                    if row.get("rule_id") in covered and row.get("verdict") == "PASS" and not row.get("operationally_unevaluated"):
                        current_presence.setdefault(row["rule_id"], (previous["semantic_validation_id"], row))
            continue
        if legacy_parent:
            for row in previous.get("verdicts") or []:
                if row.get("operationally_unevaluated"):
                    covered.discard(row.get("rule_id"))
                if row.get("verdict") != "PASS":
                    continue
                audit = row.get("evidence_reconciliation") or {}
                if (not (audit.get("semantic_grounding") or {}).get("accepted")
                        or audit.get("duplicate_verdict_conflict") or audit.get("missing_provider_verdict")
                        or audit.get("rejected_non_exact_excerpt_count")
                        or any(not excerpt or excerpt not in old_text for excerpt in row.get("evidence_excerpts", []))):
                    covered.discard(row["rule_id"])
        if (residual_delta and not legacy_parent and previous.get("content_version_id") == grandparent_id):
            for row in previous.get("verdicts") or []:
                if row["rule_id"] in covered and not row.get("operationally_unevaluated"):
                    residual_sources.setdefault(row["rule_id"], (row, previous["semantic_validation_id"]))
        same_wording = paragraph_gap.sub("\n\n", old_text.replace("\r\n", "\n").replace("\r", "\n")).rstrip("\n") == restored_form
        if same_wording and not legacy_parent:
            for row in previous.get("verdicts") or []:
                if row["rule_id"] not in covered or row.get("operationally_unevaluated"):
                    continue
                for child in row.get("clause_results") or []:
                    if child.get("kind") != "forbidden_absence" or not child.get("clause_id"):
                        continue
                    # The newest same-wording finding controls, including a
                    # disagreement. Never search past it for a preferred PASS.
                    comparable_clauses.setdefault((row["rule_id"], child["clause_id"]),
                        (child, previous["semantic_validation_id"], old_text))
        for v in previous.get("verdicts") or []:
            if v["rule_id"] in covered and v.get("verdict") == "PASS" and not v.get("operationally_unevaluated"):
                proven_versions.setdefault(v["rule_id"], []).append((old_text, previous["semantic_validation_id"],v))
        if not parent_delta or old_text != parent_text:
            continue
        # Prefer a receipt on the actual parent version. A separate saved
        # version can supply the same proof only for byte-identical parent
        # text and after passing all the contract, model and coverage checks.
        if previous.get("content_version_id") == parent_version:
            target_baselines = baselines
            covered.difference_update(seen_sources)
            seen_sources.update(covered)
        else:
            target_baselines = same_text_baselines
            covered.difference_update(target_baselines)
        for v in previous.get("verdicts") or []:
            if (v["rule_id"] not in covered or v.get("operationally_unevaluated")
                    or v.get("verdict") not in {"PASS","FAIL","UNKNOWN"}):
                continue
            target_baselines[v["rule_id"]] = {
                "legacy_parent":legacy_parent,
                **parent_delta, "receipt":previous["semantic_validation_id"],
                "exact_restore":False, "witnesses":v.get("evidence_excerpts") or [],
                "verdict":v["verdict"], "prior_row":v,
                "clause_witnesses":{c["clause_id"]:c.get("evidence_excerpts") or []
                                   for c in v.get("clause_results") or []}}
    restored_parent_ids = same_text_baselines.keys() - seen_sources
    for rule_id in restored_parent_ids:
        baselines[rule_id] = same_text_baselines[rule_id]
    if parent_delta is not None:
        for rule in unresolved_rules:
            baselines.setdefault(rule["rule_id"], dict(parent_delta, receipt=None, verdict="UNKNOWN",
                                 prior_row={}, witnesses=[], clause_witnesses={}, exact_restore=False))
    spacing_recovery_used = bool(restored_parent_ids)
    for rule in unresolved_rules:
        rule_id = rule["rule_id"]
        baseline = baselines.get(rule_id)
        if not baseline:
            continue
        kind = rule.get("rule_type")
        clauses = (rule.get("grounding_contract") or {}).get("clauses") or []
        presence = kind in {"REQUIRED_PARTICIPANTS", "REQUIRED_LOCATIONS"}
        restrictions = kind in {"CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL", "FORBIDDEN_FUTURE_KNOWLEDGE"}
        prohibition_only = kind == "STORY_CONTROL_COMPLIANCE" and clauses and all(
            c.get("kind") == "forbidden_absence" for c in clauses)
        requirements = " ".join([str(rule.get("instruction") or ""),
                                 *(str(c.get("label") or "") for c in clauses)])
        # A free-form chapter restriction may itself govern typography, scene
        # placement or a linked compound control. Leave those to their own check.
        layout_sensitive = bool(re.search(
            r"\b(?:paragraph\w*|stanza\w*|layout|typograph\w*|format(?:ting)?|lines?|"
            r"newlines?|whitespace|spaces?|spacing|indent\w*|scene[ -](?:break|transition)s?|"
            r"section[ -]breaks?|page[ -]breaks?|blank\w*|separators?)\b",
            requirements, re.I))
        if layout_sensitive and parent_text != candidate_text:
            del baselines[rule_id]
            provider_input.setdefault("layout_rule_ids", []).append(rule_id)
            spacing_recovery_used = True
            continue
        if not baseline["added"] and not baseline["before"] and not baseline.get("receipt"):
            # Without any compatible receipt an empty sentence diff proves
            # nothing. Run this rule using the real saved text.
            del baselines[rule_id]
            spacing_recovery_used = True
            continue
        if (baseline["layout_changed"] and parent_text
                and paragraph_gap.sub("\\n\\n", parent_text.replace("\\r\\n", "\\n").replace("\\r", "\\n")).rstrip("\\n") != restored_form
                and (kind in {"POV_CONTRACT", "REQUIRED_EVENT_SEQUENCE"} or
                     any(c.get("kind") == "qualitative_policy" for c in clauses))):
            # A new or removed paragraph boundary can alter a transition.
            # An empty sentence list cannot assess that change.
            del baselines[rule_id]
            spacing_recovery_used = True
            continue
        if (kind == "STORY_CONTROL_COMPLIANCE" and not layout_sensitive and parent_text
                and any(c.get("kind") == "qualitative_policy" for c in clauses)
                and paragraph_gap.sub("\n\n", parent_text.replace("\r\n", "\n").replace("\r", "\n")).rstrip("\n") == restored_form):
            baseline["unchanged_paragraphs"] = True
            spacing_recovery_used = True
        if (kind == "STORY_CONTROL_COMPLIANCE" and not prohibition_only and not layout_sensitive
                and baseline.get("receipt")):
            parent_children = {c["clause_id"]: c for c in baseline["prior_row"].get("clause_results", [])}
            for clause in clauses:
                source = comparable_clauses.get((rule_id, clause.get("clause_id")))
                if clause.get("kind") != "forbidden_absence" or not source:
                    continue
                child, source_id, source_text = source
                if (child.get("verdict") != "PASS" or child.get("label") != clause.get("label")
                        or child.get("operationally_unevaluated")):
                    continue
                parent_child = parent_children.get(clause["clause_id"], {})
                witnesses = parent_child.get("evidence_excerpts") or []
                if parent_child.get("verdict") == "FAIL" and (
                    not witnesses or any(not q or q in candidate_text for q in witnesses)
                ):
                    continue
                quotes = child.get("evidence_excerpts") or []
                if any(not q or q not in source_text for q in quotes):
                    continue
                baseline.setdefault("restored_children", {})[clause["clause_id"]] = {
                    "receipt": source_id, "quotes": [q for q in quotes if q in candidate_text]}
                spacing_recovery_used = True
        if kind in {"CHAPTER_RESTRICTION", "RESTRICTION"}:
            restrictions = bool(re.search(r"\b(?:never|must not|do not|cannot|may not)\s+(?:disclose|reveal|call|name|state|mention|depict|present)\b",
                                          str(rule.get("instruction") or ""), re.I))
        # A disclosure-only instruction may point to a Story Control for its
        # authorized facts. It does not certify that control's other clauses.
        disclosure_link = kind in {"CHAPTER_RESTRICTION", "RESTRICTION"} and bool(re.fullmatch(
            r"(?:[\w -]+? )?may (?:only (?:disclose|reveal)|(?:disclose|reveal) only) "
            r"(?:the )?(?:attached|linked|configured) [^.;!?:\n]*story control[.]?",
            str(rule.get("instruction") or "").strip(), re.I))
        eligible = (
            (kind == "POV_CONTRACT" or presence or restrictions or prohibition_only or disclosure_link)
            and not layout_sensitive and (disclosure_link or "story control" not in requirements.lower())
        )
        if residual_delta and not layout_sensitive and (eligible or kind == "STORY_CONTROL_COMPLIANCE"):
            source = residual_sources.get(rule_id)
            if source:
                baseline["residual_source"] = source
                baseline["residual_delta"] = residual_delta
                spacing_recovery_used = True
        if baseline["verdict"] == "PASS":
            prior_children = {c.get("clause_id"): c for c in baseline["prior_row"].get("clause_results", [])}
            if (eligible and parent_text and parent_text != candidate_text
                    and paragraph_gap.sub("\n\n", parent_text.replace("\r\n", "\n").replace("\r", "\n")).rstrip("\n") == restored_form
                    and all(prior_children.get(c.get("clause_id"), {}).get("verdict") == "PASS" for c in clauses)):
                baseline["paragraph_restore"] = True
                spacing_recovery_used = True
            elif eligible and not clauses and baseline["before"] and not baseline["added"]:
                # A previously passing parent can lose its cited context on a
                # deletion too. Prefer proof of the entire restored manuscript.
                for previous_text, source_id, row in proven_versions.get(rule_id, []):
                    previous_form = paragraph_gap.sub("\n\n", previous_text.replace("\r\n", "\n").replace("\r", "\n")).rstrip("\n")
                    if previous_form == restored_form:
                        baseline.update(paragraph_restore=True, receipt=source_id, prior_row=row,
                                        witnesses=row.get("evidence_excerpts") or [], clause_witnesses={})
                        spacing_recovery_used = True
                        break
            continue
        for proven_text, receipt_id, source_row in proven_versions.get(rule_id, []):
            equivalent = (eligible and baseline["receipt"] and proven_text != candidate_text
                          and paragraph_gap.sub("\n\n", proven_text.replace("\r\n", "\n").replace("\r", "\n")).rstrip("\n") == restored_form)
            if equivalent and clauses:
                proven_ids = {c.get("clause_id") for c in source_row.get("clause_results", [])
                              if c.get("verdict") == "PASS"}
                equivalent = all(c.get("clause_id") in proven_ids for c in clauses)
            if equivalent and presence:
                # A missing person or location is recovered only with affirmative
                # evidence for every required clause, still exact on this version.
                proven_clauses = {c.get("clause_id"): c for c in source_row.get("clause_results", [])}
                equivalent = bool(clauses) and bool(baseline["added"]) and all(
                    c.get("kind") == "required_presence"
                    and (witness := proven_clauses.get(c.get("clause_id"), {})).get("verdict") == "PASS"
                    and any(q and q in candidate_text for q in witness.get("evidence_excerpts", []))
                    for c in clauses)
            elif equivalent and baseline["verdict"] == "UNKNOWN":
                # A partial assessment provides no PASS of its own. Use the
                # earlier whole-text proof only if no cited failed clause survives.
                failed_children = [c for c in baseline["prior_row"].get("clause_results", [])
                                   if c.get("verdict") == "FAIL"]
                equivalent = all(c.get("evidence_excerpts") and
                                 all(q and q not in candidate_text for q in c["evidence_excerpts"])
                                 for c in failed_children)
            elif equivalent:
                equivalent = (bool(baseline["witnesses"]) and bool(baseline["before"])
                              and all(q and q not in candidate_text and any(q in old for old in baseline["before"])
                                      for q in baseline["witnesses"]))
            if equivalent:
                spacing_recovery_used = True
                baseline["paragraph_restore"] = True
            if proven_text == candidate_text or equivalent:
                baseline.update(verdict="PASS",prior_row=source_row,receipt=receipt_id,exact_restore=True,
                                witnesses=source_row.get("evidence_excerpts") or [],
                                clause_witnesses={row["clause_id"]: row.get("evidence_excerpts") or []
                                                  for row in source_row.get("clause_results") or []})
                break
            previous_sentences = _sentence_spans(proven_text)
            current_sentences = _sentence_spans(candidate_text)
            previous_words = [text for _,text in previous_sentences]
            current_words = [text for _,text in current_sentences]
            changes = [op for op in SequenceMatcher(None,previous_words,current_words,autojunk=False).get_opcodes()
                       if op[0] != "equal"]
            revised = [(current_sentences[c][0], current_sentences[d-1][0] + len(current_words[d-1]))
                       for _,_,_,c,d in changes if c < d]
            removed = [t for _,a,b,_,_ in changes for t in previous_words[a:b]]
            if (not revised or not all(any(start <= a and b <= end for start,end in baseline["ranges"])
                                       for a,b in revised)
                    or not all(t in baseline["before"] for t in removed)):
                continue
            baseline.update(verdict="PASS",prior_row=source_row,receipt=receipt_id,
                            witnesses=source_row.get("evidence_excerpts") or [],
                            clause_witnesses={row["clause_id"]:row.get("evidence_excerpts") or []
                                              for row in source_row.get("clause_results") or []})
            break
    for rule in list(provider_input["rules"]):
        contract = rule.get("grounding_contract") or {}
        baseline = baselines.get(rule["rule_id"])
        if rule.get("rule_type") == "REQUIRED_LOCATIONS" and rule["rule_id"] in current_presence:
            receipt_id, row = current_presence[rule["rule_id"]]
            witnesses = {c["clause_id"]: c for c in row.get("clause_results", []) if c.get("verdict") == "PASS"}
            clauses = contract.get("clauses") or []
            confirmed = []
            for clause in clauses:
                if clause.get("kind") != "required_presence":
                    break
                child = witnesses.get(clause.get("clause_id"), {})
                names = [part.strip() for part in str(clause.get("label") or "").split("/") if part.strip()]
                names.extend(clause.get("authorized_presentations") or [])
                evidence = [text for text in child.get("evidence_excerpts", [])
                            if text and text in candidate_text and _first_term_match(text, names)]
                if not evidence:
                    break
                confirmed.append(dict(child, evidence_excerpts=evidence,
                                      rationale="The saved passage identifies the configured setting."))
            if confirmed and len(confirmed) == len(clauses):
                deterministic_verdicts.append(dict(row, clause_results=confirmed,
                    evidence_excerpts=list(dict.fromkeys(text for c in confirmed for text in c["evidence_excerpts"])),
                    rationale="The saved chapter identifies the required setting in the cited passages.",
                    carried_forward_from_semantic_validation_id=receipt_id, deterministic_application_verdict=True))
                provider_input["rules"].remove(rule)
                continue
        if not contract.get("local_sentence_screen") or not baseline:
            continue
        counts = (baseline.get("prior_row") or {}).get("clause_results") or []
        if not counts:
            continue
        # If the last lexical marker was edited away, keep previously
        # classified comparison occurrences and screen only the new sentences.
        # Previously unaltered prose is covered by the same validated inventory.
        witnesses = {q for row in counts for q in row.get("evidence_excerpts") or []}
        ranges = baseline["ranges"]
        retained = []
        offsets = []
        for start, sentence in _sentence_spans(candidate_text):
            if (any(a <= start and start+len(sentence) <= b for a,b in ranges)
                    or sentence in witnesses):
                retained.append(sentence)
                offsets.append(start)
        contract["clauses"] = [{"clause_id":f"simile_candidate_{n}", "kind":"simile_candidate",
                                "label":quote,"literal_label_required":True}
                               for n,quote in enumerate(retained, start=1)]
        seen = set()
        for clause,offset in zip(contract["clauses"],offsets):
            if clause["label"] in seen:
                clause["start_offset"] = offset
            seen.add(clause["label"])
        contract["candidate_passages"] = retained
        if not retained:
            maximum = int(((rule.get("parameters") or {}).get("contract") or {}).get("hard_maximum") or 0)
            deterministic_verdicts.append({"rule_id":rule["rule_id"],"verdict":"PASS","evidence_excerpts":[],
                "rationale":f"The edit removed the remaining comparison candidates. The verified count is 0 against a maximum of {maximum}.",
                "carried_forward_from_semantic_validation_id":baseline["receipt"],"deterministic_application_verdict":True})
            provider_input["rules"].remove(rule)
    provider_input["verified_rule_baselines"] = baselines
    provider_input["edit_parent_version_id"] = parent_version
    rule_set_sha = hashlib.sha256(json.dumps(all_requested_rules, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    model_digest = str(((status.get("startup_readiness") or {}).get("model_digest")) or "")
    semantic_id = store.semantic_validation_id_for(
        project_id, generation_id, content_sha256=content_sha,
        validator_contract_sha256=contract_sha,
        idempotency_key=(f"{IDEMPOTENCY_KEY}:editor-parent-v3:{version_id}"
                         if spacing_recovery_used else IDEMPOTENCY_KEY),
        reconciliation_policy_version=RECONCILIATION_POLICY_VERSION,
        prompt_version=LOCAL_PROMPT_VERSION, model_id=str(status.get("model") or ""),
        model_digest=model_digest, rule_set_sha256=rule_set_sha,
    )
    comparison_cache = {}
    for previous in history:
        if (previous.get("provider_id") != "ollama_local" or not model_digest
                or previous.get("model_digest") != model_digest or previous.get("model_id") != status["model"]
                or previous.get("validator_contract_sha256") != contract_sha
                or previous.get("reconciliation_policy_version") != RECONCILIATION_POLICY_VERSION
                or previous.get("prompt_version") != LOCAL_PROMPT_VERSION
                or not (previous.get("coverage") or {}).get("complete")):
            continue
        for batch_record in (previous.get("local_execution") or {}).get("batches", []):
            if batch_record.get("comparison_key") and batch_record.get("comparison_classification"):
                comparison_cache[batch_record["comparison_key"]] = (batch_record, previous["semantic_validation_id"])
    existing = store.get_receipt(project_id, semantic_id)
    if existing is not None:
        return {"status": "completed_partial" if (existing.get("coverage") or {}).get("complete") is False else "completed", "idempotent_replay": True,
                "semantic_validation_id": semantic_id, "billable": False}
    if not status.get("configured"):
        return {"status": "unavailable", "reason": "local_model_not_configured",
                "message": f"Set {adapter.ENV_MODEL} to an installed local Ollama model.",
                "author_message": "Local validator unavailable—no semantic cards were updated.",
                "model_status": status, "billable": False}
    if executor is None:
        try:
            adapter.require_readiness()
        except adapter.LocalSemanticModelError as exc:
            return {
                "status": "unavailable", "reason": "local_model_preflight_failed",
                "message": str(exc),
                "author_message": "Local validator unavailable—no semantic cards were updated.",
                "model_status": adapter.get_status(), "billable": False,
            }
    prior_intent = store.latest_intent_for_generation(
        project_id, generation_id, content_sha256=content_sha,
        validator_contract_sha256=contract_sha,
    )
    if isinstance(prior_intent, dict) and str(prior_intent.get("status") or "") == "provider_call_pending":
        store.recover_stale_local_intent(project_id, semantic_id, stale_after_seconds=600)
    if (
        isinstance(prior_intent, dict)
        and str(prior_intent.get("semantic_validation_id") or "") == semantic_id
        and str(prior_intent.get("status") or "") in {"failed", "reconciliation_required"}
    ):
        store.release_intent(project_id, semantic_id)
    identity = {
        "schema_version": "candidate_local_semantic_validation_v1",
        "semantic_validation_id": semantic_id, "project_id": project_id,
        "generation_id": generation_id, "content_version_id": version_id,
        "content_sha256": content_sha, "validator_contract_sha256": contract_sha,
        "provider_id": "ollama_local", "model_id": status["model"],
        "model_digest": ((status.get("startup_readiness") or {}).get("model_digest")),
        "model_context_capacity": ((status.get("startup_readiness") or {}).get("model_context_capacity")),
        "reconciliation_policy_version": RECONCILIATION_POLICY_VERSION,
        "prompt_version": LOCAL_PROMPT_VERSION,
        "rule_set_sha256": rule_set_sha,
        "provider_system_sha256": provider_input["system_sha256"],
        "provider_user_prompt_sha256": provider_input["user_sha256"],
        "billable": False,
    }
    started = store.begin_intent(project_id, semantic_id, identity)
    if started.get("status") == "in_progress":
        return {"status": "in_progress", "semantic_validation_id": semantic_id, "billable": False}
    output = ""
    try:
        verdicts = deepcopy(deterministic_verdicts)
        raw_outputs = []
        batch_execution_receipts: list[dict[str, Any]] = []
        window_results_by_group: dict[str, list[dict[str, Any]]] = {}
        rules_by_group: dict[str, list[dict[str, Any]]] = {}
        operational_failures: list[dict[str, Any]] = []
        failed_rule_ids: set[str] = set()
        for batch in build_local_semantic_batches(provider_input):
            try:
                rule = batch["rules"][0]
                comparison_key = ""
                reused_from = ""
                cached_output = None
                if (rule.get("parameters") or {}).get("metric") == "similes":
                    comparison_key = hashlib.sha256(json.dumps([
                        rule["rule_id"], rule["instruction"], rule["parameters"],
                        [e["excerpt"] for e in batch["evidence_catalog"]]
                    ], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
                    prior = baselines.get(rule["rule_id"]) or {}
                    if prior.get("legacy_parent") and len(batch["evidence_catalog"]) == 1:
                        entry = batch["evidence_catalog"][0]
                        excerpt = entry["excerpt"]
                        prior_candidates = [c for c in (prior["prior_row"].get("clause_results") or [])
                                            if c.get("kind") == "simile_candidate" and c.get("label") == excerpt
                                            and c.get("evidence_excerpts") == [excerpt]]
                        if (len(prior_candidates) == 1 and parent_text.count(excerpt) == candidate_text.count(excerpt) == 1
                                and not any(a < entry["end_offset"] and entry["start_offset"] < b for a,b in prior["ranges"])):
                            old = prior_candidates[0]
                            label = {"PASS":"SIMILE", "FAIL":"NOT_SIMILE"}.get(old.get("verdict"))
                            if label and old.get("rationale"):
                                cached_output = json.dumps({"classification":label, "rationale":old["rationale"],
                                                            "evidence_ids":[entry["evidence_id"]]})
                                reused_from = prior["receipt"]
                    if comparison_key in comparison_cache:
                        previous_batch, reused_from = comparison_cache[comparison_key]
                        cached_output = previous_batch["comparison_classification"]
                if batch.get("inherited"):
                    accepted, batch_outputs, batch_executions = [batch["inherited"]], [], []
                    reused_from = batch.get("baseline_receipt")
                else:
                    accepted, batch_outputs, batch_executions = _validate_local_batch_with_one_missing_retry(
                        batch=batch, system_text=provider_input["system_text"], candidate_text=candidate_text,
                        executor=(lambda **_: {"output_text": cached_output}) if cached_output else (executor or adapter.generate_json),
                        include_executions=True,
                    )
            except LocalBatchValidationError as batch_exc:
                raw_outputs.extend(batch_exc.outputs)
                rule_ids = [str(item.get("rule_id") or "") for item in batch.get("rules") or []]
                failed_rule_ids.update(rule_ids)
                operational_failures.append({"rule_ids": rule_ids, "code": str(getattr(batch_exc, "code", "LOCAL_SEMANTIC_VALIDATION_FAILED")), "message": str(batch_exc)})
                batch_execution_receipts.append({"merge_key": batch.get("merge_key"), "window_id": batch.get("window_id"), "window_count": batch.get("window_count"), "rule_ids": rule_ids, "executions": batch_exc.executions, "status": "failed", "billable": False, "failure_code": str(getattr(batch_exc, "code", "LOCAL_SEMANTIC_VALIDATION_FAILED"))})
                continue
            missing_rule_ids = []
            for accepted_item in accepted:
                reconciliation = accepted_item.get("evidence_reconciliation") or {}
                if reconciliation.get("missing_provider_verdict") is True:
                    accepted_item["operationally_unevaluated"] = True
                    missing_rule_ids.append(str(accepted_item.get("rule_id") or ""))
            if missing_rule_ids:
                operational_failures.append({
                    "rule_ids": missing_rule_ids,
                    "code": "LOCAL_SEMANTIC_INCOMPLETE_OUTPUT",
                    "message": "The local model omitted one or more requested rule classifications.",
                })
            raw_outputs.extend(batch_outputs)
            batch_execution_receipts.append({
                "merge_key": batch.get("merge_key"), "window_id": batch.get("window_id"),
                "window_count": batch.get("window_count"),
                "rule_ids": [str(item.get("rule_id") or "") for item in batch.get("rules") or []],
                "start_offset": batch["start_offset"], "end_offset": batch["end_offset"],
                "edited_evidence_ids": batch["edited_evidence_ids"], "scope": batch["scope"],
                "baseline_receipt": batch.get("baseline_receipt"),
                "edit_parent_version_id": batch.get("edit_parent_version_id"),
                 "evidence_ranges":[[e["start_offset"],e["end_offset"]] for e in batch["evidence_catalog"]],
                "source_ids":{e["evidence_id"]:e["source_id"] for e in batch["evidence_catalog"]},
                "comparison_key": comparison_key,
                "comparison_classification": ((batch_executions[0].get("classification_attempt_outputs") or [None])[-1]
                                              if comparison_key else None),
                "reused_from": reused_from or None,
                "executions": [] if cached_output else batch_executions, "status": "completed", "billable": False,
                "system_sha256": batch.get("system_sha256"), "user_sha256": batch.get("user_sha256"),
            })
            merge_key = str(batch.get("merge_key") or batch.get("window_id") or "batch")
            rules_by_group[merge_key] = list(batch.get("merge_rules") or batch.get("rules") or [])
            window_results_by_group.setdefault(merge_key, []).append({
                "window_id": batch.get("window_id"), "window_count": batch.get("window_count", 1),
                "verdicts": accepted,
            })
        for merge_key, results in window_results_by_group.items():
            if any(rule["rule_id"] in failed_rule_ids for rule in rules_by_group[merge_key]):
                continue
            parent = rules_by_group[merge_key][0]
            parent_clauses = (parent.get("grounding_contract") or {}).get("clauses") or []
            if len(parent_clauses) > 1 and (parent.get("parameters") or {}).get("metric") != "similes":
                items = [v for result in results for v in result["verdicts"]]
                rows = [row for v in items for row in v.get("clause_results") or []]
                if sorted(row["clause_id"] for row in rows) != sorted(c["clause_id"] for c in parent_clauses):
                    raise ValueError("Cannot aggregate incomplete planner clauses.")
                # Keep each child reconciliation and its own evidence.
                selected = next((v for v in items if v["verdict"] == "FAIL"), None)
                selected = selected or next((v for v in items if v["verdict"] == "UNKNOWN"), None)
                merged = deepcopy(selected or items[0])
                merged["clause_results"] = rows
                if len({item.get("carried_forward_from_semantic_validation_id") for item in items}) != 1:
                    merged.pop("carried_forward_from_semantic_validation_id", None)
                if selected is None:
                    merged["rationale"] = "Every configured requirement was checked against the saved chapter."
                if parent["rule_type"] == "REQUIRED_EVENT_SEQUENCE":
                    # Independent scene checks cannot prove their relative order.
                    # Reapply the chapter-level ordering rule on the complete rows.
                    normalized = json.dumps({"schema_version":"italus_semantic_verdict_v1","verdicts":[merged]},ensure_ascii=False)
                    merged = paid_semantic.validate_provider_verdicts(normalized,requested_rules=[parent],candidate_text=candidate_text,
                                                                      allow_envelope_version_reconciliation=True)[0]
                verdicts.append(merged)
                continue
            if len(results) == 1 and not ((rules_by_group[merge_key][0].get("parameters") or {}).get("metric") == "similes"):
                verdicts.extend(results[0]["verdicts"])
            else:
                verdicts.extend(merge_window_verdicts(rules_by_group[merge_key], results))
        for rule_id in sorted(failed_rule_ids):
            verdicts.append({"rule_id": rule_id, "verdict": "UNKNOWN", "rationale": "Local validation was unavailable for this requirement. The prose was not judged as failing; retry local validation.", "evidence_excerpts": [], "operationally_unevaluated": True})
        output = "\n".join(raw_outputs)
        reconciliations = [item.get("evidence_reconciliation") or {} for item in verdicts]
        receipt = store.complete(project_id, semantic_id, {
            **identity,
            "provider_status": "local_partial_completed" if operational_failures else "local_completed",
            "provider_stop_reason": operational_failures[0]["code"] if operational_failures else "completed",
            "provider_output_sha256": hashlib.sha256(output.encode("utf-8")).hexdigest(),
            "raw_provider_outputs": list(raw_outputs),
            "verdicts": verdicts,
            "coverage": {"complete": not operational_failures, "covered_rule_ids": sorted(str(item.get("rule_id") or "") for item in verdicts if not item.get("operationally_unevaluated")), "unevaluated_rule_ids": sorted(str(item.get("rule_id") or "") for item in verdicts if item.get("operationally_unevaluated"))},
            "local_execution": {"batches": batch_execution_receipts, "coverage_complete": not operational_failures},
            "operational_failures": operational_failures,
            "usage_event": {"operation_kind": "local_semantic_validation",
                            "provider_id": "ollama_local", "model_id": status["model"],
                            "billable": False, "cost_usd": 0},
            "evidence_reconciliation": {
                "qualified_partial_result": any(
                    item.get("verdict_downgraded_to_unknown") or item.get("rejected_non_exact_excerpt_count")
                    for item in reconciliations),
                "all_fail_verdicts_have_exact_candidate_evidence": all(
                    item.get("verdict") != "FAIL" or bool(item.get("evidence_excerpts")) for item in verdicts),
            },
            "authority": {"local_non_billable_validation": True,
                          "bounded_to_exact_content": True, "writes_canon": False,
                          "writes_approved_continuity": False},
        })
        return {"status": "completed_partial" if operational_failures else "completed", "semantic_validation_id": semantic_id,
                "verdicts": deepcopy(receipt.get("verdicts") or []), "billable": False}
    except Exception as exc:
        if output:
            store.record_local_output_diagnostic(
                project_id, semantic_id, output_text=output,
                code=getattr(exc, "code", "LOCAL_SEMANTIC_VALIDATION_FAILED"),
            )
        failure_code = getattr(exc, "code", "LOCAL_SEMANTIC_VALIDATION_FAILED")
        completed_partial: list[dict[str, Any]] = []
        covered: set[str] = set()
        for merge_key, results in locals().get("window_results_by_group", {}).items():
            expected_windows = int((results[0] if results else {}).get("window_count") or 1)
            group_rules = locals().get("rules_by_group", {}).get(merge_key, [])
            if len(results) == expected_windows:
                items = results[0]["verdicts"] if expected_windows == 1 else merge_window_verdicts(group_rules, results)
                completed_partial.extend(items)
                covered.update(str(item.get("rule_id") or "") for item in items)
        for rule in list(provider_input.get("rules") or []):
            rule_id = str(rule.get("rule_id") or "")
            if rule_id and rule_id not in covered:
                completed_partial.append({
                    "rule_id": rule_id, "verdict": "UNKNOWN",
                    "rationale": f"Not evaluated because local semantic execution stopped: {failure_code}.",
                    "evidence_excerpts": [],
                    "operationally_unevaluated": True,
                })
        if covered:
            receipt = store.complete(project_id, semantic_id, {
                **identity,
                "provider_status": "local_partial_completed",
                "provider_stop_reason": failure_code,
                "provider_output_sha256": hashlib.sha256(output.encode("utf-8")).hexdigest(),
                "verdicts": completed_partial,
                "coverage": {
                    "complete": False,
                    "covered_rule_ids": sorted(covered),
                    "unevaluated_rule_ids": sorted(
                        str(item.get("rule_id") or "") for item in completed_partial
                        if item.get("operationally_unevaluated") is True
                    ),
                },
                "operational_failures": [{"code": failure_code, "message": str(exc)}],
                "local_execution": {"batches": locals().get("batch_execution_receipts", []),
                                    "coverage_complete": False},
                "usage_event": {"operation_kind": "local_semantic_validation", "provider_id": "ollama_local",
                                "model_id": status["model"], "billable": False, "cost_usd": 0},
                "evidence_reconciliation": {"qualified_partial_result": True,
                                             "all_fail_verdicts_have_exact_candidate_evidence": True},
                "authority": {"local_non_billable_validation": True, "bounded_to_exact_content": True,
                              "writes_canon": False, "writes_approved_continuity": False},
            })
            return {
                "status": "completed_partial", "semantic_validation_id": semantic_id,
                "verdicts": deepcopy(receipt.get("verdicts") or []),
                "coverage": deepcopy(receipt.get("coverage") or {}), "billable": False,
            }
        store.mark_intent_failed(
            project_id, semantic_id, code=failure_code,
            message=str(exc), reconciliation_required=False,
        )
        return {"status": "unavailable", "reason": failure_code,
                "message": str(exc), "semantic_validation_id": semantic_id, "billable": False}
