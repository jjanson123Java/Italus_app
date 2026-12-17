"""One-cycle HTTP/Ollama benign gate for an isolated Chapter 2 copy."""

from __future__ import annotations

import argparse

from http_chapter2_author_workflow_e2e import GREETING, request_json, require, verdicts


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8011")
    parser.add_argument("--project", default="italus-saga")
    parser.add_argument("--generation", required=True)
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
    baseline = baseline.replace(f"{GREETING}\r\n\r\n", "", 1)
    baseline = baseline.replace(f"{GREETING}\n\n", "", 1)
    baseline = baseline.replace(GREETING, "", 1)
    benign = baseline.replace(
        "This was the morning he intended",
        "This was the clear morning he intended",
        1,
    )
    if benign == baseline:
        benign = baseline.replace(
            "This was the quiet morning he intended",
            "This was the clear morning he intended",
            1,
        )
    require(benign != baseline, "Benign edit anchor was not found")
    status, saved = request_json(review_url, body={"action": "save", "content": benign})
    require(status == 200 and saved.get("review_write") in {"recorded", "no_op"}, "Benign save failed")
    status, checked = request_json(revalidate_url, body={"content": benign})
    require(status == 200, "Benign revalidation failed")
    rows = verdicts(checked)
    nonpass = {
        rule_id: {
            "verdict": row.get("verdict"),
            "rationale": row.get("rationale"),
            "evidence": row.get("evidence_excerpts") or [],
        }
        for rule_id, row in rows.items()
        if row.get("verdict") != "PASS"
    }
    require(len(rows) >= 12, "Benign validation did not return the complete card set")
    require(not nonpass, f"Benign validation produced non-pass cards: {nonpass}")
    print({
        "status": "PASS",
        "semantic_validation_id": (
            checked.get("local_semantic_validation") or {}
        ).get("semantic_validation_id"),
        "cards": len(rows),
    })


if __name__ == "__main__":
    main()
