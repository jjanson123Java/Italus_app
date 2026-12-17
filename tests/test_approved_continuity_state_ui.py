from __future__ import annotations

import subprocess
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "frontend" / "js" / "approved-continuity-state.js"


class ApprovedContinuityStateUiTests(unittest.TestCase):
    def test_required_selection_and_accepted_presentation_contract(self) -> None:
        script = r"""
const assert = require('assert');
const state = require(process.argv[1]);

const continuity = {
  allowed_establishments: {
    event_established: [
      { target_ref: 'evt_required', label: 'Required event', required: true },
      { target_ref: 'evt_optional', label: 'Optional event', required: false }
    ],
    reveal_established: [
      { target_ref: 'evt_optional', label: 'Optional reveal', required: false }
    ]
  }
};

assert.deepStrictEqual(
  state.defaultSelection(continuity),
  ['event_established::evt_required'],
  'required events must be selected exactly once while optional reveals stay unchecked'
);
assert.deepStrictEqual(
  state.missingRequired(continuity, []),
  [{ type: 'event_established', target_ref: 'evt_required', label: 'Required event' }],
  'a deselected required event must block continuity commit'
);
assert.deepStrictEqual(
  state.missingRequired(continuity, ['event_established::evt_required']),
  [],
  'the required event selection must satisfy the contract'
);
assert.deepStrictEqual(
  state.defaultSelection({ allowed_establishments: {} }),
  [],
  'a chapter with no planned establishments must permit an empty selection'
);

const presentation = state.acceptedPresentation('accepted_pending_approved_continuity');
assert.strictEqual(presentation.buttonLabel, 'Draft Accepted');
assert.match(presentation.instruction, /Commit Approved Continuity/);
assert.strictEqual(state.acceptedPresentation('candidate_ready'), null);

assert.strictEqual(
  state.reopenDisabled({
    busy: false,
    readOnly: false,
    continuityLocked: true,
    upstreamCorrectionLocked: false,
    reopening: false
  }),
  false,
  'the latest committed chapter must remain reopenable even though continuity locks ordinary editing'
);
assert.strictEqual(
  state.reopenDisabled({
    busy: false,
    readOnly: false,
    continuityLocked: true,
    upstreamCorrectionLocked: true,
    reopening: false
  }),
  true,
  'an active upstream correction must prevent a conflicting reopen cycle'
);
assert.strictEqual(
  state.reopenDisabled({
    busy: false,
    readOnly: true,
    continuityLocked: true,
    upstreamCorrectionLocked: false,
    reopening: false
  }),
  true,
  'a read-only workspace must not offer a mutating reopen action'
);

const refreshed = state.downstreamRefreshPresentation({
  status: 'compiled',
  refreshed_chapters: [{ book_number: 1, chapter_number: 2 }]
});
assert.strictEqual(refreshed.tone, 'success');
assert.match(refreshed.message, /refreshed automatically/);
assert.doesNotMatch(refreshed.message, /internal|sha|commit_id/i);

const review = state.downstreamRefreshPresentation({
  status: 'review_required',
  stopped_at: { book_number: 1, chapter_number: 3 },
  impact: { removed_authority_refs: ['evt_internal'] }
});
assert.strictEqual(review.tone, 'warning');
assert.match(review.message, /Book 1, Chapter 3/);
assert.doesNotMatch(review.message, /evt_internal/);

const recovery = state.downstreamRefreshPresentation({ status: 'error' });
assert.match(recovery.title, /Continuity Saved/);
assert.match(recovery.message, /Retry/);
"""
        completed = subprocess.run(
            ["node", "-e", script, str(MODULE)],
            cwd=ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr or completed.stdout)


if __name__ == "__main__":
    unittest.main()

