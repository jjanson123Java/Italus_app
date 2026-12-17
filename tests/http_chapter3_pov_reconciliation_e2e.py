"""Browser-equivalent Chapter 3 POV reconciliation checks on an isolated copy."""

from __future__ import annotations

import argparse
import json
import time

from http_chapter2_author_workflow_e2e import request_json, require, verdicts


POV_RULE = "chapter.execution.pov_contract"
AUTHORIZED_INTERIOR = (
    "Luca privately feared that the road would bring another unwelcome answer, "
    "but he kept walking."
)
UNAUTHORIZED_INTERIOR = (
    "Far below, Luca's mother privately feared he would never return, though "
    "Luca could not know her thoughts."
)


def insert_after_heading(text: str, sentence: str) -> str:
    require("\n\n" in text, "Chapter heading separator was not found")
    return text.replace("\n\n", f"\n\n{sentence}\n\n", 1)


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
        ("authorized_luca_interior", insert_after_heading(baseline, AUTHORIZED_INTERIOR), "PASS"),
        ("unauthorized_mother_interior", insert_after_heading(baseline, UNAUTHORIZED_INTERIOR), "FAIL"),
        ("clean_restore", baseline, "PASS"),
    ]
    results = []
    for name, content, expected in scenarios:
        status, saved = request_json(review_url, body={"action": "save", "content": content})
        require(status == 200, f"{name} save failed: HTTP {status}: {saved}")
        started = time.monotonic()
        status, checked = request_json(revalidate_url, body={"content": content})
        require(status == 200, f"{name} revalidation failed: HTTP {status}: {checked}")
        rows = verdicts(checked)
        require(POV_RULE in rows, f"{name} omitted the POV card")
        actual = rows[POV_RULE].get("verdict")
        require(actual == expected, f"{name}: expected POV {expected}, received {actual}: {rows[POV_RULE]}")
        evidence = rows[POV_RULE].get("evidence_excerpts") or []
        if expected == "FAIL":
            require(UNAUTHORIZED_INTERIOR in evidence, "POV failure did not cite the exact unauthorized sentence")
        result = {
            "scenario": name,
            "expected": expected,
            "actual": actual,
            "seconds": round(time.monotonic() - started, 2),
            "receipt": (checked.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        }
        results.append(result)
        print(json.dumps(result), flush=True)

    print(json.dumps({"status": "PASS", "results": results}, indent=2))


if __name__ == "__main__":
    main()
