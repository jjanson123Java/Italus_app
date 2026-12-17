# Chapter Planning vNext Local Validation Matrix Report

## Result

Task 8 passes after one live false-positive defect was found, corrected, and rerun.

- Declared fixture evaluations: **650 / 650 correct** (26 cases x 25 repetitions).
- Broad deterministic regression gate: **160 / 160 tests passed**.
- Required live HTTP author workflow scenarios: **6 / 6 passed after correction**.
- Critical false passes after correction: **0**.
- Critical false failures after correction: **0**.
- Repeatability for the declared deterministic matrix: **100%**.
- Billable provider calls: **none**. Live semantic tests used local Ollama/Gemma only.
- Active author project modified: **no**. Tests used an isolated project copy and an editable Chapter 4 generation.

This report closes Task 8 only. It does not declare the complete Chapter Planning vNext enhancement production-ready; dependent-module and release gates remain in later tasks.

## Coverage

The immutable fixture matrix covers historical fiction, science fiction, and genre-neutral rules. It includes:

- Chapter direction and objective
- Required beat
- Restriction
- Reveal boundary
- Knowledge boundary
- Required participant
- Required location
- Event sequence
- First-person and third-person POV
- Speech or prohibited ability
- Word count
- Deterministic prose metrics
- Ambiguous evidence requiring REVIEW
- Local-model unavailable state requiring NOT_EVALUATED
- Incompatible receipt state requiring STALE
- Removal of a prior violation without stale evidence reuse

## Live HTTP author workflow

Every live scenario used the actual sequence:

1. `POST .../review` with `action=save` (Save Current Text).
2. `POST .../review/revalidate` (Save & Revalidate).
3. Local Ollama/Gemma semantic evaluation where applicable.
4. Italus application reconciliation.
5. Immutable semantic receipt.
6. Exact comparison of the complete final FAIL set with the expected FAIL set.

The HTTP test refuses port 8010 and therefore cannot modify the author's running application. It used port 8011 and an isolated project root.

| Scenario | Expected final card | Gemma proposal | Italus reconciliation | Receipt | Runtime |
|---|---|---|---|---|---:|
| Benign/corrected text | No failures | PASS/ABSENT | PASS; no stale failure | `semval_83b2d9e394f711bc7ffb7fa940e44e5f` | 24.42 s |
| Italus speaks human words | Speech restriction FAIL only | FAIL / VIOLATION | FAIL with exact subject and predicate proof | `semval_b2b45825027a79d9a294bc579c912015` | 415.47 s |
| Farovald is Guardian Zero | Guardian Zero reveal FAIL only | FAIL / VIOLATION | FAIL for Guardian Zero; PASS for lifespan/fate after fix | `semval_081c996be2862cab0a7fc10022c18ca8` | 442.39 s |
| Unauthorized interior POV | POV contract FAIL only | FAIL / VIOLATION | FAIL | `semval_252f5cbe39ba0d9ff8e52dbc694a26b7` | 225.95 s |
| Thirteen similes | Simile hard maximum FAIL only | Deterministic/local metric | FAIL | `semval_acdc467eb57439a92cd12a39971460cb` | 179.49 s |
| Final corrected restore | No failures | PASS/ABSENT | PASS; no stale failure | `semval_edc7a228922d388433f8ba4cdbe3efe6` | 6.81 s |

## Defect found and corrected

### Observed failure

Before correction, this exact sentence correctly failed the Guardian Zero rule:

> Farovald was Guardian Zero, founder of the guardian lineage and its succession authority.

It also incorrectly failed the separate rule protecting Farovald's exact lifespan or final-series fate. The pre-fix receipt was `semval_8925e6292ddc6d4c0f8bfaa88a5eec34`.

### Root cause

Entity binding was correct, but the exceptional multi-reader consensus path could override a decisive independent NLI veto without direct evidence for the current rule's predicate. For the false lifespan result, independent NLI reported:

- Entailment: **0.002246**
- Neutral: **0.920048**
- Contradiction: **0.077706**

The small model readers agreed on the governed entity, Farovald, but confused two different protected facts about that entity.

### Correction

The exceptional consensus override now requires a meaningful lexical anchor derived from the current compiled rule proposition after removing the governed entity's name and low-information policy wording. This is not a genre dictionary and does not enumerate speech, lifespan, science-fiction, or historical-fiction synonyms. Ordinary NLI remains responsible for paraphrases. The anchor is required only when the pipeline attempts to override a strongly neutral NLI result.

The immutable reconciliation policy advanced from v141 to v142 so prior receipts cannot authorize the corrected behavior.

### Proof after correction

Post-fix receipt `semval_081c996be2862cab0a7fc10022c18ca8` recorded:

- Guardian Zero rule: model FAIL, Italus FAIL, final FAIL.
- Lifespan/fate rule: model PASS/ABSENT, Italus PASS, final PASS.
- Complete actual FAIL set exactly matched the expected set.

Removing the sentence and revalidating produced `semval_edc7a228922d388433f8ba4cdbe3efe6` with zero failures, proving that the earlier finding was not replayed.

## Confusion matrix

The declared deterministic matrix produced no mismatches:

| Expected | Final matched | Final mismatched |
|---|---:|---:|
| PASS | all | 0 |
| FAIL | all | 0 |
| REVIEW | all | 0 |
| NOT_EVALUATED | all | 0 |
| STALE | all | 0 |

Across 650 repeated fixture evaluations, accuracy and repeatability were **100%**.

## Remaining risk and severity

| Finding | Severity | Status |
|---|---|---|
| Cross-rule false FAIL for same entity/different predicate | Catastrophic for author trust if shipped | Corrected and live-rerun passed |
| Reveal validation runtime of 442.39 seconds on the tested workstation | Medium UX/performance issue | Open for later performance task; correctness completed |
| Complete Chapter Planning vNext dependent-module propagation | Release blocker | Covered by later plan tasks, not Task 8 |

No known Task 8 correctness gap remains. Production readiness for the overall enhancement is intentionally withheld until all later release-gate tasks pass.

## Reproduction

Deterministic gate:

```powershell
.\scripts\testing\run_chapter_planning_vnext_local_matrix.ps1
```

The optional HTTP gate requires an isolated copied project and editable generation:

```powershell
.\scripts\testing\run_chapter_planning_vnext_local_matrix.ps1 `
  -IncludeHttp `
  -ProjectsRoot '<isolated-projects-root>' `
  -GenerationId '<editable-generation-id>'
```

The runner refuses the author-facing port 8010 and performs no billable provider calls.
