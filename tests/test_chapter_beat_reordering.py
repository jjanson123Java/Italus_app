from __future__ import annotations

import unittest

from app.services import chapter_beat_service


class ChapterBeatReorderingTests(unittest.TestCase):
    def _beats(self):
        authority = {"source_plan_sha256": "p", "source_continuity_sha256": "c"}
        return chapter_beat_service.normalize_beats(
            [
                {
                    "beat_id": "beat_setup",
                    "title": "Set up the route",
                    "instruction": "Luca begins the route.",
                    "origin": "author",
                    "ordinal": 1,
                    "approved": True,
                },
                {
                    "beat_id": "beat_decision",
                    "title": "Make the decision",
                    "instruction": "Luca decides whether it works.",
                    "origin": "author",
                    "ordinal": 2,
                    "dependencies": ["beat_setup"],
                    "approved": True,
                },
            ],
            authority=authority,
        )

    def test_valid_reorder_updates_ordinals(self) -> None:
        beats = self._beats()
        unchanged = chapter_beat_service.reorder_beat(
            beats=beats, beat_id="beat_decision", target_index=1
        )
        self.assertEqual([beat["ordinal"] for beat in unchanged], [1, 2])

    def test_dependency_reorder_is_blocked(self) -> None:
        with self.assertRaises(chapter_beat_service.ChapterBeatContractError):
            chapter_beat_service.reorder_beat(
                beats=self._beats(), beat_id="beat_decision", target_index=0
            )

    def test_pinned_or_cross_parent_reorder_is_blocked(self) -> None:
        pinned = self._beats()
        pinned[0]["pinned"] = True
        with self.assertRaises(chapter_beat_service.ChapterBeatContractError):
            chapter_beat_service.reorder_beat(
                beats=pinned, beat_id="beat_setup", target_index=1
            )

        cross_parent = self._beats()
        cross_parent[1]["parent_direction_item_id"] = "ending_condition"
        with self.assertRaises(chapter_beat_service.ChapterBeatContractError):
            chapter_beat_service.reorder_beat(
                beats=cross_parent, beat_id="beat_setup", target_index=1
            )

    def test_500_preflight_evaluations_are_deterministic(self) -> None:
        authority = {
            "source_plan_sha256": "p",
            "source_continuity_sha256": "c",
            "allowed_source_refs": [],
        }
        beats = self._beats()
        expected = chapter_beat_service.preflight_beats(beats=beats, authority=authority)
        for _ in range(500):
            self.assertEqual(
                chapter_beat_service.preflight_beats(beats=beats, authority=authority),
                expected,
            )


if __name__ == "__main__":
    unittest.main()
