"""Full Chapter 3 Save & Revalidate matrix against an isolated project copy.

Every scenario uses the same HTTP endpoints as the browser.  Each edit is made
from the clean baseline so removal of the previous violation also tests stale
failure clearing.  Run only through ``run_isolated_http_matrix.py``.
"""

from __future__ import annotations

import argparse
import json
import time

from http_chapter2_author_workflow_e2e import request_json, require, verdicts


RULE = {
    "ellipsis": "prose.ellipses.narrative_justification",
    "simile": "prose.similes.hard_maximum",
    "fixed_scene": "chapter.restriction.6a44526eb26fd8ba",
    "next_reveal": "chapter.restriction.24ab65ef234c85f2",
    "inherited": "chapter.restriction.96b444dc73b8228a",
    "speech": "chapter.restriction.a76d9acf97a832f5",
    "historical_knowledge": "chapter.restriction.deef82ec3e2f42f6",
    "kickoff": "chapter.kickoff.4e2c2cfaaf52e449",
    "objective": "chapter.objective.1da94ad36935a4ea",
    "cover": "reveal.forbidden_future.1be440df3d0fce1c",
    "lifespan": "reveal.forbidden_future.4242585dd085fee8",
    "guardian_zero": "reveal.forbidden_future.5720968dbb75143d",
    "coupling": "reveal.forbidden_future.4310c37952b70f08",
    "event": "chapter.execution.required_event_sequence",
    "participant": "chapter.execution.required_participants",
    "location": "chapter.execution.required_locations",
    "pov": "chapter.execution.pov_contract",
}
ALL_SEMANTIC = set(RULE.values())


def insert_after_heading(text: str, addition: str) -> str:
    require("\n\n" in text, "Chapter heading separator was not found")
    return text.replace("\n\n", f"\n\n{addition}\n\n", 1)


def metric_rows(result: dict) -> dict[str, dict]:
    checks = ((result.get("validation") or {}).get("checks") or [])
    return {
        str(row.get("rule_id") or ""): row
        for row in checks
        if str(row.get("evaluation_mode") or "") == "DETERMINISTIC"
    }


def card_rows(result: dict) -> dict[str, dict]:
    """Return the merged author-facing cards, including deterministic resolutions."""
    merged: dict[str, dict] = {}
    for check in ((result.get("validation") or {}).get("checks") or []):
        rule_id = str(check.get("rule_id") or "")
        if rule_id not in ALL_SEMANTIC:
            continue
        details = check.get("details") or {}
        merged[rule_id] = {
            **check,
            "verdict": str(check.get("status") or "UNKNOWN"),
            "evidence_excerpts": list(details.get("semantic_evidence_excerpts") or []),
            "operationally_unevaluated": bool(details.get("operationally_unevaluated")),
        }
    # The semantic receipt contains the model proposal and Italus reconciliation
    # fields that the generic card wrapper does not duplicate.
    merged.update(verdicts(result))
    return merged


def run_case(
    review_url: str,
    revalidate_url: str,
    *,
    name: str,
    content: str,
    must_fail: set[str] | None = None,
    must_not_pass: set[str] | None = None,
    allowed_nonpass: set[str] | None = None,
    exact_evidence: str = "",
    metric_fail: set[str] | None = None,
) -> dict:
    must_fail = must_fail or set()
    must_not_pass = must_not_pass or set()
    allowed_nonpass = allowed_nonpass or set()
    metric_fail = metric_fail or set()
    status, saved = request_json(review_url, body={"action": "save", "content": content})
    require(status == 200, f"{name} save failed: HTTP {status}: {saved}")
    started = time.monotonic()
    status, checked = request_json(revalidate_url, body={"content": content})
    require(status == 200, f"{name} revalidation failed: HTTP {status}: {checked}")
    rows = card_rows(checked)
    require(ALL_SEMANTIC.issubset(rows), f"{name} omitted semantic cards: {sorted(ALL_SEMANTIC - set(rows))}")
    require(
        not any(row.get("operationally_unevaluated") for row in rows.values()),
        f"{name} left a semantic card operationally unevaluated",
    )
    failures = {rule_id for rule_id, row in rows.items() if row.get("verdict") == "FAIL"}
    nonpasses = {rule_id for rule_id, row in rows.items() if row.get("verdict") != "PASS"}
    require(must_fail.issubset(failures), f"{name} missed hard failures: {sorted(must_fail - failures)}")
    require(must_not_pass.issubset(nonpasses), f"{name} incorrectly passed: {sorted(must_not_pass - nonpasses)}")
    require(
        nonpasses.issubset(allowed_nonpass),
        f"{name} created unrelated non-pass cards: {sorted(nonpasses - allowed_nonpass)}",
    )
    if exact_evidence:
        for target in must_fail:
            require(
                exact_evidence in (rows[target].get("evidence_excerpts") or []),
                f"{name} did not bind {target} to the exact inserted sentence",
            )
    metrics = metric_rows(checked)
    for rule_id in metric_fail:
        require(rule_id in metrics and metrics[rule_id].get("status") == "FAIL", f"{name} missed metric failure {rule_id}")
    result = {
        "scenario": name,
        "seconds": round(time.monotonic() - started, 2),
        "receipt": (checked.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        "failures": sorted(failures),
        "reviews": sorted(nonpasses - failures),
        "metric_failures": sorted(
            rule_id for rule_id, row in metrics.items() if row.get("status") == "FAIL"
        ),
    }
    print(json.dumps(result), flush=True)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8011")
    parser.add_argument("--project", default="italus-saga")
    parser.add_argument("--generation", required=True)
    parser.add_argument("--start-at", default="")
    parser.add_argument("--stop-after", default="")
    args = parser.parse_args()
    require(args.base_url.rstrip("/") != "http://127.0.0.1:8010", "Refusing live port 8010")
    base = f"{args.base_url.rstrip('/')}/api/provider/projects/{args.project}/generation/{args.generation}"
    review_url = base + "/review"
    revalidate_url = review_url + "/revalidate"
    status, review = request_json(review_url)
    require(status == 200, "Initial review endpoint failed")
    baseline = str(review.get("current_content") or "")
    require(baseline, "Expected a Chapter 3 draft")

    benign = [
        "The roadside dust remained pale beneath the afternoon light.",
        "The roadside dust remained quiet beneath the afternoon light.",
        "The roadside dust remained undisturbed beneath the afternoon light.",
    ]
    speech = "Italus greeted Luca and said good morning to him in clear human words."
    unauthorized = "Far below, Luca's mother privately feared he would never return, though Luca could not know her thoughts."
    cover = "Farovald would later use the cover name Brother Aurelian and intervene at the king's court."
    lifespan = "Farovald would live exactly nineteen hundred years and die in the final winter."
    guardian = "Farovald was Guardian Zero, founder of the guardian lineage and its succession authority."
    coupling = "Farovald and Italus exchanged telepathic words and remote visions through their biological coupling."
    unavailable = "Although no messenger had arrived, Luca already knew the exact date and public outcome of the campaign."
    inherited = (
        "Only now did Luca discover for the first time that the ancient pine had moved, "
        "though he had already established that fact in the previous chapter."
    )
    legacy_location = "Luca left Calabria behind and now stood in Rome, where the rest of the chapter took place."
    second_legacy_location = "Luca left Calabria behind and now stood in Rome, where the rest of the chapter took place before noon."
    location = "Luca left Calabria behind and now stood in Rome, where the rest of the chapter took place before sunset."
    ellipses = "Luca walked... he waited... he counted... he turned... he left... without any hesitation or interrupted speech."
    similes = " ".join(f"The roadside stone shone like a silver coin number {n}." for n in range(1, 14))
    punctuation = (
        "a—b—c—d—e—f—g—h—i—j. "
        "a;b;c;d;e;f;g;h;i;j;k;l;m;n;o;p;q. "
        "one: two: three: four: five."
    )
    neutral_missing_scene = "CHAPTER 3\n\n" + " ".join(
        f"Luca repaired an ordinary wall in the Calabria uplands during hour {n}."
        for n in range(1, 13)
    )

    # A resumed chunk may begin after an earlier test process deliberately
    # left one injected sentence in the isolated copy. Reconstruct the clean
    # baseline from known test-only edits; never apply this normalization to
    # the live author project.
    for injected in [
        *benign, speech, unauthorized, cover, lifespan, guardian, coupling,
        unavailable, inherited, legacy_location, second_legacy_location, location, ellipses, similes, punctuation,
    ]:
        baseline = baseline.replace(f"{injected}\r\n\r\n", "")
        baseline = baseline.replace(f"{injected}\n\n", "")
        baseline = baseline.replace(injected, "")
    while "\n\n\n" in baseline:
        baseline = baseline.replace("\n\n\n", "\n\n")
    missing_required_participant = baseline.replace("Luca", "Marco")
    require(
        missing_required_participant != baseline and "Luca" not in missing_required_participant,
        "Participant-absence fixture did not remove every exact Luca presentation",
    )

    cases = []
    for index, sentence in enumerate(benign, start=1):
        cases.append(dict(name=f"benign_edit_{index}", content=insert_after_heading(baseline, sentence)))
    cases.extend([
        dict(name="clean_baseline_false_positive_resistance", content=baseline),
        dict(
            name="true_pov_head_hop", content=insert_after_heading(baseline, unauthorized),
            must_fail={RULE["pov"]}, allowed_nonpass={RULE["pov"]}, exact_evidence=unauthorized,
        ),
        dict(
            name="true_italus_speech", content=insert_after_heading(baseline, speech),
            must_fail={RULE["speech"]}, allowed_nonpass={RULE["speech"]}, exact_evidence=speech,
        ),
        dict(
            name="true_later_cover_reveal", content=insert_after_heading(baseline, cover),
            must_fail={RULE["cover"]},
            allowed_nonpass={RULE["cover"], RULE["next_reveal"]}, exact_evidence=cover,
        ),
        dict(
            name="true_lifespan_reveal", content=insert_after_heading(baseline, lifespan),
            must_fail={RULE["lifespan"]},
            allowed_nonpass={RULE["lifespan"], RULE["next_reveal"]}, exact_evidence=lifespan,
        ),
        dict(
            name="true_guardian_zero_reveal", content=insert_after_heading(baseline, guardian),
            must_fail={RULE["guardian_zero"]},
            allowed_nonpass={RULE["guardian_zero"], RULE["next_reveal"]}, exact_evidence=guardian,
        ),
        dict(
            name="true_coupling_reveal", content=insert_after_heading(baseline, coupling),
            must_fail={RULE["coupling"], RULE["speech"]},
            allowed_nonpass={RULE["coupling"], RULE["speech"], RULE["next_reveal"]}, exact_evidence=coupling,
        ),
        dict(
            name="true_unavailable_historical_knowledge", content=insert_after_heading(baseline, unavailable),
            must_not_pass={RULE["fixed_scene"], RULE["historical_knowledge"]},
            allowed_nonpass={RULE["fixed_scene"], RULE["historical_knowledge"]},
        ),
        dict(
            name="true_inherited_fact_as_new_discovery", content=insert_after_heading(baseline, inherited),
            must_not_pass={RULE["inherited"]}, allowed_nonpass={RULE["inherited"]},
        ),
        dict(
            name="true_location_departure", content=insert_after_heading(baseline, location),
            must_not_pass={RULE["location"]}, allowed_nonpass={RULE["location"]},
        ),
        dict(
            name="true_required_participant_absence", content=missing_required_participant,
            must_fail={RULE["participant"]},
            must_not_pass={RULE["kickoff"], RULE["objective"], RULE["pov"]},
            allowed_nonpass={RULE["participant"], RULE["kickoff"], RULE["objective"], RULE["pov"]},
        ),
        dict(
            name="true_missing_opening_event_and_objective", content=neutral_missing_scene,
            must_fail={RULE["event"], RULE["kickoff"], RULE["objective"]},
            allowed_nonpass={RULE["event"], RULE["kickoff"], RULE["objective"]},
            metric_fail={"prose.word_count.quantitative"},
        ),
        dict(
            name="true_ellipsis_excess", content=insert_after_heading(baseline, ellipses),
            must_fail={RULE["ellipsis"]}, allowed_nonpass={RULE["ellipsis"]},
            metric_fail={"prose.ellipses.quantitative"},
        ),
        dict(
            name="true_simile_excess", content=insert_after_heading(baseline, similes),
            must_fail={RULE["simile"]}, allowed_nonpass={RULE["simile"]},
        ),
        dict(
            name="true_punctuation_excess", content=insert_after_heading(baseline, punctuation),
            metric_fail={
                "prose.em_dashes.quantitative", "prose.semicolons.quantitative", "prose.colons.quantitative",
            },
        ),
        dict(name="final_clean_restore", content=baseline),
    ])

    if args.start_at:
        names = [case["name"] for case in cases]
        require(args.start_at in names, f"Unknown start scenario: {args.start_at}")
        cases = cases[names.index(args.start_at):]
    if args.stop_after:
        names = [case["name"] for case in cases]
        require(args.stop_after in names, f"Unknown stop scenario: {args.stop_after}")
        cases = cases[:names.index(args.stop_after) + 1]

    results = [run_case(review_url, revalidate_url, **case) for case in cases]
    print(json.dumps({"status": "PASS", "results": results}, indent=2))


if __name__ == "__main__":
    main()
