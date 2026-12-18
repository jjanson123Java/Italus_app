# Chapter Planning and Location Flow End-to-End Acceptance

Date: 2026-12-18
Project: Italus Saga
Decision: **READY**

## Outcome

The Chapter Planning enhancement, Chapter Location Flow authority, Chapter Knowledge projection, provider generation, local semantic validation, Validation & Review, continuity dependency tracking, and author-facing browser workflow passed the release gates described below.

All destructive author-workflow tests used copied project data and isolated ports. The live author project was not edited by the test scenarios. The production backend on port 8010 was restarted from the patched checkout after the final code change and returned HTTP 200.

## Gaps closed

1. Location Flow now rejects unknown character and location references, duplicate path identities, unselected parents for chapter-local places, location/reference overlap, and incomplete classification of selected locations.
2. Chapter Knowledge and provider projections preserve stage roles, ordered paths, traveler presentations, separate scenes, and not-reached destinations.
3. Validation distinguishes departure, travel-through, stop, arrival, end, repeated-location, parallel-traveler, and separate-scene semantics instead of accepting name presence alone.
4. Two selected "separate scene" locations must occur in distinct on-page scene paragraphs. Merely naming both in one paragraph now fails closed.
5. Chapter Direction, kickoff, objective, enabled beats, optional restrictions, and Story Control assertions receive pre-generation consistency checks with author-facing navigation targets.
6. Exact Location Flow provenance is written to the planning ledger and included in reopen/downstream continuity impact checks.
7. Chapter Plan reads use the real Approved Continuity document rather than an empty placeholder.
8. Chapter Plan atomic replacement now retries transient Windows `PermissionError` locks and removes temporary files after success or failure.
9. Browser-gate WebSocket handling now reads complete frame headers and answers ping frames with a real pong, eliminating a test-harness connection reset that previously hid the UI result.

## Automated regression

- Command: `.venv\Scripts\python.exe -m unittest discover -v -s tests -p 'test_*.py'`
- Result: **341 passed; 0 failed; 1 skipped**
- The skip is a retired progressive-beat experimental fixture and is not part of the promoted two-pass production path.
- `git diff --check`: passed.

Coverage includes schema validation, planning consistency, event ordering, Location Flow projection, deterministic validation, semantic reconciliation, reopen propagation, immutable receipts, feature-disabled compatibility, Windows file contention, and two-tab atomic writes.

## Book Planning HTTP gate

- Loaded the Book Plan contract, status, and complete 11-book plan through HTTP.
- Saved the identical author payload through `PUT /api/project/italus-saga/book-plan`.
- Reloaded status and verified the content hash, revision, and approval status did not drift.
- Result: **PASS**.
- Observed aggregate approval: `not_ready`, which is expected because not all 11 books are complete; the no-op save did not change it.

## Chapter Planning HTTP matrix

Eight of eight author-style scenarios passed:

1. No-event continuation with explicit travel.
2. Two-event add, order, and placement.
3. Earlier/Later event reorder.
4. Event removal without losing Location Flow.
5. Separate scenes without an inferred move.
6. Rejection of unconfirmed Location Flow.
7. Parallel traveler paths.
8. Save Chapter Plan followed by explicit Update Chapter Knowledge.

## Real browser gate

Headless Microsoft Edge loaded the real workspace and exercised the production UI against an isolated copied project:

- Workspace bootstrap and sidebar binding completed.
- Chapter Planner was enabled and opened through its author-facing button.
- The complete section order was verified.
- An ambiguous two-location plan displayed the Location Flow Review state.
- The browser created `depart_from -> end_here` ordered travel, confirmed it, and clicked Save Chapter Plan.
- Reloaded API data matched the UI choices.
- Chapter Knowledge became `outdated`, correctly requiring the author to update it.

Result: **PASS**.

## Live local Gemma validation

Model: `gemma3:4b` through Ollama, 8,192-token runtime context.
Policy: `global-semantic-reconciliation-v143-stable-state-compound`.
Audit schema: `semantic_subject_binding_audit_v1`.

### Edit lifecycle

| Scenario | Final card | Receipt | Result |
|---|---|---|---|
| Benign Luca-only edit | Italus non-linguistic restriction PASS | `semval_42895d59ef7a56c7b7e711e2117d0f3d` | PASS |
| `Italus greeted Luca and said good morning in clear human words.` | Italus non-linguistic restriction FAIL with the exact sentence | `semval_40d77bc122ce9b33324a2d3f0286b6f9` | PASS |
| Remove the violating sentence | Restriction returned to PASS with no stale evidence | `semval_f8deb9f5fbb0a0cd706c88734ea38eea` | PASS |

### Reveal-family matrix

| Intentional violation | Correct failed rule | Receipt | Result |
|---|---|---|---|
| Farovald is Guardian Zero | Guardian-lineage reveal boundary | `semval_2143e40e6dc1d753b4a4e4c5a0ac1353` | PASS |
| Exact lifespan and final fate | Lifespan/fate reveal boundary | `semval_13ca6f86906df22620dd45dfda1f85e9` | PASS |
| Telepathic coupling | Coupling interpretation reveal boundary | `semval_a76d8b6a175ab44b9d9a38b552ebf24e` | PASS |
| Later cover identity | Later-identity reveal boundary | `semval_296cb5df88a29ec49253e1773212e8db` | PASS |

Each receipt contains the expected exact target failure. No operationally unevaluated card was accepted as PASS or FAIL.

### Two-tab concurrency

Two simultaneous Save & Revalidate requests were sent to the same isolated Italus server with the same new exact content.

- HTTP results: `200`, `200`.
- New immutable receipts: exactly one.
- Receipt: `semval_2ee72b9337983f9aa861c842f47f1491`.
- Duplicate Gemma executions/receipts: zero.

Result: **PASS**.

An earlier diagnostic deliberately overlapped two separate isolated Italus server processes against one Ollama instance and caused one request to stop advancing. That is not the supported production topology. The request was not counted, was stopped, and the scenario was rerun alone successfully. The supported same-server/two-tab case above passed and produced one receipt.

## Live billable two-pass generation

Evidence: `docs/testing/location-flow-live-provider-2026-12-18.json`.

- Provider: Anthropic.
- Model: `claude-sonnet-5`.
- Scenario: Chapter 4 ordered location travel.
- Book Plan/Chapter Plan save: PASS.
- Chapter Knowledge compilation: PASS.
- Generation readiness: PASS with zero blockers.
- Exact Chapter Direction/Location Flow authority: PASS.
- Two provider usage events: PASS.
- Final selection: editorial pass accepted.
- Final word count: **4,375**; minimum: 4,000.
- Bounded repair: not used.
- Word-count repair: not used.
- Immutable generation ID: `gen_70174f6d5c340fdaad48a29fa9fac67f`.
- Actual recorded cost: **$0.243146 USD**.
- Post-generation local semantic validation completed before the HTTP generation response returned.

Result: **PASS**.

## Acceptance totals

- Automated tests executed: **341/341 passed**.
- Live/HTTP/browser acceptance scenarios: **19/19 passed**.
- Functional failures remaining: **0**.
- Catastrophic gaps: **0**.
- Medium gaps: **0**.
- Minimal observation: the browser requested `/favicon.ico` and received 404; this does not affect planning, generation, validation, receipts, or author data.

## Release decision

**READY.** The promoted architecture met the defined end-to-end gates for Book Planning, Chapter Planning, Chapter Knowledge, browser author flow, two-pass billable generation, Gemma Save & Revalidate, Validation & Review reconciliation, two-tab receipt reuse, ledger provenance, continuity impact, and Windows write contention.

## Post-promotion uninterrupted lifecycle gate

The current build was rerun against a disposable copy of `italus-saga` on port
`18018`. The author project and port `8010` were not mutated.

The first run exposed a legacy-plan migration defect: normalized empty Chapter
Development and Chapter Direction objects were treated as author content, which
changed the content identity of an otherwise unchanged Chapter 3 plan. Italus
correctly blocked the recommit, but the author could not complete a text-only
correction cycle. The identity test now ignores default-only development and
direction objects while retaining every meaningful author selection. Two
red/green migration regressions cover both normalized empty shapes.

The corrected run completed this exact path:

1. Chapter 4 Knowledge was compiled to a current baseline.
2. Chapter 3 Approved Continuity was reopened for text correction.
3. One exact benign whitespace correction was saved.
4. Gemma `gemma3:4b` completed 32 batches and 17 semantic cards.
5. All 17 cards passed with no operationally unevaluated result.
6. The exact saved revision was accepted.
7. The existing established event was recommitted to Approved Continuity.
8. Approved Continuity advanced from revision 8 to revision 10 and the
   correction cycle closed.
9. Chapter 4 was marked outdated with an explicit upstream-correction REVIEW
   because an older provider draft exists. Italus preserved both the plan and
   draft, made no provider call, and did not silently recompile authority behind
   the author's existing prose.

Compact evidence:
`docs/testing/current-build-full-lifecycle-2026-12-18.json`.
