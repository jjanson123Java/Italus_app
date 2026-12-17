"""Destructive HTTP acceptance test for the isolated Chapter 2 author flow.

Run only against ``tests.http_isolated_app`` and a copied project root.  The
script deliberately saves edits, invokes Ollama, and accepts the copied draft.
It must never target the author's port 8010 project.
"""

from __future__ import annotations

import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen


SPEECH_RULE = "chapter.restriction.a76d9acf97a832f5"
MOVEMENT_RULE = "chapter.restriction.207dd0dc752cae3d"
KNOWLEDGE_RULE = "chapter.restriction.011b2db9e6ced33b"
GREETING = "Luca met with Italus who greeted Luca saying good morning Luca."
MOVEMENT_VIOLATION = "Italus tore free of the soil and shifted three paces downhill with the stone markers."


def request_json(url: str, *, body: dict | None = None) -> tuple[int, dict]:
    payload = None if body is None else json.dumps(body).encode("utf-8")
    request = Request(
        url,
        data=payload,
        method="GET" if body is None else "POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=3600) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def verdicts(result: dict) -> dict[str, dict]:
    rows = ((result.get("local_semantic_validation") or {}).get("verdicts") or [])
    return {str(row.get("rule_id") or ""): row for row in rows}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8011")
    parser.add_argument("--project", default="italus-saga")
    parser.add_argument("--generation", required=True)
    args = parser.parse_args()
    require(args.base_url.rstrip("/") != "http://127.0.0.1:8010", "Refusing live port 8010")

    root = args.base_url.rstrip("/")
    generation = (
        f"{root}/api/provider/projects/{args.project}/generation/{args.generation}"
    )
    review_url = generation + "/review"
    revalidate_url = review_url + "/revalidate"
    validation_url = generation + "/validation"
    ledger_url = f"{root}/api/project/{args.project}/book-ledger?number=1&chapter=2"

    status, initial = request_json(review_url)
    require(status == 200, f"Initial review failed: HTTP {status}")
    original = str(initial.get("current_content") or "")
    require(original, "Expected a copied Chapter 2 draft")
    # A copied development project may preserve the deliberate live greeting
    # violation from an earlier run. Normalize only the isolated copy through
    # the public author-save route so provenance and ledger behavior remain
    # realistic; never mutate the source project or its immutable receipts.
    normalized_original = original
    normalized_original = normalized_original.replace(f"{GREETING}\r\n\r\n", "", 1)
    normalized_original = normalized_original.replace(f"{GREETING}\n\n", "", 1)
    normalized_original = normalized_original.replace(GREETING, "", 1)
    normalized_original = normalized_original.replace(f"{MOVEMENT_VIOLATION}\r\n\r\n", "", 1)
    normalized_original = normalized_original.replace(f"{MOVEMENT_VIOLATION}\n\n", "", 1)
    normalized_original = normalized_original.replace(MOVEMENT_VIOLATION, "", 1)
    normalized_original = normalized_original.replace(
        "This was the quiet morning he intended",
        "This was the morning he intended",
        1,
    )
    normalized_original = normalized_original.replace(
        "Luca paused for one quiet moment at the gap in the fallen wall",
        "Luca paused at the gap in the fallen wall",
        1,
    )
    normalized_original = normalized_original.replace(
        "Luca paused briefly at the gap in the fallen wall",
        "Luca paused at the gap in the fallen wall",
        1,
    )
    if normalized_original != original:
        original = normalized_original
        status, normalized = request_json(review_url, body={"action": "save", "content": original})
        require(
            status == 200 and normalized.get("review_write") in {"recorded", "no_op"},
            "The isolated greeting normalization was not saved",
        )

    _, ledger_before = request_json(ledger_url)
    draft_before = next(item for item in ledger_before["drafts"] if item["id"] == args.generation)
    events_before = len(draft_before.get("events") or [])

    first_edit = original.replace(
        "This was the morning he intended",
        "This was the quiet morning he intended",
        1,
    )
    require(first_edit != original, "The first benign edit anchor was not found")
    status, first_save = request_json(review_url, body={"action": "save", "content": first_edit})
    require(status == 200 and first_save.get("review_write") == "recorded", "First save was not recorded")

    second_edit = first_edit.replace(
        "Luca paused at the gap in the fallen wall",
        "Luca paused briefly at the gap in the fallen wall",
        1,
    )
    require(second_edit != first_edit, "The second benign edit anchor was not found")
    status, second_save = request_json(review_url, body={"action": "save", "content": second_edit})
    require(status == 200 and second_save.get("review_write") == "recorded", "Second save was not recorded")

    violating = second_edit.replace("\n\n", f"\n\n{GREETING}\n\n", 1)
    status, violation_save = request_json(review_url, body={"action": "save", "content": violating})
    require(status == 200 and violation_save.get("review_write") == "recorded", "Violation save was not recorded")
    status, violation_result = request_json(revalidate_url, body={"content": violating})
    require(status == 200, f"Violation revalidation failed: HTTP {status}")
    violation_rows = verdicts(violation_result)
    require(len(violation_rows) >= 12, f"Expected the complete local semantic card set, got {len(violation_rows)}")
    require(violation_rows[SPEECH_RULE].get("verdict") == "FAIL", "Speech violation was not failed")
    require(GREETING in (violation_rows[SPEECH_RULE].get("evidence_excerpts") or []), "Speech failure lacked exact evidence")
    require(violation_rows[MOVEMENT_RULE].get("verdict") == "PASS", "Speech was misrouted to movement")
    require(not any(row.get("operationally_unevaluated") for row in violation_rows.values()), "A card was not evaluated")
    status, violation_validation = request_json(validation_url)
    require(status == 200, "Violation validation endpoint failed")
    violation_checks = {
        str(item.get("rule_id") or ""): item
        for item in violation_validation.get("checks") or []
    }
    require(violation_checks[SPEECH_RULE].get("status") == "FAIL", "Validation UI card did not expose speech FAIL")
    require(not any(item.get("status") == "NOT_EVALUATED" for item in violation_checks.values()), "A validation UI card was not evaluated")

    cleaned = violating.replace(f"{GREETING}\n\n", "", 1)
    status, clean_save = request_json(review_url, body={"action": "save", "content": cleaned})
    require(status == 200 and clean_save.get("review_write") == "recorded", "Removal save was not recorded")
    status, clean_result = request_json(revalidate_url, body={"content": cleaned})
    require(status == 200, f"Clean revalidation failed: HTTP {status}")
    clean_rows = verdicts(clean_result)
    require(set(clean_rows) == set(violation_rows), "Clean revalidation did not cover the same semantic cards")
    require(clean_rows[SPEECH_RULE].get("verdict") == "PASS", "Removed speech violation remained stale")
    require(clean_rows[MOVEMENT_RULE].get("verdict") == "PASS", "Clean movement rule did not pass")
    require(clean_rows[KNOWLEDGE_RULE].get("verdict") == "PASS", "Authorized knowledge was treated as mandatory repetition")
    require(all(row.get("verdict") == "PASS" for row in clean_rows.values()), "Clean draft retained a non-pass local verdict")

    final_edit = cleaned.replace("Luca paused briefly", "Luca paused for one quiet moment", 1)
    require(final_edit != cleaned, "The final minor edit anchor was not found")
    status, final_save = request_json(review_url, body={"action": "save", "content": final_edit})
    require(status == 200 and final_save.get("review_write") == "recorded", "Final minor save was not recorded")
    stale_status, stale_accept = request_json(review_url, body={"action": "accept", "content": final_edit})
    require(stale_status == 409, f"Stale acceptance should be blocked, got HTTP {stale_status}: {stale_accept}")

    status, final_revalidation = request_json(revalidate_url, body={"content": final_edit})
    require(status == 200, f"Final revalidation failed: HTTP {status}")
    final_rows = verdicts(final_revalidation)
    require(
        set(clean_rows).issubset(set(final_rows))
        and all(row.get("verdict") == "PASS" for row in final_rows.values()),
        "Final saved draft is not all-pass",
    )
    status, accepted = request_json(review_url, body={"action": "accept", "content": final_edit})
    require(
        status == 200
        and accepted.get("review_state") == "accepted_pending_approved_continuity",
        f"Final acceptance failed: {accepted}",
    )

    status, validation = request_json(validation_url)
    require(status == 200, "Final validation endpoint failed")
    require(
        validation.get("review_state") == "accepted_pending_approved_continuity",
        "Validation did not expose accepted-pending-continuity state",
    )

    status, ledger_after = request_json(ledger_url)
    require(status == 200, "Book Ledger endpoint failed")
    draft_after = next(item for item in ledger_after["drafts"] if item["id"] == args.generation)
    new_events = (draft_after.get("events") or [])[events_before:]
    titles = [str(item.get("title") or "") for item in new_events]
    require(titles.count("Saved current text") >= 5, f"Ledger missed author saves: {titles}")
    require(titles.count("Revalidated saved draft") >= 3, f"Ledger missed revalidations: {titles}")
    require(any("accept" in title.casefold() for title in titles), f"Ledger missed acceptance: {titles}")

    print(json.dumps({
        "status": "PASS",
        "generation_id": args.generation,
        "violation_semantic_id": (violation_result.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        "clean_semantic_id": (clean_result.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        "final_semantic_id": (final_revalidation.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        "ledger_event_titles": titles,
    }, indent=2))


if __name__ == "__main__":
    main()
