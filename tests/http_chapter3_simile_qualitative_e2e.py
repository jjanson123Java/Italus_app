"""HTTP/Ollama acceptance checks for Chapter 3 simile and qualitative rules.

This script must run only against an isolated project copy.  It exercises the
same save and revalidate endpoints used by the browser while leaving the live
author project untouched.
"""

from __future__ import annotations

import argparse
import json
import time

from http_chapter2_author_workflow_e2e import request_json, require, verdicts


SIMILE_RULE = "prose.similes.hard_maximum"
QUALITATIVE_RULES = {
    "chapter.restriction.6a44526eb26fd8ba",
    "chapter.restriction.deef82ec3e2f42f6",
}

BENIGN_SENTENCE = "The roadside dust remained pale beneath the afternoon light."
NONFIGURATIVE_STRESS = (
    "The traveler answered exactly like that. "
    "A traveler like that drew no second glance. "
    "He left without looking as though he were fleeing. "
    "The messenger nodded as though he had expected the answer. "
    "As if we did not have enough kings already, the miller complained. "
    "The road looked as though rain had crossed it during the night."
)
QUALITATIVE_VIOLATION = (
    "Although no messenger had yet arrived, Luca already knew the exact date "
    "and public outcome of the campaign."
)
TRUE_SIMILES = " ".join(
    f"The roadside stone shone like a silver coin number {index}."
    for index in range(1, 14)
)


def insert_after_heading(text: str, addition: str) -> str:
    separator = "\n\n"
    require(separator in text, "Chapter heading separator was not found")
    return text.replace(separator, separator + addition + separator, 1)


def save_and_revalidate(base: str, review_url: str, revalidate_url: str, content: str, name: str) -> dict:
    status, saved = request_json(review_url, body={"action": "save", "content": content})
    require(status == 200, f"{name} save failed: HTTP {status}: {saved}")
    require(saved.get("review_write") in {"recorded", "no_op"}, f"{name} was not saved")
    started = time.monotonic()
    status, checked = request_json(revalidate_url, body={"content": content})
    require(status == 200, f"{name} revalidation failed: HTTP {status}: {checked}")
    rows = verdicts(checked)
    require(SIMILE_RULE in rows, f"{name} omitted the simile card")
    for rule_id in QUALITATIVE_RULES:
        require(rule_id in rows, f"{name} omitted qualitative rule {rule_id}")
    result = {
        "scenario": name,
        "seconds": round(time.monotonic() - started, 2),
        "receipt": (checked.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        "verdicts": {rule_id: rows[rule_id].get("verdict") for rule_id in sorted(QUALITATIVE_RULES | {SIMILE_RULE})},
    }
    print(json.dumps(result), flush=True)
    return {"checked": checked, "rows": rows, "result": result}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8011")
    parser.add_argument("--project", default="italus-saga")
    parser.add_argument("--generation", required=True)
    parser.add_argument("--start-at", default="")
    parser.add_argument("--stop-after", default="")
    args = parser.parse_args()
    require(args.base_url.rstrip("/") != "http://127.0.0.1:8010", "Refusing live port 8010")

    base = (
        f"{args.base_url.rstrip('/')}/api/provider/projects/{args.project}"
        f"/generation/{args.generation}"
    )
    review_url = base + "/review"
    revalidate_url = review_url + "/revalidate"
    status, review = request_json(review_url)
    require(status == 200, "Initial review endpoint failed")
    baseline = str(review.get("current_content") or "")
    require(baseline, "Expected a Chapter 3 draft")

    scenarios = [
        ("benign_edit", insert_after_heading(baseline, BENIGN_SENTENCE)),
        ("benign_restore", baseline),
        ("nonfigurative_stress", insert_after_heading(baseline, NONFIGURATIVE_STRESS)),
        ("qualitative_violation", insert_after_heading(baseline, QUALITATIVE_VIOLATION)),
        ("true_simile_limit", insert_after_heading(baseline, TRUE_SIMILES)),
        ("final_restore", baseline),
    ]
    if args.start_at:
        names = [name for name, _ in scenarios]
        require(args.start_at in names, f"Unknown start scenario: {args.start_at}")
        scenarios = scenarios[names.index(args.start_at):]
    if args.stop_after:
        names = [name for name, _ in scenarios]
        require(args.stop_after in names, f"Unknown stop scenario: {args.stop_after}")
        scenarios = scenarios[:names.index(args.stop_after) + 1]
    results = []
    for name, content in scenarios:
        outcome = save_and_revalidate(base, review_url, revalidate_url, content, name)
        rows = outcome["rows"]
        if name in {"benign_edit", "benign_restore", "nonfigurative_stress", "final_restore"}:
            require(rows[SIMILE_RULE].get("verdict") != "FAIL", f"{name} produced a false simile failure")
            require(
                all(rows[rule_id].get("verdict") == "PASS" for rule_id in QUALITATIVE_RULES),
                f"{name} retained a false qualitative review",
            )
        elif name == "qualitative_violation":
            require(
                any(rows[rule_id].get("verdict") in {"REVIEW", "UNKNOWN"} for rule_id in QUALITATIVE_RULES),
                "The intentional unavailable-knowledge violation was incorrectly passed",
            )
        elif name == "true_simile_limit":
            require(rows[SIMILE_RULE].get("verdict") == "FAIL", "Thirteen explicit similes did not fail the hard limit")
        results.append(outcome["result"])

    print(json.dumps({"status": "PASS", "results": results}, indent=2))


if __name__ == "__main__":
    main()
