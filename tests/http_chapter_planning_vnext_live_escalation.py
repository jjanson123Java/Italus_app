"""Live, author-like provider escalation acceptance for Chapter Planning vNext.

This script requires an already-running isolated Italus server.  It records
compact evidence only; prompts and manuscript prose remain in immutable project
receipts rather than being duplicated into the test report.
"""

from __future__ import annotations

import argparse
import json
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any


def _request(url: str, *, method: str = "GET", headers: dict[str, str] | None = None) -> Any:
    request = urllib.request.Request(url, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=1_800) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {payload}") from exc


def _compact_progress(payload: dict[str, Any]) -> dict[str, Any]:
    progress = payload.get("progress") if isinstance(payload.get("progress"), dict) else {}
    return {
        "status": payload.get("status"),
        "semantic_validation_id": payload.get("semantic_validation_id"),
        "model_id": payload.get("model_id"),
        "phase": progress.get("phase"),
        "message": progress.get("message"),
        "completed_batches": progress.get("completed_batches"),
        "total_batches": progress.get("total_batches"),
        "percent": progress.get("percent"),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--generation", required=True)
    parser.add_argument("--projects-root", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    root = args.base_url.rstrip("/")
    endpoint = f"{root}/api/provider/projects/{args.project}/generation/{args.generation}/semantic-validation"
    plan = _request(f"{endpoint}/plan")
    required = (
        "execution_contract_id",
        "provider_id",
        "model_id",
        "pricing_version_id",
        "estimated_maximum_cost",
    )
    missing = [key for key in required if plan.get(key) in (None, "")]
    if missing:
        raise AssertionError(f"Provider plan omitted required fields: {missing}")
    if plan.get("provider_ready") is not True:
        raise AssertionError(f"Provider plan was not ready: {plan.get('provider_preflight_result')}")

    idempotency_key = f"cpv-live-semantic-{uuid.uuid4().hex}"
    headers = {
        "Idempotency-Key": idempotency_key,
        "X-Italus-Provider-Id": str(plan["provider_id"]),
        "X-Italus-Model-Id": str(plan["model_id"]),
        "X-Italus-Pricing-Version-Id": str(plan["pricing_version_id"]),
        "X-Italus-Maximum-Cost": str(plan["estimated_maximum_cost"]),
        "X-Italus-Execution-Contract": str(plan["execution_contract_id"]),
    }
    result: dict[str, Any] = {}
    error: list[BaseException] = []

    def execute() -> None:
        try:
            value = _request(f"{endpoint}/execute", method="POST", headers=headers)
            if not isinstance(value, dict):
                raise AssertionError("Provider escalation did not return a JSON object.")
            result.update(value)
        except BaseException as exc:  # recorded and re-raised on the main thread
            error.append(exc)

    worker = threading.Thread(target=execute, daemon=True)
    worker.start()
    observed_progress: list[dict[str, Any]] = []
    last_progress: dict[str, Any] | None = None
    while worker.is_alive():
        current = _compact_progress(_request(f"{endpoint}/progress"))
        if current != last_progress:
            observed_progress.append(current)
            print(json.dumps(current, sort_keys=True), flush=True)
            last_progress = current
        worker.join(timeout=2.0)
    if error:
        raise error[0]

    semantic_id = str(result.get("semantic_validation_id") or result.get("id") or "")
    verdicts = result.get("verdicts") if isinstance(result.get("verdicts"), list) else []
    usage = result.get("usage") if isinstance(result.get("usage"), dict) else {}
    receipt_path = (
        Path(args.projects_root)
        / args.project
        / "usage"
        / "semantic_validation_receipts"
        / f"{semantic_id}.json"
    )
    if not receipt_path.exists():
        raise AssertionError(f"Immutable semantic receipt was not persisted: {receipt_path}")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    receipt_usage = receipt.get("usage_events") if isinstance(receipt.get("usage_events"), list) else []
    actual_cost = sum(float(item.get("actual_cost") or 0) for item in receipt_usage if isinstance(item, dict))
    report = {
        "schema_version": "chapter_planning_vnext_live_escalation_report_v1",
        "project_id": args.project,
        "generation_id": args.generation,
        "idempotency_key": idempotency_key,
        "plan": {
            key: plan.get(key)
            for key in (
                "execution_contract_id",
                "provider_id",
                "model_id",
                "pricing_version_id",
                "semantic_rule_count",
                "unresolved_rule_count",
                "planned_call_count",
                "estimated_maximum_cost",
                "provider_ready",
                "provider_preflight_result",
            )
        },
        "progress": observed_progress,
        "result": {
            "semantic_validation_id": semantic_id,
            "status": result.get("status"),
            "schema_version": result.get("schema_version"),
            "verdict_count": len(verdicts),
            "rule_ids": sorted(str(item.get("rule_id") or "") for item in verdicts if isinstance(item, dict)),
            "usage_event_count": len(receipt_usage),
            "actual_cost": f"{actual_cost:.6f}",
            "provider_request_ids": [
                str(item.get("provider_request_id") or "")
                for item in receipt_usage
                if isinstance(item, dict) and item.get("provider_request_id")
            ],
            "receipt_sha256": receipt.get("receipt_sha256"),
            "provider_status": receipt.get("provider_status"),
        },
    }
    if not semantic_id:
        raise AssertionError("Provider escalation omitted semantic_validation_id.")
    if len(verdicts) != int(plan.get("semantic_rule_count") or 0):
        raise AssertionError(
            f"Expected {plan.get('semantic_rule_count')} semantic verdicts, received {len(verdicts)}."
        )
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    replay = _request(f"{endpoint}/execute", method="POST", headers=headers)
    replay_id = str(replay.get("semantic_validation_id") or replay.get("id") or "")
    if replay_id != semantic_id:
        raise AssertionError(f"Idempotent replay changed receipt identity: {semantic_id} -> {replay_id}")
    report["replay"] = {
        "semantic_validation_id": replay_id,
        "same_receipt": True,
        "usage_event_count": len(receipt_usage),
    }
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report["result"], sort_keys=True), flush=True)
    print("CHAPTER PLANNING VNEXT LIVE PROVIDER ESCALATION PASS", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
