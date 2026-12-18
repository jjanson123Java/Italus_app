from __future__ import annotations

import unittest

from app.services import chapter_location_flow_service


class ChapterPlanConsistencyTests(unittest.TestCase):
    def test_direction_cannot_repeat_an_exact_forbidden_story_assertion(self) -> None:
        result = chapter_location_flow_service.check_plan_consistency(
            chapter={
                "selected_canon_refs": [],
                "chapter_direction": {
                    "author_confirmed": True,
                    "ending_condition": {"summary": "Farovald's exact age is revealed."},
                },
            },
            continuity={},
            story_controls=[{
                "control_id": "age-boundary",
                "forbidden_assertions": ["Farovald's exact age is revealed."],
            }],
        )
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["cards"][0]["left_section"], "Chapter Development")
        self.assertEqual(result["cards"][0]["right_section"], "Story Controls")

    def test_enabled_beat_cannot_repeat_an_exact_optional_restriction(self) -> None:
        result = chapter_location_flow_service.check_plan_consistency(
            chapter={
                "selected_canon_refs": [],
                "restrictions": ["Do not bring Farovald onstage."],
                "optional_beats": [{
                    "title": "Farovald arrives",
                    "instruction": "Bring Farovald onstage.",
                    "enabled": True,
                    "approved": True,
                }],
            },
            continuity={},
            story_controls=[],
        )
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["cards"][0]["left_section"], "Optional Chapter Beats")
        self.assertEqual(result["cards"][0]["right_section"], "Optional restrictions")
    def test_stale_confirmed_flow_identifies_changed_plan(self) -> None:
        result = chapter_location_flow_service.check_plan_consistency(
            chapter={
                "content_hash": "plan-new",
                "location_flow": {
                    "mode": "separate_scenes",
                    "author_confirmed": True,
                    "scene_locations": ["pollino", "rome"],
                    "source_plan_sha256": "plan-old",
                    "source_continuity_sha256": "continuity-1",
                },
                "selected_canon_refs": [
                    {"record_id": "pollino", "record_type": "location", "label": "Pollino"},
                    {"record_id": "rome", "record_type": "location", "label": "Rome"},
                ],
            },
            continuity={"content_hash": "continuity-1"},
            story_controls=[],
        )

        self.assertEqual(result["status"], "STALE")
        self.assertEqual(result["cards"][0]["section"], "Location Flow")
        self.assertIn("Save Chapter Plan", result["cards"][0]["author_action"])

    def test_conflict_card_names_exact_sections_and_navigation(self) -> None:
        result = chapter_location_flow_service.check_plan_consistency(
            chapter={
                "content_hash": "plan-1",
                "selected_canon_refs": [
                    {"record_id": "pollino", "record_type": "location", "label": "Pollino"},
                    {"record_id": "road", "record_type": "location", "label": "Road"},
                    {"record_id": "rome", "record_type": "location", "label": "Rome"},
                ],
                "chapter_direction": {
                    "ending_condition": {"summary": "Luca enters Rome before dusk."}
                },
                "location_flow": {
                    "mode": "ordered_travel",
                    "author_confirmed": True,
                    "source_plan_sha256": "plan-1",
                    "paths": [
                        {
                            "path_id": "main",
                            "stages": [
                                {"location_ref": "pollino", "role": "depart_from", "ordinal": 1},
                                {"location_ref": "road", "role": "end_here", "ordinal": 2},
                            ],
                            "destination": {"location_ref": "rome", "status": "not_reached"},
                        }
                    ],
                },
            },
            continuity={},
            story_controls=[],
        )

        self.assertEqual(result["status"], "FAIL")
        card = result["cards"][0]
        self.assertEqual(card["left_section"], "Chapter Development")
        self.assertEqual(card["left_field"], "Ending condition")
        self.assertEqual(card["right_section"], "Location Flow")
        self.assertEqual(card["right_field"], "Planned destination")
        self.assertEqual(
            card["navigation_targets"],
            ["chapter-direction-ending", "chapter-location-use"],
        )


if __name__ == "__main__":
    unittest.main()
