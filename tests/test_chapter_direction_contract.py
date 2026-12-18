from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from app.services import chapter_direction_service


class ChapterDirectionContractTests(unittest.TestCase):
    def test_supports_every_author_facing_development_type(self) -> None:
        self.assertEqual(
            chapter_direction_service.DEVELOPMENT_TYPES,
            (
                "introduce",
                "continue",
                "escalate",
                "apex",
                "resolve",
                "aftermath",
                "transition",
            ),
        )

    def test_normalization_preserves_primary_secondary_sources_and_extensions(self) -> None:
        direction = chapter_direction_service.normalize_direction(
            {
                "development_type": "Continue",
                "primary_development_ref": {
                    "kind": "author_development",
                    "development_id": "luca-access",
                    "label": "Luca establishes sustainable access",
                },
                "secondary_development_refs": [
                    {
                        "kind": "mystery",
                        "development_id": "farovald-identity",
                    }
                ],
                "starting_state": {"summary": "Luca leaves Pollino.", "locked": True},
                "progression_obligation": {
                    "summary": "Test the longer route.",
                    "source_refs": ["chapter_objective", "generation_kickoff"],
                },
                "ending_condition": {
                    "summary": "The route proves usable.",
                    "development_state_after": "continuing",
                },
                "chapter_shape": "continuous_scene",
                "unresolved_refs": ["farovald-identity"],
                "author_confirmed": True,
                "future_extension": {"preserve": True},
            },
            authority={
                "source_plan_sha256": "plan-sha",
                "source_continuity_sha256": "continuity-sha",
            },
        )

        self.assertEqual(direction["development_type"], "continue")
        self.assertEqual(direction["primary_development_ref"]["development_id"], "luca-access")
        self.assertEqual(direction["secondary_development_refs"][0]["kind"], "mystery")
        self.assertEqual(
            direction["progression_obligation"]["source_refs"],
            ["chapter_objective", "generation_kickoff"],
        )
        self.assertEqual(direction["source_plan_sha256"], "plan-sha")
        self.assertEqual(direction["source_continuity_sha256"], "continuity-sha")
        self.assertEqual(direction["future_extension"], {"preserve": True})

    def test_recommendation_is_unsaved_and_deterministic(self) -> None:
        recommendation = chapter_direction_service.recommend_development(
            plan={"assigned_event_refs": [], "chapter_objective": "Continue the unresolved route."},
            continuity={"active_developments": [{"development_id": "luca-access"}]},
            book_plan={},
        )
        self.assertEqual(recommendation["recommended_development_type"], "continue")
        self.assertFalse(recommendation["persisted"])
        self.assertEqual(recommendation["method"], "deterministic")

    def test_promoted_feature_defaults_on_and_accepts_explicit_rollback_modes(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(chapter_direction_service.chapter_planning_vnext_state()["mode"], "on")
        with patch.dict(os.environ, {chapter_direction_service.ENV_FEATURE_MODE: "off"}, clear=True):
            self.assertEqual(chapter_direction_service.chapter_planning_vnext_state()["mode"], "off")
        with patch.dict(os.environ, {chapter_direction_service.ENV_FEATURE_MODE: "shadow"}, clear=True):
            self.assertEqual(chapter_direction_service.chapter_planning_vnext_state()["mode"], "shadow")
        with patch.dict(os.environ, {chapter_direction_service.ENV_FEATURE_MODE: "on"}, clear=True):
            self.assertEqual(chapter_direction_service.chapter_planning_vnext_state()["mode"], "on")


if __name__ == "__main__":
    unittest.main()
