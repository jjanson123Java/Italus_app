"""Author-like Book Planning HTTP gate against a copied project."""

from __future__ import annotations

import argparse
import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from http_chapter2_author_workflow_e2e import require


def request_json(url: str, *, method: str = "GET", body: dict | None = None) -> tuple[int, dict]:
    payload = None if body is None else json.dumps(body).encode("utf-8")
    request = Request(
        url,
        data=payload,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=120) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--project", default="italus-saga")
    parser.add_argument("--generation", default="")  # runner compatibility
    args = parser.parse_args()
    require(args.base_url.rstrip("/") != "http://127.0.0.1:8010", "Refusing live port 8010")

    base = args.base_url.rstrip("/")
    contract_status, contract = request_json(f"{base}/api/project/book-plan/contract")
    require(contract_status == 200, f"Book Plan contract failed: HTTP {contract_status}")

    plan_url = f"{base}/api/project/{args.project}/book-plan"
    status_url = plan_url + "/status"
    initial_status_code, initial_status = request_json(status_url)
    require(initial_status_code == 200, f"Book Plan status failed: HTTP {initial_status_code}")
    initial_code, initial = request_json(plan_url)
    require(initial_code == 200, f"Book Plan load failed: HTTP {initial_code}")
    books = list((initial.get("plan") or initial).get("books") or [])
    require(books, "Book Plan did not return its planned books")
    initial_plan = initial.get("plan") or initial

    save_code, saved = request_json(plan_url, body={"books": books}, method="PUT")
    require(save_code == 200, f"Book Plan no-op save failed: HTTP {save_code}: {saved}")
    saved_plan = saved.get("plan") or {}
    require(saved_plan.get("content_hash") == initial_plan.get("content_hash"), "No-op save changed Book Plan content identity")
    require(saved_plan.get("revision") == initial_plan.get("revision"), "No-op save incremented Book Plan revision")

    final_code, final_status = request_json(status_url)
    require(final_code == 200, f"Reloaded Book Plan status failed: HTTP {final_code}")
    require(final_status.get("content_hash") == initial_status.get("content_hash"), "Book Plan status hash drifted")
    require(final_status.get("revision") == initial_status.get("revision"), "Book Plan status revision drifted")
    require(final_status.get("approval_status") == initial_status.get("approval_status"), "No-op save changed approval status")
    print(
        "BOOK PLANNING HTTP PASS | "
        f"schema={contract.get('schema_version')} | "
        f"books={len(books)} | revision={saved_plan.get('revision')} | "
        f"approval={final_status.get('approval_status')}"
    )


if __name__ == "__main__":
    main()
