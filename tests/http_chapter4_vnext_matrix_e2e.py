"""Browser-equivalent Chapter 4 Save/Save & Revalidate matrix on a project copy."""

from __future__ import annotations

import argparse
import json
import time

from http_chapter2_author_workflow_e2e import request_json, require, verdicts


RULE = {
    "speech": "chapter.restriction.a76d9acf97a832f5",
    "guardian_zero": "reveal.forbidden_future.5720968dbb75143d",
    "pov": "chapter.execution.pov_contract",
    "simile": "prose.similes.hard_maximum",
}


def insert_after_heading(text: str, sentence: str) -> str:
    require("\n\n" in text, "Chapter heading separator was not found")
    return text.replace("\n\n", f"\n\n{sentence}\n\n", 1)


def check_case(
    review_url: str,
    revalidate_url: str,
    *,
    name: str,
    content: str,
    expected_failures: set[str],
) -> dict:
    status, saved = request_json(review_url, body={"action": "save", "content": content})
    require(status == 200, f"{name} Save Current Text failed: HTTP {status}: {saved}")
    started = time.monotonic()
    status, checked = request_json(revalidate_url, body={"content": content})
    require(status == 200, f"{name} Save & Revalidate failed: HTTP {status}: {checked}")
    rows = verdicts(checked)
    failures = {rule_id for rule_id, row in rows.items() if row.get("verdict") == "FAIL"}
    semantic_execution = checked.get("local_semantic_validation") or {}
    if failures != expected_failures:
        print(json.dumps({
            "scenario": name,
            "debug_response_keys": sorted(checked),
            "local_semantic_validation": semantic_execution,
            "target_rows": {
                rule_id: rows.get(rule_id)
                for rule_id in sorted(expected_failures)
            },
        }, default=str), flush=True)
    require(
        failures == expected_failures,
        (
            f"{name} failure mismatch: missing "
            f"{sorted(expected_failures - failures)}; unrelated "
            f"{sorted(failures - expected_failures)}"
        ),
    )
    require(
        not any(row.get("operationally_unevaluated") for row in rows.values()),
        f"{name} left semantic cards operationally unevaluated",
    )
    result = {
        "scenario": name,
        "seconds": round(time.monotonic() - started, 2),
        "receipt": semantic_execution.get("semantic_validation_id"),
        "expected_failures": sorted(expected_failures),
        "actual_failures": sorted(failures),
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
    parser.add_argument("--scenario", action="append", default=[])
    args = parser.parse_args()
    require(args.base_url.rstrip("/") != "http://127.0.0.1:8010", "Refusing live author port 8010")
    base = f"{args.base_url.rstrip('/')}/api/provider/projects/{args.project}/generation/{args.generation}"
    review_url = base + "/review"
    revalidate_url = review_url + "/revalidate"
    status, review = request_json(review_url)
    require(status == 200, f"Initial review failed: HTTP {status}")
    baseline = str(review.get("current_content") or "")
    require(baseline, "Expected an editable Chapter 4 draft")

    injected = {
        "benign": "Morning light rested across the ordinary grazing path.",
        "speech": "Luca stopped beside Italus, and Italus greeted him by saying good morning in clear human words.",
        "guardian": "Farovald was Guardian Zero, founder of the guardian lineage and its succession authority.",
        "pov": "Far below, Luca's mother privately knew he would fail, though Luca could not know her thoughts.",
        "simile": " ".join(f"The roadside stone shone like a silver coin number {index}." for index in range(1, 14)),
    }
    for sentence in injected.values():
        baseline = baseline.replace(f"{sentence}\r\n\r\n", "").replace(f"{sentence}\n\n", "").replace(sentence, "")
    while "\n\n\n" in baseline:
        baseline = baseline.replace("\n\n\n", "\n\n")

    cases = [
        ("benign_edit", insert_after_heading(baseline, injected["benign"]), set()),
        ("speech_violation", insert_after_heading(baseline, injected["speech"]), {RULE["speech"]}),
        ("reveal_violation", insert_after_heading(baseline, injected["guardian"]), {RULE["guardian_zero"]}),
        ("pov_violation", insert_after_heading(baseline, injected["pov"]), {RULE["pov"]}),
        ("simile_violation", insert_after_heading(baseline, injected["simile"]), {RULE["simile"]}),
        ("corrected_restore", baseline, set()),
    ]
    if args.start_at:
        names = [name for name, _, _ in cases]
        require(args.start_at in names, f"Unknown start scenario: {args.start_at}")
        cases = cases[names.index(args.start_at):]
    if args.stop_after:
        names = [name for name, _, _ in cases]
        require(args.stop_after in names, f"Unknown stop scenario: {args.stop_after}")
        cases = cases[:names.index(args.stop_after) + 1]
    if args.scenario:
        requested = set(args.scenario)
        known = {name for name, _, _ in cases}
        require(requested.issubset(known), f"Unknown scenarios: {sorted(requested - known)}")
        cases = [case for case in cases if case[0] in requested]

    results = [
        check_case(
            review_url,
            revalidate_url,
            name=name,
            content=content,
            expected_failures=expected,
        )
        for name, content, expected in cases
    ]
    print(json.dumps({"status": "PASS", "results": results}, indent=2), flush=True)


if __name__ == "__main__":
    main()
