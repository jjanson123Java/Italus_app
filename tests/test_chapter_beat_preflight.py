from __future__ import annotations

import unittest

from app.services import chapter_beat_service


class ChapterBeatPreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.authority = {
            "source_plan_sha256": "plan-1",
            "source_continuity_sha256": "continuity-1",
            "allowed_source_refs": [
                "chapter_objective",
                "generation_kickoff",
                "ending_condition",
            ],
            "allowed_participant_ids": ["luca"],
            "allowed_location_ids": ["pollino"],
            "allowed_reveal_ids": ["route-practice"],
        }

    def test_extracts_only_distinct_direction_text_with_exact_sources(self) -> None:
        beats = chapter_beat_service.extract_candidate_beats(
            direction={
                "progression_obligation": {
                    "summary": "Luca tests whether the longer route appears ordinary.",
                    "source_refs": ["chapter_objective"],
                },
                "ending_condition": {
                    "summary": "Luca identifies one practical limitation that remains.",
                    "source_refs": ["ending_condition"],
                },
            },
            authority=self.authority,
        )
        self.assertEqual(len(beats), 2)
        self.assertTrue(all(beat["origin"] == "extracted" for beat in beats))
        self.assertTrue(all(not beat["approved"] for beat in beats))
        self.assertEqual(beats[0]["source_refs"], ["chapter_objective"])
        self.assertEqual(beats[1]["source_refs"], ["ending_condition"])

    def test_thin_or_duplicate_direction_does_not_manufacture_beats(self) -> None:
        thin = chapter_beat_service.extract_candidate_beats(
            direction={"progression_obligation": {"summary": "", "source_refs": []}},
            authority=self.authority,
        )
        duplicate = chapter_beat_service.extract_candidate_beats(
            direction={
                "progression_obligation": {
                    "summary": "Test the route.",
                    "source_refs": ["chapter_objective"],
                },
                "ending_condition": {
                    "summary": "Test the route.",
                    "source_refs": ["chapter_objective"],
                },
            },
            authority=self.authority,
        )
        self.assertEqual(thin, [])
        self.assertEqual(len(duplicate), 1)

    def test_preflight_pass_review_fail_and_stale(self) -> None:
        base = {
            "title": "Test the route",
            "instruction": "Show Luca testing the longer route.",
            "origin": "author",
            "source_refs": ["chapter_objective"],
            "participant_refs": ["luca"],
            "location_refs": ["pollino"],
            "reveal_refs": ["route-practice"],
            "approved": True,
        }
        beat = chapter_beat_service.normalize_beats([base], authority=self.authority)[0]
        self.assertEqual(
            chapter_beat_service.preflight_beats(beats=[beat], authority=self.authority)["status"],
            "PASS",
        )

        suggested = chapter_beat_service.normalize_beats(
            [dict(base, origin="suggested", approved=False)], authority=self.authority
        )[0]
        self.assertEqual(
            chapter_beat_service.preflight_beats(beats=[suggested], authority=self.authority)["status"],
            "REVIEW",
        )

        unauthorized = chapter_beat_service.normalize_beats(
            [dict(base, participant_refs=["farovald"])], authority=self.authority
        )[0]
        self.assertEqual(
            chapter_beat_service.preflight_beats(beats=[unauthorized], authority=self.authority)["status"],
            "FAIL",
        )

        stale_authority = dict(self.authority, source_plan_sha256="plan-2")
        self.assertEqual(
            chapter_beat_service.preflight_beats(beats=[beat], authority=stale_authority)["status"],
            "STALE",
        )

    def test_preflight_rejects_new_canon_event_reveal_location_or_participant(self) -> None:
        for field, value in (
            ("participant_refs", ["new-character"]),
            ("location_refs", ["rome"]),
            ("reveal_refs", ["future-secret"]),
            ("event_refs", ["new-event"]),
        ):
            with self.subTest(field=field):
                authority = dict(self.authority, allowed_event_ids=[])
                beat = chapter_beat_service.normalize_beats(
                    [
                        {
                            "title": "Unauthorized authority",
                            "instruction": "Attempt to introduce authority not in the plan.",
                            "origin": "author",
                            "source_refs": ["chapter_objective"],
                            field: value,
                            "approved": True,
                        }
                    ],
                    authority=self.authority,
                )[0]
                result = chapter_beat_service.preflight_beats(beats=[beat], authority=authority)
                self.assertEqual(result["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
