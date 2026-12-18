from __future__ import annotations

import unittest

from app.services import chapter_location_flow_service


def location(record_id: str, label: str) -> dict:
    return {
        "record_id": record_id,
        "record_type": "location",
        "record_group_id": "locations",
        "label": label,
    }


class ChapterLocationFlowContractTests(unittest.TestCase):
    def test_rejects_unknown_refs_when_no_locations_or_participants_are_selected(self) -> None:
        with self.assertRaisesRegex(
            chapter_location_flow_service.ChapterLocationFlowContractError,
            "Unknown travelling character",
        ):
            chapter_location_flow_service.normalize_location_flow(
                {
                    "mode": "ordered_travel",
                    "author_confirmed": True,
                    "paths": [{
                        "traveler_refs": ["ghost"],
                        "stages": [{"location_ref": "unknown", "role": "end_here"}],
                    }],
                },
                authority={"allowed_location_ids": [], "allowed_participant_ids": []},
            )

    def test_rejects_duplicate_path_ids(self) -> None:
        with self.assertRaisesRegex(
            chapter_location_flow_service.ChapterLocationFlowContractError,
            "path_id must be unique",
        ):
            chapter_location_flow_service.normalize_location_flow(
                {
                    "mode": "ordered_travel",
                    "author_confirmed": True,
                    "paths": [
                        {"path_id": "main", "stages": [{"location_ref": "pollino", "role": "end_here"}]},
                        {"path_id": "main", "stages": [{"location_ref": "rome", "role": "end_here"}]},
                    ],
                },
                authority={"allowed_location_ids": ["pollino", "rome"]},
            )

    def test_rejects_chapter_local_stage_without_selected_parent(self) -> None:
        with self.assertRaisesRegex(
            chapter_location_flow_service.ChapterLocationFlowContractError,
            "chapter-local setting requires a selected parent location",
        ):
            chapter_location_flow_service.normalize_location_flow(
                {
                    "mode": "ordered_travel",
                    "author_confirmed": True,
                    "paths": [{"stages": [{"chapter_local_label": "Roadside shrine", "role": "end_here"}]}],
                },
                authority={"allowed_location_ids": ["pollino"]},
            )

    def test_rejects_reference_only_location_that_is_visited(self) -> None:
        with self.assertRaisesRegex(
            chapter_location_flow_service.ChapterLocationFlowContractError,
            "cannot also be reference only",
        ):
            chapter_location_flow_service.normalize_location_flow(
                {
                    "mode": "ordered_travel",
                    "author_confirmed": True,
                    "paths": [{"stages": [{"location_ref": "pollino", "role": "end_here"}]}],
                    "reference_location_ids": ["pollino"],
                },
                authority={"allowed_location_ids": ["pollino"]},
            )

    def test_rejects_confirmed_flow_that_drops_a_selected_location(self) -> None:
        with self.assertRaisesRegex(
            chapter_location_flow_service.ChapterLocationFlowContractError,
            "must classify every selected location",
        ):
            chapter_location_flow_service.normalize_location_flow(
                {
                    "mode": "ordered_travel",
                    "author_confirmed": True,
                    "paths": [{"stages": [
                        {"location_ref": "pollino", "role": "depart_from"},
                        {"location_ref": "rome", "role": "end_here"},
                    ]}],
                },
                authority={"allowed_location_ids": ["pollino", "rome", "florence"]},
            )

    def test_normalization_drops_unknown_client_fields(self) -> None:
        flow = chapter_location_flow_service.normalize_location_flow(
            {
                "mode": "ordered_travel",
                "author_confirmed": True,
                "injected": "not-authority",
                "paths": [{
                    "path_id": "main",
                    "injected": "not-authority",
                    "stages": [{
                        "location_ref": "pollino",
                        "role": "end_here",
                        "injected": "not-authority",
                    }],
                }],
            },
            authority={"allowed_location_ids": ["pollino"]},
        )
        self.assertNotIn("injected", flow)
        self.assertNotIn("injected", flow["paths"][0])
        self.assertNotIn("injected", flow["paths"][0]["stages"][0])

    def test_unconfirmed_structured_flow_remains_review_not_authority(self) -> None:
        result = chapter_location_flow_service.derive_location_flow(
            chapter={
                "selected_canon_refs": [location("pollino", "Pollino"), location("rome", "Rome")],
                "location_flow": {
                    "mode": "separate_scenes",
                    "author_confirmed": False,
                    "scene_locations": ["pollino", "rome"],
                },
            },
            continuity={},
            story_controls=[],
        )
        self.assertEqual(result["status"], "REVIEW")
        self.assertEqual(result["display_state"], "derived")

    def test_single_parent_requires_no_additional_movement(self) -> None:
        result = chapter_location_flow_service.derive_location_flow(
            chapter={"selected_canon_refs": [location("pollino", "Pollino / Southern Italy")]},
            continuity={},
            story_controls=[],
        )

        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["display_state"], "not_needed")
        self.assertEqual(result["policy_mode"], "single_parent_inherited_sublocations")
        self.assertNotIn("event", result["explanation"].casefold())

    def test_multiple_locations_without_relationship_request_clarification(self) -> None:
        result = chapter_location_flow_service.derive_location_flow(
            chapter={
                "selected_canon_refs": [
                    location("pollino", "Pollino"),
                    location("rome", "Rome"),
                ],
                "assigned_event_refs": [],
                "event_placements": [],
                "generation_kickoff": "",
                "chapter_direction": {},
            },
            continuity={"handoff_summary": "Luca remains in Pollino."},
            story_controls=[],
        )

        self.assertEqual(result["status"], "REVIEW")
        self.assertEqual(result["display_state"], "more_information_needed")
        self.assertEqual(
            result["policy_mode"], "multiple_parent_presence_without_inferred_order"
        )
        rendered = " ".join(
            [result["explanation"], *result["missing_information"]]
        ).casefold()
        self.assertNotIn("event sequence", rendered)
        self.assertNotIn("canon event", rendered)
        self.assertEqual(
            result["navigation_targets"],
            [
                "chapter-location-use",
                "chapter-generation-kickoff-section",
                "chapter-development-section",
            ],
        )

    def test_confirmed_ordered_flow_reuses_selected_ids_and_excludes_destination(self) -> None:
        flow = chapter_location_flow_service.normalize_location_flow(
            {
                "mode": "ordered_travel",
                "author_confirmed": True,
                "paths": [
                    {
                        "path_id": "main",
                        "traveler_refs": ["luca"],
                        "stages": [
                            {"location_ref": "pollino", "role": "depart_from", "ordinal": 1},
                            {
                                "chapter_local_label": "Small village",
                                "parent_location_ref": "pollino",
                                "role": "end_here",
                                "ordinal": 2,
                            },
                        ],
                        "destination": {
                            "location_ref": "rome",
                            "status": "not_reached",
                        },
                    }
                ],
            },
            authority={
                "allowed_location_ids": ["pollino", "rome"],
                "allowed_participant_ids": ["luca"],
                "source_plan_sha256": "plan-1",
                "source_continuity_sha256": "continuity-1",
            },
        )

        self.assertTrue(flow["author_confirmed"])
        self.assertEqual(flow["source_plan_sha256"], "plan-1")
        self.assertEqual(flow["paths"][0]["destination"]["location_ref"], "rome")
        execution = chapter_location_flow_service.execution_projection(flow)
        self.assertEqual(execution["required_location_ids"], ["pollino"])
        self.assertEqual(execution["destination_location_ids"], ["rome"])
        self.assertEqual(execution["policy_mode"], "multiple_parent_explicit_transitions")

    def test_destination_not_reached_cannot_also_be_arrival_stage(self) -> None:
        with self.assertRaisesRegex(
            chapter_location_flow_service.ChapterLocationFlowContractError,
            "cannot also be an arrival stage",
        ):
            chapter_location_flow_service.normalize_location_flow(
                {
                    "mode": "ordered_travel",
                    "author_confirmed": True,
                    "paths": [
                        {
                            "path_id": "main",
                            "traveler_refs": ["luca"],
                            "stages": [
                                {"location_ref": "pollino", "role": "depart_from", "ordinal": 1},
                                {"location_ref": "rome", "role": "arrive_and_end", "ordinal": 2},
                            ],
                            "destination": {
                                "location_ref": "rome",
                                "status": "not_reached",
                            },
                        }
                    ],
                },
                authority={
                    "allowed_location_ids": ["pollino", "rome"],
                    "allowed_participant_ids": ["luca"],
                },
            )

    def test_ordered_travel_rejects_duplicate_only_stage_authority(self) -> None:
        with self.assertRaisesRegex(
            chapter_location_flow_service.ChapterLocationFlowContractError,
            "cannot repeat one location",
        ):
            chapter_location_flow_service.normalize_location_flow(
                {
                    "mode": "ordered_travel",
                    "author_confirmed": True,
                    "paths": [{
                        "stages": [
                            {"location_ref": "pollino", "role": "depart_from"},
                            {"location_ref": "pollino", "role": "end_here"},
                        ]
                    }],
                },
                authority={"allowed_location_ids": ["pollino", "rome"]},
            )

    def test_separate_scenes_do_not_create_travel(self) -> None:
        flow = chapter_location_flow_service.normalize_location_flow(
            {
                "mode": "separate_scenes",
                "author_confirmed": True,
                "scene_locations": ["tribunal", "pub"],
            },
            authority={"allowed_location_ids": ["tribunal", "pub"]},
        )

        execution = chapter_location_flow_service.execution_projection(flow)
        self.assertEqual(
            execution["policy_mode"], "multiple_parent_presence_without_inferred_order"
        )
        self.assertEqual(execution["required_location_ids"], ["tribunal", "pub"])
        self.assertFalse(execution["travel_implied"])

    def test_arrival_is_required_on_page(self) -> None:
        flow = chapter_location_flow_service.normalize_location_flow(
            {
                "mode": "ordered_travel",
                "author_confirmed": True,
                "paths": [{
                    "traveler_refs": ["luca"],
                    "stages": [
                        {"location_ref": "pollino", "role": "depart_from"},
                        {"location_ref": "rome", "role": "arrive_and_end"},
                    ],
                }],
            },
            authority={"allowed_location_ids": ["pollino", "rome"], "allowed_participant_ids": ["luca"]},
        )
        execution = chapter_location_flow_service.execution_projection(flow)
        self.assertEqual(execution["required_location_ids"], ["pollino", "rome"])
        self.assertEqual(execution["destination_location_ids"], [])

    def test_repeated_location_is_preserved_in_path_but_deduped_for_presence(self) -> None:
        flow = chapter_location_flow_service.normalize_location_flow(
            {
                "mode": "ordered_travel",
                "author_confirmed": True,
                "paths": [{"stages": [
                    {"location_ref": "pollino", "role": "start_here"},
                    {"location_ref": "road", "role": "travel_through"},
                    {"location_ref": "pollino", "role": "end_here"},
                ]}],
            },
            authority={"allowed_location_ids": ["pollino", "road"]},
        )
        self.assertEqual(len(flow["paths"][0]["stages"]), 3)
        self.assertEqual(
            chapter_location_flow_service.execution_projection(flow)["required_location_ids"],
            ["pollino", "road"],
        )

    def test_parallel_traveller_paths_remain_separate(self) -> None:
        flow = chapter_location_flow_service.normalize_location_flow(
            {
                "mode": "ordered_travel",
                "author_confirmed": True,
                "paths": [
                    {"path_id": "luca_path", "traveler_refs": ["luca"], "stages": [{"location_ref": "road", "role": "end_here"}]},
                    {"path_id": "farovald_path", "traveler_refs": ["farovald"], "stages": [{"location_ref": "grove", "role": "end_here"}]},
                ],
            },
            authority={"allowed_location_ids": ["road", "grove"], "allowed_participant_ids": ["luca", "farovald"]},
        )
        self.assertEqual([path["path_id"] for path in flow["paths"]], ["luca_path", "farovald_path"])
        self.assertEqual(chapter_location_flow_service.execution_projection(flow)["required_location_ids"], ["road", "grove"])

    def test_chapter_local_stop_does_not_create_new_canon_id(self) -> None:
        flow = chapter_location_flow_service.normalize_location_flow(
            {
                "mode": "ordered_travel",
                "author_confirmed": True,
                "paths": [{"stages": [
                    {"location_ref": "pollino", "role": "depart_from"},
                    {"chapter_local_label": "Roadside shrine", "parent_location_ref": "pollino", "role": "stop_here"},
                    {"location_ref": "road", "role": "end_here"},
                ]}],
            },
            authority={"allowed_location_ids": ["pollino", "road"]},
        )
        execution = chapter_location_flow_service.execution_projection(flow)
        self.assertEqual(execution["required_location_ids"], ["pollino", "road"])
        self.assertEqual(flow["paths"][0]["stages"][1]["chapter_local_label"], "Roadside shrine")

    def test_flashback_location_can_be_reference_only(self) -> None:
        flow = chapter_location_flow_service.normalize_location_flow(
            {
                "mode": "ordered_travel",
                "author_confirmed": True,
                "paths": [{"stages": [{"location_ref": "pollino", "role": "end_here"}]}],
                "reference_location_ids": ["rome"],
            },
            authority={"allowed_location_ids": ["pollino", "rome"]},
        )
        execution = chapter_location_flow_service.execution_projection(flow)
        self.assertEqual(execution["required_location_ids"], ["pollino"])
        self.assertEqual(execution["reference_location_ids"], ["rome"])


if __name__ == "__main__":
    unittest.main()
