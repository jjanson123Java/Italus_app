"""Provider-neutral H5 composition/editorial orchestration."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Callable

from app.services import generation_quality_gate_service, semantic_risk_evidence_service


SCHEMA_VERSION = "h5_two_pass_editorial_v1"


class TwoPassEditorialError(RuntimeError):
    def __init__(self, code: str, message: str, *, pass_result: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.pass_result = dict(pass_result or {})


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _pass_record(role: str, result: dict[str, Any]) -> dict[str, Any]:
    text = str(result.get("output_text") or "")
    return {
        "role": role,
        "text": text,
        "sha256": _sha(text),
        "stop_reason": str(result.get("stop_reason") or "").strip() or None,
        "provider_request_id": str(result.get("provider_request_id") or "").strip() or None,
        "provider_status": str(result.get("provider_status") or "").strip(),
        "returned_model_id": str(result.get("returned_model_id") or "").strip(),
        "received_at": result.get("received_at"),
        "usage": dict(result.get("usage") or {}),
    }


def _require_complete_composition(record: dict[str, Any]) -> None:
    if not str(record.get("text") or "").strip():
        raise TwoPassEditorialError("H5_COMPOSITION_EMPTY", "Composition pass returned no prose.", pass_result=record)
    if str(record.get("stop_reason") or "").lower() in {"max_tokens", "max_output_tokens", "length", "token_limit"}:
        raise TwoPassEditorialError("H5_COMPOSITION_TRUNCATED", "Composition pass was truncated; editorial execution is blocked.", pass_result=record)


def build_correction_manifest(
    *, composition_text: str, composition_quality_gate: dict[str, Any],
    system_text: str, target_output: dict[str, Any],
    validation_rules: list[dict[str, Any]] | None = None,
    semantic_authority: dict[str, Any] | None = None,
) -> dict[str, Any]:
    metrics: dict[str, Any] = {}
    for blocker in composition_quality_gate.get("blockers") or []:
        if not isinstance(blocker, dict) or blocker.get("code") != "DETERMINISTIC_PROSE_FAILURE":
            continue
        name = str(blocker.get("metric") or "")
        entry = {
            "actual": blocker.get("measurement"),
            "operator": blocker.get("operator"),
            "threshold": blocker.get("threshold"),
            "required_action": str(blocker.get("message") or ""),
        }
        if name == "word_count":
            threshold = blocker.get("threshold")
            minimum = int((threshold or {}).get("minimum") or 0) if isinstance(threshold, dict) else int(threshold or 0)
            actual = int(blocker.get("measurement") or 0)
            entry.update({"minimum": minimum, "required_additional_words": max(minimum - actual, 0)})
        metrics[name] = entry

    rule_corrections = []
    rule_requirements = []
    for rule in list(validation_rules or []):
        if not isinstance(rule, dict) or str(rule.get("evaluation_mode") or "").upper() == "DETERMINISTIC":
            continue
        rule_requirements.append({
            "rule_id": str(rule.get("rule_id") or ""),
            "rule_type": str(rule.get("rule_type") or ""),
            "source_type": str(rule.get("source_type") or ""),
            "requirement": str(rule.get("instruction") or ""),
            "required_action": "Verify the edited draft satisfies this exact requirement; correct it if it does not.",
        })
        evidence = semantic_risk_evidence_service.rule_risk_evidence(
            rule, composition_text, semantic_authority=semantic_authority or {}, limit=8
        )
        if evidence:
            rule_corrections.append({
                "rule_id": str(rule.get("rule_id") or ""),
                "rule_type": str(rule.get("rule_type") or ""),
                "entity": str(evidence[0].get("entity") or ""),
                "governing_rule": str(rule.get("instruction") or ""),
                "required_correction": str(rule.get("instruction") or ""),
                "risk_passages": evidence,
                "preserve_authorized_story_facts": True,
            })
    risks = [entry["excerpt"] for correction in rule_corrections for entry in correction["risk_passages"]][:24]
    payload = {
        "schema_version": "h5_pass1_correction_manifest_v1",
        "deterministic_failures": metrics,
        "candidate_risk_passages": risks,
        "rule_specific_corrections": rule_corrections,
        "rule_specific_requirements": rule_requirements,
        "target_output": dict(target_output or {}),
        "instructions": [
            "Correct every deterministic failure to its stated bound.",
            "Resolve each risk passage against the governing canon/reveal restriction; remove or rewrite it when unauthorized.",
            "Verify every rule-specific requirement against the edited draft, including events, participants, locations, POV, and reveal boundaries.",
            "Preserve authorized facts, event sequence, POV, participants, locations, and required beats.",
        ],
    }
    payload["sha256"] = _sha(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return payload


def build_editorial_request(
    *, system_text: str, composition_text: str, target_output: dict[str, Any],
    correction_manifest: dict[str, Any],
) -> dict[str, str]:
    composition_sha256 = _sha(composition_text)
    editorial_system = (
        str(system_text).rstrip()
        + "\n\nH5 EDITORIAL PASS (lower precedence than all authority above): "
        "Correct the supplied draft so it complies with the same canon, event order, reveal boundaries, POV, required beats, and prose rules. "
        "Do not invent, remove, reorder, or reinterpret authorized story facts. Return chapter prose only: no title, headings, commentary, or decorative separators."
    )
    editorial_user = (
        "Edit the exact composition draft below. Preserve its authorized narrative content while correcting every compliance defect.\n"
        f"COMPOSITION_SHA256: {composition_sha256}\n"
        "TARGET_OUTPUT_CONTRACT_JSON:\n"
        + json.dumps(dict(target_output or {}), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\nPASS1_CORRECTION_MANIFEST_JSON:\n"
        + json.dumps(dict(correction_manifest or {}), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\nBEGIN_EXACT_COMPOSITION\n"
        + composition_text
        + "\nEND_EXACT_COMPOSITION"
    )
    return {"system_text": editorial_system, "prompt_text": editorial_user}


def execute_two_pass(
    *,
    executor: Callable[..., dict[str, Any]],
    provider_id: str,
    model_id: str,
    system_text: str,
    composition_prompt_text: str,
    max_output_tokens: int,
    api_key: str,
    timeout_seconds: float,
    hard_prose_metrics: dict[str, Any],
    target_output: dict[str, Any],
    validation_rules: list[dict[str, Any]] | None = None,
    semantic_authority: dict[str, Any] | None = None,
) -> dict[str, Any]:
    common = {
        "provider_id": provider_id,
        "model_id": model_id,
        "max_output_tokens": int(max_output_tokens),
        "api_key": api_key,
        "timeout_seconds": float(timeout_seconds),
    }
    composition_result = executor(system_text=system_text, prompt_text=composition_prompt_text, **common)
    composition = _pass_record("composition", composition_result)
    _require_complete_composition(composition)

    composition_quality = generation_quality_gate_service.evaluate_output(
        composition["text"], stop_reason=composition.get("stop_reason"),
        hard_prose_metrics=hard_prose_metrics,
    )
    correction_manifest = build_correction_manifest(
        composition_text=composition["text"], composition_quality_gate=composition_quality,
        system_text=system_text, target_output=target_output,
        validation_rules=validation_rules, semantic_authority=semantic_authority,
    )

    editorial_request = build_editorial_request(
        system_text=system_text,
        composition_text=composition["text"],
        target_output=target_output,
        correction_manifest=correction_manifest,
    )
    try:
        editorial_result = executor(**editorial_request, **common)
    except Exception as exc:
        raise TwoPassEditorialError(
            "H5_EDITORIAL_PROVIDER_FAILED",
            "Editorial provider execution failed after a billable composition pass.",
            pass_result=composition,
        ) from exc
    editorial = _pass_record("editorial", editorial_result)
    quality = generation_quality_gate_service.evaluate_output(
        editorial["text"],
        stop_reason=editorial.get("stop_reason"),
        hard_prose_metrics=hard_prose_metrics,
    )
    editorial_complete = quality.get("passed") is True
    bounded_repair = {
        "eligible": not editorial_complete and bool(quality.get("blockers")),
        "requires_author_confirmation": True,
        "maximum_additional_calls": 1,
        "automatic_model_upgrade": False,
        "model_id": model_id,
        "remaining_blockers": list(quality.get("blockers") or []),
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "composition_pass": composition,
        "composition_quality_gate": composition_quality,
        "correction_manifest": correction_manifest,
        "editorial_pass": editorial,
        "editorial_request": {
            "system_sha256": _sha(editorial_request["system_text"]),
            "prompt_sha256": _sha(editorial_request["prompt_text"]),
            "composition_sha256": composition["sha256"],
            "correction_manifest_sha256": correction_manifest["sha256"],
        },
        "editorial_quality_gate": quality,
        "editorial_status": "complete" if editorial_complete else "incomplete",
        "bounded_repair": bounded_repair,
        "final_output_text": editorial["text"],
        "final_result": editorial_result,
    }
