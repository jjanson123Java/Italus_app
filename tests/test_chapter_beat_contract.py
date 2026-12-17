from __future__ import annotations

import unittest

from app.services import chapter_beat_service


class ChapterBeatContractTests(unittest.TestCase):
    def test_master_inclusion_is_false_when_no_beats_exist(self) -> None:
        self.assertFalse(
            chapter_beat_service.effective_include_approved_beats(
                requested=True,
                beats=[],
            )
        )
        self.assertTrue(
            chapter_beat_service.effective_include_approved_beats(
                requested=True,
                beats=[{"beat_id": "beat_test"}],
            )
        )

    def test_normalizes_author_extracted_and_suggested_beats(self) -> None:
        authority = {
            "source_plan_sha256": "plan-sha",
            "source_continuity_sha256": "continuity-sha",
        }
        beats = chapter_beat_service.normalize_beats(
            [
                {
                    "title": "Test the route",
                    "instruction": "Show Luca testing the longer route.",
                    "origin": "author",
                    "source_refs": ["chapter_objective"],
                    "approved": True,
                    "required_in_prose": True,
                    "ordinal": 2,
                    "future_extension": "kept",
                },
                {
                    "title": "Observe the flock",
                    "instruction": "Keep the flock in active motion.",
                    "origin": "extracted",
                    "approved": False,
                    "required_in_prose": False,
                    "ordinal": 1,
                },
                {
                    "title": "Encounter friction",
                    "instruction": "Stage a bounded obstacle.",
                    "origin": "suggested",
                    "approved": False,
                    "required_in_prose": False,
                    "ordinal": 3,
                },
            ],
            authority=authority,
        )

        self.assertEqual([beat["origin"] for beat in beats], ["extracted", "author", "suggested"])
        self.assertTrue(beats[1]["required_in_prose"])
        self.assertEqual(beats[1]["future_extension"], "kept")
        self.assertTrue(all(beat["beat_id"].startswith("beat_") for beat in beats))
        self.assertTrue(all(beat["source_plan_sha256"] == "plan-sha" for beat in beats))

    def test_dependency_hash_is_stable_and_authority_sensitive(self) -> None:
        beat = {
            "beat_id": "beat_test",
            "title": "Test the route",
            "instruction": "Show Luca testing the route.",
            "source_refs": ["chapter_objective"],
            "dependencies": ["beat_prior"],
        }
        first = chapter_beat_service.beat_dependency_hash(
            beat=beat,
            authority={"source_plan_sha256": "one", "source_continuity_sha256": "two"},
        )
        second = chapter_beat_service.beat_dependency_hash(
            beat=dict(reversed(list(beat.items()))),
            authority={"source_continuity_sha256": "two", "source_plan_sha256": "one"},
        )
        changed = chapter_beat_service.beat_dependency_hash(
            beat=beat,
            authority={"source_plan_sha256": "changed", "source_continuity_sha256": "two"},
        )
        self.assertEqual(first, second)
        self.assertNotEqual(first, changed)


if __name__ == "__main__":
    unittest.main()
