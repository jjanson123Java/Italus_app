"""Author-like Chapter Planning vNext payloads for live acceptance only."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


REQUEST_FIELDS = (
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
)


def build_scenario_payload(
    chapter: dict[str, Any],
    scenario: str,
    *,
    event_ref: dict[str, Any] | None = None,
    second_location_ref: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = {field: deepcopy(chapter.get(field)) for field in REQUEST_FIELDS}
    payload["selected_canon_refs"] = list(payload.get("selected_canon_refs") or [])
    payload["assigned_event_refs"] = []
    payload["event_placements"] = []
    payload["optional_beats"] = []
    payload["include_approved_beats"] = False

    definitions = {
        "continuation_no_event_beats_off": (
            "continue",
            "continuous_scene",
            "Luca tests the longer ordinary grazing circuit without repeating an earlier event.",
            "Luca proves the route can conceal his approach while the larger mystery remains open.",
            "continuing",
        ),
        "new_reveal_beats_on": (
            "introduce",
            "multiple_scenes",
            "Introduce the authorized roadside news while preserving every protected reveal boundary.",
            "The public news is established without advancing the protected Farovald disclosure.",
            "introduced",
        ),
        "escalation": (
            "escalate",
            "continuous_scene",
            "Increase the practical cost of Luca's route when another observer notices the flock's detour.",
            "Luca retains the route but understands that its concealment value is deteriorating.",
            "escalating",
        ),
        "location_transition": (
            "transition",
            "transition",
            "Move Luca from the Calabria uplands into the Pollino grove through continuous physical travel.",
            "Luca reaches the grove with location continuity explicit and no unexplained jump.",
            "continuing",
        ),
        "resolution": (
            "resolve",
            "continuous_scene",
            "Resolve whether the longer flock route can serve as Luca's ordinary cover.",
            "Luca adopts the route as a workable cover while leaving the tree mystery unresolved.",
            "resolved",
        ),
        "stationary_location": (
            "continue",
            "continuous_scene",
            "Keep Luca within the selected Calabria uplands location while he tests the ordinary grazing circuit.",
            "Luca completes the circuit without leaving the selected parent location.",
            "continuing",
        ),
        "ordered_location_travel": (
            "transition",
            "transition",
            "Move Luca from the Calabria uplands to the selected mountain road in explicit physical order.",
            "Luca reaches the mountain road without an unexplained location jump.",
            "continuing",
        ),
    }
    if scenario not in definitions:
        raise ValueError(f"Unknown live Chapter Planning scenario: {scenario}")
    development_type, shape, obligation, ending, state_after = definitions[scenario]
    primary_ref = {
        "kind": "author_development",
        "development_id": "live-" + scenario.replace("_", "-"),
        "label": scenario.replace("_", " ").title(),
    }
    payload["chapter_development"] = {
        "selected_type": development_type,
        "author_confirmed": True,
        "primary_development_ref": primary_ref,
    }
    payload["chapter_direction"] = {
        "development_type": development_type,
        "primary_development_ref": primary_ref,
        "secondary_development_refs": [],
        "starting_state": {
            "summary": "Luca begins from the accepted Chapter 3 handoff in the Calabria uplands.",
            "locked": True,
        },
        "progression_obligation": {
            "summary": obligation,
            "source_refs": ["chapter_objective", "generation_kickoff"],
        },
        "ending_condition": {
            "summary": ending,
            "development_state_after": state_after,
        },
        "chapter_shape": shape,
        "unresolved_refs": [primary_ref["development_id"]],
        "author_confirmed": True,
    }
    payload["chapter_objective"] = obligation
    payload["generation_kickoff"] = "Open in immediate action. " + obligation

    selected_locations = [
        item for item in payload["selected_canon_refs"]
        if str(item.get("kind") or item.get("record_type") or "").lower() == "location"
    ]
    if scenario == "stationary_location" and selected_locations:
        keep_id = str(selected_locations[0].get("record_id") or "")
        payload["selected_canon_refs"] = [
            item for item in payload["selected_canon_refs"]
            if str(item.get("kind") or item.get("record_type") or "").lower() != "location"
            or str(item.get("record_id") or "") == keep_id
        ]
        payload["location_flow"] = {}

    if scenario == "new_reveal_beats_on":
        if not event_ref:
            raise ValueError("new_reveal_beats_on requires an authorized event_ref")
        if event_ref not in payload["selected_canon_refs"]:
            payload["selected_canon_refs"].append(deepcopy(event_ref))
        payload["assigned_event_refs"] = [deepcopy(event_ref)]
        payload["event_placements"] = [
            {
                "event_ref": deepcopy(event_ref),
                "position": "opening",
                "relationship_to_anchor": "",
                "anchor_event_ref": None,
                "chapter_role": "historical_anchor",
                "objective": obligation,
                "ordinal": 0,
            }
        ]
        payload["optional_beats"] = [
            {
                "title": "Establish the authorized news",
                "instruction": "Show the public news reaching Luca without exposing any protected identity or mechanism.",
                "origin": "author",
                "approved": True,
                "enabled": True,
                "required_in_prose": True,
                "pinned": True,
                "parent_direction_item_id": "progression_obligation",
                "source_refs": ["chapter_objective"],
                "dependencies": [],
                "ordinal": 1,
            }
        ]
        payload["include_approved_beats"] = True

    if scenario in {"location_transition", "ordered_location_travel"}:
        if not second_location_ref:
            raise ValueError(f"{scenario} requires an authorized second_location_ref")
        second_id = str(second_location_ref.get("record_id") or "")
        payload["selected_canon_refs"] = [
            item for item in payload["selected_canon_refs"]
            if str(item.get("record_id") or "") != second_id
        ]
        payload["selected_canon_refs"].append(deepcopy(second_location_ref))
        if scenario == "ordered_location_travel":
            all_locations = [
                item for item in payload["selected_canon_refs"]
                if str(item.get("kind") or item.get("record_type") or "").lower() == "location"
            ]
            if len(all_locations) < 2:
                raise ValueError("ordered_location_travel requires two selected locations")
            origin = next(
                (item for item in all_locations if str(item.get("record_id") or "") != second_id),
                None,
            )
            if origin is None:
                raise ValueError("ordered_location_travel requires a distinct origin location")
            payload["location_flow"] = {
                "mode": "ordered_travel",
                "author_confirmed": True,
                "paths": [{
                    "path_id": "main",
                    "traveler_refs": [],
                    "stages": [
                        {"location_ref": origin["record_id"], "role": "depart_from", "ordinal": 1},
                        {"location_ref": second_id, "role": "end_here", "ordinal": 2},
                    ],
                    "destination": {"location_ref": "", "status": ""},
                }],
                "scene_locations": [],
                "reference_location_ids": [],
            }

    return payload
