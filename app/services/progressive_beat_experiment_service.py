"""Audited project integration for the optional progressive-beat experiment."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Callable

from app import prompt_builder
from app.services import (
    candidate_validation_contract_service,
    generation_service,
    progressive_beat_generation_service,
    provider_credential_service,
    provider_direct_generation_service,
    provider_execution_service,
    provider_generation_receipt_service,
    provider_preflight_service,
    provider_usage_service,
)


STRATEGY = "experimental_progressive_beat_v1"


def _sha(value: str) -> str:
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()


def _usage_event(
    *,
    generation_id: str,
    call_index: int,
    result: dict[str, Any],
    lineage: dict[str, Any],
    request_sha256: str,
    prompt_sha256: str,
    system_sha256: str,
    user_sha256: str,
    max_output_tokens: int,
) -> dict[str, Any]:
    usage = dict(result.get("usage") or {})
    return {
        "usage_event_id": f"usage_{generation_id[4:]}_progressive_{call_index:02d}",
        "generation_id": generation_id,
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
        "provider_request_id": result.get("provider_request_id"),
        "provider_status": result.get("provider_status"),
        "provider_stop_reason": result.get("stop_reason"),
        "request_content_sha256": request_sha256,
        "prompt_sha256": prompt_sha256,
        "provider_system_sha256": system_sha256,
        "provider_user_prompt_sha256": user_sha256,
        "provider_execution_schema_version": STRATEGY,
        "generation_type": "progressive_beat_experiment",
        "provider_pass_role": f"progressive beat {call_index}",
        "requested_output_token_ceiling": int(max_output_tokens),
    }


def execute_progressive_beat_experiment(
    project_id: str,
    *,
    book_number: int,
    chapter_number: int,
    idempotency_key: str,
    timeout_seconds: float = provider_direct_generation_service.DEFAULT_TIMEOUT_SECONDS,
    direct_executor: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run and persist an experimental candidate without altering two-pass code."""

    envelope = generation_service.build_generation_request_envelope(
        project_id, book_number=int(book_number), chapter_number=int(chapter_number)
    )
    prompt = dict(envelope.get("prompt") or {})
    system_text = prompt_builder.provider_system_text(prompt)
    user_text = prompt_builder.provider_user_prompt_text(prompt)
    prompt_sha256 = str(prompt["prompt_sha256"])
    system_sha256 = str(prompt["provider_system_sha256"])
    user_sha256 = str(prompt["provider_user_prompt_sha256"])
    request_sha256 = _sha(str(envelope["request_content_sha256"]) + ":" + STRATEGY)
    generation_id = provider_generation_receipt_service.generation_id_for(
        project_id, "progressive:" + str(idempotency_key)
    )
    target = dict(envelope.get("target_output") or {})
    lineage = provider_execution_service._current_lineage(project_id)
    fingerprint = provider_generation_receipt_service.execution_fingerprint({
        "project_id": project_id,
        "generation_id": generation_id,
        "request_content_sha256": request_sha256,
        "prompt_sha256": prompt_sha256,
        "book_number": int(book_number),
        "chapter_number": int(chapter_number),
        "strategy": STRATEGY,
        **lineage,
    })
    existing = provider_generation_receipt_service.get_receipt(project_id, generation_id)
    if isinstance(existing, dict):
        for event in list(existing.get("progressive_usage_events") or []):
            provider_usage_service.append_usage_event(project_id, event)
        model_origin = provider_execution_service._ensure_model_origin(project_id, existing)
        return provider_execution_service._receipt_response(
            existing, model_origin=model_origin, idempotent_replay=True
        )

    source_artifacts = dict(envelope.get("source_artifacts") or {})
    snapshot = candidate_validation_contract_service.snapshot_generation_validator_contract(
        project_id,
        generation_id,
        book_number=int(book_number),
        chapter_number=int(chapter_number),
        source_artifacts=source_artifacts,
    )
    source_sidecar = dict(snapshot.get("source_sidecar") or {})
    identity = {
        "project_id": project_id,
        "generation_id": generation_id,
        "request_content_sha256": request_sha256,
        "prompt_sha256": prompt_sha256,
        "provider_system_sha256": system_sha256,
        "provider_user_prompt_sha256": user_sha256,
        "book_number": int(book_number),
        "chapter_number": int(chapter_number),
        "validator_sidecar_sha256": str(source_sidecar["sha256"]),
        "validator_contract_sha256": str(snapshot["validator_contract_sha256"]),
        "validator_snapshot_sha256": str(snapshot["snapshot_sha256"]),
        "validator_snapshot_project_relative_path": str(snapshot["snapshot_project_relative_path"]),
        "strategy": STRATEGY,
        **lineage,
    }
    preflight = provider_preflight_service.run_project_provider_preflight(
        project_id, timeout_seconds=min(float(timeout_seconds), 30.0)
    )
    provider_execution_service._validate_preflight(preflight, lineage)
    api_key = provider_credential_service.resolve_api_key(lineage["provider_id"])
    if not api_key:
        provider_generation_receipt_service.release_execution_intent(
            project_id, generation_id, fingerprint=fingerprint
        )
        raise provider_execution_service.ProviderExecutionError(
            "CREDENTIAL_RESOLUTION_FAILED", "The provider credential could not be resolved."
        )
    started = provider_generation_receipt_service.begin_execution(
        project_id, generation_id, fingerprint=fingerprint, identity=identity
    )
    if started.get("status") != "started":
        raise provider_execution_service.ProviderExecutionError(
            "PROGRESSIVE_EXECUTION_RECONCILIATION_REQUIRED",
            "The progressive experiment already has an incomplete execution identity.",
            reconciliation_required=True,
        )

    executor = direct_executor or provider_direct_generation_service.execute_direct_generation
    committed_usage: list[dict[str, Any]] = []
    call_counter = 0

    def audited_executor(**kwargs: Any) -> dict[str, Any]:
        nonlocal call_counter
        result = dict(executor(**kwargs))
        call_counter += 1
        returned_model = str(result.get("returned_model_id") or "").strip()
        if returned_model and returned_model != lineage["model_id"]:
            raise provider_execution_service.ProviderExecutionError(
                "MODEL_IDENTITY_MISMATCH", "A progressive beat returned a different model identity."
            )
        event = _usage_event(
            generation_id=generation_id,
            call_index=call_counter,
            result=result,
            lineage=lineage,
            request_sha256=request_sha256,
            prompt_sha256=prompt_sha256,
            system_sha256=system_sha256,
            user_sha256=user_sha256,
            max_output_tokens=int(target["requested_output_token_ceiling"]),
        )
        committed = provider_usage_service.append_usage_event(project_id, event).get("event")
        if not isinstance(committed, dict):
            raise provider_execution_service.ProviderExecutionError(
                "USAGE_LEDGER_COMMIT_INVALID", "A progressive beat usage event was not committed."
            )
        committed_usage.append(committed)
        return result

    try:
        result = progressive_beat_generation_service.execute_progressive_beats(
            executor=audited_executor,
            provider_id=lineage["provider_id"],
            model_id=lineage["model_id"],
            system_text=system_text,
            composition_prompt_text=user_text,
            max_output_tokens=int(target["requested_output_token_ceiling"]),
            api_key=api_key,
            timeout_seconds=float(timeout_seconds),
            minimum_words=int(target["prose_rulebook_minimum_words"]),
            drafting_target_words=int(target["provider_drafting_target_words"]),
            hard_prose_metrics=dict(target["validation_hard_prose_metrics"]),
        )
    except Exception as exc:
        provider_generation_receipt_service.mark_reconciliation_required(
            project_id,
            generation_id,
            fingerprint=fingerprint,
            code=getattr(exc, "code", "PROGRESSIVE_EXECUTION_FAILED"),
            message=str(exc),
        )
        raise
    finally:
        api_key = None

    final_result = dict(result["final_result"])
    output_text = str(result["final_text"])
    receipt_payload = {
        **lineage,
        "request_content_sha256": request_sha256,
        "prompt_sha256": prompt_sha256,
        "provider_system_sha256": system_sha256,
        "provider_user_prompt_sha256": user_sha256,
        "validator_sidecar_sha256": identity["validator_sidecar_sha256"],
        "validator_contract_sha256": identity["validator_contract_sha256"],
        "validator_snapshot_sha256": identity["validator_snapshot_sha256"],
        "validator_snapshot_project_relative_path": identity["validator_snapshot_project_relative_path"],
        "book_number": int(book_number),
        "chapter_number": int(chapter_number),
        "provider_request_id": final_result.get("provider_request_id"),
        "provider_status": final_result.get("provider_status"),
        "stop_reason": final_result.get("stop_reason"),
        "provider_received_at": final_result.get("received_at"),
        "output_content_type": "text/plain",
        "output_text": output_text,
        "output_text_sha256": _sha(output_text),
        "generation_quality_gate": dict(result["quality_gate"]),
        "target_output": target,
        "usage_event": committed_usage[-1],
        "composition_usage_event": committed_usage[0],
        "progressive_usage_events": committed_usage,
        "progressive_beat_execution": result,
        "generation_strategy": STRATEGY,
        "author_review_persisted": False,
        "approved_continuity_committed": False,
    }
    receipt = provider_generation_receipt_service.write_receipt_once(
        project_id, generation_id, fingerprint=fingerprint, receipt=receipt_payload
    )
    model_origin = provider_execution_service._ensure_model_origin(project_id, receipt)
    response = provider_execution_service._receipt_response(
        receipt, model_origin=model_origin, idempotent_replay=False
    )
    response["generation_quality_gate"] = dict(result["quality_gate"])
    response["generation_strategy"] = STRATEGY
    response["progressive_beat_summary"] = {
        "beat_count": len(result["beat_plan"]["beats"]),
        "provider_call_count": len(result["calls"]),
        "continuation_call_count": result["continuation_call_count"],
        "final_word_count": result["final_word_count"],
    }
    return response
