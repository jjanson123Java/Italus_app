from __future__ import annotations

import unittest

from tests.chapter_planning_vnext_live_scenarios import build_scenario_payload


BASE_CHAPTER = {
    "chapter_title": "A Detour For The Flock",
    "chapter_decorator": "classic_flourish",
    "selected_canon_refs": [
        {"record_id": "char-luca", "record_type": "character", "label": "Luca"},
        {"record_id": "loc-uplands", "record_type": "location", "label": "Calabria uplands"},
    ],
    "assigned_event_refs": [],
    "event_placements": [],
    "generation_kickoff": "Open with Luca taking the flock on the longer circuit.",
    "pov": [{"record_id": "char-luca", "record_type": "character", "label": "Luca"}],
    "pov_type": "third_person_omniscient",
    "pov_omniscient_style": "restrained",
    "chapter_objective": "Luca tests a credible ordinary route.",
    "restrictions": ["Do not advance the next protected reveal."],
    "story_control_refs": [],
    "advanced_sequence": [],
    "chapter_development": {"selected_type": "continue", "author_confirmed": True},
    "chapter_direction": {
        "development_type": "continue",
        "starting_state": {"summary": "Luca needs a credible route."},
        "progression_obligation": {"summary": "Test the longer route.", "source_refs": ["chapter_objective"]},
        "ending_condition": {"summary": "Luca proves the route works."},
        "chapter_shape": "continuous_scene",
        "author_confirmed": True,
    },
    "optional_beats": [],
    "include_approved_beats": False,
}

EVENT = {
    "record_id": "evt-news",
    "record_type": "event",
    "label": "Roadside news reaches the valley",
    "source_record_hash": "event-sha",
}
SECOND_LOCATION = {
    "record_id": "loc-grove",
    "record_type": "location",
    "label": "Pollino grove",
    "source_record_hash": "location-sha",
}


class ChapterPlanningVNextLiveScenarioTests(unittest.TestCase):
    def test_new_reveal_controlled_beats_on_projects_event_and_required_beat(self) -> None:
        payload = build_scenario_payload(
            BASE_CHAPTER,
            "new_reveal_beats_on",
            event_ref=EVENT,
            second_location_ref=SECOND_LOCATION,
        )
        self.assertEqual(payload["chapter_development"]["selected_type"], "introduce")
        self.assertEqual(payload["assigned_event_refs"], [EVENT])
        self.assertEqual(payload["event_placements"][0]["event_ref"], EVENT)
        self.assertTrue(payload["include_approved_beats"])
        self.assertTrue(payload["optional_beats"][0]["approved"])
        self.assertTrue(payload["optional_beats"][0]["enabled"])
        self.assertTrue(payload["optional_beats"][0]["required_in_prose"])
        self.assertIn("protected reveal", " ".join(payload["restrictions"]).casefold())

    def test_continuation_no_event_beats_off_removes_event_and_beats(self) -> None:
        payload = build_scenario_payload(BASE_CHAPTER, "continuation_no_event_beats_off")
        self.assertEqual(payload["chapter_direction"]["development_type"], "continue")
        self.assertEqual(payload["chapter_direction"]["chapter_shape"], "continuous_scene")
        self.assertEqual(payload["assigned_event_refs"], [])
        self.assertEqual(payload["event_placements"], [])
        self.assertFalse(payload["include_approved_beats"])

    def test_escalation_projects_escalating_ending_state(self) -> None:
        payload = build_scenario_payload(BASE_CHAPTER, "escalation")
        self.assertEqual(payload["chapter_direction"]["development_type"], "escalate")
        self.assertEqual(
            payload["chapter_direction"]["ending_condition"]["development_state_after"],
            "escalating",
        )

    def test_location_transition_adds_authorized_second_location(self) -> None:
        payload = build_scenario_payload(
            BASE_CHAPTER,
            "location_transition",
            second_location_ref=SECOND_LOCATION,
        )
        self.assertEqual(payload["chapter_direction"]["development_type"], "transition")
        self.assertEqual(payload["chapter_direction"]["chapter_shape"], "transition")
        self.assertIn(SECOND_LOCATION, payload["selected_canon_refs"])

    def test_resolution_projects_resolved_ending_state(self) -> None:
        payload = build_scenario_payload(BASE_CHAPTER, "resolution")
        self.assertEqual(payload["chapter_direction"]["development_type"], "resolve")
        self.assertEqual(
            payload["chapter_direction"]["ending_condition"]["development_state_after"],
            "resolved",
        )


if __name__ == "__main__":
    unittest.main()
