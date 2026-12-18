from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

from app.api import book_ledger
from app.services import author_voice_store_service
from app.services import book_ledger_service
from app.services import provider_usage_service


ROOT = Path(__file__).resolve().parents[1]


class ChapterPlanningVNextDependencyTests(unittest.TestCase):
    def _before(self) -> dict:
        return {
            "chapter": {
                "revision": 2,
                "content_hash": "before-plan-sha",
                "chapter_planning_vnext": {
                    "unsaved_recommendation": {
                        "recommended_development_type": "continue",
                        "reason": "The prior obligation remains active.",
                        "method": "deterministic",
                        "policy_version": "chapter_direction_policy_v1",
                    }
                },
            }
        }

    def _after(self) -> dict:
        return {
            "chapter": {
                "revision": 3,
                "updated_at": "2026-12-17T12:00:00+00:00",
                "content_hash": "after-plan-sha",
                "chapter_development": {
                    "selected_type": "continue",
                    "author_confirmed": True,
                    "primary_development_ref": {
                        "kind": "author_development",
                        "development_id": "internal-development-id",
                    },
                },
                "chapter_direction": {
                    "development_type": "continue",
                    "author_confirmed": True,
                    "starting_state": {"summary": "Luca continues from the road."},
                    "progression_obligation": {
                        "summary": "He tests the consequence of the news."
                    },
                    "ending_condition": {"summary": "He chooses the longer route."},
                    "chapter_shape": "continuous_scene",
                    "source_plan_sha256": "after-plan-sha",
                    "source_continuity_sha256": "continuity-sha",
                    "policy_version": "chapter_direction_policy_v1",
                    "primary_development_ref": {
                        "kind": "author_development",
                        "development_id": "internal-development-id",
                    },
                },
                "include_approved_beats": True,
                "optional_beats": [
                    {
                        "beat_id": "internal-beat-id",
                        "title": "Test the road",
                        "instruction": "Luca checks whether the route still appears ordinary.",
                        "origin": "italus_suggestion",
                        "approved": True,
                        "enabled": True,
                        "required_in_prose": True,
                        "ordinal": 1,
                    }
                ],
            }
        }

    def test_planning_transition_is_immutable_and_author_facing(self) -> None:
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with mock.patch.object(
                book_ledger_service.project_loader,
                "project_dir",
                return_value=root,
            ):
                result = book_ledger_service.capture_chapter_plan_save(
                    "project-one",
                    book_number=1,
                    chapter_number=4,
                    before=self._before(),
                    after=self._after(),
                )
                self.assertEqual("recorded", result["status"])
                self.assertFalse((root / "usage").exists())
                rows = book_ledger_service.read_planning_history(
                    "project-one", book_number=1, chapter_number=4
                )

            self.assertEqual(1, len(rows))
            row = rows[0]
            self.assertEqual("continue", row["author_selection"]["development_type"])
            self.assertTrue(row["author_selection"]["author_confirmed"])
            self.assertEqual("Test the road", row["beats"][0]["title"])
            self.assertIn("Chapter direction", row["changes"])
            self.assertIn("Optional chapter beats", row["changes"])
            author_view = json.dumps(row, ensure_ascii=False)
            self.assertNotIn("internal-beat-id", author_view)
            self.assertNotIn("internal-development-id", author_view)

            stored = root / "chapter_planning_ledger" / (result["event_key"] + ".json")
            stored.write_text("{}", encoding="utf-8")
            with mock.patch.object(
                book_ledger_service.project_loader,
                "project_dir",
                return_value=root,
            ):
                with self.assertRaisesRegex(ValueError, "integrity"):
                    book_ledger_service.read_planning_history(
                        "project-one", book_number=1, chapter_number=4
                    )

    def test_location_flow_transition_is_recorded_exactly_in_immutable_ledger(self) -> None:
        before = self._before()
        after = self._after()
        before["chapter"]["location_flow"] = {
            "mode": "separate_scenes",
            "scene_locations": ["pollino", "rome"],
            "author_confirmed": True,
        }
        after["chapter"]["location_flow"] = {
            "mode": "ordered_travel",
            "paths": [{
                "path_id": "main",
                "traveler_refs": ["luca"],
                "stages": [
                    {"location_ref": "pollino", "role": "depart_from", "ordinal": 1},
                    {"location_ref": "rome", "role": "arrive_and_end", "ordinal": 2},
                ],
            }],
            "author_confirmed": True,
        }
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with mock.patch.object(book_ledger_service.project_loader, "project_dir", return_value=root):
                result = book_ledger_service.capture_chapter_plan_save(
                    "project-one", book_number=1, chapter_number=4,
                    before=before, after=after,
                )
            stored = json.loads((root / "chapter_planning_ledger" / f"{result['event_key']}.json").read_text(encoding="utf-8"))
        self.assertIn("Location Flow", stored["changes"])
        self.assertEqual(stored["previous_location_flow"]["mode"], "separate_scenes")
        self.assertEqual(stored["location_flow"]["paths"][0]["traveler_refs"], ["luca"])

    def test_continuity_projection_records_effect_without_internal_refs(self) -> None:
        with TemporaryDirectory() as temp:
            root = Path(temp)
            result = {
                "commit": {
                    "book_number": 1,
                    "chapter_number": 3,
                    "commit_id": "commit-internal",
                    "accepted_version_id": "version-internal",
                    "accepted_content_sha256": "accepted-sha",
                    "committed_at": "2026-12-17T13:00:00+00:00",
                },
                "next_chapter_knowledge_refresh": {
                    "status": "review_required",
                    "stopped_at": {"book_number": 1, "chapter_number": 4},
                    "calls_provider": False,
                    "refreshed_chapters": [
                        {
                            "book_number": 1,
                            "chapter_number": 4,
                            "knowledge": {"internal_pack_id": "pack-secret"},
                        }
                    ],
                    "impact": {
                        "status": "REVIEW",
                        "automatic_refresh_allowed": False,
                        "removed_authority_refs": ["event-internal-id"],
                        "author_message": "Review the next chapter before updating its knowledge.",
                        "card": {
                            "title": "Earlier Chapter Correction",
                            "status": "REVIEW",
                            "message": "Review the next chapter.",
                        },
                    },
                },
            }
            with mock.patch.object(
                book_ledger_service.project_loader,
                "project_dir",
                return_value=root,
            ):
                book_ledger_service.capture_continuity_result(
                    "project-one", "generation-internal", result
                )
                rows = book_ledger_service.read_planning_history(
                    "project-one", book_number=1, chapter_number=3
                )

            author_view = json.dumps(rows[0], ensure_ascii=False)
            self.assertIn("Review the next chapter", author_view)
            self.assertNotIn("event-internal-id", author_view)
            self.assertNotIn("pack-secret", author_view)
            self.assertFalse(rows[0]["downstream_refresh"]["calls_provider"])

    def test_private_report_explains_planning_without_internal_ids(self) -> None:
        planning = {
            "event_type": "chapter_plan_saved",
            "chapter_number": 4,
            "recorded_at": "2026-12-17T12:00:00+00:00",
            "recommendation": {
                "recommended_development_type": "continue",
                "reason": "The prior obligation remains active.",
            },
            "author_selection": {"development_type": "continue"},
            "direction": {
                "starting_state": "Luca continues from the road.",
                "progression_obligation": "He tests the news.",
                "ending_condition": "He chooses the longer route.",
            },
            "beats": [
                {
                    "title": "Test the road",
                    "instruction": "Luca tests the route.",
                    "approved": True,
                    "enabled": True,
                }
            ],
        }
        data = {
            "book_title": "The Lightning Tree",
            "name": "Italus",
            "number": 1,
            "chapters": 40,
            "chapter": 4,
            "chapter_titles": {4: "A Detour for the Flock"},
            "chapter_decorators": {},
            "planning_history": [planning],
            "drafts": [
                {
                    "id": "gen-one",
                    "chapter": 4,
                    "version": "version-one",
                    "state": "Working draft",
                    "origin": {"provider": 100},
                    "events": [],
                    "provider": "anthropic",
                    "model": "claude",
                    "created": "2026-12-17T12:30:00+00:00",
                    "sha": "draft-sha",
                }
            ],
            "texts": {"draft-sha": "Draft text."},
            "recorded_cost": {},
            "attempts": [],
            "warnings": [],
        }
        request = book_ledger.ReportRequest(
            number=1,
            chapter=4,
            recipient="General",
            versions={"gen-one": "version-one"},
            private_history=True,
        )
        rows = book_ledger.report_rows(data, request)
        rendered = "\n".join(value for _, value in rows)
        self.assertIn("Chapter planning and continuity", rendered)
        self.assertIn("Test the road", rendered)
        self.assertNotIn("internal", rendered.lower())

    def test_budget_and_author_voice_authority_remain_separate(self) -> None:
        contract = author_voice_store_service.get_author_voice_store_contract()
        self.assertEqual(
            "approved_continuity_only", contract["storage"]["prose_authority"]
        )
        self.assertTrue(contract["authority"]["requires_approved_continuity"])
        self.assertFalse(contract["authority"]["calls_provider"])
        ledger_source = (ROOT / "app/services/book_ledger_service.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("provider_usage_events", ledger_source[: ledger_source.index("def read_book")])

    def test_budget_totals_use_only_real_provider_usage_events(self) -> None:
        with TemporaryDirectory() as temp:
            usage_path = Path(temp) / "provider_usage_events.jsonl"
            rows = [
                {
                    "usage_event_id": "usage-one",
                    "recorded_at": "2026-12-17T10:00:00+00:00",
                    "provider_id": "provider-a",
                    "model_id": "model-one",
                    "generation_id": "generation-one",
                    "actual_cost": "0.125000",
                    "currency": "USD",
                    "operation_kind": "generation",
                    "generation_type": "composition",
                },
                {
                    "usage_event_id": "usage-two",
                    "recorded_at": "2026-12-17T10:01:00+00:00",
                    "provider_id": "provider-b",
                    "model_id": "model-two",
                    "generation_id": "generation-one",
                    "actual_cost": "0.375000",
                    "currency": "USD",
                    "operation_kind": "generation",
                    "generation_type": "editorial",
                },
            ]
            usage_path.write_text(
                "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
            )
            with mock.patch.object(
                provider_usage_service,
                "usage_events_path",
                return_value=usage_path,
            ):
                result = provider_usage_service.read_budget_ledger("project-one")

        self.assertEqual("0.5", result["totals"]["USD"])
        self.assertEqual("0.125", result["calls"][0]["running_cost"])
        self.assertEqual("0.5", result["calls"][1]["running_cost"])
        self.assertEqual("provider-a", result["calls"][0]["provider_id"])
        self.assertEqual("provider-b", result["calls"][1]["provider_id"])

    def test_dependency_matrix_has_direction_authority_at_every_boundary(self) -> None:
        expectations = {
            "Book Plan": (
                "app/services/book_plan_service.py",
                "update_chapter_development_lifecycle",
            ),
            "Chapter Plan": (
                "app/services/chapter_plan_service.py",
                '"include_approved_beats"',
            ),
            "Chapter Knowledge": (
                "app/services/chapter_knowledge_pack_service.py",
                '"chapter_direction_authority"',
            ),
            "Generate": (
                "app/services/generation_knowledge_projection_service.py",
                '"chapter_direction_authority"',
            ),
            "Provider prompt": (
                "app/prompt_builder.py",
                'provider_guardrails["chapter_direction_authority"]',
            ),
            "Validation": (
                "app/services/validation_service.py",
                '"chapter_direction_authority"',
            ),
            "Continuity": (
                "app/services/chapter_continuity_impact_service.py",
                'direction.get("source_continuity_sha256")',
            ),
            "Dashboard and Library": (
                "app/services/workspace_service.py",
                '"chapter_direction_confirmed"',
            ),
            "Book Ledger": (
                "app/services/book_ledger_service.py",
                '"planning_history"',
            ),
            "Budget Ledger": (
                "app/services/provider_usage_service.py",
                "read_budget_ledger",
            ),
            "Author Voice": (
                "app/services/author_voice_store_service.py",
                '"approved_continuity_only"',
            ),
            "Help": (
                "scripts/help/topics.json",
                "Optional Chapter Beats",
            ),
        }
        for name, (relative, marker) in expectations.items():
            with self.subTest(dependency=name):
                source = (ROOT / relative).read_text(encoding="utf-8")
                self.assertIn(marker, source)

    def test_library_help_and_provider_projections_are_connected(self) -> None:
        workspace_service = (ROOT / "app/services/workspace_service.py").read_text(
            encoding="utf-8"
        )
        workspace_ui = (ROOT / "frontend/workspace.js").read_text(encoding="utf-8")
        help_source = (ROOT / "scripts/help/topics.json").read_text(encoding="utf-8")
        ledger_source = (ROOT / "app/services/book_ledger_service.py").read_text(
            encoding="utf-8"
        )
        self.assertIn('"chapter_direction_confirmed"', workspace_service)
        self.assertIn("Chapter Development", workspace_ui)
        self.assertIn("Optional Beats", workspace_ui)
        self.assertIn("They remain off unless you enable them", help_source)
        self.assertIn("chapter_direction_authority_sha256", ledger_source)
        self.assertIn("validator_sidecar_sha256", ledger_source)


if __name__ == "__main__":
    unittest.main()
