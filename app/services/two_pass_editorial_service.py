"""Provider-neutral H5 composition/editorial orchestration."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Callable

from app.services import (
    generation_quality_gate_service,
    provider_prompt_authority_verification_service,
    semantic_risk_evidence_service,
    semantic_rule_pipeline_service,
)


SCHEMA_VERSION = "h5_two_pass_editorial_v1"


class TwoPassEditorialError(RuntimeError):
    def __init__(
        self, code: str, message: str, *, pass_result: dict[str, Any] | None = None,
        completed_passes: list[dict[str, Any]] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.pass_result = dict(pass_result or {})
        self.completed_passes = [dict(item) for item in list(completed_passes or []) if isinstance(item, dict)]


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


def _provider_target_output(target_output: dict[str, Any]) -> dict[str, Any]:
    """Return only provider-facing length authority, never validator thresholds."""

    source = dict(target_output or {})
    provider_words = dict(source.get("provider_word_count_contract") or {})
    if not provider_words:
        provider_words = dict(source.get("word_count_contract") or {})
    return {
        "content_type": str(source.get("content_type") or "text/plain"),
        "provider_drafting_target_words": int(
            provider_words.get("drafting_target_words")
            or provider_words.get("target_words")
            or provider_words.get("minimum_words")
            or 0
        ),
        "word_count_contract": provider_words,
        "requested_output_token_ceiling": source.get("requested_output_token_ceiling"),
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
    provider_safe_constraints: list[str] | None = None,
    generation_task: dict[str, Any] | None = None,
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
            provider_words = dict((target_output or {}).get("word_count_contract") or {})
            provider_floor = int(
                provider_words.get("provider_completion_floor_words")
                or provider_words.get("minimum_words")
                or minimum
            )
            entry.update({
                "minimum": provider_floor,
                "required_additional_words": max(provider_floor - actual, 0),
                "required_action": (
                    f"Expand the complete prose to at least the provider completion floor of {provider_floor} words."
                ),
            })
        metrics[name] = entry

    passing_metrics: dict[str, Any] = {}
    for name, result in dict(composition_quality_gate.get("deterministic_metrics") or {}).items():
        if not isinstance(result, dict) or result.get("passed") is not True:
            continue
        passing_metrics[str(name)] = {
            "actual": result.get("measurement"),
            "operator": result.get("operator"),
            "threshold": result.get("threshold"),
            "required_action": (
                f"{str(name).replace('_', ' ').title()} already passes and must remain within its passing bound after editing."
            ),
        }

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
    for constraint in list(provider_safe_constraints or []):
        if not isinstance(constraint, str) or not constraint.strip() or len(constraint) > 400:
            raise TwoPassEditorialError(
                "H5_PROVIDER_CONSTRAINT_INVALID",
                "Editorial provider-safe constraints must be bounded non-empty strings.",
            )
        normalized = constraint.strip()
        rule_requirements.append({
            "rule_id": "provider.constraint." + _sha(normalized)[:16],
            "rule_type": "PROVIDER_SAFE_CONSTRAINT",
            "source_type": "CURRENT_CHAPTER_AUTHORIZATION",
            "requirement": normalized,
            "required_action": (
                "Treat this as a hard current-chapter boundary. Correct any replay, "
                "re-explanation, contradiction, or unauthorized disclosure in the draft."
            ),
        })
    risks = [entry["excerpt"] for correction in rule_corrections for entry in correction["risk_passages"]][:24]
    payload = {
        "schema_version": "h5_pass1_correction_manifest_v1",
        "deterministic_failures": metrics,
        "passing_deterministic_metrics": passing_metrics,
        "candidate_risk_passages": risks,
        "rule_specific_corrections": rule_corrections,
        "rule_specific_requirements": rule_requirements,
        "target_output": dict(target_output or {}),
        "instructions": [
            "Correct every deterministic failure to its stated bound.",
            "Do not introduce a new failure in any passing_deterministic_metrics entry; preserve every stated passing bound.",
            "Resolve each risk passage against the governing canon/reveal restriction; remove or rewrite it when unauthorized.",
            "Verify every rule-specific requirement against the edited draft, including events, participants, locations, POV, and reveal boundaries.",
            "Treat every provider-safe constraint as a hard current-chapter requirement, including instructions that prior beats are already established.",
            "Do not satisfy word-count repairs by recapping, replaying, or re-explaining established material.",
            "Preserve authorized facts, event sequence, POV, participants, locations, and required beats.",
        ],
    }
    task = dict(generation_task or {})
    authority_keys = (
        "chapter_direction",
        "required_beats",
        "advisory_beats",
        "active_developments",
        "authority_dependencies",
    )
    if all(key in task for key in authority_keys):
        payload["generation_authority"] = {
            key: task[key] for key in authority_keys
        }
    word_failure = metrics.get("word_count")
    if isinstance(word_failure, dict):
        task = dict(generation_task or {})
        word_contract = dict((target_output or {}).get("word_count_contract") or {})
        actual = int(word_failure.get("actual") or 0)
        minimum = int(word_failure.get("minimum") or 0)
        drafting_target = int(
            word_contract.get("drafting_target_words")
            or word_contract.get("target_words")
            or minimum
        )
        payload["length_repair_contract"] = {
            "mode": "expansion-first",
            "actual_words": actual,
            "minimum_words": minimum,
            "drafting_target_words": max(drafting_target, minimum),
            "must_not_reduce_below_words": actual,
            "authorized_expansion_surfaces": list(task.get("authorized_expansion_surfaces") or []),
        }
    payload["sha256"] = _sha(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
    return payload


def build_editorial_request(
    *, system_text: str, composition_text: str, target_output: dict[str, Any],
    correction_manifest: dict[str, Any], author_voice_style_context: dict[str, Any] | None = None,
) -> dict[str, str]:
    composition_sha256 = _sha(composition_text)
    editorial_system = (
        str(system_text).rstrip()
        + "\n\nH5 EDITORIAL PASS (lower precedence than all authority above): "
        "Correct the supplied draft so it complies with the same canon, event order, reveal boundaries, POV, required beats, and prose rules. "
        "Never break a deterministic metric that already passed in the composition. "
        "Keep the final word count at or above the exact minimum in TARGET_OUTPUT_CONTRACT_JSON. "
        "Its preferred maximum is guidance, not a failure boundary; longer complete prose remains valid. "
        "Use the supplied Author Voice numeric ranges as soft style targets without overriding hard rules. "
        "Do not invent, remove, reorder, or reinterpret authorized story facts. Return chapter prose only: no title, headings, commentary, or decorative separators."
    )
    expansion_instruction = ""
    if isinstance(correction_manifest.get("length_repair_contract"), dict):
        expansion_instruction = (
            "This is an expansion-first editorial pass: do not compress or shorten the composition. "
            "Use only the authorized expansion surfaces in the correction manifest, reach its drafting target when possible, "
            "and never return fewer words than must_not_reduce_below_words.\n"
        )
    editorial_user = (
        "Edit the exact composition draft below. Preserve its authorized narrative content while correcting every compliance defect.\n"
        + expansion_instruction
        + f"COMPOSITION_SHA256: {composition_sha256}\n"
        "TARGET_OUTPUT_CONTRACT_JSON:\n"
        + json.dumps(dict(target_output or {}), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\nPASS1_CORRECTION_MANIFEST_JSON:\n"
        + json.dumps(dict(correction_manifest or {}), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\nGENERATION_AUTHORITY_JSON\n"
        + json.dumps(dict(correction_manifest.get("generation_authority") or {}), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n\n"
        + "\nAUTHOR_VOICE_STYLE_CONTEXT_JSON:\n"
        + json.dumps(dict(author_voice_style_context or {}), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\nBEGIN_EXACT_COMPOSITION\n"
        + composition_text
        + "\nEND_EXACT_COMPOSITION"
    )
    return {"system_text": editorial_system, "prompt_text": editorial_user}


def _simile_screen(
    text: str,
    validation_rules: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    maximum = 0
    for rule in list(validation_rules or []):
        if not isinstance(rule, dict):
            continue
        parameters = rule.get("parameters") if isinstance(rule.get("parameters"), dict) else {}
        if (
            str(rule.get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC"
            and str(parameters.get("metric") or "") == "similes"
        ):
            contract = parameters.get("contract") if isinstance(parameters.get("contract"), dict) else {}
            maximum = int(contract.get("hard_maximum") or 0)
            break
    if maximum < 1:
        return {"configured": False, "hard_maximum": 0, "candidate_count": 0, "candidate_passages": []}

    comparison_pattern = re.compile(
        r"[^.!?\n]*(?:\blike\b|\bas if\b|\bas though\b|\bresembl\w*\b|"
        r"\bsimilar to\b|\bas\s+[^,.!?]{1,40}\s+as\b)[^.!?\n]*(?:[.!?]|$)",
        re.I,
    )
    candidates = []
    for match in comparison_pattern.finditer(str(text or "")):
        excerpt = match.group(0).strip()
        if excerpt and not semantic_rule_pipeline_service.nonfigurative_simile_reason(excerpt):
            candidates.append(excerpt)
    return {
        "configured": True,
        "hard_maximum": maximum,
        "candidate_count": len(candidates),
        "candidate_passages": candidates,
        "screening_role": (
            "Bounded-repair eligibility only. Final semantic validation remains authoritative."
        ),
    }


def build_bounded_repair_request(
    *, system_text: str, editorial_text: str, editorial_quality_gate: dict[str, Any],
    target_output: dict[str, Any], simile_screen: dict[str, Any],
    repair_reasons: list[str], author_voice_style_context: dict[str, Any] | None = None,
    authorized_expansion_surfaces: list[str] | None = None,
    generation_authority: dict[str, Any] | None = None,
) -> dict[str, str]:
    word_metric = dict(
        (editorial_quality_gate.get("deterministic_metrics") or {}).get("word_count") or {}
    )
    actual_words = int(word_metric.get("measurement") or 0)
    threshold = word_metric.get("threshold")
    minimum_words = (
        int((threshold or {}).get("minimum") or 0)
        if isinstance(threshold, dict)
        else int(threshold or 0)
    )
    word_contract = dict((target_output or {}).get("word_count_contract") or {})
    drafting_target = int(
        word_contract.get("drafting_target_words")
        or word_contract.get("target_words")
        or minimum_words
    )
    word_count_repair_required = "word_count" in repair_reasons
    deterministic_metric_repairs = {
        str(item.get("metric") or ""): {
            "measurement": item.get("measurement"),
            "operator": item.get("operator"),
            "threshold": item.get("threshold"),
            "message": item.get("message"),
        }
        for item in list(editorial_quality_gate.get("blockers") or [])
        if isinstance(item, dict)
        and item.get("code") == "DETERMINISTIC_PROSE_FAILURE"
        and str(item.get("metric") or "") in repair_reasons
    }
    safety_target = actual_words
    if word_count_repair_required:
        safety_target = max(minimum_words, drafting_target)
    repair_contract = {
        "actual_words": actual_words,
        "minimum_words": minimum_words,
        "required_additional_words": (
            max(minimum_words - actual_words, 0) if word_count_repair_required else 0
        ),
        "repair_target_words": safety_target,
        "minimum_new_words_to_insert": (
            max(safety_target - actual_words, 0) if word_count_repair_required else 0
        ),
        "exact_pass2_sha256": _sha(editorial_text),
        "maximum_additional_provider_calls": 1,
        "editing_mode": (
            "targeted_expansion_and_comparison_reduction"
            if set(repair_reasons) == {"word_count", "simile_limit"}
            else "comparison_reduction"
            if "simile_limit" in repair_reasons
            else "additive_only"
            if set(repair_reasons) == {"word_count"}
            else "targeted_hard_metric_correction"
        ),
        "repair_reasons": list(repair_reasons),
        "deterministic_metric_repairs": deterministic_metric_repairs,
        "authorized_expansion_surfaces": list(authorized_expansion_surfaces or []),
        "simile_contract": {
            "hard_maximum": int(simile_screen.get("hard_maximum") or 0),
            "screened_candidate_count": int(simile_screen.get("candidate_count") or 0),
            "candidate_passages": list(simile_screen.get("candidate_passages") or []),
        },
    }
    passing_metrics = {
        str(name): {
            "actual": result.get("measurement"),
            "operator": result.get("operator"),
            "threshold": result.get("threshold"),
        }
        for name, result in dict(editorial_quality_gate.get("deterministic_metrics") or {}).items()
        if name != "word_count" and isinstance(result, dict) and result.get("passed") is True
    }
    repair_system = (
        str(system_text).rstrip()
        + "\n\nBOUNDED PROSE REPAIR (lower precedence than all authority above): "
        "Repair only the hard prose metric defects named in repair_reasons in the exact Pass 2 prose. "
        "When word count is deficient, insert consequential authorized scene development to reach the stated repair target. "
        "When the simile screen exceeds its hard maximum, reduce figurative comparisons by converting the listed candidate passages to direct literal prose. "
        "For punctuation metrics, make the smallest punctuation-only edits needed to return within the stated hard bound. "
        "Do not remove story information merely to reduce comparisons. Outside those comparison phrases, retain the existing narrative order and meaning. "
        "Preserve canon, chronology, reveal boundaries, POV, participants, locations, required beats, and all passing hard metrics. "
        "Do not recap, replay, or re-explain established material. Add consequential scene development within the authorized chapter plan. "
        "Do not add a title, headings, commentary, or decorative separators. Return the complete repaired chapter prose only."
    )
    repair_user = (
        "Repair the exact Pass 2 chapter below. This is the single permitted bounded repair call. "
        "Return the full chapter after correcting only the defects named in repair_reasons. "
        "When simile_limit is listed, reduce figurative comparisons in the supplied candidate passages while preserving their story information. "
        "Before returning, verify every deterministic_metric_repairs bound, verify the complete chapter reaches repair_target_words when word_count is listed, and contains no more than simile_contract.hard_maximum figurative similes when simile_limit is listed.\n"
        "BOUNDED_REPAIR_CONTRACT_JSON:\n"
        + json.dumps(repair_contract, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\nTARGET_OUTPUT_CONTRACT_JSON:\n"
        + json.dumps(dict(target_output or {}), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\nPASSING_HARD_METRICS_TO_PRESERVE_JSON:\n"
        + json.dumps(passing_metrics, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\nGENERATION_AUTHORITY_JSON\n"
        + json.dumps(dict(generation_authority or {}), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n\n"
        + "\nAUTHOR_VOICE_STYLE_CONTEXT_JSON:\n"
        + json.dumps(dict(author_voice_style_context or {}), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\nBEGIN_EXACT_PASS2_PROSE\n"
        + editorial_text
        + "\nEND_EXACT_PASS2_PROSE"
    )
    return {"system_text": repair_system, "prompt_text": repair_user}


def _word_count_is_only_hard_blocker(quality_gate: dict[str, Any]) -> bool:
    blockers = [item for item in list(quality_gate.get("blockers") or []) if isinstance(item, dict)]
    return bool(blockers) and all(
        item.get("code") == "DETERMINISTIC_PROSE_FAILURE"
        and str(item.get("metric") or "") == "word_count"
        for item in blockers
    )


def _repairable_hard_metric_names(quality_gate: dict[str, Any]) -> list[str]:
    blockers = [item for item in list(quality_gate.get("blockers") or []) if isinstance(item, dict)]
    if not blockers:
        return []
    repairable = {"word_count", "em_dashes", "semicolons", "colons", "ellipses"}
    if not all(
        item.get("code") == "DETERMINISTIC_PROSE_FAILURE"
        and str(item.get("metric") or "") in repairable
        for item in blockers
    ):
        return []
    return list(dict.fromkeys(str(item.get("metric") or "") for item in blockers))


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
    provider_safe_constraints: list[str] | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    common = {
        "provider_id": provider_id,
        "model_id": model_id,
        "max_output_tokens": int(max_output_tokens),
        "api_key": api_key,
        "timeout_seconds": float(timeout_seconds),
        # Authoring calls need the complete prose inside the output allowance.
        # Anthropic 5-series models otherwise default to adaptive thinking, and
        # those hidden reasoning tokens count against max_tokens.  The direct
        # provider adapter applies this flag only where the provider supports
        # a distinct reasoning channel; ordinary OpenAI text generation is
        # unchanged.
        "disable_reasoning": True,
    }
    if progress_callback:
        progress_callback({"phase": "composition_started", "pass_number": 1, "pass_total": 2})
    composition_result = executor(system_text=system_text, prompt_text=composition_prompt_text, **common)
    composition = _pass_record("composition", composition_result)
    _require_complete_composition(composition)
    if progress_callback:
        progress_callback({"phase": "composition_completed", "pass_number": 1, "pass_total": 2})

    composition_quality = generation_quality_gate_service.evaluate_output(
        composition["text"], stop_reason=composition.get("stop_reason"),
        hard_prose_metrics=hard_prose_metrics,
    )
    try:
        composition_payload = json.loads(composition_prompt_text)
    except json.JSONDecodeError:
        composition_payload = {}
    generation_task = (
        dict(composition_payload.get("generation_task") or {})
        if isinstance(composition_payload, dict) else {}
    )
    provider_target_output = _provider_target_output(target_output)
    correction_manifest = build_correction_manifest(
        composition_text=composition["text"], composition_quality_gate=composition_quality,
        system_text=system_text, target_output=provider_target_output,
        validation_rules=validation_rules, semantic_authority=semantic_authority,
        provider_safe_constraints=provider_safe_constraints,
        generation_task=generation_task,
    )
    author_voice_style_context = (
        dict(composition_payload.get("style_context") or {})
        if isinstance(composition_payload, dict) else {}
    )

    editorial_request = build_editorial_request(
        system_text=system_text,
        composition_text=composition["text"],
        target_output=provider_target_output,
        correction_manifest=correction_manifest,
        author_voice_style_context=author_voice_style_context,
    )
    generation_authority = dict(correction_manifest.get("generation_authority") or {})
    if generation_authority:
        provider_prompt_authority_verification_service.verify_provider_authority_parity(
            [
                {"role": "composition", "generation_task": generation_task},
                {"role": "editorial", "generation_task": generation_authority},
            ]
        )
    try:
        if progress_callback:
            progress_callback({"phase": "editorial_started", "pass_number": 2, "pass_total": 2})
        editorial_result = executor(**editorial_request, **common)
    except Exception as exc:
        raise TwoPassEditorialError(
            "H5_EDITORIAL_PROVIDER_FAILED",
            "Editorial provider execution failed after a billable composition pass.",
            pass_result=composition,
            completed_passes=[composition],
        ) from exc
    editorial = _pass_record("editorial", editorial_result)
    if progress_callback:
        progress_callback({"phase": "editorial_completed", "pass_number": 2, "pass_total": 2})
    editorial_quality = generation_quality_gate_service.evaluate_output(
        editorial["text"],
        stop_reason=editorial.get("stop_reason"),
        hard_prose_metrics=hard_prose_metrics,
    )
    composition_can_fallback = (
        composition_quality.get("passed") is True
        and not correction_manifest.get("deterministic_failures")
        and not correction_manifest.get("rule_specific_corrections")
    )
    use_composition_fallback = editorial_quality.get("passed") is not True and composition_can_fallback
    selected_pass = "composition" if use_composition_fallback else "editorial"
    quality = composition_quality if use_composition_fallback else editorial_quality
    selected_text = composition["text"] if use_composition_fallback else editorial["text"]
    final_result = dict(editorial_result)
    final_result["output_text"] = selected_text
    editorial_complete = quality.get("passed") is True
    editorial_simile_screen = _simile_screen(editorial["text"], validation_rules)
    word_count_repair = None
    word_count_repair_request = None
    word_count_repair_quality = None
    bounded_repair_pass = None
    bounded_repair_request = None
    bounded_repair_quality = None
    repair_reasons: list[str] = _repairable_hard_metric_names(editorial_quality)
    if (
        editorial_simile_screen.get("configured") is True
        and int(editorial_simile_screen.get("candidate_count") or 0)
        > int(editorial_simile_screen.get("hard_maximum") or 0)
    ):
        repair_reasons.append("simile_limit")
    hard_blockers = list(editorial_quality.get("blockers") or [])
    automatic_bounded_repair = bool(
        repair_reasons
        and not use_composition_fallback
        and (not hard_blockers or bool(_repairable_hard_metric_names(editorial_quality)))
    )
    word_count_only_repair = automatic_bounded_repair and repair_reasons == ["word_count"]
    repair_base_pass = "editorial"
    if automatic_bounded_repair:
        repair_text = editorial["text"]
        repair_quality_source = editorial_quality
        composition_words = int(
            ((composition_quality.get("deterministic_metrics") or {}).get("word_count") or {}).get("measurement")
            or 0
        )
        editorial_words = int(
            ((editorial_quality.get("deterministic_metrics") or {}).get("word_count") or {}).get("measurement")
            or 0
        )
        if (
            word_count_only_repair
            and not correction_manifest.get("rule_specific_corrections")
            and _word_count_is_only_hard_blocker(composition_quality)
            and composition_words > editorial_words
        ):
            # A length-only editorial pass must not make the bounded repair
            # restart from a shorter draft. This is safe only when Pass 1 has
            # no semantic-risk corrections and all its non-word metrics pass.
            repair_base_pass = "composition"
            repair_text = composition["text"]
            repair_quality_source = composition_quality
        bounded_repair_request = build_bounded_repair_request(
            system_text=system_text,
            editorial_text=repair_text,
            editorial_quality_gate=repair_quality_source,
            target_output=provider_target_output,
            simile_screen=editorial_simile_screen,
            repair_reasons=repair_reasons,
            author_voice_style_context=author_voice_style_context,
            authorized_expansion_surfaces=list(
                generation_task.get("authorized_expansion_surfaces") or []
            ),
            generation_authority=dict(
                correction_manifest.get("generation_authority") or {}
            ),
        )
        if generation_authority:
            provider_prompt_authority_verification_service.verify_provider_authority_parity(
                [
                    {"role": "composition", "generation_task": generation_task},
                    {"role": "editorial", "generation_task": generation_authority},
                    {"role": "bounded_repair", "generation_task": generation_authority},
                ]
            )
        try:
            if progress_callback:
                progress_callback({
                    "phase": "word_count_repair_started" if word_count_only_repair else "bounded_repair_started",
                    "pass_number": 3,
                    "pass_total": 3,
                    "repair_reasons": list(repair_reasons),
                })
            repair_result = executor(**bounded_repair_request, **common)
        except Exception as exc:
            raise TwoPassEditorialError(
                "H5_BOUNDED_REPAIR_PROVIDER_FAILED",
                "The single bounded repair call failed after completed composition and editorial calls.",
                pass_result=editorial,
                completed_passes=[composition, editorial],
            ) from exc
        bounded_repair_pass = _pass_record(
            "word_count_repair" if word_count_only_repair else "bounded_repair",
            repair_result,
        )
        if progress_callback:
            progress_callback({
                "phase": "word_count_repair_completed" if word_count_only_repair else "bounded_repair_completed",
                "pass_number": 3,
                "pass_total": 3,
                "repair_reasons": list(repair_reasons),
            })
        deterministic_repair_quality = generation_quality_gate_service.evaluate_output(
            bounded_repair_pass["text"],
            stop_reason=bounded_repair_pass.get("stop_reason"),
            hard_prose_metrics=hard_prose_metrics,
        )
        repaired_simile_screen = _simile_screen(bounded_repair_pass["text"], validation_rules)
        simile_screen_passed = (
            "simile_limit" not in repair_reasons
            or int(repaired_simile_screen.get("candidate_count") or 0)
            <= int(repaired_simile_screen.get("hard_maximum") or 0)
        )
        bounded_repair_quality = dict(deterministic_repair_quality)
        bounded_repair_quality["simile_screen"] = repaired_simile_screen
        bounded_repair_quality["passed"] = (
            deterministic_repair_quality.get("passed") is True and simile_screen_passed
        )
        if not simile_screen_passed:
            bounded_repair_quality["blockers"] = [
                *list(deterministic_repair_quality.get("blockers") or []),
                {
                    "code": "SIMILE_LIMIT_SCREEN_EXCEEDED",
                    "metric": "similes",
                    "message": (
                        f"The bounded-repair screen found {repaired_simile_screen.get('candidate_count')} "
                        f"comparison candidate(s); maximum is {repaired_simile_screen.get('hard_maximum')}. "
                        "Final semantic validation remains authoritative."
                    ),
                    "measurement": repaired_simile_screen.get("candidate_count"),
                    "operator": "hard_maximum",
                    "threshold": repaired_simile_screen.get("hard_maximum"),
                },
            ]
        selected_pass = "word_count_repair" if word_count_only_repair else "bounded_repair"
        quality = bounded_repair_quality
        selected_text = bounded_repair_pass["text"]
        final_result = dict(repair_result)
        final_result["output_text"] = selected_text
        editorial_complete = quality.get("passed") is True
        if word_count_only_repair:
            word_count_repair = bounded_repair_pass
            word_count_repair_request = bounded_repair_request
            word_count_repair_quality = bounded_repair_quality

    bounded_repair = {
        "eligible": (
            not editorial_complete
            and bool(quality.get("blockers"))
            and not automatic_bounded_repair
        ),
        "requires_author_confirmation": not automatic_bounded_repair,
        "maximum_additional_calls": 1,
        "automatic_model_upgrade": False,
        "automatic_call_started": automatic_bounded_repair,
        "additional_calls_made": 1 if automatic_bounded_repair else 0,
        "repair_reasons": list(repair_reasons),
        "repair_base_pass": repair_base_pass,
        "editorial_simile_screen": editorial_simile_screen,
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
        "editorial_quality_gate": editorial_quality,
        "editorial_status": "complete" if editorial_complete else "incomplete",
        "final_selection": {
            "selected_pass": selected_pass,
            "reason": (
                "word_count_repair_accepted" if word_count_only_repair and editorial_complete
                else "word_count_repair_exhausted" if word_count_only_repair
                else "bounded_repair_accepted" if automatic_bounded_repair and editorial_complete
                else "bounded_repair_exhausted" if automatic_bounded_repair
                else "editorial_introduced_hard_failure" if use_composition_fallback
                else "editorial_pass_accepted" if editorial_complete
                else "no_compliant_pass_available"
            ),
            "additional_provider_call_started": automatic_bounded_repair,
        },
        "bounded_repair": bounded_repair,
        "bounded_repair_pass": bounded_repair_pass,
        "bounded_repair_request": (
            {
                "system_sha256": _sha(bounded_repair_request["system_text"]),
                "prompt_sha256": _sha(bounded_repair_request["prompt_text"]),
                "editorial_sha256": editorial["sha256"],
                "repair_reasons": list(repair_reasons),
            }
            if bounded_repair_request else None
        ),
        "bounded_repair_quality_gate": bounded_repair_quality,
        "word_count_repair_pass": word_count_repair,
        "word_count_repair_request": (
            {
                "system_sha256": _sha(word_count_repair_request["system_text"]),
                "prompt_sha256": _sha(word_count_repair_request["prompt_text"]),
                "editorial_sha256": editorial["sha256"],
            }
            if word_count_repair_request else None
        ),
        "word_count_repair_quality_gate": word_count_repair_quality,
        "final_output_text": selected_text,
        "final_result": final_result,
    }
