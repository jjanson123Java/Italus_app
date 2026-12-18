"""
Project-local Chapter Plan + Event Board planning state.

Patch 22 owns lightweight chapter planning at:

    data/projects/<project_id>/chapter_plan.json

It stores author planning intent only. It does not generate prose, write Approved
Continuity, mutate Author Canon, mutate Book Scope, mutate Book Plan, or call a
model/provider.

The default planning contract is deliberately small: selected Book Canon,
assigned events, and an optional Generation Kickoff. POV, objective,
restrictions, Story Controls, event placements, and advanced sequence are
optional.
"""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import os
import re
from pathlib import Path
import time
from typing import Any

from app.projects import project_loader
from app.projects.project_context import ProjectContext, build_project_context
from app.projects.project_manifest import utc_now_iso
from app.services import (
    book_plan_service,
    book_scope_service,
    canon_index_service,
    chapter_beat_service,
    chapter_direction_service,
    chapter_location_flow_service,
    pov_contract_service,
    story_eligibility_service,
    story_control_service,
)


CHAPTER_PLAN_SERVICE_MARKER = "project-chapter-plan-pov-contract-20260823"
CHAPTER_PLAN_SCHEMA_VERSION = "project_chapter_plan_v2_pov_contract"
CHAPTER_PLAN_LEGACY_SCHEMA_VERSIONS = frozenset({"project_chapter_plan_v1"})
CHAPTER_PLAN_FILENAME = "chapter_plan.json"

CHAPTER_STATUS_DRAFT = "draft"
CHAPTER_STATUS_COMPLETE = "complete"
CHAPTER_STATUS_OUTDATED = "outdated"
CHAPTER_STATUS_RECONCILIATION_REQUIRED = "reconciliation_required"

PLACEMENT_POSITIONS = frozenset(
    {
        "opening",
        "early",
        "middle",
        "late",
        "ending",
        "after_break",
        "flexible",
    }
)

EVENT_RELATIONSHIP_TYPES = frozenset(
    {
        "follows",
        "precedes",
        "same_anchor",
        "parallel_reaction",
        "alternate_perspective",
        "caused_by",
        "consequence_of",
        "occurs_during",
        "immediately_after",
        "discusses",
        "reaction_to",
        "hears_report_of",
        "remembers",
    }
)

CHAPTER_EVENT_ROLE_VALUES = frozenset(
    {
        "opening",
        "historical_anchor",
        "setup",
        "escalation",
        "reaction",
        "discussion",
        "investigation",
        "reveal",
        "consequence",
        "transition",
        "closing_beat",
    }
)

CHAPTER_DECORATOR_VALUES = frozenset(
    {
        "none",
        "classic_flourish",
        "botanical",
        "celestial",
        "ornamental_diamond",
    }
)

_KICKOFF_START_RE = re.compile(r"(?is)\b(?:start|begin|open)\b.{0,180}")
_AUTHORITY_TOKEN_RE = re.compile(r"[a-z0-9]+", flags=re.IGNORECASE)
_AUTHORITY_STOPWORDS = frozenset(
    {
        "after", "before", "chapter", "during", "event", "first", "immediately",
        "opening", "return", "scene", "start", "begin", "with", "from", "into",
        "then", "that", "this", "the", "and", "for", "mainline", "flashback",
    }
)


class ChapterPlanError(RuntimeError):
    """Base error for Chapter Plan operations."""


class ChapterPlanContractError(ChapterPlanError):
    """Raised when Chapter Plan input violates the persisted contract."""


class ChapterPlanStateConflictError(ChapterPlanError):
    """Raised when current planning dependencies make a mutation unsafe."""


def validate_planner_authority_integrity(
    event_placements: Any,
    generation_kickoff: Any,
) -> dict[str, Any]:
    """Validate genre-neutral agreement between structured plan authority and kickoff.

    Structured event placements own narrative order. Free-text kickoff may explain
    that order, but it may not assign a different event as the opening authority.
    """

    placements = event_placements if isinstance(event_placements, list) else []
    issues: list[dict[str, Any]] = []
    event_ids: set[str] = set()
    opening_ids: list[str] = []
    positioned_opening_ids: list[str] = []

    for index, item in enumerate(placements):
        if not isinstance(item, dict):
            continue
        event = item.get("event_ref") if isinstance(item.get("event_ref"), dict) else {}
        anchor = (
            item.get("anchor_event_ref")
            if isinstance(item.get("anchor_event_ref"), dict)
            else {}
        )
        event_id = str(event.get("record_id") or "").strip()
        anchor_id = str(anchor.get("record_id") or "").strip()
        relationship = str(item.get("relationship_to_anchor") or "").strip()
        position = str(item.get("position") or "").strip()
        role = str(item.get("chapter_role") or "").strip()
        if event_id:
            event_ids.add(event_id)
        if event_id and (position == "opening" or role == "opening"):
            opening_ids.append(event_id)
        if event_id and position == "opening":
            positioned_opening_ids.append(event_id)
        if relationship and not anchor_id:
            issues.append(
                {
                    "code": "event_relationship_anchor_missing",
                    "field": "event_placements",
                    "event_id": event_id,
                    "index": index,
                    "message": "An event relationship requires an explicit anchor event.",
                }
            )
        if anchor_id and not relationship:
            issues.append(
                {
                    "code": "event_anchor_relationship_missing",
                    "field": "event_placements",
                    "event_id": event_id,
                    "index": index,
                    "message": "An anchored event requires an explicit relationship to its anchor.",
                }
            )

    distinct_openings = list(dict.fromkeys(opening_ids))
    if len(distinct_openings) > 1:
        issues.append(
            {
                "code": "multiple_opening_events",
                "field": "event_placements",
                "event_ids": distinct_openings,
                "message": "Only one event may own the chapter opening authority.",
            }
        )

    for index, item in enumerate(placements):
        if not isinstance(item, dict):
            continue
        event = item.get("event_ref") if isinstance(item.get("event_ref"), dict) else {}
        anchor = (
            item.get("anchor_event_ref")
            if isinstance(item.get("anchor_event_ref"), dict)
            else {}
        )
        anchor_id = str(anchor.get("record_id") or "").strip()
        if anchor_id and anchor_id not in event_ids:
            issues.append(
                {
                    "code": "event_anchor_not_placed",
                    "field": "event_placements",
                    "event_id": str(event.get("record_id") or ""),
                    "anchor_event_id": anchor_id,
                    "index": index,
                    "message": "An anchor event must be present in the chapter event sequence.",
                }
            )

    kickoff = str(generation_kickoff or "").strip()
    distinct_positioned_openings = list(dict.fromkeys(positioned_opening_ids))
    authoritative_opening_id = (
        distinct_positioned_openings[0]
        if len(distinct_positioned_openings) == 1
        else distinct_openings[0]
        if len(distinct_openings) == 1
        else ""
    )
    if kickoff and authoritative_opening_id and len(placements) > 1:
        marker_map = _planner_event_marker_map(placements)
        opener_id = authoritative_opening_id
        opener_markers = marker_map.get(opener_id, set())
        for directive in _KICKOFF_START_RE.findall(kickoff):
            directive_markers = _planner_authority_markers(directive)
            opener_named = bool(opener_markers & directive_markers)
            conflicting_ids = [
                event_id
                for event_id, markers in marker_map.items()
                if event_id != opener_id and markers & directive_markers
            ]
            if conflicting_ids and not opener_named:
                issues.append(
                    {
                        "code": "kickoff_opening_conflict",
                        "field": "generation_kickoff",
                        "opening_event_id": opener_id,
                        "conflicting_event_ids": conflicting_ids,
                        "message": (
                            "Generation Kickoff assigns the start to an event that does "
                            "not own structured opening authority."
                        ),
                    }
                )
                break

    return {"valid": not issues, "issues": issues}


def assert_planner_authority_integrity(
    event_placements: Any,
    generation_kickoff: Any,
) -> None:
    result = validate_planner_authority_integrity(
        event_placements,
        generation_kickoff,
    )
    if result["valid"]:
        return
    details = "; ".join(
        f"{issue.get('code')}: {issue.get('message')}"
        for issue in result["issues"]
    )
    raise ChapterPlanContractError(
        "Chapter Plan authority is contradictory: " + details
    )


def _planner_event_marker_map(
    placements: list[Any],
) -> dict[str, set[str]]:
    raw: dict[str, set[str]] = {}
    counts: dict[str, int] = {}
    for item in placements:
        if not isinstance(item, dict):
            continue
        event = item.get("event_ref") if isinstance(item.get("event_ref"), dict) else {}
        event_id = str(event.get("record_id") or "").strip()
        if not event_id:
            continue
        markers = _planner_authority_markers(
            f"{event.get('label') or ''} {item.get('objective') or ''}"
        )
        raw[event_id] = markers
        for marker in markers:
            counts[marker] = counts.get(marker, 0) + 1
    return {
        event_id: {marker for marker in markers if counts.get(marker) == 1}
        for event_id, markers in raw.items()
    }


def _planner_authority_markers(value: Any) -> set[str]:
    markers = {
        token.casefold()
        for token in _AUTHORITY_TOKEN_RE.findall(str(value or ""))
        if (token.isdigit() and len(token) >= 3)
        or (len(token) >= 5 and token.casefold() not in _AUTHORITY_STOPWORDS)
    }
    return markers


def chapter_plan_path(project_id: str) -> Path:
    manifest = project_loader.load_manifest(project_id)
    return chapter_plan_path_for_context(build_project_context(manifest))


def chapter_plan_path_for_context(context: ProjectContext) -> Path:
    return context.project_dir / CHAPTER_PLAN_FILENAME


def get_chapter_plan_contract() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": CHAPTER_PLAN_SERVICE_MARKER,
        "schema_version": CHAPTER_PLAN_SCHEMA_VERSION,
        "document": {
            "filename": CHAPTER_PLAN_FILENAME,
            "storage_scope": "project_local",
            "chapter_status_values": [
                CHAPTER_STATUS_DRAFT,
                CHAPTER_STATUS_COMPLETE,
                CHAPTER_STATUS_OUTDATED,
                CHAPTER_STATUS_RECONCILIATION_REQUIRED,
            ],
        },
        "required_by_default": [
            "book_number",
            "chapter_number",
        ],
        "author_fields": {
            "chapter_title": "optional single-line presentation title up to 200 characters",
            "chapter_decorator": "optional presentation decorator; does not affect prose authority",
            "selected_canon_refs": "optional stable Book Canon references",
            "assigned_event_refs": "optional stable event references",
            "event_placements": "optional lightweight placement hints",
            "generation_kickoff": "optional small starting instruction",
            "pov": "stable character references authorized by the Advanced POV contract",
            "pov_type": "optional Advanced POV type",
            "pov_omniscient_style": "optional omniscient interior style; valid only for Third-Person Omniscient",
            "chapter_objective": "optional author text",
            "restrictions": "optional author text list",
            "story_control_refs": "optional Story Control IDs; registry is introduced in Patch 24",
            "advanced_sequence": "optional advanced author-authored sequence",
            "chapter_development": "additive vNext author-selected development metadata",
            "chapter_direction": "additive vNext positive chapter direction",
            "optional_beats": "optional author-reviewed beat drafts; disabled by default",
            "include_approved_beats": "default-off inclusion control for approved beats",
            "location_flow": "optional author-confirmed location use and ordered movement",
        },
        "placement_positions": sorted(PLACEMENT_POSITIONS),
        "event_relationship_types": sorted(EVENT_RELATIONSHIP_TYPES),
        "chapter_event_role_values": sorted(CHAPTER_EVENT_ROLE_VALUES),
        "pov_types": pov_contract_service.pov_type_options(),
        "pov_omniscient_styles": pov_contract_service.omniscient_style_options(),
        "dependencies": {
            "book_scope": "selected references must be in Canon for This Book",
            "book_plan": "revision/hash snapshotted; approval is a readiness gate",
            "approved_continuity": "revision reserved for later continuity integration",
        },
        "capabilities": {
            "persistent_chapter_plan": True,
            "event_board": True,
            "related_event_traversal": True,
            "story_controls": False,
            "prospective_book_scope_amendment": False,
            "chapter_knowledge_pack": False,
            "generation": False,
            "chapter_planning_vnext": chapter_direction_service.chapter_planning_vnext_state(),
        },
        "execution_locks": _execution_locks(),
        "chapter_planning_vnext": chapter_direction_service.chapter_planning_vnext_state(),
    }


def get_chapter_plan(project_id: str) -> dict[str, Any]:
    manifest = project_loader.load_manifest(project_id)
    context = build_project_context(manifest)
    return get_chapter_plan_for_context(context, manifest.to_dict())


def get_chapter_plan_for_context(
    context: ProjectContext,
    manifest: dict[str, Any],
) -> dict[str, Any]:
    path = chapter_plan_path_for_context(context)
    exists = path.exists()
    if exists:
        stored = project_loader.read_json(path)
        document = _normalize_existing_document(context, manifest, stored)
    else:
        document = _default_document(context, manifest)

    from app.services import approved_continuity_service
    continuity_document = approved_continuity_service.read_approved_continuity_document(
        context.project_id
    )["document"]

    decorated_books = []
    for book in document["books"]:
        decorated_chapters = [
            _decorate_chapter(
                context,
                manifest,
                book_number=int(book["book_number"]),
                chapter=chapter,
                exists=exists,
                continuity=continuity_document,
            )
            for chapter in book["chapters"]
        ]
        decorated_books.append(
            {
                "book_number": int(book["book_number"]),
                "chapters": decorated_chapters,
            }
        )

    return {
        "status": "ok",
        "service": CHAPTER_PLAN_SERVICE_MARKER,
        "schema_version": CHAPTER_PLAN_SCHEMA_VERSION,
        "project_id": context.project_id,
        "exists": exists,
        "project_relative_path": _relative(path, context.project_dir),
        "document": {
            **document,
            "books": decorated_books,
        },
        "execution_locks": _execution_locks(),
        "chapter_planning_vnext": chapter_direction_service.chapter_planning_vnext_state(),
    }


def get_chapter_plan_status(project_id: str) -> dict[str, Any]:
    result = get_chapter_plan(project_id)
    chapters = [
        chapter
        for book in result["document"]["books"]
        for chapter in book["chapters"]
    ]
    return {
        "status": "ok",
        "service": CHAPTER_PLAN_SERVICE_MARKER,
        "schema_version": CHAPTER_PLAN_SCHEMA_VERSION,
        "project_id": project_id,
        "exists": result["exists"],
        "project_relative_path": result["project_relative_path"],
        "planned_chapter_count": len(chapters),
        "complete_chapter_count": sum(
            1
            for chapter in chapters
            if chapter.get("lifecycle_state") == CHAPTER_STATUS_COMPLETE
        ),
        "outdated_chapter_count": sum(
            1
            for chapter in chapters
            if chapter.get("lifecycle_state") == CHAPTER_STATUS_OUTDATED
        ),
        "reconciliation_required_count": sum(
            1
            for chapter in chapters
            if chapter.get("lifecycle_state")
            == CHAPTER_STATUS_RECONCILIATION_REQUIRED
        ),
        "generation_enabled": False,
        "execution_locks": _execution_locks(),
    }


def get_chapter(
    project_id: str,
    *,
    book_number: int,
    chapter_number: int,
) -> dict[str, Any]:
    """Return one decorated chapter without decorating every chapter in the project."""

    manifest_obj = project_loader.load_manifest(project_id)
    context = build_project_context(manifest_obj)
    return get_chapter_for_context(
        context,
        manifest_obj.to_dict(),
        book_number=book_number,
        chapter_number=chapter_number,
    )


def get_chapter_for_context(
    context: ProjectContext,
    manifest: dict[str, Any],
    *,
    book_number: int,
    chapter_number: int,
) -> dict[str, Any]:
    """Request-scoped single-chapter read used by Planner and Pack services.

    The older get_chapter() path called get_chapter_plan(), which decorated every
    chapter before returning one chapter. That multiplied Book Scope / Book Plan
    dependency checks by the whole project size. This path normalizes the stored
    document once and decorates only the requested chapter.
    """

    _validate_position(manifest, book_number, chapter_number)
    path = chapter_plan_path_for_context(context)
    exists = path.exists()
    if exists:
        stored = project_loader.read_json(path)
        document = _normalize_existing_document(context, manifest, stored)
    else:
        document = _default_document(context, manifest)

    book = _book_by_number(document["books"], book_number)
    chapter = _chapter_by_number(book["chapters"], chapter_number)
    if chapter is None:
        chapter = _empty_chapter(book_number, chapter_number)

    from app.services import approved_continuity_service
    continuity_document = approved_continuity_service.read_approved_continuity_document(
        context.project_id
    )["document"]

    decorated = _decorate_chapter(
        context,
        manifest,
        book_number=book_number,
        chapter=chapter,
        exists=exists,
        continuity=continuity_document,
    )
    return {
        "status": "ok",
        "service": CHAPTER_PLAN_SERVICE_MARKER,
        "schema_version": CHAPTER_PLAN_SCHEMA_VERSION,
        "project_id": context.project_id,
        "book_number": book_number,
        "chapter_number": chapter_number,
        "chapter": decorated,
        "execution_locks": _execution_locks(),
    }


def save_chapter_draft(
    project_id: str,
    *,
    book_number: int,
    chapter_number: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    manifest_obj = project_loader.load_manifest(project_id)
    context = build_project_context(manifest_obj)
    return save_chapter_draft_for_context(
        context,
        manifest_obj.to_dict(),
        book_number=book_number,
        chapter_number=chapter_number,
        payload=payload,
    )


def save_chapter_draft_for_context(
    context: ProjectContext,
    manifest: dict[str, Any],
    *,
    book_number: int,
    chapter_number: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ChapterPlanContractError("Chapter Plan payload must be an object.")

    _validate_position(manifest, book_number, chapter_number)
    # Import locally so the planning service can enforce the continuity boundary
    # without creating a module-import cycle through validation/author review.
    from app.services import approved_continuity_service

    continuity = approved_continuity_service.read_approved_continuity_document(
        context.project_id
    )["document"]
    continuity_sha256 = (
        str(continuity.get("content_hash") or "") if chapter_number > 1 else ""
    )
    upstream_correction = approved_continuity_service.get_upstream_correction_boundary(
        context.project_id,
        book_number=book_number,
        chapter_number=chapter_number,
    )
    if upstream_correction is not None:
        raise ChapterPlanStateConflictError(
            (
                f"Chapter {int(upstream_correction.get('chapter_number') or 0)} "
                "correction is still open. Finish and recommit that earlier "
                "chapter before changing this later Chapter Plan."
            )
        )
    active_commit = next(
        (
            item for item in continuity.get("commits", [])
            if int(item.get("book_number") or 0) == book_number
            and int(item.get("chapter_number") or 0) == chapter_number
        ),
        None,
    )
    open_reopening = next(
        (
            item for item in continuity.get("reopenings", [])
            if int(item.get("book_number") or 0) == book_number
            and int(item.get("chapter_number") or 0) == chapter_number
            and str(item.get("status") or "") == "open"
        ),
        None,
    )
    if active_commit is not None:
        raise ChapterPlanStateConflictError(
            "Approved Continuity locks this Chapter Plan. Reopen the latest chapter with Chapter Plan and text correction scope first."
        )
    if open_reopening is not None and str(open_reopening.get("mode") or "") != "planner_and_text_correction":
        raise ChapterPlanStateConflictError(
            "This correction cycle permits text changes only. Expand the correction scope before changing the Chapter Plan."
        )
    dependency = _dependency_snapshot(context, manifest, book_number, chapter_number)
    if dependency["book_scope_reconciliation_required"]:
        raise ChapterPlanStateConflictError(
            "Canon for This Book requires reconciliation before Chapter Plan changes."
        )

    allowed_ids = set(dependency["scope_selection_ids"])
    selected_canon_refs = _normalize_record_refs(
        context,
        payload.get("selected_canon_refs", []),
        field_name="selected_canon_refs",
        allowed_ids=allowed_ids,
        required_group=None,
    )
    assigned_event_refs = _normalize_record_refs(
        context,
        payload.get("assigned_event_refs", []),
        field_name="assigned_event_refs",
        allowed_ids=allowed_ids,
        required_group="events",
    )
    pov = _normalize_record_refs(
        context,
        payload.get("pov", []),
        field_name="pov",
        allowed_ids=allowed_ids,
        required_group="characters",
    )
    selected_ids = {
        str(ref.get("record_id") or "")
        for ref in selected_canon_refs
        if str(ref.get("record_id") or "")
    }
    unselected_pov_ids = [
        str(ref.get("record_id") or "")
        for ref in pov
        if str(ref.get("record_id") or "") not in selected_ids
    ]
    if unselected_pov_ids:
        raise ChapterPlanContractError(
            "POV characters must already be selected for this chapter: "
            + ", ".join(unselected_pov_ids)
        )
    try:
        pov_type, pov_omniscient_style = pov_contract_service.normalize_plan_settings(
            payload.get("pov_type"),
            payload.get("pov_omniscient_style"),
            pov,
        )
    except pov_contract_service.PovContractError as exc:
        raise ChapterPlanContractError(str(exc)) from exc

    event_placements = _normalize_event_placements(
        context,
        payload.get("event_placements", []),
        allowed_ids=allowed_ids,
        assigned_event_ids={
            item["record_id"] for item in assigned_event_refs
        },
    )
    assigned_event_ids = {ref["record_id"] for ref in assigned_event_refs}
    hidden_names = {
        str(ref.get("label") or "").strip().lower()
        for ref in selected_canon_refs
        if ref.get("record_type") == "character" and ref.get("hide_name_in_prose") is True
    }
    for ref in selected_canon_refs:
        if ref.get("hide_name_in_prose") is not True:
            continue
        overrides = ref.get("event_presentations") or {}
        if any(event_id not in assigned_event_ids for event_id in overrides):
            raise ChapterPlanContractError("Event presentation references an unassigned event.")
        for label in [ref.get("presentation_name") or "", *overrides.values()]:
            if str(label).casefold() in hidden_names:
                raise ChapterPlanContractError("Presentation label may not equal a hidden Canon name.")
    generation_kickoff = _clean_text(payload.get("generation_kickoff"))
    assert_planner_authority_integrity(event_placements, generation_kickoff)
    chapter_title = _normalize_chapter_title(payload.get("chapter_title"))
    chapter_decorator = _normalize_chapter_decorator(payload.get("chapter_decorator"))
    chapter_objective = _clean_text(payload.get("chapter_objective"))
    restrictions = _normalize_restriction_list(payload.get("restrictions", []))
    story_control_refs = _clean_string_list(
        payload.get("story_control_refs", []),
        "story_control_refs",
    )
    story_control_validation = story_control_service.validate_story_control_refs(
        context.project_id,
        book_number=book_number,
        chapter_number=chapter_number,
        control_ids=story_control_refs,
    )
    if not story_control_validation["valid"]:
        raise ChapterPlanStateConflictError(
            "Chapter Plan Story Controls are invalid: "
            + "; ".join(
                str(issue.get("message") or issue.get("code") or "")
                for issue in story_control_validation["issues"]
            )
        )
    advanced_sequence = _normalize_advanced_sequence(
        payload.get("advanced_sequence", [])
    )

    path = chapter_plan_path_for_context(context)
    if path.exists():
        document = _normalize_existing_document(
            context,
            manifest,
            project_loader.read_json(path),
        )
    else:
        document = _default_document(context, manifest)

    book = _book_by_number(document["books"], book_number)
    current = _chapter_by_number(book["chapters"], chapter_number)
    if current is None:
        current = _empty_chapter(book_number, chapter_number)
        book["chapters"].append(current)
        book["chapters"].sort(key=lambda item: int(item["chapter_number"]))

    chapter_development = _normalize_chapter_development(
        payload.get("chapter_development")
        if "chapter_development" in payload
        else current.get("chapter_development")
    )
    raw_direction = (
        payload.get("chapter_direction")
        if "chapter_direction" in payload
        else current.get("chapter_direction") or {}
    )
    current_direction = current.get("chapter_direction") or {}
    vnext_authority = {
        "source_plan_sha256": str(
            (raw_direction.get("source_plan_sha256") if isinstance(raw_direction, dict) else "")
            or (
                current_direction.get("source_plan_sha256")
                if isinstance(current_direction, dict)
                else ""
            )
            or current.get("content_hash")
            or ""
        ),
        # Approved Continuity identity is backend-owned. A browser may carry a
        # stale prior value while the author edits, so never accept it as the
        # authority for a newly saved direction.
        "source_continuity_sha256": continuity_sha256,
    }
    chapter_direction = _normalize_chapter_direction(
        raw_direction,
        authority=vnext_authority,
    )
    optional_beats = _normalize_optional_beats(
        payload.get("optional_beats")
        if "optional_beats" in payload
        else current.get("optional_beats") or [],
        authority=vnext_authority,
    )
    include_approved_beats_requested = (
        payload.get("include_approved_beats") is True
        if "include_approved_beats" in payload
        else current.get("include_approved_beats") is True
    )
    include_approved_beats = chapter_beat_service.effective_include_approved_beats(
        requested=include_approved_beats_requested,
        beats=optional_beats,
    )
    location_flow = _normalize_location_flow(
        payload.get("location_flow")
        if "location_flow" in payload
        else current.get("location_flow") or {},
        authority={
            "allowed_location_ids": [
                str(item.get("record_id") or "")
                for item in selected_canon_refs
                if str(item.get("record_type") or "") == "location"
            ],
            "allowed_participant_ids": [
                str(item.get("record_id") or "")
                for item in selected_canon_refs
                if str(item.get("record_type") or "") == "character"
            ],
            "source_plan_sha256": str(
                ((payload.get("location_flow") or {}).get("source_plan_sha256"))
                if isinstance(payload.get("location_flow"), dict)
                else ""
            ),
            "source_continuity_sha256": continuity_sha256,
        },
    )

    candidate = {
        **deepcopy(current),
        "book_number": book_number,
        "chapter_number": chapter_number,
        "book_scope_revision": dependency["book_scope_revision"],
        "book_scope_hash": dependency["book_scope_hash"],
        "book_plan_revision": dependency["book_plan_revision"],
        "book_plan_hash": dependency["book_plan_hash"],
        "continuity_revision": continuity_sha256 or dependency["continuity_revision"],
        "chapter_title": chapter_title,
        "chapter_decorator": chapter_decorator,
        "selected_canon_refs": selected_canon_refs,
        "assigned_event_refs": assigned_event_refs,
        "event_placements": event_placements,
        "generation_kickoff": generation_kickoff,
        "pov": pov,
        "pov_type": pov_type,
        "pov_omniscient_style": pov_omniscient_style,
        "chapter_objective": chapter_objective,
        "restrictions": restrictions,
        "story_control_refs": story_control_refs,
        "advanced_sequence": advanced_sequence,
        "chapter_development": chapter_development,
        "chapter_direction": chapter_direction,
        "optional_beats": optional_beats,
        "include_approved_beats": include_approved_beats,
        "location_flow": location_flow,
        "chapter_planning_vnext_schema": "chapter_plan_vnext_v1",
        "chapter_planning_vnext_policy": chapter_direction_service.DIRECTION_POLICY_VERSION,
    }
    candidate_hash = _content_hash(candidate)
    if _has_vnext_content(candidate):
        chapter_direction["source_plan_sha256"] = candidate_hash
        beat_authority = {
            "source_plan_sha256": candidate_hash,
            "source_continuity_sha256": str(
                chapter_direction.get("source_continuity_sha256") or ""
            ),
        }
        for beat in optional_beats:
            beat["source_plan_sha256"] = candidate_hash
            beat["dependency_hash"] = chapter_beat_service.beat_dependency_hash(
                beat=beat,
                authority=beat_authority,
            )
        if location_flow:
            location_flow["source_plan_sha256"] = candidate_hash
            location_flow["source_continuity_sha256"] = continuity_sha256
    revision = int(current.get("revision") or 0)
    if candidate_hash != str(current.get("content_hash") or ""):
        revision += 1

    now = utc_now_iso()
    current.update(
        {
            **candidate,
            "status": CHAPTER_STATUS_COMPLETE
            if _has_planning_content(candidate)
            else CHAPTER_STATUS_DRAFT,
            "revision": revision,
            "content_hash": candidate_hash,
            "created_at": str(current.get("created_at") or now),
            "updated_at": now,
        }
    )
    document["updated_at"] = now
    if not document.get("created_at"):
        document["created_at"] = now

    _write_json_atomic(path, _stored_document(document))
    return {
        "status": "saved",
        "service": CHAPTER_PLAN_SERVICE_MARKER,
        "schema_version": CHAPTER_PLAN_SCHEMA_VERSION,
        "project_id": context.project_id,
        "book_number": book_number,
        "chapter_number": chapter_number,
        "chapter_plan": get_chapter_plan_for_context(context, manifest),
        "execution_locks": _execution_locks(),
    }


def get_event_candidates(
    project_id: str,
    *,
    book_number: int,
    chapter_number: int,
    anchor_event_id: str = "",
    query: str = "",
) -> dict[str, Any]:
    manifest_obj = project_loader.load_manifest(project_id)
    manifest = manifest_obj.to_dict()
    context = build_project_context(manifest_obj)
    _validate_position(manifest, book_number, chapter_number)

    index_status = canon_index_service.ensure_current_index(project_id)
    eligibility_rows = canon_index_service.list_records_current(
        project_id,
        limit=10000,
    )["results"]
    eligibility_context = story_eligibility_service.prepare_story_eligibility_context(
        context,
        index_status=index_status,
        indexed_records=eligibility_rows,
    )

    scope = book_scope_service.get_book_scope_for_context(
        context,
        manifest,
        index_status=index_status,
        eligibility_context=eligibility_context,
    )
    scope_book = _book_by_number(scope["document"]["books"], book_number)
    selected_ids = {
        str(item.get("record_id") or "")
        for item in scope_book.get("selections") or []
        if str(item.get("record_id") or "")
    }

    # Event-board loading only needs this chapter's persisted assignment refs.
    # Avoid decorating every chapter in the manuscript, which would repeat
    # dependency/index checks hundreds of times.
    plan_path = chapter_plan_path_for_context(context)
    if plan_path.exists():
        plan_document = _normalize_existing_document(
            context, manifest, project_loader.read_json(plan_path)
        )
    else:
        plan_document = _default_document(context, manifest)
    book = _book_by_number(plan_document["books"], book_number)
    chapter = _chapter_by_number(book["chapters"], chapter_number)
    if chapter is None:
        chapter = _empty_chapter(book_number, chapter_number)
    assigned_ids = {
        str(item.get("record_id") or "")
        for item in (chapter or {}).get("assigned_event_refs") or []
    }

    relation_map: dict[str, list[dict[str, Any]]] = {}
    related_ids: set[str] = set()
    anchor = str(anchor_event_id or "").strip()
    if anchor:
        anchor_record = canon_index_service.get_record_by_id(project_id, anchor)
        if anchor_record.get("status") != "found":
            raise ChapterPlanContractError(
                "anchor_event_id does not resolve in the current Canon Index."
            )
        anchor_row = dict(anchor_record["record"])
        if str(anchor_row.get("record_group_id") or "") != "events":
            raise ChapterPlanContractError("anchor_event_id must reference an event.")

        relation_result = canon_index_service.relationships_for_record(
            project_id,
            anchor,
            direction="both",
            relationship_types=EVENT_RELATIONSHIP_TYPES,
        )
        for edge in relation_result.get("relationships") or []:
            related_id = (
                str(edge.get("target_internal_id") or "")
                if edge.get("direction") == "outgoing"
                else str(edge.get("source_internal_id") or "")
            )
            if not related_id:
                continue
            related_ids.add(related_id)
            relation_map.setdefault(related_id, []).append(
                {
                    "relationship_type": str(edge.get("relationship_type") or ""),
                    "direction": str(edge.get("direction") or ""),
                }
            )

    rows = [
        row for row in eligibility_rows
        if str(row.get("record_type") or "") == "event"
    ]
    q = _normalize_search(query)
    candidates = []
    for row in rows:
        record_id = str(row.get("internal_id") or "")
        if anchor and record_id not in related_ids and record_id != anchor:
            continue
        if q and q not in _normalize_search(
            " ".join(
                [
                    str(row.get("display_label") or ""),
                    str(row.get("summary") or ""),
                    " ".join(row.get("aliases") or []),
                ]
            )
        ):
            continue
        selected = record_id in selected_ids
        decision = story_eligibility_service.evaluate_story_eligibility_for_context(
            context,
            book_number=book_number,
            chapter_number=chapter_number,
            candidate_ref={
                "record_id": record_id,
                "record_type": str(row.get("record_type") or ""),
                "label": str(row.get("display_label") or ""),
            },
            requested_use="event_placement",
            selected=selected,
            prepared_context=eligibility_context,
            indexed_record=row,
        )
        candidates.append(
            {
                "record_id": record_id,
                "record_type": str(row.get("record_type") or ""),
                "record_group_id": str(row.get("record_group_id") or ""),
                "label": str(row.get("display_label") or ""),
                "summary": str(row.get("summary") or ""),
                "date_or_sequence": str(row.get("date_or_sequence") or ""),
                "story_code": str(row.get("story_code") or ""),
                "in_book_scope": selected,
                "assigned_to_chapter": record_id in assigned_ids,
                "eligibility": decision,
                "relationships_to_anchor": relation_map.get(record_id, []),
                "allowed_actions": (
                    ["assign_to_chapter", "place_event"]
                    if selected and bool(decision.get("available"))
                    else (
                        ["add_to_book_later"]
                        if bool(decision.get("available"))
                        else list(decision.get("allowed_actions") or [])
                    )
                ),
            }
        )

    candidates.sort(key=_event_candidate_sort_key)
    return {
        "status": "ok",
        "service": CHAPTER_PLAN_SERVICE_MARKER,
        "schema_version": CHAPTER_PLAN_SCHEMA_VERSION,
        "project_id": project_id,
        "book_number": book_number,
        "chapter_number": chapter_number,
        "anchor_event_id": anchor,
        "query": str(query or ""),
        "candidate_count": len(candidates),
        "candidates": candidates,
        "execution_locks": _execution_locks(),
    }


def _event_candidate_sort_key(item: dict[str, Any]) -> tuple[Any, ...]:
    status = str((item.get("eligibility") or {}).get("status") or "UNKNOWN")
    status_rank = {
        story_eligibility_service.STATUS_ACTIVE: 0,
        story_eligibility_service.STATUS_AVAILABLE_TO_ADD: 0,
        story_eligibility_service.STATUS_FUTURE: 2,
        story_eligibility_service.STATUS_RESTRICTED: 3,
        story_eligibility_service.STATUS_CANON_INCOMPLETE: 4,
    }.get(status, 5)
    date_text = str(item.get("date_or_sequence") or "")
    match = re.search(r"(?<!\d)(\d{3,4})(?!\d)", date_text)
    year = int(match.group(1)) if match else 999999
    story_code = str(item.get("story_code") or "")
    code_match = re.search(r"(\d+)$", story_code)
    code_order = int(code_match.group(1)) if code_match else 999999
    return (
        0 if item.get("assigned_to_chapter") else 1,
        0 if item.get("in_book_scope") else 1,
        status_rank,
        year,
        code_order,
        str(item.get("label") or "").casefold(),
        str(item.get("record_id") or ""),
    )


def _default_document(
    context: ProjectContext,
    manifest: dict[str, Any],
) -> dict[str, Any]:
    return {
        "schema_version": CHAPTER_PLAN_SCHEMA_VERSION,
        "project_id": context.project_id,
        "books": [
            {
                "book_number": book_number,
                "chapters": [],
            }
            for book_number in range(1, _book_count(manifest) + 1)
        ],
        "created_at": "",
        "updated_at": "",
    }


def _empty_chapter(book_number: int, chapter_number: int) -> dict[str, Any]:
    return {
        "book_number": int(book_number),
        "chapter_number": int(chapter_number),
        "status": CHAPTER_STATUS_DRAFT,
        "revision": 0,
        "content_hash": "",
        "book_scope_revision": 0,
        "book_scope_hash": "",
        "book_plan_revision": 0,
        "book_plan_hash": "",
        "continuity_revision": "",
        "chapter_title": "",
        "chapter_decorator": "none",
        "selected_canon_refs": [],
        "assigned_event_refs": [],
        "event_placements": [],
        "generation_kickoff": "",
        "pov": [],
        "pov_type": "",
        "pov_omniscient_style": "",
        "chapter_objective": "",
        "restrictions": [],
        "story_control_refs": [],
        "advanced_sequence": [],
        "chapter_development": {},
        "chapter_direction": {},
        "optional_beats": [],
        "include_approved_beats": False,
        "location_flow": {},
        "chapter_planning_vnext_schema": "chapter_plan_vnext_v1",
        "chapter_planning_vnext_policy": chapter_direction_service.DIRECTION_POLICY_VERSION,
        "created_at": "",
        "updated_at": "",
    }


def _normalize_existing_document(
    context: ProjectContext,
    manifest: dict[str, Any],
    raw: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ChapterPlanContractError("Chapter Plan root must be an object.")
    schema = str(raw.get("schema_version") or "")
    accepted_schemas = {CHAPTER_PLAN_SCHEMA_VERSION, *CHAPTER_PLAN_LEGACY_SCHEMA_VERSIONS}
    if schema not in accepted_schemas:
        raise ChapterPlanContractError(
            "Chapter Plan schema must be "
            + CHAPTER_PLAN_SCHEMA_VERSION
            + " or a supported legacy schema."
        )
    if str(raw.get("project_id") or "") != context.project_id:
        raise ChapterPlanContractError(
            "Chapter Plan project_id does not match the active project."
        )

    raw_books = raw.get("books", [])
    if not isinstance(raw_books, list):
        raise ChapterPlanContractError("Chapter Plan books must be an array.")

    expected_books = _book_count(manifest)
    by_number: dict[int, dict[str, Any]] = {}
    for raw_book in raw_books:
        if not isinstance(raw_book, dict):
            raise ChapterPlanContractError("Chapter Plan books must contain objects.")
        book_number = int(raw_book.get("book_number") or 0)
        if book_number < 1 or book_number > expected_books:
            raise ChapterPlanContractError(
                f"Chapter Plan contains invalid book_number {book_number}."
            )
        if book_number in by_number:
            raise ChapterPlanContractError(
                f"Chapter Plan contains duplicate book_number {book_number}."
            )
        raw_chapters = raw_book.get("chapters", [])
        if not isinstance(raw_chapters, list):
            raise ChapterPlanContractError(
                f"Book {book_number} chapters must be an array."
            )
        chapters = []
        seen: set[int] = set()
        for raw_chapter in raw_chapters:
            if not isinstance(raw_chapter, dict):
                raise ChapterPlanContractError(
                    f"Book {book_number} chapters must contain objects."
                )
            chapter_number = int(raw_chapter.get("chapter_number") or 0)
            _validate_position(manifest, book_number, chapter_number)
            if chapter_number in seen:
                raise ChapterPlanContractError(
                    f"Book {book_number} contains duplicate chapter {chapter_number}."
                )
            seen.add(chapter_number)
            normalized = _empty_chapter(book_number, chapter_number)
            normalized.update(
                {
                    "status": str(
                        raw_chapter.get("status") or CHAPTER_STATUS_DRAFT
                    ),
                    "revision": int(raw_chapter.get("revision") or 0),
                    "content_hash": str(raw_chapter.get("content_hash") or ""),
                    "book_scope_revision": int(
                        raw_chapter.get("book_scope_revision") or 0
                    ),
                    "book_scope_hash": str(
                        raw_chapter.get("book_scope_hash") or ""
                    ),
                    "book_plan_revision": int(
                        raw_chapter.get("book_plan_revision") or 0
                    ),
                    "book_plan_hash": str(
                        raw_chapter.get("book_plan_hash") or ""
                    ),
                    "continuity_revision": str(
                        raw_chapter.get("continuity_revision") or ""
                    ),
                    "chapter_title": _normalize_chapter_title(
                        raw_chapter.get("chapter_title", raw_chapter.get("title"))
                    ),
                    "chapter_decorator": _normalize_stored_chapter_decorator(
                        raw_chapter.get("chapter_decorator")
                    ),
                    "selected_canon_refs": _normalize_stored_refs(
                        raw_chapter.get("selected_canon_refs", [])
                    ),
                    "assigned_event_refs": _normalize_stored_refs(
                        raw_chapter.get("assigned_event_refs", [])
                    ),
                    "event_placements": deepcopy(
                        raw_chapter.get("event_placements") or []
                    ),
                    "generation_kickoff": _clean_text(
                        raw_chapter.get("generation_kickoff")
                    ),
                    "pov": _normalize_stored_refs(raw_chapter.get("pov", [])),
                    "pov_type": _clean_text(raw_chapter.get("pov_type")),
                    "pov_omniscient_style": _clean_text(
                        raw_chapter.get("pov_omniscient_style")
                    ),
                    "chapter_objective": _clean_text(
                        raw_chapter.get("chapter_objective")
                    ),
                    "restrictions": _normalize_restriction_list(
                        raw_chapter.get("restrictions", []),
                    ),
                    "story_control_refs": _clean_string_list(
                        raw_chapter.get("story_control_refs", []),
                        "story_control_refs",
                    ),
                    "advanced_sequence": _normalize_advanced_sequence(
                        raw_chapter.get("advanced_sequence", [])
                    ),
                    "chapter_development": _normalize_chapter_development(
                        raw_chapter.get("chapter_development")
                    ),
                    "chapter_direction": _normalize_chapter_direction(
                        raw_chapter.get("chapter_direction") or {},
                        authority={
                            "source_plan_sha256": str(
                                (raw_chapter.get("chapter_direction") or {}).get("source_plan_sha256")
                                if isinstance(raw_chapter.get("chapter_direction"), dict)
                                else ""
                            ),
                            "source_continuity_sha256": str(
                                (raw_chapter.get("chapter_direction") or {}).get("source_continuity_sha256")
                                if isinstance(raw_chapter.get("chapter_direction"), dict)
                                else ""
                            ),
                        },
                    ),
                    "optional_beats": _normalize_optional_beats(
                        raw_chapter.get("optional_beats") or [],
                        authority={
                            "source_plan_sha256": str(
                                (raw_chapter.get("chapter_direction") or {}).get("source_plan_sha256")
                                if isinstance(raw_chapter.get("chapter_direction"), dict)
                                else ""
                            ),
                            "source_continuity_sha256": str(
                                (raw_chapter.get("chapter_direction") or {}).get("source_continuity_sha256")
                                if isinstance(raw_chapter.get("chapter_direction"), dict)
                                else ""
                            ),
                        },
                    ),
                    "include_approved_beats": raw_chapter.get("include_approved_beats") is True,
                    "location_flow": _normalize_location_flow(
                        raw_chapter.get("location_flow") or {},
                        authority={
                            "source_plan_sha256": str(
                                (raw_chapter.get("location_flow") or {}).get("source_plan_sha256")
                                if isinstance(raw_chapter.get("location_flow"), dict)
                                else ""
                            ),
                            "source_continuity_sha256": str(
                                (raw_chapter.get("location_flow") or {}).get("source_continuity_sha256")
                                if isinstance(raw_chapter.get("location_flow"), dict)
                                else ""
                            ),
                        },
                    ),
                    "chapter_planning_vnext_schema": str(
                        raw_chapter.get("chapter_planning_vnext_schema") or "chapter_plan_vnext_v1"
                    ),
                    "chapter_planning_vnext_policy": str(
                        raw_chapter.get("chapter_planning_vnext_policy")
                        or chapter_direction_service.DIRECTION_POLICY_VERSION
                    ),
                    "created_at": str(raw_chapter.get("created_at") or ""),
                    "updated_at": str(raw_chapter.get("updated_at") or ""),
                }
            )
            chapters.append(normalized)
        chapters.sort(key=lambda item: int(item["chapter_number"]))
        by_number[book_number] = {
            "book_number": book_number,
            "chapters": chapters,
        }

    books = [
        by_number.get(
            book_number,
            {"book_number": book_number, "chapters": []},
        )
        for book_number in range(1, expected_books + 1)
    ]
    return {
        "schema_version": CHAPTER_PLAN_SCHEMA_VERSION,
        "project_id": context.project_id,
        "books": books,
        "created_at": str(raw.get("created_at") or ""),
        "updated_at": str(raw.get("updated_at") or ""),
    }


def _decorate_chapter(
    context: ProjectContext,
    manifest: dict[str, Any],
    *,
    book_number: int,
    chapter: dict[str, Any],
    exists: bool,
    continuity: dict[str, Any] | None = None,
) -> dict[str, Any]:
    dependency = _dependency_snapshot(
        context,
        manifest,
        book_number,
        int(chapter.get("chapter_number") or 1),
    )
    current_scope_ids = set(dependency["scope_selection_ids"])
    issues: list[dict[str, Any]] = []
    changes: list[dict[str, Any]] = []
    hard_conflict = False

    for field_name in ("selected_canon_refs", "assigned_event_refs", "pov"):
        for ref in chapter.get(field_name) or []:
            record_id = str(ref.get("record_id") or "")
            indexed = canon_index_service.get_record_by_id(
                context.project_id,
                record_id,
            )
            if indexed.get("status") != "found":
                hard_conflict = True
                issues.append(
                    {
                        "code": "chapter_reference_missing",
                        "field": field_name,
                        "record_id": record_id,
                        "message": "A Chapter Plan stable reference no longer exists.",
                    }
                )
                continue
            if record_id not in current_scope_ids:
                hard_conflict = True
                issues.append(
                    {
                        "code": "chapter_reference_outside_book_scope",
                        "field": field_name,
                        "record_id": record_id,
                        "message": "A Chapter Plan reference is no longer in Canon for This Book.",
                    }
                )

    selected_chapter_ids = {
        str(ref.get("record_id") or "")
        for ref in chapter.get("selected_canon_refs") or []
        if str(ref.get("record_id") or "")
    }
    unselected_pov_ids = [
        str(ref.get("record_id") or "")
        for ref in chapter.get("pov") or []
        if str(ref.get("record_id") or "") not in selected_chapter_ids
    ]
    if unselected_pov_ids:
        hard_conflict = True
        issues.append(
            {
                "code": "pov_character_not_selected_for_chapter",
                "field": "pov",
                "record_ids": unselected_pov_ids,
                "message": "Every POV character must also be selected for this chapter.",
            }
        )
    try:
        pov_contract_service.normalize_plan_settings(
            chapter.get("pov_type"),
            chapter.get("pov_omniscient_style"),
            list(chapter.get("pov") or []),
        )
    except pov_contract_service.PovContractError as exc:
        hard_conflict = True
        issues.append(
            {
                "code": "pov_contract_invalid",
                "field": "pov",
                "message": str(exc),
            }
        )

    # Validate persisted event placement invariants at readiness time too.
    # Historical/analeptic wording is NOT proof of an invalid memory relationship:
    # narrative authorization must be decided from structured planner evidence.
    try:
        assigned_ids = {
            str(ref.get("record_id") or "")
            for ref in chapter.get("assigned_event_refs") or []
        }
        _normalize_event_placements(
            context,
            chapter.get("event_placements"),
            allowed_ids=current_scope_ids,
            assigned_event_ids=assigned_ids,
        )
    except ChapterPlanContractError as exc:
        hard_conflict = True
        issues.append({
            "code": "chapter_event_authority_invalid",
            "field": "event_placements",
            "message": str(exc),
        })

    planner_authority = validate_planner_authority_integrity(
        chapter.get("event_placements"),
        chapter.get("generation_kickoff"),
    )
    if not planner_authority["valid"]:
        hard_conflict = True
        issues.extend(deepcopy(planner_authority["issues"]))

    control_validation = story_control_service.validate_story_control_refs(
        context.project_id,
        book_number=book_number,
        chapter_number=int(chapter.get("chapter_number") or 1),
        control_ids=list(chapter.get("story_control_refs") or []),
    )
    if not control_validation["valid"]:
        hard_conflict = True
        issues.extend(deepcopy(control_validation["issues"]))

    calculated_hash = _content_hash(chapter)
    stored_hash = str(chapter.get("content_hash") or "")
    if stored_hash and calculated_hash != stored_hash:
        hard_conflict = True
        issues.append(
            {
                "code": "chapter_content_hash_mismatch",
                "message": "Stored Chapter Plan content hash does not match current content.",
            }
        )

    scope_changed = bool(
        int(chapter.get("book_scope_revision") or 0)
        != dependency["book_scope_revision"]
        or str(chapter.get("book_scope_hash") or "")
        != dependency["book_scope_hash"]
    )
    plan_changed = bool(
        int(chapter.get("book_plan_revision") or 0)
        != dependency["book_plan_revision"]
        or str(chapter.get("book_plan_hash") or "")
        != dependency["book_plan_hash"]
    )
    if scope_changed:
        changes.append(
            {
                "code": "book_scope_changed",
                "saved_revision": int(chapter.get("book_scope_revision") or 0),
                "current_revision": dependency["book_scope_revision"],
            }
        )
    if plan_changed:
        changes.append(
            {
                "code": "book_plan_changed",
                "saved_revision": int(chapter.get("book_plan_revision") or 0),
                "current_revision": dependency["book_plan_revision"],
            }
        )

    ready = bool(
        dependency["book_scope_approved"]
        and dependency["book_plan_approved"]
        and not hard_conflict
        and not scope_changed
        and not plan_changed
    )
    has_content = _has_planning_content(chapter)
    if hard_conflict:
        lifecycle = CHAPTER_STATUS_RECONCILIATION_REQUIRED
    elif (scope_changed or plan_changed) and has_content:
        lifecycle = CHAPTER_STATUS_OUTDATED
    elif has_content:
        lifecycle = CHAPTER_STATUS_COMPLETE
    else:
        lifecycle = CHAPTER_STATUS_DRAFT

    vnext_state = chapter_direction_service.chapter_planning_vnext_state()
    vnext_metadata: dict[str, Any] = {"capability": vnext_state}
    if vnext_state["mode"] in {"shadow", "on"}:
        vnext_metadata["unsaved_recommendation"] = (
            chapter_direction_service.recommend_development(
                plan=chapter,
                continuity={},
                book_plan={},
            )
        )
        vnext_metadata["beat_preflight"] = chapter_beat_service.preflight_beats(
            beats=list(chapter.get("optional_beats") or []),
            authority=_chapter_beat_authority(chapter),
        )
        vnext_metadata["suggested_beats"] = (
            chapter_beat_service.extract_candidate_beats(
                direction=chapter.get("chapter_direction") or {},
                authority=_chapter_beat_authority(chapter),
                plan={
                    **chapter,
                    "resolved_story_controls": list(
                        control_validation.get("controls") or []
                    ),
                },
            )
            if (chapter.get("chapter_direction") or {}).get("author_confirmed") is True
            else []
        )
        chapter_continuity = (
            continuity
            if int(chapter.get("chapter_number") or 1) > 1 and isinstance(continuity, dict)
            else {}
        )
        location_flow = chapter_location_flow_service.derive_location_flow(
            chapter=chapter,
            continuity=chapter_continuity,
            story_controls=list(control_validation.get("controls") or []),
        )
        vnext_metadata["location_flow"] = location_flow
        vnext_metadata["plan_consistency"] = (
            chapter_location_flow_service.check_plan_consistency(
                chapter=chapter,
                continuity=chapter_continuity,
                story_controls=list(control_validation.get("controls") or []),
            )
        )

    return {
        **deepcopy(chapter),
        "status": CHAPTER_STATUS_COMPLETE if has_content else CHAPTER_STATUS_DRAFT,
        "lifecycle_state": lifecycle,
        "validation": {
            "valid": not hard_conflict,
            "issues": issues,
        },
        "freshness": {
            "fresh": not scope_changed and not plan_changed and not hard_conflict,
            "changes": changes,
            "book_scope_approved": dependency["book_scope_approved"],
            "book_plan_approved": dependency["book_plan_approved"],
        },
        "generation_readiness": {
            "ready": ready,
            "generation_enabled": False,
            "reason": (
                "Planning dependencies are current; generation remains locked."
                if ready
                else "Chapter planning dependencies are not yet fully approved/current."
            ),
        },
        "chapter_planning_vnext": vnext_metadata,
    }


def _dependency_snapshot(
    context: ProjectContext,
    manifest: dict[str, Any],
    book_number: int,
    chapter_number: int,
) -> dict[str, Any]:
    # Prepare Canon/eligibility state once for this chapter dependency snapshot.
    # Book Scope, effective scope, and Book Plan validation reuse the same
    # decorated scope instead of independently rechecking the project.
    index_status = canon_index_service.ensure_current_index(context.project_id)
    indexed_rows = canon_index_service.list_records_current(
        context.project_id,
        limit=10000,
    ).get("results") or []
    eligibility_context = story_eligibility_service.prepare_story_eligibility_context(
        context,
        index_status=index_status,
        indexed_records=indexed_rows,
    )
    scope_result = book_scope_service.get_book_scope_for_context(
        context,
        manifest,
        index_status=index_status,
        eligibility_context=eligibility_context,
    )
    scope_book = _book_by_number(scope_result["document"]["books"], book_number)
    effective_scope = book_scope_service.effective_book_scope_selections_for_context(
        context,
        manifest,
        book_number=book_number,
        chapter_number=chapter_number,
        scope_result=scope_result,
    )
    scope_ids = list(effective_scope.get("selection_ids") or [])

    plan_result = book_plan_service.get_book_plan_for_context(
        context,
        manifest,
        scope_result=scope_result,
    )
    plan = plan_result["plan"]
    book_plan_workflow = book_plan_service.get_book_workflow(plan, book_number)

    return {
        "book_scope_revision": int(
            effective_scope.get("effective_revision")
            if effective_scope.get("effective_revision") is not None
            else scope_book.get("revision") or 0
        ),
        "book_scope_hash": str(
            effective_scope.get("effective_content_hash")
            or scope_book.get("content_hash")
            or ""
        ),
        "book_scope_approved": bool(
            effective_scope.get("effective_approval_fresh")
            if "effective_approval_fresh" in effective_scope
            else scope_book.get("approval_fresh")
        ),
        "book_scope_reconciliation_required": bool(
            scope_book.get("freshness", {}).get("reconciliation_required")
        ),
        "scope_selection_ids": scope_ids,
        "book_plan_revision": int(book_plan_workflow.get("revision") or 0),
        "book_plan_hash": str(book_plan_workflow.get("content_hash") or ""),
        "book_plan_approved": bool(book_plan_workflow.get("approval_fresh")),
        "continuity_revision": "",
    }


def _normalize_record_refs(
    context: ProjectContext,
    raw: Any,
    *,
    field_name: str,
    allowed_ids: set[str],
    required_group: str | None,
) -> list[dict[str, Any]]:
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise ChapterPlanContractError(f"{field_name} must be an array.")

    refs = []
    seen: set[str] = set()
    for item in raw:
        if isinstance(item, str):
            record_id = item.strip()
        elif isinstance(item, dict):
            record_id = str(item.get("record_id") or "").strip()
        else:
            raise ChapterPlanContractError(
                f"{field_name} must contain stable-reference objects."
            )
        if not record_id:
            raise ChapterPlanContractError(
                f"{field_name} contains a reference without record_id."
            )
        if record_id in seen:
            continue
        if record_id not in allowed_ids:
            raise ChapterPlanStateConflictError(
                f"{field_name} record {record_id} is not in Canon for This Book."
            )
        indexed = canon_index_service.get_record_by_id(
            context.project_id,
            record_id,
        )
        if indexed.get("status") != "found":
            raise ChapterPlanStateConflictError(
                f"{field_name} record {record_id} does not exist in the Canon Index."
            )
        row = dict(indexed["record"])
        if required_group and str(row.get("record_group_id") or "") != required_group:
            raise ChapterPlanContractError(
                f"{field_name} record {record_id} must belong to {required_group}."
            )
        normalized_ref = {
            "record_id": record_id,
            "record_type": str(row.get("record_type") or ""),
            "label": str(row.get("display_label") or ""),
            "source_record_hash": str(row.get("source_hash") or ""),
        }
        if field_name == "selected_canon_refs" and str(row.get("record_group_id") or "") == "characters":
            raw_hidden = item.get("hide_name_in_prose", False) if isinstance(item, dict) else False
            if not isinstance(raw_hidden, bool):
                raise ChapterPlanContractError("hide_name_in_prose must be a boolean.")
            normalized_ref["hide_name_in_prose"] = raw_hidden
            alias = item.get("presentation_name", "") if isinstance(item, dict) else ""
            overrides = item.get("event_presentations", {}) if isinstance(item, dict) else {}
            if not isinstance(alias, str) or len(alias.strip()) > 80 or "\n" in alias or "\r" in alias:
                raise ChapterPlanContractError("presentation_name must be a single-line string <= 80 characters.")
            if not isinstance(overrides, dict):
                raise ChapterPlanContractError("event_presentations must be an object.")
            if not raw_hidden and (alias.strip() or overrides):
                raise ChapterPlanContractError("Presentation labels require hide_name_in_prose.")
            normalized_overrides = {}
            for event_id, label in overrides.items():
                if not isinstance(event_id, str) or not isinstance(label, str) or len(label.strip()) > 80 or "\n" in label or "\r" in label:
                    raise ChapterPlanContractError("Event presentation must be a single-line string <= 80 characters.")
                if label.strip():
                    normalized_overrides[event_id] = label.strip()
            if any(
                name.strip().casefold() == str(normalized_ref["label"]).strip().casefold()
                for name in [alias, *normalized_overrides.values()]
                if name.strip()
            ):
                raise ChapterPlanContractError("Presentation label cannot equal the hidden Canon name.")
            normalized_ref["presentation_name"] = alias.strip()
            normalized_ref["event_presentations"] = normalized_overrides
        refs.append(normalized_ref)
        seen.add(record_id)
    refs.sort(key=lambda item: item["record_id"])
    return refs


def _normalize_stored_refs(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ChapterPlanContractError("Stored Chapter Plan references must be arrays.")
    refs = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            raise ChapterPlanContractError(
                "Stored Chapter Plan references must contain objects."
            )
        record_id = str(item.get("record_id") or "").strip()
        if not record_id:
            raise ChapterPlanContractError(
                "Stored Chapter Plan reference is missing record_id."
            )
        if record_id in seen:
            continue
        refs.append(
            {
                "record_id": record_id,
                "record_type": str(item.get("record_type") or "").strip(),
                "label": str(item.get("label") or "").strip(),
                "source_record_hash": str(
                    item.get("source_record_hash") or ""
                ).strip(),
                **({"hide_name_in_prose": item["hide_name_in_prose"]}
                   if "hide_name_in_prose" in item and isinstance(item["hide_name_in_prose"], bool)
                   else {}),
                **({"presentation_name": item["presentation_name"]}
                   if isinstance(item.get("presentation_name"), str) else {}),
                **({"event_presentations": deepcopy(item["event_presentations"])}
                   if isinstance(item.get("event_presentations"), dict) else {}),
            }
        )
        seen.add(record_id)
    refs.sort(key=lambda item: item["record_id"])
    return refs


def _normalize_event_placements(
    context: ProjectContext,
    raw: Any,
    *,
    allowed_ids: set[str],
    assigned_event_ids: set[str],
) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ChapterPlanContractError("event_placements must be an array.")

    placements = []
    seen_event_ids: set[str] = set()
    for ordinal, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ChapterPlanContractError(
                "event_placements must contain objects."
            )
        event_ref = _single_ref(
            context,
            item.get("event_ref"),
            field_name="event_placements.event_ref",
            allowed_ids=allowed_ids,
            required_group="events",
        )
        event_id = event_ref["record_id"]
        if event_id in seen_event_ids:
            raise ChapterPlanContractError(
                "An event may appear only once in event_placements."
            )
        seen_event_ids.add(event_id)
        if event_id not in assigned_event_ids:
            raise ChapterPlanContractError(
                "Every placed event must also appear in assigned_event_refs."
            )

        position = str(item.get("position") or "flexible").strip().lower()
        if position not in PLACEMENT_POSITIONS:
            raise ChapterPlanContractError(
                f"Unsupported event placement position: {position}."
            )
        relationship = str(
            item.get("relationship_to_anchor") or ""
        ).strip().lower()
        if relationship and relationship not in EVENT_RELATIONSHIP_TYPES:
            raise ChapterPlanContractError(
                f"Unsupported event relationship: {relationship}."
            )

        anchor_ref = None
        if item.get("anchor_event_ref"):
            anchor_ref = _single_ref(
                context,
                item.get("anchor_event_ref"),
                field_name="event_placements.anchor_event_ref",
                allowed_ids=allowed_ids,
                required_group="events",
            )

        if anchor_ref:
            anchor_id = anchor_ref["record_id"]
            if anchor_id == event_id:
                raise ChapterPlanContractError(
                    "An event placement cannot anchor itself."
                )
            if anchor_id not in assigned_event_ids:
                raise ChapterPlanContractError(
                    "An event anchor must belong to assigned_event_refs."
                )

        chapter_role = str(item.get("chapter_role") or "").strip().lower()
        if chapter_role and chapter_role not in CHAPTER_EVENT_ROLE_VALUES:
            raise ChapterPlanContractError(
                f"Unsupported chapter event role: {chapter_role}."
            )
        objective = _clean_text(item.get("objective"))

        placements.append(
            {
                "event_ref": event_ref,
                "position": position,
                "relationship_to_anchor": relationship,
                "anchor_event_ref": anchor_ref,
                "chapter_role": chapter_role,
                "objective": objective,
                "ordinal": ordinal,
            }
        )
    return placements


def _single_ref(
    context: ProjectContext,
    raw: Any,
    *,
    field_name: str,
    allowed_ids: set[str],
    required_group: str | None,
) -> dict[str, Any]:
    refs = _normalize_record_refs(
        context,
        [raw] if raw is not None else [],
        field_name=field_name,
        allowed_ids=allowed_ids,
        required_group=required_group,
    )
    if len(refs) != 1:
        raise ChapterPlanContractError(f"{field_name} must contain one stable reference.")
    return refs[0]


def _normalize_advanced_sequence(raw: Any) -> list[Any]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ChapterPlanContractError("advanced_sequence must be an array.")
    normalized = []
    for item in raw:
        if isinstance(item, str):
            value = item.strip()
            if value:
                normalized.append(value)
        elif isinstance(item, dict):
            normalized.append(deepcopy(item))
        else:
            raise ChapterPlanContractError(
                "advanced_sequence entries must be strings or objects."
            )
    return normalized


def _content_hash(chapter: dict[str, Any]) -> str:
    payload = {
        "book_number": int(chapter.get("book_number") or 0),
        "chapter_number": int(chapter.get("chapter_number") or 0),
        "selected_canon_refs": [
            {
                "record_id": str(ref.get("record_id") or ""),
                "hide_name_in_prose": ref.get("hide_name_in_prose") is True,
                "presentation_name": str(ref.get("presentation_name") or ""),
                "event_presentations": dict(ref.get("event_presentations") or {}),
            }
            for ref in sorted(
                chapter.get("selected_canon_refs") or [],
                key=lambda item: str(item.get("record_id") or ""),
            )
        ],
        "assigned_event_refs": _stable_ref_ids(
            chapter.get("assigned_event_refs") or []
        ),
        "event_placements": [
            {
                "event_id": str(
                    (item.get("event_ref") or {}).get("record_id") or ""
                ),
                "position": str(item.get("position") or ""),
                "relationship_to_anchor": str(
                    item.get("relationship_to_anchor") or ""
                ),
                "anchor_event_id": str(
                    (item.get("anchor_event_ref") or {}).get("record_id") or ""
                ),
                "chapter_role": str(item.get("chapter_role") or ""),
                "objective": str(item.get("objective") or ""),
                "ordinal": int(item.get("ordinal") or 0),
            }
            for item in chapter.get("event_placements") or []
        ],
        "generation_kickoff": _clean_text(
            chapter.get("generation_kickoff")
        ),
        "pov": _stable_ref_ids(chapter.get("pov") or []),
        "chapter_objective": _clean_text(chapter.get("chapter_objective")),
        "restrictions": list(chapter.get("restrictions") or []),
        "story_control_refs": list(chapter.get("story_control_refs") or []),
        "advanced_sequence": deepcopy(chapter.get("advanced_sequence") or []),
    }
    pov_type = _clean_text(chapter.get("pov_type"))
    pov_omniscient_style = _clean_text(chapter.get("pov_omniscient_style"))
    if pov_type:
        payload["pov_type"] = pov_type
    if pov_omniscient_style:
        payload["pov_omniscient_style"] = pov_omniscient_style
    if _has_vnext_content(chapter):
        direction_identity = deepcopy(chapter.get("chapter_direction") or {})
        direction_identity.pop("source_plan_sha256", None)
        beat_identities = []
        for beat in chapter.get("optional_beats") or []:
            beat_identity = deepcopy(beat)
            beat_identity.pop("source_plan_sha256", None)
            beat_identity.pop("dependency_hash", None)
            beat_identities.append(beat_identity)
        payload.update(
            {
                "chapter_development": deepcopy(chapter.get("chapter_development") or {}),
                "chapter_direction": direction_identity,
                "optional_beats": beat_identities,
                "include_approved_beats": chapter.get("include_approved_beats") is True,
            }
        )
        location_flow_identity = _location_flow_identity(chapter.get("location_flow") or {})
        if location_flow_identity:
            payload["location_flow"] = location_flow_identity
    encoded = json.dumps(
        payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _stable_ref_ids(items: list[dict[str, Any]]) -> list[str]:
    return sorted(
        {
            str(item.get("record_id") or "")
            for item in items
            if str(item.get("record_id") or "")
        }
    )


def _has_planning_content(chapter: dict[str, Any]) -> bool:
    return bool(
        chapter.get("selected_canon_refs")
        or chapter.get("assigned_event_refs")
        or _clean_text(chapter.get("generation_kickoff"))
        or chapter.get("pov")
        or _clean_text(chapter.get("pov_type"))
        or _clean_text(chapter.get("pov_omniscient_style"))
        or _clean_text(chapter.get("chapter_objective"))
        or chapter.get("restrictions")
        or chapter.get("story_control_refs")
        or chapter.get("advanced_sequence")
        or _has_vnext_content(chapter)
    )


def _has_vnext_content(chapter: dict[str, Any]) -> bool:
    development = chapter.get("chapter_development") or {}
    meaningful_development = bool(
        isinstance(development, dict)
        and (
            str(development.get("selected_type") or "").strip()
            or development.get("author_confirmed") is True
        )
    )
    direction = chapter.get("chapter_direction") or {}
    primary_development = (
        direction.get("primary_development_ref")
        if isinstance(direction, dict)
        and isinstance(direction.get("primary_development_ref"), dict)
        else {}
    )
    meaningful_direction = bool(
        isinstance(direction, dict)
        and (
            direction.get("development_type")
            or primary_development.get("kind")
            or primary_development.get("development_id")
            or direction.get("secondary_development_refs")
            or (direction.get("starting_state") or {}).get("summary")
            or (direction.get("progression_obligation") or {}).get("summary")
            or (direction.get("ending_condition") or {}).get("summary")
            or direction.get("chapter_shape")
            or direction.get("unresolved_refs")
            or direction.get("author_confirmed") is True
        )
    )
    return bool(
        meaningful_development
        or meaningful_direction
        or chapter.get("optional_beats")
        or chapter.get("include_approved_beats") is True
        or chapter.get("location_flow")
    )


def _stored_document(document: dict[str, Any]) -> dict[str, Any]:
    books = []
    for book in document.get("books") or []:
        chapters = []
        for chapter in book.get("chapters") or []:
            chapters.append(
                {
                    key: deepcopy(chapter.get(key))
                    for key in (
                        "book_number",
                        "chapter_number",
                        "status",
                        "revision",
                        "content_hash",
                        "book_scope_revision",
                        "book_scope_hash",
                        "book_plan_revision",
                        "book_plan_hash",
                        "continuity_revision",
                        "chapter_title",
                        "chapter_decorator",
                        "selected_canon_refs",
                        "assigned_event_refs",
                        "event_placements",
                        "generation_kickoff",
                        "pov",
                        "pov_type",
                        "pov_omniscient_style",
                        "chapter_objective",
                        "restrictions",
                        "story_control_refs",
                        "advanced_sequence",
                        "chapter_development",
                        "chapter_direction",
                        "optional_beats",
                        "include_approved_beats",
                        "location_flow",
                        "chapter_planning_vnext_schema",
                        "chapter_planning_vnext_policy",
                        "created_at",
                        "updated_at",
                    )
                }
            )
        books.append(
            {
                "book_number": int(book.get("book_number") or 0),
                "chapters": chapters,
            }
        )
    return {
        "schema_version": CHAPTER_PLAN_SCHEMA_VERSION,
        "project_id": str(document.get("project_id") or ""),
        "books": books,
        "created_at": str(document.get("created_at") or ""),
        "updated_at": str(document.get("updated_at") or ""),
    }


def _normalize_chapter_development(raw: Any) -> dict[str, Any]:
    if raw in (None, ""):
        return {}
    if not isinstance(raw, dict):
        raise ChapterPlanContractError("chapter_development must be an object.")
    normalized = deepcopy(raw)
    selected = str(raw.get("selected_type") or "").strip().casefold()
    if selected and selected not in chapter_direction_service.DEVELOPMENT_TYPES:
        raise ChapterPlanContractError(
            "chapter_development.selected_type is not a supported Chapter Development."
        )
    normalized.update(
        {
            "selected_type": selected,
            "author_confirmed": raw.get("author_confirmed") is True,
            "policy_version": chapter_direction_service.DIRECTION_POLICY_VERSION,
        }
    )
    return normalized


def _chapter_beat_authority(chapter: dict[str, Any]) -> dict[str, Any]:
    direction = chapter.get("chapter_direction") or {}
    selected = list(chapter.get("selected_canon_refs") or [])
    return {
        "source_plan_sha256": str(direction.get("source_plan_sha256") or ""),
        "source_continuity_sha256": str(
            direction.get("source_continuity_sha256") or ""
        ),
        "allowed_source_refs": [
            "generation_kickoff",
            "chapter_objective",
            "ending_condition",
            "chapter_direction.progression_obligation",
            "chapter_direction.ending_condition",
            *[
                f"story_control:{control_id}"
                for control_id in chapter.get("story_control_refs") or []
                if str(control_id or "").strip()
            ],
            *[
                f"event_placements[{index}].objective"
                for index, item in enumerate(chapter.get("event_placements") or [])
                if isinstance(item, dict) and str(item.get("objective") or "").strip()
            ],
        ],
        "allowed_participant_ids": [
            str(item.get("record_id") or "")
            for item in selected
            if str(item.get("record_type") or "") == "character"
        ],
        "allowed_location_ids": [
            str(item.get("record_id") or "")
            for item in selected
            if str(item.get("record_type") or "") == "location"
        ],
        "allowed_event_ids": [
            str(item.get("record_id") or "")
            for item in chapter.get("assigned_event_refs") or []
            if str(item.get("record_id") or "")
        ],
        "allowed_reveal_ids": list(chapter.get("story_control_refs") or []),
    }


def _normalize_chapter_direction(
    raw: Any,
    *,
    authority: dict[str, Any],
) -> dict[str, Any]:
    try:
        return chapter_direction_service.normalize_direction(
            raw or {},
            authority=authority,
        )
    except chapter_direction_service.ChapterDirectionContractError as exc:
        raise ChapterPlanContractError(str(exc)) from exc


def _normalize_optional_beats(
    raw: Any,
    *,
    authority: dict[str, Any],
) -> list[dict[str, Any]]:
    try:
        return chapter_beat_service.normalize_beats(
            raw or [],
            authority=authority,
        )
    except chapter_beat_service.ChapterBeatContractError as exc:
        raise ChapterPlanContractError(str(exc)) from exc


def _normalize_location_flow(
    raw: Any,
    *,
    authority: dict[str, Any],
) -> dict[str, Any]:
    if raw in (None, "", {}):
        return {}
    if isinstance(raw, dict) and str(raw.get("mode") or "").strip() and raw.get("author_confirmed") is not True:
        raise ChapterPlanContractError(
            "Confirm the Location Flow before saving the Chapter Plan."
        )
    try:
        return chapter_location_flow_service.normalize_location_flow(
            raw,
            authority=authority,
        )
    except chapter_location_flow_service.ChapterLocationFlowContractError as exc:
        raise ChapterPlanContractError(str(exc)) from exc


def _location_flow_identity(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict) or not raw:
        return {}
    identity = deepcopy(raw)
    identity.pop("source_plan_sha256", None)
    return identity


def _book_by_number(
    books: list[dict[str, Any]],
    book_number: int,
) -> dict[str, Any]:
    for book in books:
        if int(book.get("book_number") or 0) == int(book_number):
            return book
    raise ChapterPlanContractError(f"Book {book_number} is missing from planning state.")


def _chapter_by_number(
    chapters: list[dict[str, Any]],
    chapter_number: int,
) -> dict[str, Any] | None:
    for chapter in chapters:
        if int(chapter.get("chapter_number") or 0) == int(chapter_number):
            return chapter
    return None


def _validate_position(
    manifest: dict[str, Any],
    book_number: int,
    chapter_number: int,
) -> None:
    book_count = _book_count(manifest)
    chapters_per_book = _chapters_per_book(manifest)
    try:
        book_number = int(book_number)
        chapter_number = int(chapter_number)
    except (TypeError, ValueError) as exc:
        raise ChapterPlanContractError(
            "book_number and chapter_number must be integers."
        ) from exc
    if book_number < 1 or book_number > book_count:
        raise ChapterPlanContractError(
            f"book_number must be between 1 and {book_count}."
        )
    if chapter_number < 1 or chapter_number > chapters_per_book:
        raise ChapterPlanContractError(
            f"chapter_number must be between 1 and {chapters_per_book}."
        )


def _book_count(manifest: dict[str, Any]) -> int:
    return max(1, int(manifest.get("book_count") or 1))


def _chapters_per_book(manifest: dict[str, Any]) -> int:
    return max(1, int(manifest.get("chapters_per_book") or 1))


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def _normalize_chapter_title(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ChapterPlanContractError("chapter_title must be text.")
    if "\n" in value or "\r" in value:
        raise ChapterPlanContractError("chapter_title must be a single line.")
    title = value.strip()
    if len(title) > 200:
        raise ChapterPlanContractError("chapter_title must be 200 characters or fewer.")
    return title


def _normalize_chapter_decorator(value: Any) -> str:
    decorator = str(value or "none").strip().lower()
    if decorator not in CHAPTER_DECORATOR_VALUES:
        raise ChapterPlanContractError(
            "chapter_decorator must be one of: "
            + ", ".join(sorted(CHAPTER_DECORATOR_VALUES))
            + "."
        )
    return decorator


def _normalize_stored_chapter_decorator(value: Any) -> str:
    decorator = str(value or "none").strip().lower()
    return decorator if decorator in CHAPTER_DECORATOR_VALUES else "none"


def _clean_string_list(raw: Any, field_name: str) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ChapterPlanContractError(f"{field_name} must be an array.")
    values = []
    seen: set[str] = set()
    for item in raw:
        value = str(item or "").strip()
        if value and value not in seen:
            values.append(value)
            seen.add(value)
    return values


def _normalize_restriction_list(raw: Any) -> list[str]:
    """Preserve one logical restriction when pasted text contains soft wraps."""

    values = _clean_string_list(raw, "restrictions")
    physical_lines = [
        line.strip()
        for value in values
        for line in str(value).replace("\r\n", "\n").replace("\r", "\n").split("\n")
        if line.strip()
    ]
    normalized: list[str] = []
    continuation_tail = re.compile(
        r"\b(?:a|an|and|as|at|by|for|from|in|into|of|on|or|the|to|with)\s*$",
        re.I,
    )
    for line in physical_lines:
        previous = normalized[-1] if normalized else ""
        previous_is_open = bool(previous) and not re.search(r"[.!?;:]\s*$", previous)
        begins_as_continuation = bool(line[:1].islower())
        if previous_is_open and (
            begins_as_continuation or continuation_tail.search(previous)
        ):
            normalized[-1] = f"{previous} {line}"
        else:
            normalized.append(line)
    return list(dict.fromkeys(normalized))


def _normalize_search(value: Any) -> str:
    return " ".join(str(value or "").casefold().split())


def _relative(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    """Write a Chapter Plan atomically with bounded Windows lock retry."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(
        f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp"
    )
    try:
        with temp_path.open("w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())

        last_error: PermissionError | None = None
        for attempt in range(6):
            try:
                os.replace(temp_path, path)
                return
            except PermissionError as exc:
                last_error = exc
                if attempt == 5:
                    break
                time.sleep(0.05 * (attempt + 1))
        assert last_error is not None
        raise last_error
    finally:
        if temp_path.exists():
            temp_path.unlink()


def _execution_locks() -> dict[str, bool]:
    return {
        "generation": True,
        "provider_execution": True,
        "approved_continuity_writes": True,
        "master_canon_mutation": True,
        "book_scope_mutation": True,
        "book_plan_mutation": True,
    }
