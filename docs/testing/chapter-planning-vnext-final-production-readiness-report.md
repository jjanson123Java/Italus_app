# Chapter Planning vNext Final Production-Readiness Report

> Superseded by `chapter-planning-vnext-production-readiness-final.md`, which records
> the completed Task 11/12 evidence and controlled-promotion decision.

Date: 2026-12-17

Branch: `codex/chapter-planning-vnext`

Last committed revision entering Task 11: `3470c97`

Feature default: off

Decision authority: Task 12

## Explicit release decision

# NOT PRODUCTION READY

The mandatory release gate requires 100% of required HTTP/browser acceptance and zero
unresolved required scenarios. Real-browser acceptance and the complete continuity
reopen/recommit/resume cycle remain unresolved. These failures are not averaged away
by the passing deterministic, provider, local-model, HTTP-equivalent, Windows, or
restore checks.

No Chapter Planning vNext code should be promoted to the known-working production
application. It remains isolated on `codex/chapter-planning-vnext`, with the feature
default off.

## Aggregate evidence

| Layer | Numerator / denominator | Result | Version or identity | Evidence |
|---|---:|---:|---|---|
| Deterministic semantic fixture repeatability | 650 / 650 | 100% PASS | v142 matrix | `chapter-planning-vnext-local-matrix-report.md` |
| Broad Task 8 regression | 160 / 160 | 100% PASS | local/Gemma architecture | local matrix report |
| Corrected live local author scenarios | 6 / 6 | 100% PASS | Ollama / Gemma | local matrix report |
| Task 9 dependency regressions | 54 / 54 | 100% PASS | planner dependencies | dependency report |
| Corrected provider generation scenarios | 5 / 5 | 100% PASS | Anthropic / `claude-sonnet-5` | live provider report |
| All provider generation attempts | 5 / 8 | 62.5% first/attempt-level PASS | immutable provider receipts | live provider report |
| Corrected provider semantic escalation rules | 17 / 17 | 100% PASS | Anthropic / `claude-sonnet-5` | `semval_042720174ad722d0564683b089be79f9` |
| Task 11 focused regressions | 70 / 70 | 100% PASS | v143 compound-stability policy included | current branch test run |
| Complete unittest discovery assertions | 278 / 278 executed | 100% PASS | 279 discovered; 1 explicit skip | final test run, 10.704 s |
| Baseline restore smoke test | 1 / 1 | PASS | Task 0 snapshot | restore evidence and HTTP 200 |
| Required real-browser acceptance | 0 / 1 complete suite | FAIL / unavailable | computer-use runtime failed | Task 11 report |
| Complete continuity reopen/recommit/resume scenario | 0 / 1 | NOT EXECUTED | isolated continuity already advanced | Task 11 report |

The full-test percentage excludes one explicit skip for a retired progressive-beat
experiment whose generation-ready Chapter 4 fixture is unavailable. It is listed
rather than hidden.

## Provider cost and retry disclosure

- Generation attempts, including failures and retries: USD 2.311014.
- Corrected semantic escalation: USD 0.229812.
- Total Task 10 observed live cost: **USD 2.540826**.
- Initial provider schema and quality failures remain in the report and immutable
  receipts; they were not overwritten.

## Reconciliation matrix

| Input condition | Gemma/provider proposal | Italus safeguard | Final expected card | Verified |
|---|---|---|---|---:|
| Benign or corrected edit | PASS/ABSENT | exact-content and stale-receipt checks | PASS | Yes |
| Direct governed-entity speech | FAIL/VIOLATION | subject/predicate and exact evidence | Speech restriction FAIL only | Yes |
| Unauthorized Guardian Zero disclosure | FAIL/VIOLATION | entity/predicate isolation and NLI veto | Guardian reveal FAIL only | Yes |
| Unrelated lifespan/fate rule for same entity | pre-fix false FAIL possible | v142 lexical anchor prevents neutral override | PASS | Yes, live rerun |
| Unauthorized interior POV | FAIL/VIOLATION | POV deterministic/semantic reconciliation | POV FAIL only | Yes |
| Thirteen similes | deterministic metric FAIL | exact metric count | Simile FAIL only | Yes |
| Violation removed | PASS/ABSENT | incompatible prior receipt cannot authorize current text | PASS; stale FAIL cleared | Yes |
| Stable Italus and markers compound rule | qualitative rule was previously under-specified | v143 compiles required stability plus prohibited new movement | PASS/FAIL by exact direction | Yes, regression |
| Ambiguous evidence | disagreement/uncertainty | no unverified FAIL | REVIEW | Yes, fixture matrix |
| Local model unavailable | no completed semantic verdict | no invented result | NOT_EVALUATED | Yes, fixture and engine tests |
| Incompatible historical receipt | prior result exists | policy/content hashes rejected | STALE | Yes |

## Required author acceptance gates

| Gate | Status |
|---|---|
| Plan, knowledge, readiness, generation, and progress through provider HTTP paths | PASS |
| Review, repeated save, exact-content revalidation, correction, and acceptance through HTTP | PASS |
| Ollama stopped, recovered by Italus, and reported ready | PASS |
| Windows atomic-file contention and concurrent store writes | PASS |
| Feature disabled against enhanced data | PASS |
| Baseline rollback and restored-server smoke test | PASS |
| Real browser double-click, refresh, and two-tab behavior | MISSING |
| Real keyboard, touch, narrow viewport, and all-theme rendering | MISSING |
| Commit continuity, reopen, correct, recommit, and resume next chapter in one clean browser cycle | MISSING |

Required author acceptance is therefore **not 100%**.

## Remaining gaps and release effect

| Gap | Severity | Release effect |
|---|---|---|
| Required browser suite could not run because the computer-use runtime was unavailable | Medium | Release blocker |
| Full continuity reopen/recommit/resume path not completed in a clean author scenario | Medium | Release blocker |
| Renderer-level theme/accessibility/responsive proof missing | Medium | Release blocker |
| Local reveal checks can take 442 seconds on the tested workstation | Medium | UX risk requiring author acceptance |
| One retired progressive experiment is skipped | Minimal | Non-gating; not the shipping implementation |

There are no known catastrophic data-integrity failures in the completed tests. There
are unresolved required scenarios, which independently force the NOT PRODUCTION READY
decision.

## Baseline limitations versus enhancement regressions

Pre-existing or environment limitations:

- The computer-use browser runtime failed to initialize in this session.
- Local Gemma validation can be slow on this workstation.
- The retired progressive-beat experiment lacks a generation-ready Chapter 4 fixture.

Enhancement defects found and corrected before this decision:

- Provider authority-hash omission in a first continuation attempt.
- Editorial pass introducing a hard colon-count failure.
- Provider remaining below the word minimum after bounded repair.
- Anthropic schema incompatibility with internal array-cardinality keywords.
- Cross-rule same-entity lifespan false failure.
- Compound stable-state restriction compiled too coarsely; advanced to v143.

The corrected scenarios pass, but corrected code plus incomplete acceptance is not a
release.

## Restore and rollback evidence

Snapshot:

`C:\Users\jajanson\.codex\visualizations\2026\11\20\01a1f9c3-b1c6-7170-a492-3be677f80946\chapter_planning_vnext_baseline_20261216`

Final restore:

`C:\Users\jajanson\.codex\visualizations\2026\11\20\01a1f9c3-b1c6-7170-a492-3be677f80946\chapter_planning_vnext_task12_restore`

Evidence:

`C:\Users\jajanson\.codex\visualizations\2026\11\20\01a1f9c3-b1c6-7170-a492-3be677f80946\chapter_planning_vnext_baseline_20261216\restore-evidence.json`

The restore verified and served HTTP 200 without overwriting the production working
tree or immutable project receipts.

## Required next acceptance work

1. Run the author workflow in a functioning browser automation environment, including
   genuine double-click, refresh, and two-tab cases.
2. Use a clean isolated continuity chain to complete commit, reopen, correct,
   revalidate, accept, recommit, and automatic next-chapter resume.
3. Inspect all themes, keyboard focus/order, touch sizing, and narrow viewport in the
   renderer.
4. Rerun the complete regression and final restore smoke test after those cases pass.
5. Only Task 12 may then change this decision to `PRODUCTION READY`.
