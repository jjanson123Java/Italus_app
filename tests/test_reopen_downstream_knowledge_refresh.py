from __future__ import annotations

import unittest
from unittest import mock

from app.services import approved_continuity_integration_service as integration


class ReopenDownstreamKnowledgeRefreshTests(unittest.TestCase):
    def test_text_only_recommit_refreshes_more_than_one_compatible_chapter(self) -> None:
        downstream = {
            "status": "complete",
            "chapter_direction": {
                "author_confirmed": True,
                "source_continuity_sha256": "continuity-before",
            },
        }
        prior = {
            "accepted_content_sha256": "text-before",
            "established": [],
            "supersession_mode": "text_correction",
            "document_content_hash": "continuity-before",
        }
        current = {
            "accepted_content_sha256": "text-after",
            "established": [],
            "document_content_hash": "continuity-after",
        }
        with (
            mock.patch.object(
                integration.chapter_plan_service,
                "get_chapter",
                side_effect=[{"chapter": dict(downstream)}, {"chapter": dict(downstream)}],
            ),
            mock.patch.object(
                integration.chapter_knowledge_pack_service,
                "compile_chapter_knowledge_pack",
                side_effect=[{"pack_id": "kp2"}, {"pack_id": "kp3"}],
            ) as compile_pack,
            mock.patch.object(integration, "_latest_downstream_draft", return_value=None),
        ):
            result = integration._refresh_compatible_downstream_knowledge(
                "project",
                prior_commit=prior,
                new_commit=current,
                start_book=1,
                start_chapter=2,
                book_count=1,
                chapters_per_book=3,
            )
        self.assertEqual("compiled", result["status"])
        self.assertEqual(2, len(result["refreshed_chapters"]))
        self.assertTrue(all(
            call.kwargs.get("compatible_continuity_refresh") is True
            for call in compile_pack.call_args_list
        ))

    def test_compatible_cascade_refreshes_planned_chapters_without_saving_plans(self) -> None:
        plans = [
            {"chapter": {"book_number": 1, "chapter_number": 2, "status": "complete"}},
            {"chapter": {"book_number": 1, "chapter_number": 3, "status": "complete"}},
        ]
        with (
            mock.patch.object(integration.chapter_plan_service, "get_chapter", side_effect=plans),
            mock.patch.object(integration.chapter_knowledge_pack_service, "compile_chapter_knowledge_pack", side_effect=[{"pack_id": "kp2"}, {"pack_id": "kp3"}]),
            mock.patch.object(integration, "_assess_recommit_impact", side_effect=[{"status": "COMPATIBLE", "automatic_refresh_allowed": True, "card": None}, {"status": "COMPATIBLE", "automatic_refresh_allowed": True, "card": None}]),
            mock.patch.object(integration.chapter_plan_service, "save_chapter", create=True) as save_plan,
        ):
            result = integration._refresh_compatible_downstream_knowledge(
                "project",
                prior_commit={"accepted_content_sha256": "before"},
                new_commit={"accepted_content_sha256": "after"},
                start_book=1,
                start_chapter=2,
                book_count=1,
                chapters_per_book=3,
            )
        self.assertEqual("compiled", result["status"])
        self.assertEqual(2, len(result["refreshed_chapters"]))
        save_plan.assert_not_called()

    def test_cascade_stops_at_first_review_and_preserves_later_data(self) -> None:
        with (
            mock.patch.object(integration.chapter_plan_service, "get_chapter", return_value={"chapter": {"book_number": 1, "chapter_number": 2, "status": "complete"}}),
            mock.patch.object(integration, "_assess_recommit_impact", return_value={"status": "REVIEW", "automatic_refresh_allowed": False, "card": {"card_type": "upstream_continuity_impact"}}),
            mock.patch.object(integration.chapter_knowledge_pack_service, "compile_chapter_knowledge_pack") as compile_pack,
        ):
            result = integration._refresh_compatible_downstream_knowledge(
                "project",
                prior_commit={"accepted_content_sha256": "before"},
                new_commit={"accepted_content_sha256": "after"},
                start_book=1,
                start_chapter=2,
                book_count=1,
                chapters_per_book=4,
            )
        self.assertEqual("review_required", result["status"])
        self.assertEqual(2, result["stopped_at"]["chapter_number"])
        compile_pack.assert_not_called()

    def test_compile_failure_is_retry_safe_and_does_not_roll_back_continuity(self) -> None:
        with (
            mock.patch.object(integration.chapter_plan_service, "get_chapter", return_value={"chapter": {"book_number": 1, "chapter_number": 2, "status": "complete"}}),
            mock.patch.object(integration, "_assess_recommit_impact", return_value={"status": "COMPATIBLE", "automatic_refresh_allowed": True, "card": None}),
            mock.patch.object(integration.chapter_knowledge_pack_service, "compile_chapter_knowledge_pack", side_effect=RuntimeError("disk busy")),
        ):
            result = integration._refresh_compatible_downstream_knowledge(
                "project",
                prior_commit={"accepted_content_sha256": "same"},
                new_commit={"accepted_content_sha256": "same"},
                start_book=1,
                start_chapter=2,
                book_count=1,
                chapters_per_book=2,
            )
        self.assertEqual("error", result["status"])
        self.assertTrue(result["continuity_remains_committed"])
        self.assertTrue(result["retry_is_safe"])


if __name__ == "__main__":
    unittest.main()
