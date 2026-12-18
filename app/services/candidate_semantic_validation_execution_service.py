"""Primary 45 explicit provider-backed semantic validation execution."""

from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, ROUND_UP
import hashlib
import json
import math
import re
from typing import Any, Callable

from app.projects import project_loader
from app.projects.project_context import build_project_context
from app.services import (
    canon_reference_service,
    candidate_semantic_validation_store_service,
    provider_credential_service,
    provider_direct_generation_service,
    provider_execution_service,
    provider_preflight_service,
    provider_pricing_service,
    provider_usage_service,
    project_canon_service,
    semantic_risk_evidence_service,
    semantic_rule_pipeline_service,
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
    "CHAPTER_KICKOFF_REQUIREMENT",
    "CHAPTER_OBJECTIVE_REQUIREMENT",
    "CHAPTER_DIRECTION",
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
    "CHAPTER_KICKOFF_REQUIREMENT",
    "CHAPTER_OBJECTIVE_REQUIREMENT",
    "CHAPTER_DIRECTION",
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


def _batch_response_schema(
    rules: list[dict[str, Any]], evidence_ids: list[str] | None = None,
) -> dict[str, Any]:
    rule_ids = [str(rule.get("rule_id") or "") for rule in rules]
    verdict_properties = {
        "rule_id": {"type": "string", "enum": rule_ids},
        "verdict": {"type": "string", "enum": ["PASS", "FAIL", "UNKNOWN"]},
        "rationale": {"type": "string"},
        "evidence_excerpts": {
            "type": "array",
            "items": {"type": "string"},
        },
        "evidence_ids": {
            "type": "array", "maxItems": 5, "uniqueItems": True,
            "items": {"type": "string", "enum": list(evidence_ids or [])},
        },
    }
    required = ["rule_id", "verdict", "rationale", "evidence_excerpts", "evidence_ids"]
    clause_rows = [
        (str(rule.get("rule_id") or ""), clause)
        for rule in rules
        for clause in list((rule.get("grounding_contract") or {}).get("clauses") or [])
    ]
    clauses = [clause for _, clause in clause_rows]
    if clauses:
        clause_ids = [str(clause.get("clause_id") or "") for clause in clauses]
        assertion_ids = [
            f"{rule_id}:{str(clause.get('clause_id') or '')}"
            for rule_id, clause in clause_rows
        ]
        verdict_properties["clause_results"] = {
            "type": "array", "minItems": 1,
            "items": {
                "type": "object", "additionalProperties": False,
                "required": ["assertion_id", "clause_id", "verdict", "rationale", "evidence_excerpts"],
                "properties": {
                    "assertion_id": {"type": "string", "enum": assertion_ids},
                    "clause_id": {"type": "string", "enum": clause_ids},
                    "verdict": {"type": "string", "enum": ["PASS", "FAIL", "UNKNOWN"]},
                    "classification": {
                        "type": "string",
                        "enum": ["SIMILE", "NOT_SIMILE", "REVIEW"],
                    },
                    "rationale": {"type": "string"},
                    "evidence_excerpts": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "evidence_ids": {
                        "type": "array", "maxItems": 5, "uniqueItems": True,
                        "items": {"type": "string", "enum": list(evidence_ids or [])},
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
    provider_input = build_semantic_provider_input(validation, include_local_resolved=True)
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
            rule_type = str(compact_rule.get("rule_type") or "").upper()
            if rule_type == "POV_CONTRACT":
                compact_rule["instruction"] = (
                    str(compact_rule.get("instruction") or "").rstrip()
                    + " Evaluate narrative perspective only. First-person pronouns inside "
                    "quoted dialogue do not change narrative POV. A Canon, reveal, restriction, "
                    "or identity violation is not by itself a POV violation."
                )
                excluded_pov_topics = (
                    "canon", "historical", "reveal", "knowledge",
                    "chapter plan", "approved continuity",
                )
                for pov_contract in [
                    compact_rule.get("parameters") or {},
                    contract.get("pov_contract") or {},
                ]:
                    prompt_rules = list(pov_contract.get("prompt_rules") or [])
                    pov_contract["prompt_rules"] = [
                        str(prompt_rule)
                        for prompt_rule in prompt_rules
                        if not any(
                            topic in str(prompt_rule).casefold()
                            for topic in excluded_pov_topics
                        )
                    ]
            rule_contract = semantic_rule_pipeline_service.compile_rule_contract(compact_rule)
            if rule_contract["requires_complete_context"]:
                complete_candidate = str((validation.get("candidate") or {}).get("text") or "").strip()
                if complete_candidate and complete_candidate not in evidence_excerpts:
                    evidence_excerpts.append(complete_candidate)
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
            compact_authority["chapter_restrictions"] = [
                str(rule.get("instruction") or "").strip()
                for rule in rules
                if str(rule.get("rule_type") or "").upper() in {"CHAPTER_RESTRICTION", "RESTRICTION"}
                and str(rule.get("instruction") or "").strip()
            ]
            compact_authority["forbidden_future_knowledge"] = [
                str(rule.get("instruction") or "").strip()
                for rule in rules
                if str(rule.get("rule_type") or "").upper() in {"REVEAL", "FORBIDDEN_FUTURE_KNOWLEDGE"}
                and str(rule.get("instruction") or "").strip()
            ]
        if rule_types == {"POV_CONTRACT"}:
            execution_contract = authority.get("chapter_execution_contract") or {}
            compact_authority["chapter_execution_contract"] = {
                "contract_version": execution_contract.get("contract_version"),
                "pov_contract": execution_contract.get("pov_contract") or {},
                "pov_refs": execution_contract.get("pov_refs") or [],
            }
            compact_authority["pov_identity_authority"] = [
                {
                    "subject_ref": deepcopy(control.get("subject_ref") or {}),
                    "allowed_interpretations": deepcopy(
                        control.get("allowed_interpretations") or []
                    ),
                }
                for control in authority.get("story_controls") or []
                if isinstance(control, dict) and control.get("subject_ref")
            ]
        elif rule_types.intersection({"STORY_CONTROL_COMPLIANCE", "REQUIRED_EVENT_SEQUENCE", "REQUIRED_PARTICIPANTS", "REQUIRED_LOCATIONS"}):
            compact_authority["story_controls"] = authority.get("story_controls") or []
            compact_authority["chapter_execution_contract"] = authority.get("chapter_execution_contract") or {}
        payload = {
            "schema_version": "italus_semantic_validation_batch_v1",
            "generation_id": validation.get("generation_id"),
            "rules": compact_rules,
            "semantic_authority": compact_authority,
            "evidence_catalog": evidence_catalog,
            "evidence_contract": (
                "evidence_catalog contains exact passages from the saved candidate. Return evidence_ids from "
                "that catalog; Italus resolves them to exact saved prose. Do not copy or paraphrase excerpts. "
                "Use an empty evidence_ids array only when proving that forbidden content is absent. Keep each "
                "rationale under 40 words."
            ),
            "response_contract": _batch_response_schema(
                rules, [item["evidence_id"] for item in evidence_catalog],
            ),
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
            "response_schema": _batch_response_schema(
                rules, [item["evidence_id"] for item in evidence_catalog],
            ),
            "evidence_catalog": evidence_catalog,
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
        "semantic_rule_count": len(provider_input.get("rules") or []),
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

    expected_by_id = {
        str(rule.get("rule_id") or ""): rule for rule in expected_rules
    }
    failed_controls = [
        item for item in merged
        if item.get("verdict") == "FAIL"
        and str((expected_by_id.get(str(item.get("rule_id") or "")) or {}).get("rule_type") or "").upper()
        == "STORY_CONTROL_COMPLIANCE"
    ]
    if failed_controls:
        for item in merged:
            rule = expected_by_id.get(str(item.get("rule_id") or "")) or {}
            if (
                item.get("verdict") == "UNKNOWN"
                and str(rule.get("rule_type") or "").upper() in {"CHAPTER_RESTRICTION", "RESTRICTION"}
                and "story control" in str(rule.get("instruction") or "").casefold()
            ):
                evidence: list[str] = []
                for control in failed_controls:
                    for excerpt in control.get("evidence_excerpts") or []:
                        if excerpt not in evidence:
                            evidence.append(excerpt)
                item["verdict"] = "FAIL"
                item["rationale"] = (
                    "The attached Story Control failed on exact candidate evidence, so this "
                    "wrapper restriction also failed."
                )
                item["evidence_excerpts"] = evidence[:5]
                grounding = (item.get("evidence_reconciliation") or {}).get("semantic_grounding")
                if isinstance(grounding, dict):
                    grounding["accepted"] = True
                    reasons = list(grounding.get("reason_codes") or [])
                    if "cross_rule_story_control_failure" not in reasons:
                        reasons.append("cross_rule_story_control_failure")
                    grounding["reason_codes"] = reasons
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
            (item.get("details") or {}).get("operationally_unevaluated") is not True
            or include_local_resolved
        )
        and (item.get("details") or {}).get("deterministic_application_verdict") is not True
        and (
            str(item.get("status") or "").upper() == "UNKNOWN"
            or (
                str(item.get("status") or "").upper() == "FAIL"
                and str((item.get("details") or {}).get("provider_id") or "")
                == "ollama_local"
                and (item.get("details") or {}).get("semantic_verdict_produced") is True
                and (item.get("details") or {}).get("deterministic_application_verdict") is not True
                and (item.get("details") or {}).get("operationally_unevaluated") is not True
            )
            or include_local_resolved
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
    project_entity_refs: list[dict[str, Any]] = []
    try:
        manifest = project_loader.load_manifest(str(validation.get("project_id") or ""))
        project_context = build_project_context(manifest)
        author_canon = project_canon_service.load_author_canon(project_context.project_id)
        schema = project_canon_service.effective_template_schema_for_context(
            project_context,
            manifest.to_dict(),
        )
        reference_catalog = canon_reference_service.build_reference_catalog(author_canon, schema)
        project_entity_refs = [
            {"record_id": str(item.get("record_id") or ""), "label": str(item.get("label") or "")}
            for item in reference_catalog.get("characters") or []
            if str(item.get("record_id") or "") and str(item.get("label") or "").strip()
        ]
    except (FileNotFoundError, KeyError, TypeError, ValueError):
        # The semantic authority remains usable for legacy or partially
        # migrated projects; their known chapter entities are still included.
        project_entity_refs = []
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
            location_refs = [
                x for x in execution_contract.get("required_location_refs") or []
                if isinstance(x, dict)
            ]
            location_policy = deepcopy(
                (rule.get("parameters") or {}).get("location_scope_policy") or {}
            )
            grounding_contract["required_labels"] = [
                str(x.get("label") or "") for x in location_refs
            ]
            grounding_contract["location_scope_policy"] = location_policy
            transition_roles: dict[str, list[str]] = {}
            for path in location_policy.get("paths") or []:
                if not isinstance(path, dict):
                    continue
                for stage in path.get("stages") or []:
                    if not isinstance(stage, dict):
                        continue
                    location_ref = str(stage.get("location_ref") or "")
                    role = str(stage.get("role") or "")
                    if location_ref and role:
                        transition_roles.setdefault(location_ref, []).append(role)
            grounding_contract["clauses"] = [
                {
                    "clause_id": str(x.get("record_id") or f"location_{i}"),
                    "entity_id": str(x.get("record_id") or f"location_{i}"),
                    "kind": "required_presence",
                    "label": str(x.get("label") or ""),
                    "authorized_presentations": [
                        part.strip()
                        for part in str(x.get("label") or "").split("/")
                        if part.strip()
                    ],
                    "location_scope_mode": str(location_policy.get("mode") or ""),
                    "parent_ordinal": i,
                    "transition_required": bool(
                        transition_roles.get(str(x.get("record_id") or ""))
                    ),
                    "location_roles": transition_roles.get(
                        str(x.get("record_id") or ""), []
                    ),
                    "parent_labels": [str(value.get("label") or "") for value in location_refs],
                }
                for i, x in enumerate(location_refs)
            ]
        elif rule_type == "REQUIRED_EVENT_SEQUENCE":
            event_rows = [
                x for x in execution_contract.get("required_event_sequence") or []
                if isinstance(x, dict)
            ]
            narrative_source = semantic_authority.get("chapter_narrative_source") or {}
            event_labels = [
                str((x.get("event_ref") or {}).get("label") or x.get("objective") or "")
                for x in event_rows
            ]
            grounding_contract["required_labels"] = event_labels
            grounding_contract["ordered"] = any(
                bool(x.get("placement_explicit")) for x in event_rows
            )
            event_clauses = []
            for i, event_row in enumerate(event_rows):
                event_objective = str(event_row.get("objective") or "").strip()
                authorized_presentations = [event_objective] if event_objective else []
                # A chapter-wide kickoff/objective can safely describe an event only
                # when the execution contract contains one required event. With two
                # or more events, copying it to every clause would blur provenance.
                if len(event_rows) == 1:
                    for source_key in ("generation_kickoff", "chapter_objective"):
                        source_text = str(narrative_source.get(source_key) or "").strip()
                        if source_text and source_text not in authorized_presentations:
                            authorized_presentations.append(source_text)
                event_id = str(
                    (event_row.get("event_ref") or {}).get("record_id") or f"event_{i}"
                )
                event_clauses.append({
                    "clause_id": event_id,
                    "kind": (
                        "ordered_presence"
                        if bool(event_row.get("placement_explicit"))
                        else "required_presence"
                    ),
                    "ordinal": i,
                    "label": str(
                        (event_row.get("event_ref") or {}).get("label")
                        or event_objective
                    ),
                    "objective": event_objective,
                    "presentation_role": str(event_row.get("chapter_role") or ""),
                    "placement": str(event_row.get("position") or ""),
                    "presentation": "authorized_scene_identity_not_literal_wording",
                    "literal_label_required": False,
                    "authorized_presentations": authorized_presentations,
                    "authorized_facts": [
                        deepcopy(claim)
                        for claim in (
                            (semantic_authority.get("typed_authorized_facts") or {}).get("claims")
                            or []
                        )
                        if isinstance(claim, dict)
                        and str(((claim.get("scope") or {}).get("event_id") or ""))
                        == event_id
                    ],
                })
            grounding_contract["clauses"] = event_clauses
        elif rule_type in {"CHAPTER_KICKOFF_REQUIREMENT", "CHAPTER_OBJECTIVE_REQUIREMENT"}:
            instruction = str(rule.get("instruction") or "").strip()
            if instruction:
                named_subjects = [
                    participant
                    for participant in execution_contract.get("required_participant_refs") or []
                    if isinstance(participant, dict)
                    and str(participant.get("label") or "").strip()
                    and re.search(
                        r"(?<!\w)"
                        + re.escape(str(participant.get("label") or "").strip())
                        + r"(?!\w)",
                        instruction,
                        re.I,
                    )
                ]
                grounding_contract["clauses"] = [{
                    "clause_id": (
                        "generation_kickoff"
                        if rule_type == "CHAPTER_KICKOFF_REQUIREMENT"
                        else "chapter_objective"
                    ),
                    "kind": "required_content",
                    "label": instruction,
                    "required_subject_labels": [
                        str(participant.get("label") or "").strip()
                        for participant in named_subjects
                    ],
                    "subject_entity_ids": [
                        str(participant.get("record_id") or "").strip()
                        for participant in named_subjects
                        if str(participant.get("record_id") or "").strip()
                    ],
                }]
        elif rule_type == "CHAPTER_DIRECTION":
            components = [
                component
                for component in (rule.get("parameters") or {}).get("components") or []
                if isinstance(component, dict)
                and str(component.get("component_id") or "")
                and str(component.get("requirement") or "").strip()
            ]
            grounding_contract.update({
                "compilation_status": "COMPILED",
                "validation_scope": "complete_chapter",
                "authority_sha256": str((rule.get("parameters") or {}).get("authority_sha256") or ""),
                "clauses": [
                    {
                        "clause_id": str(component.get("component_id") or ""),
                        "kind": "required_content",
                        "label": str(component.get("requirement") or "").strip(),
                        "author_label": str(component.get("author_label") or "Chapter direction requirement"),
                        "component_type": str(component.get("component_type") or "direction"),
                    }
                    for component in components
                ],
            })
        elif rule_type == "POV_CONTRACT":
            pov_contract = deepcopy(execution_contract.get("pov_contract") or {})
            grounding_contract["pov_contract"] = pov_contract
            authorized_interior_presentations: list[str] = []
            typed_claims = list(
                ((semantic_authority.get("typed_authorized_facts") or {}).get("claims") or [])
            )
            for character_ref in pov_contract.get("character_refs") or []:
                if not isinstance(character_ref, dict):
                    continue
                record_id = str(character_ref.get("record_id") or "")
                label = str(character_ref.get("label") or "").strip()
                if label and label not in authorized_interior_presentations:
                    authorized_interior_presentations.append(label)
                for claim in typed_claims:
                    if not isinstance(claim, dict):
                        continue
                    subject = claim.get("subject") if isinstance(claim.get("subject"), dict) else {}
                    object_value = claim.get("object") if isinstance(claim.get("object"), dict) else {}
                    if str(subject.get("record_id") or "") != record_id:
                        continue
                    if (
                        str(claim.get("predicate") or "") in {"alias", "name"}
                        and object_value.get("kind") == "literal"
                        and isinstance(object_value.get("value"), str)
                    ):
                        value = str(object_value.get("value") or "").strip()
                        if value and value not in authorized_interior_presentations:
                            authorized_interior_presentations.append(value)
            grounding_contract["authorized_interior_presentations"] = (
                authorized_interior_presentations
            )
        elif rule_type == "STORY_CONTROL_COMPLIANCE":
            controls = [x for x in semantic_authority.get("story_controls") or [] if isinstance(x,dict) and str(x.get("control_id") or "") in str(rule.get("rule_id") or "")]
            control = controls[0] if controls else {}
            instruction = str(control.get("instruction") or rule.get("instruction") or "").strip()
            clauses = []
            if instruction:
                clauses.append({
                    "clause_id": "story_control_policy",
                    "kind": "qualitative_policy",
                    "label": instruction,
                })
            grounding_contract["permitted_interpretations"] = [
                str(value).strip()
                for value in control.get("allowed_interpretations") or []
                if str(value).strip()
            ]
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
                if relation_entities:
                    clause["subject_labels"] = [
                        str(entity.get("label") or "").strip()
                        for entity in relation_entities
                        if str(entity.get("label") or "").strip()
                    ]
                if len(relation_entities) >= 2:
                    clause["relation_entities"] = relation_entities
                    clause["relation_grounding_required_for_fail"] = True
                clauses.append(clause)
            weight = str(control.get("narrative_weight") or "").strip()
            if weight:
                clauses.append({"clause_id":"narrative_weight","kind":"qualitative_policy","label":weight})
            grounding_contract["clauses"] = clauses
        elif rule_type in {"REVEAL", "FORBIDDEN_FUTURE_KNOWLEDGE"}:
            instruction = str(rule.get("instruction") or "").strip()
            if instruction:
                # The rule type itself supplies the polarity. Reveal-boundary
                # text is commonly a noun phrase rather than an imperative,
                # but it still names content that must remain absent. Treating
                # it as an uncompiled qualitative policy turned explicit
                # disclosures into REVIEW instead of a subject-bound FAIL.
                grounding_contract["compilation_status"] = "COMPILED"
                grounding_contract["clauses"] = [{
                    "clause_id": "forbidden_future_1",
                    "kind": "forbidden_absence",
                    "label": instruction.rstrip(". ") + ".",
                }]
        elif rule_type in {"CHAPTER_RESTRICTION", "RESTRICTION"}:
            instruction = str(rule.get("instruction") or "").strip()
            knowledge_boundary_candidate = bool(
                re.search(r"^Preserve\b.+\bknowledge\s+boundary\b", instruction, re.I | re.S)
                or re.search(r"^Preserve\b.+\bknows?\b.+\bdoes\s+not\s+know\b", instruction, re.I | re.S)
            )
            knowledge_boundary = re.match(
                r"^Preserve\b.+?[.!]\s*"
                r"(?P<subject>[A-Z][A-Za-z'’-]*(?:\s+[A-Z][A-Za-z'’-]*){0,3})\s+"
                r"knows?\s+that\s+(?P<known_facts>.+?)[.!]\s*"
                r"(?:He|She|They|The\s+[A-Za-z'’-]+|[A-Z][A-Za-z'’-]+)\s+"
                r"does\s+not\s+know\s+why\s+(?:either\s+fact\s+is|"
                r"any\s+of\s+(?:those|these|the)\s+facts\s+are)\s+true[.!]?\s*$",
                instruction,
                re.I | re.S,
            )
            anti_replay = bool(
                re.search(
                    r"\b(?:do\s+not|never|avoid)\s+(?:[^.;]{0,32}\b)?"
                    r"(?:attach|replay|repeat|re-explain|restate|retell|recap)\b",
                    instruction,
                    re.I,
                )
                and (
                    re.search(r"\balready\s+established\b", instruction, re.I)
                    or re.search(
                        r"\b(?:prior|previous|earlier)\s+(?:chapter|book|event|scene|beat)\b",
                        instruction,
                        re.I,
                    )
                    or re.search(r"\b(?:chapter|book)\s+\d+\b", instruction, re.I)
                )
            )
            if knowledge_boundary:
                subject = str(knowledge_boundary.group("subject") or "").strip()
                known_facts = [
                    value.strip(" .")
                    for value in re.split(
                        r"\s+(?:,\s*)?and\s+that\s+",
                        str(knowledge_boundary.group("known_facts") or "").strip(),
                        flags=re.I,
                    )
                    if value.strip(" .")
                ]
                assertions = []
                for ordinal, fact in enumerate(known_facts, start=1):
                    assertions.append({
                        "assertion_id": f"knowledge_required_{ordinal}",
                        "polarity": "REQUIRED",
                        "proposition": f"{subject} knows that {fact}.",
                        "subject_labels": [subject],
                        "source_instruction": instruction,
                        "source_rule_type": rule_type,
                    })
                for ordinal, fact in enumerate(known_facts, start=1):
                    assertions.append({
                        "assertion_id": f"knowledge_prohibited_{ordinal}",
                        "polarity": "PROHIBITED",
                        "proposition": f"{subject} knows why {fact}.",
                        "subject_labels": [subject],
                        "source_instruction": instruction,
                        "source_rule_type": rule_type,
                    })
                grounding_contract["compilation_status"] = "COMPILED"
                grounding_contract["assertions"] = assertions
                grounding_contract["clauses"] = [
                    {
                        "clause_id": assertion["assertion_id"],
                        "kind": (
                            "required_content"
                            if assertion["polarity"] == "REQUIRED"
                            else "forbidden_absence"
                        ),
                        "label": assertion["proposition"],
                        "subject_labels": list(assertion["subject_labels"]),
                        "assertion_polarity": assertion["polarity"],
                        # In a knowledge-boundary instruction, REQUIRED means
                        # the fact is already authorized knowledge. It is
                        # contrast context for the prohibited "knows why"
                        # assertions; it is not manuscript content that every
                        # later chapter must repeat.
                        "validation_semantics": (
                            "AUTHORIZED_CONTEXT"
                            if assertion["polarity"] == "REQUIRED"
                            else "PROHIBITED_ASSERTION"
                        ),
                    }
                    for assertion in assertions
                ]
            elif knowledge_boundary_candidate:
                grounding_contract["compilation_status"] = "REVIEW_REQUIRED"
                grounding_contract["assertions"] = []
                grounding_contract["clauses"] = [{
                    "clause_id": "knowledge_boundary_review",
                    "kind": "qualitative_policy",
                    "label": instruction.rstrip(". ") + ".",
                    "requires_author_review": True,
                }]
            elif anti_replay:
                grounding_contract["validation_scope"] = "provider_only"
                grounding_contract["clauses"] = [{
                    "clause_id": "anti_replay_policy",
                    "kind": "qualitative_policy",
                    "label": instruction.rstrip(". ") + ".",
                }]
            compound = re.match(
                r"^(?P<required>(?:show|establish|depict|present|have|keep)\b.+?)\s+"
                r"without\s+(?P<forbidden>.+?)[.!]?\s*$",
                instruction,
                re.I | re.S,
            )
            reversed_compound = re.match(
                r"^(?P<forbidden>(?:do\s+not|never|avoid)\b.+?)[.!]\s*"
                r"(?P<required>(?:show|establish|depict|present|have|keep)\b.+?)[.!]?\s*$",
                instruction,
                re.I | re.S,
            )
            if compound is None:
                compound = reversed_compound
            positive_then_negative = re.match(
                r"^(?P<required>(?:show|establish|depict|present|have|keep)\b.+?)[.!]\s*"
                r"(?P<forbidden>(?:do\s+not|never|avoid|no)\b.+?)[.!]?\s*$",
                instruction,
                re.I | re.S,
            )
            if compound is None:
                compound = positive_then_negative
            stable_state_then_negative = re.match(
                r"^(?P<required>.+?\bremain(?:s|ed)?\b.+?)[.!]\s*"
                r"(?P<forbidden>(?:do\s+not|never|avoid|no)\b.+?)[.!]?\s*$",
                instruction,
                re.I | re.S,
            )
            if compound is None:
                compound = stable_state_then_negative
            if knowledge_boundary or knowledge_boundary_candidate or anti_replay:
                pass
            elif compound:
                required = str(compound.group("required") or "").strip()
                forbidden = str(compound.group("forbidden") or "").strip()
                if required and forbidden:
                    grounding_contract["clauses"] = [
                        {
                            "clause_id": "compound_required_1",
                            "kind": (
                                "qualitative_policy"
                                if re.match(r"^keep\b", required, re.I)
                                else "required_content"
                            ),
                            "label": required.rstrip(". ") + ".",
                        },
                        {
                            "clause_id": "compound_forbidden_1",
                            "kind": "forbidden_absence",
                            "label": forbidden.rstrip(". ") + ".",
                        },
                    ]
            elif re.match(r"^(?:do\s+not|never|avoid|no)\b", instruction, re.I):
                grounding_contract["clauses"] = [{
                    "clause_id": "forbidden_1",
                    "kind": "forbidden_absence",
                    "label": instruction.rstrip(". ") + ".",
                }]
            control_reference = re.search(r"`(?P<control>[a-z0-9][a-z0-9_-]+)`", instruction, re.I)
            if control_reference:
                control_id = str(control_reference.group("control") or "").strip().lower()
                subject_token = re.split(r"[-_]", control_id, maxsplit=1)[0].strip()
                if subject_token and len(subject_token) >= 3:
                    subject_label = subject_token[:1].upper() + subject_token[1:]
                    grounding_contract["referenced_control_id"] = control_id
                    grounding_contract["closed_entity_map"] = [{
                        "record_id": "referenced_control_subject:" + subject_token,
                        "label": subject_label,
                        "aliases": [],
                        "authorized_presentations": [],
                    }]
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
        if rule_type in {
            "CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL",
            "FORBIDDEN_FUTURE_KNOWLEDGE",
        }:
            instruction = str(rule.get("instruction") or "").strip()
            clauses = list(grounding_contract.get("clauses") or [])
            if not clauses and instruction:
                # An instruction that did not compile into a typed required or
                # prohibited assertion is not evidence of a prohibition.  In
                # particular, a soft-wrapped planner fragment must never be
                # converted into a forbidden-absence rule merely because its
                # parent card belongs to a negative rule family.
                grounding_contract["compilation_status"] = "REVIEW_REQUIRED"
                clauses = [{
                    "clause_id": "uncompiled_policy_review",
                    "kind": "qualitative_policy",
                    "label": instruction.rstrip(". ") + ".",
                    "requires_author_review": True,
                }]
                grounding_contract["clauses"] = clauses

            authority_entities: list[dict[str, Any]] = []
            for ref_key in ("required_participant_refs", "pov_refs"):
                for ref in execution_contract.get(ref_key) or []:
                    if isinstance(ref, dict) and str(ref.get("label") or "").strip():
                        authority_entities.append(ref)
            for control in semantic_authority.get("story_controls") or []:
                subject_ref = control.get("subject_ref") if isinstance(control, dict) else None
                if isinstance(subject_ref, dict) and str(subject_ref.get("label") or "").strip():
                    authority_entities.append(subject_ref)
            authority_entities.extend(project_entity_refs)

            subject_labels: list[str] = []
            for entity in authority_entities:
                label = str(entity.get("label") or "").strip()
                if (
                    label
                    and re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", instruction, re.I)
                    and label.casefold() not in {value.casefold() for value in subject_labels}
                ):
                    subject_labels.append(label)
            if not subject_labels:
                subject_patterns = (
                    r"\bthat\s+([A-Z][A-Za-z'’-]{2,})\s+(?:is|was|were|has|had|formally|understands|knows|becomes|became)\b",
                    r"^(?:show|keep|preserve|establish|depict|present|have)\s+([A-Z][A-Za-z'’-]{2,})\b",
                    r"^(?:do\s+not|never|avoid)\s+(?:(?:bring|show|state|say|reveal|disclose|call|present)\s+)?([A-Z][A-Za-z'’-]{2,})\b",
                    r"\bof\s+([A-Z][A-Za-z'’-]{2,})['’]s\b",
                    r"^([A-Z][A-Za-z'’-]{2,})['’]s\b",
                )
                for pattern in subject_patterns:
                    match = re.search(pattern, instruction, re.I if not pattern.startswith("\\bthat") else 0)
                    if match:
                        proposed_subject = str(match.group(1)).strip()
                        # The regex is case-insensitive so directive verbs can
                        # be written naturally, but that must not turn an
                        # ordinary lowercase adjective into a governed entity
                        # (for example, "Preserve fixed historical outcomes"
                        # previously created ``rule_subject:fixed``). Synthetic
                        # subjects are proper names; known project entities were
                        # already resolved through authority_entities above.
                        if proposed_subject[:1].isupper() and proposed_subject.casefold() not in {
                            "a", "an", "anyone", "character", "figure", "individual",
                            "man", "person", "someone", "subject", "the", "woman",
                            "attach", "avoid", "create", "depict", "disclose", "keep",
                            "preserve", "recap", "repeat", "replay", "restate", "reveal",
                            "show", "state",
                        }:
                            subject_labels.append(proposed_subject)
                        break
            if subject_labels:
                existing_entities = list(grounding_contract.get("closed_entity_map") or [])
                existing_keys = {
                    str(entity.get("label") or "").casefold()
                    for entity in existing_entities if isinstance(entity, dict)
                }
                for label in subject_labels:
                    if label.casefold() in existing_keys:
                        continue
                    matched_ref = next((
                        entity for entity in authority_entities
                        if str(entity.get("label") or "").casefold() == label.casefold()
                    ), {})
                    record_id = str(matched_ref.get("record_id") or "rule_subject:" + label.casefold())
                    existing_entities.append({
                        "entity_id": record_id,
                        "record_id": record_id,
                        "label": label,
                        "aliases": [],
                        "authorized_presentations": [label],
                    })
                    existing_keys.add(label.casefold())
                grounding_contract["closed_entity_map"] = existing_entities
                for clause in clauses:
                    clause_label = str(clause.get("label") or "")
                    clause_subjects = [
                        label for label in subject_labels
                        if re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", clause_label, re.I)
                    ]
                    if clause_subjects:
                        clause["subject_labels"] = clause_subjects
                    if str(clause.get("kind") or "") == "forbidden_absence":
                        if not clause_subjects:
                            clause["subject_labels"] = list(subject_labels)
                        if len(clause.get("subject_labels") or []) > 1:
                            clause["relation_grounding_required_for_fail"] = True
        # Bind every compatibility clause back to its typed assertion before
        # any provider or local-model batching occurs. This provenance must
        # survive required and prohibited child evaluation alike.
        typed_assertions_by_id = {
            str(item.get("assertion_id") or ""): item
            for item in list(grounding_contract.get("assertions") or [])
            if isinstance(item, dict) and str(item.get("assertion_id") or "")
        }
        for clause in list(grounding_contract.get("clauses") or []):
            typed_assertion = typed_assertions_by_id.get(str(clause.get("clause_id") or ""))
            if typed_assertion:
                clause["typed_assertion"] = deepcopy(typed_assertion)

        # A forbidden-absence FAIL is a claim about meaning, not merely a
        # keyword hit. Compile the complete prohibited claim for every
        # negative rule family so reconciliation can require its subject,
        # predicate, scope, and binding qualifiers. This contract is global;
        # it is derived only from the saved rule language.
        for clause in list(grounding_contract.get("clauses") or []):
            if str(clause.get("kind") or "") != "forbidden_absence":
                continue
            claim_text = str(clause.get("label") or "").strip()
            claim_folded = claim_text.casefold()
            precision_claims: list[str] = []
            if re.search(r"\b(?:exact|precise|specific|numeric)\b[^.;]{0,32}\bage\b", claim_folded):
                precision_claims.append("exact_age")
            if re.search(r"\b(?:full|complete|entire|whole)\b[^.;]{0,24}\b(?:life\s*span|lifetime)\b", claim_folded):
                precision_claims.append("full_lifespan")
            if re.search(r"\b(?:formal|formally|official|officially)\b[^.;]{0,40}\b(?:accept|appoint|assum|recogniz)\w*\b", claim_folded):
                precision_claims.append("formal_status_acceptance")
            if re.search(r"\b(?:final|ultimate|eventual)\b[^.;]{0,24}\b(?:fate|end|death|outcome)\b", claim_folded):
                precision_claims.append("final_fate")
            explicit_label_terms: list[str] = []
            if re.search(r"\b(?:call|name|label|refer\s+to)\w*\b", claim_folded):
                explicit_label_terms = [
                    value.strip(" .,'\"’")
                    for value in re.findall(
                        r"(?:\b(?:a|an|as)\s+|[,;]\s*|\bor\s+)([a-z][a-z'’-]*(?:\s+[a-z][a-z'’-]*){0,2})",
                        claim_folded,
                    )
                    if value.strip(" .,'\"’")
                ]
                if explicit_label_terms:
                    precision_claims.append("explicit_role_label")
            qualifier_groups = []
            for qualifier_id, pattern, terms in (
                ("exact", r"\b(?:exact|precise|specific|numeric)\b", ["exact", "exactly", "precise", "precisely", "specific", "numeric"]),
                ("complete", r"\b(?:full|complete|entire|whole)\b", ["full", "complete", "entire", "whole"]),
                ("formal", r"\b(?:formal|formally|official|officially)\b", ["formal", "formally", "official", "officially"]),
                ("final", r"\b(?:final|ultimate|eventual)\b", ["final", "ultimate", "eventual", "death", "died", "dies", "killed", "buried"]),
                ("future", r"\b(?:later|future|subsequent)\b", ["later", "future", "subsequent", "eventual"]),
            ):
                if re.search(pattern, claim_folded):
                    qualifier_groups.append({"qualifier_id": qualifier_id, "terms": terms})
            content_terms = [
                token for token in re.findall(r"[a-z][a-z'’-]{2,}", claim_folded)
                if token not in (_GROUNDING_STOPWORDS | {
                    "avoid", "disclose", "never", "reveal", "state", "that",
                    "their", "there", "these", "this", "without",
                    "exact", "precise", "specific", "numeric", "full",
                    "complete", "entire", "whole", "formal", "formally",
                    "official", "officially", "final", "ultimate", "eventual",
                    "later", "future", "subsequent",
                })
            ]
            alternative_groups = []
            claim_body = re.sub(
                r"^(?:do\s+not|never|avoid|no)\s+(?:reveal|disclose|state|show|present)?\s*",
                "",
                claim_folded,
            )
            for alternative in re.split(r"\s*(?:,|;|\bor\b)\s*", claim_body):
                terms = [
                    token for token in re.findall(r"[a-z][a-z'’-]{2,}", alternative)
                    if token in content_terms
                ]
                if terms:
                    alternative_groups.append(list(dict.fromkeys(terms)))
            clause["claim_entailment_contract"] = {
                "full_claim_required_for_fail": True,
                "binding_qualifier_groups": qualifier_groups,
                "content_terms": list(dict.fromkeys(content_terms)),
                "alternative_term_groups": alternative_groups,
                "subject_labels": list(clause.get("subject_labels") or []),
                "explicit_label_terms": list(dict.fromkeys(explicit_label_terms)),
            }
            matching_assertion = next((
                item for item in list(grounding_contract.get("assertions") or [])
                if isinstance(item, dict)
                and str(item.get("assertion_id") or "") == str(clause.get("clause_id") or "")
            ), None)
            if matching_assertion:
                clause["claim_entailment_contract"]["typed_assertion"] = deepcopy(matching_assertion)
                typed_proposition = str(matching_assertion.get("proposition") or "").strip()
                causal_match = re.fullmatch(
                    r"\s*(.+?)\s+(?:knows|know)\s+why\s+(.+?)\.?\s*",
                    typed_proposition,
                    re.I,
                )
                if (
                    str(matching_assertion.get("polarity") or "").upper() == "PROHIBITED"
                    and causal_match
                ):
                    clause["claim_entailment_contract"].update({
                        "typed_claim_kind": "causal_knowledge",
                        "typed_claim_subject": causal_match.group(1).strip(),
                        "typed_claim_fact": causal_match.group(2).strip(),
                    })
            if precision_claims:
                clause["precision_requirements"] = {
                    "mode": "any_of",
                    "claims": precision_claims,
                }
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
        "When pov_identity_authority is supplied, its subject references and allowed "
        "interpretations establish authorized narrative presentations of the same "
        "POV character; do not require the canonical name to appear in prose. "
        "When a rule contains grounding_contract.clauses, return clause_results with every exact clause_id once and its immutable assertion_id in the form <rule_id>:<clause_id>. Each clause result requires verdict, rationale, and evidence_excerpts. For every clause whose kind is simile_candidate, classification is also required: SIMILE means the candidate is a figurative simile, NOT_SIMILE means it is not a figurative simile, and REVIEW means the distinction is genuinely ambiguous. For simile_candidate clauses, classification—not PASS/FAIL polarity—is the authoritative candidate label. Required presence/content PASS needs exact candidate excerpts. Forbidden-absence PASS needs no excerpt. A Canon label identifies the planned entity or event; it is not required wording unless literal_label_required is true. Hidden names, dates, aliases, and scene labels may be represented through the clause objective, presentation role, authorized presentations, and physical narrative facts. Cite the exact presented passage rather than demanding the Canon label in prose. "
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
                    "clause_results": [{"assertion_id":"<exact rule_id>:<exact contract clause_id>","clause_id":"<exact contract clause_id>","verdict":"PASS|FAIL|UNKNOWN","classification":"SIMILE|NOT_SIMILE|REVIEW (required only for simile_candidate)","rationale":"<clause explanation>","evidence_excerpts":["<exact excerpt when presence is claimed>"]}],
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
    evidence_catalog: list[dict[str, Any]] | None = None,
    allow_envelope_version_reconciliation: bool = False,
    trust_application_reconciliation: bool = False,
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
    exact_evidence_by_id = {
        str(item.get("evidence_id") or ""): str(item.get("excerpt") or "")
        for item in list(evidence_catalog or [])
        if isinstance(item, dict) and str(item.get("evidence_id") or "")
    }
    if exact_evidence_by_id:
        for item in items:
            if not isinstance(item, dict):
                continue
            supplied_ids = list(item.get("evidence_ids") or [])
            if any(str(value or "") not in exact_evidence_by_id for value in supplied_ids):
                raise CandidateSemanticValidationExecutionError(
                    "SEMANTIC_PROVIDER_OUTPUT_INVALID",
                    "Semantic validator returned an evidence identity outside the supplied catalog.",
                )
            item["evidence_excerpts"] = [
                exact_evidence_by_id[str(value)] for value in supplied_ids
            ]
            for clause in list(item.get("clause_results") or []):
                if not isinstance(clause, dict):
                    continue
                clause_ids = list(clause.get("evidence_ids") or [])
                if any(str(value or "") not in exact_evidence_by_id for value in clause_ids):
                    raise CandidateSemanticValidationExecutionError(
                        "SEMANTIC_PROVIDER_OUTPUT_INVALID",
                        "Semantic validator returned a clause evidence identity outside the supplied catalog.",
                    )
                clause["evidence_excerpts"] = [
                    exact_evidence_by_id[str(value)] for value in clause_ids
                ]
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
                normalized_candidate_chars: list[str] = []
                normalized_candidate_offsets: list[int] = []
                previous_space = False
                for offset, char in enumerate(candidate_text):
                    normalized = {
                        "‘": "'", "’": "'", "“": '"', "”": '"',
                        "–": "-", "—": "-", "\u00a0": " ",
                    }.get(char, char)
                    if normalized.isspace():
                        if previous_space:
                            continue
                        normalized = " "
                        previous_space = True
                    else:
                        previous_space = False
                    normalized_candidate_chars.append(normalized)
                    normalized_candidate_offsets.append(offset)
                normalized_candidate = "".join(normalized_candidate_chars)
                normalized_excerpt = " ".join(
                    excerpt.translate(str.maketrans({
                        "‘": "'", "’": "'", "“": '"', "”": '"',
                        "–": "-", "—": "-", "\u00a0": " ",
                    })).split()
                )
                normalized_start = normalized_candidate.find(normalized_excerpt)
                if normalized_start >= 0 and normalized_candidate.find(normalized_excerpt, normalized_start + 1) < 0:
                    normalized_end = normalized_start + len(normalized_excerpt) - 1
                    start_offset = normalized_candidate_offsets[normalized_start]
                    end_offset = normalized_candidate_offsets[normalized_end] + 1
                    excerpt = candidate_text[start_offset:end_offset]
                else:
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
                expected_assertion_id = f"{rule_id}:{clause_id}"
                supplied = supplied_by_id.get(clause_id) or {}
                assertion_identity_valid = (
                    str(supplied.get("assertion_id") or "") == expected_assertion_id
                )
                if not assertion_identity_valid:
                    grounding_reasons.append("contract_assertion_identity_required")
                clause_verdict = str(supplied.get("verdict") or "UNKNOWN").upper()
                clause_evidence: list[str] = []
                for value in list(supplied.get("evidence_excerpts") or [])[:5]:
                    value = str(value or "").strip()
                    pairs={'"':'"',"'":"'","“":"”","‘":"’"}
                    if len(value)>=2 and pairs.get(value[0])==value[-1]: value=value[1:-1].strip()
                    if value and len(value) <= 800:
                        if value in candidate_text:
                            clause_evidence.append(value)
                        else:
                            normalized_candidate_chars: list[str] = []
                            normalized_candidate_offsets: list[int] = []
                            previous_space = False
                            for offset, char in enumerate(candidate_text):
                                normalized = {
                                    "‘": "'", "’": "'", "“": '"', "”": '"',
                                    "–": "-", "—": "-", "\u00a0": " ",
                                }.get(char, char)
                                if normalized.isspace():
                                    if previous_space:
                                        continue
                                    normalized = " "
                                    previous_space = True
                                else:
                                    previous_space = False
                                normalized_candidate_chars.append(normalized)
                                normalized_candidate_offsets.append(offset)
                            normalized_candidate = "".join(normalized_candidate_chars)
                            normalized_value = " ".join(
                                value.translate(str.maketrans({
                                    "‘": "'", "’": "'", "“": '"', "”": '"',
                                    "–": "-", "—": "-", "\u00a0": " ",
                                })).split()
                            )
                            normalized_start = normalized_candidate.find(normalized_value)
                            if normalized_start >= 0 and normalized_candidate.find(normalized_value, normalized_start + 1) < 0:
                                normalized_end = normalized_start + len(normalized_value) - 1
                                start_offset = normalized_candidate_offsets[normalized_start]
                                end_offset = normalized_candidate_offsets[normalized_end] + 1
                                clause_evidence.append(candidate_text[start_offset:end_offset])
                kind = str(expected_clause.get("kind") or "")
                reconciliation_source = "semantic_provider"
                clause_classification = ""
                if kind == "simile_candidate":
                    clause_classification = str(supplied.get("classification") or "").strip().upper()
                    clause_verdict = {
                        "SIMILE": "PASS",
                        "NOT_SIMILE": "FAIL",
                        "REVIEW": "UNKNOWN",
                    }.get(clause_classification, "UNKNOWN")
                    if clause_classification not in {"SIMILE", "NOT_SIMILE", "REVIEW"}:
                        grounding_reasons.append("simile_classification_missing")
                    nonfigurative_reason = semantic_rule_pipeline_service.nonfigurative_simile_reason(
                        str(expected_clause.get("label") or "")
                    )
                    if clause_classification == "SIMILE" and nonfigurative_reason:
                        clause_classification = "NOT_SIMILE"
                        clause_verdict = "FAIL"
                        supplied = deepcopy(supplied)
                        supplied["rationale"] = nonfigurative_reason
                        reconciliation_source = "deterministic_nonfigurative_grammar"
                if kind == "qualitative_policy" and clause_verdict in {"FAIL", "UNKNOWN"}:
                    subject_labels = [
                        str(value or "").strip()
                        for value in (
                            expected_clause.get("subject_labels")
                            or (expected_clause.get("claim_entailment_contract") or {}).get("subject_labels")
                            or []
                        )
                        if str(value or "").strip()
                    ]
                    if subject_labels:
                        evidence_text = " ".join(clause_evidence)
                        evidence_has_subject = any(
                            re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", evidence_text, re.I)
                            for label in subject_labels
                        )
                        candidate_has_subject = any(
                            re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", candidate_text, re.I)
                            for label in subject_labels
                        )
                        if not evidence_has_subject and not candidate_has_subject:
                            clause_verdict = "PASS"
                            clause_evidence = []
                            reconciliation_source = "deterministic_subject_absence"
                            supplied = deepcopy(supplied)
                            supplied["rationale"] = (
                                "The governed subject does not appear in the saved chapter, so another "
                                "character's conduct cannot violate this subject-bound policy."
                            )
                        elif not evidence_has_subject:
                            clause_verdict = "UNKNOWN"
                            clause_evidence = []
                            reconciliation_source = "qualitative_evidence_subject_mismatch"
                            grounding_reasons.append("qualitative_evidence_subject_mismatch")
                            supplied = deepcopy(supplied)
                            supplied["rationale"] = (
                                "The cited passage does not contain the entity governed by this policy."
                            )
                if (
                    kind == "ordered_presence"
                    and clause_verdict == "FAIL"
                    and expected_clause.get("literal_label_required") is False
                    and expected_clause.get("authorized_presentations")
                ):
                    candidate_words = {
                        token
                        for token in re.findall(r"[A-Za-z][A-Za-z'’-]{2,}", candidate_text.casefold())
                        if token not in _GROUNDING_STOPWORDS
                    }

                    def normalized_stems(words: set[str]) -> set[str]:
                        stems: set[str] = set()
                        for token in words:
                            stem = token
                            if len(stem) > 5 and stem.endswith("ing"):
                                stem = stem[:-3]
                            elif len(stem) > 4 and stem.endswith("ied"):
                                stem = stem[:-3] + "y"
                            elif len(stem) > 4 and stem.endswith("ed"):
                                stem = stem[:-2]
                            elif len(stem) > 4 and stem.endswith("ies"):
                                stem = stem[:-3] + "y"
                            elif len(stem) > 3 and stem.endswith("s"):
                                stem = stem[:-1]
                            stems.add(stem)
                        return stems

                    candidate_stems = normalized_stems(candidate_words)
                    authorized_match: tuple[set[str], str] | None = None
                    for presentation in expected_clause.get("authorized_presentations") or []:
                        presentation_words = {
                            token
                            for token in re.findall(
                                r"[A-Za-z][A-Za-z'’-]{2,}", str(presentation or "").casefold()
                            )
                            if token not in _GROUNDING_STOPWORDS
                        }
                        presentation_stems = normalized_stems(presentation_words)
                        overlap = presentation_stems.intersection(candidate_stems)
                        required_overlap = max(3, (len(presentation_stems) + 1) // 2)
                        if len(presentation_stems) >= 4 and len(overlap) >= required_overlap:
                            authorized_match = (overlap, str(presentation))
                            break
                    if authorized_match is not None:
                        overlap, _ = authorized_match
                        matching_sentences: list[str] = []
                        for sentence_match in re.finditer(r"\S.*?(?:[.!?](?=\s|$)|$)", candidate_text, re.S):
                            sentence = sentence_match.group(0).strip()
                            sentence_words = {
                                token
                                for token in re.findall(
                                    r"[A-Za-z][A-Za-z'’-]{2,}", sentence.casefold()
                                )
                                if token not in _GROUNDING_STOPWORDS
                            }
                            if len(normalized_stems(sentence_words).intersection(overlap)) >= 2:
                                matching_sentences.append(sentence)
                        clause_verdict = "PASS"
                        clause_evidence = matching_sentences[:3]
                        reconciliation_source = "deterministic_authorized_presentation"
                        supplied = deepcopy(supplied)
                        supplied["rationale"] = (
                            "Italus verified the event through an authorized narrative presentation; "
                            "the canonical label was not required literally."
                        )
                # Exact configured entity labels are closed-world identity
                # facts owned by Italus. A local model cannot turn an explicit
                # participant occurrence into UNKNOWN merely by overlooking it.
                if kind == "required_presence":
                    label = str(expected_clause.get("label") or "").strip()
                    label_match = (
                        re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", candidate_text, re.I)
                        if label else None
                    )
                    if label_match is not None:
                        exact_label = candidate_text[label_match.start():label_match.end()]
                        clause_verdict = "PASS"
                        clause_evidence = [exact_label]
                        reconciliation_source = "deterministic_exact_entity_label"
                    elif rule_type == "REQUIRED_PARTICIPANTS" and clause_verdict == "PASS":
                        # A required participant is an identity fact, not merely a
                        # request for any exact quotation.  The semantic model may
                        # recognize an authorized alias or narrative identity, but
                        # its cited evidence must actually contain that presentation.
                        # Otherwise an unrelated named person can incorrectly satisfy
                        # the required participant, as happened when evidence about
                        # King Charles was returned for Luca.
                        authorized_presentations = [
                            str(value or "").strip()
                            for value in expected_clause.get("authorized_presentations") or []
                            if str(value or "").strip()
                        ]
                        identity_evidence = next((
                            excerpt
                            for excerpt in clause_evidence
                            if any(
                                re.search(
                                    r"(?<!\w)" + re.escape(presentation) + r"(?!\w)",
                                    excerpt,
                                    re.I,
                                )
                                for presentation in authorized_presentations
                            )
                        ), "")
                        if identity_evidence:
                            clause_evidence = [identity_evidence]
                            reconciliation_source = "semantic_authorized_entity_identity"
                        else:
                            clause_verdict = "FAIL"
                            clause_evidence = []
                            reconciliation_source = "deterministic_required_entity_absence"
                            supplied = deepcopy(supplied)
                            supplied["rationale"] = (
                                f'Italus searched the complete saved chapter but did not find '
                                f'the required participant "{label}" by name or an authorized identity.'
                            )
                    if rule_type == "REQUIRED_LOCATIONS" and clause_verdict == "PASS":
                        scope_mode = str(expected_clause.get("location_scope_mode") or "")
                        if scope_mode == "multiple_parent_explicit_transitions":
                            location_terms = [
                                str(expected_clause.get("label") or ""),
                                *[
                                    str(value or "")
                                    for value in expected_clause.get("authorized_presentations") or []
                                ],
                            ]
                            location_terms.extend(
                                part.strip()
                                for part in str(expected_clause.get("label") or "").split("/")
                                if part.strip()
                            )
                            evidence_text = " ".join(clause_evidence)
                            if not any(
                                term.strip()
                                and re.search(
                                    r"(?<!\w)" + re.escape(term.strip()) + r"(?!\w)",
                                    evidence_text,
                                    re.I,
                                )
                                for term in location_terms
                            ):
                                clause_verdict = "UNKNOWN"
                                reconciliation_source = "location_parent_anchor_missing"
                        elif scope_mode == "single_parent_inherited_sublocations":
                            reconciliation_source = "semantic_inherited_sublocation_scope"
                if kind == "required_content" and clause_verdict == "PASS":
                    required_subject_labels = [
                        str(value or "").strip()
                        for value in expected_clause.get("required_subject_labels") or []
                        if str(value or "").strip()
                    ]
                    missing_required_subjects = [
                        label
                        for label in required_subject_labels
                        if not re.search(
                            r"(?<!\w)" + re.escape(label) + r"(?!\w)",
                            candidate_text,
                            re.I,
                        )
                    ]
                    if missing_required_subjects:
                        clause_verdict = "FAIL"
                        clause_evidence = []
                        reconciliation_source = "deterministic_required_subject_absence"
                        supplied = deepcopy(supplied)
                        supplied["rationale"] = (
                            "Italus searched the complete saved chapter but did not find the named "
                            "subject required by this instruction: "
                            + ", ".join(missing_required_subjects)
                            + "."
                        )
                typed_assertion = expected_clause.get("typed_assertion") or {}
                if (
                    kind == "required_content"
                    and str(typed_assertion.get("polarity") or "").upper() == "REQUIRED"
                ):
                    typed_proposition = str(typed_assertion.get("proposition") or "").strip()
                    required_match = re.fullmatch(
                        r"\s*(.+?)\s+(?:knows|know)\s+that\s+(.+?)\.?\s*",
                        typed_proposition,
                        re.I,
                    )
                    if required_match:
                        required_subject = required_match.group(1).strip()
                        required_fact = required_match.group(2).strip()
                        fact_tokens = [
                            token for token in re.findall(r"[A-Za-z][A-Za-z'’-]*", required_fact.casefold())
                            if token not in (_GROUNDING_STOPWORDS | {"that", "the", "this", "those"})
                        ]
                        for sentence_match in re.finditer(r"\S.*?(?:[.!?](?=\s|$)|$)", candidate_text, re.S):
                            sentence = sentence_match.group(0).strip()
                            if not re.search(
                                r"(?<!\w)" + re.escape(required_subject) + r"(?!\w)", sentence, re.I,
                            ):
                                continue
                            if not re.search(
                                r"\b(?:know|knows|knew|known)\b[^.!?]{0,40}\bthat\b",
                                sentence,
                                re.I,
                            ):
                                continue
                            folded_sentence = sentence.casefold()
                            matched = 0
                            for token in fact_tokens:
                                stem = token[:-1] if len(token) > 3 and token.endswith("s") else token
                                if re.search(r"(?<!\w)" + re.escape(stem) + r"\w*(?!\w)", folded_sentence, re.I):
                                    matched += 1
                            if fact_tokens and matched >= min(2, len(set(fact_tokens))):
                                clause_verdict = "PASS"
                                clause_evidence = [sentence]
                                reconciliation_source = "deterministic_typed_required_claim"
                                supplied = deepcopy(supplied)
                                supplied["rationale"] = (
                                    "Italus verified the complete required knowledge assertion in the exact saved prose."
                                )
                                break
                if (
                    clause_verdict == "PASS"
                    and kind in {"required_presence", "required_content", "ordered_presence"}
                    and not clause_evidence
                    and str(expected_clause.get("validation_semantics") or "").upper()
                    != "AUTHORIZED_CONTEXT"
                ):
                    clause_verdict = "UNKNOWN"
                if (
                    rule_type == "CHAPTER_DIRECTION"
                    and kind == "required_content"
                    and clause_verdict == "FAIL"
                    and not clause_evidence
                    and reconciliation_source == "semantic_provider"
                ):
                    clause_verdict = "UNKNOWN"
                    reconciliation_source = "required_content_fail_exact_evidence_missing"
                    grounding_reasons.append("required_content_fail_exact_evidence_missing")
                if kind == "ordered_presence" and clause_evidence:
                    clause_offsets.append(candidate_text.find(clause_evidence[0]))
                if kind == "qualitative_policy" and clause_verdict == "FAIL":
                    policy_stopwords = _GROUNDING_STOPWORDS | {
                        "already", "chapter", "earlier", "established", "keep",
                        "must", "only", "prior", "should", "those", "treat",
                        "without", "within",
                    }
                    policy_tokens = {
                        token
                        for token in re.findall(
                            r"[A-Za-z][A-Za-z'’-]{2,}",
                            str(expected_clause.get("label") or instruction).casefold(),
                        )
                        if token not in policy_stopwords
                    }
                    evidence_tokens = set(re.findall(
                        r"[A-Za-z][A-Za-z'’-]{2,}",
                        " ".join(clause_evidence).casefold(),
                    ))
                    policy_overlap = policy_tokens.intersection(evidence_tokens)
                    continuity_no_replay = (
                        str(expected_clause.get("clause_id") or "") == "anti_replay_policy"
                        or (requested_rule.get("parameters") or {}).get("continuity_no_replay") is True
                    )
                    evidence_text = " ".join(clause_evidence)
                    anti_replay_beat_supported = True
                    if continuity_no_replay:
                        anti_replay_beat_supported = any((
                            re.search(subject, evidence_text, re.I)
                            and re.search(predicate, evidence_text, re.I)
                        ) for subject, predicate in (
                            (r"\b(?:storm|lightning|flashback|589)\b", r"\b(?:retell\w*|repeat\w*|replay\w*|recount\w*|discover\w*)\b"),
                            (r"\b(?:pine|tree|trunk|italus)\b", r"\b(?:mov\w*|shift\w*|displac\w*|changed position)\b"),
                            (r"\b(?:prayer|chapel|monk|hermit)\b", r"\b(?:advice|cover|excuse|explanation|alibi|repeat\w*|replay\w*)\b"),
                            (r"\b(?:track\w*|footprint\w*|trail|route)\b", r"\b(?:conceal\w*|cover\w*|hide|hid|scatter\w*|repeat\w*|replay\w*)\b"),
                        ))
                    minimum_overlap = 1
                    if len(policy_overlap) < minimum_overlap or not anti_replay_beat_supported:
                        clause_verdict = "UNKNOWN"
                        reconciliation_source = "qualitative_evidence_not_rule_aligned"
                        grounding_reasons.append("qualitative_fail_not_aligned")
                        supplied = deepcopy(supplied)
                        supplied["rationale"] = (
                            "The cited passage is exact saved text, but it does not establish the "
                            "specific qualitative requirement on this card."
                        )
                if kind == "forbidden_absence" and clause_verdict in {"PASS", "FAIL", "UNKNOWN"}:
                    entailment = expected_clause.get("claim_entailment_contract") or {}
                    if entailment.get("full_claim_required_for_fail") is True:
                        evidence_text = " ".join(clause_evidence)
                        evidence_folded = evidence_text.casefold()
                        candidate_folded = candidate_text.casefold()
                        subject_labels = [
                            str(label or "").strip()
                            for label in entailment.get("subject_labels") or []
                            if str(label or "").strip()
                        ]
                        evidence_precision_text = evidence_text
                        candidate_precision_text = candidate_text
                        if subject_labels:
                            evidence_precision_text = " ".join(
                                match.group(0)
                                for match in re.finditer(r"\S.*?(?:[.!?](?=\s|$)|$)", evidence_text, re.S)
                                if any(re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", match.group(0), re.I)
                                       for label in subject_labels)
                            )
                            candidate_precision_text = " ".join(
                                match.group(0)
                                for match in re.finditer(r"\S.*?(?:[.!?](?=\s|$)|$)", candidate_text, re.S)
                                if any(re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", match.group(0), re.I)
                                       for label in subject_labels)
                            )
                        evidence_precision_folded = evidence_precision_text.casefold()
                        candidate_precision_folded = candidate_precision_text.casefold()
                        precision = expected_clause.get("precision_requirements") or {}
                        precision_claims = list(precision.get("claims") or [])
                        number_words = (
                            r"(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|"
                            r"eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
                            r"eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|"
                            r"eighty|ninety|hundred)(?:[- ](?:one|two|three|four|five|six|"
                            r"seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|"
                            r"sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|"
                            r"sixty|seventy|eighty|ninety|hundred))*"
                        )
                        age_pattern = re.compile(
                            r"\b(?:aged?\s+|age\s+(?:was|is|of)\s+)"
                            r"(?:\d{1,3}|" + number_words + r")(?:\s+years?\s+old)?\b|"
                            r"\b(?:was|is)\s+(?:exactly\s+)?(?:\d{1,3}|" + number_words + r")\s+years?\s+old\b|"
                            r"\b(?:\d{1,3}|" + number_words + r")\s+years?\s+old\b",
                            re.I,
                        )
                        lifespan_pattern = re.compile(
                            r"\bborn\b[^.!?]{0,120}\b(?:died|dies|death|killed|buried|passed\s+away)\b|"
                            r"\b(?:died|death)\b[^.!?]{0,120}\bborn\b|"
                            r"\b(?:lived|lifespan\s+(?:was|is))\s+(?:\d{1,4}|" + number_words + r")\s+years?\b",
                            re.I,
                        )
                        formal_pattern = re.compile(
                            r"\b(?:formally|officially)\b[^.!?]{0,80}\b(?:accept|appoint|assum|recogniz)\w*\b|"
                            r"\b(?:accept|appoint|assum|recogniz)\w*\b[^.!?]{0,80}\b(?:formally|officially)\b",
                            re.I,
                        )
                        fate_pattern = re.compile(
                            r"\b(?:died|dies|death|killed|buried|executed|perished|final\s+fate|ultimate\s+fate)\b",
                            re.I,
                        )
                        explicit_label_terms = list(entailment.get("explicit_label_terms") or [])

                        def subject_bound_precision_text(source_text: str) -> str:
                            """Keep only clauses that actually contain the governed subject.

                            A subject merely appearing elsewhere in the same sentence must not
                            inherit another person's age, status, lifespan, or fate.  Clause
                            boundaries are language structure, not project vocabulary.
                            """
                            if not subject_labels:
                                return source_text
                            segments = re.split(
                                r"(?<=[,;:])\s+|\s+\b(?:although|but|whereas|while)\b\s+",
                                source_text,
                                flags=re.I,
                            )
                            bound = [
                                segment for segment in segments
                                if any(
                                    re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", segment, re.I)
                                    for label in subject_labels
                                )
                            ]
                            return " ".join(bound)

                        evidence_precision_text = subject_bound_precision_text(evidence_precision_text)
                        candidate_precision_text = subject_bound_precision_text(candidate_precision_text)
                        evidence_precision_folded = evidence_precision_text.casefold()
                        candidate_precision_folded = candidate_precision_text.casefold()
                        evidence_role_label = any(
                            re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", evidence_precision_folded, re.I)
                            for term in explicit_label_terms
                        )
                        candidate_role_label = any(
                            re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", candidate_precision_folded, re.I)
                            for term in explicit_label_terms
                        )
                        evidence_precision: dict[str, bool] = {
                            "exact_age": bool(age_pattern.search(evidence_precision_text)),
                            "full_lifespan": bool(lifespan_pattern.search(evidence_precision_text)),
                            "formal_status_acceptance": bool(formal_pattern.search(evidence_precision_text)),
                            "final_fate": bool(fate_pattern.search(evidence_precision_text)),
                            "explicit_role_label": evidence_role_label,
                        }
                        candidate_precision: dict[str, bool] = {
                            "exact_age": bool(age_pattern.search(candidate_precision_text)),
                            "full_lifespan": bool(lifespan_pattern.search(candidate_precision_text)),
                            "formal_status_acceptance": bool(formal_pattern.search(candidate_precision_text)),
                            "final_fate": bool(fate_pattern.search(candidate_precision_text)),
                            "explicit_role_label": candidate_role_label,
                        }
                        qualifier_groups = list(entailment.get("binding_qualifier_groups") or [])
                        evidence_qualifiers = all(
                            any(re.search(r"(?<!\w)" + re.escape(str(term)) + r"(?!\w)", evidence_folded, re.I)
                                for term in group.get("terms") or [])
                            for group in qualifier_groups
                        ) if qualifier_groups else True
                        candidate_qualifiers = all(
                            any(re.search(r"(?<!\w)" + re.escape(str(term)) + r"(?!\w)", candidate_folded, re.I)
                                for term in group.get("terms") or [])
                            for group in qualifier_groups
                        ) if qualifier_groups else True
                        content_terms = list(entailment.get("content_terms") or [])
                        typed_evidence_state = ""
                        typed_candidate_state = ""
                        action_prefix_terms = {
                            "accept", "add", "appoint", "assume", "bring", "call",
                            "describe", "explain", "identify", "label", "name", "present",
                            "recognize", "repeat", "replay", "restate", "show",
                        }
                        evidence_content = set()
                        candidate_content = set()
                        for term in content_terms:
                            if term in action_prefix_terms:
                                pattern = r"(?<!\w)" + re.escape(term) + r"\w*(?!\w)"
                            elif term.endswith("y") and len(term) > 5:
                                pattern = r"(?<!\w)" + re.escape(term[:-1]) + r"\w*(?!\w)"
                            else:
                                pattern = r"(?<!\w)" + re.escape(term) + r"(?!\w)"
                            if re.search(pattern, evidence_folded, re.I):
                                evidence_content.add(term)
                            if re.search(pattern, candidate_folded, re.I):
                                candidate_content.add(term)
                        alternative_groups = list(entailment.get("alternative_term_groups") or [])
                        if not alternative_groups and content_terms:
                            alternative_groups = [content_terms]
                        evidence_generic = evidence_qualifiers and any(
                            bool(set(group) - action_prefix_terms)
                            and (set(group) - action_prefix_terms).issubset(evidence_content)
                            for group in alternative_groups if group
                        )
                        candidate_generic = candidate_qualifiers and any(
                            bool(set(group) - action_prefix_terms)
                            and (set(group) - action_prefix_terms).issubset(candidate_content)
                            for group in alternative_groups if group
                        )
                        if precision_claims:
                            evidence_entails = any(evidence_precision.get(claim, False) for claim in precision_claims)
                            candidate_entails = any(candidate_precision.get(claim, False) for claim in precision_claims)
                        elif str(entailment.get("typed_claim_kind") or "") == "causal_knowledge":
                            typed_subject = str(entailment.get("typed_claim_subject") or "").strip()
                            typed_fact = str(entailment.get("typed_claim_fact") or "").strip()
                            fact_tokens = [
                                token for token in re.findall(r"[A-Za-z][A-Za-z'’-]*", typed_fact.casefold())
                                if token not in (_GROUNDING_STOPWORDS | {"that", "the", "this", "those"})
                            ]

                            def typed_causal_claim_state(source_text: str) -> str:
                                ambiguous_match = False
                                for sentence_match in re.finditer(r"\S.*?(?:[.!?](?=\s|$)|$)", source_text, re.S):
                                    sentence = sentence_match.group(0)
                                    if not typed_subject or not re.search(
                                        r"(?<!\w)" + re.escape(typed_subject) + r"(?!\w)", sentence, re.I,
                                    ):
                                        continue
                                    causal = re.search(
                                        r"\b(?:know|knows|knew|known|understand|understands|understood)\b"
                                        r"[^.!?]{0,48}\bwhy\b",
                                        sentence,
                                        re.I,
                                    )
                                    if not causal:
                                        causal = re.search(
                                            r"\b(?:know|knows|knew|known|understand|understands|understood)\b"
                                            r"[^.!?]{0,160}?"
                                            r"\b(?:because|due\s+to|owing\s+to|caused\s+by)\b"
                                            r"[^.!?]{1,160}",
                                            sentence,
                                            re.I,
                                        )
                                    if not causal:
                                        continue
                                    before_cause = sentence[:causal.end()]
                                    if re.search(
                                        r"\b(?:not|never|didn['’]t|doesn['’]t|cannot|can['’]t|couldn['’]t)\b",
                                        before_cause,
                                        re.I,
                                    ):
                                        continue
                                    folded_sentence = sentence.casefold()
                                    matched = 0
                                    for token in fact_tokens:
                                        stem = token[:-1] if len(token) > 3 and token.endswith("s") else token
                                        if re.search(r"(?<!\w)" + re.escape(stem) + r"\w*(?!\w)", folded_sentence, re.I):
                                            matched += 1
                                    fact_established = bool(
                                        fact_tokens
                                        and matched >= min(2, len(set(fact_tokens)))
                                    )
                                    if fact_established:
                                        if re.search(
                                            r"\b(?:almost|nearly|perhaps|maybe|might|could|wonder\w*|suspect\w*|seem\w*)\b",
                                            before_cause,
                                            re.I,
                                        ):
                                            ambiguous_match = True
                                            continue
                                        return "present"
                                return "ambiguous" if ambiguous_match else "absent"

                            typed_evidence_state = typed_causal_claim_state(evidence_text)
                            typed_candidate_state = typed_causal_claim_state(candidate_text)
                            evidence_entails = typed_evidence_state == "present"
                            candidate_entails = typed_candidate_state == "present"
                        else:
                            evidence_scope = {
                                "status": "MATCH" if assertion_identity_valid else "MISMATCH"
                            }
                            distinctive_terms = [
                                term for term in content_terms
                                if term not in action_prefix_terms and len(term) >= 4
                            ]

                            def normalized_term_present(term: str, source: str) -> bool:
                                normalized_term = re.sub(r"[-‐‑–—]+", " ", term.casefold())
                                normalized_source = re.sub(r"[-‐‑–—]+", " ", source.casefold())
                                pieces = [piece for piece in normalized_term.split() if piece]
                                return bool(pieces) and all(
                                    re.search(r"(?<!\w)" + re.escape(piece.rstrip("s")) + r"\w*(?!\w)", normalized_source, re.I)
                                    for piece in pieces
                                )

                            # Application reconciliation is recorded on the
                            # rule verdict envelope.  Clause rows may carry
                            # their own reasons, but must not lose the trusted
                            # parent proof while the full-claim guard validates
                            # the exact child evidence.
                            supplied_reason_codes = (
                                set(raw.get("disagreement_reason_codes") or [])
                                | set(supplied.get("disagreement_reason_codes") or [])
                            )
                            semantic_override_eligible = bool(
                                "deterministic_explicit_prohibition_override" in supplied_reason_codes
                                or (
                                    "semantic_entailment_audit_confirmed_violation" in supplied_reason_codes
                                    and "application_exact_subject_predicate_override" in supplied_reason_codes
                                )
                            )
                            evidence_semantic_entails = (
                                semantic_override_eligible
                                and clause_verdict == "FAIL"
                                and
                                evidence_scope.get("status") == "MATCH"
                                and any(normalized_term_present(term, evidence_text) for term in distinctive_terms)
                            )
                            candidate_scope = {
                                "status": "MATCH" if assertion_identity_valid else "MISMATCH"
                            }
                            candidate_semantic_entails = (
                                semantic_override_eligible
                                and
                                candidate_scope.get("status") == "MATCH"
                                and any(normalized_term_present(term, candidate_text) for term in distinctive_terms)
                            )
                            evidence_entails = evidence_generic or evidence_semantic_entails
                            candidate_entails = candidate_generic or candidate_semantic_entails
                        if evidence_entails:
                            clause_verdict = "FAIL"
                            reconciliation_source = "deterministic_full_claim_guard"
                            if str(entailment.get("typed_claim_kind") or "") == "causal_knowledge":
                                supplied = deepcopy(supplied)
                                supplied["rationale"] = (
                                    "Italus verified an explicit prohibited causal-knowledge claim "
                                    "in the exact saved prose."
                                )
                        elif precision_claims:
                            if candidate_entails:
                                clause_verdict = "UNKNOWN"
                                reconciliation_source = "full_claim_evidence_mismatch"
                                grounding_reasons.append("forbidden_fail_full_claim_not_cited")
                            else:
                                clause_verdict = "PASS"
                                clause_evidence = []
                                reconciliation_source = "deterministic_precision_guard"
                                supplied = deepcopy(supplied)
                                supplied["rationale"] = (
                                    "Italus rejected the proposed violation because the saved prose "
                                    "does not establish the complete prohibited claim."
                                )
                        elif str(entailment.get("typed_claim_kind") or "") == "causal_knowledge":
                            if "ambiguous" in {typed_evidence_state, typed_candidate_state}:
                                clause_verdict = "UNKNOWN"
                                reconciliation_source = "typed_claim_ambiguous"
                                grounding_reasons.append("forbidden_typed_claim_ambiguous")
                            elif candidate_entails:
                                clause_verdict = "UNKNOWN"
                                reconciliation_source = "typed_claim_evidence_mismatch"
                                grounding_reasons.append("forbidden_typed_claim_not_cited")
                            else:
                                clause_verdict = "PASS"
                                clause_evidence = []
                                reconciliation_source = "deterministic_typed_claim_guard"
                                supplied = deepcopy(supplied)
                                supplied["rationale"] = (
                                    "Italus rejected the proposed violation because the saved prose "
                                    "does not assert the complete prohibited causal-knowledge claim."
                                )
                        elif clause_verdict == "FAIL" and not (
                            str(supplied.get("italus_final_verdict") or "").upper() == "FAIL"
                            and (supplied.get("application_reconciliation") or {}).get(
                                "exact_saved_text_verified"
                            ) is True
                            and "semantic_entailment_audit_confirmed_violation"
                            in (supplied.get("disagreement_reason_codes") or [])
                            and "application_exact_subject_predicate_override"
                            in (supplied.get("disagreement_reason_codes") or [])
                        ):
                            # The local model may cite an exact sentence while
                            # binding it to the wrong prohibition. Re-run the
                            # canonical negative-rule impact screen against
                            # each cited sentence and the complete saved draft.
                            # Explicit negation is compliance evidence, not an
                            # affirmative violation.
                            rule_instruction = str(
                                requested_rule.get("instruction")
                                or expected_clause.get("label")
                                or instruction
                            )
                            second_movement_rule = bool(re.search(
                                r"\bsecond\s+movement\s+event\b",
                                rule_instruction,
                                re.I,
                            ))
                            storm_replay_rule = bool(
                                re.search(r"\b(?:storm|lightning)\b", rule_instruction, re.I)
                                and re.search(r"\b(?:attach|repeat|replay|restate|retell)\w*\b", rule_instruction, re.I)
                            )
                            affirmative_evidence: list[str] = []
                            candidate_affirmative: list[str] = []
                            for source_text, accepted in (
                                (evidence_text, affirmative_evidence),
                                (candidate_text, candidate_affirmative),
                            ):
                                for sentence_match in re.finditer(
                                    r"\S.*?(?:[.!?](?=\s|$)|$)",
                                    source_text,
                                    re.S,
                                ):
                                    sentence = sentence_match.group(0).strip()
                                    if not sentence:
                                        continue
                                    risk_aligned = semantic_rule_pipeline_service.negative_rule_edit_has_candidate_risk(
                                        requested_rule,
                                        sentence,
                                    )
                                    if storm_replay_rule:
                                        risk_aligned = bool(
                                            re.search(r"\b(?:storm|lightning|thunder)\w*\b", sentence, re.I)
                                            and re.search(
                                                r"\b(?:again|attach\w*|flashback|recount\w*|repeat\w*|"
                                                r"replay\w*|restate\w*|retell\w*|589)\b",
                                                sentence,
                                                re.I,
                                            )
                                        )
                                    if second_movement_rule:
                                        risk_aligned = bool(
                                            re.search(
                                                r"\b(?:Italus|pine|tree|marker|markers|stone|stones)\b"
                                                r"[^.!?]{0,48}\b(?:move\w*|shift\w*|displac\w*)\b",
                                                sentence,
                                                re.I,
                                            )
                                            or re.search(
                                                r"\b(?:move\w*|shift\w*|displac\w*)\b"
                                                r"[^.!?]{0,48}\b(?:Italus|pine|tree|marker|markers|stone|stones)\b",
                                                sentence,
                                                re.I,
                                            )
                                        )
                                        recurrence_cue = bool(
                                            re.search(
                                                r"\b(?:move\w*|shift\w*|displac\w*)\b"
                                                r"[^.!?]{0,20}\b(?:again|another|once\s+more|second\s+time)\b",
                                                sentence,
                                                re.I,
                                            )
                                            or re.search(
                                                r"\b(?:again|another|once\s+more|second\s+time)\b"
                                                r"[^.!?]{0,20}\b(?:move\w*|shift\w*|displac\w*)\b",
                                                sentence,
                                                re.I,
                                            )
                                        )
                                        first_event_recollection = bool(re.search(
                                            r"\b(?:first\s+(?:morning|movement|time)|had\s+moved|"
                                            r"remember\w*|recollect\w*|recalled|thought\s+of|"
                                            r"understood\s+that|knew\s+that|could\s+account\s+for)\b",
                                            sentence,
                                            re.I,
                                        ))
                                        if first_event_recollection and not recurrence_cue:
                                            risk_aligned = False
                                    explicit_negation = bool(
                                        re.search(
                                            r"\b(?:did\s+not|does\s+not|had\s+not|has\s+not|"
                                            r"not|never|no|without|neither)\b[^.!?]{0,80}"
                                            r"\b(?:age|identity|intend\w*|know\w*|move\w*|nerve|palm|"
                                            r"prophe\w*|reaction|reflex|scar\w*|shift\w*|speak\w*|"
                                            r"speech|telepath\w*|vision\w*|word\w*)\b",
                                            sentence,
                                            re.I,
                                        )
                                    )
                                    if risk_aligned and not explicit_negation:
                                        accepted.append(sentence)
                            if affirmative_evidence:
                                clause_verdict = "FAIL"
                                reconciliation_source = "deterministic_rule_predicate_guard"
                            elif not candidate_affirmative:
                                clause_verdict = "PASS"
                                clause_evidence = []
                                reconciliation_source = "deterministic_rule_misalignment_guard"
                                supplied = deepcopy(supplied)
                                supplied["rationale"] = (
                                    "Italus rejected the proposed violation because neither the cited "
                                    "passage nor the saved draft asserts the prohibited subject and predicate."
                                )
                            else:
                                clause_verdict = "UNKNOWN"
                                reconciliation_source = "full_claim_evidence_mismatch"
                                grounding_reasons.append("forbidden_fail_full_claim_not_cited")
                        elif clause_verdict == "FAIL":
                            # The local pipeline already completed a narrow
                            # exact-sentence entailment check, extracted the
                            # governed subject and predicate spans, verified
                            # those spans against saved prose, and reconciled
                            # the model result. Do not run the older lexical
                            # overlap guard a second time and erase that proof.
                            reconciliation_source = "trusted_application_reconciliation"
                if (
                    not assertion_identity_valid
                    and reconciliation_source != "deterministic_subject_absence"
                ):
                    clause_verdict = "UNKNOWN"
                    clause_evidence = []
                    reconciliation_source = "assertion_identity_rejected"
                cleaned_clause = {"assertion_id":expected_assertion_id,"clause_id":clause_id,"kind":kind,"label":str(expected_clause.get("label") or ""),"verdict":clause_verdict,"rationale":str(supplied.get("rationale") or "").strip(),"evidence_excerpts":clause_evidence,"reconciliation_source":reconciliation_source}
                if kind == "simile_candidate":
                    cleaned_clause["classification"] = clause_classification or "REVIEW"
                clause_results_clean.append(cleaned_clause)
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
                deterministic_required_absence = any(
                    clause.get("reconciliation_source") in {
                        "deterministic_required_entity_absence",
                        "deterministic_required_subject_absence",
                    }
                    for clause in clause_results_clean
                )
                grounding_application_override = verdict == "PASS" or deterministic_required_absence
                if verdict == "FAIL" and deterministic_required_absence:
                    missing_labels = [
                        str(clause.get("label") or "")
                        for clause in clause_results_clean
                        if clause.get("reconciliation_source") in {
                            "deterministic_required_entity_absence",
                            "deterministic_required_subject_absence",
                        }
                    ]
                    rationale = (
                        "Italus searched the complete saved chapter and did not find the required "
                        f"participant{'s' if len(missing_labels) != 1 else ''}: "
                        + ", ".join(missing_labels)
                        + "."
                    )
                if verdict == "PASS" and any(
                    clause.get("reconciliation_source") == "deterministic_authorized_presentation"
                    for clause in clause_results_clean
                ):
                    rationale = (
                        "Italus verified the required event through its authorized narrative presentation; "
                        "the canonical event label did not need to appear literally."
                    )
                if verdict == "FAIL":
                    typed_causal_failures = [
                        clause for clause in clause_results_clean
                        if clause.get("verdict") == "FAIL"
                        and clause.get("reconciliation_source") == "deterministic_full_claim_guard"
                        and "causal" in str(clause.get("rationale") or "").casefold()
                    ]
                    if typed_causal_failures:
                        rationale = str(typed_causal_failures[0].get("rationale") or "").strip()
                if verdict == "UNKNOWN":
                    grounding_reasons.append("contract_clause_unresolved")
                    qualitative_unresolved = [
                        clause for clause in clause_results_clean
                        if clause.get("reconciliation_source") == "qualitative_evidence_not_rule_aligned"
                    ]
                    if qualitative_unresolved:
                        rationale = (
                            "The cited passage is exact saved text, but it does not establish the "
                            "specific qualitative requirement on this card. Review the quoted passage "
                            "against the governing rule before acceptance."
                        )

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

        # A broad chapter-level POV PASS cannot be accepted when every
        # authorized interior identity is absent but the exact saved prose
        # directly enters a private mind.  The model still performs the
        # semantic reading; this application check enforces the closed POV
        # identity set supplied by the project contract.
        if verdict == "PASS" and rule_type == "POV_CONTRACT":
            contract = requested_rule.get("grounding_contract") or {}
            pov_contract = contract.get("pov_contract") or requested_rule.get("parameters") or {}
            authorized_presentations = [
                str(value or "").strip()
                for value in contract.get("authorized_interior_presentations") or []
                if str(value or "").strip()
            ]
            if not authorized_presentations:
                authorized_presentations = [
                    str(ref.get("label") or "").strip()
                    for ref in pov_contract.get("character_refs") or []
                    if isinstance(ref, dict) and str(ref.get("label") or "").strip()
                ]
            authorized_identity_present = any(
                re.search(
                    r"(?<!\w)" + re.escape(presentation) + r"(?!\w)",
                    candidate_text,
                    re.I,
                )
                for presentation in authorized_presentations
            )
            private_interior_passages = [
                match.group(0).strip()
                for match in re.finditer(r"\S.*?(?:[.!?](?=\s|$)|$)", candidate_text, re.S)
                if semantic_rule_pipeline_service.pov_edit_requires_semantic_review(
                    requested_rule,
                    [match.group(0).strip()],
                )
            ]
            if (
                bool((pov_contract or {}).get("configured"))
                and authorized_presentations
                and not authorized_identity_present
                and private_interior_passages
            ):
                verdict = "FAIL"
                excerpts = private_interior_passages[:3]
                rationale = (
                    "The saved chapter directly enters a private mind, but none of the "
                    "characters authorized for interior access appears in the chapter."
                )
                grounding_reasons.append(
                    "pov_authorized_subject_absent_with_private_interior"
                )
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
                    if not re.search(r"\b(?:pov|perspective|viewpoint|interior|focal|omniscient|person)\b", rationale, re.I):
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
        grounded_failed_clause = any(
            c["verdict"] == "FAIL" and bool(c["evidence_excerpts"])
            for c in clause_results_clean
        )
        if verdict == "FAIL" and rule_type == "POV_CONTRACT":
            pov_rationale_aligned = bool(re.search(
                r"\b(?:pov|perspective|interior|viewpoint|focal|omniscient|first[- ]person|third[- ]person)\b",
                rationale,
                re.I,
            ))
            if not pov_rationale_aligned:
                verdict = "UNKNOWN"
                rationale = (
                    "The proposed POV violation discussed a different rule instead of the configured "
                    "viewpoint and interior-access contract. Italus did not apply it to this card."
                )
                grounding_reasons.append("pov_fail_rationale_not_aligned")
                grounding_application_override = False
            pov_evidence_grounded = bool(excerpts) and any(
                semantic_rule_pipeline_service.pov_edit_requires_semantic_review(
                    requested_rule, [excerpt]
                )
                for excerpt in excerpts
            )
            if verdict == "FAIL" and not pov_evidence_grounded:
                application_pov_risks = list(requested_rule.get("candidate_risk_details") or [])
                if not application_pov_risks:
                    application_pov_risks = list(requested_rule.get("candidate_risk_evidence") or [])
                if not application_pov_risks:
                    verdict = "PASS"
                    rationale = (
                        "Italus rejected the unsupported POV violation. The cited passage contains "
                        "observable action rather than unauthorized private thought, memory, feeling, or knowledge."
                    )
                    grounding_application_override = True
                else:
                    verdict = "UNKNOWN"
                    rationale = (
                        "The proposed POV violation was not grounded to an exact passage "
                        "showing a viewpoint or interior-access change."
                    )
                    grounding_reasons.append("pov_fail_not_grounded_to_pov_evidence")
                    grounding_application_override = False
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
            if not fail_evidence_grounded:
                fail_evidence_grounded = any(
                    semantic_rule_pipeline_service.negative_rule_edit_has_candidate_risk(
                        requested_rule, excerpt
                    )
                    for excerpt in excerpts
                )
            if (
                not fail_evidence_grounded
                and not complete_required_omission
                and not grounded_failed_clause
            ):
                complete_text_has_risk = (
                    semantic_rule_pipeline_service.negative_rule_edit_has_candidate_risk(
                        requested_rule, candidate_text
                    )
                )
                continuity_no_replay = (
                    (requested_rule.get("parameters") or {}).get("continuity_no_replay") is True
                )
                if (
                    not continuity_no_replay
                    and not fail_risk_excerpts
                    and not complete_text_has_risk
                ):
                    verdict = "PASS"
                    rationale = (
                        "Italus rejected the unsupported violation: the complete saved chapter "
                        "contains neither the governed entity nor the prohibited predicate."
                    )
                    excerpts = []
                    grounding_application_override = True
                else:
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
                clause_id = str(clause.get("clause_id") or "")
                reconciled_clause = next(
                    (item for item in clause_results_clean if item.get("clause_id") == clause_id),
                    None,
                )
                if (
                    clause.get("relation_grounding_required_for_fail") is True
                    and reconciled_clause is not None
                    and reconciled_clause.get("verdict") == "FAIL"
                ):
                    relation_entities.extend(list(clause.get("relation_entities") or []))
        if (
            verdict == "FAIL"
            and len(relation_entities) >= 2
            and not complete_required_omission
        ):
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
                    "pov_fail_not_grounded_to_pov_evidence",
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
        unresolved_risk_rule = (
            rule_type == "CHAPTER_RESTRICTION"
            or "FORBIDDEN" in rule_type
            or "REVEAL" in rule_type
            or "STORY_CONTROL" in rule_type
        )
        pass_downgraded_for_unresolved_risk = (
            original_verdict == "PASS"
            and bool(risk_evidence)
            and unresolved_risk_rule
        )
        if pass_downgraded_for_unresolved_risk:
            verdict = "UNKNOWN"
            rationale = semantic_risk_evidence_service.author_summary(requested_rule, risk_evidence)
        downgraded = verdict == "FAIL" and not excerpts and not grounding_application_override
        if verdict == "FAIL" and not excerpts and not grounding_application_override:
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
        supplied_local_classification = str(raw.get("local_classification") or "").upper()
        completed_review = (
            verdict == "UNKNOWN"
            and not missing_provider_verdict
            and not duplicate_verdict_conflict
            and (
                supplied_local_classification == "REVIEW"
                or "simile_classification_missing" in grounding_reasons
                or "simile_candidates_require_author_review" in grounding_reasons
            )
        )
        reconciled_local_classification = (
            "REVIEW" if pass_downgraded_for_unresolved_risk or grounding_downgraded or completed_review
            else str(raw.get("local_classification") or "")
        )
        if verdict == "FAIL" and any(
            clause.get("reconciliation_source") in {
                "deterministic_required_entity_absence",
                "deterministic_required_subject_absence",
            }
            for clause in clause_results_clean
        ):
            reconciled_local_classification = "ABSENT"
        if (
            verdict == "FAIL"
            and "pov_authorized_subject_absent_with_private_interior" in grounding_reasons
        ):
            reconciled_local_classification = "VIOLATION"
        rationale = re.sub(
            r"\bE\d+\b(?:\s*[-\u2013\u2014]\s*E?\d+)?",
            "the cited passage",
            rationale,
            flags=re.IGNORECASE,
        )
        for clause in clause_results_clean:
            clause["rationale"] = re.sub(
                r"\bE\d+\b(?:\s*[-\u2013\u2014]\s*E?\d+)?",
                "the cited passage",
                str(clause.get("rationale") or ""),
                flags=re.IGNORECASE,
            )
        if (
            trust_application_reconciliation
            and str(raw.get("italus_final_verdict") or "").upper() in {"PASS", "FAIL", "UNKNOWN"}
        ):
            application_verdict = str(raw["italus_final_verdict"]).upper()
            application_clauses = {
                str(item.get("clause_id") or ""): item
                for item in list(raw.get("clause_results") or [])
                if isinstance(item, dict)
            }
            expected_ids = {
                str(item.get("clause_id") or "")
                for item in expected_clauses
            }
            application_clause_verdicts = {
                str(item.get("verdict") or "").upper()
                for item in application_clauses.values()
            }
            normalized_clauses = {
                str(item.get("clause_id") or ""): item
                for item in clause_results_clean
                if isinstance(item, dict)
            }
            normalized_verdicts = {
                str(item.get("verdict") or "").upper()
                for item in normalized_clauses.values()
            }
            failed_application_ids = {
                clause_id
                for clause_id, item in application_clauses.items()
                if str(item.get("verdict") or "").upper() == "FAIL"
            }
            application_reason_codes = {
                str(value)
                for value in list(raw.get("disagreement_reason_codes") or [])
                if str(value).strip()
            }
            application_reconciliation = raw.get("application_reconciliation")
            if not isinstance(application_reconciliation, dict):
                application_reconciliation = {}
            certified_semantic_fail = (
                application_verdict == "FAIL"
                and application_reconciliation.get("exact_saved_text_verified") is True
                and bool({
                    "qualitative_alignment_audit_found_violation",
                    "semantic_entailment_audit_confirmed_violation",
                }.intersection(application_reason_codes))
                and bool(failed_application_ids)
                and all(
                    bool((application_clauses.get(clause_id) or {}).get("evidence_excerpts"))
                    for clause_id in failed_application_ids
                )
            )
            independently_supported_application = (
                bool(expected_ids)
                and set(normalized_clauses) == expected_ids
                and (
                    application_verdict == "PASS"
                    and normalized_verdicts == {"PASS"}
                    or application_verdict == "FAIL"
                    and bool(failed_application_ids)
                    and (
                        certified_semantic_fail
                        or all(
                            str((normalized_clauses.get(clause_id) or {}).get("verdict") or "").upper() == "FAIL"
                            and bool((normalized_clauses.get(clause_id) or {}).get("evidence_excerpts"))
                            for clause_id in failed_application_ids
                        )
                    )
                    or application_verdict == "UNKNOWN"
                    and "FAIL" not in normalized_verdicts
                    and "UNKNOWN" in normalized_verdicts
                )
            )
            clauses_consistent = (
                independently_supported_application
                and (
                    set(application_clauses) == expected_ids
                    and (
                        application_verdict == "PASS"
                        and application_clause_verdicts == {"PASS"}
                        or application_verdict == "FAIL"
                        and "FAIL" in application_clause_verdicts
                        or application_verdict == "UNKNOWN"
                        and "UNKNOWN" in application_clause_verdicts
                    )
                )
            )
            if clauses_consistent:
                verdict = application_verdict
                rationale = str(raw.get("rationale") or rationale)
                grounding_application_override = True
                grounding_reasons = [
                    str(value)
                    for value in list(raw.get("disagreement_reason_codes") or [])
                    if str(value).strip()
                ]
                for clause in clause_results_clean:
                    application_clause = application_clauses.get(str(clause.get("clause_id") or ""))
                    if application_clause:
                        clause["verdict"] = str(application_clause.get("verdict") or clause["verdict"]).upper()
                        clause["rationale"] = str(application_clause.get("rationale") or clause["rationale"])
                        clause["evidence_excerpts"] = [
                            str(value)
                            for value in list(application_clause.get("evidence_excerpts") or [])
                            if str(value) and str(value) in candidate_text
                        ]
                        clause["reconciliation_source"] = str(
                            application_clause.get("reconciliation_source")
                            or "trusted_application_reconciliation"
                        )
                excerpts = []
                for clause in clause_results_clean:
                    for value in clause.get("evidence_excerpts") or []:
                        if value not in excerpts:
                            excerpts.append(value)
        # Clause reconciliation is the final authority for a compound rule.
        # A broad lexical risk candidate cannot keep the parent in review after
        # every independently identified proposition has passed. Conversely,
        # a parent FAIL is retained only through an independently verified
        # failed child above.
        if clause_results_clean and all(
            str(item.get("verdict") or "").upper() == "PASS"
            for item in clause_results_clean
        ):
            verdict = "PASS"
            pass_downgraded_for_unresolved_risk = False
            grounding_downgraded = False
            completed_review = False
            reconciled_local_classification = (
                "ABSENT"
                if expected_clauses
                and all(
                    str(item.get("validation_semantics") or "").upper()
                    == "AUTHORIZED_CONTEXT"
                    for item in expected_clauses
                )
                else "COMPLIANT"
            )
            author_reconciliation = None
            if not any(
                str(item.get("reconciliation_source") or "").startswith(
                    "deterministic_authorized_presentation"
                )
                for item in clause_results_clean
            ):
                rationale = "All independently evaluated contract requirements passed."
        cleaned.append({
            "rule_id": rule_id,
            "verdict": verdict,
            "provider_verdict": original_verdict,
            "local_classification": reconciled_local_classification,
            "raw_local_classification": raw_local_classification,
            "author_resolution_eligible": verdict != "PASS" and (
                pass_downgraded_for_unresolved_risk
                or raw.get("author_resolution_eligible") is True
                or completed_review
                or (
                    grounding_downgraded
                    and not missing_provider_verdict
                    and not duplicate_verdict_conflict
                )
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


def reconcile_paid_verdicts_with_prior_exact_passes(
    verdicts: list[dict[str, Any]],
    prior_exact_verdicts: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Keep an exact-content PASS when a later paid audit is merely inconclusive.

    A new exact FAIL remains authoritative. An inconclusive UNKNOWN cannot
    erase a completed PASS for the same text and contract, even when the
    provider attached context that it could not classify as a violation.
    """
    reconciled: list[dict[str, Any]] = []
    for supplied in verdicts:
        item = deepcopy(supplied)
        rule_id = str(item.get("rule_id") or "")
        prior = prior_exact_verdicts.get(rule_id)
        if (
            item.get("verdict") == "UNKNOWN"
            and isinstance(prior, dict)
            and prior.get("verdict") == "PASS"
        ):
            reconciliation = deepcopy(item.get("evidence_reconciliation") or {})
            reconciliation.update({
                "prior_exact_pass_preserved": True,
                "prior_semantic_validation_id": str(prior.get("semantic_validation_id") or ""),
                "prior_provider_id": str(prior.get("provider_id") or ""),
            })
            item["verdict"] = "PASS"
            item["provider_verdict"] = str(item.get("provider_verdict") or "UNKNOWN")
            item["rationale"] = (
                "The paid audit supplied no completed violation verdict. Italus preserved the "
                "completed PASS already established for this exact saved text and validator contract."
            )
            item["evidence_reconciliation"] = reconciliation
            item["author_resolution_eligible"] = False
            item["author_reconciliation"] = None
        reconciled.append(item)
    return reconciled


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
    from app.services import approved_continuity_service

    upstream_correction = approved_continuity_service.get_upstream_correction_boundary(
        project_id,
        book_number=int(context.get("book_number") or 0),
        chapter_number=int(context.get("chapter_number") or 0),
    )
    if upstream_correction is not None:
        raise CandidateSemanticValidationExecutionError(
            "SEMANTIC_VALIDATION_UPSTREAM_CORRECTION_OPEN",
            (
                f"Chapter {int(upstream_correction.get('chapter_number') or 0)} "
                "is open for correction. Finish and recommit it before escalating "
                "validation for this later chapter."
            ),
            details={
                "correction": deepcopy(upstream_correction),
                "provider_call_attempted": False,
            },
        )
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
        validation, include_local_resolved=True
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

    batch_total = int(execution_plan["planned_call_count"] or 0)
    rule_total = len(list(provider_input.get("rules") or []))
    candidate_semantic_validation_store_service.update_intent_progress(
        project_id, sem_id,
        phase="preparing_provider_audit", phase_index=1, phase_total=4,
        model_id=lineage["model_id"], batch_current=0, batch_total=batch_total,
        cards_completed=0, cards_total=rule_total,
        author_message=(
            f"Italus prepared {rule_total} validation result{'' if rule_total == 1 else 's'} "
            f"for {batch_total} bounded provider request{'' if batch_total == 1 else 's'}."
        ),
    )

    executor = direct_executor or provider_direct_generation_service.execute_direct_generation
    candidate_text = str((validation.get("candidate") or {}).get("text") or "")
    prior_exact_passes: dict[str, dict[str, Any]] = {}
    for prior_receipt in candidate_semantic_validation_store_service.receipts_for_generation(
        project_id, generation_id
    ):
        if (
            str(prior_receipt.get("content_sha256") or "").lower() != content_sha
            or str(prior_receipt.get("validator_contract_sha256") or "").lower() != contract_sha
            or str(prior_receipt.get("provider_status") or "") not in {"completed", "local_completed"}
        ):
            continue
        for prior_verdict in prior_receipt.get("verdicts") or []:
            if not isinstance(prior_verdict, dict) or prior_verdict.get("verdict") != "PASS":
                continue
            enriched_prior = deepcopy(prior_verdict)
            enriched_prior["semantic_validation_id"] = str(
                prior_receipt.get("semantic_validation_id") or ""
            )
            enriched_prior["provider_id"] = str(prior_receipt.get("provider_id") or "")
            prior_exact_passes[str(prior_verdict.get("rule_id") or "")] = enriched_prior
    provider_results: list[dict[str, Any]] = []
    committed_usage_events: list[dict[str, Any]] = []
    segmented_verdicts: list[dict[str, Any]] = []
    for batch_index, batch in enumerate(execution_plan["batches"], start=1):
        batch_rule_titles = [
            str(rule.get("title") or rule.get("rule_id") or "Validation result")
            for rule in list(batch.get("rules") or [])
        ]
        candidate_semantic_validation_store_service.update_intent_progress(
            project_id, sem_id,
            phase="provider_semantic_review", phase_index=2, phase_total=4,
            model_id=lineage["model_id"], batch_current=batch_index - 1,
            batch_total=batch_total, cards_completed=len(segmented_verdicts),
            cards_total=rule_total, current_card_titles=batch_rule_titles,
            author_message=(
                f"{lineage['provider_id']} / {lineage['model_id']} is checking provider batch "
                f"{batch_index} of {batch_total}. Completed batches remain recorded while the audit continues."
            ),
        )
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
            provider_error_message = str(
                (exc.details or {}).get("provider_error_message") or ""
            ).strip()
            message = str(exc)
            if provider_error_message:
                message = f"{message} Provider detail: {provider_error_message}"
            candidate_semantic_validation_store_service.mark_intent_failed(
                project_id, sem_id, code="SEMANTIC_PROVIDER_EXECUTION_FAILED",
                message=message,
                reconciliation_required=bool(committed_usage_events) or bool(exc.reconciliation_required),
                details={
                    "completed_segment_count": len(committed_usage_events),
                    "provider_http_status": exc.http_status,
                    "provider_request_id": exc.request_id,
                    **dict(exc.details or {}),
                },
            )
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
                evidence_catalog=batch.get("evidence_catalog") or [],
            ))
        except CandidateSemanticValidationExecutionError as exc:
            candidate_semantic_validation_store_service.mark_intent_failed(
                project_id, sem_id, code=exc.code, message=str(exc),
                reconciliation_required=True,
            )
            raise
        candidate_semantic_validation_store_service.update_intent_progress(
            project_id, sem_id,
            phase="provider_semantic_review", phase_index=2, phase_total=4,
            model_id=lineage["model_id"], batch_current=batch_index,
            batch_total=batch_total, cards_completed=len(segmented_verdicts),
            cards_total=rule_total, current_card_titles=batch_rule_titles,
            author_message=(
                f"Italus accepted provider batch {batch_index} of {batch_total} and is preserving its usage and verdict evidence."
            ),
        )

    candidate_semantic_validation_store_service.update_intent_progress(
        project_id, sem_id,
        phase="reconciling_provider_results", phase_index=3, phase_total=4,
        model_id=lineage["model_id"], batch_current=batch_total, batch_total=batch_total,
        cards_completed=len(segmented_verdicts), cards_total=rule_total,
        author_message="Italus is reconciling the provider classifications against exact saved text and prior exact-content results.",
    )
    verdicts = _merge_segmented_verdicts(
        segmented_verdicts, list(provider_input.get("rules") or [])
    )
    verdicts = reconcile_paid_verdicts_with_prior_exact_passes(
        verdicts, prior_exact_passes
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
    candidate_semantic_validation_store_service.update_intent_progress(
        project_id, sem_id,
        phase="committing_provider_receipt", phase_index=4, phase_total=4,
        model_id=lineage["model_id"], batch_current=batch_total, batch_total=batch_total,
        cards_completed=len(verdicts), cards_total=rule_total,
        author_message="Italus accepted the complete provider audit and is committing the exact-content receipt and updated cards.",
    )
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
