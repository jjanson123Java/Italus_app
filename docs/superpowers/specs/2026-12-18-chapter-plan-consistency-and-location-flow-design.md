# Chapter Plan Consistency and Location Flow Design

**Status:** Approved for implementation
**Date:** 2026-12-18
**Extends:** `2026-12-16-chapter-direction-and-optional-beats-design.md`

## Intent

Close cross-field planning gaps before Chapter Knowledge is prepared while avoiding duplicate author entry. Italus derives a chapter Location Flow from saved planning authority, explains its sources, asks for clarification only when the relationship among selected locations is ambiguous, and never treats an unrelated empty Event Sequence as missing travel information.

## Author workflow and order

1. Chapter identity and title.
2. Chapter Selection Summary (the existing Selected for This Chapter data, renamed only).
3. Available Characters & Locations.
4. Advanced POV.
5. Available Events.
6. Chapter Event Sequence, which orders Canon events rather than travel.
7. Story Controls.
8. Generation Kickoff, objective, and restrictions.
9. Chapter Development.
10. Chapter Plan Consistency, including conditional Location Flow.
11. Optional Chapter Beats.
12. Related Canon Events / Possible Next Directions.
13. Find More Canon.
14. Save Chapter Plan.
15. Prepare or Update Chapter Knowledge.

The unsaved-plan notification belongs beside Save Chapter Plan and Chapter Knowledge, not between POV and Canon selection.

## Location policy

Preserve the existing policies:

- `single_parent_inherited_sublocations`
- `multiple_parent_presence_without_inferred_order`

Add the structured policy:

- `multiple_parent_explicit_transitions`

Location Flow is normally derived from relevant positive evidence in Approved Continuity, selected locations, selected Canon scenes/events with location anchors, Generation Kickoff, objective, restrictions, confirmed Chapter Development, and enabled approved beats. Empty or unrelated sections are not listed as deficiencies. Chapter Event Sequence appears in a Location Flow explanation only when it contributes relevant location evidence or conflicts with another authority.

## Location-use meanings

- On-page start/departure
- On-page transit
- On-page intermediate stop
- On-page arrival or ending location
- Future destination not reached
- Reference only
- Separate scene without implied travel
- Chapter-local sublocation

A future destination or reference-only location retains its Canon identity but is excluded from `required_location_refs`. A chapter-local stop may remain local unless the author promotes it to Canon. Narrative memories, reported events, dreams, visions, and hypotheticals do not move the current physical location.

## Derivation and clarification

When authority is sufficient, Italus displays a derived flow with exact author-facing sources. The author confirms the derivation; confirmation marks the Chapter Plan dirty but does not compile Chapter Knowledge.

When authority is ambiguous, Italus displays **Location Flow — More information needed** and offers direct navigation to Generation Kickoff and Chapter Development plus **Define Location Use**. The structured editor reuses existing Canon selections and supports ordered on-page stages, separate scenes, future destination, reference-only use, repeated locations, parallel traveller paths, and chapter-local stops.

The editor is conditional and never mandatory for stationary chapters or confidently derived flows.

## Consistency outcomes

- `PASS`: authorities agree.
- `REVIEW`: meaning is genuinely ambiguous and requires author confirmation or correction.
- `FAIL`: deterministic structural or authority conflict.
- `STALE`: a source changed after the result was produced.

Every non-pass card names the exact sections and fields, quotes their relevant values, explains the conflict in author language, and provides navigation buttons that expand, scroll to, and highlight the affected controls without discarding unsaved work.

The check covers Chapter Development against selected participants and locations, Event Sequence, Story Controls and reveal boundaries, POV, Kickoff, objective, restrictions, Approved Continuity, and optional beats. It never silently rewrites author direction.

## Save and knowledge lifecycle

Derived-flow confirmation and any knowledge-affecting planning change require:

1. Save Chapter Plan.
2. Update Chapter Knowledge.

Before save, a notification lists the changed authority. After save, Chapter Knowledge becomes `Needs Update` and generation remains blocked until compilation succeeds. If compilation fails, the saved plan remains intact and the retry action remains available. Pure display metadata does not stale Chapter Knowledge.

Results are bound to exact Plan, Continuity, and policy hashes. Reopened upstream chapters invalidate affected downstream derivations and knowledge without erasing downstream plans or drafts.

## Generation and validation

The same confirmed Location Flow and consistency identity must reach initial generation, both provider passes, bounded repair, replacement generation, escalation, local revalidation, acceptance, continuity, and ledger evidence.

Required Location validation becomes role-aware. It requires only on-page locations, permits future destinations and references, enforces stated arrival/non-arrival boundaries, respects parent/sublocation inheritance, and does not infer travel between separate scenes.

The author-facing Validation page extends the existing Required Locations details instead of creating a card for every movement stage.

## Compatibility and release conditions

Existing plans remain backward-readable and do not gain fabricated travel order. The feature is additive, project-neutral, genre-neutral, and deterministic-first. Local semantic assistance may interpret ambiguous prose but cannot convert ambiguity into silent authority.

Release requires service, HTTP, browser, theme, accessibility, concurrency, restart, knowledge-staleness, reopen, generation, validation, ledger, and rollback tests. Stationary, travel, arrival, destination-not-reached, separate-scene, parallel-route, flashback, chapter-local-stop, repeated-location, and cross-chapter continuity cases must pass.
