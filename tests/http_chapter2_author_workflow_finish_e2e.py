"""Finish the isolated Chapter 2 workflow from the saved greeting violation."""

from __future__ import annotations

import argparse
import json

from http_chapter2_author_workflow_e2e import (
    GREETING,
    KNOWLEDGE_RULE,
    MOVEMENT_RULE,
    SPEECH_RULE,
    request_json,
    require,
    verdicts,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8011")
    parser.add_argument("--project", default="italus-saga")
    parser.add_argument("--generation", required=True)
    args = parser.parse_args()
    require(args.base_url.rstrip("/") != "http://127.0.0.1:8010", "Refusing live port 8010")

    root = args.base_url.rstrip("/")
    generation = f"{root}/api/provider/projects/{args.project}/generation/{args.generation}"
    review_url = generation + "/review"
    revalidate_url = review_url + "/revalidate"
    validation_url = generation + "/validation"
    ledger_url = f"{root}/api/project/{args.project}/book-ledger?number=1&chapter=2"

    status, review = request_json(review_url)
    require(status == 200, "Review endpoint failed")
    violating = str(review.get("current_content") or "")
    require(GREETING in violating, "Saved greeting violation is not current")

    status, violation_result = request_json(revalidate_url, body={"content": violating})
    require(status == 200, f"Violation revalidation failed: HTTP {status}")
    violation_rows = verdicts(violation_result)
    require(len(violation_rows) >= 12, "Violation run did not cover all semantic cards")
    require(violation_rows[SPEECH_RULE].get("verdict") == "FAIL", "Speech violation was not failed")
    require(violation_rows[SPEECH_RULE].get("evidence_excerpts") == [GREETING], "Speech failure was not bound only to exact edited prose")
    require(violation_rows[MOVEMENT_RULE].get("verdict") == "PASS", "Speech was misrouted to movement")
    require(violation_rows[KNOWLEDGE_RULE].get("verdict") == "PASS", "Speech was misrouted to knowledge")
    require(not any(row.get("operationally_unevaluated") for row in violation_rows.values()), "Violation run left a card unevaluated")
    _, validation = request_json(validation_url)
    checks = {str(row.get("rule_id") or ""): row for row in validation.get("checks") or []}
    require(checks[SPEECH_RULE].get("status") == "FAIL", "Validation endpoint did not expose speech FAIL")

    cleaned = violating.replace(f"{GREETING}\n\n", "", 1)
    status, clean_save = request_json(review_url, body={"action": "save", "content": cleaned})
    require(status == 200 and clean_save.get("review_write") == "recorded", "Removal save was not recorded")
    status, clean_result = request_json(revalidate_url, body={"content": cleaned})
    require(status == 200, f"Clean revalidation failed: HTTP {status}")
    clean_rows = verdicts(clean_result)
    require(set(clean_rows) == set(violation_rows), "Clean run changed semantic-card coverage")
    require(all(row.get("verdict") == "PASS" for row in clean_rows.values()), "Removed violation remained non-pass")

    final_edit = cleaned.replace("Luca paused for a moment", "Luca paused for one measured moment", 1)
    require(final_edit != cleaned, "Final benign edit anchor was not found")
    status, final_save = request_json(review_url, body={"action": "save", "content": final_edit})
    require(status == 200 and final_save.get("review_write") == "recorded", "Final save was not recorded")
    stale_status, stale_accept = request_json(review_url, body={"action": "accept", "content": final_edit})
    require(stale_status == 409, f"Stale acceptance was not blocked: HTTP {stale_status}: {stale_accept}")
    status, final_result = request_json(revalidate_url, body={"content": final_edit})
    require(status == 200, f"Final revalidation failed: HTTP {status}")
    final_rows = verdicts(final_result)
    require(
        set(clean_rows).issubset(set(final_rows)),
        "Final run omitted a semantic card from the clean baseline",
    )
    require(all(row.get("verdict") == "PASS" for row in final_rows.values()), "Final benign edit did not remain all-pass")
    status, accepted = request_json(review_url, body={"action": "accept", "content": final_edit})
    require(status == 200 and accepted.get("review_state") == "accepted", f"Final acceptance failed: {accepted}")

    status, ledger = request_json(ledger_url)
    require(status == 200, "Book Ledger endpoint failed")
    draft = next(item for item in ledger["drafts"] if item["id"] == args.generation)
    titles = [str(item.get("title") or "") for item in draft.get("events") or []]
    require(titles.count("Saved current text") >= 6, "Book Ledger missed the workflow's repeated saves")
    require(titles.count("Revalidated saved draft") >= 4, "Book Ledger missed the workflow's revalidations")
    require(any("accept" in title.casefold() for title in titles), "Book Ledger missed final acceptance")

    print(json.dumps({
        "status": "PASS",
        "violation_semantic_id": (violation_result.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        "clean_semantic_id": (clean_result.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        "final_semantic_id": (final_result.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        "save_events": titles.count("Saved current text"),
        "revalidation_events": titles.count("Revalidated saved draft"),
        "accepted": accepted.get("review_state"),
    }, indent=2))


if __name__ == "__main__":
    main()
