from __future__ import annotations

import json
import os
from pathlib import Path
import unittest

from app import prompt_builder
from app.projects import project_loader
from app.services import chapter_knowledge_pack_service
from app.services import generation_service


class ChapterDirectionGenerationProjectionTests(unittest.TestCase):
    def _chapter(self, *, beats: list[dict] | None = None, events: list[dict] | None = None) -> dict:
        return {
            "chapter_direction": {
                "schema_version": "chapter_direction_v1",
                "development_type": "continue",
                "primary_development_ref": {
                    "kind": "author_development",
                    "development_id": "route-problem",
                },
                "secondary_development_refs": [],
                "starting_state": {"summary": "Luca needs a credible ordinary route."},
                "progression_obligation": {
                    "summary": "Luca tests whether the longer route appears ordinary.",
                    "source_refs": ["chapter_objective"],
                },
                "ending_condition": {
                    "summary": "Luca identifies one practical limitation.",
                    "development_state_after": "continuing",
                },
                "chapter_shape": "continuous_scene",
                "unresolved_refs": ["route-problem"],
                "author_confirmed": True,
                "source_plan_sha256": "plan-1",
                "source_continuity_sha256": "continuity-1",
                "policy_version": "chapter_direction_policy_v1",
            },
            "optional_beats": beats or [],
            "include_approved_beats": bool(beats),
            "event_placements": events or [],
        }

    def test_continuity_driven_chapter_projects_direction_without_events(self) -> None:
        projected = chapter_knowledge_pack_service.build_chapter_direction_authority(
            self._chapter(),
            source_plan_sha256="plan-1",
            source_continuity_sha256="continuity-1",
        )
        self.assertEqual(projected["chapter_direction"]["development_type"], "continue")
        self.assertEqual(projected["required_beats"], [])
        self.assertEqual(projected["advisory_beats"], [])
        self.assertEqual(projected["active_developments"][0]["development_id"], "route-problem")
        self.assertTrue(projected["authority_dependencies"]["authority_sha256"])

    def test_only_approved_enabled_beats_are_projected(self) -> None:
        beats = [
            {
                "beat_id": "beat-required",
                "title": "Test the route",
                "instruction": "Show Luca testing the longer route.",
                "origin": "author",
                "approved": True,
                "enabled": True,
                "required_in_prose": True,
                "source_refs": ["chapter_objective"],
                "dependencies": [],
                "ordinal": 1,
                "source_plan_sha256": "plan-1",
                "source_continuity_sha256": "continuity-1",
                "dependency_hash": "required-hash",
            },
            {
                "beat_id": "beat-advisory",
                "title": "Notice the cost",
                "instruction": "Let Luca notice the cost of the longer route.",
                "origin": "author",
                "approved": True,
                "enabled": True,
                "required_in_prose": False,
                "source_refs": ["ending_condition"],
                "dependencies": ["beat-required"],
                "ordinal": 2,
                "source_plan_sha256": "plan-1",
                "source_continuity_sha256": "continuity-1",
                "dependency_hash": "advisory-hash",
            },
            {
                "beat_id": "beat-disabled",
                "title": "Disabled",
                "instruction": "This must not reach the provider.",
                "origin": "author",
                "approved": True,
                "enabled": False,
                "required_in_prose": True,
                "source_refs": ["chapter_objective"],
                "dependencies": [],
                "ordinal": 3,
                "source_plan_sha256": "plan-1",
                "source_continuity_sha256": "continuity-1",
                "dependency_hash": "disabled-hash",
            },
        ]
        projected = chapter_knowledge_pack_service.build_chapter_direction_authority(
            self._chapter(beats=beats),
            source_plan_sha256="plan-1",
            source_continuity_sha256="continuity-1",
        )
        self.assertEqual([b["beat_id"] for b in projected["required_beats"]], ["beat-required"])
        self.assertEqual([b["beat_id"] for b in projected["advisory_beats"]], ["beat-advisory"])
        self.assertNotIn("beat-disabled", str(projected))

    def test_master_switch_excludes_individually_enabled_beats(self) -> None:
        beat = {
            "beat_id": "beat-enabled",
            "title": "Authorized encounter",
            "instruction": "Luca hears the travelers before seeing them.",
            "origin": "author",
            "approved": True,
            "enabled": True,
            "required_in_prose": True,
            "source_refs": ["chapter_objective"],
            "dependencies": [],
            "ordinal": 1,
            "source_plan_sha256": "plan-1",
            "source_continuity_sha256": "continuity-1",
            "dependency_hash": "enabled-hash",
        }
        chapter = self._chapter(beats=[beat])
        chapter["include_approved_beats"] = False

        projected = chapter_knowledge_pack_service.build_chapter_direction_authority(
            chapter,
            source_plan_sha256="plan-1",
            source_continuity_sha256="continuity-1",
        )

        self.assertEqual(projected["required_beats"], [])
        self.assertEqual(projected["advisory_beats"], [])

    def test_event_driven_direction_keeps_event_dependency(self) -> None:
        event = {"event_ref": {"record_id": "evt-1", "label": "Roadside news"}}
        projected = chapter_knowledge_pack_service.build_chapter_direction_authority(
            self._chapter(events=[event]),
            source_plan_sha256="plan-1",
            source_continuity_sha256="continuity-1",
        )
        self.assertEqual(projected["authority_dependencies"]["event_ids"], ["evt-1"])

    def test_compatible_recommit_rebinds_derived_authority_without_mutating_plan(self) -> None:
        beat = {
            "beat_id": "beat-required",
            "title": "Test the route",
            "instruction": "Show Luca testing the longer route.",
            "origin": "author",
            "approved": True,
            "enabled": True,
            "required_in_prose": True,
            "source_refs": ["chapter_objective"],
            "dependencies": [],
            "ordinal": 1,
            "source_plan_sha256": "plan-1",
            "source_continuity_sha256": "continuity-1",
            "dependency_hash": "old-hash",
        }
        chapter = self._chapter(beats=[beat])
        projected = chapter_knowledge_pack_service.build_chapter_direction_authority(
            chapter,
            source_plan_sha256="plan-1",
            source_continuity_sha256="continuity-2",
            allow_compatible_continuity_rebind=True,
        )
        self.assertEqual(
            "continuity-2",
            projected["chapter_direction"]["source_continuity_sha256"],
        )
        self.assertEqual(
            "continuity-2",
            projected["required_beats"][0]["source_continuity_sha256"],
        )
        self.assertNotEqual("old-hash", projected["required_beats"][0]["dependency_hash"])
        self.assertEqual(
            "continuity-1",
            chapter["chapter_direction"]["source_continuity_sha256"],
            "the saved author plan must not be rewritten by a derived knowledge refresh",
        )

    def test_provider_prompt_repeats_exact_direction_under_system_and_task_authority(self) -> None:
        authority = chapter_knowledge_pack_service.build_chapter_direction_authority(
            self._chapter(),
            source_plan_sha256="plan-1",
            source_continuity_sha256="continuity-1",
        )
        projection = {
            "authority": "reveal_safe_provider_reference",
            "raw_chapter_knowledge_included": False,
            "chapter_direction_authority": authority,
            "chapter_safe_canon_facts": [],
            "typed_authorized_facts": {
                "claims": [{"claim_id": "claim-1", "subject_id": "luca", "predicate": "is", "object": "present"}]
            },
            "chapter_disclosure_authority": [],
            "story_controls": [],
            "chapter_narrative_brief": {
                "chapter_objective": "Advance the route problem.",
                "generation_kickoff": "Open with Luca testing the route.",
                "chapter_plan_sha256": "plan-1",
            },
            "chapter_execution": {
                "required_participants": [],
                "required_locations": [],
                "required_event_sequence": [],
                "pov_contract": {
                    "configured": True,
                    "pov_type": "third_person_limited",
                    "narrator_scope": "limited",
                    "interior_access": "luca",
                    "head_hopping": False,
                    "omniscient_style": "",
                    "authorized_characters": ["luca"],
                    "prompt_rules": ["Keep interior access with Luca."],
                },
            },
        }
        guardrails = {
            "required_event_sequence": [],
            "required_participants": [],
            "required_locations": [],
            "story_controls": [],
            "pov_contract": {
                "configured": True,
                "pov_type": "third_person_limited",
                "narrator_scope": "limited",
                "interior_access": "luca",
                "head_hopping": False,
                "omniscient_style": "",
                "authorized_characters": ["luca"],
                "prompt_rules": ["Keep interior access with Luca."],
            },
            "hard_prose_metrics": {"word_count": {"minimum": 4000}},
            "full_prose_rulebook": {"sha256": "rules-1", "prompt_text": "Write compliant prose."},
            "provider_safe_constraints": [],
            "chapter_restrictions": [],
            "forbidden_future_knowledge": [],
        }
        prompt = prompt_builder.build_project_local_generation_prompt(
            chapter_knowledge_text=json.dumps(projection),
            generation_guardrails=guardrails,
            target_words=4000,
            word_count_contract={"minimum_words": 4000, "drafting_target_words": 4300},
        )
        self.assertEqual(
            prompt["provider_system"]["generation_guardrails"]["chapter_direction_authority"],
            authority,
        )
        for key in ("chapter_direction", "required_beats", "advisory_beats", "active_developments", "authority_dependencies"):
            self.assertEqual(prompt["generation_task"][key], authority[key])

    def test_generation_target_records_the_exact_direction_authority_hash(self) -> None:
        original_projects_root = os.environ.get("ITALUS_TEST_PROJECTS_ROOT")
        original_feature_flag = os.environ.get("ITALUS_CHAPTER_PLANNING_VNEXT")
        isolated_projects_root = (
            r"C:\Users\jajanson\.codex\visualizations\2026\11\20\01a1f9c3-b1c6-7170-a492-3be677f80946"
            r"\chapter_planning_vnext_live_projects"
        )
        original_loader_root = project_loader.PROJECTS_ROOT
        os.environ["ITALUS_TEST_PROJECTS_ROOT"] = isolated_projects_root
        project_loader.PROJECTS_ROOT = Path(isolated_projects_root)
        os.environ["ITALUS_CHAPTER_PLANNING_VNEXT"] = "on"
        try:
            envelope = generation_service.build_generation_request_envelope(
                "italus-saga", book_number=1, chapter_number=4
            )
        finally:
            if original_projects_root is None:
                os.environ.pop("ITALUS_TEST_PROJECTS_ROOT", None)
            else:
                os.environ["ITALUS_TEST_PROJECTS_ROOT"] = original_projects_root
            project_loader.PROJECTS_ROOT = original_loader_root
            if original_feature_flag is None:
                os.environ.pop("ITALUS_CHAPTER_PLANNING_VNEXT", None)
            else:
                os.environ["ITALUS_CHAPTER_PLANNING_VNEXT"] = original_feature_flag

        expected = envelope["prompt"]["generation_task"]["authority_dependencies"][
            "authority_sha256"
        ]
        self.assertTrue(expected)
        self.assertEqual(
            expected,
            envelope["target_output"]["chapter_direction_authority_sha256"],
        )


if __name__ == "__main__":
    unittest.main()
