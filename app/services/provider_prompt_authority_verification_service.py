"""Fail-closed verification of the exact provider-bound generation payload."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from app import prompt_builder


SCHEMA_VERSION = "italus.provider_prompt_authority_verification.v1"
DEFAULT_CONTEXT_WINDOWS = {"anthropic": 200_000, "openai": 200_000}


class ProviderPromptAuthorityError(RuntimeError):
    def __init__(self, code: str, message: str, *, details: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = dict(details or {})


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _require_object(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict) or not value:
        raise ProviderPromptAuthorityError("PROVIDER_AUTHORITY_MISSING", f"Required authority object is missing: {key}.")
    return value


def _require_list(parent: dict[str, Any], key: str) -> list[Any]:
    value = parent.get(key)
    if not isinstance(value, list):
        raise ProviderPromptAuthorityError("PROVIDER_AUTHORITY_MISSING", f"Required authority list is missing: {key}.")
    return value


def verify_provider_bound_authority(
    *,
    provider_id: str,
    model_id: str,
    prompt: dict[str, Any],
    expected_system_sha256: str,
    expected_user_sha256: str,
    requested_output_tokens: int,
    locally_estimated_input_tokens: int,
    source_artifacts: dict[str, Any],
    model_context_window_tokens: int | None = None,
) -> dict[str, Any]:
    """Verify precedence, complete authority channels, identity, and capacity."""

    provider = str(provider_id or "").strip().lower()
    model = str(model_id or "").strip()
    if provider not in DEFAULT_CONTEXT_WINDOWS or not model:
        raise ProviderPromptAuthorityError("PROVIDER_MODEL_CAPACITY_UNKNOWN", "Provider/model context capacity is not available.")
    system_contract = _require_object(prompt, "provider_system")
    guardrails = _require_object(system_contract, "generation_guardrails")
    task = _require_object(prompt, "generation_task")
    reference_wrapper = _require_object(prompt, "reference_context")
    chapter_reference = _require_object(reference_wrapper, "chapter_knowledge")
    if chapter_reference.get("raw_chapter_knowledge_included") is not False:
        raise ProviderPromptAuthorityError("PROVIDER_NIC_INVALID", "Provider reference is not the reveal-safe NIC.")
    try:
        reference = json.loads(str(chapter_reference.get("text") or ""))
    except json.JSONDecodeError as exc:
        raise ProviderPromptAuthorityError("PROVIDER_NIC_INVALID", "Provider NIC is not valid JSON.") from exc
    if not isinstance(reference, dict) or reference.get("authority") != "reveal_safe_provider_reference":
        raise ProviderPromptAuthorityError("PROVIDER_NIC_INVALID", "Provider NIC authority is missing.")

    precedence = system_contract.get("precedence")
    if not isinstance(precedence, list) or not precedence or precedence[0] != "generation_guardrails":
        raise ProviderPromptAuthorityError("PROVIDER_AUTHORITY_PRECEDENCE_INVALID", "Generation guardrails must be the first provider authority.")
    required_precedence = {"generation_guardrails", "chapter_reference_context", "author_voice_style"}
    if not required_precedence.issubset(set(precedence)):
        raise ProviderPromptAuthorityError("PROVIDER_AUTHORITY_PRECEDENCE_INVALID", "Provider authority precedence is incomplete.")

    for key in ("required_event_sequence", "required_participants", "required_locations", "story_controls"):
        _require_list(guardrails, key)
    _require_object(guardrails, "pov_contract")
    _require_object(guardrails, "hard_prose_metrics")
    prose = _require_object(guardrails, "full_prose_rulebook")
    if not str(prose.get("sha256") or "") or not str(prose.get("prompt_text") or "").strip():
        raise ProviderPromptAuthorityError("PROVIDER_PROSE_AUTHORITY_MISSING", "Complete prose-rule authority is missing.")

    typed = _require_object(guardrails, "required_typed_authorized_facts")
    if not isinstance(typed.get("claims"), list) or not typed["claims"]:
        raise ProviderPromptAuthorityError("PROVIDER_TYPED_CANON_MISSING", "Typed chapter Canon claims are missing.")
    if task.get("required_typed_authorized_facts") != typed:
        raise ProviderPromptAuthorityError("PROVIDER_AUTHORITY_CHANNEL_MISMATCH", "Typed Canon differs between system and task authority.")

    direction_authority = guardrails.get("chapter_direction_authority")
    if direction_authority is not None:
        if not isinstance(direction_authority, dict):
            raise ProviderPromptAuthorityError(
                "PROVIDER_DIRECTION_AUTHORITY_MISSING",
                "Chapter Direction authority is malformed.",
            )
        direction_keys = (
            "chapter_direction",
            "required_beats",
            "advisory_beats",
            "active_developments",
            "authority_dependencies",
        )
        task_authority = {key: task.get(key) for key in direction_keys}
        reference_authority = reference.get("chapter_direction_authority")
        if task_authority != {key: direction_authority.get(key) for key in direction_keys} or reference_authority != direction_authority:
            raise ProviderPromptAuthorityError(
                "PROVIDER_DIRECTION_AUTHORITY_MISMATCH",
                "Chapter Direction authority differs between provider channels.",
            )

    chapter_execution = _require_object(reference, "chapter_execution")
    for key in ("required_event_sequence", "required_participants", "required_locations"):
        _require_list(chapter_execution, key)
    if not str(task.get("chapter_objective") or "").strip() or not str(task.get("generation_kickoff") or "").strip() or not str(task.get("chapter_plan_sha256") or "").strip():
        raise ProviderPromptAuthorityError("PROVIDER_NARRATIVE_BRIEF_MISSING", "Chapter objective or generation kickoff is missing.")
    artifacts = source_artifacts if isinstance(source_artifacts, dict) else {}
    book_authority = _require_object(artifacts, "book_knowledge")
    if not str(book_authority.get("sha256") or "") or not str(book_authority.get("dependency_set_sha256") or ""):
        raise ProviderPromptAuthorityError("PROVIDER_BOOK_ARC_LINEAGE_MISSING", "Book Arc/Book Knowledge lineage is missing.")

    system_text = prompt_builder.provider_system_text(prompt)
    user_text = prompt_builder.provider_user_prompt_text(prompt)
    system_hash = hashlib.sha256(system_text.encode("utf-8")).hexdigest()
    user_hash = hashlib.sha256(user_text.encode("utf-8")).hexdigest()
    if system_hash != str(expected_system_sha256) or user_hash != str(expected_user_sha256):
        raise ProviderPromptAuthorityError("PROVIDER_PROMPT_IDENTITY_MISMATCH", "Exact provider-bound system/user payload identity changed.")

    measured_input = int(math.ceil((len(system_text.encode("utf-8")) + len(user_text.encode("utf-8"))) / 4.0))
    if measured_input != int(locally_estimated_input_tokens):
        raise ProviderPromptAuthorityError("PROVIDER_INPUT_ESTIMATE_MISMATCH", "Provider-bound input estimate does not match the exact payload.")
    context_window = int(model_context_window_tokens or DEFAULT_CONTEXT_WINDOWS[provider])
    output_tokens = int(requested_output_tokens)
    if context_window <= 0 or output_tokens <= 0 or measured_input + output_tokens > context_window:
        raise ProviderPromptAuthorityError(
            "PROVIDER_CONTEXT_CAPACITY_EXCEEDED",
            "Exact provider input plus requested output exceeds the model context capacity.",
            details={"estimated_input_tokens": measured_input, "requested_output_tokens": output_tokens, "context_window_tokens": context_window},
        )
    return {
        "schema_version": SCHEMA_VERSION,
        "status": "pass",
        "provider_id": provider,
        "model_id": model,
        "provider_system_sha256": system_hash,
        "provider_user_prompt_sha256": user_hash,
        "estimated_input_tokens": measured_input,
        "requested_output_tokens": output_tokens,
        "context_window_tokens": context_window,
        "authority_manifest_sha256": hashlib.sha256(_canonical({"precedence": precedence, "guardrails": guardrails, "reference": reference, "task": task, "book_authority": book_authority}).encode("utf-8")).hexdigest(),
    }


def verify_provider_authority_parity(pass_payloads: list[dict[str, Any]]) -> dict[str, Any]:
    """Fail closed unless every provider pass carries identical direction authority."""

    if not isinstance(pass_payloads, list) or not pass_payloads:
        raise ProviderPromptAuthorityError(
            "PROVIDER_DIRECTION_AUTHORITY_MISSING",
            "No provider pass authority was supplied.",
        )
    roles: list[str] = []
    expected: str | None = None
    required_keys = (
        "chapter_direction",
        "required_beats",
        "advisory_beats",
        "active_developments",
        "authority_dependencies",
    )
    for payload in pass_payloads:
        task = payload.get("generation_task") if isinstance(payload, dict) else None
        dependencies = task.get("authority_dependencies") if isinstance(task, dict) else None
        authority_sha = str((dependencies or {}).get("authority_sha256") or "")
        if not isinstance(task, dict) or not authority_sha or any(key not in task for key in required_keys):
            raise ProviderPromptAuthorityError(
                "PROVIDER_DIRECTION_AUTHORITY_MISSING",
                "A provider pass lacks complete Chapter Direction authority.",
            )
        canonical = _canonical({key: task[key] for key in required_keys})
        if expected is None:
            expected = canonical
        elif canonical != expected:
            raise ProviderPromptAuthorityError(
                "PROVIDER_DIRECTION_AUTHORITY_MISMATCH",
                "Provider passes do not carry identical Chapter Direction authority.",
            )
        roles.append(str(payload.get("role") or ""))
    return {
        "schema_version": "italus.provider_direction_authority_parity.v1",
        "status": "pass",
        "roles": roles,
        "authority_sha256": hashlib.sha256(str(expected).encode("utf-8")).hexdigest(),
    }
