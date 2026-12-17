from __future__ import annotations

import unittest

from app.services import book_plan_service, chapter_direction_service


class ChapterDevelopmentLifecycleTests(unittest.TestCase):
    def test_planned_direction_does_not_become_actual_before_continuity(self) -> None:
        book_plan = {
            "active_developments": [
                {"development_id": "route-problem", "actual_state": "continuing"}
            ]
        }
        direction = {
            "development_type": "resolve",
            "primary_development_ref": {
                "kind": "author_development",
                "development_id": "route-problem",
            },
            "ending_condition": {"development_state_after": "resolved"},
        }
        updated = chapter_direction_service.update_development_lifecycle(
            book_plan=book_plan,
            direction=direction,
            continuity_result=None,
        )
        item = updated["active_developments"][0]
        self.assertEqual(item["planned_state"], "resolved")
        self.assertEqual(item["actual_state"], "continuing")
        self.assertEqual(book_plan["active_developments"][0]["actual_state"], "continuing")

    def test_approved_continuity_promotes_actual_state(self) -> None:
        updated = book_plan_service.update_chapter_development_lifecycle(
            book_plan={"active_developments": []},
            direction={
                "development_type": "introduce",
                "primary_development_ref": {
                    "kind": "mystery",
                    "development_id": "roadside-news",
                    "label": "Roadside news",
                },
                "ending_condition": {"development_state_after": "introduced"},
            },
            continuity_result={"status": "PASS", "approved": True, "revision": "9"},
        )
        item = updated["active_developments"][0]
        self.assertEqual(item["planned_state"], "introduced")
        self.assertEqual(item["actual_state"], "introduced")
        self.assertEqual(item["actual_continuity_revision"], "9")


if __name__ == "__main__":
    unittest.main()
