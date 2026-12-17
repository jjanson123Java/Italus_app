"""
Primary 36B Approved Continuity integration.

This service connects the verified Primary 36A continuity core to the current
author-review, provenance-classification, generation-request, and Chapter Plan
contracts.

The browser/operator may explicitly confirm only planned event/reveal references.
Project, generation, book/chapter position, accepted prose, lineage, hashes, and
continuity storage remain backend-owned.

Primary 36B remains the Approved Continuity authority. Primary 37B adds a
post-commit Author Voice ingestion hook through this orchestration boundary.
Author Voice persistence is subordinate to the already-durable continuity commit;
a Voice-store failure is surfaced as retry-safe status and never rolls continuity back.
Primary 38 adds a post-commit authorship-ledger refresh through this same
orchestration boundary. Ledger failure is retry-safe and never rolls continuity
back. Provider calls, Gate 38A migration, and production cutover remain out of scope.
"""

from __future__ import annotations

from copy import deepcopy
import re
from typing import Any

from app.projects import project_loader
from app.services import (
    approved_continuity_service,
    author_review_service,
    author_voice_store_service,
    authorship_classification_service,
    authorship_ledger_service,
    candidate_validation_contract_service,
    chapter_continuity_impact_service,
    chapter_knowledge_pack_service,
    chapter_plan_service,
    provider_generation_receipt_service,
)


APPROVED_CONTINUITY_INTEGRATION_SERVICE_MARKER = (
    "primary36b-approved-continuity-integration-v1"
)
SUPPORTED_ESTABLISHMENT_TYPES = frozenset(
    {"event_established", "reveal_established"}
)


def _assess_recommit_impact(
    *,
    prior_commit: dict[str, Any],
    new_commit: dict[str, Any],
    downstream_plan: dict[str, Any],
    downstream_draft: dict[str, Any] | None,
) -> dict[str, Any]:
    return chapter_continuity_impact_service.assess_downstream_impact(
        prior_commit=prior_commit,
        new_commit=new_commit,
        downstream_plan=downstream_plan,
        downstream_draft=downstream_draft,
    )


def _latest_downstream_draft(
    project_id: str,
    *,
    book_number: int,
    chapter_number: int,
) -> dict[str, Any] | None:
    """Return bounded draft state without mutating receipts or invoking validation."""

    try:
        root = (
            project_loader.project_dir(project_id)
            / "usage"
            / "provider_generation_receipts"
        )
        if not root.is_dir():
            return None
        continuity = approved_continuity_service.read_approved_continuity_document(
            project_id
        ).get("document") or {}
        accepted_generation_ids = {
            str(item.get("generation_id") or "")
            for item in continuity.get("commits") or []
            if isinstance(item, dict)
        }
        matches: list[dict[str, Any]] = []
        for path in root.glob("gen_*.json"):
            receipt = provider_generation_receipt_service.get_receipt(
                project_id, path.stem
            )
            if not isinstance(receipt, dict):
                continue
            if (
                int(receipt.get("book_number") or 0) == int(book_number)
                and int(receipt.get("chapter_number") or 0) == int(chapter_number)
            ):
                matches.append(receipt)
        if not matches:
            return None
        matches.sort(
            key=lambda item: str(
                item.get("completed_at")
                or item.get("received_at")
                or item.get("created_at")
                or ""
            )
        )
        latest = matches[-1]
        generation_id = str(latest.get("generation_id") or "")
        return {
            "generation_id": generation_id,
            "accepted": generation_id in accepted_generation_ids,
            "content_sha256": str(latest.get("output_text_sha256") or ""),
        }
    except Exception as exc:
        # Fail closed: an unreadable draft inventory cannot authorize an
        # automatic downstream refresh.
        return {"lookup_unavailable": True, "error": type(exc).__name__}


def _refresh_compatible_downstream_knowledge(
    project_id: str,
    *,
    prior_commit: dict[str, Any],
    new_commit: dict[str, Any],
    start_book: int,
    start_chapter: int,
    book_count: int,
    chapters_per_book: int,
) -> dict[str, Any]:
    """Refresh a compatible planned cascade without re-saving author plans."""

    refreshed: list[dict[str, Any]] = []
    book, chapter = int(start_book), int(start_chapter)
    while book <= int(book_count):
        if chapter > int(chapters_per_book):
            book += 1
            chapter = 1
            continue
        if book > int(book_count):
            break
        try:
            downstream_plan = chapter_plan_service.get_chapter(
                project_id,
                book_number=book,
                chapter_number=chapter,
            )["chapter"]
        except Exception as exc:
            return {
                "status": "error",
                "message": "Italus could not read a downstream Chapter Plan after recommit.",
                "details": {"error": str(exc)},
                "book_number": book,
                "chapter_number": chapter,
                "continuity_remains_committed": True,
                "retry_is_safe": True,
                "calls_provider": False,
            }
        if str(downstream_plan.get("status") or "") != chapter_plan_service.CHAPTER_STATUS_COMPLETE:
            break
        impact = _assess_recommit_impact(
            prior_commit=prior_commit,
            new_commit=new_commit,
            downstream_plan=downstream_plan,
            downstream_draft=_latest_downstream_draft(
                project_id,
                book_number=book,
                chapter_number=chapter,
            ),
        )
        if impact.get("automatic_refresh_allowed") is not True:
            return {
                "status": "review_required",
                "stopped_at": {"book_number": book, "chapter_number": chapter},
                "impact": deepcopy(impact),
                "refreshed_chapters": refreshed,
                "continuity_remains_committed": True,
                "calls_provider": False,
            }
        try:
            compiled = chapter_knowledge_pack_service.compile_chapter_knowledge_pack(
                project_id,
                book_number=book,
                chapter_number=chapter,
                compatible_continuity_refresh=True,
            )
        except Exception as exc:
            return {
                "status": "error",
                "message": (
                    "Approved Continuity was recommitted, but Italus could not refresh "
                    "compatible downstream Chapter Knowledge. Retry is safe."
                ),
                "details": {"error": str(exc)},
                "book_number": book,
                "chapter_number": chapter,
                "continuity_remains_committed": True,
                "retry_is_safe": True,
                "calls_provider": False,
            }
        refreshed.append({
            "book_number": book,
            "chapter_number": chapter,
            "knowledge": deepcopy(compiled),
        })
        chapter += 1
    return {
        "status": "compiled" if refreshed else "not_required",
        "reason": "compatible_downstream_refresh" if refreshed else "no_planned_downstream_chapter",
        "refreshed_chapters": refreshed,
        "calls_provider": False,
    }
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class ApprovedContinuityIntegrationError(RuntimeError):
    """Raised when Primary 36B cannot safely expose or execute a continuity commit."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.code = str(code)
        self.message = str(message)
        self.details = deepcopy(details or {})

    def to_detail(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "details": deepcopy(self.details),
        }


def get_approved_continuity_integration_contract() -> dict[str, Any]:
    """Return the bounded Primary 36B integration contract."""

    return {
        "status": "ok",
        "service": APPROVED_CONTINUITY_INTEGRATION_SERVICE_MARKER,
        "core_service": approved_continuity_service.APPROVED_CONTINUITY_SERVICE_MARKER,
        "schema_version": approved_continuity_service.APPROVED_CONTINUITY_SCHEMA_VERSION,
        "commit_input": {
            "backend_owned": [
                "project_id",
                "generation_id",
                "book_number",
                "chapter_number",
                "accepted_content",
                "accepted_content_sha256",
                "accepted_version_id",
                "author_accept_event_id",
                "classification_evidence",
            ],
            "author_confirmed": {
                "established": {
                    "allowed_types": sorted(SUPPORTED_ESTABLISHMENT_TYPES),
                    "target_ref_must_be_planned": True,
                }
            },
        },
        "preconditions": [
            "terminal AUTHOR_ACCEPT",
            "Primary 35 classification is classified",
            "immutable provider receipt and validator-contract snapshot lineage are proven",
            "current Chapter Plan is valid, fresh, and generation-ready",
        ],
        "authority": {
            "writes_approved_continuity": True,
            "mutates_canon": False,
            "mutates_model_origin": False,
            "mutates_provider_receipt": False,
            "mutates_provider_binding": False,
            "mutates_usage_or_pricing": False,
            "updates_author_voice": True,
            "author_voice_update_policy": {
                "primary37b": True,
                "only_after_approved_continuity_commit": True,
                "primary37a_gate_required": True,
                "voice_failure_rolls_back_continuity": False,
                "retry_method": "retry_generation_author_voice_ingestion",
            },
            "writes_authorship_ledger": True,
            "authorship_ledger_update_policy": {
                "primary38": True,
                "only_after_approved_continuity_commit": True,
                "ledger_failure_rolls_back_continuity": False,
                "retry_method": "authorship_ledger_service.build_authorship_ledger",
            },
            "calls_provider": False,
        },
    }


def get_generation_approved_continuity_status(
    project_id: str,
    generation_id: str,
) -> dict[str, Any]:
    """Return the read-only Primary 36B status for one generation."""

    core_status = approved_continuity_service.get_approved_continuity_status(
        project_id,
        generation_id,
    )
    if core_status.get("generation_reopened") is True:
        try:
            prepared_recommit = _prepare_commit_context(project_id, generation_id)
        except ApprovedContinuityIntegrationError:
            return {
                "status": "reopened",
                "service": APPROVED_CONTINUITY_INTEGRATION_SERVICE_MARKER,
                "project_id": project_id,
                "generation_id": generation_id,
                "commit_ready": False,
                "idempotent_replay_available": True,
                "approved_continuity": deepcopy(core_status),
                "reopening": deepcopy(core_status.get("generation_reopening") or {}),
                "allowed_establishments": {
                    "event_established": [],
                    "reveal_established": [],
                },
                "blockers": [],
            }
        return {
            "status": "ready",
            "service": APPROVED_CONTINUITY_INTEGRATION_SERVICE_MARKER,
            "project_id": project_id,
            "generation_id": generation_id,
            "commit_ready": True,
            "idempotent_replay_available": False,
            "book_number": prepared_recommit["book_number"],
            "chapter_number": prepared_recommit["chapter_number"],
            "accepted_version_id": prepared_recommit["accepted_version_id"],
            "accepted_content_sha256": prepared_recommit["accepted_content_sha256"],
            "request_content_sha256": prepared_recommit["request_content_sha256"],
            "validator_contract_sha256": prepared_recommit["validator_contract_sha256"],
            "validator_contract_resolution_mode": prepared_recommit["validator_contract_resolution_mode"],
            "chapter_plan_revision": prepared_recommit["chapter_plan_revision"],
            "chapter_plan_sha256": prepared_recommit["chapter_plan_sha256"],
            "approved_continuity": deepcopy(core_status),
            "reopening": deepcopy(core_status.get("generation_reopening") or {}),
            "allowed_establishments": deepcopy(prepared_recommit["allowed_establishments"]),
            "blockers": [],
        }
    if core_status.get("generation_committed") is True:
        return {
            "status": "committed",
            "service": APPROVED_CONTINUITY_INTEGRATION_SERVICE_MARKER,
            "project_id": project_id,
            "generation_id": generation_id,
            "commit_ready": True,
            "idempotent_replay_available": True,
            "approved_continuity": deepcopy(core_status),
            "allowed_establishments": {
                "event_established": [],
                "reveal_established": [],
            },
            "blockers": [],
        }

    try:
        prepared = _prepare_commit_context(project_id, generation_id)
    except ApprovedContinuityIntegrationError as exc:
        return {
            "status": "blocked",
            "service": APPROVED_CONTINUITY_INTEGRATION_SERVICE_MARKER,
            "project_id": project_id,
            "generation_id": generation_id,
            "commit_ready": False,
            "idempotent_replay_available": False,
            "approved_continuity": deepcopy(core_status),
            "allowed_establishments": {
                "event_established": [],
                "reveal_established": [],
            },
            "blockers": [exc.to_detail()],
        }

    return {
        "status": "ready",
        "service": APPROVED_CONTINUITY_INTEGRATION_SERVICE_MARKER,
        "project_id": project_id,
        "generation_id": generation_id,
        "commit_ready": True,
        "idempotent_replay_available": False,
        "book_number": prepared["book_number"],
        "chapter_number": prepared["chapter_number"],
        "accepted_version_id": prepared["accepted_version_id"],
        "accepted_content_sha256": prepared["accepted_content_sha256"],
        "request_content_sha256": prepared["request_content_sha256"],
        "validator_contract_sha256": prepared["validator_contract_sha256"],
        "validator_contract_resolution_mode": prepared[
            "validator_contract_resolution_mode"
        ],
        "chapter_plan_revision": prepared["chapter_plan_revision"],
        "chapter_plan_sha256": prepared["chapter_plan_sha256"],
        "approved_continuity": deepcopy(core_status),
        "allowed_establishments": deepcopy(prepared["allowed_establishments"]),
        "blockers": [],
    }


def commit_generation_approved_continuity(
    project_id: str,
    generation_id: str,
    *,
    established: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Commit accepted prose using only backend-derived scope and validated refs."""

    prepared = _prepare_commit_context(project_id, generation_id)
    continuity_before = approved_continuity_service.read_approved_continuity_document(
        project_id
    )
    prior_document = continuity_before.get("document") or {}
    open_reopening = next(
        (
            item
            for item in prior_document.get("reopenings") or []
            if str(item.get("status") or "") == "open"
            and int(item.get("book_number") or 0) == int(prepared["book_number"])
            and int(item.get("chapter_number") or 0) == int(prepared["chapter_number"])
        ),
        None,
    )
    was_open_recommit = open_reopening is not None
    prior_commit: dict[str, Any] = {}
    if open_reopening is not None:
        prior_commit_id = str(open_reopening.get("superseded_commit_id") or "")
        prior_commit = deepcopy(next(
            (
                item
                for item in (
                    list(prior_document.get("superseded_commits") or [])
                    + list(prior_document.get("commits") or [])
                )
                if str(item.get("commit_id") or "") == prior_commit_id
            ),
            {},
        ))
        if prior_commit:
            prior_commit["supersession_mode"] = str(open_reopening.get("mode") or "")
            prior_commit["document_content_hash"] = str(
                open_reopening.get("prior_document_content_hash") or ""
            )
    normalized_established = _validate_requested_establishments(
        established or [],
        allowed=prepared["allowed_establishments"],
        book_number=prepared["book_number"],
        chapter_number=prepared["chapter_number"],
    )

    result = approved_continuity_service.commit_approved_continuity(
        project_id,
        generation_id,
        book_number=prepared["book_number"],
        chapter_number=prepared["chapter_number"],
        established=normalized_established,
    )
    author_voice_ingestion = _ingest_author_voice_after_continuity(
        project_id,
        generation_id,
    )
    authorship_ledger_refresh = _refresh_authorship_ledger_after_continuity(
        project_id,
    )
    next_chapter_knowledge_refresh: dict[str, Any] = {
        "status": "not_required",
        "reason": "not_a_recommit",
        "calls_provider": False,
    }
    if was_open_recommit:
        next_book = int(prepared["book_number"])
        next_chapter = int(prepared["chapter_number"]) + 1
        try:
            manifest = project_loader.load_manifest(project_id)
            if next_chapter > int(manifest.chapters_per_book):
                next_book += 1
                next_chapter = 1
            if next_book > int(manifest.book_count):
                next_chapter_knowledge_refresh = {
                    "status": "not_required",
                    "reason": "series_complete",
                    "calls_provider": False,
                }
            else:
                new_commit = deepcopy(result.get("commit") or {})
                new_commit["document_content_hash"] = str(
                    (result.get("document") or {}).get("content_hash") or ""
                )
                next_chapter_knowledge_refresh = _refresh_compatible_downstream_knowledge(
                    project_id,
                    prior_commit=prior_commit,
                    new_commit=new_commit,
                    start_book=next_book,
                    start_chapter=next_chapter,
                    book_count=int(manifest.book_count),
                    chapters_per_book=int(manifest.chapters_per_book),
                )
                next_chapter_knowledge_refresh["trigger"] = (
                    "approved_continuity_recommit"
                )
        except Exception as exc:
            next_chapter_knowledge_refresh = {
                "status": "error",
                "code": type(exc).__name__,
                "message": (
                    "Approved Continuity was recommitted, but Italus could not "
                    "refresh the next planned chapter's Knowledge Pack. Retry "
                    "Update Knowledge for that chapter; the continuity commit "
                    "remains safely recorded."
                ),
                "details": {"error": str(exc)},
                "book_number": next_book,
                "chapter_number": next_chapter,
                "continuity_remains_committed": True,
                "retry_is_safe": True,
                "calls_provider": False,
            }
    return {
        **deepcopy(result),
        "integration_service": APPROVED_CONTINUITY_INTEGRATION_SERVICE_MARKER,
        "request_content_sha256": prepared["request_content_sha256"],
        "validator_contract_sha256": prepared["validator_contract_sha256"],
        "validator_contract_resolution_mode": prepared[
            "validator_contract_resolution_mode"
        ],
        "chapter_plan_revision": prepared["chapter_plan_revision"],
        "chapter_plan_sha256": prepared["chapter_plan_sha256"],
        "establishment_count": len(normalized_established),
        "author_voice_ingestion": author_voice_ingestion,
        "authorship_ledger_refresh": authorship_ledger_refresh,
        "next_chapter_knowledge_refresh": next_chapter_knowledge_refresh,
    }


def reopen_latest_generation_approved_continuity(
    project_id: str,
    generation_id: str,
    *,
    reopen_id: str,
    reason: str,
    mode: str,
) -> dict[str, Any]:
    """Reopen only the latest active continuity commit for a correction cycle."""

    project = str(project_id or "").strip()
    generation = str(generation_id or "").strip()
    reopening_identity = str(reopen_id or "").strip()
    if not project or not generation or not reopening_identity:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_REOPEN_IDENTITY_REQUIRED",
            "project_id, generation_id, and reopen_id are required.",
        )

    try:
        state = approved_continuity_service.read_approved_continuity_document(project)[
            "document"
        ]
    except approved_continuity_service.ApprovedContinuityError as exc:
        raise ApprovedContinuityIntegrationError(
            exc.code, exc.message, details=exc.details
        ) from exc

    prior_reopening = next(
        (
            item
            for item in state.get("reopenings", [])
            if str(item.get("reopen_id") or "") == reopening_identity
        ),
        None,
    )
    if prior_reopening is None:
        commits = state.get("commits") or []
        latest = (
            max(
                commits,
                key=lambda item: (
                    int(item.get("book_number") or 0),
                    int(item.get("chapter_number") or 0),
                ),
            )
            if commits
            else None
        )
        if latest is None or str(latest.get("generation_id") or "") != generation:
            raise ApprovedContinuityIntegrationError(
                "APPROVED_CONTINUITY_REOPEN_LATEST_REQUIRED",
                "Only the latest active Approved Continuity chapter may be reopened.",
                details={
                    "latest_generation_id": str(
                        (latest or {}).get("generation_id") or ""
                    ),
                    "requested_generation_id": generation,
                },
            )

    try:
        author_review = author_review_service.record_author_review_reopen(
            project,
            generation,
            reopen_id=reopening_identity,
            reason=reason,
            mode=mode,
        )
        result = approved_continuity_service.reopen_latest_approved_continuity(
            project,
            generation,
            reopen_id=reopening_identity,
            reason=reason,
            mode=mode,
        )
    except approved_continuity_service.ApprovedContinuityError as exc:
        raise ApprovedContinuityIntegrationError(
            exc.code, exc.message, details=exc.details
        ) from exc
    except author_review_service.AuthorReviewError as exc:
        raise ApprovedContinuityIntegrationError(
            getattr(exc, "code", "APPROVED_CONTINUITY_REOPEN_REVIEW_FAILED"),
            str(exc),
            details=deepcopy(getattr(exc, "details", {}) or {}),
        ) from exc

    author_voice_sync: dict[str, Any]
    try:
        author_voice_sync = deepcopy(
            author_voice_store_service.sync_project_from_approved_continuity(project)
        )
    except Exception as exc:
        author_voice_sync = {
            "status": "error",
            "message": "Continuity reopened, but Author Voice synchronization must be retried.",
            "details": {"error": str(exc)},
            "continuity_remains_reopened": True,
        }
    authorship_ledger_refresh = _refresh_authorship_ledger_after_continuity(project)
    return {
        **deepcopy(result),
        "integration_service": APPROVED_CONTINUITY_INTEGRATION_SERVICE_MARKER,
        "author_review_reopen": deepcopy(author_review),
        "author_voice_sync": author_voice_sync,
        "authorship_ledger_refresh": authorship_ledger_refresh,
    }


def expand_generation_reopening_scope(
    project_id: str,
    generation_id: str,
    *,
    reopen_id: str,
    scope_change_id: str,
    reason: str,
    mode: str,
) -> dict[str, Any]:
    """Expand an open correction to Chapter Plan + text and preserve both ledgers."""

    project = str(project_id or "").strip()
    generation = str(generation_id or "").strip()
    reopen = str(reopen_id or "").strip()
    change = str(scope_change_id or "").strip()
    if not all((project, generation, reopen, change)):
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_SCOPE_IDENTITY_REQUIRED",
            "project_id, generation_id, reopen_id, and scope_change_id are required.",
        )
    state = approved_continuity_service.read_approved_continuity_document(project)["document"]
    reopening = next(
        (
            item for item in state.get("reopenings", [])
            if str(item.get("reopen_id") or "") == reopen
            and str(item.get("generation_id") or "") == generation
        ),
        None,
    )
    if reopening is None or str(reopening.get("status") or "") != "open":
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_SCOPE_OPEN_REQUIRED",
            "The matching correction cycle is not open.",
        )
    try:
        author_review = author_review_service.record_author_review_reopen_scope_change(
            project,
            generation,
            reopen_id=reopen,
            scope_change_id=change,
            reason=reason,
            mode=mode,
        )
        result = approved_continuity_service.expand_open_reopening_scope(
            project,
            generation,
            reopen_id=reopen,
            scope_change_id=change,
            reason=reason,
            mode=mode,
        )
    except approved_continuity_service.ApprovedContinuityError as exc:
        raise ApprovedContinuityIntegrationError(exc.code, exc.message, details=exc.details) from exc
    except author_review_service.AuthorReviewError as exc:
        raise ApprovedContinuityIntegrationError(
            getattr(exc, "code", "APPROVED_CONTINUITY_SCOPE_REVIEW_FAILED"),
            str(exc),
            details=deepcopy(getattr(exc, "details", {}) or {}),
        ) from exc
    return {
        **deepcopy(result),
        "integration_service": APPROVED_CONTINUITY_INTEGRATION_SERVICE_MARKER,
        "author_review_scope_change": deepcopy(author_review),
        "authorship_ledger_refresh": _refresh_authorship_ledger_after_continuity(project),
    }


def _ingest_author_voice_after_continuity(
    project_id: str,
    generation_id: str,
) -> dict[str, Any]:
    """Run Primary 37B only after Approved Continuity is already durable."""

    try:
        return author_voice_store_service.ingest_generation_for_author_voice(
            project_id,
            generation_id,
        )
    except author_voice_store_service.AuthorVoiceStoreError as exc:
        return {
            "status": "error",
            "service": author_voice_store_service.AUTHOR_VOICE_STORE_MARKER,
            "code": exc.code,
            "message": str(exc),
            "details": deepcopy(exc.details),
            "continuity_remains_committed": True,
            "author_voice_retry_is_idempotent": True,
            "retry_method": "retry_generation_author_voice_ingestion",
        }
    except Exception as exc:
        return {
            "status": "error",
            "service": author_voice_store_service.AUTHOR_VOICE_STORE_MARKER,
            "code": "AUTHOR_VOICE_INGESTION_UNEXPECTED",
            "message": "Approved Continuity committed, but Author Voice ingestion failed.",
            "details": {"error": str(exc)},
            "continuity_remains_committed": True,
            "author_voice_retry_is_idempotent": True,
            "retry_method": "retry_generation_author_voice_ingestion",
        }


def retry_generation_author_voice_ingestion(
    project_id: str,
    generation_id: str,
) -> dict[str, Any]:
    """Retry only the subordinate Author Voice write without replaying continuity."""

    continuity = approved_continuity_service.get_approved_continuity_status(
        project_id,
        generation_id,
    )
    if continuity.get("generation_committed") is not True:
        raise ApprovedContinuityIntegrationError(
            "AUTHOR_VOICE_RETRY_CONTINUITY_REQUIRED",
            "Author Voice retry requires an existing Approved Continuity commit.",
            details={
                "project_id": str(project_id or ""),
                "generation_id": str(generation_id or ""),
            },
        )
    return _ingest_author_voice_after_continuity(project_id, generation_id)


def _refresh_authorship_ledger_after_continuity(
    project_id: str,
) -> dict[str, Any]:
    """Refresh Primary 38 only after Approved Continuity is already durable."""

    try:
        return authorship_ledger_service.build_authorship_ledger(project_id)
    except authorship_ledger_service.AuthorshipLedgerError as exc:
        return {
            "status": "error",
            "service": authorship_ledger_service.AUTHORSHIP_LEDGER_SERVICE_MARKER,
            "code": exc.code,
            "message": str(exc),
            "details": deepcopy(exc.details),
            "continuity_remains_committed": True,
            "ledger_retry_is_idempotent": True,
            "retry_method": "authorship_ledger_service.build_authorship_ledger",
        }
    except Exception as exc:
        return {
            "status": "error",
            "service": authorship_ledger_service.AUTHORSHIP_LEDGER_SERVICE_MARKER,
            "code": "AUTHORSHIP_LEDGER_REFRESH_UNEXPECTED",
            "message": "Approved Continuity committed, but Primary 38 ledger refresh failed.",
            "details": {"error": str(exc)},
            "continuity_remains_committed": True,
            "ledger_retry_is_idempotent": True,
            "retry_method": "authorship_ledger_service.build_authorship_ledger",
        }


def _prepare_commit_context(
    project_id: str,
    generation_id: str,
) -> dict[str, Any]:
    project = str(project_id or "").strip()
    generation = str(generation_id or "").strip()
    if not project:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_PROJECT_REQUIRED",
            "project_id is required.",
        )
    if not generation:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_GENERATION_REQUIRED",
            "generation_id is required.",
        )

    try:
        review = author_review_service.get_author_review_status(project, generation)
    except Exception as exc:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_REVIEW_UNAVAILABLE",
            "Author-review evidence could not be loaded.",
            details={"error": str(exc)},
        ) from exc

    if str(review.get("review_state") or "") != "accepted_pending_approved_continuity":
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_AUTHOR_ACCEPT_REQUIRED",
            "Approved Continuity requires accepted_pending_approved_continuity review state.",
            details={"review_state": str(review.get("review_state") or "")},
        )
    terminal = review.get("terminal_event") or {}
    if str(terminal.get("operation") or "") != "AUTHOR_ACCEPT":
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_AUTHOR_ACCEPT_EVENT_REQUIRED",
            "Approved Continuity requires a terminal AUTHOR_ACCEPT event.",
        )

    validation = review.get("validation") or {}
    validator_context = validation.get("validator_context") or {}
    if str(validator_context.get("project_id") or "") != project:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_PROJECT_MISMATCH",
            "Validator context project_id does not match the requested project.",
        )
    if str(validator_context.get("generation_id") or "") != generation:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_GENERATION_MISMATCH",
            "Validator context generation_id does not match the requested generation.",
        )

    try:
        book_number = int(validator_context.get("book_number") or 0)
        chapter_number = int(validator_context.get("chapter_number") or 0)
    except (TypeError, ValueError) as exc:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_POSITION_INVALID",
            "Validator context contains an invalid book/chapter position.",
        ) from exc
    if book_number < 1 or chapter_number < 1:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_POSITION_INVALID",
            "Validator context contains an invalid book/chapter position.",
            details={
                "book_number": book_number,
                "chapter_number": chapter_number,
            },
        )

    accepted_version_id = str(review.get("current_version_id") or "").strip()
    accepted_content_sha256 = str(review.get("current_content_sha256") or "").strip().lower()
    if not accepted_version_id or _SHA256_RE.fullmatch(accepted_content_sha256) is None:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_ACCEPTED_IDENTITY_INVALID",
            "Accepted review version/hash identity is incomplete.",
        )

    try:
        classification = authorship_classification_service.classify_generation_segment(
            project,
            generation,
        )
    except Exception as exc:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_CLASSIFICATION_UNAVAILABLE",
            "Primary 35 classification evidence could not be loaded.",
            details={"error": str(exc)},
        ) from exc

    if str(classification.get("assessment_status") or "") != "classified":
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_CLASSIFICATION_REQUIRED",
            "Primary 35 classification must be complete before continuity commit.",
            details={
                "assessment_status": str(classification.get("assessment_status") or "")
            },
        )
    if str(classification.get("accepted_version_id") or "") != accepted_version_id:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_CLASSIFICATION_VERSION_MISMATCH",
            "Primary 35 accepted_version_id does not match author review.",
        )
    if (
        str(classification.get("accepted_content_sha256") or "").lower()
        != accepted_content_sha256
    ):
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_CLASSIFICATION_HASH_MISMATCH",
            "Primary 35 accepted-content hash does not match author review.",
        )

    receipt_request_sha256 = str(
        validator_context.get("request_content_sha256") or ""
    ).strip().lower()
    if _SHA256_RE.fullmatch(receipt_request_sha256) is None:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_REQUEST_IDENTITY_INVALID",
            "Immutable generation request SHA-256 is missing or invalid.",
        )

    try:
        receipt = provider_generation_receipt_service.get_receipt(project, generation)
    except provider_generation_receipt_service.ProviderGenerationReceiptError as exc:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_RECEIPT_INVALID",
            "The immutable provider receipt could not be verified.",
            details={"error": str(exc)},
        ) from exc
    if receipt is None:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_RECEIPT_MISSING",
            "The immutable provider receipt is missing.",
        )
    if (
        str(receipt.get("request_content_sha256") or "").strip().lower()
        != receipt_request_sha256
    ):
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_REQUEST_IDENTITY_MISMATCH",
            "Author-review evidence does not match the immutable provider request.",
        )

    try:
        validator_contract = (
            candidate_validation_contract_service
            .resolve_generation_validator_contract(
                project,
                generation,
                receipt=receipt,
            )
        )
    except candidate_validation_contract_service.CandidateValidationContractError as exc:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_VALIDATOR_CONTRACT_UNPROVEN",
            "The immutable validator contract for the accepted generation could not be proven.",
            details={"error": str(exc)},
        ) from exc

    validator_contract_sha256 = str(
        validator_contract.get("validator_contract_sha256") or ""
    ).strip().lower()
    review_contract_sha256 = str(
        validator_context.get("validator_contract_sha256") or ""
    ).strip().lower()
    if (
        _SHA256_RE.fullmatch(validator_contract_sha256) is None
        or validator_contract_sha256 != review_contract_sha256
        or validator_contract.get("historical_contract_proven") is not True
    ):
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_VALIDATOR_CONTRACT_MISMATCH",
            "Accepted validation is not bound to the proven immutable validator contract.",
            details={
                "review_validator_contract_sha256": review_contract_sha256,
                "receipt_validator_contract_sha256": validator_contract_sha256,
            },
        )
    if (
        str(validator_contract.get("project_id") or "") != project
        or str(validator_contract.get("generation_id") or "") != generation
        or int(validator_contract.get("book_number") or 0) != book_number
        or int(validator_contract.get("chapter_number") or 0) != chapter_number
    ):
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_VALIDATOR_SCOPE_MISMATCH",
            "The immutable validator contract does not match this project and chapter.",
        )
    validator_sidecar = validator_contract.get("validator_sidecar")
    if not isinstance(validator_sidecar, dict):
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_VALIDATOR_CONTRACT_INVALID",
            "The immutable validator contract has no validator sidecar.",
        )

    try:
        chapter_payload = chapter_plan_service.get_chapter(
            project,
            book_number=book_number,
            chapter_number=chapter_number,
        )
    except Exception as exc:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_CHAPTER_PLAN_UNAVAILABLE",
            "Current Chapter Plan evidence could not be loaded.",
            details={"error": str(exc)},
        ) from exc

    chapter = chapter_payload.get("chapter") or {}
    if (
        str(chapter.get("status") or "") != chapter_plan_service.CHAPTER_STATUS_COMPLETE
        or str(chapter.get("lifecycle_state") or "")
        != chapter_plan_service.CHAPTER_STATUS_COMPLETE
        or (chapter.get("validation") or {}).get("valid") is not True
        or (chapter.get("freshness") or {}).get("fresh") is not True
        or (chapter.get("generation_readiness") or {}).get("ready") is not True
    ):
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_CHAPTER_PLAN_NOT_CURRENT",
            "Current Chapter Plan is not complete, valid, fresh, and generation-ready.",
            details={
                "status": chapter.get("status"),
                "lifecycle_state": chapter.get("lifecycle_state"),
                "validation": deepcopy(chapter.get("validation") or {}),
                "freshness": deepcopy(chapter.get("freshness") or {}),
                "generation_readiness": deepcopy(
                    chapter.get("generation_readiness") or {}
                ),
            },
        )

    chapter_plan_sha256 = str(chapter.get("content_hash") or "").strip().lower()
    if _SHA256_RE.fullmatch(chapter_plan_sha256) is None:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_CHAPTER_PLAN_HASH_INVALID",
            "Current Chapter Plan content hash is missing or invalid.",
        )

    return {
        "project_id": project,
        "generation_id": generation,
        "book_number": book_number,
        "chapter_number": chapter_number,
        "accepted_version_id": accepted_version_id,
        "accepted_content_sha256": accepted_content_sha256,
        "request_content_sha256": receipt_request_sha256,
        "validator_contract_sha256": validator_contract_sha256,
        "validator_contract_resolution_mode": str(
            validator_contract.get("resolution_mode") or ""
        ),
        "historical_contract_proven": True,
        "chapter_plan_revision": int(chapter.get("revision") or 0),
        "chapter_plan_sha256": chapter_plan_sha256,
        "allowed_establishments": _allowed_establishments(validator_sidecar),
    }


def _allowed_establishments(
    validator_sidecar: dict[str, Any],
) -> dict[str, list[dict[str, Any]]]:
    required_event_ids: set[str] = set()
    chapter_execution_contract = (
        validator_sidecar.get("chapter_execution_contract") or {}
    )
    required_sequence = chapter_execution_contract.get("required_event_sequence") or []
    if isinstance(required_sequence, dict):
        required_sequence = [required_sequence]
    for requirement in required_sequence:
        if not isinstance(requirement, dict):
            continue
        event_ref = requirement.get("event_ref") or {}
        if not isinstance(event_ref, dict):
            continue
        record_id = str(event_ref.get("record_id") or "").strip()
        if record_id:
            required_event_ids.add(record_id)

    event_refs: dict[str, dict[str, Any]] = {}
    reveal_refs: dict[str, dict[str, Any]] = {}
    for placement in validator_sidecar.get("event_placements") or []:
        if not isinstance(placement, dict):
            continue
        event_ref = placement.get("event_ref") or {}
        if not isinstance(event_ref, dict):
            continue
        record_id = str(event_ref.get("record_id") or "").strip()
        if not record_id:
            continue
        event_refs[record_id] = {
            "target_ref": record_id,
            "label": str(event_ref.get("label") or ""),
            "required": record_id in required_event_ids,
        }
        if str(placement.get("chapter_role") or "").strip().lower() == "reveal":
            reveal_refs[record_id] = deepcopy(event_refs[record_id])
            reveal_refs[record_id]["required"] = False

    return {
        "event_established": [event_refs[key] for key in sorted(event_refs)],
        "reveal_established": [reveal_refs[key] for key in sorted(reveal_refs)],
    }


def _validate_requested_establishments(
    records: list[dict[str, Any]],
    *,
    allowed: dict[str, list[dict[str, Any]]],
    book_number: int,
    chapter_number: int,
) -> list[dict[str, Any]]:
    if not isinstance(records, list):
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_ESTABLISHED_INVALID",
            "established must be a list.",
        )

    allowed_ids = {
        kind: {
            str(item.get("target_ref") or "")
            for item in entries
            if isinstance(item, dict) and str(item.get("target_ref") or "")
        }
        for kind, entries in allowed.items()
    }
    normalized: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for index, item in enumerate(records):
        if not isinstance(item, dict):
            raise ApprovedContinuityIntegrationError(
                "APPROVED_CONTINUITY_ESTABLISHED_INVALID",
                f"established[{index}] must be an object.",
            )
        requirement_type = str(item.get("type") or "").strip()
        target_ref = str(item.get("target_ref") or "").strip()
        if requirement_type not in SUPPORTED_ESTABLISHMENT_TYPES or not target_ref:
            raise ApprovedContinuityIntegrationError(
                "APPROVED_CONTINUITY_ESTABLISHED_INVALID",
                f"established[{index}] has unsupported type or missing target_ref.",
            )
        if target_ref not in allowed_ids.get(requirement_type, set()):
            raise ApprovedContinuityIntegrationError(
                "APPROVED_CONTINUITY_ESTABLISHMENT_NOT_PLANNED",
                "Requested continuity establishment is not authorized by the current Chapter Plan.",
                details={
                    "index": index,
                    "type": requirement_type,
                    "target_ref": target_ref,
                },
            )
        key = (requirement_type, target_ref)
        if key in seen:
            continue
        seen.add(key)
        normalized.append(
            {
                "type": requirement_type,
                "target_ref": target_ref,
                "book_number": book_number,
                "chapter_number": chapter_number,
            }
        )

    missing_required = [
        {
            "type": requirement_type,
            "target_ref": str(item.get("target_ref") or ""),
            "label": str(item.get("label") or ""),
        }
        for requirement_type, entries in allowed.items()
        for item in entries
        if isinstance(item, dict)
        and item.get("required") is True
        and (requirement_type, str(item.get("target_ref") or "")) not in seen
    ]
    if missing_required:
        raise ApprovedContinuityIntegrationError(
            "APPROVED_CONTINUITY_REQUIRED_ESTABLISHMENT_MISSING",
            "A required event verified in the accepted prose must remain selected before Approved Continuity can be committed. Restore the selection, or reopen the chapter if the event should not be established.",
            details={"missing": missing_required},
        )

    normalized.sort(key=lambda item: (item["type"], item["target_ref"]))
    return normalized
