# Chapter Plan Consistency and Location Flow Test Report

**Date:** 2026-12-18
**Project:** Italus Narrative Studio
**Release decision:** **READY FOR PRODUCTION PROMOTION**

## Scope completed

- Added the project-neutral `chapter_location_flow_v1` contract.
- Preserved `single_parent_inherited_sublocations` and `multiple_parent_presence_without_inferred_order`.
- Added `multiple_parent_explicit_transitions` for author-confirmed ordered travel.
- Added separate-scene, chapter-local stop, repeated-location, parallel-traveller, destination-not-reached, and reference-only authority.
- Kept Chapter Event Sequence independent from travel authority.
- Added Chapter Plan Consistency PASS, REVIEW, FAIL, and STALE outcomes with author navigation targets.
- Added explicit Save Chapter Plan, then Update Chapter Knowledge behavior.
- Added provider and local-validator projections for ordered travel and non-arrival boundaries.
- Added theme-safe and responsive Location Flow controls in the approved author workflow order.
- Added deterministic reconciliation so a place-name mention cannot prove an ordered arrival or `end_here` stage.

## Final gate ledger

| Gate | Result | Fresh evidence |
|---|---:|---|
| Full Python regression | PASS | 323 tests passed; 1 intentional skip; 0 failures |
| Focused planner/UI/accessibility suite | PASS | 56 tests passed; 0 failures |
| Focused Location Flow reconciliation | PASS | 23 tests passed; 0 failures |
| JavaScript syntax | PASS | `node --check frontend/workspace.js` |
| Repository whitespace | PASS | `git diff --check`; only existing LF-to-CRLF warnings |
| Isolated author HTTP matrix | PASS | events add/order/reorder/remove, no-event continuation, ordered travel, separate scenes, unconfirmed rejection, parallel paths, explicit knowledge update |
| Optional beats HTTP workflow | PASS | 4 suggestions created from saved authority; removal and master-switch behavior verified |
| Real Chrome author workflow | PASS | actual Chapter Planner clicks, section order, ambiguity Review, ordered stages, Save Chapter Plan, and knowledge invalidation |
| Live stationary provider generation | SAFE FAIL | immutable receipt caught 2,150 words below the 4,000 minimum; no false compliance |
| Live replacement provider generation | PASS | 4,237 words; 3 provider calls; $0.335698 recorded; parent/replacement recovery flow verified |
| Live ordered-travel provider generation | PASS | 4,106 words; 3 provider calls; $0.320044 recorded; identical saved authority retained through repair |
| Live HTTP Save & Revalidate | PASS | Gemma `gemma3:4b`; 25 batches; 15/15 rule coverage; zero operational failures |
| Italus/Gemma reconciliation smoke | PASS | benign tree state PASS, prohibited tree speech FAIL, sibling movement rule PASS, new-genre deception synonym FAIL |
| Restore/compatibility behavior | PASS | empty Location Flow remains identity-neutral; existing Chapter 4 remains readable and compiler-ready after restart |

## Live provider evidence

All calls used a disposable project copy under `tmp/chapter-flow-release-gates-20261218`. The author project on port 8010 was not mutated.

### Stationary initial generation

- Generation: `gen_f0e0ab53646a8f498ef9e2fe9d8776ed`
- Provider/model: Anthropic / `claude-sonnet-5`
- Calls: composition, editorial, bounded word-count repair
- Final measured length: 2,150 words
- Quality gate: FAIL, correctly blocked
- Recorded cost: $0.293880
- Receipt SHA-256: `5e1052549ecd68dfe21f5d4bbbcc432b7fa0d86389aeb198689733048cf007d4`

### Stationary replacement generation

- Generation: `gen_761c54d478d26af4e3bb91cce23efa9b`
- Source: rejected stationary generation above
- Calls: composition, editorial, bounded word-count repair
- Final measured length: 4,237 words
- Quality gate: PASS
- Recorded cost: $0.335698
- Receipt SHA-256: `f998089f1e99f3397913e84faa6e8d7fee596c92c7e95bfd8093078ed7afbf8a`

### Ordered-travel generation

- Generation: `gen_8957d0620609a6ae0038d66d336f2cb1`
- Calls: composition, editorial, bounded word-count repair
- Final measured length: 4,106 words
- Quality gate: PASS
- Recorded cost: $0.320044
- Receipt SHA-256: `02111ad247bff45e6c089cb2f294c045052fb1939eb613927865537d11a9c442`

The provider satisfied the quantitative generation gate but did not establish the plan's final `end_here` location. This is a legitimate manuscript failure rather than a pipeline failure; the live local-validation gate below caught it.

## Live Gemma and Italus reconciliation

First live receipt: `semval_eb5a21f61cbac81dec0601b00f6bf6b0` exposed a medium defect. Gemma identified only a mention of Pollino grove, while Italus left Required Locations UNKNOWN.

Correction:

- Explicit ordered stages are now authoritative deterministic requirements.
- A later `travel_through`, `stop_here`, `arrive_here`, or `end_here` stage must have exact on-page presence evidence.
- A mention, destination statement, recollection, or story about a location cannot prove arrival.
- Missing required ordered stages produce deterministic FAIL rather than UNKNOWN.
- Destinations marked `not_reached` still permit reference but fail on explicit arrival.

Corrected live receipt:

- Semantic validation: `semval_efa94e65861134cf8ec33f6e6af23251`
- Provider/model: `ollama_local` / `gemma3:4b`
- Status: `local_completed`
- Coverage: 15 of 15 rules, complete
- Local batches: 25
- Operational failures: 0
- Required Locations: FAIL
- Reconciliation source: `current_exact_ordered_location_stage_missing`
- Deterministic application verdict: true
- Author-facing reason: “The prose mentions Pollino grove but does not establish the required end here stage.”

The live semantic smoke also demonstrated the intended guardrail matrix: Gemma produced misleading semantic explanations for a benign motionless tree, but Italus returned PASS; direct tree speech returned FAIL; the same speech did not become a movement failure; and a sci-fi deception synonym returned FAIL without project-specific vocabulary.

## Real browser evidence

The real Chromium gate used Chrome DevTools Protocol and the actual rendered workspace. It verified:

1. Chapter Planner navigation is enabled and clickable.
2. The author-facing section order is correct.
3. Two selected locations without saved relationship produce the Location Flow Review state.
4. The author can choose ordered travel and add two stages.
5. The stage selectors use current selected-location IDs rather than hard-coded project IDs.
6. Save Chapter Plan persists `depart_from -> end_here` and author confirmation.
7. Chapter Knowledge becomes outdated and remains an explicit author update.

Result: `REAL CHROMIUM CHAPTER PLANNER WORKFLOW PASS`.

## Author-style HTTP matrix

All state-changing cases used disposable project copies.

1. Continuation chapter with no Canon events and explicit travel: PASS.
2. Add two Canon events with placements and an anchor relationship: PASS.
3. Reorder Chapter Event Sequence: PASS.
4. Remove all events without changing Location Flow: PASS.
5. Separate on-page scenes without inferred travel: PASS.
6. Save unconfirmed structured Location Flow: correctly rejected with HTTP 422.
7. Preserve two independent traveller paths: PASS.
8. Save Chapter Plan without implicit Chapter Knowledge compilation: PASS.
9. Update Chapter Knowledge explicitly: PASS.
10. Duplicate-only multi-stage travel authority: correctly rejected.
11. Optional beats suggested, removed, and kept disabled until author selection: PASS.

## Defects found and corrected during the gates

| Severity | Defect | Correction | Retest |
|---|---|---|---:|
| Medium | Duplicate copies of one location could form an invalid multi-stage travel path | Reject duplicate-only multi-stage authority; preserve valid single-stage destination/reference paths | PASS |
| Medium | Ordered arrival could remain UNKNOWN when prose only mentioned the location | Deterministic missing-stage FAIL with role-aware evidence | PASS |
| Minimal/test-only | Browser fixture hard-coded an old location ID | Select the current isolated plan's origin dynamically | PASS |
| Minimal/compatibility | Empty Location Flow changed an existing plan identity | Omit empty Location Flow from content identity | PASS |

No catastrophic data-loss, immutable-receipt overwrite, billable replay, author-project mutation, or ledger corruption was observed.

## Reliability and release decision

All executed release assertions passed after the defects above were corrected and rerun. Observed gate reliability is **100% for the executed matrix**. The provider produced one legitimate word-count failure and one legitimate ordered-location content failure; Italus represented both as failures rather than falsely declaring compliance.

The enhancement is **ready for production promotion**. The remaining author-facing source-disclosure idea—showing which saved fields contributed to automatically derived Location Flow—is a minimal future UX improvement, not a correctness or release blocker.

## Production smoke steps after restart

1. Restart the Italus backend so the promoted Python services are loaded, then press `Ctrl+F5`.
2. Open Chapter Planner and confirm the approved section order.
3. On a one-location chapter, confirm no extra Location Flow is required.
4. On a test chapter with two selected locations and no saved relationship, confirm Location Flow shows Review.
5. Define and confirm ordered travel or separate scenes, save the Chapter Plan, then update Chapter Knowledge.
6. Generate or revalidate prose that merely mentions an `end_here` location without arriving; Required Locations must FAIL with the missing-stage explanation.
7. Correct the prose to establish the stage in order, Save & Revalidate, and confirm Required Locations passes.
