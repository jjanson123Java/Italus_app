# Chapter Planning vNext Live Provider Acceptance

Date: 2026-12-17  
Environment: isolated project copy, HTTP port 8011, feature flag on  
Production project and port 8010: not used  
Configured production family observed: Anthropic / `claude-sonnet-5`

## Result

The corrected generation workflow passed all five distinct scenario projections. The
first-attempt acceptance rate was lower and is reported rather than hidden: five of
eight generation attempts passed the complete receipt verifier (62.5%). After each
identified defect or provider noncompliance was corrected and rerun with a new receipt,
the latest result for every required scenario passed (5/5, 100%). This is observed
acceptance evidence, not a 99.8% statistical claim.

The billable provider semantic escalation initially failed before a batch completed
because Anthropic rejected unsupported array-cardinality JSON Schema keywords. Italus
now projects the internal contract onto Anthropic's supported schema while retaining
cardinality enforcement in the prompt and reconciliation layer. The fresh rerun passed
17/17 rules in seven provider calls. The escalation-attempt rate was 1/2 (50%); the
corrected-policy result was 1/1 (100%).

## Generation attempts

| Scenario / attempt | Generation | Result | Words | Calls | Actual USD | Finding |
|---|---|---:|---:|---:|---:|---|
| continuation, first | `gen_aa6f91d8c8d77233681849d15149c9c6` | FAIL | 4,953 | 3 | 0.374450 | Final target omitted exact Chapter Direction authority hash. |
| continuation, corrected | `gen_6e219276c1ee50060875e26f29bb9a64` | PASS | 4,543 | 2 | 0.246678 | Editorial pass accepted; beats off and no event. |
| new/reveal, beats on | `gen_88d71c70583651769991124737e71d4a` | PASS | 4,246 | 2 | 0.252494 | Editorial pass accepted; reveal-controlled authority preserved. |
| escalation, first | `gen_07fcfa1c32bd6a26a75bba5dfe20ebda` | FAIL | 4,057 | 2 | 0.234348 | Editorial pass introduced a hard colon-count failure; old verifier originally missed this. |
| escalation, corrected | `gen_97f37180bb8bcfd2df176fbbebeb3ca8` | PASS | 4,261 | 3 | 0.341478 | One bounded hard-metric repair accepted. |
| location transition, first | `gen_5cb0926c00a8e46bde2681734140d0ef` | FAIL | 3,781 | 3 | 0.288544 | Provider remained below 4,000 words after its one bounded repair; Italus blocked it. |
| location transition, fresh retry | `gen_8e6cf7f9d54b4322ddeea57c1e6a9e00` | PASS | 4,354 | 3 | 0.349908 | Fresh bounded repair accepted. |
| resolution | `gen_fa0e636f65a445615f166cedf457f2d2` | PASS | 4,032 | 2 | 0.223114 | Editorial pass accepted. |

The five latest scenario results cover new, continuation, escalation-development,
resolution, no-event continuous scene, location transition, reveal controlled, beats
off, and beats on. Each accepted receipt was checked for provider/model lineage,
actual usage, exact authority hash, final deterministic quality gate, word count,
stop reason, and immutable receipt identity.

## Live semantic escalation

- Plan: 17 unresolved rules, seven bounded calls, maximum estimate USD 0.749214.
- First attempt: FAIL before batch 1; Anthropic HTTP 400, request
  `req_011Ci7PqvV7xgjMbnxPjbZzz`; unsupported `maxItems` in provider schema.
- Corrected receipt: `semval_042720174ad722d0564683b089be79f9`.
- Corrected result: PASS, 17/17 verdicts, seven usage events, USD 0.229812.
- Receipt SHA-256:
  `002909ba1328844552354ecc279dc3fce0439ad5e30bed6b4c1d6a5409142e9a`.
- Same-key replay returned the same semantic receipt and created no new usage event.

## Failure and recovery evidence

Focused provider/store tests cover:

- Provider timeout -> ambiguous outcome requiring reconciliation.
- Provider rejection -> durable failed intent with HTTP/request details.
- Partial/max-token outcome -> reconciliation-required intent preserving completed
  segment count.
- Same failed ID -> no automatic replay; a new ID is required for an explicit retry.
- Completed ID after process restart -> same immutable receipt returned.
- Complete live semantic same-key replay -> same receipt, no duplicate charge.
- Provider quality failure and word-count-repair exhaustion -> noncompliant prose is
  blocked even though billable receipts remain ledgered.

Command evidence:

```text
python -m unittest tests.test_provider_structured_output_schema tests.test_semantic_exact_intent_retry -v
Ran 5 tests ... OK
```

## Cost

All generation attempts, including failed attempts and retries: USD 2.311014.  
Successful corrected semantic escalation: USD 0.229812.  
Observed Task 10 total: **USD 2.540826**.

## Task 10 decision

Task 10's corrected live provider paths pass. The enhancement is **not yet declared
production-ready** because Task 11 author-browser, Windows contention, local-engine
restart, performance, accessibility/theme, feature-off compatibility, and rollback
acceptance remain required.
