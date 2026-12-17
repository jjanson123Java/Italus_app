# Chapter Planning vNext Task 11 Browser Acceptance — Final

Date: 2026-12-17  
Branch: `codex/chapter-planning-vnext`  
Environment: visible Microsoft Edge, isolated project data, local port 8012. Production port 8010 was not modified.

## Decision

Task 11 is **COMPLETE — PASS**. Required browser, local-engine, Windows-contention,
compatibility, performance-observation, and rollback scenarios passed 100%.

## Real browser coverage

Visible Edge demonstrated:

- original, science-fiction, mystery, and fantasy themes;
- keyboard activation, focusable controls, and controls at least 44 pixels high;
- 390 × 844 layout without horizontal overflow;
- real double-click suppression, refresh recovery, and two simultaneous tabs;
- reopen, benign correction, Save, Save & Revalidate, Accept Draft, recommit Approved
  Continuity, and next-chapter resume;
- Chapter 4 knowledge review after the earlier-chapter correction;
- readiness, live provider generation, two provider passes, local validation, and completion.

The reopen-button defect found by Edge was corrected so Approved Continuity remains
locked for ordinary editing while the documented reopen action stays available.

## Live provider and validator result

Generation: `gen_8c4aefad476552d161cbc75f2612b39d`

| Check | Result |
|---|---:|
| Readiness | HTTP 200 |
| Anthropic composition pass | completed / `end_turn` |
| Anthropic editorial pass | completed / `end_turn` |
| Selected pass | editorial |
| Final word count | 4,381 |
| Minimum | 4,000 |
| Quality gate | PASS |
| Local semantic batches | 26 / 26 |
| Semantic cards | 16 PASS; 0 non-PASS |
| Semantic receipt | `semval_a94d83e876846beb635264da5fb4b03e` |
| New live cost | USD 0.236174 |

The browser exposed a progress sequencing defect: provider completion briefly showed
100% before local validation began at 90%. The endpoint now holds at 82% during the
handoff and reaches 100% only after semantic completion or the owning POST completes.

## Continuity and downstream knowledge

- Chapter 3 reopened without deleting its prior commit.
- A benign edit produced a new exact-content local receipt.
- Acceptance persisted across browser restart.
- The required event remained selected and recommitted.
- Because Chapter 4 already had an older provider draft, Italus preserved it and
  required author review instead of silently rebuilding its authority.
- The author path prepared current Chapter 4 Knowledge and readiness passed.

## Windows and two-tab resilience

Edge uncovered a concurrent workspace-position write collision (`WinError 5`).
Workspace writes now use a per-file lock and bounded retry.

- deterministic transient-lock regression: PASS;
- two visible Edge tabs;
- 40 concurrent saves;
- 40 HTTP 200 responses;
- no malformed JSON, orphan temporary file, or HTTP 500.

## Ollama recovery

The exact Ollama process on port 11434 was stopped. Edge showed **NOT READY**. The
Settings → Engine start control restarted Ollama, verified `gemma3:4b`, and returned
to **READY**. Ollama was left running.

## Compatibility, rollback, and performance

- Feature disabled: PASS; enhanced data remains readable and provider-inert.
- Baseline restore: PASS into `chapter_planning_vnext_task12_restore_final`.
- Restored server: HTTP 200 on port 18012.
- Full discovery: 283 discovered; 282 executed and passed; one explicit retired,
  non-shipping experiment skipped.
- Long local semantic batches remain a medium UX latency risk, not a correctness or
  data-integrity failure. Progress remained responsive and preserved completed batches.

## Conclusion

Task 11 passes. No required browser scenario remains unresolved.
