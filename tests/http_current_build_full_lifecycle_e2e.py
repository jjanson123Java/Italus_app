"""Current-build isolated author lifecycle acceptance.

This script is destructive by design and must target only a disposable projects
root served on a non-production port.  It exercises the browser-equivalent HTTP
path from continuity reopen through exact-content validation, acceptance,
recommit, ledger capture, and downstream Chapter Knowledge handling.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import uuid
from urllib.error import HTTPError
from urllib.request import Request, urlopen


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


def require(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--project", default="italus-saga")
    parser.add_argument("--generation", required=True)
    parser.add_argument("--next-book", type=int, required=True)
    parser.add_argument("--next-chapter", type=int, required=True)
    args = parser.parse_args()

    root = args.base_url.rstrip("/")
    require(root not in {"http://127.0.0.1:8010", "http://localhost:8010"}, "Refusing author port 8010")
    generation = f"{root}/api/provider/projects/{args.project}/generation/{args.generation}"
    review_url = generation + "/review"
    revalidate_url = review_url + "/revalidate"
    continuity_url = generation + "/approved-continuity"
    commit_url = continuity_url + "/commit"
    reopen_url = continuity_url + "/reopen"
    knowledge_url = (
        f"{root}/api/project/{args.project}/chapter-knowledge-pack/"
        f"{args.next_book}/{args.next_chapter}/status"
    )

    status, before_continuity = request_json(continuity_url)
    require(status == 200, f"Continuity baseline failed: {status} {before_continuity}")
    approved = before_continuity.get("approved_continuity") or {}
    require(approved.get("generation_committed") is True, "Target generation is not committed")
    require(approved.get("reopen_allowed") is True, "Target generation is not the latest reopenable commit")
    prior_commit = approved.get("generation_commit") or {}
    prior_revision = int(approved.get("revision") or 0)
    prior_hash = str(approved.get("content_hash") or "")

    status, before_knowledge = request_json(knowledge_url)
    require(status == 200, f"Downstream knowledge baseline failed: {status} {before_knowledge}")
    require((before_knowledge.get("pack") or {}).get("current") is True, "Downstream knowledge must be current before the lifecycle")

    reopen_id = "release_golden_" + uuid.uuid4().hex
    status, reopened = request_json(
        reopen_url,
        body={
            "reopen_id": reopen_id,
            "reason": "Release-gate benign correction in an isolated project copy.",
            "mode": "text_correction",
        },
    )
    require(status == 200, f"Reopen failed: {status} {reopened}")

    status, review = request_json(review_url)
    require(status == 200, f"Review read failed: {status} {review}")
    original = str(review.get("current_content") or "")
    require(original, "The reopened draft has no content")
    anchor = "words.  The crowd became louder and louder."
    replacement = "words. The crowd became louder and louder."
    require(anchor in original, "Expected benign whitespace-edit anchor was not found")
    corrected = original.replace(anchor, replacement, 1)
    require(sha256_text(corrected) != sha256_text(original), "Benign correction did not change exact content")

    status, saved = request_json(review_url, body={"action": "save", "content": corrected})
    require(status == 200 and saved.get("review_write") in {"recorded", "no_op"}, f"Save failed: {status} {saved}")

    status, revalidated = request_json(revalidate_url, body={"content": corrected})
    require(status == 200, f"Save & Revalidate failed: {status} {revalidated}")
    semantic = revalidated.get("local_semantic_validation") or {}
    verdicts = semantic.get("verdicts") or []
    require(verdicts, "Local semantic validation returned no cards")
    require(not any(item.get("operationally_unevaluated") for item in verdicts), "At least one semantic card did not complete")
    non_pass = [item for item in verdicts if item.get("verdict") != "PASS"]
    require(not non_pass, f"Benign correction produced non-PASS semantic cards: {non_pass}")

    status, accepted = request_json(review_url, body={"action": "accept", "content": corrected})
    require(
        status == 200 and accepted.get("review_state") == "accepted_pending_approved_continuity",
        f"Exact-content acceptance failed: {status} {accepted}",
    )

    established = [
        {"type": item["type"], "target_ref": item["target_ref"]}
        for item in prior_commit.get("established") or []
    ]
    status, committed = request_json(commit_url, body={"established": established})
    require(status == 200, f"Approved Continuity recommit failed: {status} {committed}")
    refresh = committed.get("next_chapter_knowledge_refresh") or {}
    require(refresh.get("status") != "error", f"Downstream knowledge refresh errored: {refresh}")

    status, after_continuity = request_json(continuity_url)
    require(status == 200, f"Final continuity status failed: {status} {after_continuity}")
    after_approved = after_continuity.get("approved_continuity") or {}
    require(after_approved.get("generation_committed") is True, "Recommitted generation is not active")
    require(after_approved.get("generation_reopened") is False, "Correction cycle remained open")
    require(int(after_approved.get("revision") or 0) > prior_revision, "Continuity revision did not advance")
    require(str(after_approved.get("content_hash") or "") != prior_hash, "Continuity document hash did not change")

    status, after_knowledge = request_json(knowledge_url)
    require(status == 200, f"Final downstream knowledge status failed: {status} {after_knowledge}")
    current = (after_knowledge.get("pack") or {}).get("current") is True
    safely_reviewable = after_knowledge.get("status") == "outdated" and bool(after_knowledge.get("message"))
    require(current or safely_reviewable, "Downstream knowledge was neither refreshed nor explicitly invalidated")

    print(json.dumps({
        "status": "PASS",
        "generation_id": args.generation,
        "reopen_id": reopen_id,
        "semantic_validation_id": semantic.get("semantic_validation_id"),
        "semantic_card_count": len(verdicts),
        "continuity_revision_before": prior_revision,
        "continuity_revision_after": after_approved.get("revision"),
        "knowledge_before": before_knowledge.get("status"),
        "knowledge_after": after_knowledge.get("status"),
        "knowledge_current_after": current,
        "next_chapter_knowledge_refresh": refresh,
    }, indent=2))


if __name__ == "__main__":
    main()
