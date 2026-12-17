"""Immutable audited semantic-validation receipts for one exact candidate version."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import threading
import time
from typing import Any
import uuid

from app.projects import project_loader

SEMANTIC_STORE_MARKER = "primary45-semantic-validation-store-v1"
SEMANTIC_RECEIPT_SCHEMA_VERSION = "candidate_semantic_validation_receipt_v1"
SEMANTIC_INTENT_SCHEMA_VERSION = "candidate_semantic_validation_intent_v1"
_ID_RE = re.compile(r"^semval_[0-9a-f]{32}$")


class CandidateSemanticValidationStoreError(RuntimeError):
    pass


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def semantic_validation_id_for(
    project_id: str,
    generation_id: str,
    *,
    content_sha256: str,
    validator_contract_sha256: str,
    idempotency_key: str,
    reconciliation_policy_version: str = "",
    prompt_version: str = "",
    model_id: str = "",
    model_digest: str = "",
    entailment_model_digest: str = "",
    rule_set_sha256: str = "",
) -> str:
    project = project_loader.validate_project_id(project_id)
    key = str(idempotency_key or "").strip()
    if not key:
        raise CandidateSemanticValidationStoreError("idempotency_key is required")
    if len(key.encode("utf-8")) > 256:
        raise CandidateSemanticValidationStoreError("idempotency_key exceeds 256 UTF-8 bytes")
    identity = {
        "project_id": project,
        "generation_id": str(generation_id or "").strip(),
        "content_sha256": str(content_sha256 or "").strip().lower(),
        "validator_contract_sha256": str(validator_contract_sha256 or "").strip().lower(),
        "idempotency_key": key,
        "reconciliation_policy_version": str(reconciliation_policy_version or ""),
        "prompt_version": str(prompt_version or ""),
        "model_id": str(model_id or ""),
        "model_digest": str(model_digest or ""),
        "entailment_model_digest": str(entailment_model_digest or ""),
        "rule_set_sha256": str(rule_set_sha256 or "").lower(),
    }
    return "semval_" + _sha256(identity)[:32]


def _safe_id(value: str) -> str:
    cleaned = str(value or "").strip().lower()
    if not _ID_RE.fullmatch(cleaned):
        raise CandidateSemanticValidationStoreError("semantic_validation_id is invalid")
    return cleaned


def _root(project_id: str) -> Path:
    project_loader.load_manifest(project_id)
    return project_loader.project_dir(project_id) / "usage"


def receipt_path(project_id: str, semantic_validation_id: str) -> Path:
    return _root(project_id) / "semantic_validation_receipts" / f"{_safe_id(semantic_validation_id)}.json"


def intent_path(project_id: str, semantic_validation_id: str) -> Path:
    return _root(project_id) / "semantic_validation_intents" / f"{_safe_id(semantic_validation_id)}.json"


def record_local_output_diagnostic(
    project_id: str,
    semantic_validation_id: str,
    *,
    output_text: str,
    code: str,
) -> dict[str, Any]:
    """Persist bounded untrusted local output for diagnosis, never as authority."""
    sem_id = _safe_id(semantic_validation_id)
    text = str(output_text or "")
    excerpt = text[:16384]
    path = _root(project_id) / "local_semantic_validation_diagnostics" / f"{sem_id}.json"
    payload = {
        "schema_version": "local_semantic_validation_diagnostic_v1",
        "semantic_validation_id": sem_id,
        "failure_code": str(code or "LOCAL_SEMANTIC_VALIDATION_FAILED"),
        "output_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "output_utf8_bytes": len(text.encode("utf-8")),
        "output_excerpt": excerpt,
        "output_truncated": len(excerpt) != len(text),
        "trusted_semantic_authority": False,
        "created_at": _utc_iso(),
    }
    _write_json_atomic(path, payload)
    return {"path": str(path), "output_sha256": payload["output_sha256"]}


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CandidateSemanticValidationStoreError(f"Semantic validation state is unreadable: {path.name}") from exc
    if not isinstance(value, dict):
        raise CandidateSemanticValidationStoreError(f"Semantic validation state is invalid: {path.name}")
    return value


_WRITE_LOCKS_GUARD = threading.Lock()
_WRITE_LOCKS: dict[str, threading.RLock] = {}


def _write_lock(path: Path) -> threading.RLock:
    key = str(path.resolve())
    with _WRITE_LOCKS_GUARD:
        return _WRITE_LOCKS.setdefault(key, threading.RLock())


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(
        f"{path.name}.{os.getpid()}.{threading.get_ident()}.{uuid.uuid4().hex}.tmp"
    )
    with _write_lock(path):
        try:
            with temp.open("w", encoding="utf-8", newline="\n") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            for attempt in range(5):
                try:
                    os.replace(temp, path)
                    break
                except PermissionError:
                    if attempt == 4:
                        raise
                    time.sleep(0.025 * (2 ** attempt))
        finally:
            try:
                temp.unlink()
            except FileNotFoundError:
                pass


def get_receipt(project_id: str, semantic_validation_id: str) -> dict[str, Any] | None:
    payload = _read_json(receipt_path(project_id, semantic_validation_id))
    if payload is None:
        return None
    if payload.get("schema_version") != SEMANTIC_RECEIPT_SCHEMA_VERSION:
        raise CandidateSemanticValidationStoreError("Semantic validation receipt schema is not supported")
    expected = str(payload.get("receipt_sha256") or "").strip().lower()
    comparable = deepcopy(payload)
    comparable.pop("receipt_sha256", None)
    actual = _sha256(comparable)
    if expected != actual:
        raise CandidateSemanticValidationStoreError("Semantic validation receipt SHA-256 mismatch")
    return payload


def get_intent(project_id: str, semantic_validation_id: str) -> dict[str, Any] | None:
    """Return one exact semantic intent without substituting a newer sibling attempt."""
    payload = _read_json(intent_path(project_id, semantic_validation_id))
    if payload is None:
        return None
    if payload.get("schema_version") != SEMANTIC_INTENT_SCHEMA_VERSION:
        raise CandidateSemanticValidationStoreError("Semantic validation intent schema is not supported")
    return deepcopy(payload)



def receipts_for_generation(project_id: str, generation_id: str) -> list[dict[str, Any]]:
    """Return integrity-checked semantic receipts for one generation."""

    root = _root(project_id) / "semantic_validation_receipts"
    if not root.exists():
        return []
    receipts: list[dict[str, Any]] = []
    for path in sorted(root.glob("semval_*.json")):
        payload = get_receipt(project_id, path.stem)
        if payload is not None and str(payload.get("generation_id") or "") == str(generation_id or ""):
            receipts.append(payload)
    receipts.sort(
        key=lambda item: (
            str(item.get("completed_at") or ""),
            str(item.get("semantic_validation_id") or ""),
        )
    )
    return receipts

def begin_intent(project_id: str, semantic_validation_id: str, identity: dict[str, Any]) -> dict[str, Any]:
    sem_id = _safe_id(semantic_validation_id)
    existing_receipt = get_receipt(project_id, sem_id)
    if existing_receipt is not None:
        return {"status": "completed", "receipt": existing_receipt}

    path = intent_path(project_id, sem_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": SEMANTIC_INTENT_SCHEMA_VERSION,
        "service": SEMANTIC_STORE_MARKER,
        "semantic_validation_id": sem_id,
        "project_id": project_loader.validate_project_id(project_id),
        "identity": deepcopy(identity),
        "identity_sha256": _sha256(identity),
        "created_at": _utc_iso(),
        "status": "provider_call_pending",
        "progress": {
            "phase": "preparing_validation",
            "phase_index": 0,
            "phase_total": 8,
            "batch_current": 0,
            "batch_total": 0,
            "cards_completed": 0,
            "cards_total": 0,
            "current_card_titles": [],
            "model_id": str(identity.get("model_id") or ""),
            "context_tokens": 0,
            "updated_at": _utc_iso(),
            "author_message": "Italus is preparing the exact saved draft for local validation.",
        },
    }
    encoded = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    try:
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        current = _read_json(path)
        if current and str(current.get("identity_sha256") or "") == payload["identity_sha256"]:
            return {"status": "in_progress", "intent": current}
        raise CandidateSemanticValidationStoreError("Semantic validation intent already exists with different identity")
    try:
        os.write(fd, encoded.encode("utf-8"))
    finally:
        os.close(fd)
    return {"status": "started", "intent": payload}


def update_intent_progress(
    project_id: str,
    semantic_validation_id: str,
    *,
    phase: str,
    phase_index: int,
    phase_total: int,
    model_id: str = "",
    batch_current: int = 0,
    batch_total: int = 0,
    cards_completed: int = 0,
    cards_total: int = 0,
    current_card_titles: list[str] | None = None,
    context_tokens: int = 0,
    author_message: str = "",
) -> dict[str, Any]:
    """Atomically publish monotonic progress from the actual local execution loop."""
    path = intent_path(project_id, semantic_validation_id)
    payload = _read_json(path)
    if payload is None:
        raise CandidateSemanticValidationStoreError("Semantic validation execution intent is missing")
    if str(payload.get("status") or "") != "provider_call_pending":
        raise CandidateSemanticValidationStoreError("Semantic validation execution intent is not active")
    previous = payload.get("progress") if isinstance(payload.get("progress"), dict) else {}
    prior_phase = int(previous.get("phase_index") or 0)
    prior_batch = int(previous.get("batch_current") or 0)
    prior_cards = int(previous.get("cards_completed") or 0)
    if int(phase_index) < prior_phase or int(batch_current) < prior_batch or int(cards_completed) < prior_cards:
        raise CandidateSemanticValidationStoreError("Semantic validation progress must be monotonic")
    titles = [str(value).strip() for value in (current_card_titles or []) if str(value).strip()]
    model = str(model_id or previous.get("model_id") or "").strip()
    message = str(author_message or "").strip()
    if not message:
        if phase == "semantic_review":
            card = titles[0] if titles else "the current validation cards"
            message = (
                f"The local validator is reviewing {card} in batch "
                f"{int(batch_current)} of {int(batch_total)}. "
                "Completed batches are preserved while validation continues."
            )
        else:
            labels = {
                "checking_engine": "Italus is checking the local validation engine.",
                "loading_model": "Italus is loading the local validator.",
                "preparing_validation": "Italus is preparing the exact saved draft for local validation.",
                "exact_checks": "Italus is running exact writing and planner checks.",
                "reconciling": "Italus is reconciling model classifications against exact evidence.",
                "committing_receipt": "Italus is committing the exact-content validation receipt.",
            }
            message = labels.get(phase, "Local validation is still progressing.")
    payload["progress"] = {
        "phase": str(phase), "phase_index": int(phase_index), "phase_total": int(phase_total),
        "batch_current": int(batch_current), "batch_total": int(batch_total),
        "cards_completed": int(cards_completed), "cards_total": int(cards_total),
        "current_card_titles": titles, "model_id": model,
        "context_tokens": int(context_tokens or 0), "updated_at": _utc_iso(),
        "author_message": message,
    }
    _write_json_atomic(path, payload)
    return deepcopy(payload)


def release_intent(project_id: str, semantic_validation_id: str) -> None:
    path = intent_path(project_id, semantic_validation_id)
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def recover_stale_local_intent(
    project_id: str, semantic_validation_id: str, *, stale_after_seconds: int = 600,
) -> dict[str, Any]:
    """Audit and release only an abandoned non-billable local execution intent."""
    sem_id = _safe_id(semantic_validation_id)
    path = intent_path(project_id, sem_id)
    payload = _read_json(path)
    if payload is None:
        return {"recovered": False, "reason": "intent_missing"}
    if str((payload.get("identity") or {}).get("provider_id") or "ollama_local") != "ollama_local":
        return {"recovered": False, "reason": "not_local"}
    try:
        created = datetime.fromisoformat(str(payload.get("created_at") or "").replace("Z", "+00:00"))
    except ValueError:
        return {"recovered": False, "reason": "created_at_invalid"}
    age = (datetime.now(timezone.utc) - created).total_seconds()
    if str(payload.get("status") or "") != "provider_call_pending" or age < max(int(stale_after_seconds), 60):
        return {"recovered": False, "reason": "intent_active", "age_seconds": age}
    event = {
        "schema_version": "local_semantic_recovery_event_v1",
        "semantic_validation_id": sem_id, "prior_status": payload.get("status"),
        "prior_identity_sha256": payload.get("identity_sha256"),
        "reason": "lease_expired", "age_seconds": int(age), "recovered_at": _utc_iso(),
        "billable": False,
    }
    recovery = _root(project_id) / "semantic_validation_recovery_events" / f"{sem_id}.json"
    _write_json_atomic(recovery, event)
    path.unlink()
    return {"recovered": True, **event}


def mark_intent_failed(
    project_id: str,
    semantic_validation_id: str,
    *,
    code: str,
    message: str,
    reconciliation_required: bool,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Durably close a started intent without erasing paid-call evidence."""
    path = intent_path(project_id, semantic_validation_id)
    payload = _read_json(path)
    if payload is None:
        return {"status": "missing", "semantic_validation_id": _safe_id(semantic_validation_id)}
    if str(payload.get("status") or "") != "provider_call_pending":
        return payload
    payload["status"] = "reconciliation_required" if reconciliation_required else "failed"
    payload["failed_at"] = _utc_iso()
    payload["failure"] = {
        "code": str(code or "SEMANTIC_VALIDATION_FAILED"),
        "message": str(message or "Semantic validation failed."),
        "reconciliation_required": bool(reconciliation_required),
        "details": deepcopy(details or {}),
    }
    _write_json_atomic(path, payload)
    return payload


def latest_intent_for_generation(
    project_id: str,
    generation_id: str,
    *,
    content_sha256: str | None = None,
    validator_contract_sha256: str | None = None,
) -> dict[str, Any] | None:
    root = _root(project_id) / "semantic_validation_intents"
    if not root.exists():
        return None
    matches = []
    for path in root.glob("semval_*.json"):
        payload = _read_json(path)
        identity = payload.get("identity") if isinstance(payload, dict) else {}
        if (
            isinstance(identity, dict)
            and str(identity.get("generation_id") or "") == str(generation_id or "")
            and (
                content_sha256 is None
                or str(identity.get("content_sha256") or "").lower()
                == str(content_sha256 or "").lower()
            )
            and (
                validator_contract_sha256 is None
                or str(identity.get("validator_contract_sha256") or "").lower()
                == str(validator_contract_sha256 or "").lower()
            )
        ):
            matches.append(payload)
    if not matches:
        return None
    matches.sort(key=lambda item: (str(item.get("created_at") or ""), str(item.get("semantic_validation_id") or "")))
    return deepcopy(matches[-1])


def latest_execution_status(
    project_id: str,
    generation_id: str,
    *,
    content_sha256: str,
    validator_contract_sha256: str,
) -> dict[str, Any]:
    """Resolve status across receipts and retained intents for one exact draft."""
    receipt = latest_exact_receipt(
        project_id, generation_id,
        content_sha256=content_sha256,
        validator_contract_sha256=validator_contract_sha256,
    )
    intent = latest_intent_for_generation(
        project_id,
        generation_id,
        content_sha256=content_sha256,
        validator_contract_sha256=validator_contract_sha256,
    )
    receipt_time = str((receipt or {}).get("completed_at") or "")
    intent_time = str((intent or {}).get("failed_at") or (intent or {}).get("created_at") or "")
    if receipt is not None and (not intent_time or receipt_time >= intent_time):
        verdicts = receipt.get("verdicts") if isinstance(receipt.get("verdicts"), list) else []
        counts = {"PASS": 0, "FAIL": 0, "UNKNOWN": 0}
        for item in verdicts:
            verdict = str((item or {}).get("verdict") or "UNKNOWN").upper()
            counts[verdict if verdict in counts else "UNKNOWN"] += 1
        return {
            "status": "completed",
            "semantic_validation_id": str(receipt.get("semantic_validation_id") or ""),
            "completed_at": receipt_time,
            "verdict_counts": counts,
            "qualified_partial_result": bool((receipt.get("evidence_reconciliation") or {}).get("qualified_partial_result")),
        }
    return deepcopy(intent) if intent is not None else {"status": "not_started"}


def complete(
    project_id: str,
    semantic_validation_id: str,
    receipt: dict[str, Any],
) -> dict[str, Any]:
    sem_id = _safe_id(semantic_validation_id)
    path = intent_path(project_id, sem_id)
    intent = _read_json(path)
    if intent is None:
        raise CandidateSemanticValidationStoreError("Semantic validation execution intent is missing")
    payload = deepcopy(receipt)
    payload["schema_version"] = SEMANTIC_RECEIPT_SCHEMA_VERSION
    payload["service"] = SEMANTIC_STORE_MARKER
    payload["semantic_validation_id"] = sem_id
    payload["completed_at"] = _utc_iso()
    payload["receipt_sha256"] = _sha256(payload)
    _write_json_atomic(receipt_path(project_id, sem_id), payload)
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    return payload


def latest_exact_receipt(
    project_id: str,
    generation_id: str,
    *,
    content_sha256: str,
    validator_contract_sha256: str,
) -> dict[str, Any] | None:
    root = _root(project_id) / "semantic_validation_receipts"
    if not root.exists():
        return None
    matches: list[dict[str, Any]] = []
    for path in sorted(root.glob("semval_*.json")):
        payload = _read_json(path)
        if not isinstance(payload, dict):
            continue
        if (
            str(payload.get("generation_id") or "") == str(generation_id or "")
            and str(payload.get("content_sha256") or "").lower() == str(content_sha256 or "").lower()
            and str(payload.get("validator_contract_sha256") or "").lower()
            == str(validator_contract_sha256 or "").lower()
        ):
            expected = str(payload.get("receipt_sha256") or "").strip().lower()
            comparable = deepcopy(payload)
            comparable.pop("receipt_sha256", None)
            if expected != _sha256(comparable):
                raise CandidateSemanticValidationStoreError("Semantic validation receipt SHA-256 mismatch")
            matches.append(payload)
    if not matches:
        return None
    matches.sort(key=lambda item: (str(item.get("completed_at") or ""), str(item.get("semantic_validation_id") or "")))
    return deepcopy(matches[-1])


def exact_verdict_map(
    project_id: str,
    generation_id: str,
    *,
    content_sha256: str,
    validator_contract_sha256: str,
) -> dict[str, dict[str, Any]]:
    root = _root(project_id) / "semantic_validation_receipts"
    if not root.exists():
        return {}

    matches: list[dict[str, Any]] = []
    for path in sorted(root.glob("semval_*.json")):
        payload = _read_json(path)
        if not isinstance(payload, dict):
            continue
        if (
            str(payload.get("generation_id") or "") == str(generation_id or "")
            and str(payload.get("content_sha256") or "").lower()
            == str(content_sha256 or "").lower()
            and str(payload.get("validator_contract_sha256") or "").lower()
            == str(validator_contract_sha256 or "").lower()
        ):
            expected = str(payload.get("receipt_sha256") or "").strip().lower()
            comparable = deepcopy(payload)
            comparable.pop("receipt_sha256", None)
            if expected != _sha256(comparable):
                raise CandidateSemanticValidationStoreError(
                    "Semantic validation receipt SHA-256 mismatch"
                )
            matches.append(payload)

    matches.sort(
        key=lambda item: (
            str(item.get("completed_at") or ""),
            str(item.get("semantic_validation_id") or ""),
        )
    )
    result: dict[str, dict[str, Any]] = {}
    for receipt in matches:
        verdicts = receipt.get("verdicts")
        verdicts = verdicts if isinstance(verdicts, list) else []
        for item in verdicts:
            if not isinstance(item, dict):
                continue
            rule_id = str(item.get("rule_id") or "")
            if not rule_id:
                continue
            enriched = deepcopy(item)
            enriched["semantic_validation_id"] = str(
                receipt.get("semantic_validation_id") or ""
            )
            enriched["provider_id"] = str(receipt.get("provider_id") or "")
            enriched["model_id"] = str(receipt.get("model_id") or "")
            enriched["receipt_sha256"] = str(receipt.get("receipt_sha256") or "")
            result[rule_id] = enriched
    return result
