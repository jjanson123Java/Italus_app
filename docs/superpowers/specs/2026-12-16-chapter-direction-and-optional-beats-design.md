# Chapter Direction and Optional Beats Architecture

**Status:** Proposed design for author approval
**Date:** 2026-12-16
**Scope:** Chapter Planner, Chapter Knowledge, provider prompting, validation, continuity, and ledger integration
**Production changes:** None in this design phase

## 1. Intent

Improve Chapter Planning so Italus can support both event-driven and continuity-driven chapters without forcing every chapter to introduce a new Canon event or a new scene. The author remains responsible for the story direction. Italus organizes that direction, explains its recommendations, detects conflicts, and compiles an exact provider-facing Chapter Knowledge package.

The design also introduces optional, author-approved beats. Beats exist to add distinct execution guidance when the approved plan is too broad or too thin for the configured chapter length. They must never become a second source of Canon, silently override continuity, or merely paraphrase the existing kickoff and objective.

## 2. Goals

1. Support chapters that introduce events, continue developments, escalate them, reach an apex, resolve them, show aftermath, or transition.
2. Treat one continuous scene as a valid chapter structure.
3. Preserve complete Story Control and reveal-thread authority.
4. Compile a positive Chapter Direction for continuation chapters even when no Canon event is selected.
5. Allow optional beats only after author review and approval.
6. Keep the existing two-pass provider workflow.
7. Give both provider passes the same Chapter Direction and approved-beat authority.
8. Preserve source identity and ledger history for every recommendation and author decision.
9. Detect conflicts before Chapter Knowledge is prepared and again against returned prose.
10. Remain genre-neutral and project-neutral.

## 3. Non-goals

1. Do not replace Canon, Book Plan, Story Controls, reveal scheduling, Approved Continuity, POV, or prose rules.
2. Do not require every chapter to contain a new event, new location, new reveal, or multiple scenes.
3. Do not automatically accept AI-suggested beats.
4. Do not use beat counts as a guarantee of final word count.
5. Do not replace the standard composition and editorial passes with progressive multi-call generation.
6. Do not mutate Master Canon from Chapter Planning.
7. Do not treat a planning suggestion as established continuity before author acceptance.

## 4. Author-facing terminology

| Internal concern | Author-facing label |
|---|---|
| `progression_type` | Chapter Development |
| `chapter_progression_contract` | Chapter Direction |
| `starting_state` | Where this chapter starts |
| `progression_obligation` | What must advance |
| `ending_condition` | Where this chapter leaves the story |
| `scene_structure` | Chapter shape |
| `development_thread` | Active development |
| `approved_beats` | Optional Chapter Beats |

The word **contract** remains internal. It does not appear as the principal author-facing term.

## 5. Authority hierarchy

From highest to lowest:

1. Master Canon and historical truth
2. Canon for This Book and the Book Plan
3. Reveal boundaries and complete Story Controls
4. Approved Continuity and actual development state
5. Chapter Plan selections and complete Story Controls
6. POV and character-knowledge authority
7. Author-approved Chapter Direction
8. Author-approved optional beats
9. Author Voice within the authority above
10. Prose rules and quantitative targets

Optional beats can clarify execution but cannot override any higher authority.

## 6. Four distinct planning concepts

### 6.1 Canon Event

An objective story or historical occurrence. A chapter may introduce, discuss, react to, remember, investigate, or show consequences of an event. A continuation chapter may require no new Canon event.

### 6.2 Active Development

A book-level thread that may span several chapters. It can reference a Canon event, Story Control, book arc, relationship, mystery, obligation, investigation, or an author-defined development.

Example lifecycle:

`introduced -> continuing -> escalating -> apex -> resolving -> resolved -> aftermath`

The lifecycle is descriptive planning metadata, not new Canon.

### 6.3 Chapter Direction

The positive writing assignment for the current chapter:

- Where the chapter starts
- Which active development is primary
- How it advances in this chapter
- What must happen
- The intended ending condition
- Whether the chapter is one continuous scene, multiple scenes, a transition, or aftermath
- What remains unresolved

### 6.4 Optional Chapter Beats

Subordinate actions, obstacles, exchanges, decisions, or consequences beneath a Chapter Direction item. Beats may be:

- Deterministically extracted from approved plan data
- Proposed as expansion options
- Written directly by the author

Only explicitly approved and enabled beats enter Chapter Knowledge.

## 7. Author workflow

1. Select Book and Chapter; enter the optional title and decorator.
2. Review the automatically loaded continuity handoff. Chapter 1 instead loads its starting state from approved Book/Canon authority.
3. Choose **Chapter Development**:
   - Introduce
   - Continue
   - Escalate
   - Reach apex
   - Resolve
   - Show aftermath
   - Transition
4. Select the primary active development and optional secondary developments.
5. Select Canon characters, locations, scenes, objects, and events as applicable.
6. Configure event role, placement, relationship, anchor, and objective when an event applies.
7. Select complete Story Controls and reveal threads when applicable.
8. Configure POV type, omniscient style, and interior-access characters.
9. Enter optional kickoff, objective, restrictions, and prior-ending reminder.
10. Review **Chapter Direction**:
    - Where this chapter starts
    - What must advance
    - Where this chapter leaves the story
    - Chapter shape
    - What remains unresolved
11. Optionally extract, add, edit, reorder, and approve Chapter Beats.
12. Save Chapter Plan.
13. Prepare or update Chapter Knowledge.
14. Check generation readiness.
15. Generate using the existing two-pass workflow.
16. Validate, edit, accept, and commit Approved Continuity.

## 8. Chapter Development recommendation

Italus may recommend a value, but the author makes the final choice. The recommendation must be explainable and primarily deterministic.

### 8.1 Recommendation signals

| Recommendation | Evidence |
|---|---|
| Introduce | Selected event/control is not established in Approved Continuity |
| Continue | Active development remains unresolved and no resolving authority is selected |
| Escalate | Selected control increases certainty, conflict, danger, cost, or narrative weight |
| Reach apex | Book Plan or active-development schedule places the decisive turn here |
| Resolve | Selected authority explicitly completes the active development |
| Aftermath | Prior event is completed and the objective concerns its consequences |
| Transition | Primary location, time period, viewpoint focus, or development changes |

### 8.2 UX

The selector shows one visible definition below the selected value. Essential guidance is never tooltip-only.

Example:

> **Suggested: Continue**
> Continues an unresolved development from Approved Continuity without replaying it.
> **Why:** Chapter 3 leaves Luca's access problem unresolved. Chapter 4 selects no new Canon event and tests a practical route.

If signals are ambiguous, Italus does not guess:

> Italus cannot determine whether this chapter continues or escalates the development. Choose the intended direction.

Once the author selects a value, Italus never silently changes it. Later conflicting selections create a warning.

## 9. Continuity handoff

Approved Continuity automatically supplies:

- Prior accepted chapter and exact version identity
- Current characters and location state
- Established facts and completed events
- Character knowledge boundaries
- Active developments and unresolved obligations
- Physical state
- Facts that must not be rediscovered

The author selects which active development is primary and which are secondary. The author does not paste the prior manuscript.

The starting state is normally locked. Changing it requires either an intentional on-page transition in the current chapter or reopening/correcting the earlier accepted chapter.

For Chapter 1, there is no prior Approved Continuity. Italus derives a proposed starting state from approved Canon for This Book, Book Plan, selected opening event/Story Control, and author direction. The author must confirm it before Chapter Knowledge is prepared.

## 10. Chapter Direction structure

Proposed internal shape:

```json
{
  "schema_version": "chapter_direction_v1",
  "development_type": "continue",
  "primary_development_ref": {
    "kind": "author_development",
    "development_id": "luca-sustainable-access"
  },
  "secondary_development_refs": [],
  "starting_state": {
    "summary": "Luca needs an ordinary reason to reach the slope.",
    "approved_continuity_revision": "8",
    "source_chapter": {"book_number": 1, "chapter_number": 3},
    "locked": true
  },
  "progression_obligation": {
    "summary": "Luca tests a longer flock route as a credible concealment practice.",
    "source_refs": ["chapter_objective", "generation_kickoff"]
  },
  "ending_condition": {
    "summary": "Luca determines whether the route works and what limitation remains.",
    "development_state_after": "continuing"
  },
  "chapter_shape": "continuous_scene",
  "unresolved_refs": [],
  "author_confirmed": true,
  "source_plan_sha256": "...",
  "source_continuity_sha256": "..."
}
```

### 10.1 Requiredness

Generation readiness requires a valid Chapter Direction, not a new event and not multiple scenes.

A Chapter Direction may be satisfied by:

- An assigned event and consequence
- A Story Control development
- A kickoff/objective with an explicit action and intended result
- Approved Continuity plus an author-entered progression and ending condition

Characters and locations alone are context and cannot satisfy positive progression.

## 11. Active developments across chapters

Book Planning should own planned development identity and optional scheduled stages. Approved Continuity owns actual achieved state.

Proposed reference kinds:

- `canon_event`
- `story_control`
- `book_arc`
- `relationship`
- `mystery`
- `continuity_obligation`
- `author_development`

A chapter may have one primary development and multiple secondary developments. This avoids forcing complex chapters into a single thread while keeping the main direction clear.

Proposed Book-level registry shape:

```json
{
  "development_id": "luca-sustainable-access",
  "title": "Luca establishes sustainable access to Italus",
  "source_refs": ["book_arc", "chapter_2_objective"],
  "planned_introduction": {"book_number": 1, "chapter_number": 2},
  "planned_apex": null,
  "planned_resolution": null,
  "status": "active",
  "author_owned": true
}
```

The registry stores planned identity and scheduling. Approved Continuity stores what actually occurred. Italus never marks a planned stage achieved merely because it appeared in a plan.

On Approved Continuity commit, Italus records the actual post-chapter state. If an accepted chapter is reopened, downstream Chapter Knowledge becomes stale and is automatically rebuilt after recommit according to existing continuity rules.

## 12. Optional Chapter Beats

### 12.1 When beats are useful

Beats are useful when they add distinct authorized execution material:

- A concrete action
- An obstacle
- An exchange
- A decision
- A consequence
- A transition required by selected authority

They are not useful when they merely restate the kickoff, objective, or one another.

### 12.2 Thin-plan behavior

If the plan contains only a participant, a location, and a broad objective, Italus reports:

> The chapter has a valid direction, but it does not contain enough distinct approved development to create useful beats for the configured word target.

Italus must not manufacture several generic beats. The author may:

- Add progression detail manually
- Select an event or Story Control
- Request expansion suggestions
- Generate without optional beats and accept the risk of a thin draft

### 12.3 Beat schema

```json
{
  "beat_id": "beat_...",
  "parent_direction_item_id": "progression_obligation",
  "title": "Test whether the route appears ordinary",
  "instruction": "Show Luca managing the flock while observing whether the route attracts attention.",
  "origin": "author|extracted|suggested",
  "source_refs": ["chapter_objective"],
  "approved": true,
  "required_in_prose": false,
  "pinned": false,
  "dependencies": [],
  "ordinal": 2,
  "source_plan_sha256": "...",
  "source_continuity_sha256": "..."
}
```

### 12.4 Beat controls

The author may:

- Edit title and instruction
- Add or delete beats
- Approve or reject suggestions
- Reorder beats within the same parent item
- Mark an author-approved beat as required or advisory
- Disable beat inclusion without deleting saved beat drafts

The author cannot drag a beat into a different parent development. That changes Chapter Direction and must be edited at the parent level.

### 12.5 Reordering checks

Before accepting a reorder, Italus checks:

- Explicit `precedes`, `follows`, and `immediately_after` relationships
- Chronology
- Location transitions
- Character arrival and departure
- Knowledge acquisition before use
- Reveal prerequisites
- Setup before consequence
- Cause before reaction
- Decision before outcome
- Required opening and ending conditions

Pinned beats cannot move. Invalid reorders are blocked; ambiguous semantic relationships become REVIEW.

## 13. Beat recommendation and conflict checking

### 13.1 Extraction

Deterministic extraction reads only approved plan fields and retains source references. It does not add story content.

### 13.2 Expansion suggestions

Expansion suggestions are staged drafts. They may be generated locally or by a configured provider, but:

- The UI must identify whether the suggestion is local, billable, or deterministic.
- Provider suggestions create an immutable usage/receipt record.
- Suggestions never enter Chapter Knowledge until approved.
- The model receives the complete authority package, not isolated keywords.
- Suggestion requests use an idempotency key derived from project, book/chapter, source Plan hash, Continuity hash, and suggestion policy version.
- A later request never overwrites an immutable suggestion receipt or an author-edited beat draft.

### 13.3 Pre-approval guardrails

Every beat is checked against:

1. Selected participants
2. Selected locations and transitions
3. Canon and historical truth
4. Approved Continuity
5. Story Controls
6. Reveal boundaries
7. Chapter restrictions
8. POV and character knowledge
9. Development stage
10. Duplicate/replayed material
11. Parent sequence and dependencies

Outcomes:

- PASS: eligible for approval
- REVIEW: author judgment required
- FAIL: cannot enter Chapter Knowledge
- STALE: parent Plan or Continuity changed

An author cannot use beat approval to override Canon, reveal, or continuity authority. The governing plan must be amended first.

## 14. Chapter Knowledge vNext

Chapter Knowledge remains the single generation package. Do not create a parallel beat authority file.

Add:

```json
{
  "chapter_direction": {},
  "chapter_beats": {
    "enabled": false,
    "approved_beats": [],
    "source_plan_sha256": "...",
    "source_continuity_sha256": "..."
  }
}
```

The compiler includes:

- Existing Canon and Book authority
- Complete Story Controls and reveal boundaries
- Approved Continuity and prior ending context
- Required participants and locations
- Required event sequence when applicable
- Chapter Direction for every chapter
- Approved optional beats when enabled
- POV, restrictions, prose rules, and word contract
- Provenance and dependency hashes

`advanced_sequence` must either be migrated into Chapter Direction/beat fields or retired. It must not remain saved but provider-inert.

## 15. Provider projection and two-pass behavior

### Pass 1

The provider receives the provider-safe Chapter Direction and enabled approved beats as part of `generation_task`.

### Pass 2

The editorial request must explicitly preserve:

- Chapter Direction
- Required event order when applicable
- Required beats
- Reveal and restriction boundaries
- Already-passing quantitative metrics

Pass 2 must not invent, remove, reorder, or reinterpret approved story development.

### Word count

Beat planning estimates content sufficiency; it does not guarantee word count. Italus remains responsible for counting returned prose and applying the established bounded repair or rejection policy.

Do not display a false-precision word capacity. Prefer qualitative states:

- Sufficient distinct approved development
- Possibly thin for target
- Insufficient distinct approved development

If numeric estimates are retained, label them advisory ranges and never use them as acceptance evidence.

## 16. Validation

### 16.1 Pre-generation

Validate:

- Chapter Direction completeness
- Source identity and freshness
- Active-development legality
- Authority conflicts
- Beat conflicts and dependencies
- Beat/plan/continuity hashes

### 16.2 Post-generation

Add provider-neutral validation rules for:

- Starting-state consistency
- Required progression achieved
- Ending condition achieved or intentionally left open
- Required beats represented
- Forbidden beat outcomes absent
- No replay of completed events

Advisory beats do not create blocker cards. Required beats roll up under one **Chapter Direction** card with expandable evidence to avoid card explosion.

The existing deterministic and local semantic reconciliation matrix remains authoritative for final cards.

## 17. Ledger and provenance

Record:

- Italus recommendation and rationale
- Author-selected Chapter Development
- Starting-state source identity
- Chapter Direction edits and author confirmation
- Beat origin: extracted, suggested, or author-written
- Model/provider used for suggestions
- Beat approval, rejection, reordering, enabling, and disabling
- Chapter Knowledge compile identity
- Exact direction/beat package sent to each provider pass
- Validation results and author exceptions

Planning suggestions add zero manuscript words. Only accepted manuscript text affects authorship wording percentages.

## 18. UX design

### 18.1 Chapter Development selector

Use one compact selector with a visible dynamic definition. Tooltips contain only supplemental examples.

### 18.2 Continuity handoff

Auto-populated panel. The author selects the active development; no manual paste is required.

### 18.3 Chapter Direction

Compact summary with:

- Where this chapter starts
- What must advance
- Where this chapter leaves the story
- Chapter shape
- What remains unresolved

Derived fields show their source. Editable fields are clearly distinguished.

### 18.4 Optional beats

Default disabled. Suggestions may remain visible while disabled. The panel shows:

- Source for every beat
- PASS/REVIEW/FAIL/STALE guardrail status
- Required or advisory status
- Include-approved-beats toggle

### 18.5 Context-sensitive help

Show a concise definition below the current selector. Show “Why Italus suggests this” when a recommendation exists. Do not rely on hover alone.

## 19. Backward compatibility and migration

1. Existing chapter plans load with no approved beats and beat inclusion disabled.
2. Infer an initial Chapter Development recommendation but do not save it automatically.
3. Existing event-driven chapters derive a draft Chapter Direction from event placements, objective, and continuity.
4. Existing continuity-driven chapters derive a draft from Approved Continuity, kickoff, and objective.
5. Require author confirmation before the migrated direction becomes provider authority.
6. Preserve existing immutable generation and validation receipts.
7. Bump Chapter Plan, Chapter Knowledge, projection, and validation policy identities so incompatible receipts remain audit-only.
8. Do not introduce runtime exceptions that special-case developmental Italus Saga data.
9. Existing Chapter 1 plans derive starting state from Book/Canon authority rather than requiring nonexistent prior continuity.

## 20. Prioritized gap register

### Critical

1. **No unified positive progression for continuity-driven chapters.** Chapter 4 carries continuity and rules but has an empty required event sequence.
2. **`advanced_sequence` is stored but not compiled into provider-facing execution authority.** It is currently a misleading field.
3. **Optional-field contradiction.** Chapter Plan describes kickoff and objective as optional, while the current generation projection requires both to be non-empty when a narrative source is present.
4. **No active-development lifecycle.** Italus cannot reliably distinguish introduce, continue, escalate, resolve, and aftermath across chapters.
5. **Generic beat manufacture causes drift.** The live Chapter 4 experiment repeated discovery and contradicted the accepted handoff.

### High

6. **No pre-approval beat guardrail pipeline.** Suggested beats could introduce unauthorized participants, locations, facts, reveals, or resolutions.
7. **No beat source/staleness identity.** Plan or continuity changes could leave apparently approved but obsolete beats.
8. **Pass 2 preservation is not yet direction-aware.** It preserves event order and rules but has no Chapter Direction authority to preserve.
9. **No final Chapter Direction validation.** Current cards cannot prove that a continuation chapter advanced and ended as planned.
10. **No multi-thread chapter model.** One chapter may advance a primary and one or more secondary developments.
11. **Numeric capacity estimates risk false confidence.** Beat count does not predict word count reliably.

### Medium

12. **UX complexity.** Additional planning controls can overwhelm authors unless progressive disclosure is used.
13. **Recommendation explainability.** A recommendation without visible evidence may be treated as arbitrary AI direction.
14. **Suggestion cost ambiguity.** Provider-backed planning suggestions must be labeled billable and recorded even if the project is never generated.
15. **Local model availability.** Semantic beat checks need clear behavior when Ollama/local validation is unavailable.
16. **Reopen propagation.** Reopening an accepted chapter must invalidate affected downstream directions, beats, and Chapter Knowledge without corrupting history.
17. **Location continuity.** Transition chapters must distinguish inherited parent location from an actual move.
18. **Required/advisory ambiguity.** Optional beats must not all become hard validation cards.

### Lower but necessary before release

19. Keyboard and touch accessibility for reordering
20. Theme consistency
21. Clear empty states and author-facing error language
22. Help/manual coverage
23. Export and ledger terminology

## 21. Failure boundaries

- No event selected is valid for a continuation chapter.
- No Story Control selected is valid when no controlled reveal/development is scheduled.
- Characters and locations alone cannot create positive story movement.
- Missing Chapter Direction blocks production generation after migration/author confirmation rules are enabled.
- Missing optional beats never blocks generation.
- A failed suggested beat does not invalidate the Chapter Plan; it remains unapproved.
- Local validation unavailable never converts a semantic beat to PASS.
- Provider suggestion failure does not mutate the saved Chapter Plan.
- Ledger and immutable receipts survive retries and policy changes.

## 22. Verification strategy

### Unit and contract

- Schema normalization and hashing
- Recommendation rules with reasons
- Direction compilation for every development type
- Beat provenance and staleness
- Dependency-aware reordering
- Backward-compatible loading

### Integration

- Chapter Plan -> Chapter Knowledge -> projection -> Pass 1 -> Pass 2 -> validation
- Event-driven Chapter 3 fixture
- Continuity-driven Chapter 4 fixture with no new event
- One continuous-scene fixture
- Location-transition fixture
- Reveal conflict fixture
- Reopened-chapter downstream invalidation
- Ledger recording

### Live HTTP author flows

- Save Plan, prepare knowledge, generate, validate, accept, and commit continuity
- Toggle beats off/on
- Edit and reapprove a beat
- Attempt invalid reorder
- Local validator unavailable
- Provider suggestion billed and receipted
- Pass 2 preserves Chapter Direction and required beats

### Production readiness gates

- No live Chapter 4 repetition or rediscovery
- No unauthorized reveal or location/participant drift
- Word-count contract correctly measured by Italus
- All cards complete with no unexplained UNKNOWN
- Old receipts remain immutable and incompatible policy results are audit-only

## 23. Recommended implementation order

1. Add internal Chapter Direction and active-development schemas.
2. Compile `advanced_sequence` or migrate it; eliminate provider-inert behavior.
3. Extend Approved Continuity with actual development-state results.
4. Extend Chapter Knowledge and provider projection.
5. Add Chapter Development and Chapter Direction UX with visible help.
6. Add deterministic extraction and pre-approval guardrails.
7. Add optional beats, staleness, dependencies, and reordering.
8. Extend both provider passes and final validation.
9. Add ledger/provenance and migration.
10. Run isolated and live HTTP acceptance matrices before production approval.

## 24. Design decisions made in this specification

- Chapter Knowledge remains the single provider authority package.
- Chapter Direction, not Scene Sequence, is the required positive progression abstraction.
- One continuous scene is valid.
- No new event is required for continuation chapters.
- Beats are optional and default disabled.
- Beat extraction may organize existing authority but may not invent content.
- Expansion suggestions require author approval.
- Standard two-pass generation remains the production workflow.
- One primary development plus optional secondary developments balances clarity and complexity.
- Essential selector help is visible; tooltips are supplemental.

## 25. Reopen impact and Validation & Review presentation

Reopening a chapter does not delete downstream planning, beats, knowledge, drafts, receipts, or ledger history. It marks only dependent derived artifacts for impact analysis.

### 25.1 Text-only correction

1. The accepted Chapter Plan, Chapter Direction, and approved beats remain unchanged.
2. The author saves and revalidates the corrected text.
3. The author accepts it and recommits Approved Continuity.
4. Italus automatically refreshes the immediate next planned chapter's continuity handoff and compatible Chapter Knowledge.
5. The author is not required to save an unchanged downstream Chapter Plan again.

### 25.2 Planning and text correction

1. The correction cycle unlocks the affected Chapter Plan.
2. The author saves the amended plan once.
3. Italus rebuilds that chapter's Chapter Knowledge before prose is revalidated or regenerated.
4. Acceptance and Approved Continuity recommit close the correction cycle.
5. Italus compares the new continuity result with downstream dependency hashes and refreshes only compatible derived artifacts.

### 25.3 Downstream result

- Compatible wording or factual changes refresh automatically and preserve the downstream plan and draft.
- A possible semantic conflict produces REVIEW with exact affected authority and prose evidence.
- A demonstrated contradiction produces FAIL and blocks downstream acceptance, but never deletes the draft.
- Pending impact analysis is STALE, not FAIL.
- An accepted downstream chapter requires an explicit correction cycle when the upstream change materially contradicts it.

### 25.4 New grouped validation presentation

The enhancement adds at most two grouped cards rather than one card per beat:

1. **Chapter Direction**: starting state, required advancement, intended ending state, unresolved items, and required approved beats.
2. **Upstream Continuity Impact**: present only when an upstream recommit can affect the displayed chapter.

Required beats expand beneath Chapter Direction. Advisory beats do not create blocker cards. Existing restriction, reveal, POV, participant, location, event, and prose-rule cards remain authoritative.

## 26. Pre-change safety snapshot and restoration gate

No production implementation begins until the currently working application has a verified, restorable baseline snapshot.

The baseline must include:

- Git commit, branch, status, tracked diff, and an inventory plus hashes for untracked production source files
- A source archive of runtime application code, frontend assets, rules, launch scripts, migrations, and tests needed to reproduce the current application
- A separately protected project-data snapshot containing plans, knowledge packs, accepted drafts, Approved Continuity, immutable provider and semantic receipts, ledger data, author voice, and budget records
- Python and package versions, Ollama version and model manifests, operating-system details, and non-secret provider/model configuration
- Current API contracts and representative responses for Dashboard, Book Planner, Chapter Planner, Chapter Knowledge, Generate, Validation & Review, continuity, ledgers, budget, and Author Voice
- Browser screenshots for every supported theme and the principal current workflows
- A baseline test report for generation, Save & Revalidate, acceptance, recommit, reopen, ledger, and downloads
- Checksums and a human-readable snapshot manifest

The snapshot is not considered complete until it is restored into an isolated directory, started on alternate ports, and its smoke tests pass. Secrets, API keys, caches, virtual environments, model blobs, temporary files, and unrelated development backups are excluded or recorded by manifest rather than copied.

Historical receipts remain immutable. Snapshot and rollback operations never rewrite them.

Implementation begins on an isolated development branch/worktree after the snapshot passes. A `chapter_planning_vnext` feature flag defaults off. Before it can become provider authority, the new compiler runs in shadow mode against representative existing plans and records differences without changing readiness, prompts, receipts, or author data. Schema changes remain additive and readable by the current application until the rollback rehearsal proves otherwise.

## 27. Verification and reliability policy

### 27.1 Required test layers

1. Pure unit and schema tests
2. Contract, normalization, hashing, and migration tests
3. Service integration tests across every changed dependency
4. Deterministic Italus validation tests
5. Local Gemma semantic tests when deterministic evidence is insufficient
6. Live provider tests for both generation passes and escalation when expressly authorized
7. Real HTTP browser workflows performed as an author
8. Restart, retry, idempotency, concurrency, file-lock, and failure-recovery tests
9. Cross-theme, accessibility, responsive layout, and author-facing copy tests
10. Restore rehearsal and production rollback drill

Mocked provider success does not establish production readiness. A live test must create new intents, usage events, immutable receipts, ledger entries, and returned prose or semantic results through the same HTTP route used by the browser.

### 27.2 Edit and verdict matrix

Every validation family is tested with:

- Benign edits that should preserve PASS
- Valid corrective edits that turn a known violation into PASS
- Intentional violations that must produce FAIL
- Ambiguous evidence that must produce REVIEW rather than false PASS or false FAIL
- Unavailable local model behavior that must produce NOT_EVALUATED/STALE with recovery guidance
- Unchanged saved text and compatible immutable receipt reuse
- Changed text, changed rules, changed Chapter Knowledge, changed model/prompt policy, and incompatible receipt rejection

The matrix covers Chapter Direction, required beats, Story Controls, restrictions, reveals, knowledge boundaries, POV variants, participants, locations and inherited sublocations, required events and order, word count, punctuation/prose rules, continuity impact, and author-facing evidence.

Expected results are authored independently from the production classifier. A test may not generate its expected verdict by calling the same normalization, routing, or reconciliation method it is testing. The fixture set includes historical-fiction, science-fiction, and genre-neutral projects so hardcoded Italus Saga vocabulary cannot pass as global semantic behavior.

### 27.3 Gemma and Italus responsibilities

- Italus proves deterministic facts without calling Gemma when evidence is decisive.
- Italus records why Gemma was unnecessary.
- Meaning-dependent cases send the exact current text, governing proposition, subject identity, authority source, and relevant context to Gemma.
- Italus reconciles every Gemma verdict against deterministic facts, rule polarity, subject binding, evidence identity, and current policy before displaying a final card.
- Gemma disagreement never silently overwrites deterministic truth.
- A false Gemma verdict must be corrected by Italus or safely downgraded to REVIEW.

### 27.4 Reliability thresholds

- Safety-critical cases require **100% observed correctness**: no false PASS for Canon, reveal, restriction, POV, continuity, required participant/location/event, receipt identity, ledger cost, or provider authority.
- Deterministic unit, contract, migration, and integration suites require **100% pass**.
- Required live HTTP acceptance scenarios require **100% pass in the approved matrix**.
- Repeatability stress testing targets **99.8% or higher** across the declared sample. A percentage is never reported without numerator, denominator, repeated-run count, model/provider versions, and confidence limitations.
- Any result below 100% is listed individually with severity, reproducibility, affected workflow, and reason it does or does not block release.
- A small live sample cannot prove 99.8% statistical reliability. It can report only the observed pass rate; the deterministic and local stress matrices supply the larger repeatability sample.

The enhancement is never called production-ready while a required scenario is failing, incomplete, timed out without resolution, or represented only by a mock.

## 28. Cross-module dependency verification

The implementation and test plan must trace changed Chapter Plan fields through:

- Book Plan and active development threads
- Chapter Plan storage, migration, locking, reopen, and versioning
- Chapter Knowledge compilation and status
- Generation readiness and selectors
- Provider projection, Pass 1, Pass 2, repair, escalation, and usage receipts
- Validation & Review cards, evidence, saved revisions, acceptance, and Approved Continuity
- Dashboard writing position and project progress
- Library Books, Chapters, Scenes, Locations, Characters, and Events
- Book Ledger, chapter/book publisher reports, before-and-after edits, and report downloads
- Budget Ledger, live costs, model summaries, invoice status, and exports
- Author Voice accepted-chapter ingestion and book/series baseline behavior
- Book Knowledge and next-chapter automatic refresh
- Help/manual, themes, accessibility, progress indicators, error messages, and server restarts

Unchanged modules still receive regression tests proving that the new fields neither disappear nor alter their existing behavior unexpectedly.

## 29. Failure severity and final verification report

### Catastrophic

Data loss or corruption; immutable receipt alteration; wrong-project or wrong-chapter generation; unauthorized Canon/reveal/continuity disclosure accepted as PASS; incorrect ledger cost or provider attribution; unrecoverable migration; failed rollback; or silent provider replay. Any catastrophic result blocks release.

### Medium

A required workflow is blocked, a semantic result becomes unexplained REVIEW/NOT_EVALUATED, downstream knowledge is left stale, a progress state hangs, a report omits required evidence, or a module displays materially incorrect status without corrupting authority. Medium failures must be fixed and retested before production approval unless the author explicitly accepts a narrowly documented noncritical limitation.

### Minimal

Cosmetic spacing, nonblocking copy, minor responsive behavior, or an accessibility defect that does not alter authority or data. Minimal failures remain visible in the report and reduce the reported result below 100% until fixed or explicitly accepted.

The final report records:

- Baseline snapshot ID and successful restore evidence
- Exact source revision and runtime environment
- Changed files and dependency map
- Test cases by layer, workflow, card family, edit type, and model/provider
- Expected verdict, Gemma/provider verdict, Italus reconciliation, and displayed result
- Pass/fail/retry counts and observed reliability percentages
- Live usage events, receipts, costs, stop reasons, and invoice-reconciliation status
- Every failure with severity and reproducibility
- Performance, storage growth, Windows file-lock, restart, and concurrency findings
- Rollback rehearsal results
- Remaining limitations and an explicit production-ready or not-ready conclusion
- Differences from the known-working baseline, including pre-existing limitations that were not caused by the enhancement
