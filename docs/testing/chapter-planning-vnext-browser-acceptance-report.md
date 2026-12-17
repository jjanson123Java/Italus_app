# Chapter Planning vNext Task 11 Acceptance Report

> Superseded by `chapter-planning-vnext-browser-acceptance-final.md`, which contains
> the completed real-Edge acceptance run and final PASS decision.

Date: 2026-12-17

Branch: `codex/chapter-planning-vnext`

Environment: isolated project data and non-production HTTP ports

Production project and port 8010: not modified by these tests

## Decision

Task 11 is **not complete as a browser-acceptance gate**. The executable HTTP,
Windows, local-engine, compatibility, performance-observation, and rollback checks
described below passed. However, the session's computer-use runtime failed to
initialize (`cua is not defined`), and neither Playwright nor Selenium is installed.
Consequently, real-browser proof for double-click behavior, two simultaneously open
tabs, refresh behavior, keyboard-only operation, touch targets, narrow viewport, and
all visual themes is unavailable. The static UI/accessibility tests are useful
evidence, but the release plan explicitly says they are not a substitute for the
browser HTTP acceptance path.

## Executed author workflow

An isolated copy of `italus-saga` was exercised through the real HTTP routes using
Chapter 2 generation `gen_0cc04f23d413e66b871eb491e37bf010`.

| Workflow operation | Result | Evidence |
|---|---:|---|
| Load editable generation | PASS | HTTP generation-state probe |
| Save corrected text | PASS | Author review HTTP route |
| Save the same benign edit more than once | PASS | Two successful save operations; valid final review JSON |
| Save & Revalidate | PASS | Exact-content receipt `semval_f8b97cb6420273f9d50e155ba76b4a7e` |
| Deliberate speech violation | PASS | `Luca met with Italus who greeted Luca saying good morning Luca.` produced the intended speech restriction FAIL |
| Cross-rule isolation | PASS | Movement and knowledge rules remained PASS |
| Remove violation and revalidate | PASS | Stale speech failure cleared |
| Attempt acceptance after a new unsaved validation state | PASS | HTTP 409 correctly blocked stale acceptance |
| Revalidate and accept exact current text | PASS | State became `accepted_pending_approved_continuity` |
| Commit/reopen/recommit complete browser cycle | NOT EXECUTED | The isolated continuity chain was already approved through Chapter 3; recommitting Chapter 2 was correctly blocked as out of order. A fresh browser cycle remains required. |
| Resume next chapter through browser UI | NOT EXECUTED | Depends on the missing browser cycle above. |

The continuity blocker is correct protection, not a false application result. It does
mean the mandatory Task 11 path has not been demonstrated end to end in one clean
browser scenario.

## Local engine stop and restart

Ollama was stopped by exact listener PID, then the normal isolated Italus server was
started. Startup recovered the local engine and the author-facing engine start API
also returned ready:

- `autostart_attempted: true`
- `autostart_succeeded: true`
- ready model: `gemma3:4b`
- observed context: 131,072 tokens
- Ollama was left running after the test.

Result: **PASS**.

## Double action, two-tab simulation, and Windows contention

The browser itself was unavailable, so the following are HTTP/store-equivalent tests,
not browser-event proof:

- Multiple sequential saves: PASS.
- Stale/double acceptance protection: PASS; the stale attempt returned HTTP 409.
- Twenty-four concurrent writes to the same author-review store: PASS; one valid JSON
  document remained and no temporary file was left behind.
- Windows atomic replace contention: PASS; a simulated first `PermissionError` was
  retried and the write completed.
- Immutable semantic receipt replay and provider idempotency remained covered by the
  Task 10 suite.

## Themes, accessibility, and responsive behavior

Static and DOM-level regression tests passed for:

- planner labels and author-facing help text;
- keyboard-visible semantics represented in markup;
- theme tokens and modal/static UI integration;
- progress and approved-continuity state presentation;
- minimum author control structure used by the planner.

Not demonstrated in a real renderer:

- every theme's actual contrast and focus visibility;
- keyboard traversal order;
- touch target dimensions;
- narrow-viewport wrapping and scrolling;
- real double-click suppression;
- two simultaneously open browser tabs and refresh recovery.

Result: **INCOMPLETE / release-blocking**.

## Performance and storage observations

| Measurement | Observed result |
|---|---:|
| Deterministic full discovery | 279 discovered; 278 assertions passed; 1 explicit retired-experiment skip; 10.704 s |
| Task 11 focused regression | 70 / 70 passed |
| Local corrected-text validation | 24.42 s in the Task 8 live matrix |
| Local speech validation | 415.47 s in the Task 8 live matrix |
| Local reveal validation | 442.39 s in the Task 8 live matrix |
| Isolated live project | 574 files; 55,685,806 bytes |
| Semantic intent/receipt files in isolated project | 19 |
| Final restored tree | 1,232 files; 163,509,289 bytes |

The 7-minute-class local semantic cases are correct but remain a **medium UX risk**.
Progress receipts advanced and no orphan semantic `.tmp` files were found in the
contention checks. A browser-observed progress-bar completion measurement remains
missing.

## Feature-disabled compatibility

Enhanced Chapter Direction and beat data were read with the feature flag disabled.
The current application remained readable, and enhanced data was provider-inert.

Result: **PASS**.

## Rollback and restore

The Task 0 baseline was restored into:

`C:\Users\jajanson\.codex\visualizations\2026\11\20\01a1f9c3-b1c6-7170-a492-3be677f80946\chapter_planning_vnext_task12_restore`

The restore script reported `BASELINE_RESTORE_VERIFIED`, and the clean restored copy
served HTTP 200 on the isolated smoke-test port. Restore evidence is preserved at:

`C:\Users\jajanson\.codex\visualizations\2026\11\20\01a1f9c3-b1c6-7170-a492-3be677f80946\chapter_planning_vnext_baseline_20261216\restore-evidence.json`

Result: **PASS**.

## Gap classification

| Gap | Severity | Reproducibility | Release effect |
|---|---|---|---|
| Browser automation runtime unavailable | Medium | Reproduced in this session | Blocks required browser acceptance |
| Full commit -> reopen -> correct -> recommit -> next-chapter browser cycle not completed | Medium | Deterministic test-environment limitation | Blocks required HTTP/browser acceptance |
| Real theme, keyboard, touch, and narrow-viewport inspection missing | Medium | Follows unavailable renderer | Blocks required UI acceptance |
| Local semantic validation may take 7+ minutes | Medium | Observed in live local matrix | Does not invalidate results, but requires UX acceptance |
| Retired progressive-beat experiment fixture unavailable | Minimal | One explicit skip | Non-gating; experiment is not the shipping path |

## Task 11 conclusion

The backend and HTTP evidence is materially improved and rollback is proven, but Task
11 remains **INCOMPLETE**. Help content was not changed because the plan allows Help
updates only after the final UI and browser workflow pass.
