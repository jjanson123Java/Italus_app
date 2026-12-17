from __future__ import annotations

import json
from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "frontend" / "js" / "generation-progress.js"


def run_progress_view_model(payload: dict) -> dict:
    script = f"""
const fs = require('fs');
const vm = require('vm');
const sandbox = {{ window: {{}} }};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync({json.dumps(str(MODULE))}, 'utf8'), sandbox);
const result = sandbox.window.ItalusGenerationProgress.viewModel({json.dumps(payload)});
process.stdout.write(JSON.stringify(result));
"""
    completed = subprocess.run(
        ["node", "-e", script], cwd=ROOT, text=True,
        capture_output=True, check=True,
    )
    return json.loads(completed.stdout)


class GenerationProgressUiTests(unittest.TestCase):
    def test_validation_handoff_remains_in_progress_below_one_hundred(self) -> None:
        view = run_progress_view_model({
            "status": "running",
            "overall_percent": 82,
            "progress": {
                "phase": "validation_handoff",
                "author_message": "Italus is starting exact checks and local validation.",
            },
        })

        self.assertTrue(view["visible"])
        self.assertEqual(view["percent"], 82)
        self.assertEqual(view["phase_label"], "Starting validation")

    def test_bounded_repair_progress_is_visible_with_author_message(self) -> None:
        view = run_progress_view_model({
            "status": "running",
            "overall_percent": 72,
            "progress": {
                "phase": "bounded_repair_started",
                "author_message": "Claude is reducing excess similes while preserving the chapter.",
            },
        })

        self.assertTrue(view["visible"])
        self.assertEqual(view["percent"], 72)
        self.assertEqual(view["phase_label"], "Bounded prose repair")
        self.assertIn("reducing excess similes", view["message"])

    def test_completed_generation_reaches_one_hundred_percent(self) -> None:
        view = run_progress_view_model({
            "status": "completed",
            "overall_percent": 100,
            "progress": {"phase": "completed", "author_message": "Generation completed."},
        })

        self.assertTrue(view["visible"])
        self.assertEqual(view["percent"], 100)
        self.assertEqual(view["phase_label"], "Completed")


if __name__ == "__main__":
    unittest.main()
