from __future__ import annotations

import json
import subprocess
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "frontend" / "js" / "validation-card-details.js"
WORKSPACE = (ROOT / "frontend" / "workspace.js").read_text(encoding="utf-8")


def _describe(item: dict, method: str) -> dict | None:
    script = """
const details = require(process.argv[1]);
const item = JSON.parse(process.argv[2]);
process.stdout.write(JSON.stringify(details[process.argv[3]](item)));
"""
    completed = subprocess.run(
        ["node", "-e", script, str(MODULE), json.dumps(item), method],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return json.loads(completed.stdout)


class ChapterDirectionValidationUiTests(unittest.TestCase):
    def _card(self, status: str) -> dict:
        return {
            "status": status,
            "rule_type": "CHAPTER_DIRECTION",
            "parameters": {
                "development_type": "continue",
                "components": [
                    {
                        "component_id": "direction_progression",
                        "component_type": "progression",
                        "author_label": "What advanced",
                        "requirement": "Luca tests the longer route.",
                    },
                    {
                        "component_id": "beat-route",
                        "component_type": "required_beat",
                        "author_label": "Required beat: Test the longer route",
                        "requirement": "Show Luca testing the longer route.",
                    },
                ],
            },
            "details": {
                "component_results": [
                    {
                        "component_id": "beat-route",
                        "author_label": "Required beat: Test the longer route",
                        "status": status,
                        "evidence": ["Luca took the longer road around the ridge."],
                    }
                ]
            },
        }

    def test_pass_and_review_show_expandable_author_facing_components(self) -> None:
        passed = _describe(self._card("PASS"), "describePass")
        review = _describe(self._card("REVIEW"), "describeReview")
        self.assertEqual(passed["summary"], "Chapter Direction details")
        self.assertEqual(passed["rows"][0]["label"], "Development")
        self.assertIn("Required beat: Test the longer route", json.dumps(passed))
        self.assertEqual(review["summary"], "What to review")
        self.assertIn("Luca took the longer road", json.dumps(review))
        self.assertNotIn("beat-route", json.dumps(passed))
        self.assertNotIn("beat-route", json.dumps(review))

    def test_workspace_groups_chapter_direction_as_one_card(self) -> None:
        self.assertIn("CHAPTER_DIRECTION", WORKSPACE)
        self.assertIn("chapter_direction", WORKSPACE)


if __name__ == "__main__":
    unittest.main()
