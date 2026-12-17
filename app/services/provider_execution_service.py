from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from datetime import datetime, timezone
from typing import Any, Callable

from app import prompt_builder
from app.services import (
    approved_continuity_service,
    authorship_provenance_service,
    candidate_validation_contract_service,
    generation_service,
    generation_quality_gate_service,
    provider_binding_service,
    provider_config_service,
    provider_credential_service,
    provider_direct_generation_service,
    provider_generation_receipt_service,
    provider_preflight_service,
    provider_prompt_authority_verification_service,
    provider_pricing_service,
    provider_usage_service,
    replacement_generation_context_service,
    two_pass_editorial_service,
)


_GENERATION_DIAGNOSTICS_LOG = logging.getLogger(__name__)

PROVIDER_EXECUTION_SERVICE_MARKER = "PRIMARY_33_2_2_PROVIDER_EXECUTION_SERVICE"
PROVIDER_EXECUTION_SCHEMA_VERSION = "primary45c-provider-execution-v3"
PROVIDER_CANDIDATE_SCHEMA_VERSION = "primary33-provider-candidate-v1"
PROVIDER_CANDIDATE_STATE = "generated_pending_author_review"

# Primary 33.2.2B exposes this already-validated execution/receipt engine only
# through the controlled provider generation route. Every execution still runs
# the live provider preflight immediately before the paid provider call.
PROVIDER_EXECUTION_ACTIVATION_READY = True


class ProviderExecutionError(RuntimeError):
    """Raised when provider execution cannot proceed without violating lineage."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: dict[str, Any] | None = None,
        reconciliation_required: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = str(code)
        self.details = dict(details or {})
        self.reconciliation_required = bool(reconciliation_required)

    def to_detail(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": str(self),
            "reconciliation_required": self.reconciliation_required,
            "details": dict(self.details),
        }


def _required_text(payload: dict[str, Any], key: str, code: str) -> str:
    value = str(payload.get(key) or "").strip()
    if not value:
        raise ProviderExecutionError(code, f"{key} is required for provider execution.")
    return value


def _h5_pass_usage_event(
    *, generation_id: str, pass_role: str, pass_record: dict[str, Any],
    lineage: dict[str, Any], request_content_sha256: str, prompt_sha256: str,
    provider_system_sha256: str, provider_user_prompt_sha256: str,
    generation_type: str, max_output_tokens: int,
) -> dict[str, Any]:
    usage = dict(pass_record.get("usage") or {})
    return {
        "usage_event_id": f"usage_{generation_id[4:]}_{pass_role}",
        "generation_id": generation_id,
        "provider_id": lineage["provider_id"], "model_id": lineage["model_id"],
        "pricing_version_id": lineage["pricing_version_id"],
        "credential_instance_id": lineage["credential_instance_id"],
        "binding_instance_id": lineage["binding_instance_id"],
        "actual_input_tokens": usage.get("actual_input_tokens"),
        "actual_output_tokens": usage.get("actual_output_tokens"),
        "cache_write_5m_tokens": usage.get("cache_write_5m_tokens", 0),
        "cache_write_1h_tokens": usage.get("cache_write_1h_tokens", 0),
        "cache_read_tokens": usage.get("cache_read_tokens", 0),
        "provider_request_id": pass_record.get("provider_request_id"),
        "provider_status": pass_record.get("provider_status"),
        "provider_stop_reason": pass_record.get("stop_reason"),
        "request_content_sha256": request_content_sha256,
        "prompt_sha256": prompt_sha256,
        "provider_system_sha256": provider_system_sha256,
        "provider_user_prompt_sha256": provider_user_prompt_sha256,
        "provider_execution_schema_version": PROVIDER_EXECUTION_SCHEMA_VERSION,
        "generation_type": generation_type,
        "provider_pass_role": pass_role,
        "requested_output_token_ceiling": max_output_tokens,
    }


def _current_lineage(project_id: str) -> dict[str, Any]:
    binding_payload = provider_binding_service.get_project_provider_binding(project_id)
    raw_binding = binding_payload.get("binding")
    if not isinstance(raw_binding, dict):
        raise ProviderExecutionError(
            "PROJECT_PROVIDER_NOT_BOUND",
            "Bind a direct provider to this project before provider execution.",
        )

    provider_id = _required_text(raw_binding, "provider_id", "PROVIDER_ID_MISSING").lower()
    model_id = _required_text(raw_binding, "model_id", "MODEL_ID_MISSING")
    binding_instance_id = _required_text(
        raw_binding,
        "binding_instance_id",
        "BINDING_LINEAGE_MISSING",
    )
    service_tier = str(raw_binding.get("service_tier") or "standard").strip().lower()
    inference_scope = str(raw_binding.get("inference_scope") or "global").strip().lower()

    if provider_id not in provider_config_service.DIRECT_PROVIDER_IDS:
        raise ProviderExecutionError(
            "DIRECT_PROVIDER_REQUIRED",
            "Real provider execution is limited to enabled direct providers.",
        )
    try:
        provider_config_service.require_accepted_model_id(provider_id, model_id)
    except provider_config_service.ProviderConfigError as exc:
        raise ProviderExecutionError(
            "MODEL_NOT_ACCEPTED",
            "The exact project model ID is not accepted by the direct-provider catalog.",
        ) from exc

    credential = provider_credential_service.credential_state(provider_id)
    if credential.get("status") != "configured":
        raise ProviderExecutionError(
            "CREDENTIAL_NOT_CONFIGURED",
            "The trusted provider credential is not configured.",
        )
    credential_instance_id = str(
        credential.get("credential_instance_id") or ""
    ).strip()
    if not credential_instance_id:
        raise ProviderExecutionError(
            "CREDENTIAL_LINEAGE_MISSING",
            (
                "Real provider execution requires a tracked credential_instance_id "
                "so the provider usage receipt cannot be detached from the credential used."
            ),
        )

    try:
        pricing_payload = provider_pricing_service.get_current_pricing(
            provider_id=provider_id,
            model_id=model_id,
            service_tier=service_tier,
            inference_scope=inference_scope,
        )
    except provider_pricing_service.ProviderPricingError as exc:
        raise ProviderExecutionError(
            "EFFECTIVE_PRICING_MISSING",
            "Effective immutable pricing is unavailable for the exact project binding.",
        ) from exc

    pricing = pricing_payload.get("pricing")
    if not isinstance(pricing, dict):
        raise ProviderExecutionError(
            "EFFECTIVE_PRICING_MISSING",
            "Effective immutable pricing is unavailable for the exact project binding.",
        )
    pricing_version_id = _required_text(
        pricing,
        "pricing_version_id",
        "PRICING_VERSION_MISSING",
    )
    try:
        pricing_snapshot = provider_pricing_service.get_pricing_version_snapshot(
            pricing_version_id
        )
    except provider_pricing_service.ProviderPricingError as exc:
        raise ProviderExecutionError(
            "PRICING_PROVENANCE_INCOMPLETE",
            "The effective pricing version cannot be resolved immutably.",
        ) from exc
    pricing_version_sha256 = str(
        pricing_snapshot.get("pricing_version_sha256") or ""
    ).strip()
    if not pricing_version_sha256:
        raise ProviderExecutionError(
            "PRICING_PROVENANCE_INCOMPLETE",
            "The effective pricing version has no semantic SHA-256 provenance.",
        )

    return {
        "provider_id": provider_id,
        "model_id": model_id,
        "service_tier": service_tier,
        "inference_scope": inference_scope,
        "binding_instance_id": binding_instance_id,
        "credential_instance_id": credential_instance_id,
        "pricing_version_id": pricing_version_id,
        "pricing_version_sha256": pricing_version_sha256,
    }


def _same_lineage(left: dict[str, Any], right: dict[str, Any]) -> bool:
    keys = (
        "provider_id",
        "model_id",
        "service_tier",
        "inference_scope",
        "binding_instance_id",
        "credential_instance_id",
        "pricing_version_id",
        "pricing_version_sha256",
    )
    return all(str(left.get(key) or "") == str(right.get(key) or "") for key in keys)


def _validate_preflight(
    preflight: dict[str, Any],
    lineage: dict[str, Any],
) -> None:
    if preflight.get("ready") is not True or str(preflight.get("result") or "") != "PASS":
        raise ProviderExecutionError(
            "PROVIDER_SETUP_NOT_READY",
            "Provider setup validation did not pass; provider generation was not attempted.",
            details={
                "blockers": list(preflight.get("blockers") or []),
                "warnings": list(preflight.get("warnings") or []),
            },
        )

    binding = preflight.get("binding")
    credential = preflight.get("credential")
    pricing = preflight.get("pricing")
    binding = binding if isinstance(binding, dict) else {}
    credential = credential if isinstance(credential, dict) else {}
    pricing = pricing if isinstance(pricing, dict) else {}

    comparisons = {
        "provider_id": binding.get("provider_id"),
        "model_id": binding.get("model_id"),
        "service_tier": binding.get("service_tier"),
        "inference_scope": binding.get("inference_scope"),
        "binding_instance_id": binding.get("binding_instance_id"),
        "credential_instance_id": credential.get("credential_instance_id"),
        "pricing_version_id": pricing.get("pricing_version_id"),
        "pricing_version_sha256": pricing.get("pricing_version_sha256"),
    }
    if not _same_lineage(lineage, comparisons):
        raise ProviderExecutionError(
            "PREFLIGHT_LINEAGE_DRIFT",
            (
                "Provider setup validation passed against different binding, credential, "
                "or pricing lineage than the pending generation."
            ),
        )


def _candidate_segment_id(generation_id: str) -> str:
    return f"segment_{generation_id}"


def _ensure_model_origin(
    project_id: str,
    receipt: dict[str, Any],
) -> dict[str, Any]:
    """Ensure a completed provider receipt has exactly one immutable MODEL origin."""

    generation_id = _required_text(
        receipt,
        "generation_id",
        "MODEL_ORIGIN_GENERATION_ID_MISSING",
    )
    provider_id = _required_text(
        receipt,
        "provider_id",
        "MODEL_ORIGIN_PROVIDER_MISSING",
    )
    model_id = _required_text(
        receipt,
        "model_id",
        "MODEL_ORIGIN_MODEL_MISSING",
    )
    output_sha256 = _required_text(
        receipt,
        "output_text_sha256",
        "MODEL_ORIGIN_OUTPUT_HASH_MISSING",
    )
    output_text = str(receipt.get("output_text") or "")
    actual_output_sha256 = hashlib.sha256(output_text.encode("utf-8")).hexdigest()
    if actual_output_sha256 != output_sha256:
        raise ProviderExecutionError(
            "MODEL_ORIGIN_OUTPUT_HASH_MISMATCH",
            "The completed provider receipt output does not match its immutable output hash.",
            reconciliation_required=True,
        )

    try:
        book_number = int(receipt.get("book_number") or 0)
        chapter_number = int(receipt.get("chapter_number") or 0)
    except (TypeError, ValueError) as exc:
        raise ProviderExecutionError(
            "MODEL_ORIGIN_POSITION_MISSING",
            "The completed provider receipt does not contain a valid book/chapter position.",
            reconciliation_required=True,
        ) from exc
    if book_number < 1 or chapter_number < 1:
        raise ProviderExecutionError(
            "MODEL_ORIGIN_POSITION_MISSING",
            "The completed provider receipt does not contain a valid book/chapter position.",
            reconciliation_required=True,
        )

    usage_event = receipt.get("usage_event")
    usage_event = usage_event if isinstance(usage_event, dict) else {}
    segment_id = _candidate_segment_id(generation_id)
    metadata = {
        "candidate_schema_version": PROVIDER_CANDIDATE_SCHEMA_VERSION,
        "candidate_state": PROVIDER_CANDIDATE_STATE,
        "request_content_sha256": receipt.get("request_content_sha256"),
        "prompt_sha256": receipt.get("prompt_sha256"),
        "provider_request_id": receipt.get("provider_request_id"),
        "provider_status": receipt.get("provider_status"),
        "stop_reason": receipt.get("stop_reason"),
        "provider_receipt_sha256": receipt.get("receipt_sha256"),
        "output_text_sha256": output_sha256,
        "usage_event_id": usage_event.get("usage_event_id"),
        "binding_instance_id": receipt.get("binding_instance_id"),
        "credential_instance_id": receipt.get("credential_instance_id"),
        "pricing_version_id": receipt.get("pricing_version_id"),
        "pricing_version_sha256": receipt.get("pricing_version_sha256"),
        "author_review_persisted": False,
        "approved_continuity_committed": False,
    }

    if receipt.get("replacement_for_generation_id"):
        metadata["replacement_for_generation_id"] = receipt.get(
            "replacement_for_generation_id"
        )
        metadata["replacement_context_sha256"] = receipt.get(
            "replacement_context_sha256"
        )

    validation_contract_fields = (
        "validator_sidecar_sha256",
        "validator_contract_sha256",
        "validator_snapshot_sha256",
        "validator_snapshot_project_relative_path",
    )
    if any(receipt.get(field) for field in validation_contract_fields):
        if not all(receipt.get(field) for field in validation_contract_fields):
            raise ProviderExecutionError(
                "VALIDATION_CONTRACT_RECEIPT_INCOMPLETE",
                "Provider receipt has incomplete validator-contract lineage.",
                reconciliation_required=True,
            )
        for field in validation_contract_fields:
            metadata[field] = receipt.get(field)

    try:
        result = authorship_provenance_service.register_origin_snapshot(
            project_id,
            generation_id=generation_id,
            segment_id=segment_id,
            origin_actor=authorship_provenance_service.ACTOR_MODEL,
            content=output_text,
            provider=provider_id,
            provider_model=model_id,
            parent_ids=[],
            book_number=book_number,
            chapter_number=chapter_number,
            metadata=metadata,
        )
    except authorship_provenance_service.AuthorshipProvenanceError as exc:
        raise ProviderExecutionError(
            "MODEL_ORIGIN_RECONCILIATION_REQUIRED",
            (
                "The provider receipt is complete, but immutable MODEL-origin "
                "registration could not be completed. Reuse the same idempotency "
                "key after the provenance state is repaired; do not resend the "
                "provider request."
            ),
            details={"generation_id": generation_id},
            reconciliation_required=True,
        ) from exc

    origin = result.get("origin")
    if not isinstance(origin, dict):
        raise ProviderExecutionError(
            "MODEL_ORIGIN_RECONCILIATION_REQUIRED",
            "Immutable MODEL-origin registration returned no authoritative origin record.",
            details={"generation_id": generation_id},
            reconciliation_required=True,
        )

    origin_metadata = origin.get("metadata")
    metadata_matches = bool(
        isinstance(origin_metadata, dict)
        and origin_metadata == metadata
    )
    immutable_matches = bool(
        str(origin.get("generation_id") or "") == generation_id
        and str(origin.get("segment_id") or "") == segment_id
        and str(origin.get("origin_actor") or "")
        == authorship_provenance_service.ACTOR_MODEL
        and str(origin.get("provider") or "") == provider_id
        and str(origin.get("provider_model") or "") == model_id
        and str(origin.get("content_hash") or "") == output_sha256
        and list(origin.get("parent_ids") or []) == []
        and int(origin.get("book_number") or 0) == book_number
        and int(origin.get("chapter_number") or 0) == chapter_number
        and origin.get("immutable") is True
        and metadata_matches
    )
    if not immutable_matches:
        raise ProviderExecutionError(
            "MODEL_ORIGIN_LINEAGE_MISMATCH",
            "Immutable MODEL-origin lineage does not match the completed provider receipt.",
            details={"generation_id": generation_id},
            reconciliation_required=True,
        )
    return origin


def _receipt_response(
    receipt: dict[str, Any],
    *,
    model_origin: dict[str, Any],
    idempotent_replay: bool,
) -> dict[str, Any]:
    usage_event = receipt.get("usage_event")
    usage_event = usage_event if isinstance(usage_event, dict) else {}
    lineage = {
        "binding_instance_id": receipt.get("binding_instance_id"),
        "credential_instance_id": receipt.get("credential_instance_id"),
        "pricing_version_id": receipt.get("pricing_version_id"),
        "pricing_version_sha256": receipt.get("pricing_version_sha256"),
        "request_content_sha256": receipt.get("request_content_sha256"),
        "prompt_sha256": receipt.get("prompt_sha256"),
        "validator_sidecar_sha256": receipt.get("validator_sidecar_sha256"),
        "validator_contract_sha256": receipt.get("validator_contract_sha256"),
        "validator_snapshot_sha256": receipt.get("validator_snapshot_sha256"),
        "validator_snapshot_project_relative_path": receipt.get(
            "validator_snapshot_project_relative_path"
        ),
        "receipt_sha256": receipt.get("receipt_sha256"),
        "model_origin_id": model_origin.get("origin_id"),
        "model_origin_version_id": model_origin.get("version_id"),
        "model_origin_content_sha256": model_origin.get("content_hash"),
    }
    if receipt.get("replacement_for_generation_id"):
        lineage["replacement_for_generation_id"] = receipt.get(
            "replacement_for_generation_id"
        )
        lineage["replacement_context_sha256"] = receipt.get(
            "replacement_context_sha256"
        )
    return {
        "status": "ok",
        "service": PROVIDER_EXECUTION_SERVICE_MARKER,
        "schema_version": PROVIDER_EXECUTION_SCHEMA_VERSION,
        "generation_id": receipt.get("generation_id"),
        "idempotent_replay": bool(idempotent_replay),
        "candidate": {
            "schema_version": PROVIDER_CANDIDATE_SCHEMA_VERSION,
            "state": PROVIDER_CANDIDATE_STATE,
            "segment_id": model_origin.get("segment_id"),
            "origin_id": model_origin.get("origin_id"),
            "version_id": model_origin.get("version_id"),
            "origin_actor": model_origin.get("origin_actor"),
            "immutable_origin_recorded": True,
            "author_review_persisted": False,
            "approved_continuity_committed": False,
        },
        "draft": {
            "content_type": "text/plain",
            "text": str(receipt.get("output_text") or ""),
            "sha256": receipt.get("output_text_sha256"),
        },
        # The immutable receipt remains the authority for reviewable prose
        # diagnostics, including on an idempotent replay.
        "generation_quality_gate": dict(
            receipt.get("generation_quality_gate") or {}
        ),
        "provider": {
            "provider_id": receipt.get("provider_id"),
            "model_id": receipt.get("model_id"),
            "provider_request_id": receipt.get("provider_request_id"),
            "provider_status": receipt.get("provider_status"),
            "stop_reason": receipt.get("stop_reason"),
        },
        "lineage": lineage,
        "usage": {
            "actual_input_tokens": usage_event.get("actual_input_tokens"),
            "actual_output_tokens": usage_event.get("actual_output_tokens"),
            "cache_write_5m_tokens": usage_event.get("cache_write_5m_tokens"),
            "cache_write_1h_tokens": usage_event.get("cache_write_1h_tokens"),
            "cache_read_tokens": usage_event.get("cache_read_tokens"),
            "currency": usage_event.get("currency"),
            "actual_cost": usage_event.get("actual_cost"),
            "usage_event_id": usage_event.get("usage_event_id"),
        },
        "persistence": {
            "provider_receipt_recorded": True,
            "usage_recorded": True,
            "model_origin_recorded": True,
            "author_review_persisted": False,
            "approved_continuity_committed": False,
        },
    }



def _quality_gate_receipt(
    receipt: dict[str, Any],
    *,
    hard_prose_metrics: dict[str, Any],
) -> dict[str, Any]:
    try:
        stored = receipt.get("generation_quality_gate")
        report = generation_quality_gate_service.evaluate_output(
            str(receipt.get("output_text") or ""),
            stop_reason=str(receipt.get("stop_reason") or ""),
            hard_prose_metrics=hard_prose_metrics,
        )
        # Replayed receipts must not promote stale or mismatched deterministic
        # measurements. The immutable stored report remains the historical
        # provider result; verify it against the exact returned prose.
        if isinstance(stored, dict) and stored != report:
            raise ProviderExecutionError(
                "GENERATION_QUALITY_RECEIPT_DRIFT",
                "Stored generation quality results differ from fresh measurements of the receipt prose.",
            )
        # A completed, nonempty provider response is a reviewable candidate even
        # when deterministic prose metrics fail. Empty or truncated output is
        # not a completed candidate and must never gain MODEL-origin lineage.
        blockers = report.get("blockers") or []
        if report.get("passed") is not True and (
            not str(receipt.get("output_text") or "").strip()
            or any(
                not isinstance(blocker, dict)
                or blocker.get("code") != "DETERMINISTIC_PROSE_FAILURE"
                for blocker in blockers
            )
            or not blockers
        ):
            generation_quality_gate_service.require_pass(report)
    except generation_quality_gate_service.GenerationQualityGateError as exc:
        raise ProviderExecutionError(
            exc.code,
            str(exc),
            details=dict(exc.details or {}),
        ) from exc
    return report

def execute_provider_generation(
    project_id: str,
    *,
    book_number: int,
    chapter_number: int,
    idempotency_key: str,
    replacement_for_generation_id: str | None = None,
    repair_for_generation_id: str | None = None,
    timeout_seconds: float = provider_direct_generation_service.DEFAULT_TIMEOUT_SECONDS,
    direct_executor: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute one provider-backed Primary 32 request with immutable lineage.

    Primary 33.2.2B activates this engine only for the controlled provider
    generation route. The execution path remains fail-closed behind live
    provider preflight, immutable lineage, idempotency, receipt, and usage gates.
    """
    if PROVIDER_EXECUTION_ACTIVATION_READY is not True:
        raise ProviderExecutionError(
            "PROVIDER_EXECUTION_ACTIVATION_LOCKED",
            (
                "Primary 33.2.2 provider execution code is installed but production "
                "activation remains locked pending regression and live-provider acceptance."
            ),
        )

    replacement_context: dict[str, Any] | None = None
    repair_source = str(repair_for_generation_id or "").strip()
    replacement_source = str(replacement_for_generation_id or "").strip()
    if repair_source and replacement_source:
        raise ProviderExecutionError(
            "REPAIR_REPLACEMENT_MODE_CONFLICT",
            "A generation cannot be both an author-rejected replacement and a mechanical repair.",
        )
    continuity_read = approved_continuity_service.read_approved_continuity_document(project_id)
    continuity_document = dict(continuity_read.get("document") or {})
    upstream_correction = approved_continuity_service.get_upstream_correction_boundary(
        project_id,
        book_number=book_number,
        chapter_number=chapter_number,
    )
    if upstream_correction is not None:
        raise ProviderExecutionError(
            "UPSTREAM_CONTINUITY_CORRECTION_OPEN",
            (
                f"Chapter {int(upstream_correction.get('chapter_number') or 0)} "
                "is open for correction. Finish and recommit it before generating "
                "a later chapter."
            ),
            details={
                "correction": dict(upstream_correction),
                "provider_called": False,
            },
        )
    continuity_commit = next(
        (
            item
            for item in continuity_document.get("commits") or []
            if int(item.get("book_number") or 0) == int(book_number)
            and int(item.get("chapter_number") or 0) == int(chapter_number)
        ),
        None,
    )
    continuity_reopening = next(
        (
            item
            for item in continuity_document.get("reopenings") or []
            if int(item.get("book_number") or 0) == int(book_number)
            and int(item.get("chapter_number") or 0) == int(chapter_number)
            and str(item.get("status") or "") == "open"
        ),
        None,
    )
    if continuity_commit is not None:
        raise ProviderExecutionError(
            "APPROVED_CONTINUITY_LOCKED",
            "This chapter is already committed to Approved Continuity. Provider generation is blocked until an explicit chapter-reopen workflow exists and is completed.",
            details={
                "book_number": int(book_number),
                "chapter_number": int(chapter_number),
                "commit_id": str(continuity_commit.get("commit_id") or ""),
                "generation_id": str(continuity_commit.get("generation_id") or ""),
                "committed_at": str(continuity_commit.get("committed_at") or ""),
                "provider_called": False,
            },
        )
    if continuity_reopening is not None:
        raise ProviderExecutionError(
            "APPROVED_CONTINUITY_REOPEN_IN_PROGRESS",
            "This chapter is reopened for correction. Edit and revalidate the existing draft; provider generation remains blocked until the chapter is accepted and recommitted.",
            details={
                "book_number": int(book_number),
                "chapter_number": int(chapter_number),
                "reopen_id": str(continuity_reopening.get("reopen_id") or ""),
                "reopen_mode": str(continuity_reopening.get("mode") or ""),
                "provider_called": False,
            },
        )
    if repair_source:
        # Stable, server-derived identity: one repair transaction per source.
        # Never trust a caller-provided key for repair uniqueness.
        if not re.fullmatch(r"gen_[0-9a-f]{32}", repair_source):
            raise ProviderExecutionError("REPAIR_SOURCE_GENERATION_INVALID", "Invalid repair source identity.")
        idempotency_key = "primary45d-repair-" + hashlib.sha256(
            (project_id + ":" + repair_source).encode("utf-8")
        ).hexdigest()
        replacement_source = repair_source
    if replacement_source:
        try:
            replacement_context = (
                replacement_generation_context_service.build_replacement_correction_context(
                    project_id,
                    replacement_source,
                    book_number=int(book_number),
                    chapter_number=int(chapter_number),
                    **({"repair_from_quality_receipt": True} if repair_source else {}),
                )
            )
        except replacement_generation_context_service.ReplacementGenerationContextError as exc:
            raise ProviderExecutionError(
                exc.code,
                str(exc),
                details=dict(exc.details or {}),
            ) from exc

    try:
        envelope = generation_service.build_generation_request_envelope(
            project_id,
            book_number=int(book_number),
            chapter_number=int(chapter_number),
            replacement_correction_context=replacement_context,
        )
    except generation_service.GenerationRequestBuildError as exc:
        raise ProviderExecutionError(
            exc.code,
            str(exc),
            details=dict(exc.details or {}),
        ) from exc

    execution_contract = envelope.get("execution")
    execution_contract = (
        execution_contract if isinstance(execution_contract, dict) else {}
    )
    if (
        execution_contract.get("provider_execution_allowed") is not True
        or str(execution_contract.get("control_plane") or "")
        != "project_local_primary40a"
        or execution_contract.get("legacy_fallback_allowed") is not False
    ):
        raise ProviderExecutionError(
            "PRODUCTION_RUNTIME_NOT_READY",
            (
                "Provider execution is blocked unless the Generation Request is "
                "authorized by the Primary 40A project-local production control plane."
            ),
        )

    request_content_sha256 = _required_text(
        envelope,
        "request_content_sha256",
        "REQUEST_IDENTITY_MISSING",
    )
    prompt = envelope.get("prompt")
    prompt = prompt if isinstance(prompt, dict) else {}
    provider_system_contract = prompt.get("provider_system")
    provider_system_contract = (
        provider_system_contract if isinstance(provider_system_contract, dict) else {}
    )
    generation_guardrails = provider_system_contract.get("generation_guardrails")
    generation_guardrails = (
        generation_guardrails if isinstance(generation_guardrails, dict) else {}
    )
    prompt_sha256 = _required_text(prompt, "prompt_sha256", "PROMPT_IDENTITY_MISSING")
    provider_system_sha256 = _required_text(
        prompt,
        "provider_system_sha256",
        "PROVIDER_SYSTEM_IDENTITY_MISSING",
    )
    provider_user_prompt_sha256 = _required_text(
        prompt,
        "provider_user_prompt_sha256",
        "PROVIDER_USER_PROMPT_IDENTITY_MISSING",
    )
    try:
        system_text = prompt_builder.provider_system_text(prompt)
        prompt_text = prompt_builder.provider_user_prompt_text(prompt)
    except ValueError as exc:
        raise ProviderExecutionError(
            "PROVIDER_PROMPT_SERIALIZATION_INVALID",
            str(exc),
        ) from exc

    actual_system_sha256 = hashlib.sha256(system_text.encode("utf-8")).hexdigest()
    actual_user_prompt_sha256 = hashlib.sha256(prompt_text.encode("utf-8")).hexdigest()
    if (
        actual_system_sha256 != provider_system_sha256
        or actual_user_prompt_sha256 != provider_user_prompt_sha256
    ):
        raise ProviderExecutionError(
            "PROVIDER_PROMPT_IDENTITY_MISMATCH",
            "Provider-bound system/user prompt serialization does not match prompt identity.",
        )
    replacement_identity = envelope.get("replacement")
    replacement_identity = (
        replacement_identity if isinstance(replacement_identity, dict) else {}
    )
    replacement_enabled = replacement_identity.get("enabled") is True
    replacement_context_sha256 = str(
        replacement_identity.get("context_sha256") or ""
    )
    replacement_source_generation_id = str(
        replacement_identity.get("source_generation_id") or ""
    )

    target_output = envelope.get("target_output")
    target_output = target_output if isinstance(target_output, dict) else {}
    hard_prose_metrics = target_output.get("validation_hard_prose_metrics")
    hard_prose_metrics = (
        hard_prose_metrics if isinstance(hard_prose_metrics, dict) else {}
    )
    if not hard_prose_metrics:
        raise ProviderExecutionError(
            "VALIDATION_PROSE_METRICS_MISSING",
            "Internal prose validation metrics are missing from the generation request.",
        )
    try:
        max_output_tokens = int(target_output.get("requested_output_token_ceiling"))
    except (TypeError, ValueError) as exc:
        raise ProviderExecutionError(
            "OUTPUT_TOKEN_LIMIT_MISSING",
            "The provider-neutral request does not define an output token ceiling.",
        ) from exc
    if max_output_tokens <= 0:
        raise ProviderExecutionError(
            "OUTPUT_TOKEN_LIMIT_MISSING",
            "The provider-neutral request output token ceiling must be positive.",
        )

    generation_id = provider_generation_receipt_service.generation_id_for(
        project_id,
        idempotency_key,
    )

    # Replacement generations are separate paid transactions, never edits or
    # replays of the rejected source. Fail before receipt/usage/provider work.
    if replacement_enabled:
        if (
            not replacement_context
            or replacement_source_generation_id != replacement_source
            or not replacement_context_sha256
            or generation_id == replacement_source_generation_id
        ):
            raise ProviderExecutionError(
                "REPLACEMENT_EXECUTION_IDENTITY_CONFLICT",
                "Replacement execution requires a distinct generation identity and the exact rejected-source correction context.",
            )

    if repair_source:
        # The source's exact validator snapshot must remain current. Re-measure
        # the original prose against the current hard rulebook before spending.
        source_receipt = provider_generation_receipt_service.get_receipt(
            project_id, repair_source
        )
        if not isinstance(source_receipt, dict):
            raise ProviderExecutionError("REPAIR_SOURCE_RECEIPT_MISSING", "Repair source receipt is missing.")
        source_sidecar = envelope.get("source_artifacts") or {}
        expected_sidecar = str(replacement_context.get("source_validator_sidecar_sha256") or "")
        # The requested chapter still uses the source receipt's validator
        # sidecar; anything else is stale authority, never a paid repair.
        current_sidecar = (source_sidecar.get("chapter_knowledge") or {})
        current_sha = str(current_sidecar.get("sidecar_sha256") or "")
        if not current_sha or not expected_sidecar or current_sha != expected_sidecar:
            raise ProviderExecutionError(
                "REPAIR_AUTHORITY_DRIFT", "Chapter validation authority changed since the source draft."
            )
        _quality_gate_receipt(source_receipt, hard_prose_metrics=hard_prose_metrics)
        if generation_quality_gate_service.evaluate_output(
            str(source_receipt.get("output_text") or ""),
            stop_reason=str(source_receipt.get("stop_reason") or ""),
            hard_prose_metrics=hard_prose_metrics,
        ).get("passed") is not False:
            raise ProviderExecutionError(
                "REPAIR_NOT_REQUIRED", "The source draft does not fail the current deterministic rules."
            )

    # A completed receipt is authoritative for idempotent replay. Replaying a
    # completed generation must not require the provider to be online, the
    # credential to remain unchanged, or the same pricing version to still be
    # current. Only the stable provider-neutral request identity must match.
    try:
        existing_receipt = provider_generation_receipt_service.get_receipt(
            project_id,
            generation_id,
        )
    except provider_generation_receipt_service.ProviderGenerationReceiptError as exc:
        raise ProviderExecutionError(
            "EXECUTION_RECONCILIATION_REQUIRED",
            str(exc),
            reconciliation_required=True,
        ) from exc
    if existing_receipt is not None:
        if (
            str(existing_receipt.get("request_content_sha256") or "")
            != request_content_sha256
            or str(existing_receipt.get("prompt_sha256") or "") != prompt_sha256
            or int(existing_receipt.get("book_number") or 0) != int(book_number)
            or int(existing_receipt.get("chapter_number") or 0) != int(chapter_number)
        ):
            raise ProviderExecutionError(
                "IDEMPOTENCY_KEY_CONFLICT",
                (
                    "The idempotency key already belongs to a different provider-neutral "
                    "generation request."
                ),
                reconciliation_required=True,
            )
        usage_event = existing_receipt.get("usage_event")
        if not isinstance(usage_event, dict):
            raise ProviderExecutionError(
                "RECEIPT_USAGE_MISSING",
                "The immutable provider receipt is missing its committed usage event.",
                reconciliation_required=True,
            )
        composition_usage_event = existing_receipt.get("composition_usage_event")
        if not isinstance(composition_usage_event, dict):
            raise ProviderExecutionError(
                "RECEIPT_USAGE_MISSING",
                "The immutable two-pass receipt is missing composition usage.",
                reconciliation_required=True,
            )
        try:
            provider_usage_service.append_usage_event(project_id, composition_usage_event)
            editorial_usage_event = existing_receipt.get("editorial_usage_event")
            if isinstance(editorial_usage_event, dict):
                provider_usage_service.append_usage_event(project_id, editorial_usage_event)
            provider_usage_service.append_usage_event(project_id, usage_event)
        except provider_usage_service.ProviderUsageError as exc:
            raise ProviderExecutionError(
                "RECEIPT_USAGE_RECONCILIATION_FAILED",
                str(exc),
                reconciliation_required=True,
            ) from exc
        _quality_gate_receipt(
            existing_receipt,
            hard_prose_metrics=hard_prose_metrics,
        )
        model_origin = _ensure_model_origin(project_id, existing_receipt)
        return _receipt_response(
            existing_receipt,
            model_origin=model_origin,
            idempotent_replay=True,
        )

    source_artifacts = envelope.get("source_artifacts")
    source_artifacts = source_artifacts if isinstance(source_artifacts, dict) else {}
    try:
        validation_snapshot = (
            candidate_validation_contract_service.snapshot_generation_validator_contract(
                project_id,
                generation_id,
                book_number=int(book_number),
                chapter_number=int(chapter_number),
                source_artifacts=source_artifacts,
            )
        )
    except candidate_validation_contract_service.CandidateValidationContractError as exc:
        raise ProviderExecutionError(
            "VALIDATION_CONTRACT_SNAPSHOT_FAILED",
            str(exc),
        ) from exc

    source_sidecar = validation_snapshot.get("source_sidecar")
    source_sidecar = source_sidecar if isinstance(source_sidecar, dict) else {}
    validator_sidecar_sha256 = _required_text(
        source_sidecar,
        "sha256",
        "VALIDATION_CONTRACT_SOURCE_HASH_MISSING",
    )
    validator_contract_sha256 = _required_text(
        validation_snapshot,
        "validator_contract_sha256",
        "VALIDATION_CONTRACT_HASH_MISSING",
    )
    validator_snapshot_sha256 = _required_text(
        validation_snapshot,
        "snapshot_sha256",
        "VALIDATION_CONTRACT_SNAPSHOT_HASH_MISSING",
    )
    validator_snapshot_project_relative_path = _required_text(
        validation_snapshot,
        "snapshot_project_relative_path",
        "VALIDATION_CONTRACT_SNAPSHOT_PATH_MISSING",
    )

    lineage = _current_lineage(project_id)

    # H3 verifies the exact final provider payload after idempotent replay has
    # been resolved, but before preflight, execution intent, credential access,
    # or any paid provider call.
    token_planning = envelope.get("token_planning")
    token_planning = token_planning if isinstance(token_planning, dict) else {}
    try:
        authority_verification = provider_prompt_authority_verification_service.verify_provider_bound_authority(
            provider_id=lineage["provider_id"],
            model_id=lineage["model_id"],
            prompt=prompt,
            expected_system_sha256=provider_system_sha256,
            expected_user_sha256=provider_user_prompt_sha256,
            requested_output_tokens=max_output_tokens,
            locally_estimated_input_tokens=int(token_planning.get("exact_request_locally_estimated_input_tokens")),
            source_artifacts=envelope.get("source_artifacts") or {},
        )
    except (TypeError, ValueError, provider_prompt_authority_verification_service.ProviderPromptAuthorityError) as exc:
        code = getattr(exc, "code", "PROVIDER_AUTHORITY_VERIFICATION_FAILED")
        details = getattr(exc, "details", {})
        raise ProviderExecutionError(code, str(exc), details=details) from exc

    preflight = provider_preflight_service.run_project_provider_preflight(
        project_id,
        timeout_seconds=min(float(timeout_seconds), 30.0),
    )
    _validate_preflight(preflight, lineage)

    # Detect any local state change between the provider metadata preflight and
    # execution intent creation.
    current = _current_lineage(project_id)
    if not _same_lineage(lineage, current):
        raise ProviderExecutionError(
            "EXECUTION_LINEAGE_DRIFT",
            "Provider binding, credential, or pricing lineage changed after preflight.",
        )

    identity = {
        "project_id": project_id,
        "generation_id": generation_id,
        "request_content_sha256": request_content_sha256,
        "prompt_sha256": prompt_sha256,
        "provider_system_sha256": provider_system_sha256,
        "provider_user_prompt_sha256": provider_user_prompt_sha256,
        "book_number": int(book_number),
        "chapter_number": int(chapter_number),
        "validator_sidecar_sha256": validator_sidecar_sha256,
        "validator_contract_sha256": validator_contract_sha256,
        "validator_snapshot_sha256": validator_snapshot_sha256,
        "validator_snapshot_project_relative_path": (
            validator_snapshot_project_relative_path
        ),
        **lineage,
    }
    if repair_source:
        identity["repair_for_generation_id"] = repair_source
    if replacement_enabled:
        identity["replacement_for_generation_id"] = replacement_source_generation_id
        identity["replacement_context_sha256"] = replacement_context_sha256

    fingerprint = provider_generation_receipt_service.execution_fingerprint(identity)

    try:
        started = provider_generation_receipt_service.begin_execution(
            project_id,
            generation_id,
            fingerprint=fingerprint,
            identity=identity,
        )
    except provider_generation_receipt_service.ProviderGenerationReceiptError as exc:
        raise ProviderExecutionError(
            "EXECUTION_RECONCILIATION_REQUIRED",
            str(exc),
            reconciliation_required=True,
        ) from exc

    if started.get("status") == "completed":
        receipt = started["receipt"]
        usage_event = receipt.get("usage_event")
        if not isinstance(usage_event, dict):
            raise ProviderExecutionError(
                "RECEIPT_USAGE_MISSING",
                "The immutable provider receipt is missing its committed usage event.",
                reconciliation_required=True,
            )
        composition_usage_event = receipt.get("composition_usage_event")
        if not isinstance(composition_usage_event, dict):
            raise ProviderExecutionError(
                "RECEIPT_USAGE_MISSING",
                "The immutable two-pass receipt is missing composition usage.",
                reconciliation_required=True,
            )
        try:
            provider_usage_service.append_usage_event(project_id, composition_usage_event)
            editorial_usage_event = receipt.get("editorial_usage_event")
            if isinstance(editorial_usage_event, dict):
                provider_usage_service.append_usage_event(project_id, editorial_usage_event)
            provider_usage_service.append_usage_event(project_id, usage_event)
        except provider_usage_service.ProviderUsageError as exc:
            raise ProviderExecutionError(
                "RECEIPT_USAGE_RECONCILIATION_FAILED",
                str(exc),
                reconciliation_required=True,
            ) from exc
        _quality_gate_receipt(
            receipt,
            hard_prose_metrics=hard_prose_metrics,
        )
        model_origin = _ensure_model_origin(project_id, receipt)
        return _receipt_response(
            receipt,
            model_origin=model_origin,
            idempotent_replay=True,
        )

    if started.get("status") != "started":
        prior_intent = dict(started.get("intent") or {})
        prior_reconciliation = dict(prior_intent.get("reconciliation") or {})
        prior_code = str(prior_reconciliation.get("code") or "").strip()
        prior_status = str(prior_intent.get("status") or "").strip()
        pending_expired = False
        if prior_status == "provider_call_pending":
            try:
                created_at = datetime.fromisoformat(
                    str(prior_intent.get("created_at") or "").replace("Z", "+00:00")
                )
                if created_at.tzinfo is None:
                    created_at = created_at.replace(tzinfo=timezone.utc)
                pending_expired = (
                    datetime.now(timezone.utc) - created_at
                ).total_seconds() > float(timeout_seconds) + 30.0
            except (TypeError, ValueError):
                pending_expired = True
            if pending_expired:
                prior_intent = provider_generation_receipt_service.mark_reconciliation_required(
                    project_id,
                    generation_id,
                    fingerprint=fingerprint,
                    code="PROVIDER_CALL_ORPHANED",
                    message=(
                        "The provider attempt exceeded its execution window without "
                        "recording an immutable response. The original identity will not "
                        "be replayed. A separately confirmed attempt may use a new identity."
                    ),
                )
                prior_reconciliation = dict(prior_intent.get("reconciliation") or {})
                prior_code = "PROVIDER_CALL_ORPHANED"
        prior_terminal = prior_code in {
            "H5_COMPOSITION_TRUNCATED",
            "H5_COMPOSITION_EMPTY",
        }
        new_attempt_allowed = (
            prior_terminal
            or pending_expired
            or prior_status == "reconciliation_required"
        )
        raise ProviderExecutionError(
            prior_code if prior_terminal else "EXECUTION_RECONCILIATION_REQUIRED",
            (
                (
                    str(prior_reconciliation.get("message") or prior_code)
                    + " The failed provider attempt and its usage are already recorded. "
                    "A newly confirmed generation may use a new execution identity; "
                    "the failed call will not be replayed."
                )
                if prior_terminal
                else ((
                    str(prior_reconciliation.get("message") or prior_code)
                    + " The original provider identity remains preserved for audit and "
                    "will not be replayed. A newly confirmed generation may create a "
                    "separate billable provider attempt."
                ) if new_attempt_allowed else (
                    "This generation request is already running. Italus will not start "
                    "a duplicate provider call with the same identity. Wait for the "
                    "active request to finish; its completed receipt will remain the "
                    "authoritative result."
                ))
            ),
            details={
                "intent": prior_intent,
                "new_attempt_allowed": new_attempt_allowed,
                "prior_attempt_recorded": prior_terminal,
                "fresh_confirmation_required": new_attempt_allowed,
                "possible_prior_charge": new_attempt_allowed and not prior_terminal,
            },
            reconciliation_required=(not prior_terminal and new_attempt_allowed),
        )

    try:
        api_key = provider_credential_service.resolve_api_key(lineage["provider_id"])
    except provider_credential_service.ProviderCredentialError as exc:
        provider_generation_receipt_service.release_execution_intent(
            project_id,
            generation_id,
            fingerprint=fingerprint,
        )
        raise ProviderExecutionError(
            "CREDENTIAL_RESOLUTION_FAILED",
            "The backend credential could not be resolved for provider execution.",
        ) from exc
    if not api_key:
        provider_generation_receipt_service.release_execution_intent(
            project_id,
            generation_id,
            fingerprint=fingerprint,
        )
        raise ProviderExecutionError(
            "CREDENTIAL_RESOLUTION_FAILED",
            "The backend credential could not be resolved for provider execution.",
        )

    post_resolution = _current_lineage(project_id)
    if not _same_lineage(lineage, post_resolution):
        provider_generation_receipt_service.release_execution_intent(
            project_id,
            generation_id,
            fingerprint=fingerprint,
        )
        raise ProviderExecutionError(
            "EXECUTION_LINEAGE_DRIFT",
            "Provider binding, credential, or pricing lineage changed during credential resolution.",
        )

    executor = direct_executor or provider_direct_generation_service.execute_direct_generation
    validator_sidecar = validation_snapshot.get("validator_sidecar")
    validator_sidecar = validator_sidecar if isinstance(validator_sidecar, dict) else {}
    validation_rules = validator_sidecar.get("validation_rules")
    validation_rules = validation_rules if isinstance(validation_rules, list) else []
    semantic_authority = {
        "typed_authorized_facts": dict(validator_sidecar.get("typed_authorized_facts") or {}),
        "chapter_execution_contract": dict(validator_sidecar.get("chapter_execution_contract") or {}),
    }
    provider_label = str(lineage["provider_id"] or "Provider").replace("_", " ").title()
    progress_phases = {
        "composition_started": (
            2,
            f"{provider_label} is drafting composition pass 1 using the current chapter plan, Canon, prose rules, and author voice projection.",
        ),
        "composition_completed": (
            3,
            "Composition pass 1 returned. Italus is measuring hard writing rules and preparing targeted editorial corrections.",
        ),
        "editorial_started": (
            4,
            f"{provider_label} is revising editorial pass 2 against the correction manifest and the same governing authority.",
        ),
        "editorial_completed": (
            5,
            "Editorial pass 2 returned. Italus is measuring the final prose and deciding whether the single bounded word-count repair is required.",
        ),
        "word_count_repair_started": (
            6,
            f"{provider_label} is expanding the exact Pass 2 prose to meet the minimum word count while preserving every passing constraint.",
        ),
        "word_count_repair_completed": (
            7,
            "The bounded word-count repair returned. Italus is verifying the complete prose and preparing immutable receipts.",
        ),
        "bounded_repair_started": (
            6,
            f"{provider_label} is performing the single bounded repair for word count, excess similes, or both while preserving the chapter's governing authority.",
        ),
        "bounded_repair_completed": (
            7,
            "The bounded prose repair returned. Italus is rechecking hard metrics and the simile screen before local validation.",
        ),
    }

    def publish_two_pass_progress(event: dict[str, Any]) -> None:
        phase = str(event.get("phase") or "")
        index, message = progress_phases.get(phase, (1, "Provider generation is progressing."))
        try:
            provider_generation_receipt_service.update_execution_progress(
                project_id,
                generation_id,
                phase=phase,
                phase_index=index,
                phase_total=8,
                pass_current=int(event.get("pass_number") or 0),
                pass_total=int(event.get("pass_total") or 2),
                author_message=message,
            )
        except provider_generation_receipt_service.ProviderGenerationReceiptError:
            _GENERATION_DIAGNOSTICS_LOG.warning(
                "Could not publish provider generation progress for %s", generation_id,
                exc_info=True,
            )
    try:
        two_pass_result = two_pass_editorial_service.execute_two_pass(
            executor=executor,
            provider_id=lineage["provider_id"],
            model_id=lineage["model_id"],
            system_text=system_text,
            composition_prompt_text=prompt_text,
            max_output_tokens=max_output_tokens,
            api_key=api_key,
            timeout_seconds=float(timeout_seconds),
            hard_prose_metrics=hard_prose_metrics,
            target_output=target_output,
            validation_rules=validation_rules,
            semantic_authority=semantic_authority,
            provider_safe_constraints=[
                str(item).strip()
                for item in list(generation_guardrails.get("provider_safe_constraints") or [])
                if str(item).strip()
            ],
            progress_callback=publish_two_pass_progress,
        )
        provider_result = dict(two_pass_result["final_result"])
        try:
            provider_generation_receipt_service.update_execution_progress(
                project_id,
                generation_id,
                phase="committing_provider_receipt",
                phase_index=8,
                phase_total=8,
                pass_current=3 if two_pass_result.get("bounded_repair_pass") else 2,
                pass_total=3 if two_pass_result.get("bounded_repair_pass") else 2,
                author_message=(
                    "Italus accepted the completed provider workflow and is committing usage, provenance, "
                    "the final draft receipt, and validation handoff."
                ),
            )
        except provider_generation_receipt_service.ProviderGenerationReceiptError:
            _GENERATION_DIAGNOSTICS_LOG.warning(
                "Could not publish provider receipt progress for %s", generation_id,
                exc_info=True,
            )
    except two_pass_editorial_service.TwoPassEditorialError as exc:
        pass_record = dict(exc.pass_result or {})
        completed_passes = list(exc.completed_passes or ([pass_record] if pass_record else []))
        for completed_pass in completed_passes:
            pass_role = str(completed_pass.get("role") or "completed_pass")
            usage_event = _h5_pass_usage_event(
                generation_id=generation_id, pass_role=pass_role, pass_record=completed_pass,
                lineage=lineage, request_content_sha256=request_content_sha256,
                prompt_sha256=prompt_sha256, provider_system_sha256=provider_system_sha256,
                provider_user_prompt_sha256=provider_user_prompt_sha256,
                generation_type="replacement" if replacement_enabled else ("repair" if repair_source else "original"),
                max_output_tokens=max_output_tokens,
            )
            try:
                provider_usage_service.append_usage_event(project_id, usage_event)
            except provider_usage_service.ProviderUsageError:
                pass
        provider_generation_receipt_service.mark_reconciliation_required(
            project_id, generation_id, fingerprint=fingerprint, code=exc.code,
            message=str(exc), provider_request_id=pass_record.get("provider_request_id"),
        )
        terminal_failure = exc.code in {
            "H5_COMPOSITION_TRUNCATED",
            "H5_COMPOSITION_EMPTY",
        }
        new_attempt_allowed = terminal_failure or exc.code in {
            "H5_EDITORIAL_PROVIDER_FAILED", "H5_WORD_COUNT_REPAIR_PROVIDER_FAILED",
        }
        failure_details = {
            "completed_pass": pass_record,
            "completed_passes": completed_passes,
            "new_attempt_allowed": terminal_failure,
            "prior_attempt_recorded": True,
            "fresh_confirmation_required": new_attempt_allowed,
            "possible_prior_charge": exc.code in {
                "H5_EDITORIAL_PROVIDER_FAILED", "H5_WORD_COUNT_REPAIR_PROVIDER_FAILED",
            },
            "generation_id": generation_id,
        }
        if new_attempt_allowed:
            failure_details["new_attempt_allowed"] = True
        raise ProviderExecutionError(
            exc.code,
            str(exc),
            details=failure_details,
            reconciliation_required=not terminal_failure,
        ) from exc
    except provider_direct_generation_service.ProviderDirectGenerationError as exc:
        if exc.reconciliation_required:
            provider_generation_receipt_service.mark_reconciliation_required(
                project_id,
                generation_id,
                fingerprint=fingerprint,
                code=exc.code,
                message=str(exc),
                provider_request_id=exc.request_id,
            )
        else:
            provider_generation_receipt_service.release_execution_intent(
                project_id,
                generation_id,
                fingerprint=fingerprint,
            )
        raise ProviderExecutionError(
            exc.code,
            str(exc),
            details={
                **exc.to_safe_dict(),
                "new_attempt_allowed": exc.reconciliation_required,
                "fresh_confirmation_required": exc.reconciliation_required,
                "possible_prior_charge": exc.reconciliation_required,
                "generation_id": generation_id,
            },
            reconciliation_required=exc.reconciliation_required,
        ) from exc
    except Exception as exc:
        _GENERATION_DIAGNOSTICS_LOG.exception(
            "Unexpected provider execution failure for generation %s", generation_id
        )
        provider_generation_receipt_service.mark_reconciliation_required(
            project_id,
            generation_id,
            fingerprint=fingerprint,
            code="PROVIDER_EXECUTION_UNEXPECTED",
            message=(
                "The provider attempt ended before Italus could commit an immutable "
                "receipt. The original identity will not be replayed."
            ),
        )
        raise ProviderExecutionError(
            "PROVIDER_EXECUTION_UNEXPECTED",
            (
                "The provider attempt ended before Italus could commit an immutable "
                "receipt. A separately confirmed generation may use a new identity."
            ),
            details={
                "new_attempt_allowed": True,
                "fresh_confirmation_required": True,
                "possible_prior_charge": True,
                "generation_id": generation_id,
            },
            reconciliation_required=True,
        ) from exc
    finally:
        # Never retain the provider credential in an application result structure.
        api_key = None

    returned_model = str(provider_result.get("returned_model_id") or "").strip()
    if returned_model and returned_model != lineage["model_id"]:
        provider_generation_receipt_service.mark_reconciliation_required(
            project_id,
            generation_id,
            fingerprint=fingerprint,
            code="MODEL_IDENTITY_MISMATCH",
            message=(
                "The provider generation response identified a different model than "
                "the exact project binding. Billing reconciliation is required."
            ),
            provider_request_id=str(
                provider_result.get("provider_request_id") or ""
            ).strip()
            or None,
        )
        raise ProviderExecutionError(
            "MODEL_IDENTITY_MISMATCH",
            "The provider returned a different model identity than the project binding.",
            reconciliation_required=True,
        )

    composition_pass = dict(two_pass_result.get("composition_pass") or {})
    composition_model = str(composition_pass.get("returned_model_id") or "").strip()
    if composition_model and composition_model != lineage["model_id"]:
        provider_generation_receipt_service.mark_reconciliation_required(
            project_id, generation_id, fingerprint=fingerprint,
            code="MODEL_IDENTITY_MISMATCH",
            message="The composition pass returned a different model identity than the project binding.",
            provider_request_id=composition_pass.get("provider_request_id"),
        )
        raise ProviderExecutionError(
            "MODEL_IDENTITY_MISMATCH",
            "The composition pass returned a different model identity than the project binding.",
            reconciliation_required=True,
        )

    editorial_pass = dict(two_pass_result.get("editorial_pass") or {})
    editorial_model = str(editorial_pass.get("returned_model_id") or "").strip()
    if editorial_model and editorial_model != lineage["model_id"]:
        provider_generation_receipt_service.mark_reconciliation_required(
            project_id, generation_id, fingerprint=fingerprint,
            code="MODEL_IDENTITY_MISMATCH",
            message="The editorial pass returned a different model identity than the project binding.",
            provider_request_id=editorial_pass.get("provider_request_id"),
        )
        raise ProviderExecutionError(
            "MODEL_IDENTITY_MISMATCH",
            "The editorial pass returned a different model identity than the project binding.",
            reconciliation_required=True,
        )

    composition_usage = dict(composition_pass.get("usage") or {})
    composition_usage_event = {
        "usage_event_id": f"usage_{generation_id[4:]}_composition",
        "generation_id": generation_id,
        "provider_id": lineage["provider_id"],
        "model_id": lineage["model_id"],
        "pricing_version_id": lineage["pricing_version_id"],
        "credential_instance_id": lineage["credential_instance_id"],
        "binding_instance_id": lineage["binding_instance_id"],
        "actual_input_tokens": composition_usage.get("actual_input_tokens"),
        "actual_output_tokens": composition_usage.get("actual_output_tokens"),
        "cache_write_5m_tokens": composition_usage.get("cache_write_5m_tokens", 0),
        "cache_write_1h_tokens": composition_usage.get("cache_write_1h_tokens", 0),
        "cache_read_tokens": composition_usage.get("cache_read_tokens", 0),
        "provider_request_id": composition_pass.get("provider_request_id"),
        "provider_status": composition_pass.get("provider_status"),
        "provider_stop_reason": composition_pass.get("stop_reason"),
        "request_content_sha256": request_content_sha256,
        "prompt_sha256": prompt_sha256,
        "provider_system_sha256": provider_system_sha256,
        "provider_user_prompt_sha256": provider_user_prompt_sha256,
        "provider_execution_schema_version": PROVIDER_EXECUTION_SCHEMA_VERSION,
        "generation_type": "replacement" if replacement_enabled else ("repair" if repair_source else "original"),
        "provider_pass_role": "composition",
        "requested_output_token_ceiling": max_output_tokens,
    }
    try:
        composition_usage_result = provider_usage_service.append_usage_event(
            project_id, composition_usage_event
        )
    except provider_usage_service.ProviderUsageError as exc:
        provider_generation_receipt_service.mark_reconciliation_required(
            project_id, generation_id, fingerprint=fingerprint,
            code="COMPOSITION_USAGE_LEDGER_COMMIT_FAILED",
            message="Composition usage could not be committed; automatic replay is blocked.",
            provider_request_id=composition_pass.get("provider_request_id"),
        )
        raise ProviderExecutionError(
            "COMPOSITION_USAGE_LEDGER_COMMIT_FAILED", str(exc), reconciliation_required=True
        ) from exc
    committed_composition_usage = composition_usage_result.get("event")
    if not isinstance(committed_composition_usage, dict):
        raise ProviderExecutionError(
            "COMPOSITION_USAGE_LEDGER_COMMIT_INVALID",
            "The usage ledger did not return the committed composition usage event.",
            reconciliation_required=True,
        )

    repair_pass = dict(
        two_pass_result.get("bounded_repair_pass")
        or two_pass_result.get("word_count_repair_pass")
        or {}
    )
    committed_editorial_usage = None
    if repair_pass:
        editorial_usage_event = _h5_pass_usage_event(
            generation_id=generation_id,
            pass_role="editorial",
            pass_record=editorial_pass,
            lineage=lineage,
            request_content_sha256=request_content_sha256,
            prompt_sha256=prompt_sha256,
            provider_system_sha256=provider_system_sha256,
            provider_user_prompt_sha256=provider_user_prompt_sha256,
            generation_type="replacement" if replacement_enabled else ("repair" if repair_source else "original"),
            max_output_tokens=max_output_tokens,
        )
        try:
            editorial_usage_result = provider_usage_service.append_usage_event(
                project_id, editorial_usage_event
            )
        except provider_usage_service.ProviderUsageError as exc:
            provider_generation_receipt_service.mark_reconciliation_required(
                project_id, generation_id, fingerprint=fingerprint,
                code="EDITORIAL_USAGE_LEDGER_COMMIT_FAILED",
                message="Editorial usage could not be committed before the bounded repair receipt.",
                provider_request_id=editorial_pass.get("provider_request_id"),
            )
            raise ProviderExecutionError(
                "EDITORIAL_USAGE_LEDGER_COMMIT_FAILED", str(exc), reconciliation_required=True
            ) from exc
        committed_editorial_usage = editorial_usage_result.get("event")
        if not isinstance(committed_editorial_usage, dict):
            raise ProviderExecutionError(
                "EDITORIAL_USAGE_LEDGER_COMMIT_INVALID",
                "The usage ledger did not return the committed editorial usage event.",
                reconciliation_required=True,
            )

    output_text = str(provider_result.get("output_text") or "")
    try:
        quality_gate_report = generation_quality_gate_service.evaluate_output(
            output_text,
            stop_reason=str(provider_result.get("stop_reason") or ""),
            hard_prose_metrics=hard_prose_metrics,
        )
    except generation_quality_gate_service.GenerationQualityGateError as exc:
        raise ProviderExecutionError(
            exc.code,
            str(exc),
            details=dict(exc.details or {}),
            reconciliation_required=True,
        ) from exc

    usage = provider_result.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    final_pass_role = str(repair_pass.get("role") or "editorial") if repair_pass else "editorial"
    usage_event_id = f"usage_{generation_id[4:]}_{final_pass_role}"
    usage_event = {
        "usage_event_id": usage_event_id,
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
        "provider_request_id": (
            str(provider_result.get("provider_request_id") or "").strip() or None
        ),
        "provider_status": str(provider_result.get("provider_status") or "").strip(),
        "provider_stop_reason": (
            str(provider_result.get("stop_reason") or "").strip() or None
        ),
        "request_content_sha256": request_content_sha256,
        "prompt_sha256": prompt_sha256,
        "provider_system_sha256": provider_system_sha256,
        "provider_user_prompt_sha256": provider_user_prompt_sha256,
        "provider_execution_schema_version": PROVIDER_EXECUTION_SCHEMA_VERSION,
        "generation_quality_gate_passed": quality_gate_report.get("passed") is True,
        "generation_type": "replacement" if replacement_enabled else ("repair" if repair_source else "original"),
        "target_words": target_output.get("project_target_words"),
        "minimum_words": target_output.get("prose_rulebook_minimum_words"),
        "preferred_maximum_words": target_output.get("preferred_maximum_words"),
        "hard_maximum_words": target_output.get("hard_maximum_words"),
        "requested_output_token_ceiling": max_output_tokens,
        "actual_word_count": ((quality_gate_report.get("deterministic_metrics") or {}).get("word_count") or {}).get("measurement"),
        "output_truncated": str(provider_result.get("stop_reason") or "").strip().lower() in {"max_tokens", "max_output_tokens", "length", "token_limit"},
        "candidate_promoted_to_author_review": bool(
            output_text.strip()
            and all(
                isinstance(blocker, dict)
                and blocker.get("code") == "DETERMINISTIC_PROSE_FAILURE"
                for blocker in quality_gate_report.get("blockers") or []
            )
        ),
        "provider_pass_role": final_pass_role,
    }
    if replacement_enabled:
        usage_event["replacement_for_generation_id"] = (
            replacement_source_generation_id
        )
        usage_event["replacement_context_sha256"] = replacement_context_sha256

    try:
        usage_result = provider_usage_service.append_usage_event(
            project_id,
            usage_event,
        )
    except provider_usage_service.ProviderUsageError as exc:
        provider_generation_receipt_service.mark_reconciliation_required(
            project_id,
            generation_id,
            fingerprint=fingerprint,
            code="USAGE_LEDGER_COMMIT_FAILED",
            message=(
                "The provider returned authoritative usage but the immutable usage "
                "ledger could not commit it. Automatic provider replay is blocked."
            ),
            provider_request_id=str(
                provider_result.get("provider_request_id") or ""
            ).strip()
            or None,
        )
        raise ProviderExecutionError(
            "USAGE_LEDGER_COMMIT_FAILED",
            str(exc),
            reconciliation_required=True,
        ) from exc

    committed_event = usage_result.get("event")
    if not isinstance(committed_event, dict):
        raise ProviderExecutionError(
            "USAGE_LEDGER_COMMIT_INVALID",
            "The usage ledger did not return the committed usage event.",
            reconciliation_required=True,
        )
    if (
        str(committed_event.get("binding_instance_id") or "")
        != lineage["binding_instance_id"]
        or str(committed_event.get("credential_instance_id") or "")
        != lineage["credential_instance_id"]
        or str(committed_event.get("pricing_version_id") or "")
        != lineage["pricing_version_id"]
        or str(committed_event.get("pricing_version_sha256") or "")
        != lineage["pricing_version_sha256"]
        or str(committed_event.get("provider_id") or "")
        != lineage["provider_id"]
        or str(committed_event.get("model_id") or "")
        != lineage["model_id"]
    ):
        provider_generation_receipt_service.mark_reconciliation_required(
            project_id,
            generation_id,
            fingerprint=fingerprint,
            code="USAGE_LINEAGE_MISMATCH",
            message="Committed usage lineage does not match the provider execution snapshot.",
            provider_request_id=str(
                provider_result.get("provider_request_id") or ""
            ).strip()
            or None,
        )
        raise ProviderExecutionError(
            "USAGE_LINEAGE_MISMATCH",
            "Committed usage lineage does not match the provider execution snapshot.",
            reconciliation_required=True,
        )

    receipt_payload = {
        "provider_id": lineage["provider_id"],
        "model_id": lineage["model_id"],
        "service_tier": lineage["service_tier"],
        "inference_scope": lineage["inference_scope"],
        "binding_instance_id": lineage["binding_instance_id"],
        "credential_instance_id": lineage["credential_instance_id"],
        "pricing_version_id": lineage["pricing_version_id"],
        "pricing_version_sha256": lineage["pricing_version_sha256"],
        "request_content_sha256": request_content_sha256,
        "prompt_sha256": prompt_sha256,
        "provider_system_sha256": provider_system_sha256,
        "provider_user_prompt_sha256": provider_user_prompt_sha256,
        "validator_sidecar_sha256": validator_sidecar_sha256,
        "validator_contract_sha256": validator_contract_sha256,
        "validator_snapshot_sha256": validator_snapshot_sha256,
        "validator_snapshot_project_relative_path": (
            validator_snapshot_project_relative_path
        ),
        "book_number": int(book_number),
        "chapter_number": int(chapter_number),
        "provider_request_id": (
            str(provider_result.get("provider_request_id") or "").strip() or None
        ),
        "provider_status": str(provider_result.get("provider_status") or "").strip(),
        "stop_reason": (
            str(provider_result.get("stop_reason") or "").strip() or None
        ),
        "provider_received_at": provider_result.get("received_at"),
        "output_content_type": "text/plain",
        "output_text": output_text,
        "output_text_sha256": hashlib.sha256(
            output_text.encode("utf-8")
        ).hexdigest(),
        "generation_quality_gate": quality_gate_report,
        "target_output": dict(target_output),
        "usage_event": committed_event,
        "composition_usage_event": committed_composition_usage,
        **(
            {"editorial_usage_event": committed_editorial_usage}
            if committed_editorial_usage else {}
        ),
        "two_pass_execution": {
            "schema_version": two_pass_result.get("schema_version"),
            "composition_pass": two_pass_result.get("composition_pass"),
            "composition_quality_gate": two_pass_result.get("composition_quality_gate"),
            "correction_manifest": two_pass_result.get("correction_manifest"),
            "editorial_pass": two_pass_result.get("editorial_pass"),
            "editorial_request": two_pass_result.get("editorial_request"),
            "editorial_quality_gate": two_pass_result.get("editorial_quality_gate"),
            "editorial_status": two_pass_result.get("editorial_status"),
            "final_selection": two_pass_result.get("final_selection"),
            "bounded_repair": two_pass_result.get("bounded_repair"),
            "bounded_repair_pass": two_pass_result.get("bounded_repair_pass"),
            "bounded_repair_request": two_pass_result.get("bounded_repair_request"),
            "bounded_repair_quality_gate": two_pass_result.get("bounded_repair_quality_gate"),
            "word_count_repair_pass": two_pass_result.get("word_count_repair_pass"),
            "word_count_repair_request": two_pass_result.get("word_count_repair_request"),
            "word_count_repair_quality_gate": two_pass_result.get("word_count_repair_quality_gate"),
        },
        "author_review_persisted": False,
        "approved_continuity_committed": False,
    }
    if repair_source:
        receipt_payload["repair_for_generation_id"] = repair_source
    if replacement_enabled:
        receipt_payload["replacement_for_generation_id"] = (
            replacement_source_generation_id
        )
        receipt_payload["replacement_context_sha256"] = replacement_context_sha256
        receipt_payload["replacement_correction_context"] = replacement_context

    try:
        receipt = provider_generation_receipt_service.write_receipt_once(
            project_id,
            generation_id,
            fingerprint=fingerprint,
            receipt=receipt_payload,
        )
    except provider_generation_receipt_service.ProviderGenerationReceiptError as exc:
        raise ProviderExecutionError(
            "PROVIDER_RECEIPT_COMMIT_FAILED",
            str(exc),
            reconciliation_required=True,
        ) from exc

    diagnostic = None
    if os.environ.get("ITALUS_GENERATION_DIAGNOSTICS") == "1":
        metrics = quality_gate_report.get("deterministic_metrics") or {}
        diagnostic = {
            "generation_id": generation_id,
            "book_number": int(book_number),
            "chapter_number": int(chapter_number),
            "provider_id": lineage["provider_id"],
            "model_id": lineage["model_id"],
            "prompt_sha256": prompt_sha256,
            "provider_system_sha256": provider_system_sha256,
            "provider_user_prompt_sha256": provider_user_prompt_sha256,
            "output_text_sha256": receipt.get("output_text_sha256"),
            "stop_reason": str(receipt.get("stop_reason") or ""),
            "quality_gate_passed": quality_gate_report.get("passed") is True,
            "candidate_reviewable": bool(
                output_text.strip()
                and not any(
                    blocker.get("code") != "DETERMINISTIC_PROSE_FAILURE"
                    for blocker in quality_gate_report.get("blockers") or []
                )
            ),
            "failed_metrics": sorted(
                name for name, result in metrics.items()
                if isinstance(result, dict) and result.get("passed") is not True
            ),
            "measurements": {
                name: result.get("measurement")
                for name, result in metrics.items()
                if isinstance(result, dict)
            },
            "input_tokens": committed_event.get("actual_input_tokens"),
            "output_tokens": committed_event.get("actual_output_tokens"),
        }
        _GENERATION_DIAGNOSTICS_LOG.warning(
            "ITALUS_GENERATION_DIAGNOSTICS %s",
            json.dumps(diagnostic, sort_keys=True),
        )

    quality_gate = _quality_gate_receipt(
        receipt,
        hard_prose_metrics=hard_prose_metrics,
    )
    model_origin = _ensure_model_origin(project_id, receipt)
    response = _receipt_response(
        receipt,
        model_origin=model_origin,
        idempotent_replay=False,
    )
    response["generation_quality_gate"] = quality_gate
    if diagnostic is not None:
        response["generation_diagnostics"] = diagnostic
    return response
