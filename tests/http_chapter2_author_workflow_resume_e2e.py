"""Resume the isolated Chapter 2 HTTP workflow after a failed live assertion.

This is intentionally destructive and must only target the copied project on
port 8011.  It establishes a clean current-policy receipt, exercises multiple saves,
detects and removes the exact speech violation, verifies stale acceptance, and
checks the Book Ledger.
"""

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


def save(review_url: str, content: str, label: str) -> dict:
    status, result = request_json(review_url, body={"action": "save", "content": content})
    require(
        status == 200 and result.get("review_write") in {"recorded", "no_op"},
        f"{label} was not accepted: {result}",
    )
    return result


def all_pass(result: dict, label: str) -> dict[str, dict]:
    rows = verdicts(result)
    require(len(rows) >= 12, f"{label} did not cover the complete semantic card set: {len(rows)}")
    require(not any(row.get("operationally_unevaluated") for row in rows.values()), f"{label} left a card unevaluated")
    require(all(row.get("verdict") == "PASS" for row in rows.values()), f"{label} retained non-pass verdicts: " + json.dumps({key: row.get("verdict") for key, row in rows.items() if row.get("verdict") != "PASS"}))
    return rows


def normalize_known_simile_overage(content: str) -> str:
    """Model the author's correction of this copied draft's true simile overage."""
    replacements = {
        "worn down like a stone handled often enough to lose its roughness":
            "worn smooth through repetition",
        "as though it were a key fitted exactly to a lock Luca had been fumbling at for weeks":
            "as a precise answer to the problem Luca had worried over for weeks",
        "as though he were watched always": "on the assumption that he was watched always",
        "did not look like a path a boy walked out of habit":
            "did not resemble a habitual route",
        "with a flicker of something close to resentment": "with brief resentment",
        "precisely as often as he needed to": "whenever he needed to",
        "It was, he thought, oddly like shepherding.": "He thought of shepherding.",
        "He thought briefly of shepherding.": "He thought of shepherding.",
        "He thought quietly of shepherding.": "He thought of shepherding.",
        "He thought carefully of shepherding.": "He thought of shepherding.",
    }
    for before, after in replacements.items():
        content = content.replace(before, after, 1)
    return content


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

    status, initial = request_json(review_url)
    require(status == 200, f"Initial review failed: HTTP {status}")
    current = str(initial.get("current_content") or "")
    _, ledger_before = request_json(ledger_url)
    draft_before = next(item for item in ledger_before["drafts"] if item["id"] == args.generation)
    events_before = len(draft_before.get("events") or [])

    clean_baseline = current.replace(f"{GREETING}\n\n", "", 1)
    clean_baseline = normalize_known_simile_overage(clean_baseline)
    save(review_url, clean_baseline, "Clean-baseline save")
    status, baseline_result = request_json(revalidate_url, body={"content": clean_baseline})
    require(status == 200, f"Clean current-policy baseline failed: HTTP {status}")
    baseline_rows = all_pass(baseline_result, "Clean current-policy baseline")

    benign_one = clean_baseline.replace("quiet, measured morning", "quiet and measured morning", 1)
    if benign_one == clean_baseline:
        benign_one = clean_baseline.replace("quiet and measured morning", "quiet, measured morning", 1)
    if benign_one == clean_baseline:
        benign_one = clean_baseline.replace("Luca paused for a moment", "Luca paused quietly", 1)
    if benign_one == clean_baseline:
        benign_one = clean_baseline.replace(
            "A jay called somewhere below in the beechwood",
            "A jay called from somewhere below in the beechwood",
            1,
        )
    require(benign_one != clean_baseline, "First benign anchor was not found")
    save(review_url, benign_one, "First benign save")

    benign_two = benign_one.replace("Luca paused briefly", "Luca paused for a moment", 1)
    if benign_two == benign_one:
        benign_two = benign_one.replace("Luca paused quietly", "Luca paused for a moment", 1)
    if benign_two == benign_one:
        benign_two = benign_one.replace("Luca paused for a moment", "Luca paused briefly", 1)
    if benign_two == benign_one:
        benign_two = benign_one.replace(
            "A jay called from somewhere below in the beechwood",
            "A jay called somewhere below in the beechwood",
            1,
        )
    require(benign_two != benign_one, "Second benign anchor was not found")
    save(review_url, benign_two, "Second benign save")

    violating = benign_two.replace("\n\n", f"\n\n{GREETING}\n\n", 1)
    save(review_url, violating, "Violation save")
    status, violation_result = request_json(revalidate_url, body={"content": violating})
    require(status == 200, f"Violation revalidation failed: HTTP {status}")
    violation_rows = verdicts(violation_result)
    require(
        len(violation_rows) >= 12
        and {SPEECH_RULE, MOVEMENT_RULE, KNOWLEDGE_RULE}.issubset(violation_rows),
        "Violation run did not return the complete semantic card family coverage",
    )
    require(violation_rows[SPEECH_RULE].get("verdict") == "FAIL", "Speech violation was not failed")
    require(violation_rows[SPEECH_RULE].get("evidence_excerpts") == [GREETING], "Speech failure was not bound only to the exact edited sentence")
    require(violation_rows[MOVEMENT_RULE].get("verdict") == "PASS", "Speech was misrouted to movement")
    require(violation_rows[KNOWLEDGE_RULE].get("verdict") == "PASS", "Greeting was misrouted to knowledge")
    require(not any(row.get("operationally_unevaluated") for row in violation_rows.values()), "Violation run left a card unevaluated")
    status, violation_validation = request_json(validation_url)
    require(status == 200, "Violation validation endpoint failed")
    checks = {str(row.get("rule_id") or ""): row for row in violation_validation.get("checks") or []}
    require(checks[SPEECH_RULE].get("status") == "FAIL", "Validation UI did not expose the speech failure")

    cleaned = violating.replace(f"{GREETING}\n\n", "", 1)
    save(review_url, cleaned, "Violation-removal save")
    status, clean_result = request_json(revalidate_url, body={"content": cleaned})
    require(status == 200, f"Clean revalidation failed: HTTP {status}")
    clean_rows = all_pass(clean_result, "Violation-removal revalidation")
    require(set(clean_rows) == set(baseline_rows), "Clean run changed semantic-card coverage")

    final_edit = cleaned.replace("Luca paused for a moment", "Luca paused for one measured moment", 1)
    if final_edit == cleaned:
        final_edit = cleaned.replace("Luca paused briefly", "Luca paused for one measured moment", 1)
    if final_edit == cleaned:
        final_edit = cleaned.replace("Luca paused quietly", "Luca paused for one measured moment", 1)
    if final_edit == cleaned:
        final_edit = cleaned.replace(
            "A jay called somewhere below in the beechwood",
            "A jay called from somewhere below in the beechwood",
            1,
        )
    require(final_edit != cleaned, "Final benign anchor was not found")
    save(review_url, final_edit, "Final benign save")
    stale_status, stale_accept = request_json(review_url, body={"action": "accept", "content": final_edit})
    require(stale_status == 409, f"Stale acceptance should be blocked, got HTTP {stale_status}: {stale_accept}")

    status, final_result = request_json(revalidate_url, body={"content": final_edit})
    require(status == 200, f"Final revalidation failed: HTTP {status}")
    final_rows = all_pass(final_result, "Final revalidation")
    require(
        set(baseline_rows).issubset(set(final_rows)),
        "Final run omitted a semantic card from the complete baseline",
    )
    status, accepted = request_json(review_url, body={"action": "accept", "content": final_edit})
    require(
        status == 200
        and accepted.get("review_state") == "accepted_pending_approved_continuity",
        f"Final acceptance failed: {accepted}",
    )

    status, ledger_after = request_json(ledger_url)
    require(status == 200, "Book Ledger endpoint failed")
    draft_after = next(item for item in ledger_after["drafts"] if item["id"] == args.generation)
    titles = [str(item.get("title") or "") for item in (draft_after.get("events") or [])[events_before:]]
    require(titles.count("Saved current text") >= 5, f"Ledger missed saves: {titles}")
    require(titles.count("Revalidated saved draft") >= 4, f"Ledger missed revalidations: {titles}")
    require(any("accept" in title.casefold() for title in titles), f"Ledger missed acceptance: {titles}")

    print(json.dumps({
        "status": "PASS",
        "baseline_semantic_id": (baseline_result.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        "violation_semantic_id": (violation_result.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        "clean_semantic_id": (clean_result.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        "final_semantic_id": (final_result.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        "ledger_event_titles": titles,
    }, indent=2))


if __name__ == "__main__":
    main()
