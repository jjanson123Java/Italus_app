"""Optional Chapter Beat schema, normalization, and stable dependency hashing."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from typing import Any


BEAT_SCHEMA_VERSION = "chapter_beat_v1"
BEAT_POLICY_VERSION = "chapter_beat_policy_v1"
BEAT_ORIGINS = frozenset({"author", "extracted", "suggested"})


class ChapterBeatContractError(ValueError):
    """Raised when explicit optional-beat data is structurally invalid."""


def effective_include_approved_beats(
    *,
    requested: bool,
    beats: list[dict[str, Any]],
) -> bool:
    """Return true only when the master switch can include an actual beat."""

    return requested is True and isinstance(beats, list) and len(beats) > 0


def normalize_beats(
    values: list[dict[str, Any]],
    *,
    authority: dict[str, Any],
) -> list[dict[str, Any]]:
    if values is None:
        return []
    if not isinstance(values, list):
        raise ChapterBeatContractError("optional_beats must be an array.")
    authority = authority if isinstance(authority, dict) else {}
    normalized: list[tuple[int, int, dict[str, Any]]] = []
    seen_ids: set[str] = set()
    for index, value in enumerate(values):
        if not isinstance(value, dict):
            raise ChapterBeatContractError("optional_beats entries must be objects.")
        beat = deepcopy(value)
        origin = _clean(value.get("origin") or "author").casefold()
        if origin not in BEAT_ORIGINS:
            raise ChapterBeatContractError("Beat origin must be author, extracted, or suggested.")
        title = _clean(value.get("title"))
        instruction = _clean(value.get("instruction"))
        if not title or not instruction:
            raise ChapterBeatContractError("Each beat requires a title and instruction.")
        ordinal = _nonnegative_int(value.get("ordinal"), default=index + 1)
        beat.update(
            {
                "schema_version": BEAT_SCHEMA_VERSION,
                "parent_direction_item_id": _clean(
                    value.get("parent_direction_item_id") or "progression_obligation"
                ),
                "title": title,
                "instruction": instruction,
                "origin": origin,
                "source_refs": _clean_list(value.get("source_refs")),
                "approved": value.get("approved") is True,
                "required_in_prose": value.get("required_in_prose") is True,
                "pinned": value.get("pinned") is True,
                "dependencies": _clean_list(value.get("dependencies")),
                "ordinal": ordinal,
                "source_plan_sha256": _clean(
                    authority.get("source_plan_sha256", value.get("source_plan_sha256"))
                ),
                "source_continuity_sha256": _clean(
                    authority.get(
                        "source_continuity_sha256",
                        value.get("source_continuity_sha256"),
                    )
                ),
                "policy_version": BEAT_POLICY_VERSION,
            }
        )
        beat_id = _clean(value.get("beat_id")) or _derived_beat_id(beat, authority)
        if beat_id in seen_ids:
            raise ChapterBeatContractError(f"Duplicate beat_id: {beat_id}.")
        seen_ids.add(beat_id)
        beat["beat_id"] = beat_id
        beat["dependency_hash"] = beat_dependency_hash(beat=beat, authority=authority)
        normalized.append((ordinal, index, beat))
    return [beat for _, _, beat in sorted(normalized, key=lambda item: (item[0], item[1]))]


def beat_dependency_hash(*, beat: dict[str, Any], authority: dict[str, Any]) -> str:
    if not isinstance(beat, dict):
        raise ChapterBeatContractError("beat must be an object.")
    authority = authority if isinstance(authority, dict) else {}
    payload = {
        "beat_id": _clean(beat.get("beat_id")),
        "parent_direction_item_id": _clean(beat.get("parent_direction_item_id")),
        "title": _clean(beat.get("title")),
        "instruction": _clean(beat.get("instruction")),
        "source_refs": sorted(_clean_list(beat.get("source_refs"))),
        "dependencies": sorted(_clean_list(beat.get("dependencies"))),
        "required_in_prose": beat.get("required_in_prose") is True,
        "source_plan_sha256": _clean(
            authority.get("source_plan_sha256", beat.get("source_plan_sha256"))
        ),
        "source_continuity_sha256": _clean(
            authority.get(
                "source_continuity_sha256",
                beat.get("source_continuity_sha256"),
            )
        ),
        "policy_version": BEAT_POLICY_VERSION,
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def extract_candidate_beats(
    *,
    direction: dict[str, Any],
    authority: dict[str, Any],
    plan: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Extract actionable saved planning text; never invent new story content."""

    if not isinstance(direction, dict):
        raise ChapterBeatContractError("direction must be an object.")
    plan = plan if isinstance(plan, dict) else {}
    candidates: list[dict[str, Any]] = []
    seen_instructions: set[str] = set()
    sections: list[tuple[str, str, str, str, list[str]]] = []

    kickoff = _clean(plan.get("generation_kickoff"))
    if kickoff:
        sections.append(
            (
                "generation_kickoff",
                "Open the chapter as planned",
                kickoff,
                "generation_kickoff",
                ["generation_kickoff"],
            )
        )
    for index, placement in enumerate(plan.get("event_placements") or []):
        if not isinstance(placement, dict):
            continue
        objective = _clean(placement.get("objective"))
        if objective:
            source_ref = f"event_placements[{index}].objective"
            sections.append(
                (
                    source_ref,
                    "Advance the planned event",
                    objective,
                    source_ref,
                    [source_ref],
                )
            )
    objective = _clean(plan.get("chapter_objective"))
    if objective:
        sections.append(
            (
                "chapter_objective",
                "Advance the chapter objective",
                objective,
                "chapter_objective",
                ["chapter_objective"],
            )
        )

    direction_sections = (
        (
            "progression_obligation",
            "Advance the chapter development",
            "chapter_direction.progression_obligation",
        ),
        (
            "ending_condition",
            "Reach the intended chapter ending",
            "chapter_direction.ending_condition",
        ),
    )
    for section_name, title, intrinsic_source_ref in direction_sections:
        section = direction.get(section_name) or {}
        if not isinstance(section, dict):
            continue
        instruction = _clean(section.get("summary"))
        sources = _clean_list(section.get("source_refs")) or [intrinsic_source_ref]
        if instruction:
            sections.append(
                (section_name, title, instruction, intrinsic_source_ref, sources)
            )
        if section_name == "progression_obligation":
            for control in plan.get("resolved_story_controls") or []:
                if not isinstance(control, dict):
                    continue
                control_id = _clean(control.get("control_id"))
                control_instruction = _clean(control.get("instruction"))
                if not control_id or not control_instruction:
                    continue
                control_type = _clean(control.get("control_type")).replace("_", " ")
                sections.append(
                    (
                        f"story_control:{control_id}",
                        "Advance the selected Story Control"
                        + (f" — {control_type}" if control_type else ""),
                        control_instruction,
                        f"story_control:{control_id}",
                        [f"story_control:{control_id}"],
                    )
                )

    for ordinal, (section_name, title, instruction, _source_ref, sources) in enumerate(
        sections, start=1
    ):
        identity = instruction.casefold()
        if not instruction or not sources or identity in seen_instructions:
            continue
        seen_instructions.add(identity)
        candidates.append(
            {
                "parent_direction_item_id": section_name,
                "title": title,
                "instruction": instruction,
                "origin": "extracted",
                "source_refs": sources,
                "approved": False,
                "required_in_prose": False,
                "pinned": False,
                "dependencies": [],
                "ordinal": ordinal,
            }
        )
    return normalize_beats(candidates, authority=authority)


def preflight_beats(
    *,
    beats: list[dict[str, Any]],
    authority: dict[str, Any],
) -> dict[str, Any]:
    """Check beat provenance and structured authority before author approval."""

    if not isinstance(beats, list):
        raise ChapterBeatContractError("beats must be an array.")
    authority = authority if isinstance(authority, dict) else {}
    beat_ids = {
        _clean(beat.get("beat_id"))
        for beat in beats
        if isinstance(beat, dict) and _clean(beat.get("beat_id"))
    }
    results: list[dict[str, Any]] = []
    for beat in beats:
        if not isinstance(beat, dict):
            results.append(
                {"beat_id": "", "status": "FAIL", "reasons": ["Beat data is invalid."]}
            )
            continue
        beat_id = _clean(beat.get("beat_id"))
        stale: list[str] = []
        failures: list[str] = []
        reviews: list[str] = []
        for field, label in (
            ("source_plan_sha256", "Chapter Plan"),
            ("source_continuity_sha256", "Approved Continuity"),
        ):
            expected = _clean(authority.get(field))
            if expected and _clean(beat.get(field)) != expected:
                stale.append(f"{label} authority changed after this beat was created.")

        _check_allowed_refs(
            failures,
            beat=beat,
            beat_field="source_refs",
            authority=authority,
            authority_field="allowed_source_refs",
            label="planning source",
        )
        for beat_field, authority_field, label in (
            ("participant_refs", "allowed_participant_ids", "participant"),
            ("location_refs", "allowed_location_ids", "location"),
            ("reveal_refs", "allowed_reveal_ids", "reveal"),
            ("event_refs", "allowed_event_ids", "event"),
        ):
            _check_allowed_refs(
                failures,
                beat=beat,
                beat_field=beat_field,
                authority=authority,
                authority_field=authority_field,
                label=label,
            )

        missing_dependencies = [
            dependency
            for dependency in _clean_list(beat.get("dependencies"))
            if dependency not in beat_ids
        ]
        if missing_dependencies:
            failures.append(
                "Beat dependencies are missing: " + ", ".join(missing_dependencies) + "."
            )
        if beat_id in set(_clean_list(authority.get("conflicting_beat_ids"))):
            failures.append("The beat conflicts with higher planning authority.")
        if beat.get("approved") is not True:
            reviews.append("The beat has not been approved by the author.")
        if _clean(beat.get("origin")) == "suggested":
            reviews.append("A suggested beat requires explicit author review.")

        if failures:
            status, reasons = "FAIL", failures
        elif stale:
            status, reasons = "STALE", stale
        elif reviews:
            status, reasons = "REVIEW", list(dict.fromkeys(reviews))
        else:
            status, reasons = "PASS", ["The beat is current, authorized, and approved."]
        results.append({"beat_id": beat_id, "status": status, "reasons": reasons})

    precedence = {"PASS": 0, "REVIEW": 1, "STALE": 2, "FAIL": 3}
    overall = max(
        (result["status"] for result in results),
        key=lambda status: precedence[status],
        default="PASS",
    )
    return {"status": overall, "beats": results, "policy_version": BEAT_POLICY_VERSION}


def reorder_beat(
    *,
    beats: list[dict[str, Any]],
    beat_id: str,
    target_index: int,
) -> list[dict[str, Any]]:
    """Reorder within one parent while preserving pinned and dependency constraints."""

    if not isinstance(beats, list):
        raise ChapterBeatContractError("beats must be an array.")
    ordered = deepcopy(beats)
    if not 0 <= int(target_index) < len(ordered):
        raise ChapterBeatContractError("Beat target index is outside the available order.")
    current_index = next(
        (index for index, beat in enumerate(ordered) if _clean(beat.get("beat_id")) == _clean(beat_id)),
        None,
    )
    if current_index is None:
        raise ChapterBeatContractError("Beat was not found.")
    moving = ordered[current_index]
    if moving.get("pinned") is True and current_index != int(target_index):
        raise ChapterBeatContractError("Pinned beats cannot be reordered.")
    target = ordered[int(target_index)]
    if _clean(moving.get("parent_direction_item_id")) != _clean(
        target.get("parent_direction_item_id")
    ):
        raise ChapterBeatContractError("Beats may only move within the same Chapter Direction item.")
    item = ordered.pop(current_index)
    ordered.insert(int(target_index), item)
    positions = {_clean(beat.get("beat_id")): index for index, beat in enumerate(ordered)}
    for beat in ordered:
        current_position = positions.get(_clean(beat.get("beat_id")), -1)
        for dependency in _clean_list(beat.get("dependencies")):
            if dependency not in positions:
                raise ChapterBeatContractError(f"Missing beat dependency: {dependency}.")
            if positions[dependency] >= current_position:
                raise ChapterBeatContractError("A beat cannot move before a required dependency.")
    for index, beat in enumerate(ordered, start=1):
        beat["ordinal"] = index
    return ordered


def _check_allowed_refs(
    failures: list[str],
    *,
    beat: dict[str, Any],
    beat_field: str,
    authority: dict[str, Any],
    authority_field: str,
    label: str,
) -> None:
    if authority_field not in authority:
        return
    allowed = set(_clean_list(authority.get(authority_field)))
    unauthorized = [value for value in _clean_list(beat.get(beat_field)) if value not in allowed]
    if unauthorized:
        failures.append(
            f"Unauthorized {label} reference: " + ", ".join(unauthorized) + "."
        )


def _derived_beat_id(beat: dict[str, Any], authority: dict[str, Any]) -> str:
    payload = {
        "parent": _clean(beat.get("parent_direction_item_id")),
        "title": _clean(beat.get("title")),
        "instruction": _clean(beat.get("instruction")),
        "origin": _clean(beat.get("origin")),
        "source_refs": sorted(_clean_list(beat.get("source_refs"))),
        "authority": {
            "plan": _clean(authority.get("source_plan_sha256")),
            "continuity": _clean(authority.get("source_continuity_sha256")),
        },
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return "beat_" + hashlib.sha256(encoded).hexdigest()[:24]


def _nonnegative_int(value: Any, *, default: int) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError):
        result = default
    if result < 0:
        raise ChapterBeatContractError("Beat ordinal must be zero or greater.")
    return result


def _clean_list(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ChapterBeatContractError("Beat reference lists must be arrays.")
    return list(dict.fromkeys(_clean(item) for item in value if _clean(item)))


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()
