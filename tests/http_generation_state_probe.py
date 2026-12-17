"""Print one isolated generation's author-review state without mutating it."""

from __future__ import annotations

import argparse
import json

from http_chapter2_author_workflow_e2e import request_json, require


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8011")
    parser.add_argument("--project", default="italus-saga")
    parser.add_argument("--generation", required=True)
    args = parser.parse_args()
    require(args.base_url.rstrip("/") != "http://127.0.0.1:8010", "Refusing live port 8010")

    url = (
        f"{args.base_url.rstrip('/')}/api/provider/projects/{args.project}"
        f"/generation/{args.generation}/review"
    )
    status, review = request_json(url)
    require(status == 200, f"Review probe failed: HTTP {status}: {review}")
    continuity_status, continuity = request_json(url.rsplit("/review", 1)[0] + "/approved-continuity")
    print(json.dumps({
        "generation_id": args.generation,
        "review_state": review.get("review_state") or review.get("state"),
        "editing_locked": review.get("editing_locked"),
        "current_content_length": len(str(review.get("current_content") or "")),
        "content_version_id": review.get("content_version_id"),
        "approved_continuity_http_status": continuity_status,
        "approved_continuity": continuity,
    }, indent=2))


if __name__ == "__main__":
    main()
