"""Two-tab Save & Revalidate concurrency gate against a copied project."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import threading

from http_chapter2_author_workflow_e2e import request_json, require


BENIGN = "Luca adjusted his cloak against the morning chill and continued along the slope."


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--project", default="italus-saga")
    parser.add_argument("--generation", required=True)
    args = parser.parse_args()
    require(args.base_url.rstrip("/") != "http://127.0.0.1:8010", "Refusing live port 8010")

    generation = (
        f"{args.base_url.rstrip('/')}/api/provider/projects/{args.project}"
        f"/generation/{args.generation}"
    )
    review_url = generation + "/review"
    revalidate_url = review_url + "/revalidate"
    status, review = request_json(review_url)
    require(status == 200, f"Review load failed: HTTP {status}")
    baseline = str(review.get("current_content") or "")
    require(baseline, "Expected editable copied prose")
    baseline = baseline.replace(f"{BENIGN}\n\n", "").replace(BENIGN, "")
    candidate = baseline.replace("\n\n", f"\n\n{BENIGN}\n\n", 1)

    status, saved = request_json(review_url, body={"action": "save", "content": candidate})
    require(status == 200 and saved.get("review_write") in {"recorded", "no_op"}, "Concurrent-test save failed")

    receipt_dir = (
        Path(os.environ["ITALUS_TEST_PROJECTS_ROOT"])
        / args.project
        / "usage"
        / "semantic_validation_receipts"
    )
    before = {item.name for item in receipt_dir.glob("semval_*.json")}
    barrier = threading.Barrier(3)
    results: list[tuple[int, dict]] = []
    failures: list[BaseException] = []

    def revalidate() -> None:
        try:
            barrier.wait(timeout=10)
            results.append(request_json(revalidate_url, body={"content": candidate}))
        except BaseException as exc:  # pragma: no cover - asserted below
            failures.append(exc)

    threads = [threading.Thread(target=revalidate, daemon=True) for _ in range(2)]
    for thread in threads:
        thread.start()
    barrier.wait(timeout=10)
    for thread in threads:
        thread.join(timeout=1800)

    require(not failures, f"Concurrent requests raised: {failures}")
    require(len(results) == 2, f"Expected two completed tab requests, got {len(results)}")
    require(any(status == 200 for status, _ in results), f"Neither tab completed validation: {results}")
    require(all(status in {200, 409} for status, _ in results), f"Unexpected tab result: {results}")
    after = {item.name for item in receipt_dir.glob("semval_*.json")}
    new_receipts = sorted(after - before)
    require(len(new_receipts) == 1, f"Two tabs created {len(new_receipts)} receipts: {new_receipts}")

    completed_ids = {
        str((payload.get("local_semantic_validation") or {}).get("semantic_validation_id") or "")
        for status, payload in results
        if status == 200
    }
    require(completed_ids == {Path(new_receipts[0]).stem}, "Completed tab did not return the single new receipt")
    restore_status, _ = request_json(review_url, body={"action": "save", "content": baseline})
    require(restore_status == 200, "Failed to restore copied draft after concurrency test")
    print(json.dumps({
        "status": "PASS",
        "http_statuses": sorted(status for status, _ in results),
        "new_receipt": Path(new_receipts[0]).stem,
        "duplicate_receipts": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
