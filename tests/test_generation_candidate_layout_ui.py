from __future__ import annotations

import json
from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "frontend" / "js" / "generation-candidate-view.js"


def render_candidate(payload: dict) -> str:
    script = f"""
const fs = require('fs');
const vm = require('vm');
const sandbox = {{ window: {{}} }};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync({json.dumps(str(MODULE))}, 'utf8'), sandbox);
const escapeHtml = (value) => String(value ?? '')
  .replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')
  .replaceAll('"', '&quot;').replaceAll("'", '&#039;');
const result = sandbox.window.ItalusGenerationCandidate.render(
  {json.dumps(payload)},
  {{ escapeHtml, formatNumber: (value) => Number(value || 0).toLocaleString('en-US') }}
);
process.stdout.write(result);
"""
    completed = subprocess.run(
        ["node", "-e", script], cwd=ROOT, text=True,
        capture_output=True, check=True,
    )
    return completed.stdout


class GenerationCandidateLayoutUiTests(unittest.TestCase):
    def test_metadata_and_returned_prose_render_in_separate_contained_cards(self) -> None:
        markup = render_candidate({
            "generation_id": "gen_" + ("a" * 64),
            "provider": {"provider_id": "anthropic", "model_id": "claude-sonnet-5"},
            "usage": {
                "actual_input_tokens": 19934,
                "actual_output_tokens": 6098,
                "actual_cost": "0.100848",
                "currency": "USD",
            },
            "draft": {"text": "First paragraph with <unsafe> text.\n\nSecond paragraph."},
            "review_preparing": False,
        })

        self.assertEqual(markup.count('class="workspace-generation-summary-card"'), 1)
        self.assertEqual(markup.count('class="workspace-generation-prose-card"'), 1)
        self.assertIn('class="workspace-generation-metadata"', markup)
        self.assertIn('class="workspace-generation-prose-text"', markup)
        self.assertIn("First paragraph with &lt;unsafe&gt; text.\n\nSecond paragraph.", markup)
        self.assertLess(
            markup.index('class="workspace-generation-summary-card"'),
            markup.index('class="workspace-generation-prose-card"'),
        )
        self.assertIn("Open Validation &amp; Review", markup)


if __name__ == "__main__":
    unittest.main()
