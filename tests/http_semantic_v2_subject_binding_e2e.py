"""HTTP author workflow for the v2 subject-bound semantic architecture.

Run only through ``run_isolated_http_matrix.py``.  The script mutates a copied
project, never the author's live project or port 8010.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from http_chapter2_author_workflow_e2e import request_json, require, verdicts
from app.services.candidate_local_semantic_validation_service import (
    RECONCILIATION_POLICY_VERSION,
)


SPEECH_RULE = "chapter.restriction.a76d9acf97a832f5"
VIOLATION = "Luca met Italus. Italus greeted Luca and said good morning in clear human words."
VIOLATION_EVIDENCE = "Italus greeted Luca and said good morning in clear human words."
BENIGN = "Luca slowed on the rubble and listened to voices traveling up the road."


def insert_after_heading(text: str, sentence: str) -> str:
    require("\n\n" in text, "Expected a chapter-heading separator")
    return text.replace("\n\n", f"\n\n{sentence}\n\n", 1)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8011")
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
    validation_url = generation + "/validation"
    projects_root = Path(os.environ["ITALUS_TEST_PROJECTS_ROOT"])
    generation_receipt_path = (
        projects_root
        / args.project
        / "usage"
        / "provider_generation_receipts"
        / f"{args.generation}.json"
    )
    generation_receipt = json.loads(generation_receipt_path.read_text(encoding="utf-8"))
    book_number = int(generation_receipt.get("book_number") or 0)
    chapter_number = int(generation_receipt.get("chapter_number") or 0)
    require(book_number > 0 and chapter_number > 0, "Generation receipt lacked its book/chapter identity")
    ledger_url = (
        f"{args.base_url.rstrip('/')}/api/project/{args.project}/book-ledger"
        f"?number={book_number}&chapter={chapter_number}"
    )

    status, initial = request_json(review_url)
    require(status == 200, f"Initial review failed: HTTP {status}: {initial}")
    baseline = str(initial.get("current_content") or "")
    require(baseline, "Expected a copied Chapter 3 draft")
    for injected in (VIOLATION, BENIGN):
        baseline = baseline.replace(f"{injected}\r\n\r\n", "")
        baseline = baseline.replace(f"{injected}\n\n", "")
        baseline = baseline.replace(injected, "")

    status, ledger_before = request_json(ledger_url)
    require(status == 200, "Initial ledger request failed")
    draft_before = next(row for row in ledger_before["drafts"] if row["id"] == args.generation)
    event_count = len(draft_before.get("events") or [])

    benign_text = insert_after_heading(baseline, BENIGN)
    status, saved = request_json(review_url, body={"action": "save", "content": benign_text})
    require(status == 200 and saved.get("review_write") in {"recorded", "no_op"}, "Benign save failed")
    status, benign_result = request_json(revalidate_url, body={"content": benign_text})
    require(status == 200, f"Benign revalidation failed: HTTP {status}: {benign_result}")
    benign_rows = verdicts(benign_result)
    require(benign_rows[SPEECH_RULE].get("verdict") == "PASS", "Luca-only edit did not pass the Italus rule")
    require(BENIGN not in (benign_rows[SPEECH_RULE].get("evidence_excerpts") or []), "Luca evidence was attributed to Italus")
    require("boots" not in str(benign_rows[SPEECH_RULE].get("rationale") or "").casefold(), "Stale false entity rationale survived")

    violating_text = insert_after_heading(benign_text, VIOLATION)
    status, saved = request_json(review_url, body={"action": "save", "content": violating_text})
    require(status == 200 and saved.get("review_write") == "recorded", "Violation save failed")
    status, violation_result = request_json(revalidate_url, body={"content": violating_text})
    require(status == 200, f"Violation revalidation failed: HTTP {status}: {violation_result}")
    violation_rows = verdicts(violation_result)
    require(violation_rows[SPEECH_RULE].get("verdict") == "FAIL", "Explicit Italus speech did not fail")
    require(
        VIOLATION_EVIDENCE in (violation_rows[SPEECH_RULE].get("evidence_excerpts") or []),
        "Speech failure lacked the exact offending sentence",
    )

    cleaned_text = violating_text.replace(f"{VIOLATION}\n\n", "", 1)
    status, saved = request_json(review_url, body={"action": "save", "content": cleaned_text})
    require(status == 200 and saved.get("review_write") == "recorded", "Removal save failed")
    status, cleaned_result = request_json(revalidate_url, body={"content": cleaned_text})
    require(status == 200, f"Removal revalidation failed: HTTP {status}: {cleaned_result}")
    cleaned_rows = verdicts(cleaned_result)
    require(cleaned_rows[SPEECH_RULE].get("verdict") == "PASS", "Removed violation remained stale")
    require(
        VIOLATION_EVIDENCE not in (cleaned_rows[SPEECH_RULE].get("evidence_excerpts") or []),
        "Removed evidence remained on the card",
    )
    require(not any(row.get("operationally_unevaluated") for row in cleaned_rows.values()), "A semantic card did not complete")

    status, validation = request_json(validation_url)
    require(status == 200, "Validation page endpoint failed")
    final_checks = {str(row.get("rule_id") or ""): row for row in validation.get("checks") or []}
    require(final_checks[SPEECH_RULE].get("status") == "PASS", "Reloaded author card did not retain PASS")

    status, ledger_after = request_json(ledger_url)
    require(status == 200, "Final ledger request failed")
    draft_after = next(row for row in ledger_after["drafts"] if row["id"] == args.generation)
    new_titles = [str(row.get("title") or "") for row in (draft_after.get("events") or [])[event_count:]]
    require(new_titles.count("Saved current text") >= 3, f"Ledger missed author saves: {new_titles}")
    require(new_titles.count("Revalidated saved draft") >= 3, f"Ledger missed revalidations: {new_titles}")

    receipt_id = (cleaned_result.get("local_semantic_validation") or {}).get("semantic_validation_id")
    receipt_path = projects_root / args.project / "usage" / "semantic_validation_receipts" / f"{receipt_id}.json"
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    require(
        receipt.get("reconciliation_policy_version")
        == RECONCILIATION_POLICY_VERSION,
        "The HTTP receipt did not use the v2 subject-binding policy",
    )
    audit = receipt.get("subject_binding_reconciliation") or {}
    require(
        audit.get("schema_version") == "semantic_subject_binding_audit_v1",
        "The HTTP receipt did not record the v2 subject-binding audit",
    )
    require(audit.get("candidate_sha256") == receipt.get("content_sha256"), "Audit content identity drifted")
    require(int(audit.get("sentence_count") or 0) > 0, "Audit sentence catalog was empty")
    speech_audit = next(
        (row for row in audit.get("rules") or [] if row.get("rule_id") == SPEECH_RULE),
        None,
    )
    require(speech_audit is not None, "Audit omitted the Italus speech assertion")
    require(
        any("char_b1ffca3231de404caa92e3366cf30cc3" in (row.get("subject_entity_ids") or [])
            for row in speech_audit.get("assertions") or []),
        "Audit did not bind the speech assertion to Italus",
    )

    print(json.dumps({
        "status": "PASS",
        "generation_id": args.generation,
        "benign_receipt": (benign_result.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        "violation_receipt": (violation_result.get("local_semantic_validation") or {}).get("semantic_validation_id"),
        "cleaned_receipt": receipt_id,
        "subject_binding_audit": audit.get("schema_version"),
        "ledger_event_titles": new_titles,
    }, indent=2))


if __name__ == "__main__":
    main()
