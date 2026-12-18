# Chapter Planning vNext Implementation and Verification Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add author-controlled Chapter Development, Chapter Direction, optional approved beats, reopen impact analysis, and grouped validation while preserving and proving the current two-pass, validation, continuity, ledger, budget, and Author Voice workflows.

**Architecture:** Chapter Knowledge remains the single provider authority package. Chapter Direction supplies positive movement for event-driven and continuation-driven chapters; optional beats remain subordinate, disabled by default, provenance-bound, and author-approved. Delivery uses a baseline-and-restore gate, incremental schema and service changes, complete dependency tests, real browser HTTP flows, local Gemma reconciliation tests, authorized live provider tests, and a final evidence report.

**Tech Stack:** Python, FastAPI/Pydantic, JSON and SQLite project stores, vanilla JavaScript/HTML/CSS workspace, pytest, PowerShell 5.1-compatible release scripts, Ollama/Gemma local validation, provider-neutral two-pass generation, immutable receipts.

**Spec:** `docs/superpowers/specs/2026-12-16-chapter-direction-and-optional-beats-design.md`

## Global Constraints

- Do not replace or bypass the current production two-pass generation path during development.
- Do not overwrite, delete, or reinterpret immutable historical receipts.
- Do not mutate the real Italus Saga manuscript while testing synthetic benign, valid, ambiguous, or violating edits.
- Keep Chapter Knowledge as the single provider authority package.
- Beats are optional, disabled by default, and never become provider authority without explicit author approval and enablement.
- Italus performs deterministic checks first; Gemma is used only when meaning-dependent evidence remains.
- A mocked provider or direct service call is not a substitute for the browser HTTP acceptance path.
- Live billable testing is authorized for this feature, but every call must be scoped, receipted, ledgered, cost-reported, and stopped when its acceptance purpose is satisfied.
- All themes, restarts, Windows atomic writes, double-clicks, retries, and idempotency paths are in scope.
- Do not call the enhancement production-ready while a required case is failed, incomplete, unexplained, or tested only through a mock.
- Develop behind a `chapter_planning_vnext` feature flag that defaults off; use shadow compilation before the new authority reaches a provider.
- Keep schema changes additive and backward-readable until rollback has been rehearsed successfully.
- Expected verdicts must be authored independently from the production functions under test.
- Safety-critical cases and required HTTP acceptance scenarios require 100% observed correctness.
- Report any result below 100% with numerator, denominator, severity, reproducibility, and release effect.

## Review Focus

1. A continuation chapter with no event, kickoff, objective, or beats must receive a clear Chapter Direction requirement without forcing invented story material; Task 2 owns this test.
2. Reopening an upstream accepted chapter must preserve downstream plans and drafts while detecting real conflicts and automatically refreshing compatible knowledge; Task 7 owns this test.
3. Benign edits must not turn prior PASS cards into false FAIL/REVIEW, while intentional violations must never be accepted as PASS; Task 8 owns this matrix.
4. Provider Pass 1, Pass 2, repair, replacement, and escalation must receive the same current authority identity; Task 4 owns this test.
5. A full restore must reproduce the current working application, including untracked runtime source and project data, without secrets or receipt mutation; Task 0 owns this test.

---

## Planned file boundaries

### New focused services

- `app/services/chapter_direction_service.py`: recommendation, normalization, compilation, validation, and dependency identity for Chapter Development and Chapter Direction.
- `app/services/chapter_beat_service.py`: beat extraction, provenance, approval, staleness, dependency ordering, and preflight conflict results.
- `app/services/chapter_continuity_impact_service.py`: compare recommitted continuity with downstream authority and classify compatible, review, fail, or stale effects.

### Existing orchestration boundaries

- `app/services/chapter_plan_service.py`: store and migrate author decisions; it does not invent provider authority.
- `app/services/chapter_knowledge_pack_service.py`: compile the complete approved direction and beat authority.
- `app/services/generation_knowledge_projection_service.py`: produce the bounded provider-safe projection.
- `app/services/generation_service.py`: build the provider envelope and verify authority parity.
- `app/services/two_pass_editorial_service.py`: preserve the same direction and required beats across both passes and bounded repair.
- `app/services/validation_service.py`: deterministic validation and grouped card contract.
- `app/services/candidate_local_semantic_validation_service.py`: meaning-dependent Gemma execution and Italus reconciliation.
- `app/services/approved_continuity_integration_service.py`: post-recommit impact analysis and compatible downstream knowledge refresh.
- `app/api/routes/project.py`: HTTP request/response contracts only.
- `frontend/workspace.js`, `frontend/workspace.html`, `frontend/workspace.css`: author workflow, progressive disclosure, card presentation, themes, and progress.

### Cross-module consumers

- `app/services/book_ledger_service.py`
- `app/services/authorship_ledger_service.py`
- `app/services/budget_service.py`
- `app/services/budget_statement_service.py`
- `app/services/author_voice_store_service.py`
- `app/services/author_voice_projection_service.py`
- `app/services/book_plan_service.py`
- `frontend/js/book_ledger.js`
- `frontend/js/budget_ledger.js`
- `frontend/js/validation-card-details.js`
- `frontend/js/approved-continuity-state.js`

---

### Task 0: Capture and prove a restorable current baseline

**Files:**
- Create: `scripts/release/capture_chapter_planning_baseline.ps1`
- Create: `scripts/release/restore_chapter_planning_baseline.ps1`
- Create: `scripts/release/compact_and_clean_predeployment_artifacts.ps1`
- Create: `tests/test_chapter_planning_baseline_manifest.py`
- Create: `docs/testing/chapter-planning-vnext-baseline-report.md`
- Reference: `docs/testing/pre-deployment-dot-directory-cleanup-audit-2026-12-16.md`

**Interfaces:**
- Produces: a read-only snapshot directory containing `manifest.json`, `source.zip`, `project-data.zip`, `environment.json`, checksums, HTTP fixtures, screenshots, and test evidence.
- Produces: `Restore-Baseline -SnapshotRoot <path> -DestinationRoot <path> -BackendPort <port> -OllamaPort <port>`.

- [ ] **Step 1: Write failing manifest tests** for required source, data, environment, checksum, API, theme, receipt, exclusion, and restore-evidence entries.
- [ ] **Step 2: Run** `pytest tests/test_chapter_planning_baseline_manifest.py -v` and verify the absent scripts/manifest fail.
- [ ] **Step 3: Implement capture** with explicit roots and exclusions for secrets, `.venv`, caches, Ollama blobs, temporary files, output artifacts, and unrelated backups.
- [ ] **Step 4: Capture current behavior** through the normal server and browser routes for plan, knowledge, generate, validation, continuity, ledger, budget, dashboard, Library, and Author Voice.
- [ ] **Step 5: Create and verify a branches-and-tags Git bundle** that excludes internal Codex turn-diff refs.
- [ ] **Step 6: Build a compact historical test-run evidence index** before proposing deletion of `.test_runs`.
- [ ] **Step 7: Implement cleanup dry-run and apply modes** with exact validated targets from the cleanup audit; never accept the workspace root, `.git`, `.venv`, production NLI, or active project data as recursive-delete targets.
- [ ] **Step 8: Apply approved cleanup**, record before/after free space, and verify Git, Python, Ollama, NLI, and server readiness.
- [ ] **Step 9: Implement isolated restore** without overwriting the working project or immutable receipts.
- [ ] **Step 10: Restore to an isolated directory**, start on alternate ports, and run the baseline smoke suite.
- [ ] **Step 11: Record hashes, environment, cleanup results, current known limitations, and restore result** in the baseline report.
- [ ] **Step 12: Run the manifest tests and `git diff --check`**; require PASS before Task 1.
- [ ] **Step 13: Commit** snapshot/cleanup tooling and the non-secret report; do not commit the snapshot archives or project data.

### Task 1: Add backward-compatible Chapter Direction and beat schemas

**Files:**
- Create: `app/services/chapter_direction_service.py`
- Create: `app/services/chapter_beat_service.py`
- Modify: `app/services/chapter_plan_service.py`
- Modify: `app/api/routes/project.py`
- Test: `tests/test_chapter_direction_contract.py`
- Test: `tests/test_chapter_beat_contract.py`
- Test: `tests/test_chapter_plan_vnext_migration.py`

**Interfaces:**
- Produces: `recommend_development(*, plan: dict, continuity: dict, book_plan: dict) -> dict`.
- Produces: `normalize_direction(value: dict, *, authority: dict) -> dict`.
- Produces: `compile_direction(*, plan: dict, continuity: dict, book_plan: dict) -> dict`.
- Produces: `normalize_beats(values: list[dict], *, authority: dict) -> list[dict]`.
- Produces: `beat_dependency_hash(*, beat: dict, authority: dict) -> str`.
- Produces Chapter Plan fields: `chapter_development`, `chapter_direction`, `optional_beats`, `include_approved_beats`, and schema/policy identity.
- Produces a default-off `chapter_planning_vnext` capability state without altering existing-project behavior.

- [ ] **Step 1: Write failing schema tests** for all seven development types, primary/secondary developments, sources, approvals, required/advisory beats, disabled defaults, and unknown-field preservation.
- [ ] **Step 2: Write failing migration tests** proving existing plans load unchanged, derive only an unsaved recommendation, and preserve receipts and version history.
- [ ] **Step 3: Implement direction normalization and recommendation** without provider or local-model calls.
- [ ] **Step 4: Implement beat normalization and stable hashing** with immutable source identity.
- [ ] **Step 5: Extend the Pydantic HTTP request/response contract** while accepting existing payloads.
- [ ] **Step 6: Add the default-off feature flag and shadow-only response metadata** without changing provider projection.
- [ ] **Step 7: Run focused tests** and the current Chapter Plan regression suite with the flag off, shadow, and on.
- [ ] **Step 8: Commit** the schema boundary.

### Task 2: Compile positive Chapter Direction for every chapter shape

**Files:**
- Modify: `app/services/chapter_direction_service.py`
- Modify: `app/services/chapter_plan_service.py`
- Modify: `app/services/book_plan_service.py`
- Test: `tests/test_chapter_direction_compilation.py`
- Test: `tests/test_chapter_development_lifecycle.py`

**Interfaces:**
- Consumes: normalized plans from Task 1.
- Produces: `validate_direction(direction: dict, *, authority: dict) -> dict` with `PASS`, `REVIEW`, `FAIL`, or `STALE` and author-facing reasons.
- Produces: `update_development_lifecycle(*, book_plan: dict, direction: dict, continuity_result: dict | None) -> dict`.

- [ ] **Step 1: Write fixtures** for introduce, continue, escalate, apex, resolve, aftermath, transition, one continuous scene, multiple scenes, no event, location transition, and Chapter 1 without prior continuity.
- [ ] **Step 2: Write failing tests** showing characters/locations alone cannot invent movement and missing optional fields do not create contradictory readiness rules.
- [ ] **Step 3: Implement compilation** from continuity, event placements, Story Controls, Book Plan threads, kickoff, objective, and restrictions with recorded source pointers.
- [ ] **Step 4: Implement lifecycle transitions** that distinguish planned state from what Approved Continuity later establishes.
- [ ] **Step 5: Run focused and existing Book Plan tests**; require 100% pass.
- [ ] **Step 6: Commit** positive direction compilation.

### Task 3: Add optional beat extraction, approval, staleness, and preflight

**Files:**
- Modify: `app/services/chapter_beat_service.py`
- Modify: `app/services/chapter_plan_service.py`
- Test: `tests/test_chapter_beat_preflight.py`
- Test: `tests/test_chapter_beat_reordering.py`

**Interfaces:**
- Produces: `extract_candidate_beats(*, direction: dict, authority: dict) -> list[dict]` using existing authority only.
- Produces: `preflight_beats(*, beats: list[dict], authority: dict) -> dict`.
- Produces: `reorder_beat(*, beats: list[dict], beat_id: str, target_index: int) -> list[dict]`.

- [ ] **Step 1: Write failing tests** proving extraction cannot create new Canon, events, reveals, participants, locations, resolutions, or knowledge.
- [ ] **Step 2: Write conflict cases** for reveal timing, event prerequisites, location moves, cause/effect, different parent developments, and stale authority hashes.
- [ ] **Step 3: Implement deterministic extraction and preflight**; any AI expansion suggestion remains staged and unapproved.
- [ ] **Step 4: Implement dependency-aware reordering** within one parent only.
- [ ] **Step 5: Stress 500 deterministic beat evaluations** with zero false authorization.
- [ ] **Step 6: Commit** optional beat guardrails.

### Task 4: Carry identical authority through Chapter Knowledge and both provider passes

**Files:**
- Modify: `app/services/chapter_knowledge_pack_service.py`
- Modify: `app/services/generation_knowledge_projection_service.py`
- Modify: `app/services/generation_service.py`
- Modify: `app/services/two_pass_editorial_service.py`
- Modify: `app/services/replacement_generation_context_service.py`
- Modify: `app/services/provider_prompt_authority_verification_service.py`
- Test: `tests/test_chapter_direction_generation_projection.py`
- Test: `tests/test_two_pass_direction_preservation.py`
- Test: `tests/test_generation_authority_parity.py`

**Interfaces:**
- Consumes: current saved plan, direction, enabled approved beats, continuity, and policy identities.
- Produces Chapter Knowledge sections: `chapter_direction`, `required_beats`, `advisory_beats`, `active_developments`, `authority_dependencies`.
- Produces: `verify_provider_authority_parity(pass_payloads: list[dict]) -> dict`.

- [ ] **Step 1: Write failing projection tests** for event-driven, continuity-driven, no-event, one-scene, beats-off, and beats-on chapters.
- [ ] **Step 2: Write parity tests** proving Pass 1, Pass 2, bounded repair, replacement, and escalation carry identical direction/rule identities.
- [ ] **Step 3: Compile Chapter Knowledge** and migrate or retire provider-inert `advanced_sequence`.
- [ ] **Step 4: Extend the provider-safe projection** without including validator-only explanations.
- [ ] **Step 5: Extend both-pass preservation contracts** and reject mismatched authority before a provider call.
- [ ] **Step 6: Run generation enforcement, word-count, receipt, and idempotency regressions**.
- [ ] **Step 7: Commit** provider authority propagation.

### Task 5: Build the author-facing Chapter Planner workflow

**Files:**
- Modify: `frontend/workspace.js`
- Modify: `frontend/workspace.html`
- Modify: `frontend/workspace.css`
- Modify: `frontend/assets/themes/themes.css`
- Test: `tests/test_chapter_planner_vnext_ui.py`
- Test: `tests/test_chapter_planner_vnext_accessibility.py`

**Interfaces:**
- Consumes: Task 1 HTTP contract and Task 3 preflight results.
- Produces: visible Chapter Development help, continuity handoff, editable Chapter Direction, optional beat panel, approvals, stale/conflict states, and save/prepare state transitions.

- [ ] **Step 1: Write DOM tests** for recommendation explanations, all selector definitions, no-hover help, beats disabled by default, and save/prepare status.
- [ ] **Step 2: Write interaction tests** for approve, edit, disable, reorder, invalid reorder, stale beat, unsaved navigation, and reopened chapters.
- [ ] **Step 3: Implement progressive disclosure** without hiding Canon, events, Story Controls, POV, kickoff, objective, or restrictions.
- [ ] **Step 4: Implement accessible keyboard and touch ordering** with author-facing conflict copy.
- [ ] **Step 5: Verify all application themes and narrow viewport behavior**.
- [ ] **Step 6: Commit** planner UX.

### Task 6: Add grouped Chapter Direction validation and reconciliation

**Files:**
- Modify: `app/services/validation_service.py`
- Modify: `app/services/candidate_validation_contract_service.py`
- Modify: `app/services/candidate_validation_evidence_service.py`
- Modify: `app/services/candidate_local_semantic_validation_service.py`
- Modify: `app/services/candidate_validation_resolution_service.py`
- Modify: `frontend/js/validation-card-details.js`
- Modify: `frontend/workspace.js`
- Test: `tests/test_chapter_direction_validation.py`
- Test: `tests/test_chapter_direction_validation_ui.py`

**Interfaces:**
- Produces grouped card `chapter_direction` with expandable required-beat evidence.
- Produces no blocker card for advisory beats.
- Preserves existing restriction, reveal, POV, participant, location, event, prose, and author-exception contracts.

- [ ] **Step 1: Write deterministic PASS/FAIL/REVIEW/STALE tests** for direction start, advancement, ending state, unresolved items, and required beats.
- [ ] **Step 2: Write Gemma reconciliation tests** where Gemma is correct, false-positive, false-negative, ambiguous, unavailable, or times out.
- [ ] **Step 3: Implement grouped evidence and exact subject/authority binding**.
- [ ] **Step 4: Implement expandable author-facing card details** without internal IDs or raw JSON evidence labels.
- [ ] **Step 5: Run all existing validation-card regressions** and require no changed legacy verdicts without documented policy intent.
- [ ] **Step 6: Commit** direction validation.

### Task 7: Implement reopen impact analysis and automatic compatible refresh

**Files:**
- Create: `app/services/chapter_continuity_impact_service.py`
- Modify: `app/services/approved_continuity_service.py`
- Modify: `app/services/approved_continuity_integration_service.py`
- Modify: `app/services/chapter_knowledge_pack_service.py`
- Modify: `frontend/js/approved-continuity-state.js`
- Modify: `frontend/workspace.js`
- Test: `tests/test_reopen_direction_impact.py`
- Test: `tests/test_reopen_downstream_knowledge_refresh.py`

**Interfaces:**
- Produces: `assess_downstream_impact(*, prior_commit: dict, new_commit: dict, downstream_plan: dict, downstream_draft: dict | None) -> dict`.
- Produces grouped card `upstream_continuity_impact` only when applicable.
- Produces an automatic next-chapter knowledge refresh result without re-saving an unchanged plan.

- [ ] **Step 1: Write text-only reopen tests** proving unchanged plan/direction/beats remain current.
- [ ] **Step 2: Write planning-and-text reopen tests** proving the reopened chapter recompiles before validation.
- [ ] **Step 3: Write downstream compatible, review, contradiction, stale, accepted, generated-but-unaccepted, and multi-chapter cascade cases**.
- [ ] **Step 4: Implement impact classification and dependency-hash refresh** without deleting drafts or history.
- [ ] **Step 5: Implement automatic compatible knowledge rebuild after recommit** and author-facing recovery if the rebuild fails.
- [ ] **Step 6: Run existing continuity, ledger, Author Voice, and reopen regressions**.
- [ ] **Step 7: Commit** reopen propagation.

### Task 8: Execute the full Italus/Gemma edit and verdict matrix

**Files:**
- Create: `tests/test_chapter_planning_vnext_validation_matrix.py`
- Create: `tests/fixtures/chapter_planning_vnext/`
- Create: `scripts/testing/run_chapter_planning_vnext_local_matrix.ps1`
- Create: `docs/testing/chapter-planning-vnext-local-matrix-report.md`

**Interfaces:**
- Consumes synthetic copies of Chapters 2–4 plus genre-neutral fixtures.
- Produces per-case expected verdict, Gemma verdict, Italus reconciliation, final card, receipt identity, latency, and reproducibility.

- [ ] **Step 1: Build immutable fixtures** for every card family and POV mode without editing active project drafts.
- [ ] **Step 1a: Include historical-fiction, science-fiction, and genre-neutral fixtures** with independently authored expected verdicts.
- [ ] **Step 2: Add benign edits**, including single-word and multi-paragraph changes that preserve all rules.
- [ ] **Step 3: Add valid corrective edits** that remove a known violation.
- [ ] **Step 4: Add one intentional violation at a time** for direction, beat, restriction, reveal, knowledge boundary, participant, location, event sequence, POV, speech/ability, word count, and prose metrics.
- [ ] **Step 5: Add ambiguous cases** that must produce REVIEW and unavailable-model cases that must produce NOT_EVALUATED/STALE.
- [ ] **Step 6: Exercise the actual HTTP Save Current Text and Save & Revalidate routes** against an isolated project and Ollama.
- [ ] **Step 7: Run at least 500 declared local evaluations** across families; require zero critical false PASS and the declared 99.8% repeatability target.
- [ ] **Step 8: If any required case fails, stop readiness claims, diagnose, patch, rerun the failed family, and rerun the full matrix**.
- [ ] **Step 9: Publish the local matrix report** with the complete confusion matrix and every non-100% result.
- [ ] **Step 10: Commit** tests and report after the matrix passes.

### Task 9: Verify every dependent module and immutable audit path

**Files:**
- Modify as required: `app/services/book_ledger_service.py`
- Modify as required: `app/services/authorship_ledger_service.py`
- Modify as required: `app/services/budget_service.py`
- Modify as required: `app/services/budget_statement_service.py`
- Modify as required: `app/services/author_voice_store_service.py`
- Modify as required: `app/services/author_voice_projection_service.py`
- Modify as required: `frontend/js/book_ledger.js`
- Modify as required: `frontend/js/budget_ledger.js`
- Test: `tests/test_chapter_planning_vnext_dependencies.py`

**Interfaces:**
- Consumes: plan/direction/beat hashes, provider receipts, accepted revisions, and continuity commits.
- Produces: accurate Dashboard/Library status, ledger provenance, actual costs, unchanged Author Voice meaning, and downloadable reports.

- [ ] **Step 1: Write a dependency matrix test** for Dashboard, Book Plan, Chapter Knowledge, Generate, Library, Validation, continuity, Book Ledger, Budget Ledger, Author Voice, and Help.
- [ ] **Step 2: Verify ledger provenance** records recommendation, author selection, edits, approvals, enabled beats, exact provider projection, reopen impact, and final continuity.
- [ ] **Step 3: Verify budgets** count only real provider calls, remain model/provider neutral, and reconcile cumulative totals.
- [ ] **Step 4: Verify Author Voice** still ingests only final accepted chapter text and is not changed by planning-only suggestions.
- [ ] **Step 5: Verify reports and downloads** remain readable and do not expose internal IDs as author-facing descriptions.
- [ ] **Step 6: Run all dependency regressions** and commit only necessary compatibility changes.

### Task 10: Run authorized live provider generation and escalation acceptance

**Files:**
- Create: `scripts/testing/run_chapter_planning_vnext_live_matrix.ps1`
- Create: `docs/testing/chapter-planning-vnext-live-provider-report.md`
- Test: `tests/test_chapter_planning_vnext_live_receipts.py`

**Interfaces:**
- Consumes: isolated test project, saved provider configuration, explicit scenario list, and cost ceiling.
- Produces: new immutable intents, usage events, provider receipts, Pass 1/Pass 2 outputs, validation results, ledger entries, costs, and report evidence.

- [ ] **Step 1: Confirm server, provider access, Ollama readiness, selected models, test project isolation, and cost ceiling** before the first live call.
- [ ] **Step 2: Generate new, continuation, escalation, resolution, no-event continuous-scene, location-transition, reveal-controlled, beats-off, and beats-on chapters through browser HTTP routes**.
- [ ] **Step 2a: Repeat the provider-authority contract on each configured production provider/model family used by Italus**, within the recorded cost ceiling.
- [ ] **Step 3: Verify Pass 1 and Pass 2 authority hashes, word counts, stop reasons, prose metrics, direction, required beats, Canon, reveal, POV, participants, locations, and event order**.
- [ ] **Step 4: Run authorized escalation only where the scenario requires it** and prove the budget ledger records each actual call.
- [ ] **Step 5: Test timeout, provider failure, max-token, partial receipt, idempotency replay block, retry, and restart recovery without unsafe duplicate billing**.
- [ ] **Step 6: If any required live case fails, mark not-ready, repair, issue a new policy identity where necessary, and rerun the entire affected live workflow with new receipts**.
- [ ] **Step 7: Publish observed live pass rate without claiming unsupported 99.8% statistical confidence**.
- [ ] **Step 8: Commit** the non-secret report and live acceptance tests.

### Task 11: Run full author-browser acceptance, performance, and rollback

**Files:**
- Create: `tests/test_chapter_planning_vnext_author_http_acceptance.py`
- Create: `docs/testing/chapter-planning-vnext-browser-acceptance-report.md`
- Update: `frontend/assets/manual/` and Help content only after workflows pass.

**Interfaces:**
- Consumes: the production launcher, browser UI, local engine, provider configuration, and completed Tasks 0–10.
- Produces: author-visible acceptance evidence, performance measurements, storage growth, theme/accessibility results, and rollback proof.

- [ ] **Step 1: Perform the complete author workflow**: plan, prepare knowledge, readiness, generate, progress, review, save, revalidate, exception where eligible, accept, commit continuity, reopen, correct, recommit, and resume the next chapter.
- [ ] **Step 2: Repeat with beats disabled and enabled**, and with an existing migrated plan.
- [ ] **Step 3: Test double-clicks, multiple saves, browser refreshes, two tabs, server restart, Ollama stopped/restarted, Windows atomic-file contention, and slow validation**.
- [ ] **Step 4: Verify all themes, keyboard operation, touch-sized controls, narrow viewport, progress completion, and author-facing error language**.
- [ ] **Step 5: Measure planner load, knowledge compile, generation polling, validation polling, disk growth, and receipt counts against baseline**.
- [ ] **Step 6: Restore the Task 0 snapshot to an isolated environment and prove rollback returns current behavior**.
- [ ] **Step 6a: Turn the feature flag off against data written by the enhanced path** and prove the current application remains readable and usable.
- [ ] **Step 7: Update Help only after UI and copy are final**.
- [ ] **Step 8: Commit** acceptance automation and documentation.

### Task 12: Produce the final production-readiness report and release decision

**Files:**
- Create: `docs/testing/chapter-planning-vnext-final-production-readiness-report.md`

**Interfaces:**
- Consumes: every report and receipt from Tasks 0–11.
- Produces: one explicit `PRODUCTION READY` or `NOT PRODUCTION READY` conclusion.

- [ ] **Step 1: Aggregate results without hiding retries or failed attempts**.
- [ ] **Step 2: Report every layer's numerator, denominator, percentage, model/provider version, cost, and evidence path**.
- [ ] **Step 2a: Separate pre-existing baseline limitations from enhancement regressions**; neither category may be hidden in an aggregate percentage.
- [ ] **Step 3: Publish Gemma/provider versus Italus reconciliation matrices**, including benign, corrective, ambiguous, and violating edits.
- [ ] **Step 4: Classify every remaining gap** as catastrophic, medium, or minimal with reproducibility and release effect.
- [ ] **Step 5: Require zero catastrophic failures, zero unresolved required scenarios, 100% safety-critical correctness, 100% required HTTP acceptance, and at least 99.8% declared stress repeatability**.
- [ ] **Step 6: If the gate fails, state NOT PRODUCTION READY and return to the owning task; do not soften or average away the failure**.
- [ ] **Step 7: If the gate passes, record the exact release revision, snapshot ID, rollback steps, known minimal limitations, and author approval point**.
- [ ] **Step 8: Run `git diff --check`, the complete regression suite, and a final restore smoke test** before the release decision is signed.

## Planned execution order and stop conditions

1. Task 0 is mandatory before any production code change.
2. Tasks 1–3 establish safe planner authority without provider calls.
3. Task 4 connects provider authority only after schema and guardrails pass.
4. Tasks 5–7 add author workflow, validation, and reopen behavior.
5. Task 8 must pass before billable provider acceptance.
6. Task 9 verifies dependent modules before live release testing.
7. Tasks 10–11 use live provider and full browser paths.
8. Task 12 is the only place production readiness may be declared.

At every stage, a failing required case stops forward promotion. The change remains on the development branch while it is repaired. The baseline snapshot is restored only when continued repair is unsafe, data integrity is uncertain, or the author elects to abandon the enhancement; failed code is never promoted into the known-working application merely because most scenarios passed.
