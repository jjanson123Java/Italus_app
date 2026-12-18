from __future__ import annotations

import unittest

from app.api.routes.project import (
    ChapterPlanDraftRequest,
    _chapter_plan_request_payload,
    _model_to_dict,
)
from app.services import chapter_direction_service
from app.services import chapter_plan_service


class ChapterPlanVNextMigrationTests(unittest.TestCase):
    def test_plan_content_identity_excludes_its_own_derived_authority_hash(self) -> None:
        chapter = {
            "book_number": 1,
            "chapter_number": 4,
            "chapter_development": {
                "selected_type": "continue",
                "author_confirmed": True,
            },
            "chapter_direction": {
                "development_type": "continue",
                "starting_state": {"summary": "Continue from the road."},
                "progression_obligation": {"summary": "Test the longer route."},
                "ending_condition": {"summary": "Choose the next path."},
                "author_confirmed": True,
                "source_plan_sha256": "old-plan-hash",
                "source_continuity_sha256": "continuity-hash",
            },
            "optional_beats": [
                {
                    "beat_id": "beat-one",
                    "title": "Test the road",
                    "instruction": "Luca tests the longer route.",
                    "approved": True,
                    "enabled": True,
                    "source_plan_sha256": "old-plan-hash",
                    "source_continuity_sha256": "continuity-hash",
                    "dependency_hash": "old-dependency-hash",
                }
            ],
            "include_approved_beats": True,
        }
        before = chapter_plan_service._content_hash(chapter)
        chapter["chapter_direction"]["source_plan_sha256"] = before
        chapter["optional_beats"][0]["source_plan_sha256"] = before
        chapter["optional_beats"][0]["dependency_hash"] = "new-dependency-hash"
        self.assertEqual(before, chapter_plan_service._content_hash(chapter))

    def test_existing_request_contains_disabled_additive_defaults(self) -> None:
        payload = _model_to_dict(ChapterPlanDraftRequest())
        self.assertEqual(payload["chapter_development"], {})
        self.assertEqual(payload["chapter_direction"], {})
        self.assertEqual(payload["optional_beats"], [])
        self.assertFalse(payload["include_approved_beats"])
        self.assertEqual(payload["location_flow"], {})

    def test_shadow_recommendation_does_not_mutate_existing_plan(self) -> None:
        plan = {
            "chapter_number": 4,
            "chapter_objective": "Continue the route problem.",
            "custom_existing_field": {"must": "survive"},
        }
        before = dict(plan)
        result = chapter_direction_service.recommend_development(
            plan=plan,
            continuity={"active_developments": [{"development_id": "route"}]},
            book_plan={},
        )
        self.assertEqual(plan, before)
        self.assertFalse(result["persisted"])

    def test_legacy_request_cannot_erase_saved_vnext_fields(self) -> None:
        legacy_payload = _chapter_plan_request_payload(
            ChapterPlanDraftRequest(chapter_objective="Continue the route.")
        )
        self.assertNotIn("chapter_development", legacy_payload)
        self.assertNotIn("chapter_direction", legacy_payload)
        self.assertNotIn("optional_beats", legacy_payload)
        self.assertNotIn("include_approved_beats", legacy_payload)
        self.assertNotIn("location_flow", legacy_payload)

        enhanced_payload = _chapter_plan_request_payload(
            ChapterPlanDraftRequest(
                chapter_development={"selected_type": "continue"},
                include_approved_beats=False,
                location_flow={"mode": "separate_scenes"},
            )
        )
        self.assertEqual(enhanced_payload["chapter_development"]["selected_type"], "continue")
        self.assertIn("include_approved_beats", enhanced_payload)
        self.assertEqual(enhanced_payload["location_flow"]["mode"], "separate_scenes")

    def test_empty_location_flow_does_not_change_legacy_content_identity(self) -> None:
        legacy = chapter_plan_service._empty_chapter(1, 4)
        legacy_hash = chapter_plan_service._content_hash(legacy)
        normalized = dict(legacy)
        normalized["location_flow"] = {}
        self.assertEqual(chapter_plan_service._content_hash(normalized), legacy_hash)

    def test_empty_location_flow_does_not_change_existing_vnext_identity(self) -> None:
        chapter = chapter_plan_service._empty_chapter(1, 4)
        chapter["chapter_development"] = {"selected_type": "continue", "author_confirmed": True}
        chapter["chapter_direction"] = {
            "development_type": "continue",
            "starting_state": {"summary": "Continue from the road."},
            "progression_obligation": {"summary": "Test the route."},
            "ending_condition": {"summary": "Reach the slope."},
            "author_confirmed": True,
        }
        before = chapter_plan_service._content_hash(chapter)
        chapter["location_flow"] = {}
        self.assertEqual(chapter_plan_service._content_hash(chapter), before)

    def test_empty_additive_defaults_do_not_change_legacy_content_identity(self) -> None:
        legacy = chapter_plan_service._empty_chapter(1, 4)
        legacy.update(
            {
                "selected_canon_refs": [{"record_id": "char_luca"}],
                "generation_kickoff": "Continue from the accepted handoff.",
                "chapter_objective": "Advance the route problem.",
            }
        )
        legacy_hash = chapter_plan_service._content_hash(legacy)
        normalized = dict(legacy)
        normalized.update(
            {
                "chapter_development": {},
                "chapter_direction": chapter_direction_service.normalize_direction(
                    {}, authority={}
                ),
                "optional_beats": [],
                "include_approved_beats": False,
            }
        )
        self.assertEqual(chapter_plan_service._content_hash(normalized), legacy_hash)

    def test_normalized_empty_development_does_not_change_legacy_content_identity(self) -> None:
        legacy = chapter_plan_service._empty_chapter(1, 3)
        legacy.update(
            {
                "selected_canon_refs": [{"record_id": "char_luca"}],
                "generation_kickoff": "Open on the roadside news.",
                "chapter_objective": "Advance the public historical event.",
            }
        )
        legacy_hash = chapter_plan_service._content_hash(legacy)
        normalized = dict(legacy)
        normalized["chapter_development"] = {
            "selected_type": "",
            "author_confirmed": False,
            "policy_version": chapter_direction_service.DIRECTION_POLICY_VERSION,
        }
        self.assertEqual(chapter_plan_service._content_hash(normalized), legacy_hash)

    def test_normalized_empty_direction_does_not_change_legacy_content_identity(self) -> None:
        legacy = chapter_plan_service._empty_chapter(1, 3)
        legacy.update(
            {
                "selected_canon_refs": [{"record_id": "char_luca"}],
                "generation_kickoff": "Open on the roadside news.",
                "chapter_objective": "Advance the public historical event.",
            }
        )
        legacy_hash = chapter_plan_service._content_hash(legacy)
        normalized = dict(legacy)
        normalized["chapter_direction"] = {
            "schema_version": "chapter_direction_v1",
            "development_type": "",
            "primary_development_ref": {"kind": "", "development_id": ""},
            "secondary_development_refs": [],
            "starting_state": {"summary": "", "locked": False},
            "progression_obligation": {"summary": "", "source_refs": []},
            "ending_condition": {"summary": "", "development_state_after": ""},
            "chapter_shape": "",
            "unresolved_refs": [],
            "author_confirmed": False,
            "source_plan_sha256": "",
            "source_continuity_sha256": "",
            "policy_version": chapter_direction_service.DIRECTION_POLICY_VERSION,
        }
        self.assertEqual(chapter_plan_service._content_hash(normalized), legacy_hash)


if __name__ == "__main__":
    unittest.main()
