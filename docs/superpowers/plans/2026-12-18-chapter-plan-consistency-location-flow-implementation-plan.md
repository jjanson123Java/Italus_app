# Chapter Plan Consistency and Location Flow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add derived, author-confirmed Location Flow and actionable Chapter Plan consistency checks without duplicating existing planning entry or weakening the current generation and validation workflows.

**Architecture:** A focused location-flow service normalizes structured flow, derives it from relevant saved authority, and reports PASS/REVIEW/FAIL/STALE with exact source pointers. Chapter Plan stores only confirmed author authority; Chapter Knowledge compiles role-aware execution requirements; the UI presents progressive disclosure, direct navigation, and the existing explicit Save Plan then Update Knowledge lifecycle.

**Tech Stack:** Python, FastAPI/Pydantic, JSON project stores, vanilla JavaScript/HTML/CSS, pytest/unittest, Ollama/Gemma semantic validation, provider-neutral two-pass generation.

**Spec:** `docs/superpowers/specs/2026-12-18-chapter-plan-consistency-and-location-flow-design.md`

## Global Constraints

- Preserve all existing user changes and immutable receipts.
- Keep Event Sequence responsible for Canon event order; never require events for travel.
- Reuse selected Canon IDs; never duplicate Canon locations to express route roles.
- Do not require structured Location Use when the saved authority derives a safe flow.
- Do not include future destinations or reference-only locations in required on-page locations.
- Do not persist a derived flow without author confirmation and Save Chapter Plan.
- Do not update Chapter Knowledge implicitly; show `Needs Update` and require the existing update action.
- Keep all changes additive and backward-readable.
- Do not declare production readiness unless every required HTTP and service case passes.
- Do not commit or reset unrelated dirty-worktree content.

## Review Focus

1. Multiple selected locations with no relationship must request clarification without mentioning an empty Event Sequence.
2. A destination-not-reached must be available to prompting but absent from required on-page location presence.
3. Separate scenes and flashbacks must not be compiled as physical travel.
4. A confirmed flow changed by an upstream continuity recommit must become stale without erasing downstream plans.
5. Save success plus knowledge-update failure must preserve the plan, block generation, and offer retry.

---

### Task 1: Location Flow contract, derivation, and consistency results

**Files:**
- Create: `app/services/chapter_location_flow_service.py`
- Modify: `app/services/chapter_plan_service.py`
- Modify: `app/api/routes/project.py`
- Test: `tests/test_chapter_location_flow_contract.py`
- Test: `tests/test_chapter_plan_consistency.py`

**Interfaces:**
- Produces: `normalize_location_flow(value: dict, *, authority: dict) -> dict`.
- Produces: `derive_location_flow(*, chapter: dict, continuity: dict, story_controls: list[dict]) -> dict`.
- Produces: `check_plan_consistency(*, chapter: dict, continuity: dict, story_controls: list[dict]) -> dict`.

- [ ] Write failing tests for stationary, ordered travel, arrival, destination-not-reached, separate scenes, chapter-local stop, repeated location, parallel paths, flashback, ambiguity, conflict, and stale hashes.
- [ ] Implement additive normalization with stable source pointers and no provider calls.
- [ ] Implement deterministic derivation from relevant positive evidence only; never list unrelated empty Event Sequence evidence.
- [ ] Implement consistency outcomes and exact field navigation targets.
- [ ] Persist only confirmed flows through the existing Chapter Plan save request.
- [ ] Run focused contract and migration regressions.

### Task 2: Role-aware Chapter Knowledge and validation projection

**Files:**
- Modify: `app/services/chapter_knowledge_pack_service.py`
- Modify: `app/services/generation_knowledge_projection_service.py`
- Modify: `app/services/candidate_semantic_validation_execution_service.py`
- Modify: `app/services/candidate_local_semantic_validation_service.py`
- Test: `tests/test_location_flow_knowledge_projection.py`
- Test: `tests/test_location_flow_required_locations.py`

**Interfaces:**
- Consumes: confirmed `location_flow` from Task 1.
- Produces: `location_scope_policy.mode == "multiple_parent_explicit_transitions"` when ordered travel is confirmed.
- Produces role-aware `required_location_refs`, `destination_refs`, `reference_only_refs`, paths, and ending state.

- [ ] Write failing projection tests proving destinations/references are not required present and arrival/non-arrival remains authoritative.
- [ ] Compile flow into the existing execution contract and validator sidecar.
- [ ] Extend provider-safe projection across initial, Pass 2, repair, replacement, and escalation contexts.
- [ ] Extend local/provider reconciliation without creating project-specific exceptions.
- [ ] Run generation-authority parity and all-card validation regressions.

### Task 3: Author-facing order, Location Flow, consistency cards, and navigation

**Files:**
- Modify: `frontend/workspace.js`
- Modify: `frontend/workspace.css`
- Modify: `frontend/assets/themes/themes.css`
- Test: `tests/test_chapter_location_flow_ui.py`
- Test: `tests/test_chapter_planner_vnext_ui.py`
- Test: `tests/test_chapter_planner_vnext_accessibility.py`

**Interfaces:**
- Consumes: derivation and consistency metadata from Task 1.
- Produces: conditional Location Flow states, structured clarification editor, source details, and section navigation.

- [ ] Write failing DOM tests for the approved section order and unchanged Chapter Selection Summary content.
- [ ] Write failing UI tests for Not Needed, Derived, Confirmed, More Information Needed, Conflict, and Stale states.
- [ ] Implement derived-flow confirmation and structured clarification without duplicate Canon selection.
- [ ] Implement relevant-source-only explanations and direct navigation that preserves unsaved state.
- [ ] Move the unsaved-change notice beside Save Plan and Knowledge controls and list knowledge-affecting fields.
- [ ] Verify keyboard, screen-reader, narrow viewport, and every theme.

### Task 4: Save, knowledge staleness, reopen, ledger, and dependency behavior

**Files:**
- Modify: `app/services/chapter_plan_service.py`
- Modify: `app/services/chapter_knowledge_pack_service.py`
- Modify: `app/services/approved_continuity_integration_service.py`
- Modify: `app/services/book_ledger_service.py`
- Test: `tests/test_location_flow_save_knowledge_lifecycle.py`
- Test: `tests/test_location_flow_reopen_propagation.py`
- Test: `tests/test_chapter_planning_vnext_dependencies.py`

**Interfaces:**
- Consumes: exact flow and consistency hashes.
- Produces: knowledge-impact summary, stale reason, downstream invalidation, and immutable ledger evidence.

- [ ] Write failing tests for save-only, update success, update failure, revert-to-saved hash, reopen change, compatible recommit, and downstream conflict.
- [ ] Mark knowledge stale only for generation-affecting changes.
- [ ] Preserve saved plan when compilation fails and keep generation blocked.
- [ ] Record derivation, confirmation, save, compile, stale, and correction provenance without counting planning text as manuscript authorship.
- [ ] Run continuity, ledger, budget, Author Voice, dashboard, Library, and report dependency regressions.

### Task 5: Complete HTTP and author workflow matrix

**Files:**
- Create: `tests/http_chapter_location_flow_e2e.py`
- Modify: `tests/test_chapter_planning_vnext_author_http_acceptance.py`
- Create: `docs/testing/chapter-plan-consistency-location-flow-test-report.md`

**Interfaces:**
- Produces: an evidence report with expected result, actual service result, HTTP result, displayed state, receipts when applicable, and release decision.

- [ ] Run isolated HTTP tests for every Task 1 scenario using the normal author save and update endpoints.
- [ ] Test double-click, two-tab revision contention, Windows atomic writes, backend restart, Ollama unavailable/restarted, and feature-disabled compatibility.
- [ ] Run local Gemma only for meaning-dependent ambiguity; prove deterministic scenarios do not require it.
- [ ] Run authorized live provider generation for one stationary and one ordered-travel fixture; verify both passes and final validation receive identical authority.
- [ ] Verify no real Italus Saga draft is mutated by synthetic tests.
- [ ] Run full Chapter Planner, knowledge, generation, validation, continuity, ledger, budget, voice, theme, accessibility, and rollback regressions.
- [ ] Record reliability, failure severity, storage growth, timings, and explicit production-ready or not-ready conclusion.

### Task 6: Final verification and handoff

**Files:**
- Modify: `docs/testing/chapter-plan-consistency-location-flow-test-report.md`

**Interfaces:**
- Consumes: all focused and full-suite evidence.
- Produces: exact changed-file inventory, remaining gaps, rollback instructions, and author live-test steps.

- [ ] Run `git diff --check` and focused tests.
- [ ] Run the complete existing automated suite appropriate to the repository.
- [ ] Exercise Save Chapter Plan then Update Chapter Knowledge in the browser-facing HTTP path.
- [ ] Verify the pre-change architecture remains readable when new fields are absent.
- [ ] State release readiness only from the recorded evidence.
