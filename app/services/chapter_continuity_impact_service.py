"""Classify how a recommitted chapter affects later Chapter Direction authority.

The classifier is deliberately conservative.  It never edits a Chapter Plan,
draft, or continuity record.  Structured contradictions block an automatic
refresh; prose-only changes require author review unless the effective upstream
authority is unchanged.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any


IMPACT_POLICY_VERSION = "chapter_continuity_impact_v1"


def assess_downstream_impact(
    *,
    prior_commit: dict[str, Any],
    new_commit: dict[str, Any],
    downstream_plan: dict[str, Any],
    downstream_draft: dict[str, Any] | None,
) -> dict[str, Any]:
    """Return a non-mutating compatibility decision for one downstream chapter."""

    prior = deepcopy(prior_commit) if isinstance(prior_commit, dict) else {}
    current = deepcopy(new_commit) if isinstance(new_commit, dict) else {}
    plan = deepcopy(downstream_plan) if isinstance(downstream_plan, dict) else {}
    draft = deepcopy(downstream_draft) if isinstance(downstream_draft, dict) else None

    prior_refs = _established_refs(prior)
    current_refs = _established_refs(current)
    removed_refs = sorted(prior_refs - current_refs)
    added_refs = sorted(current_refs - prior_refs)
    downstream_refs = _downstream_authority_refs(plan)
    affected_refs = sorted(set(removed_refs + added_refs) & downstream_refs)

    prior_prose = _clean(prior.get("accepted_content_sha256"))
    current_prose = _clean(current.get("accepted_content_sha256"))
    same_prose = bool(prior_prose and current_prose and prior_prose == current_prose)
    same_structured_authority = prior_refs == current_refs
    accepted_downstream = _downstream_is_accepted(plan, draft)
    draft_lookup_unavailable = bool(draft and draft.get("lookup_unavailable") is True)

    dependencies = _downstream_continuity_dependencies(plan)
    prior_identity = _explicit_continuity_identity(prior)
    current_identity = _explicit_continuity_identity(current)
    known_identities = {value for value in (prior_identity, current_identity) if value}
    dependency_is_unrelated = bool(
        dependencies
        and prior_identity
        and current_identity
        and any(dependency not in known_identities for dependency in dependencies)
    )

    if dependency_is_unrelated:
        status = "STALE"
        message = (
            "This chapter was prepared from a different continuity version. "
            "Review its Chapter Direction before updating Chapter Knowledge."
        )
    elif draft_lookup_unavailable:
        status = "REVIEW"
        message = (
            "Italus could not confirm whether this chapter already has a draft. "
            "Its plan and files were preserved for a safe retry."
        )
    elif removed_refs and set(removed_refs) & downstream_refs:
        status = "CONTRADICTION"
        message = (
            "The revised earlier chapter no longer establishes information this "
            "chapter depends on. Review the downstream plan before generation."
        )
    elif accepted_downstream and not (same_prose and same_structured_authority):
        status = "REVIEW"
        message = (
            "A later accepted chapter may be affected by this correction. Italus "
            "preserved it unchanged for author review."
        )
    elif draft is not None and not same_prose:
        status = "REVIEW"
        message = (
            "An existing draft was written before the earlier chapter correction. "
            "It remains preserved, but its Chapter Direction needs author review."
        )
    elif same_structured_authority and (
        same_prose or _clean(prior.get("supersession_mode")) == "text_correction"
    ):
        status = "COMPATIBLE"
        message = (
            "The recommit did not change the continuity authority used by this "
            "chapter. Chapter Knowledge can be refreshed automatically."
        )
    else:
        status = "REVIEW"
        message = (
            "The earlier chapter's accepted text changed. Italus preserved this "
            "chapter and requires a direction review before refreshing its knowledge."
        )

    automatic_refresh_allowed = status == "COMPATIBLE"
    card = None if automatic_refresh_allowed else {
        "card_type": "upstream_continuity_impact",
        "title": "Earlier Chapter Correction",
        "status": status,
        "message": message,
        "details": _author_facing_details(
            status=status,
            has_draft=draft is not None,
            accepted_downstream=accepted_downstream,
            removed_count=len(set(removed_refs) & downstream_refs),
            added_count=len(set(added_refs) & downstream_refs),
        ),
    }
    return {
        "status": status,
        "policy_version": IMPACT_POLICY_VERSION,
        "automatic_refresh_allowed": automatic_refresh_allowed,
        "preserve_downstream_plan": True,
        "preserve_downstream_draft": draft is not None,
        "removed_authority_refs": removed_refs,
        "added_authority_refs": added_refs,
        "affected_authority_refs": affected_refs,
        "author_message": message,
        "card": card,
    }


def _established_refs(commit: dict[str, Any]) -> set[str]:
    return {
        _clean(item.get("target_ref") or item.get("event_id") or item.get("reveal_id"))
        for item in commit.get("established") or []
        if isinstance(item, dict)
        and _clean(item.get("target_ref") or item.get("event_id") or item.get("reveal_id"))
    }


def _downstream_authority_refs(plan: dict[str, Any]) -> set[str]:
    refs: set[str] = set()

    def visit(value: Any, key: str = "") -> None:
        if isinstance(value, dict):
            for child_key, child in value.items():
                visit(child, str(child_key))
        elif isinstance(value, list):
            if key.endswith("_refs") or key in {"source_refs", "unresolved_refs", "dependencies"}:
                refs.update(_clean(item) for item in value if _clean(item))
            else:
                for child in value:
                    visit(child, key)

    visit(plan)
    return refs


def _downstream_continuity_dependencies(plan: dict[str, Any]) -> set[str]:
    direction = plan.get("chapter_direction") or {}
    location_flow = plan.get("location_flow") or {}
    return {
        dependency
        for dependency in (
            _clean(direction.get("source_continuity_sha256")) if isinstance(direction, dict) else "",
            _clean(location_flow.get("source_continuity_sha256")) if isinstance(location_flow, dict) else "",
        )
        if dependency
    }


def _explicit_continuity_identity(commit: dict[str, Any]) -> str:
    return _clean(
        commit.get("document_content_hash")
        or commit.get("approved_continuity_sha256")
        or commit.get("continuity_content_hash")
    )


def _downstream_is_accepted(plan: dict[str, Any], draft: dict[str, Any] | None) -> bool:
    if plan.get("accepted_continuity") is True or plan.get("continuity_locked") is True:
        return True
    return bool(draft and (draft.get("accepted") is True or draft.get("continuity_locked") is True))


def _author_facing_details(
    *,
    status: str,
    has_draft: bool,
    accepted_downstream: bool,
    removed_count: int,
    added_count: int,
) -> list[str]:
    details = [f"Impact classification: {status.title()}."]
    if removed_count:
        details.append(
            f"{removed_count} planned dependency no longer exists in the revised continuity."
        )
    if added_count:
        details.append(
            f"{added_count} newly established item affects this chapter's saved direction."
        )
    if has_draft:
        details.append("The existing draft remains preserved and unchanged.")
    if accepted_downstream:
        details.append("The later accepted chapter remains locked until the author reviews the impact.")
    return details


def _clean(value: Any) -> str:
    return str(value or "").strip()
