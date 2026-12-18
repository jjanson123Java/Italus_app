"""Author-like live provider generation against an isolated copied project."""

from __future__ import annotations

import argparse
from decimal import Decimal
import json
from pathlib import Path
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from chapter_planning_vnext_live_assertions import (
    validate_generation_receipt,
    validate_request_authority,
)
from chapter_planning_vnext_live_scenarios import build_scenario_payload


def request_json(url: str, *, method: str = "GET", payload=None, headers=None, timeout=60):
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(
        url,
        data=body,
        method=method,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw)
        except json.JSONDecodeError:
            detail = {"raw": raw}
        return exc.code, detail


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--projects-root", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--book", type=int, required=True)
    parser.add_argument("--chapter", type=int, required=True)
    parser.add_argument("--max-cost-usd", type=Decimal, required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--scenario", default="")
    parser.add_argument("--replacement-for", default="")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    project = args.project
    observations: dict = {
        "project_id": project,
        "book_number": args.book,
        "chapter_number": args.chapter,
        "max_cost_usd": str(args.max_cost_usd),
        "execute_authorized": bool(args.execute),
        "progress": [],
        "scenario": args.scenario or "existing_saved_plan",
        "replacement_for_generation_id": args.replacement_for or "",
    }

    if args.scenario:
        status, plan_response = request_json(
            f"{base}/api/project/{project}/chapter-plan/{args.book}/{args.chapter}"
        )
        if status != 200:
            raise SystemExit(f"Chapter Plan load failed: HTTP {status} {plan_response}")
        scope_path = Path(args.projects_root) / project / "book_scope.json"
        scope = json.loads(scope_path.read_text(encoding="utf-8-sig"))
        book = next(
            item
            for item in scope.get("books") or []
            if int(item.get("book_number") or 0) == args.book
        )
        selections = list(book.get("selections") or [])

        def selection(record_id: str):
            return next(item for item in selections if item.get("record_id") == record_id)

        payload = build_scenario_payload(
            dict(plan_response.get("chapter") or {}),
            args.scenario,
            event_ref=selection("evt_79812835de3348a08fd2a80ccbba111a"),
            second_location_ref=selection("loc_0ad9ceb86ffc43eba673b5eed17fa55f"),
        )
        status, saved = request_json(
            f"{base}/api/project/{project}/chapter-plan/{args.book}/{args.chapter}",
            method="PUT",
            payload=payload,
        )
        if status != 200:
            raise SystemExit(f"Scenario Chapter Plan save failed: HTTP {status} {saved}")
        status, compiled = request_json(
            f"{base}/api/project/{project}/chapter-knowledge-pack/{args.book}/{args.chapter}/generate",
            method="POST",
            payload={"prior_ending_context": ""},
        )
        if status != 200:
            raise SystemExit(f"Scenario Chapter Knowledge compile failed: HTTP {status} {compiled}")
        observations["scenario_preparation"] = {
            "plan_status": saved.get("status"),
            "plan_hash": (saved.get("chapter") or saved).get("content_hash"),
            "knowledge_status": compiled.get("status"),
            "knowledge_sha256": (
                compiled.get("sha256")
                or (compiled.get("pack") or {}).get("sha256")
                or (compiled.get("artifact") or {}).get("sha256")
            ),
            "development_type": payload["chapter_direction"]["development_type"],
            "chapter_shape": payload["chapter_direction"]["chapter_shape"],
            "beats_enabled": payload["include_approved_beats"],
            "event_count": len(payload["assigned_event_refs"]),
        }

    status, binding = request_json(f"{base}/api/provider/projects/{project}/binding")
    if status != 200:
        raise SystemExit(f"Binding preflight failed: HTTP {status} {binding}")
    observations["binding"] = {
        "provider_id": (binding.get("binding") or {}).get("provider_id"),
        "model_id": (binding.get("binding") or {}).get("model_id"),
        "service_tier": (binding.get("binding") or {}).get("service_tier"),
        "inference_scope": (binding.get("binding") or {}).get("inference_scope"),
    }
    status, readiness = request_json(
        f"{base}/api/project/{project}/generation-readiness?book_number={args.book}&chapter_number={args.chapter}"
    )
    if status != 200 or readiness.get("ready") is not True:
        raise SystemExit(f"Generation readiness failed: HTTP {status} {readiness.get('blockers')}")
    observations["readiness"] = {
        "ready": True,
        "service": readiness.get("service"),
        "blocker_count": len(readiness.get("blockers") or []),
    }
    status, envelope = request_json(
        f"{base}/api/project/{project}/generation-request/build",
        method="POST",
        payload={"book_number": args.book, "chapter_number": args.chapter},
    )
    if status != 200:
        raise SystemExit(f"Generation request build failed: HTTP {status} {envelope}")
    authority_check = validate_request_authority(
        envelope,
        args.scenario or "continuation_no_event_beats_off",
    )
    observations["request_authority_check"] = authority_check
    if not authority_check["passed"]:
        raise SystemExit("Generation request authority failed: " + "; ".join(authority_check["errors"]))
    status, preflight = request_json(
        f"{base}/api/provider/projects/{project}/preflight", method="POST", payload={}
    )
    if status != 200 or preflight.get("ready") is not True:
        raise SystemExit(f"Provider preflight failed: HTTP {status} {preflight}")
    preflight_execution = preflight.get("execution") or {}
    if preflight_execution.get("generation_attempted") is not False or preflight_execution.get(
        "usage_recorded"
    ) is not False:
        raise SystemExit("Provider preflight did not preserve the no-generation/no-usage boundary.")
    observations["provider_preflight"] = {
        "ready": True,
        "provider_id": (preflight.get("binding") or {}).get("provider_id"),
        "model_id": (preflight.get("binding") or {}).get("model_id"),
        "returned_model_id": (preflight.get("provider_probe") or {}).get(
            "returned_model_id"
        ),
        "provider_probe_status": (preflight.get("provider_probe") or {}).get("status"),
        "generation_attempted": preflight_execution.get("generation_attempted"),
        "usage_recorded": preflight_execution.get("usage_recorded"),
    }

    if not args.execute:
        Path(args.output).write_text(json.dumps(observations, indent=2), encoding="utf-8")
        print("LIVE PREFLIGHT PASS; NO BILLABLE CALL MADE")
        return

    idempotency_key = "chapter-planning-vnext-live-" + uuid4().hex
    endpoint = f"{base}/api/provider/projects/{project}/generation/execute"
    result_box: dict = {}

    def execute() -> None:
        execution_payload = {"book_number": args.book, "chapter_number": args.chapter}
        if args.replacement_for:
            execution_payload["replacement_for_generation_id"] = args.replacement_for
        status_code, response = request_json(
            endpoint,
            method="POST",
            payload=execution_payload,
            headers={"Idempotency-Key": idempotency_key},
            timeout=1800,
        )
        result_box.update(status=status_code, response=response)

    worker = threading.Thread(target=execute, daemon=True)
    worker.start()
    progress_url = endpoint + "/progress"
    while worker.is_alive():
        status, progress = request_json(
            progress_url,
            headers={"Idempotency-Key": idempotency_key},
            timeout=30,
        )
        if status == 200:
            observations["progress"].append(
                {
                    "status": progress.get("status"),
                    "overall_percent": progress.get("overall_percent"),
                    "phase": (progress.get("progress") or {}).get("phase"),
                    "author_message": (progress.get("progress") or {}).get(
                        "author_message"
                    ),
                }
            )
        time.sleep(2)
    worker.join()
    if result_box.get("status") != 200:
        observations["execution_error"] = result_box
        Path(args.output).write_text(json.dumps(observations, indent=2), encoding="utf-8")
        raise SystemExit(f"Live generation failed: {result_box}")

    response = result_box["response"]
    generation_id = str(response.get("generation_id") or "")
    receipt_path = (
        Path(args.projects_root)
        / project
        / "usage"
        / "provider_generation_receipts"
        / f"{generation_id}.json"
    )
    receipt = json.loads(receipt_path.read_text(encoding="utf-8-sig"))
    receipt_check = validate_generation_receipt(receipt)
    receipt_direction_hash = str(
        (receipt.get("target_output") or {}).get("chapter_direction_authority_sha256")
        or ""
    )
    if receipt_direction_hash != authority_check["authority_sha256"]:
        receipt_check["passed"] = False
        receipt_check["errors"].append(
            "Final receipt does not match the pre-call Chapter Direction authority hash."
        )
    actual_cost = Decimal(receipt_check["actual_cost"] or "0")
    if actual_cost > args.max_cost_usd:
        receipt_check["passed"] = False
        receipt_check["errors"].append(
            f"Actual cost {actual_cost} exceeded the authorized ceiling {args.max_cost_usd}."
        )
    observations.update(
        generation_id=generation_id,
        response=response,
        receipt_check=receipt_check,
    )
    Path(args.output).write_text(json.dumps(observations, indent=2), encoding="utf-8")
    if not receipt_check["passed"]:
        raise SystemExit("Live receipt acceptance failed: " + "; ".join(receipt_check["errors"]))
    print("LIVE TWO-PASS GENERATION PASS")
    print(json.dumps(receipt_check, indent=2))


if __name__ == "__main__":
    main()

