# Chapter Planning vNext Dependency and Audit Report

Date: 2026-12-17  
Branch: `codex/chapter-planning-vnext`  
Scope: isolated worktree only; the current Italus workspace was not modified.

## Result

Task 9 dependency verification passed. This is an implementation checkpoint,
not the final production-readiness decision. Live provider acceptance, complete
author-browser acceptance, performance, rollback, and the final release decision
remain in Tasks 10–12.

## Dependency coverage

| Dependency | Verified behavior |
|---|---|
| Dashboard and Library | Saved Chapter Development, author-confirmed Chapter Direction, and enabled optional-beat count are projected without internal IDs. |
| Book Plan | Development lifecycle remains separate from final continuity state. |
| Chapter Plan | Direction and beats remain additive; optional beats are disabled unless the author enables them. |
| Chapter Knowledge | Only confirmed direction and approved, enabled beats enter generation authority. |
| Generate | Provider projection carries the exact Chapter Direction authority hash and prompt/validation hashes. |
| Validation | Direction is grouped as one author-facing card while preserving typed component evidence. |
| Continuity | Recommit impact is recorded; compatible downstream knowledge can refresh while conflicts stop for author review. |
| Book Ledger | Immutable events record recommendation, author selection, changed planning areas, confirmation, beat approval/enabling, provider projection hashes, and continuity impact. |
| Budget Ledger | Planning-only events create no usage event. Running totals are calculated only from immutable provider usage records and remain provider/model neutral. |
| Author Voice | Planning suggestions do not change Author Voice. Its prose authority remains final Approved Continuity only. |
| Help | Author guidance explains Chapter Development, Chapter Direction, optional beats, author confirmation, and the default-off behavior. |

## Audit behavior

- Chapter planning events are content-addressed JSON records.
- Tampered event content fails the integrity check.
- The immutable record preserves exact planning authority, while author-facing
  reports omit beat IDs, development IDs, knowledge-pack internals, and raw
  authority references.
- Private development reports explain planning history. Publisher disclosure
  reports remain focused on manuscript provenance and do not expose planner
  internals by default.
- Approved Continuity events record whether downstream Chapter Knowledge was
  refreshed, stopped for review, not required, or failed safely.

## Test evidence

Focused dependency gate:

- 54 Python regressions passed.
- `frontend/workspace.js` syntax passed.
- `frontend/js/book_ledger.js` syntax passed.
- Python compilation passed for the changed API and service modules.

Broader regression gate:

- 160 tests passed through
  `scripts/testing/run_chapter_planning_vnext_local_matrix.ps1`.
- The declared semantic fixture matrix covered 650 evaluations.
- Live billable provider calls: none.

## Defects found and corrected during verification

1. The Library omitted Chapter Development, direction confirmation, and enabled
   beat status. These are now visible as author-facing values.
2. The first Book Ledger optional-beat renderer had a missing JavaScript closing
   parenthesis. The syntax gate caught it before commit; it was corrected and
   the complete gate was rerun.
3. The author-facing continuity projection originally copied too much downstream
   diagnostic structure. It now retains status, author message, chapter position,
   and safe retry meaning without exposing internal reference or knowledge IDs.
4. Planning edits were initially inferable only from before/after hashes. The
   ledger now names which planning areas changed while retaining the exact
   immutable authority record.

## Remaining release gates

- Authorized live provider generation and escalation scenarios.
- Failure, timeout, partial-receipt, idempotency, retry, and restart recovery.
- Complete author-browser workflows with beats off and on.
- Theme, accessibility, multi-tab, Windows contention, performance, disk-growth,
  feature-flag fallback, and snapshot rollback checks.
- Final report with an explicit `PRODUCTION READY` or `NOT PRODUCTION READY`
  decision and every observed non-100% threshold.
