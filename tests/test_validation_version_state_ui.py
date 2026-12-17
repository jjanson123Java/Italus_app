from __future__ import annotations

import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "frontend" / "js" / "validation-version-state.js"


class ValidationVersionStateUiTests(unittest.TestCase):
    def _run_node_contract(self) -> None:
        script = r"""
const assert = require('assert');
const state = require(process.argv[1]);

const selected = 'gen_chapter_2';
const validatedVersion = 'review_version_validated';
const acceptedVersion = 'review_version_accept_child';
const contentHash = 'sha256_exact_content';

const validation = {
  generation_id: selected,
  validator_context: {
    current_content_version_id: validatedVersion,
    candidate_content_sha256: contentHash
  }
};

const acceptedReview = {
  generation_id: selected,
  review_state: 'accepted_pending_approved_continuity',
  terminal: true,
  current_version_id: acceptedVersion,
  current_content_sha256: contentHash,
  terminal_event: {
    version_id: acceptedVersion,
    parent_version_ids: [validatedVersion],
    metadata: {
      acceptance_validation: {
        validated_content_version_id: validatedVersion,
        validated_content_sha256: contentHash
      }
    }
  }
};

assert.strictEqual(
  state.isStale({ selectedGenerationId: selected, review: acceptedReview, validation }),
  false,
  'an immutable same-content acceptance child must retain its exact parent validation'
);

const ordinaryMismatch = JSON.parse(JSON.stringify(acceptedReview));
ordinaryMismatch.terminal = false;
ordinaryMismatch.review_state = 'candidate_ready';
ordinaryMismatch.terminal_event = null;
assert.strictEqual(
  state.isStale({ selectedGenerationId: selected, review: ordinaryMismatch, validation }),
  true,
  'an unrelated version mismatch remains stale even when its text hash happens to match'
);

const changedAcceptance = JSON.parse(JSON.stringify(acceptedReview));
changedAcceptance.current_content_sha256 = 'different_content';
assert.strictEqual(
  state.isStale({ selectedGenerationId: selected, review: changedAcceptance, validation }),
  true,
  'acceptance lineage must never excuse a content hash mismatch'
);

const currentReview = {
  generation_id: selected,
  current_version_id: validatedVersion,
  current_content_sha256: contentHash
};
assert.strictEqual(
  state.isStale({ selectedGenerationId: selected, review: currentReview, validation }),
  false,
  'the ordinary exact generation, version, and content match remains current'
);
"""
        completed = subprocess.run(
            ["node", "-e", script, str(MODULE)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)

    def test_acceptance_child_inherits_only_its_exact_parent_validation(self) -> None:
        self._run_node_contract()


if __name__ == "__main__":
    unittest.main()
