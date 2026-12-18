"""Chapter-local location flow and cross-field planning consistency.

The service is deterministic and project-neutral.  It does not call a model,
mutate Canon, or infer that an unrelated empty planner section is deficient.
"""

from __future__ import annotations

from copy import deepcopy
import re
from typing import Any


LOCATION_FLOW_SCHEMA_VERSION = "chapter_location_flow_v1"
LOCATION_FLOW_POLICY_VERSION = "chapter-location-flow-20261218"

FLOW_MODES = frozenset({"", "ordered_travel", "separate_scenes"})
STAGE_ROLES = frozenset(
    {
        "start_here",
        "depart_from",
        "travel_through",
        "stop_here",
        "end_here",
        "arrive_here",
        "arrive_and_end",
    }
)
ENDING_ROLES = frozenset({"end_here", "arrive_and_end"})
ARRIVAL_ROLES = frozenset({"arrive_here", "arrive_and_end"})
DESTINATION_STATUSES = frozenset({"", "not_reached"})


class ChapterLocationFlowContractError(ValueError):
    """Raised when structured chapter location authority is invalid."""


def normalize_location_flow(value: Any, *, authority: dict[str, Any]) -> dict[str, Any]:
    """Normalize author-confirmed location use while preserving unknown fields."""

    if value in (None, ""):
        value = {}
    if not isinstance(value, dict):
        raise ChapterLocationFlowContractError("location_flow must be an object.")
    authority = authority if isinstance(authority, dict) else {}
    mode = _clean(value.get("mode")).casefold()
    if mode not in FLOW_MODES:
        raise ChapterLocationFlowContractError(
            "location_flow.mode must be ordered_travel or separate_scenes."
        )

    allowed_locations = _clean_set(authority.get("allowed_location_ids"))
    allowed_participants = _clean_set(authority.get("allowed_participant_ids"))
    enforce_locations = "allowed_location_ids" in authority
    enforce_participants = "allowed_participant_ids" in authority
    paths = _normalize_paths(
        value.get("paths") or [],
        allowed_locations=allowed_locations,
        allowed_participants=allowed_participants,
        enforce_locations=enforce_locations,
        enforce_participants=enforce_participants,
    )
    scene_locations = _clean_list(value.get("scene_locations"))
    reference_location_ids = _clean_list(value.get("reference_location_ids"))
    _assert_allowed(scene_locations, allowed_locations, "scene location", enforce=enforce_locations)
    _assert_allowed(reference_location_ids, allowed_locations, "reference location", enforce=enforce_locations)

    if mode == "ordered_travel" and not paths:
        raise ChapterLocationFlowContractError(
            "ordered_travel location_flow requires at least one path."
        )
    if mode == "ordered_travel":
        stage_count = sum(len(path.get("stages") or []) for path in paths)
        distinct_stages = {
            (
                "selected",
                _clean(stage.get("location_ref")),
            )
            if _clean(stage.get("location_ref"))
            else (
                "chapter_local",
                _clean(stage.get("parent_location_ref")),
                _clean(stage.get("chapter_local_label")).casefold(),
            )
            for path in paths
            for stage in (path.get("stages") or [])
            if _clean(stage.get("location_ref"))
            or _clean(stage.get("chapter_local_label"))
        }
        if stage_count > 1 and len(distinct_stages) < 2:
            raise ChapterLocationFlowContractError(
                "ordered_travel location_flow cannot repeat one location as its entire multi-stage path."
            )
    if mode == "separate_scenes" and len(scene_locations) < 2:
        raise ChapterLocationFlowContractError(
            "separate_scenes location_flow requires at least two scene locations."
        )

    classified_locations = set(scene_locations) | set(reference_location_ids)
    for path in paths:
        classified_locations.update(
            _clean(stage.get("location_ref"))
            for stage in path.get("stages") or []
            if _clean(stage.get("location_ref"))
        )
        destination = path.get("destination") or {}
        if _clean(destination.get("location_ref")):
            classified_locations.add(_clean(destination.get("location_ref")))
    visited_locations = set(scene_locations)
    visited_locations.update(
        _clean(stage.get("location_ref"))
        for path in paths
        for stage in path.get("stages") or []
        if _clean(stage.get("location_ref"))
    )
    overlap = sorted(visited_locations.intersection(reference_location_ids))
    if overlap:
        raise ChapterLocationFlowContractError(
            "A visited location cannot also be reference only: " + ", ".join(overlap)
        )
    if value.get("author_confirmed") is True and enforce_locations:
        omitted = sorted(allowed_locations.difference(classified_locations))
        if omitted:
            raise ChapterLocationFlowContractError(
                "A confirmed Location Flow must classify every selected location: "
                + ", ".join(omitted)
            )

    normalized = {
            "schema_version": LOCATION_FLOW_SCHEMA_VERSION,
            "policy_version": LOCATION_FLOW_POLICY_VERSION,
            "mode": mode,
            "paths": paths,
            "scene_locations": scene_locations,
            "reference_location_ids": reference_location_ids,
            "author_confirmed": value.get("author_confirmed") is True,
            "source_plan_sha256": _clean(
                authority.get("source_plan_sha256") or value.get("source_plan_sha256")
            ),
            "source_continuity_sha256": _clean(
                authority.get("source_continuity_sha256")
                or value.get("source_continuity_sha256")
            ),
            "derivation_sources": _normalize_sources(value.get("derivation_sources")),
    }
    return normalized


def derive_location_flow(
    *,
    chapter: dict[str, Any],
    continuity: dict[str, Any],
    story_controls: list[dict[str, Any]],
) -> dict[str, Any]:
    """Describe the current location-flow state using relevant evidence only."""

    chapter = chapter if isinstance(chapter, dict) else {}
    selected_locations = _selected(chapter, "location")
    saved = chapter.get("location_flow")
    if isinstance(saved, dict) and _clean(saved.get("mode")):
        allowed_participants = [
            str(item.get("record_id") or "") for item in _selected(chapter, "character")
        ]
        normalized = normalize_location_flow(
            saved,
            authority={
                "allowed_location_ids": [
                    str(item.get("record_id") or "") for item in selected_locations
                ],
                "allowed_participant_ids": allowed_participants,
                "source_plan_sha256": _clean(saved.get("source_plan_sha256")),
                "source_continuity_sha256": _clean(
                    saved.get("source_continuity_sha256")
                ),
            },
        )
        return {
            "status": "PASS" if normalized.get("author_confirmed") else "REVIEW",
            "display_state": "confirmed" if normalized.get("author_confirmed") else "derived",
            "policy_mode": execution_projection(normalized)["policy_mode"],
            "explanation": (
                "The saved Location Flow is author-confirmed."
                if normalized.get("author_confirmed")
                else "Review and confirm the derived Location Flow."
            ),
            "missing_information": [],
            "navigation_targets": ["chapter-location-use"],
            "flow": normalized,
        }

    if len(selected_locations) <= 1:
        label = _clean((selected_locations[0] if selected_locations else {}).get("label"))
        return {
            "status": "PASS",
            "display_state": "not_needed",
            "policy_mode": "single_parent_inherited_sublocations",
            "explanation": (
                f"{label} is the chapter's parent location; no additional location movement is required."
                if label
                else "No selected parent locations require a location relationship."
            ),
            "missing_information": [],
            "navigation_targets": [],
            "flow": {},
        }

    labels = [_clean(item.get("label")) for item in selected_locations if _clean(item.get("label"))]
    return {
        "status": "REVIEW",
        "display_state": "more_information_needed",
        "policy_mode": "multiple_parent_presence_without_inferred_order",
        "explanation": (
            f"{_join_labels(labels)} are selected, but Italus cannot determine how this chapter uses them."
        ),
        "missing_information": [
            "Clarify whether a character travels between the locations.",
            "Clarify whether the locations appear in separate scenes.",
            "Clarify whether a location is only mentioned or remains a future destination.",
        ],
        "navigation_targets": [
            "chapter-location-use",
            "chapter-generation-kickoff-section",
            "chapter-development-section",
        ],
        "flow": {},
    }


def check_plan_consistency(
    *,
    chapter: dict[str, Any],
    continuity: dict[str, Any],
    story_controls: list[dict[str, Any]],
) -> dict[str, Any]:
    """Return actionable consistency cards for the current Chapter Plan."""

    chapter = chapter if isinstance(chapter, dict) else {}
    continuity = continuity if isinstance(continuity, dict) else {}
    raw_flow = chapter.get("location_flow") or {}
    plan_hash = _clean(chapter.get("content_hash"))
    continuity_hash = _clean(continuity.get("content_hash"))
    if isinstance(raw_flow, dict) and _clean(raw_flow.get("mode")):
        stale = []
        if plan_hash and _clean(raw_flow.get("source_plan_sha256")) not in {"", plan_hash}:
            stale.append("The saved Chapter Plan changed after this Location Flow was confirmed.")
        if continuity_hash and _clean(raw_flow.get("source_continuity_sha256")) not in {"", continuity_hash}:
            stale.append("Approved Continuity changed after this Location Flow was confirmed.")
        if stale:
            return {
                "status": "STALE",
                "cards": [
                    {
                        "category": "location_flow",
                        "section": "Location Flow",
                        "message": " ".join(stale),
                        "author_action": "Review the Location Flow, then Save Chapter Plan and update Chapter Knowledge.",
                        "navigation_targets": ["chapter-location-use"],
                    }
                ],
            }

    derived = derive_location_flow(
        chapter=chapter,
        continuity=continuity,
        story_controls=story_controls,
    )
    if derived["status"] != "PASS":
        return {
            "status": derived["status"],
            "cards": [
                {
                    "category": "location_flow",
                    "section": "Location Flow",
                    "message": derived["explanation"],
                    "author_action": "Clarify the location relationship in a section that fits your planning workflow.",
                    "navigation_targets": derived["navigation_targets"],
                }
            ],
        }

    normalized = derived.get("flow") or {}
    conflict = _destination_arrival_conflict(chapter, normalized)
    if conflict:
        return {"status": "FAIL", "cards": [conflict]}
    semantic_conflict = _exact_planning_authority_conflict(chapter, story_controls)
    if semantic_conflict:
        return {"status": "FAIL", "cards": [semantic_conflict]}
    return {"status": "PASS", "cards": []}


def execution_projection(flow: dict[str, Any]) -> dict[str, Any]:
    """Project normalized flow into role-aware Chapter Execution fields."""

    flow = flow if isinstance(flow, dict) else {}
    mode = _clean(flow.get("mode"))
    required: list[str] = []
    destinations: list[str] = []
    references = _clean_list(flow.get("reference_location_ids"))
    if mode == "ordered_travel":
        for path in flow.get("paths") or []:
            for stage in path.get("stages") or []:
                location_id = _clean(stage.get("location_ref"))
                if location_id and location_id not in required:
                    required.append(location_id)
            destination = path.get("destination") or {}
            if _clean(destination.get("status")) == "not_reached":
                location_id = _clean(destination.get("location_ref"))
                if location_id and location_id not in destinations:
                    destinations.append(location_id)
        policy_mode = "multiple_parent_explicit_transitions"
        travel_implied = True
    elif mode == "separate_scenes":
        required = _clean_list(flow.get("scene_locations"))
        policy_mode = "multiple_parent_presence_without_inferred_order"
        travel_implied = False
    else:
        policy_mode = "single_parent_inherited_sublocations"
        travel_implied = False
    return {
        "policy_mode": policy_mode,
        "required_location_ids": required,
        "destination_location_ids": destinations,
        "destination_locations": [
            {"location_ref": location_id, "status": "not_reached"}
            for location_id in destinations
        ],
        "reference_location_ids": references,
        "scene_location_ids": _clean_list(flow.get("scene_locations")),
        "travel_implied": travel_implied,
        "paths": deepcopy(flow.get("paths") or []),
    }


def _normalize_paths(
    values: Any,
    *,
    allowed_locations: set[str],
    allowed_participants: set[str],
    enforce_locations: bool,
    enforce_participants: bool,
) -> list[dict[str, Any]]:
    if not isinstance(values, list):
        raise ChapterLocationFlowContractError("location_flow.paths must be an array.")
    normalized: list[dict[str, Any]] = []
    path_ids: set[str] = set()
    for path_index, raw in enumerate(values):
        if not isinstance(raw, dict):
            raise ChapterLocationFlowContractError("Each location path must be an object.")
        travelers = _clean_list(raw.get("traveler_refs"))
        _assert_allowed(
            travelers,
            allowed_participants,
            "travelling character",
            enforce=enforce_participants,
        )
        stages = _normalize_stages(
            raw.get("stages") or [],
            allowed_locations,
            enforce_locations=enforce_locations,
        )
        if not stages:
            raise ChapterLocationFlowContractError(
                "Each ordered location path requires at least one on-page movement stage."
            )
        destination = _normalize_destination(
            raw.get("destination"),
            allowed_locations,
            enforce_locations=enforce_locations,
        )
        destination_id = _clean(destination.get("location_ref"))
        if destination_id and destination.get("status") == "not_reached":
            if any(
                _clean(stage.get("location_ref")) == destination_id
                and _clean(stage.get("role")) in ARRIVAL_ROLES
                for stage in stages
            ):
                raise ChapterLocationFlowContractError(
                    f'The destination "{destination_id}" cannot also be an arrival stage.'
                )
        ending_positions = [i for i, stage in enumerate(stages) if stage["role"] in ENDING_ROLES]
        if len(ending_positions) > 1:
            raise ChapterLocationFlowContractError("A location path may have only one ending stage.")
        if ending_positions and ending_positions[0] != len(stages) - 1:
            raise ChapterLocationFlowContractError("No movement stage may follow the ending stage.")
        path_id = _clean(raw.get("path_id")) or f"path_{path_index + 1}"
        if path_id in path_ids:
            raise ChapterLocationFlowContractError("location_flow path_id must be unique.")
        path_ids.add(path_id)
        normalized.append(
            {
                "path_id": path_id,
                "traveler_refs": travelers,
                "stages": stages,
                "destination": destination,
            }
        )
    return normalized


def _normalize_stages(
    values: Any,
    allowed_locations: set[str],
    *,
    enforce_locations: bool,
) -> list[dict[str, Any]]:
    if not isinstance(values, list):
        raise ChapterLocationFlowContractError("Location path stages must be an array.")
    normalized: list[dict[str, Any]] = []
    for index, raw in enumerate(values):
        if not isinstance(raw, dict):
            raise ChapterLocationFlowContractError("Each location stage must be an object.")
        location_ref = _clean(raw.get("location_ref"))
        local_label = _clean(raw.get("chapter_local_label"))
        if bool(location_ref) == bool(local_label):
            raise ChapterLocationFlowContractError(
                "A location stage must contain one Canon location or one chapter-local setting."
            )
        _assert_allowed(
            [location_ref] if location_ref else [],
            allowed_locations,
            "stage location",
            enforce=enforce_locations,
        )
        parent_ref = _clean(raw.get("parent_location_ref"))
        if local_label and not parent_ref:
            raise ChapterLocationFlowContractError(
                "A chapter-local setting requires a selected parent location."
            )
        _assert_allowed(
            [parent_ref] if parent_ref else [],
            allowed_locations,
            "parent location",
            enforce=enforce_locations,
        )
        role = _clean(raw.get("role")).casefold()
        if role not in STAGE_ROLES:
            raise ChapterLocationFlowContractError("Location stage role is not supported.")
        normalized.append(
            {
                "location_ref": location_ref,
                "chapter_local_label": local_label,
                "parent_location_ref": parent_ref,
                "role": role,
                "ordinal": index + 1,
            }
        )
    return normalized


def _normalize_destination(
    value: Any,
    allowed_locations: set[str],
    *,
    enforce_locations: bool,
) -> dict[str, str]:
    if value in (None, ""):
        return {"location_ref": "", "status": ""}
    if not isinstance(value, dict):
        raise ChapterLocationFlowContractError("A planned destination must be an object.")
    location_ref = _clean(value.get("location_ref"))
    _assert_allowed(
        [location_ref] if location_ref else [],
        allowed_locations,
        "destination",
        enforce=enforce_locations,
    )
    status = _clean(value.get("status")).casefold()
    if status not in DESTINATION_STATUSES:
        raise ChapterLocationFlowContractError("Destination status is not supported.")
    return {"location_ref": location_ref, "status": status}


def _destination_arrival_conflict(chapter: dict[str, Any], flow: dict[str, Any]) -> dict[str, Any] | None:
    direction = chapter.get("chapter_direction") or {}
    ending = _clean((direction.get("ending_condition") or {}).get("summary"))
    if not ending:
        return None
    labels = {
        _clean(item.get("record_id")): _clean(item.get("label"))
        for item in _selected(chapter, "location")
    }
    for path in flow.get("paths") or []:
        destination = path.get("destination") or {}
        if _clean(destination.get("status")) != "not_reached":
            continue
        destination_id = _clean(destination.get("location_ref"))
        label = labels.get(destination_id, destination_id)
        if not label or not re.search(rf"\b{re.escape(label)}\b", ending, re.IGNORECASE):
            continue
        if not re.search(r"\b(?:arriv\w*|reach\w*|enter\w*|inside|within)\b", ending, re.IGNORECASE):
            continue
        return {
            "category": "location_flow",
            "section": "Location Flow",
            "left_section": "Chapter Development",
            "left_field": "Ending condition",
            "left_value": ending,
            "right_section": "Location Flow",
            "right_field": "Planned destination",
            "right_value": f"{label} — destination not reached",
            "message": f'The ending condition depicts arrival in {label}, but Location Flow says that destination is not reached.',
            "author_action": "Correct the Ending condition or change the planned destination status.",
            "navigation_targets": ["chapter-direction-ending", "chapter-location-use"],
        }
    return None


def _exact_planning_authority_conflict(
    chapter: dict[str, Any],
    story_controls: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Catch exact author-authority contradictions without guessing semantics."""

    direction = chapter.get("chapter_direction") or {}
    candidates: list[tuple[str, str, str, list[str]]] = []
    for field, label, target in (
        ("starting_state", "Starting state", "chapter-direction-starting"),
        ("progression_obligation", "What must advance", "chapter-direction-progression"),
        ("ending_condition", "Ending condition", "chapter-direction-ending"),
    ):
        text = _clean((direction.get(field) or {}).get("summary"))
        if text:
            candidates.append(("Chapter Development", label, text, [target]))
    for section, field, key, target in (
        ("Generation Kickoff", "Kickoff", "generation_kickoff", "chapter-generation-kickoff-section"),
        ("Generation Kickoff", "Chapter objective", "chapter_objective", "chapter-generation-kickoff-section"),
    ):
        text = _clean(chapter.get(key))
        if text:
            candidates.append((section, field, text, [target]))
    for index, beat in enumerate(chapter.get("optional_beats") or [], start=1):
        if not isinstance(beat, dict) or beat.get("enabled") is not True:
            continue
        text = " ".join(
            item for item in (_clean(beat.get("title")), _clean(beat.get("instruction"))) if item
        )
        if text:
            candidates.append(("Optional Chapter Beats", f"Beat {index}", text, ["chapter-optional-beats-section"]))

    authorities: list[tuple[str, str, list[str]]] = []
    for restriction in chapter.get("restrictions") or []:
        normalized = _positive_prohibited_text(restriction)
        if normalized:
            authorities.append(("Optional restrictions", normalized, ["chapter-generation-kickoff-section"]))
    for control in story_controls or []:
        if not isinstance(control, dict):
            continue
        for assertion in control.get("forbidden_assertions") or []:
            normalized = _positive_prohibited_text(assertion)
            if normalized:
                authorities.append(("Story Controls", normalized, ["chapter-story-controls-section"]))

    for left_section, left_field, text, left_targets in candidates:
        normalized_text = _semantic_text(text)
        for right_section, prohibited, right_targets in authorities:
            if prohibited and prohibited in normalized_text:
                return {
                    "category": "planning_authority",
                    "section": "Chapter Plan Consistency Check",
                    "left_section": left_section,
                    "left_field": left_field,
                    "left_value": text,
                    "right_section": right_section,
                    "right_field": "Prohibited assertion",
                    "right_value": prohibited,
                    "message": f"{left_field} directly includes an assertion prohibited by {right_section}.",
                    "author_action": f"Revise {left_field} or change the governing {right_section} authority.",
                    "navigation_targets": [*left_targets, *right_targets],
                }
    return None


def _positive_prohibited_text(value: Any) -> str:
    text = _semantic_text(value)
    text = re.sub(r"^(?:do not|don't|never|avoid|no)\s+", "", text)
    return text.strip()


def _semantic_text(value: Any) -> str:
    text = str(value or "").casefold().replace("’", "'")
    text = re.sub(r"[^a-z0-9'\s]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _selected(chapter: dict[str, Any], record_type: str) -> list[dict[str, Any]]:
    return [
        item
        for item in chapter.get("selected_canon_refs") or []
        if isinstance(item, dict) and _clean(item.get("record_type")).casefold() == record_type
    ]


def _assert_allowed(
    values: list[str],
    allowed: set[str],
    label: str,
    *,
    enforce: bool,
) -> None:
    if not enforce:
        return
    unknown = [value for value in values if value and value not in allowed]
    if unknown:
        raise ChapterLocationFlowContractError(
            f"Unknown {label}: " + ", ".join(unknown)
        )


def _normalize_sources(values: Any) -> list[dict[str, str]]:
    if not isinstance(values, list):
        return []
    result: list[dict[str, str]] = []
    for value in values:
        if not isinstance(value, dict):
            continue
        section = _clean(value.get("section"))
        field = _clean(value.get("field"))
        text = _clean(value.get("text"))
        if section and field:
            result.append({"section": section, "field": field, "text": text})
    return result


def _clean_list(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    result: list[str] = []
    for value in values:
        cleaned = _clean(value)
        if cleaned and cleaned not in result:
            result.append(cleaned)
    return result


def _clean_set(values: Any) -> set[str]:
    return set(_clean_list(values))


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _join_labels(labels: list[str]) -> str:
    if not labels:
        return "Multiple locations"
    if len(labels) == 1:
        return labels[0]
    if len(labels) == 2:
        return f"{labels[0]} and {labels[1]}"
    return ", ".join(labels[:-1]) + f", and {labels[-1]}"
