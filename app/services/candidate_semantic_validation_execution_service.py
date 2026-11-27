"""Primary 45 explicit provider-backed semantic validation execution."""

from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, ROUND_UP
import hashlib
import json
import math
import re
from typing import Any, Callable

from app.services import (
    candidate_semantic_validation_store_service,
    provider_credential_service,
    provider_direct_generation_service,
    provider_execution_service,
    provider_preflight_service,
    provider_pricing_service,
    provider_usage_service,
    semantic_risk_evidence_service,
    validation_service,
)

SEMANTIC_EXECUTION_MARKER = "primary45-semantic-validation-execution-v1"
SEMANTIC_EXECUTION_SCHEMA_VERSION = "candidate_semantic_validation_execution_v1"
SEMANTIC_EXECUTION_CONTRACT_ID = "bounded_semantic_segments_v1"
SEMANTIC_MIN_OUTPUT_TOKENS = 8000
SEMANTIC_BASE_OUTPUT_TOKENS = 2000
SEMANTIC_OUTPUT_TOKENS_PER_RULE = 1200
SEMANTIC_MAX_OUTPUT_TOKENS = 32000
SEMANTIC_BATCH_MAX_RULES = 4
SEMANTIC_BATCH_MAX_CLAUSES = 8
SEMANTIC_BATCH_MAX_COMPACT_METRIC_CLAUSES = 24
SEMANTIC_BATCH_MAX_OUTPUT_TOKENS = 16000
_ELIGIBLE_MODES = {"MANUAL", "SEMANTIC"}
_VERDICTS = {"PASS", "FAIL", "UNKNOWN"}
_CHAPTER_SEMANTIC_RULE_TYPES = {
    "CHAPTER_RESTRICTION",
    "RESTRICTION",
    "REVEAL",
    "FORBIDDEN_FUTURE_KNOWLEDGE",
    "STORY_CONTROL_COMPLIANCE",
    "REQUIRED_EVENT_SEQUENCE",
    "REQUIRED_PARTICIPANTS",
    "REQUIRED_LOCATIONS",
    "POV_CONTRACT",
    "PROSE_HEURISTIC_METRIC",
    "PROSE_NARRATIVE_JUSTIFICATION",
}
_POSITIVE_PASS_EVIDENCE_RULE_TYPES = {
    "STORY_CONTROL_COMPLIANCE",
    "REQUIRED_EVENT_SEQUENCE",
    "REQUIRED_PARTICIPANTS",
    "REQUIRED_LOCATIONS",
    "POV_CONTRACT",
    "PROSE_HEURISTIC_METRIC",
    "PROSE_NARRATIVE_JUSTIFICATION",
}
_GROUNDING_STOPWORDS = {
    "a", "an", "and", "as", "at", "be", "before", "by", "chapter",
    "confirm", "current", "do", "does", "during", "every", "for", "from",
    "in", "is", "it", "not", "of", "only", "or", "required", "rule",
    "show", "text", "that", "the", "then", "this", "to", "with",
}
_RATIONALE_TOPICS = {
    "age_or_lifespan": re.compile(r"\b(?:age|aged|lifespan|longevity|immortal\w*|years?|centur\w*|final fate)\b", re.I),
    "guardian_or_succession": re.compile(r"\b(?:guardian\w*|succession\w*|founder|lineage|authority)\b", re.I),
    "connection_interpretation": re.compile(r"\b(?:telepath\w*|language|linguistic\w*|prophe\w*|remote[ -]vision|connection|coupling)\b", re.I),
}


class CandidateSemanticValidationExecutionError(RuntimeError):
    def __init__(self, code: str, message: str, *, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = str(code)
        self.details = dict(details or {})

    def to_detail(self) -> dict[str, Any]:
        return {"code": self.code, "message": str(self), "details": deepcopy(self.details)}


def semantic_response_json_schema(requested_rules: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the provider-neutral verdict contract bound to exact rule IDs."""
    rule_ids = [str(item.get("rule_id") or "") for item in requested_rules]
    if not rule_ids or any(not value for value in rule_ids) or len(set(rule_ids)) != len(rule_ids):
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_RULE_IDENTITY_INVALID",
            "Semantic response schema requires unique non-empty rule identities.",
        )
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["schema_version", "verdicts"],
        "properties": {
            "schema_version": {"type": "string", "const": "italus_semantic_verdict_v1"},
            "verdicts": {
                "type": "array", "minItems": len(rule_ids), "maxItems": len(rule_ids),
                "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["rule_id", "verdict", "rationale", "evidence_excerpts"],
                    "properties": {
                        "rule_id": {"type": "string", "enum": rule_ids},
                        "verdict": {"type": "string", "enum": ["PASS", "FAIL", "UNKNOWN"]},
                        "rationale": {"type": "string", "minLength": 1, "maxLength": 3000},
                        "evidence_excerpts": {
                            "type": "array", "maxItems": 5,
                            "items": {"type": "string", "minLength": 1, "maxLength": 800},
                        },
                    },
                },
            },
        },
    }
    if any(list((item.get("grounding_contract") or {}).get("clauses") or []) for item in requested_rules):
        schema["properties"]["verdicts"]["items"]["properties"]["clause_results"] = {"type": "array", "items": {"type": "object"}}
    return schema


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def semantic_output_token_ceiling(requested_rules: list[dict[str, Any]]) -> int:
    """Size paid semantic output for the unresolved rules in this request."""
    count = len(list(requested_rules or []))
    if count <= 0:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_RULES_NOT_REQUIRED",
            "Semantic output sizing requires at least one unresolved rule.",
        )
    requested = SEMANTIC_BASE_OUTPUT_TOKENS + count * SEMANTIC_OUTPUT_TOKENS_PER_RULE
    return min(SEMANTIC_MAX_OUTPUT_TOKENS, max(SEMANTIC_MIN_OUTPUT_TOKENS, requested))


def _semantic_batch_category(rule: dict[str, Any]) -> str:
    rule_type = str(rule.get("rule_type") or "").upper()
    if rule_type.startswith("PROSE_"):
        return "prose"
    if rule_type in {"CHAPTER_RESTRICTION", "RESTRICTION"}:
        return "chapter_restriction"
    if rule_type in {"REVEAL", "FORBIDDEN_FUTURE_KNOWLEDGE"}:
        return "reveal"
    if rule_type == "STORY_CONTROL_COMPLIANCE":
        return "story_control"
    return "chapter_execution"


def _planned_semantic_rule_batches(rules: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """Group unresolved rules without allowing one response to grow unbounded."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    ordered_categories: list[str] = []
    standalone: list[list[dict[str, Any]]] = []
    complex_buffer: list[dict[str, Any]] = []
    complex_clause_count = 0
    for rule in rules:
        clauses = list((rule.get("grounding_contract") or {}).get("clauses") or [])
        if clauses:
            clause_limit = (
                SEMANTIC_BATCH_MAX_COMPACT_METRIC_CLAUSES
                if str(rule.get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC"
                else SEMANTIC_BATCH_MAX_CLAUSES
            )
            for offset in range(0, len(clauses), clause_limit):
                segment = deepcopy(rule)
                segment.setdefault("grounding_contract", {})["clauses"] = clauses[
                    offset : offset + clause_limit
                ]
                segment["batch_segment"] = {
                    "index": offset // clause_limit + 1,
                    "count": math.ceil(len(clauses) / clause_limit),
                    "parent_rule_id": str(rule.get("rule_id") or ""),
                }
                segment_clause_count = len(segment["grounding_contract"]["clauses"])
                if str(rule.get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC":
                    standalone.append([segment])
                else:
                    if (
                        complex_buffer
                        and (
                            len(complex_buffer) >= SEMANTIC_BATCH_MAX_RULES
                            or complex_clause_count + segment_clause_count > SEMANTIC_BATCH_MAX_CLAUSES
                        )
                    ):
                        standalone.append(complex_buffer)
                        complex_buffer = []
                        complex_clause_count = 0
                    complex_buffer.append(segment)
                    complex_clause_count += segment_clause_count
            continue
        category = _semantic_batch_category(rule)
        if category not in grouped:
            grouped[category] = []
            ordered_categories.append(category)
        grouped[category].append(rule)
    if complex_buffer:
        standalone.append(complex_buffer)
    batches = list(standalone)
    for category in ordered_categories:
        values = grouped[category]
        for offset in range(0, len(values), SEMANTIC_BATCH_MAX_RULES):
            batches.append(deepcopy(values[offset : offset + SEMANTIC_BATCH_MAX_RULES]))
    return batches


def _batch_response_schema(rules: list[dict[str, Any]]) -> dict[str, Any]:
    rule_ids = [str(rule.get("rule_id") or "") for rule in rules]
    verdict_properties = {
        "rule_id": {"type": "string", "enum": rule_ids},
        "verdict": {"type": "string", "enum": ["PASS", "FAIL", "UNKNOWN"]},
        "rationale": {"type": "string"},
        "evidence_excerpts": {
            "type": "array",
            "items": {"type": "string"},
        },
    }
    required = ["rule_id", "verdict", "rationale", "evidence_excerpts"]
    clauses = [
        clause for rule in rules
        for clause in list((rule.get("grounding_contract") or {}).get("clauses") or [])
    ]
    if clauses:
        clause_ids = [str(clause.get("clause_id") or "") for clause in clauses]
        verdict_properties["clause_results"] = {
            "type": "array", "minItems": 1,
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["clause_id", "verdict", "rationale", "evidence_excerpts"],
                "properties": {
                    "clause_id": {"type": "string", "enum": clause_ids},
                    "verdict": {"type": "string", "enum": ["PASS", "FAIL", "UNKNOWN"]},
                    "rationale": {"type": "string"},
                    "evidence_excerpts": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                },
            },
        }
        required.append("clause_results")
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["schema_version", "verdicts"],
        "properties": {
            "schema_version": {"type": "string", "const": "italus_semantic_verdict_v1"},
            "verdicts": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": required,
                    "properties": verdict_properties,
                },
            },
        },
    }


def plan_semantic_validation_execution(
    validation: dict[str, Any], *, provider_id: str, model_id: str,
    pricing_version_id: str, rates_per_mtok: dict[str, Any],
) -> dict[str, Any]:
    provider_input = build_semantic_provider_input(validation, include_local_resolved=False)
    rule_batches = _planned_semantic_rule_batches(list(provider_input.get("rules") or []))
    input_rate = Decimal(str(rates_per_mtok.get("input_per_mtok") or "0"))
    output_rate = Decimal(str(rates_per_mtok.get("output_per_mtok") or "0"))
    base_request = json.loads(str(provider_input.get("user_text") or "{}"))
    batches: list[dict[str, Any]] = []
    for index, rules in enumerate(rule_batches, start=1):
        clauses = [
            clause for rule in rules
            for clause in list((rule.get("grounding_contract") or {}).get("clauses") or [])
        ]
        evidence_excerpts: list[str] = []
        compact_rules: list[dict[str, Any]] = []
        for rule in rules:
            compact_rule = deepcopy(rule)
            contract = compact_rule.get("grounding_contract") or {}
            supplied = list(contract.get("candidate_passages") or [])
            if not supplied:
                supplied = list(compact_rule.get("candidate_risk_evidence") or [])
            for excerpt in supplied:
                cleaned = str(excerpt or "").strip()
                if cleaned and cleaned not in evidence_excerpts:
                    evidence_excerpts.append(cleaned)
            compact_rule.pop("candidate_risk_evidence", None)
            compact_rule.pop("candidate_risk_details", None)
            compact_rules.append(compact_rule)
        if not evidence_excerpts:
            evidence_excerpts.append(str((validation.get("candidate") or {}).get("text") or ""))
        evidence_catalog = [
            {"evidence_id": f"batch_{index:03d}_evidence_{position:03d}", "excerpt": excerpt}
            for position, excerpt in enumerate(evidence_excerpts, start=1)
        ]
        evidence_id_by_excerpt = {
            item["excerpt"]: item["evidence_id"] for item in evidence_catalog
        }
        for compact_rule in compact_rules:
            contract = compact_rule.get("grounding_contract") or {}
            contract.pop("candidate_passages", None)
            for clause in contract.get("clauses") or []:
                label = str(clause.get("label") or "")
                if label in evidence_id_by_excerpt:
                    clause["evidence_id"] = evidence_id_by_excerpt[label]
                    clause["label"] = "Classify the referenced exact candidate passage."
        authority = base_request.get("semantic_authority") or {}
        rule_types = {str(rule.get("rule_type") or "").upper() for rule in rules}
        compact_authority: dict[str, Any] = {
            "schema_version": authority.get("schema_version"),
            "available": authority.get("available", True),
        }
        if not all(rule_type.startswith("PROSE_") for rule_type in rule_types):
            compact_authority["typed_authorized_facts"] = authority.get("typed_authorized_facts") or {}
        if rule_types.intersection({"CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL", "FORBIDDEN_FUTURE_KNOWLEDGE"}):
            compact_authority["chapter_restrictions"] = authority.get("chapter_restrictions") or []
            compact_authority["forbidden_future_knowledge"] = authority.get("forbidden_future_knowledge") or []
        if rule_types.intersection({"STORY_CONTROL_COMPLIANCE", "REQUIRED_EVENT_SEQUENCE", "REQUIRED_PARTICIPANTS", "REQUIRED_LOCATIONS", "POV_CONTRACT"}):
            compact_authority["story_controls"] = authority.get("story_controls") or []
            compact_authority["chapter_execution_contract"] = authority.get("chapter_execution_contract") or {}
        payload = {
            "schema_version": "italus_semantic_validation_batch_v1",
            "generation_id": validation.get("generation_id"),
            "rules": compact_rules,
            "semantic_authority": compact_authority,
            "evidence_catalog": evidence_catalog,
            "evidence_contract": (
                "evidence_catalog contains exact passages from the saved candidate. Cite only exact excerpts "
                "from that catalog and keep each rationale under 40 words."
            ),
            "response_contract": _batch_response_schema(rules),
        }
        prompt_text = _canonical_json(payload)
        estimated_input = math.ceil(
            len((provider_input["system_text"] + prompt_text).encode("utf-8")) / 2
        )
        maximum_output = min(
            SEMANTIC_BATCH_MAX_OUTPUT_TOKENS,
            max(
                SEMANTIC_MIN_OUTPUT_TOKENS,
                2000 + 400 * len(rules) + 250 * len(clauses),
            ),
        )
        maximum_cost = (
            Decimal(estimated_input) * input_rate
            + Decimal(maximum_output) * output_rate
        ) / Decimal(1_000_000)
        batches.append({
            "batch_id": f"batch_{index:03d}",
            "rules": rules,
            "clauses": clauses,
            "system_text": provider_input["system_text"],
            "prompt_text": prompt_text,
            "response_schema": _batch_response_schema(rules),
            "estimated_input_tokens": estimated_input,
            "maximum_output_tokens": maximum_output,
            "estimated_maximum_cost": float(maximum_cost.quantize(Decimal("0.000001"), rounding=ROUND_UP)),
        })
    total = round(sum(float(batch["estimated_maximum_cost"]) for batch in batches), 6)
    return {
        "schema_version": "italus_semantic_validation_plan_v1",
        "execution_contract_id": SEMANTIC_EXECUTION_CONTRACT_ID,
        "provider_id": str(provider_id),
        "model_id": str(model_id),
        "pricing_version_id": str(pricing_version_id),
        "rates_per_mtok": deepcopy(rates_per_mtok),
        "unresolved_rule_count": len(provider_input.get("rules") or []),
        "planned_call_count": len(batches),
        "estimated_maximum_cost": total,
        "batches": batches,
    }


def _merge_segmented_verdicts(
    verdicts: list[dict[str, Any]], expected_rules: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for verdict in verdicts:
        grouped.setdefault(str(verdict.get("rule_id") or ""), []).append(verdict)
    merged: list[dict[str, Any]] = []
    for rule in expected_rules:
        rule_id = str(rule.get("rule_id") or "")
        segments = grouped.get(rule_id) or []
        if not segments:
            raise CandidateSemanticValidationExecutionError(
                "SEMANTIC_PROVIDER_OUTPUT_INVALID",
                f"Semantic validator omitted {rule_id} from the segmented result.",
            )
        if len(segments) == 1:
            merged.append(segments[0])
            continue
        values = [str(item.get("verdict") or "UNKNOWN") for item in segments]
        final_value = "FAIL" if "FAIL" in values else (
            "PASS" if values and all(value == "PASS" for value in values) else "UNKNOWN"
        )
        excerpts: list[str] = []
        clause_results: list[dict[str, Any]] = []
        for segment in segments:
            for excerpt in segment.get("evidence_excerpts") or []:
                if excerpt not in excerpts:
                    excerpts.append(excerpt)
            clause_results.extend(deepcopy(segment.get("clause_results") or []))
        combined = deepcopy(segments[0])
        combined["verdict"] = final_value
        combined["rationale"] = (
            "All bounded semantic segments passed."
            if final_value == "PASS"
            else "One or more bounded semantic segments require correction or review."
        )
        combined["evidence_excerpts"] = excerpts[:5]
        combined["clause_results"] = clause_results
        combined["batch_segment_count"] = len(segments)
        merged.append(combined)
    return merged


def _eligible_rules(
    validation: dict[str, Any], *, include_local_resolved: bool = False
) -> list[dict[str, Any]]:
    return [
        {
            "rule_id": str(item.get("rule_id") or ""),
            "rule_type": str(item.get("rule_type") or ""),
            "evaluation_mode": str(item.get("evaluation_mode") or ""),
            "instruction": str(item.get("instruction") or item.get("message") or ""),
            "parameters": deepcopy(item.get("parameters") or {}),
        }
        for item in list(validation.get("content_rules") or [])
        if isinstance(item, dict)
        and str(item.get("evaluation_mode") or "").upper() in _ELIGIBLE_MODES
        and str(item.get("rule_type") or "").upper() in _CHAPTER_SEMANTIC_RULE_TYPES
        and (
            str(item.get("status") or "").upper() == "UNKNOWN"
            or (
                include_local_resolved
                and str((item.get("details") or {}).get("provider_id") or "")
                == "ollama_local"
            )
        )
        and str(item.get("rule_id") or "").strip()
    ]


def build_semantic_provider_input(
    validation: dict[str, Any], *, include_local_resolved: bool = False
) -> dict[str, Any]:
    context = validation.get("validator_context")
    context = context if isinstance(context, dict) else {}
    candidate = validation.get("candidate")
    candidate = candidate if isinstance(candidate, dict) else {}
    rules = _eligible_rules(validation, include_local_resolved=include_local_resolved)
    if not rules:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_RULES_NOT_REQUIRED",
            "This exact saved candidate has no unresolved narrative rules eligible for semantic validation.",
        )
    content = str(candidate.get("text") or "")
    if not content:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_CANDIDATE_EMPTY",
            "The exact saved candidate text is empty.",
        )
    semantic_authority = validation.get("semantic_authority")
    if (
        not isinstance(semantic_authority, dict)
        or semantic_authority.get("available") is False
        or not isinstance(semantic_authority.get("typed_authorized_facts"), dict)
        or not isinstance(semantic_authority.get("chapter_execution_contract"), dict)
    ):
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_AUTHORITY_MISSING",
            "Exact typed Canon and chapter execution authority are required before semantic validation spending.",
        )
    # Exact entity-grounded passages are review candidates, never automatic
    # failures. Unrelated participants and authorized chronology are excluded.
    for rule in rules:
        execution_contract = semantic_authority.get("chapter_execution_contract") or {}
        rule_type = str(rule.get("rule_type") or "").upper()
        grounding_contract: dict[str, Any] = {}
        if rule_type == "REQUIRED_PARTICIPANTS":
            grounding_contract["required_labels"] = [str(x.get("label") or "") for x in execution_contract.get("required_participant_refs") or [] if isinstance(x, dict)]
            participant_clauses = []
            closed_entity_map = []
            typed_claims = list(((semantic_authority.get("typed_authorized_facts") or {}).get("claims") or []))
            for i, participant in enumerate(execution_contract.get("required_participant_refs") or []):
                if not isinstance(participant, dict):
                    continue
                record_id = str(participant.get("record_id") or "")
                label = str(participant.get("label") or "").strip()
                presentations: list[str] = [label] if label else []
                for claim in typed_claims:
                    if not isinstance(claim, dict):
                        continue
                    subject = claim.get("subject") if isinstance(claim.get("subject"), dict) else {}
                    object_value = claim.get("object") if isinstance(claim.get("object"), dict) else {}
                    if str(subject.get("record_id") or "") != record_id:
                        continue
                    for value in (subject.get("role"), subject.get("entity_type")):
                        value = str(value or "").replace("_", " ").strip()
                        if value and value not in presentations:
                            presentations.append(value)
                    if (
                        str(claim.get("predicate") or "") in {"alias", "name", "species"}
                        and object_value.get("kind") == "literal"
                        and isinstance(object_value.get("value"), str)
                    ):
                        value = str(object_value.get("value") or "").strip()
                        if value and value not in presentations:
                            presentations.append(value)
                closed_entity_map.append({
                    "entity_id": record_id,
                    "label": label,
                    "authorized_presentations": presentations,
                })
                participant_clauses.append({
                    "clause_id": record_id or f"participant_{i}",
                    "entity_id": record_id,
                    "kind": "required_presence",
                    "label": label,
                    "presentation": "authorized_named_alias_or_semantic_identity",
                    "authorized_presentations": presentations,
                    "literal_label_required": False,
                })
            grounding_contract["clauses"] = participant_clauses
            grounding_contract["closed_entity_map"] = closed_entity_map
        elif rule_type == "REQUIRED_LOCATIONS":
            grounding_contract["required_labels"] = [str(x.get("label") or "") for x in execution_contract.get("required_location_refs") or [] if isinstance(x, dict)]
            grounding_contract["clauses"] = [{"clause_id": str(x.get("record_id") or f"location_{i}"), "kind": "required_presence", "label": str(x.get("label") or "")} for i,x in enumerate(execution_contract.get("required_location_refs") or []) if isinstance(x,dict)]
        elif rule_type == "REQUIRED_EVENT_SEQUENCE":
            event_labels = [str((x.get("event_ref") or {}).get("label") or x.get("objective") or "") for x in execution_contract.get("required_event_sequence") or [] if isinstance(x, dict)]
            grounding_contract["required_labels"] = [((re.search(r"\b\d{3,4}\b", value) or [value])[0]) for value in event_labels]
            grounding_contract["ordered"] = True
            grounding_contract["clauses"] = [{
                "clause_id": str((x.get("event_ref") or {}).get("record_id") or f"event_{i}"),
                "kind": "ordered_presence",
                "ordinal": i,
                "label": str((x.get("event_ref") or {}).get("label") or x.get("objective") or ""),
                "objective": str(x.get("objective") or ""),
                "presentation_role": str(x.get("presentation_role") or x.get("placement") or ""),
                "presentation": "authorized_scene_identity_not_literal_wording",
                "literal_label_required": False,
                "authorized_facts": [
                    deepcopy(claim) for claim in ((semantic_authority.get("typed_authorized_facts") or {}).get("claims") or [])
                    if isinstance(claim, dict) and str(((claim.get("scope") or {}).get("event_id") or "")) == str((x.get("event_ref") or {}).get("record_id") or "")
                ],
            } for i,x in enumerate(execution_contract.get("required_event_sequence") or []) if isinstance(x,dict)]
        elif rule_type == "POV_CONTRACT":
            grounding_contract["pov_contract"] = deepcopy(execution_contract.get("pov_contract") or {})
        elif rule_type == "STORY_CONTROL_COMPLIANCE":
            controls = [x for x in semantic_authority.get("story_controls") or [] if isinstance(x,dict) and str(x.get("control_id") or "") in str(rule.get("rule_id") or "")]
            control = controls[0] if controls else {}
            required = list(control.get("required_assertions") or [])
            if not required:
                required = [str(control.get("instruction") or rule.get("instruction") or "")]
            clauses = [{"clause_id": f"required_{i+1}", "kind": "required_content", "label": str(value)} for i,value in enumerate(required) if str(value).strip()]
            typed_claims = list(((semantic_authority.get("typed_authorized_facts") or {}).get("claims") or []))
            participant_refs = [item for item in execution_contract.get("required_participant_refs") or [] if isinstance(item, dict)]
            for i, value in enumerate(control.get("forbidden_assertions") or []):
                assertion = str(value or "").strip()
                if not assertion:
                    continue
                relation_entities = []
                for participant in participant_refs:
                    label = str(participant.get("label") or "").strip()
                    if not label or not re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", assertion, re.I):
                        continue
                    record_id = str(participant.get("record_id") or "")
                    presentations = []
                    for claim in typed_claims:
                        if not isinstance(claim, dict):
                            continue
                        subject = claim.get("subject") if isinstance(claim.get("subject"), dict) else {}
                        object_value = claim.get("object") if isinstance(claim.get("object"), dict) else {}
                        if str(subject.get("record_id") or "") != record_id:
                            continue
                        for presentation in (subject.get("role"), subject.get("entity_type")):
                            presentation = str(presentation or "").replace("_", " ").strip()
                            if presentation and presentation not in presentations:
                                presentations.append(presentation)
                        if (
                            str(claim.get("predicate") or "") in {"alias", "name", "species"}
                            and object_value.get("kind") == "literal"
                            and isinstance(object_value.get("value"), str)
                        ):
                            presentation = str(object_value.get("value") or "").strip()
                            if presentation and presentation not in presentations:
                                presentations.append(presentation)
                    relation_entities.append({"record_id": record_id, "label": label, "authorized_presentations": presentations})
                clause = {"clause_id": f"forbidden_{i+1}", "kind": "forbidden_absence", "label": assertion}
                if len(relation_entities) >= 2:
                    clause["relation_entities"] = relation_entities
                    clause["relation_grounding_required_for_fail"] = True
                clauses.append(clause)
            weight = str(control.get("narrative_weight") or "").strip()
            if weight:
                clauses.append({"clause_id":"narrative_weight","kind":"qualitative_policy","label":weight})
            grounding_contract["clauses"] = clauses
        elif rule_type == "PROSE_HEURISTIC_METRIC" and str((rule.get("parameters") or {}).get("metric") or "") == "similes":
            contract = (rule.get("parameters") or {}).get("contract") or {}
            maximum = int(contract.get("hard_maximum") or 0)
            comparison_pattern = re.compile(
                r"[^.!?\n]*(?:\blike\b|\bas if\b|\bas though\b|\bresembl\w*\b|\bsimilar to\b|\bas\s+[^,.!?]{1,40}\s+as\b)[^.!?\n]*(?:[.!?]|$)",
                re.I,
            )
            candidates = []
            offsets = []
            for match in comparison_pattern.finditer(content):
                excerpt = match.group(0).strip()
                if excerpt and (include_local_resolved or excerpt not in candidates):
                    candidates.append(excerpt)
                    offsets.append(match.start() + len(match.group()) - len(match.group().lstrip()))
            screen_all = bool(include_local_resolved and not candidates and content.strip())
            if screen_all:
                # Screen the prose itself when marker discovery has no candidates.
                # An empty lexical inventory cannot establish the semantic count.
                candidates = [m.group().strip() for m in re.finditer(r"\S.*?(?:(?:[!?]|(?<!\.)\.(?!\.))(?=\s|$)|$)",content,re.S)]
                offsets = []
                cursor = 0
                for sentence in candidates:
                    start = content.index(sentence,cursor)
                    offsets.append(start)
                    cursor = start + len(sentence)
            grounding_contract = {
                "metric": "similes",
                "hard_maximum": maximum,
                "candidate_passages": candidates,
                "clauses": [
                    {
                        "clause_id": f"simile_candidate_{index + 1}",
                        "kind": "simile_candidate",
                        "label": excerpt,
                        "literal_label_required": True,
                    }
                    for index, excerpt in enumerate(candidates)
                ],
            }
            if include_local_resolved:
                seen = set()
                for clause, offset in zip(grounding_contract["clauses"],offsets):
                    if clause["label"] in seen:
                        clause["start_offset"] = offset
                    seen.add(clause["label"])
            if screen_all:
                grounding_contract["local_sentence_screen"] = True
        if grounding_contract:
            rule["grounding_contract"] = grounding_contract
        risk_details = semantic_risk_evidence_service.rule_risk_evidence(
            rule, content, semantic_authority=semantic_authority
        )
        # Preserve the v1 prompt field as exact strings for provider-neutral
        # compatibility; retain structured ownership/offsets alongside it.
        rule["candidate_risk_evidence"] = [str(item.get("excerpt") or "") for item in risk_details]
        rule["candidate_risk_details"] = risk_details
    system = (
        "You are an audited semantic validator for the Italus application. Evaluate only "
        "the supplied candidate text against each supplied rule. Do not invent Canon or "
        "requirements. Related passages or plausible interpretation are not proof. Return "
        "strict JSON only with schema_version='italus_semantic_verdict_v1' and verdicts. "
        "Each requested rule_id must appear exactly once. verdict must be PASS, FAIL, or "
        "UNKNOWN. The supplied semantic_authority is the only Canon and execution authority. "
        "When a rule contains grounding_contract.clauses, return clause_results with every exact clause_id once. Each clause result requires verdict, rationale, and evidence_excerpts. Required presence/content PASS needs exact candidate excerpts. Forbidden-absence PASS needs no excerpt. A Canon label identifies the planned entity or event; it is not required wording unless literal_label_required is true. Hidden names, dates, aliases, and scene labels may be represented through the clause objective, presentation role, authorized presentations, and physical narrative facts. Cite the exact presented passage rather than demanding the Canon label in prose. "
        "candidate_risk_evidence contains exact passages that must be explicitly resolved; "
        "never claim those passages are absent and never invent quotations. Use FAIL only "
        "when the supplied candidate text itself provides sufficient "
        "evidence of violation; every FAIL must include at least one verbatim evidence excerpt "
        "copied from the candidate. Use PASS only when the whole supplied text is sufficient "
        "to establish compliance. A PASS for a positive story, event, participant, location, "
        "POV, or prose-presence claim must include exact candidate excerpts supporting that "
        "claim. Negative absence restrictions may PASS without excerpts, but the rationale "
        "must address the exact supplied rule. Never assign a named entity to an action unless "
        "the exact evidence supports that entity and action. Use UNKNOWN whenever the rule cannot be decided reliably "
        "from the supplied text and rule contract. Do not treat absence of unrelated evidence "
        "as proof. Do not output markdown or commentary outside JSON."
    )
    prompt = {
        "schema_version": "italus_semantic_validation_request_v1",
        "generation_id": str(validation.get("generation_id") or ""),
        "content_version_id": str(context.get("current_content_version_id") or ""),
        "content_sha256": str(context.get("candidate_content_sha256") or ""),
        "validator_contract_sha256": str(context.get("validator_contract_sha256") or ""),
        "rules": rules,
        "semantic_authority": deepcopy(semantic_authority),
        "candidate_text": content,
        "response_contract": {
            "schema_version": "italus_semantic_verdict_v1",
            "verdicts": [
                {
                    "rule_id": "<exact requested rule_id>",
                    "verdict": "PASS|FAIL|UNKNOWN",
                    "rationale": "<brief explanation>",
                    "evidence_excerpts": ["<verbatim candidate excerpt; required for FAIL>"],
                    "clause_results": [{"clause_id":"<exact contract clause_id>","verdict":"PASS|FAIL|UNKNOWN","rationale":"<clause explanation>","evidence_excerpts":["<exact excerpt when presence is claimed>"]}],
                }
            ],
        },
    }
    user = _canonical_json(prompt)
    return {
        "system_text": system,
        "user_text": user,
        "system_sha256": _sha256_text(system),
        "user_sha256": _sha256_text(user),
        "rules": rules,
    }


def _extract_json(
    text: str, *, allow_envelope_version_reconciliation: bool = False
) -> dict[str, Any]:
    raw = str(text or "").strip()
    if raw.startswith("```"):
        lines = raw.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        raw = "\n".join(lines).strip()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_PROVIDER_OUTPUT_INVALID",
            "Semantic validator provider output was not valid JSON.",
        ) from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("verdicts"), list):
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_PROVIDER_OUTPUT_INVALID",
            "Semantic validator output schema is invalid.",
        )
    supplied_version = payload.get("schema_version")
    if supplied_version != "italus_semantic_verdict_v1" and not allow_envelope_version_reconciliation:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_PROVIDER_OUTPUT_INVALID",
            "Semantic validator output schema is invalid.",
        )
    if supplied_version != "italus_semantic_verdict_v1":
        payload = deepcopy(payload)
        payload["schema_version"] = "italus_semantic_verdict_v1"
        payload["_envelope_reconciliation"] = {
            "schema_version_normalized": True,
            "supplied_schema_version": supplied_version,
            "required_schema_version": "italus_semantic_verdict_v1",
        }
    return payload


def validate_provider_verdicts(
    provider_output_text: str,
    *,
    requested_rules: list[dict[str, Any]],
    candidate_text: str,
    allow_envelope_version_reconciliation: bool = False,
) -> list[dict[str, Any]]:
    payload = _extract_json(
        provider_output_text,
        allow_envelope_version_reconciliation=allow_envelope_version_reconciliation,
    )
    envelope_reconciliation = payload.pop("_envelope_reconciliation", {
        "schema_version_normalized": False,
        "supplied_schema_version": "italus_semantic_verdict_v1",
        "required_schema_version": "italus_semantic_verdict_v1",
    })
    items = payload.get("verdicts")
    if not isinstance(items, list):
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_PROVIDER_OUTPUT_INVALID",
            "Semantic validator output verdicts must be a list.",
        )
    expected = [str(item.get("rule_id") or "") for item in requested_rules]
    requested_by_id = {str(item.get("rule_id") or ""): item for item in requested_rules}
    grouped: dict[str, list[dict[str, Any]]] = {rule_id: [] for rule_id in expected}
    unexpected_verdicts_discarded = 0
    for raw in items:
        if not isinstance(raw, dict):
            raise CandidateSemanticValidationExecutionError(
                "SEMANTIC_PROVIDER_OUTPUT_INVALID",
                "Semantic validator verdict entries must be objects.",
            )
        supplied_rule_id = str(raw.get("rule_id") or "").strip()
        if supplied_rule_id not in grouped:
            unexpected_verdicts_discarded += 1
            continue
        grouped[supplied_rule_id].append(raw)
    normalized_items: list[dict[str, Any]] = []
    for rule_id in expected:
        duplicates = grouped[rule_id]
        if not duplicates:
            normalized_items.append({
                "rule_id": rule_id,
                "verdict": "UNKNOWN",
                "rationale": "The local semantic model did not return a verdict for this chapter-planning requirement.",
                "evidence_excerpts": [],
                "_missing_provider_verdict": True,
                "_duplicate_verdict_count": 0,
            })
            continue
        statuses = {str(item.get("verdict") or "").strip().upper() for item in duplicates}
        if len(statuses) != 1:
            normalized_items.append({
                "rule_id": rule_id,
                "verdict": "UNKNOWN",
                "rationale": "The local semantic model returned conflicting verdicts for this chapter-planning requirement.",
                "evidence_excerpts": [],
                "_duplicate_verdict_count": len(duplicates),
                "_duplicate_verdict_conflict": True,
            })
            continue
        merged = deepcopy(duplicates[0])
        merged_evidence: list[Any] = []
        for duplicate in duplicates:
            for value in list(duplicate.get("evidence_excerpts") or []):
                if value not in merged_evidence:
                    merged_evidence.append(value)
        merged["evidence_excerpts"] = merged_evidence[:5]
        merged["_duplicate_verdict_count"] = len(duplicates)
        normalized_items.append(merged)
    items = normalized_items
    seen: set[str] = set()
    cleaned: list[dict[str, Any]] = []
    for raw in items:
        if not isinstance(raw, dict):
            raise CandidateSemanticValidationExecutionError(
                "SEMANTIC_PROVIDER_OUTPUT_INVALID",
                "Semantic validator verdict entries must be objects.",
            )
        rule_id = str(raw.get("rule_id") or "").strip()
        if rule_id not in expected or rule_id in seen:
            raise CandidateSemanticValidationExecutionError(
                "SEMANTIC_PROVIDER_OUTPUT_INVALID",
                "Semantic validator returned missing, duplicate, or unexpected rule identity.",
            )
        seen.add(rule_id)
        verdict = str(raw.get("verdict") or "").strip().upper()
        if verdict not in _VERDICTS:
            raise CandidateSemanticValidationExecutionError(
                "SEMANTIC_PROVIDER_OUTPUT_INVALID",
                f"Semantic validator returned invalid verdict for {rule_id}.",
            )
        rationale = str(raw.get("rationale") or "").strip()
        if not rationale or len(rationale) > 3000:
            raise CandidateSemanticValidationExecutionError(
                "SEMANTIC_PROVIDER_OUTPUT_INVALID",
                f"Semantic validator rationale is invalid for {rule_id}.",
            )
        excerpts_raw = raw.get("evidence_excerpts")
        excerpts_raw = excerpts_raw if isinstance(excerpts_raw, list) else []
        excerpts: list[str] = []
        rejected_excerpt_count = 0
        for value in excerpts_raw[:5]:
            excerpt = str(value or "").strip()
            quote_pairs = {'"': '"', "'": "'", "“": "”", "‘": "’"}
            if len(excerpt) >= 2 and quote_pairs.get(excerpt[0]) == excerpt[-1]:
                excerpt = excerpt[1:-1].strip()
            if not excerpt or len(excerpt) > 800:
                rejected_excerpt_count += 1
                continue
            if excerpt not in candidate_text:
                rejected_excerpt_count += 1
                continue
            excerpts.append(excerpt)
        original_verdict = verdict
        requested_rule = requested_by_id.get(rule_id) or {}
        missing_provider_verdict = raw.get("_missing_provider_verdict") is True
        duplicate_verdict_count = int(raw.get("_duplicate_verdict_count") or 1)
        duplicate_verdict_conflict = raw.get("_duplicate_verdict_conflict") is True
        rule_type = str(requested_rule.get("rule_type") or "").strip().upper()
        instruction = str(requested_rule.get("instruction") or "")
        grounding_reasons: list[str] = []
        grounding_application_override = False
        clause_results_clean: list[dict[str, Any]] = []
        expected_clauses = list((requested_rule.get("grounding_contract") or {}).get("clauses") or [])
        supplied_clauses = raw.get("clause_results") if isinstance(raw.get("clause_results"), list) else []
        if verdict == "PASS" and expected_clauses and not supplied_clauses:
            grounding_reasons.append("contract_clause_results_required")
        if expected_clauses and supplied_clauses:
            supplied_by_id = {str(x.get("clause_id") or ""): x for x in supplied_clauses if isinstance(x,dict)}
            clause_offsets: list[int] = []
            for expected_clause in expected_clauses:
                clause_id = str(expected_clause.get("clause_id") or "")
                supplied = supplied_by_id.get(clause_id) or {}
                clause_verdict = str(supplied.get("verdict") or "UNKNOWN").upper()
                clause_evidence: list[str] = []
                for value in list(supplied.get("evidence_excerpts") or [])[:5]:
                    value = str(value or "").strip()
                    pairs={'"':'"',"'":"'","“":"”","‘":"’"}
                    if len(value)>=2 and pairs.get(value[0])==value[-1]: value=value[1:-1].strip()
                    if value and len(value)<=800 and value in candidate_text: clause_evidence.append(value)
                kind = str(expected_clause.get("kind") or "")
                reconciliation_source = "semantic_provider"
                # Exact configured entity labels are closed-world identity
                # facts owned by Italus. A local model cannot turn an explicit
                # participant occurrence into UNKNOWN merely by overlooking it.
                if kind == "required_presence":
                    label = str(expected_clause.get("label") or "").strip()
                    label_match = (
                        re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", candidate_text, re.I)
                        if label else None
                    )
                    if label_match is not None and clause_verdict != "FAIL":
                        exact_label = candidate_text[label_match.start():label_match.end()]
                        clause_verdict = "PASS"
                        clause_evidence = [exact_label]
                        reconciliation_source = "deterministic_exact_entity_label"
                if clause_verdict == "PASS" and kind in {"required_presence","required_content","ordered_presence"} and not clause_evidence:
                    clause_verdict = "UNKNOWN"
                if kind == "ordered_presence" and clause_evidence:
                    clause_offsets.append(candidate_text.find(clause_evidence[0]))
                clause_results_clean.append({"clause_id":clause_id,"kind":kind,"label":str(expected_clause.get("label") or ""),"verdict":clause_verdict,"rationale":str(supplied.get("rationale") or "").strip(),"evidence_excerpts":clause_evidence,"reconciliation_source":reconciliation_source})
            if clause_offsets and clause_offsets != sorted(clause_offsets):
                for item in clause_results_clean:
                    if item["kind"]=="ordered_presence": item["verdict"]="UNKNOWN"
            clause_verdicts=[x["verdict"] for x in clause_results_clean]
            if rule_type == "PROSE_HEURISTIC_METRIC" and str((requested_rule.get("parameters") or {}).get("metric") or "") == "similes":
                maximum = int((((requested_rule.get("parameters") or {}).get("contract") or {}).get("hard_maximum")) or 0)
                confirmed = [x for x in clause_results_clean if x["verdict"] == "PASS"]
                ambiguous = [x for x in clause_results_clean if x["verdict"] == "UNKNOWN"]
                if len(confirmed) > maximum:
                    verdict = "FAIL"
                elif len(confirmed) + len(ambiguous) <= maximum:
                    verdict = "PASS"
                else:
                    verdict = "UNKNOWN"
                    grounding_reasons.append("simile_candidates_require_author_review")
                rationale = f"Italus verified {len(confirmed)} simile(s), found {len(ambiguous)} ambiguous comparison(s), and applied the configured maximum of {maximum}."
                excerpts = []
                for clause in confirmed:
                    for value in clause["evidence_excerpts"] or [clause["label"]]:
                        if value not in excerpts: excerpts.append(value)
                grounding_application_override = verdict in {"PASS", "FAIL"}
            else:
                verdict = "FAIL" if "FAIL" in clause_verdicts else ("PASS" if clause_verdicts and all(x=="PASS" for x in clause_verdicts) else "UNKNOWN")
                excerpts=[]
                for clause in clause_results_clean:
                    for value in clause["evidence_excerpts"]:
                        if value not in excerpts: excerpts.append(value)
                grounding_application_override = verdict == "PASS"
                if verdict == "UNKNOWN": grounding_reasons.append("contract_clause_unresolved")

        # The application owns exact punctuation facts. A provider cannot claim
        # that nonexistent ellipses were narratively justified.
        if (
            rule_type == "PROSE_NARRATIVE_JUSTIFICATION"
            and "ellipsis" in instruction.casefold()
            and "..." not in candidate_text
            and "…" not in candidate_text
        ):
            verdict = "PASS"
            rationale = "No ellipses are present; narrative justification is not required."
            excerpts = []
            grounding_application_override = True

        # Negative restrictions are absence-based and do not need invented
        # quotations, but their rationale must discuss the same semantic topic.
        instruction_topics = {
            name for name, pattern in _RATIONALE_TOPICS.items()
            if pattern.search(instruction)
        }
        rationale_topics = {
            name for name, pattern in _RATIONALE_TOPICS.items()
            if pattern.search(rationale)
        }
        if (
            verdict == "PASS"
            and instruction_topics
            and not grounding_application_override
            and not expected_clauses
            and not instruction_topics.intersection(rationale_topics)
        ):
            grounding_reasons.append("rationale_topic_mismatch")

        # Positive claims need exact evidence. Exact-substring acceptance alone
        # is insufficient: evidence must also overlap the governing rule, and
        # every named entity asserted by the rationale must occur in evidence.
        if (
            verdict == "PASS"
            and rule_type in _POSITIVE_PASS_EVIDENCE_RULE_TYPES
            and not grounding_application_override
        ):
            if not excerpts:
                grounding_reasons.append("positive_pass_exact_evidence_required")
            else:
                instruction_tokens = {
                    token for token in re.findall(r"[A-Za-z][A-Za-z'-]{2,}", instruction.casefold())
                    if token not in _GROUNDING_STOPWORDS
                }
                evidence_text = " ".join(excerpts)
                evidence_tokens = set(re.findall(r"[A-Za-z][A-Za-z'-]{2,}", evidence_text.casefold()))
                overlap = instruction_tokens.intersection(evidence_tokens)
                contract = requested_rule.get("grounding_contract") or {}
                labels = [str(value or "").strip() for value in contract.get("required_labels") or [] if str(value or "").strip()]
                labels_grounded = all(label.casefold() in rationale.casefold() for label in labels)
                if rule_type == "REQUIRED_EVENT_SEQUENCE":
                    offsets = [candidate_text.find(excerpt) for excerpt in excerpts]
                    if len(offsets) < 2 or offsets != sorted(offsets):
                        grounding_reasons.append("event_evidence_out_of_order")
                    if labels and not labels_grounded:
                        grounding_reasons.append("typed_contract_not_addressed")
                elif rule_type in {"REQUIRED_PARTICIPANTS", "REQUIRED_LOCATIONS"}:
                    if labels and not labels_grounded:
                        grounding_reasons.append("typed_contract_not_addressed")
                elif rule_type == "PROSE_HEURISTIC_METRIC":
                    if not re.search(r"\b(?:count|total|maximum|limit|simile)\w*\b", rationale, re.I):
                        grounding_reasons.append("metric_rationale_missing")
                elif rule_type == "POV_CONTRACT":
                    if not re.search(r"\b(?:pov|perspective|interior|focal|omniscient|person)\b", rationale, re.I):
                        grounding_reasons.append("typed_contract_not_addressed")
                elif rule_type == "PROSE_NARRATIVE_JUSTIFICATION" and (requested_rule.get("parameters") or {}).get("metric") == "ellipses":
                    # A justified pause need not quote the instruction. Verify the
                    # actual punctuation against every occurrence in the draft.
                    occurrences = {m.start() for m in re.finditer(r"\.{3,}|…", candidate_text)}
                    grounded = set()
                    for excerpt in excerpts:
                        start = candidate_text.find(excerpt)
                        if start >= 0 and candidate_text.find(excerpt, start + 1) < 0:
                            grounded.update(start + m.start() for m in re.finditer(r"\.{3,}|…", excerpt))
                    if not occurrences or occurrences != grounded or not re.search(
                        r"\b(?:hesita|paus|trail|interrup|omis|omit|break|stammer|suspens|uncertain)\w*", rationale, re.I
                    ):
                        grounding_reasons.append("ellipsis_justification_not_grounded")
                elif len(overlap) < 2:
                    grounding_reasons.append("positive_pass_evidence_not_rule_grounded")

        if (
            verdict == "PASS"
            and rule_type == "PROSE_HEURISTIC_METRIC"
            and str((requested_rule.get("parameters") or {}).get("metric") or "") == "similes"
        ):
            maximum = int((((requested_rule.get("parameters") or {}).get("contract") or {}).get("hard_maximum")) or 0)
            stated_counts = [int(value) for value in re.findall(r"\b(\d+)\s+similes?\b", rationale, re.I)]
            rationale_claims_violation = bool(re.search(r"\b(?:violation|exceeds?|over\s+the\s+limit)\b", rationale, re.I))
            if rationale_claims_violation or any(value > maximum for value in stated_counts):
                verdict = "UNKNOWN"
                rationale = "The local classification contradicted its own simile-count explanation; Italus did not accept either claim."
                grounding_reasons.append("verdict_rationale_conflict")
                grounding_application_override = False

        # A missing required scene is independent of a prohibited disclosure.
        # Only a failed positive clause backed by the complete current prose
        # can establish this special case without matching a prohibited fact.
        complete_required_omission = any(
            c["kind"] == "required_content" and c["verdict"] == "FAIL"
            and "".join("".join(c["evidence_excerpts"]).split()) == "".join(candidate_text.split())
            for c in clause_results_clean
        )
        if verdict == "FAIL" and rule_type in {
            "CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL",
            "FORBIDDEN_FUTURE_KNOWLEDGE", "STORY_CONTROL_COMPLIANCE",
        }:
            fail_risk_details = list(requested_rule.get("candidate_risk_details") or [])
            fail_risk_excerpts = [
                str(value.get("excerpt") or "")
                for value in fail_risk_details if isinstance(value, dict)
            ]
            if not fail_risk_excerpts:
                fail_risk_excerpts = [
                    str(value or "")
                    for value in list(requested_rule.get("candidate_risk_evidence") or [])
                ]
            fail_evidence_grounded = any(
                risk and any(risk in excerpt or excerpt in risk for excerpt in excerpts)
                for risk in fail_risk_excerpts
            )
            if not fail_evidence_grounded and not complete_required_omission:
                verdict = "UNKNOWN"
                rationale = (
                    "The proposed violation was not grounded to an exact passage that matches "
                    "the prohibited predicate and entity scope of this rule."
                )
                grounding_reasons.append("fail_not_grounded_to_prohibited_predicate")
                grounding_application_override = False

        relation_entities = list((requested_rule.get("parameters") or {}).get("relation_entities") or [])
        if not relation_entities:
            for clause in expected_clauses:
                if clause.get("relation_grounding_required_for_fail") is True:
                    relation_entities.extend(list(clause.get("relation_entities") or []))
        if verdict == "FAIL" and len(relation_entities) >= 2 and not complete_required_omission:
            evidence_text = " ".join(excerpts).casefold()
            ungrounded_entities = []
            for entity in relation_entities:
                if not isinstance(entity, dict):
                    continue
                terms = [str(entity.get("label") or "")] + [str(value) for value in entity.get("authorized_presentations") or []]
                terms = [term.strip().casefold() for term in terms if len(term.strip()) >= 3]
                if not any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", evidence_text, re.I) for term in terms):
                    ungrounded_entities.append(str(entity.get("label") or entity.get("record_id") or "entity"))
            if ungrounded_entities:
                verdict = "UNKNOWN"
                rationale = "The proposed relationship violation did not ground every required entity in its exact evidence."
                grounding_reasons.append("relational_fail_entities_not_grounded")
                grounding_application_override = False
        grounding_downgraded = (
            (verdict == "PASS" and bool(grounding_reasons))
            or (
                original_verdict == "FAIL"
                and verdict == "UNKNOWN"
                and any(reason in grounding_reasons for reason in {
                    "relational_fail_entities_not_grounded",
                    "fail_not_grounded_to_prohibited_predicate",
                })
            )
        )
        if grounding_downgraded:
            verdict = "UNKNOWN"
            rationale = "Italus could not verify this requirement from exact passages in the current draft. Review the requirement and highlighted evidence before acceptance."
        risk_evidence = list(requested_rule.get("candidate_risk_details") or [])
        if not risk_evidence:
            for value in list(requested_rule.get("candidate_risk_evidence") or []):
                if isinstance(value, dict):
                    risk_evidence.append(deepcopy(value))
                    continue
                excerpt = str(value or "")
                start = candidate_text.find(excerpt)
                if excerpt and start >= 0:
                    risk_evidence.append({
                        "evidence_type": "candidate_risk_compatibility",
                        "entity": "Unresolved subject",
                        "risk_category": "semantic_restriction",
                        "matched_text": excerpt,
                        "excerpt": excerpt,
                        "start_offset": start,
                        "end_offset": start + len(excerpt),
                        "context_start_offset": start,
                        "context_end_offset": start + len(excerpt),
                    })
        pass_downgraded_for_unresolved_risk = original_verdict == "PASS" and bool(risk_evidence)
        if pass_downgraded_for_unresolved_risk:
            verdict = "UNKNOWN"
            rationale = semantic_risk_evidence_service.author_summary(requested_rule, risk_evidence)
        downgraded = verdict == "FAIL" and not excerpts
        if verdict == "FAIL" and not excerpts:
            verdict = "UNKNOWN"
            rationale = (
                "Provider proposed FAIL but supplied no exact candidate substring; "
                "the application downgraded this rule to UNKNOWN. " + rationale
            )
        author_reconciliation = None
        if pass_downgraded_for_unresolved_risk:
            author_reconciliation = {
                "status": "author_review",
                "summary": semantic_risk_evidence_service.author_summary(requested_rule, risk_evidence),
                "governing_rule": str(requested_rule.get("instruction") or ""),
                "entity": str((risk_evidence[0] if risk_evidence else {}).get("entity") or ""),
                "risk_passages": deepcopy(risk_evidence),
                "author_action": "Review or revise the highlighted passage so the restricted fact or role is not disclosed.",
                "local_reconciliation": True,
                "billable_authoring_model_called": False,
            }
        elif grounding_downgraded:
            author_reconciliation = {
                "status": "author_review",
                "summary": rationale,
                "governing_rule": instruction,
                "entity": "",
                "risk_passages": [],
                "author_action": "Review this requirement and the exact passages shown. Save and revalidate after correcting the prose if needed.",
                "local_reconciliation": True,
                "billable_authoring_model_called": False,
            }
        raw_local_classification = str(
            raw.get("raw_local_classification") or raw.get("local_classification") or ""
        )
        reconciled_local_classification = (
            "REVIEW" if pass_downgraded_for_unresolved_risk
            else str(raw.get("local_classification") or "")
        )
        cleaned.append({
            "rule_id": rule_id,
            "verdict": verdict,
            "provider_verdict": original_verdict,
            "local_classification": reconciled_local_classification,
            "raw_local_classification": raw_local_classification,
            "author_resolution_eligible": (
                pass_downgraded_for_unresolved_risk
                or raw.get("author_resolution_eligible") is True
            ),
            "entity_ids": [str(value) for value in list(raw.get("entity_ids") or []) if str(value).strip()],
            "rationale": rationale,
            "evidence_excerpts": excerpts,
            "clause_results": clause_results_clean,
            "author_reconciliation": author_reconciliation,
            "evidence_reconciliation": {
                "envelope": deepcopy(envelope_reconciliation),
                "submitted_excerpt_count": min(5, len(excerpts_raw)),
                "accepted_exact_excerpt_count": len(excerpts),
                "rejected_non_exact_excerpt_count": rejected_excerpt_count,
                "missing_provider_verdict": missing_provider_verdict,
                "duplicate_verdict_count": duplicate_verdict_count,
                "duplicate_verdict_conflict": duplicate_verdict_conflict,
                "unexpected_verdicts_discarded": unexpected_verdicts_discarded,
                "verdict_downgraded_to_unknown": downgraded,
                "pass_downgraded_for_unresolved_risk": pass_downgraded_for_unresolved_risk,
                "candidate_risk_evidence": [str(item.get("excerpt") or "") for item in risk_evidence],
                "candidate_risk_details": deepcopy(risk_evidence),
                "semantic_grounding": {
                    "accepted": not grounding_downgraded,
                    "reason_codes": list(grounding_reasons),
                    "positive_pass_evidence_required": rule_type in _POSITIVE_PASS_EVIDENCE_RULE_TYPES,
                    "application_fact_override": grounding_application_override,
                },
            },
        })
    if set(seen) != set(expected):
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_PROVIDER_OUTPUT_INVALID",
            "Semantic validator did not return exactly one verdict for every requested rule.",
        )
    order = {rule_id: index for index, rule_id in enumerate(expected)}
    cleaned.sort(key=lambda item: order[item["rule_id"]])
    return cleaned


def execute_semantic_validation(
    project_id: str,
    generation_id: str,
    *,
    idempotency_key: str,
    timeout_seconds: float = provider_direct_generation_service.DEFAULT_TIMEOUT_SECONDS,
    direct_executor: Callable[..., dict[str, Any]] | None = None,
    authorized_provider_id: str | None = None,
    authorized_model_id: str | None = None,
    authorized_pricing_version_id: str | None = None,
    authorized_maximum_cost: str | None = None,
    authorized_execution_contract_id: str | None = None,
) -> dict[str, Any]:
    if authorized_execution_contract_id != SEMANTIC_EXECUTION_CONTRACT_ID:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_EXECUTION_CONTRACT_MISMATCH",
            "The Italus server must be restarted before escalation. No provider request was sent.",
            details={
                "expected_execution_contract_id": SEMANTIC_EXECUTION_CONTRACT_ID,
                "authorized_execution_contract_id": authorized_execution_contract_id,
                "provider_call_attempted": False,
            },
        )
    validation = validation_service.validate_generation_candidate(project_id, generation_id)
    context = validation.get("validator_context") or {}
    if validation.get("reviewable") is not True:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_VALIDATION_NOT_REVIEWABLE",
            "Semantic validation requires an integrity-clean reviewable candidate.",
        )
    content_sha = str(context.get("candidate_content_sha256") or "").lower()
    contract_sha = str(context.get("validator_contract_sha256") or "").lower()
    content_version_id = str(context.get("current_content_version_id") or "")
    if not content_sha or not contract_sha or not content_version_id:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_VALIDATION_IDENTITY_MISSING",
            "Candidate semantic-validation identity is incomplete.",
        )

    provider_input = build_semantic_provider_input(
        validation, include_local_resolved=False
    )
    sem_id = candidate_semantic_validation_store_service.semantic_validation_id_for(
        project_id,
        generation_id,
        content_sha256=content_sha,
        validator_contract_sha256=contract_sha,
        idempotency_key=idempotency_key,
    )

    existing_receipt = candidate_semantic_validation_store_service.get_receipt(
        project_id, sem_id
    )
    if existing_receipt is not None:
        return {
            "status": "ok",
            "service": SEMANTIC_EXECUTION_MARKER,
            "schema_version": SEMANTIC_EXECUTION_SCHEMA_VERSION,
            "idempotent_replay": True,
            "semantic_validation_id": sem_id,
            "generation_id": generation_id,
            "verdicts": deepcopy(existing_receipt.get("verdicts") or []),
            "usage": deepcopy(existing_receipt.get("usage_event") or {}),
        }

    try:
        lineage = provider_execution_service._current_lineage(project_id)
        preflight = provider_preflight_service.run_project_provider_preflight(
            project_id,
            timeout_seconds=timeout_seconds,
        )
        provider_execution_service._validate_preflight(preflight, lineage)
    except provider_execution_service.ProviderExecutionError as exc:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_PROVIDER_SETUP_NOT_READY",
            str(exc),
            details={**dict(exc.details or {}), "provider_call_attempted": False},
        ) from exc

    try:
        api_key = provider_credential_service.resolve_api_key(lineage["provider_id"])
    except Exception as exc:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_CREDENTIAL_RESOLUTION_FAILED",
            "The backend credential could not be resolved for semantic validation.",
            details={"provider_call_attempted": False},
        ) from exc
    if not api_key:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_CREDENTIAL_RESOLUTION_FAILED",
            "The backend credential could not be resolved for semantic validation.",
            details={"provider_call_attempted": False},
        )

    try:
        pricing_result = provider_pricing_service.get_pricing_version_snapshot(
            lineage["pricing_version_id"]
        )
        pricing_snapshot = pricing_result.get("pricing") or {}
        execution_plan = plan_semantic_validation_execution(
            validation,
            provider_id=lineage["provider_id"],
            model_id=lineage["model_id"],
            pricing_version_id=lineage["pricing_version_id"],
            rates_per_mtok=pricing_snapshot.get("rates_per_mtok") or {},
        )
    except provider_pricing_service.ProviderPricingError as exc:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_PRICING_SNAPSHOT_UNAVAILABLE", str(exc),
            details={"provider_call_attempted": False},
        ) from exc
    authorization_checks = {
        "provider_id": (authorized_provider_id, execution_plan["provider_id"]),
        "model_id": (authorized_model_id, execution_plan["model_id"]),
        "pricing_version_id": (authorized_pricing_version_id, execution_plan["pricing_version_id"]),
    }
    drift = [
        key for key, (authorized, current) in authorization_checks.items()
        if authorized is not None and str(authorized) != str(current)
    ]
    if drift:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_ESCALATION_AUTHORIZATION_STALE",
            "The provider, model, or pricing changed after the escalation estimate. Refresh the estimate.",
            details={"changed_fields": drift, "provider_call_attempted": False},
        )
    if authorized_maximum_cost is not None:
        try:
            authorized_cost = Decimal(str(authorized_maximum_cost))
        except Exception as exc:
            raise CandidateSemanticValidationExecutionError(
                "SEMANTIC_ESCALATION_AUTHORIZATION_INVALID",
                "The escalation maximum-cost authorization is invalid.",
                details={"provider_call_attempted": False},
            ) from exc
        if Decimal(str(execution_plan["estimated_maximum_cost"])) > authorized_cost:
            raise CandidateSemanticValidationExecutionError(
                "SEMANTIC_ESCALATION_AUTHORIZATION_STALE",
                "The saved text now requires a higher estimated maximum cost. Review the refreshed estimate.",
                details={
                    "authorized_maximum_cost": str(authorized_cost),
                    "current_estimated_maximum_cost": str(execution_plan["estimated_maximum_cost"]),
                    "provider_call_attempted": False,
                },
            )
    max_output_tokens = sum(
        int(batch.get("maximum_output_tokens") or 0)
        for batch in execution_plan.get("batches") or []
    )

    identity = {
        "schema_version": SEMANTIC_EXECUTION_SCHEMA_VERSION,
        "semantic_validation_id": sem_id,
        "project_id": project_id,
        "generation_id": generation_id,
        "content_version_id": content_version_id,
        "content_sha256": content_sha,
        "validator_contract_sha256": contract_sha,
        "provider_id": lineage["provider_id"],
        "model_id": lineage["model_id"],
        "binding_instance_id": lineage["binding_instance_id"],
        "credential_instance_id": lineage["credential_instance_id"],
        "pricing_version_id": lineage["pricing_version_id"],
        "pricing_version_sha256": lineage["pricing_version_sha256"],
        "provider_system_sha256": provider_input["system_sha256"],
        "provider_user_prompt_sha256": provider_input["user_sha256"],
        "requested_output_token_ceiling": max_output_tokens,
        "planned_call_count": execution_plan["planned_call_count"],
        "estimated_maximum_cost": execution_plan["estimated_maximum_cost"],
        "execution_plan_sha256": _sha256_text(_canonical_json({
            "provider_id": execution_plan["provider_id"],
            "model_id": execution_plan["model_id"],
            "pricing_version_id": execution_plan["pricing_version_id"],
            "batches": [
                {
                    "batch_id": batch["batch_id"],
                    "rule_ids": [str(rule.get("rule_id") or "") for rule in batch["rules"]],
                    "maximum_output_tokens": batch["maximum_output_tokens"],
                }
                for batch in execution_plan["batches"]
            ],
        })),
    }

    try:
        started = candidate_semantic_validation_store_service.begin_intent(
            project_id, sem_id, identity
        )
    except candidate_semantic_validation_store_service.CandidateSemanticValidationStoreError as exc:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_VALIDATION_STATE_INVALID",
            str(exc),
        ) from exc
    if started.get("status") == "completed":
        receipt = started["receipt"]
        return {
            "status": "ok",
            "service": SEMANTIC_EXECUTION_MARKER,
            "schema_version": SEMANTIC_EXECUTION_SCHEMA_VERSION,
            "idempotent_replay": True,
            "semantic_validation_id": sem_id,
            "generation_id": generation_id,
            "verdicts": deepcopy(receipt.get("verdicts") or []),
            "usage": deepcopy(receipt.get("usage_event") or {}),
        }
    if started.get("status") != "started":
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_VALIDATION_IN_PROGRESS",
            "This semantic validation idempotency key already has an execution in progress.",
        )

    executor = direct_executor or provider_direct_generation_service.execute_direct_generation
    candidate_text = str((validation.get("candidate") or {}).get("text") or "")
    provider_results: list[dict[str, Any]] = []
    committed_usage_events: list[dict[str, Any]] = []
    segmented_verdicts: list[dict[str, Any]] = []
    for batch_index, batch in enumerate(execution_plan["batches"], start=1):
        try:
            provider_result = executor(
                provider_id=lineage["provider_id"],
                model_id=lineage["model_id"],
                system_text=batch["system_text"],
                prompt_text=batch["prompt_text"],
                max_output_tokens=batch["maximum_output_tokens"],
                response_schema=batch["response_schema"],
                api_key=api_key,
                timeout_seconds=timeout_seconds,
                disable_reasoning=True,
            )
        except provider_direct_generation_service.ProviderDirectGenerationError as exc:
            if committed_usage_events:
                candidate_semantic_validation_store_service.mark_intent_failed(
                    project_id, sem_id, code="SEMANTIC_PROVIDER_EXECUTION_FAILED",
                    message=str(exc), reconciliation_required=True,
                )
            else:
                candidate_semantic_validation_store_service.release_intent(project_id, sem_id)
            provider_error_message = str(
                (exc.details or {}).get("provider_error_message") or ""
            ).strip()
            message = str(exc)
            if provider_error_message:
                message = f"{message} Provider detail: {provider_error_message}"
            raise CandidateSemanticValidationExecutionError(
                "SEMANTIC_PROVIDER_EXECUTION_FAILED", message,
                details={
                    **dict(exc.details or {}),
                    "completed_segment_count": len(committed_usage_events),
                    "provider_call_attempted": True,
                    "provider_http_status": exc.http_status,
                    "provider_request_id": exc.request_id,
                },
            ) from exc

        usage = provider_result.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        usage_event = {
            "usage_event_id": f"usage_{sem_id}_{batch_index:03d}",
            "generation_id": generation_id,
            "operation_kind": "semantic_validation",
            "semantic_validation_segment": True,
            "semantic_validation_id": sem_id,
            "semantic_validation_batch_id": batch["batch_id"],
            "semantic_validation_batch_index": batch_index,
            "semantic_validation_batch_count": execution_plan["planned_call_count"],
            "provider_id": lineage["provider_id"],
            "model_id": lineage["model_id"],
            "pricing_version_id": lineage["pricing_version_id"],
            "credential_instance_id": lineage["credential_instance_id"],
            "binding_instance_id": lineage["binding_instance_id"],
            "actual_input_tokens": usage.get("actual_input_tokens"),
            "actual_output_tokens": usage.get("actual_output_tokens"),
            "cache_write_5m_tokens": usage.get("cache_write_5m_tokens", 0),
            "cache_write_1h_tokens": usage.get("cache_write_1h_tokens", 0),
            "cache_read_tokens": usage.get("cache_read_tokens", 0),
            "provider_request_id": str(provider_result.get("provider_request_id") or "").strip() or None,
            "provider_status": str(provider_result.get("provider_status") or "").strip(),
            "provider_stop_reason": str(provider_result.get("stop_reason") or "").strip() or None,
            "provider_system_sha256": _sha256_text(batch["system_text"]),
            "provider_user_prompt_sha256": _sha256_text(batch["prompt_text"]),
            "requested_output_token_ceiling": batch["maximum_output_tokens"],
            "estimated_maximum_cost_authorized": batch["estimated_maximum_cost"],
        }
        try:
            usage_result = provider_usage_service.append_usage_event(project_id, usage_event)
        except provider_usage_service.ProviderUsageError as exc:
            candidate_semantic_validation_store_service.mark_intent_failed(
                project_id, sem_id, code="SEMANTIC_USAGE_LEDGER_COMMIT_FAILED",
                message=str(exc), reconciliation_required=True,
            )
            raise CandidateSemanticValidationExecutionError(
                "SEMANTIC_USAGE_LEDGER_COMMIT_FAILED", str(exc),
                details={"semantic_validation_id": sem_id, "reconciliation_required": True},
            ) from exc
        committed = usage_result.get("event")
        committed_usage_events.append(committed if isinstance(committed, dict) else usage_event)
        provider_results.append(provider_result)

        stop_reason = str(provider_result.get("stop_reason") or "").strip().lower()
        if stop_reason in {"max_tokens", "max_output_tokens", "length", "model_context_window_exceeded"}:
            message = f"Semantic validation segment {batch_index} reached its provider token ceiling."
            candidate_semantic_validation_store_service.mark_intent_failed(
                project_id, sem_id, code="SEMANTIC_PROVIDER_OUTPUT_TRUNCATED",
                message=message, reconciliation_required=True,
            )
            raise CandidateSemanticValidationExecutionError(
                "SEMANTIC_PROVIDER_OUTPUT_TRUNCATED", message,
                details={"semantic_validation_id": sem_id, "batch_id": batch["batch_id"], "completed_segment_count": batch_index},
            )
        returned_model = str(provider_result.get("returned_model_id") or "").strip()
        if returned_model and returned_model != lineage["model_id"]:
            message = "Semantic validator returned a different model identity."
            candidate_semantic_validation_store_service.mark_intent_failed(
                project_id, sem_id, code="SEMANTIC_MODEL_IDENTITY_MISMATCH",
                message=message, reconciliation_required=True,
            )
            raise CandidateSemanticValidationExecutionError(
                "SEMANTIC_MODEL_IDENTITY_MISMATCH", message,
            )
        try:
            segmented_verdicts.extend(validate_provider_verdicts(
                str(provider_result.get("output_text") or ""),
                requested_rules=batch["rules"], candidate_text=candidate_text,
            ))
        except CandidateSemanticValidationExecutionError as exc:
            candidate_semantic_validation_store_service.mark_intent_failed(
                project_id, sem_id, code=exc.code, message=str(exc),
                reconciliation_required=True,
            )
            raise

    verdicts = _merge_segmented_verdicts(
        segmented_verdicts, list(provider_input.get("rules") or [])
    )
    committed_usage = {
        "schema_version": "semantic_validation_usage_summary_v1",
        "segment_count": len(committed_usage_events),
        "actual_input_tokens": sum(int(item.get("actual_input_tokens") or 0) for item in committed_usage_events),
        "actual_output_tokens": sum(int(item.get("actual_output_tokens") or 0) for item in committed_usage_events),
        "actual_cost": str(sum(Decimal(str(item.get("actual_cost") or "0")) for item in committed_usage_events)),
        "usage_event_ids": [str(item.get("usage_event_id") or "") for item in committed_usage_events],
    }
    provider_result = {
        "provider_request_id": None,
        "provider_status": "completed",
        "stop_reason": "end_turn",
        "output_text": _canonical_json({"verdicts": verdicts}),
    }
    reconciliations = [item.get("evidence_reconciliation") or {} for item in verdicts]
    downgraded_count = sum(1 for item in reconciliations if item.get("verdict_downgraded_to_unknown") is True)
    rejected_excerpt_count = sum(int(item.get("rejected_non_exact_excerpt_count") or 0) for item in reconciliations)
    try:
        receipt = candidate_semantic_validation_store_service.complete(
            project_id,
            sem_id,
            {
            **identity,
            "provider_request_id": provider_result.get("provider_request_id"),
            "provider_status": provider_result.get("provider_status"),
            "provider_stop_reason": provider_result.get("stop_reason"),
            "provider_output_sha256": _sha256_text(str(provider_result.get("output_text") or "")),
            "verdicts": verdicts,
            "usage_event": committed_usage,
            "usage_events": committed_usage_events,
            "execution_plan": {
                "schema_version": execution_plan["schema_version"],
                "planned_call_count": execution_plan["planned_call_count"],
                "estimated_maximum_cost": execution_plan["estimated_maximum_cost"],
                "completed_call_count": len(committed_usage_events),
                "batch_ids": [batch["batch_id"] for batch in execution_plan["batches"]],
            },
            "evidence_reconciliation": {
                "qualified_partial_result": bool(downgraded_count or rejected_excerpt_count),
                "downgraded_rule_count": downgraded_count,
                "rejected_non_exact_excerpt_count": rejected_excerpt_count,
                "all_fail_verdicts_have_exact_candidate_evidence": all(
                    item.get("verdict") != "FAIL" or bool(item.get("evidence_excerpts"))
                    for item in verdicts
                ),
            },
            "authority": {
                "semantic_provider_verdicts_are_bounded_to_exact_content": True,
                "related_passages_are_semantic_verdicts": False,
                "unknown_requires_author_resolution_or_edit": True,
                "writes_canon": False,
                "writes_approved_continuity": False,
            },
            },
        )
    except candidate_semantic_validation_store_service.CandidateSemanticValidationStoreError as exc:
        candidate_semantic_validation_store_service.mark_intent_failed(
            project_id, sem_id, code="SEMANTIC_RECEIPT_COMMIT_FAILED",
            message=str(exc), reconciliation_required=True,
        )
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_RECEIPT_COMMIT_FAILED",
            str(exc),
            details={"semantic_validation_id": sem_id, "reconciliation_required": True},
        ) from exc
    return {
        "status": "ok",
        "service": SEMANTIC_EXECUTION_MARKER,
        "schema_version": SEMANTIC_EXECUTION_SCHEMA_VERSION,
        "idempotent_replay": False,
        "semantic_validation_id": sem_id,
        "generation_id": generation_id,
        "verdicts": deepcopy(receipt.get("verdicts") or []),
        "usage": deepcopy(receipt.get("usage_event") or {}),
    }
