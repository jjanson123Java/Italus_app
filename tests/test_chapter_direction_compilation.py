from __future__ import annotations

import unittest

from app.services import chapter_direction_service


class ChapterDirectionCompilationTests(unittest.TestCase):
    def _compile(self, development_type: str, **overrides):
        plan = {
            "content_hash": "plan-1",
            "chapter_development": {
                "selected_type": development_type,
                "primary_development_ref": {
                    "kind": "author_development",
                    "development_id": "route-problem",
                },
                "author_confirmed": True,
            },
            "chapter_objective": "Advance the route problem through a concrete decision.",
            "generation_kickoff": "Open with Luca testing the longer route.",
            "ending_condition": "Leave Luca with one practical limitation still unresolved.",
            **overrides,
        }
        return chapter_direction_service.compile_direction(
            plan=plan,
            continuity={
                "content_hash": "continuity-1",
                "handoff_summary": "Luca needs a credible ordinary route.",
                "active_developments": [{"development_id": "route-problem"}],
                "source_chapter": {"book_number": 1, "chapter_number": 3},
                "revision": "8",
            },
            book_plan={"primary_arc": "Luca turns observation into durable practice."},
        )

    def test_compiles_all_seven_development_shapes(self) -> None:
        expected_states = {
            "introduce": "introduced",
            "continue": "continuing",
            "escalate": "escalating",
            "apex": "apex",
            "resolve": "resolved",
            "aftermath": "aftermath",
            "transition": "continuing",
        }
        for development_type, state_after in expected_states.items():
            with self.subTest(development_type=development_type):
                direction = self._compile(development_type)
                self.assertEqual(direction["development_type"], development_type)
                self.assertEqual(
                    direction["primary_development_ref"]["development_id"],
                    "route-problem",
                )
                self.assertEqual(
                    direction["ending_condition"]["development_state_after"],
                    state_after,
                )
                self.assertEqual(direction["source_plan_sha256"], "plan-1")
                self.assertEqual(direction["source_continuity_sha256"], "continuity-1")

    def test_continuation_without_new_event_compiles_from_continuity_and_objective(self) -> None:
        direction = self._compile("continue", assigned_event_refs=[], event_placements=[])
        self.assertEqual(direction["starting_state"]["summary"], "Luca needs a credible ordinary route.")
        self.assertIn("Advance the route problem", direction["progression_obligation"]["summary"])
        self.assertEqual(direction["chapter_shape"], "continuous_scene")

    def test_event_objective_is_positive_progression_source(self) -> None:
        direction = self._compile(
            "introduce",
            chapter_objective="",
            event_placements=[
                {
                    "objective": "Show the public news changing Luca's available path.",
                    "position": "opening",
                }
            ],
        )
        self.assertEqual(
            direction["progression_obligation"]["source_refs"],
            ["event_placements[0].objective"],
        )

    def test_characters_and_locations_alone_cannot_invent_progression(self) -> None:
        direction = chapter_direction_service.compile_direction(
            plan={
                "content_hash": "thin-plan",
                "selected_canon_refs": [
                    {"record_type": "character", "record_id": "luca"},
                    {"record_type": "location", "record_id": "pollino"},
                ],
                "chapter_development": {"selected_type": "continue"},
            },
            continuity={"content_hash": "continuity", "handoff_summary": "Luca remains in Pollino."},
            book_plan={},
        )
        result = chapter_direction_service.validate_direction(
            direction,
            authority={"source_plan_sha256": "thin-plan", "source_continuity_sha256": "continuity"},
        )
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("what must advance", " ".join(result["reasons"]).lower())

    def test_validation_distinguishes_pass_review_fail_and_stale(self) -> None:
        direction = self._compile("continue")
        authority = {"source_plan_sha256": "plan-1", "source_continuity_sha256": "continuity-1"}
        self.assertEqual(chapter_direction_service.validate_direction(direction, authority=authority)["status"], "PASS")

        unconfirmed = dict(direction, author_confirmed=False)
        self.assertEqual(chapter_direction_service.validate_direction(unconfirmed, authority=authority)["status"], "REVIEW")

        invalid = dict(direction, progression_obligation={"summary": "", "source_refs": []})
        self.assertEqual(chapter_direction_service.validate_direction(invalid, authority=authority)["status"], "FAIL")

        stale = dict(authority, source_plan_sha256="new-plan")
        self.assertEqual(chapter_direction_service.validate_direction(direction, authority=stale)["status"], "STALE")

    def test_chapter_one_uses_book_authority_without_prior_continuity(self) -> None:
        direction = chapter_direction_service.compile_direction(
            plan={
                "content_hash": "chapter-one-plan",
                "chapter_development": {
                    "selected_type": "introduce",
                    "author_confirmed": True,
                },
                "chapter_objective": "Establish the first observable discrepancy.",
                "ending_condition": "Luca recognizes that the landscape changed.",
            },
            continuity={},
            book_plan={
                "primary_arc": "Luca discovers physical evidence that Italus moved."
            },
        )
        result = chapter_direction_service.validate_direction(
            direction,
            authority={"source_plan_sha256": "chapter-one-plan"},
        )
        self.assertEqual(direction["starting_state"]["summary"], "Luca discovers physical evidence that Italus moved.")
        self.assertEqual(result["status"], "PASS")

    def test_scene_shape_is_independent_of_canon_event_requirement(self) -> None:
        continuous = self._compile("continue", event_placements=[])
        multiple = self._compile(
            "escalate",
            event_placements=[
                {"objective": "First action."},
                {"objective": "Consequence in a second scene."},
            ],
        )
        transition = self._compile("transition", event_placements=[])
        aftermath = self._compile("aftermath", event_placements=[])
        self.assertEqual(continuous["chapter_shape"], "continuous_scene")
        self.assertEqual(multiple["chapter_shape"], "multiple_scenes")
        self.assertEqual(transition["chapter_shape"], "transition")
        self.assertEqual(aftermath["chapter_shape"], "aftermath")

    def test_missing_optional_kickoff_and_restrictions_do_not_block_direction(self) -> None:
        direction = self._compile(
            "continue",
            generation_kickoff="",
            restrictions=[],
        )
        result = chapter_direction_service.validate_direction(
            direction,
            authority={"source_plan_sha256": "plan-1", "source_continuity_sha256": "continuity-1"},
        )
        self.assertEqual(result["status"], "PASS")


if __name__ == "__main__":
    unittest.main()
