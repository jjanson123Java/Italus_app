"""Receipt assertions shared by Task 10 live-provider tests."""

from __future__ import annotations

from decimal import Decimal
import hashlib
import json
from typing import Any


def validate_request_authority(envelope: dict[str, Any], scenario: str) -> dict[str, Any]:
    errors: list[str] = []
    prompt = dict(envelope.get("prompt") or {})
    task = dict(prompt.get("generation_task") or {})
    direction = dict(task.get("chapter_direction") or {})
    dependencies = dict(task.get("authority_dependencies") or {})
    target = dict(envelope.get("target_output") or {})
    authority_hash = str(dependencies.get("authority_sha256") or "")
    target_hash = str(target.get("chapter_direction_authority_sha256") or "")
    if not authority_hash:
        errors.append("Generation task omitted the Chapter Direction authority hash.")
    if target_hash != authority_hash:
        errors.append("Target output does not preserve the exact Chapter Direction authority hash.")

    expected = {
        "continuation_no_event_beats_off": ("continue", "continuous_scene"),
        "new_reveal_beats_on": ("introduce", "multiple_scenes"),
        "escalation": ("escalate", "continuous_scene"),
        "location_transition": ("transition", "transition"),
        "resolution": ("resolve", "continuous_scene"),
        "stationary_location": ("continue", "continuous_scene"),
        "ordered_location_travel": ("transition", "transition"),
    }
    if scenario in expected:
        expected_type, expected_shape = expected[scenario]
        if direction.get("development_type") != expected_type:
            errors.append(f"Expected {expected_type} development authority.")
        if direction.get("chapter_shape") != expected_shape:
            errors.append(f"Expected {expected_shape.replace('_', ' ')} shape.")

    beats = list(task.get("required_beats") or [])
    events = list(task.get("required_event_sequence") or [])
    participants = list(task.get("required_participants") or [])
    locations = list(task.get("required_locations") or [])
    pov = dict(task.get("pov_contract") or {})
    if not participants:
        errors.append("Required participant authority is missing.")
    if not locations:
        errors.append("Required location authority is missing.")
    if pov.get("configured") is not True:
        errors.append("POV authority is not configured.")
    if scenario == "new_reveal_beats_on":
        if len(beats) != 1 or not all(
            beat.get("approved") is True
            and beat.get("enabled") is True
            and beat.get("required_in_prose") is True
            for beat in beats
        ):
            errors.append("The author-approved required beat was not projected exactly once.")
        if not events:
            errors.append("The authorized event sequence is missing.")
    if scenario == "continuation_no_event_beats_off" and (beats or events):
        errors.append("The no-event beats-off scenario projected an event or required beat.")
    if scenario == "location_transition" and len(locations) < 2:
        errors.append("The location transition did not project both authorized locations.")
    projected_execution: dict[str, Any] = {}
    projected_text = str(
        (((prompt.get("reference_context") or {}).get("chapter_knowledge") or {}).get("text"))
        or ""
    )
    if projected_text:
        try:
            projected_execution = dict((json.loads(projected_text).get("chapter_execution") or {}))
        except (TypeError, ValueError, json.JSONDecodeError):
            errors.append("Projected Chapter Knowledge is not valid JSON.")
    location_policy = dict(
        task.get("location_scope_policy")
        or projected_execution.get("location_scope_policy")
        or {}
    )
    if scenario == "stationary_location":
        if len(locations) != 1:
            errors.append("The stationary scenario did not project exactly one selected parent location.")
        if location_policy.get("mode") != "single_parent_inherited_sublocations":
            errors.append("The stationary scenario did not project the single-parent location policy.")
    if scenario == "ordered_location_travel":
        if len(locations) < 2:
            errors.append("The ordered-travel scenario did not project both authorized locations.")
        if location_policy.get("mode") != "multiple_parent_explicit_transitions":
            errors.append("The ordered-travel scenario did not project explicit transitions.")
        paths = list(location_policy.get("paths") or [])
        stages = list((paths[0] if paths else {}).get("stages") or [])
        if [item.get("role") for item in stages] != ["depart_from", "end_here"]:
            errors.append("The ordered-travel stage roles were not projected in author-confirmed order.")

    return {
        "passed": not errors,
        "errors": errors,
        "scenario": scenario,
        "development_type": direction.get("development_type"),
        "chapter_shape": direction.get("chapter_shape"),
        "authority_sha256": authority_hash,
        "required_beat_count": len(beats),
        "event_count": len(events),
        "participant_labels": [item.get("label") for item in participants],
        "location_labels": [item.get("label") for item in locations],
        "pov_type": pov.get("pov_type"),
        "location_policy_mode": location_policy.get("mode"),
    }


def validate_generation_receipt(receipt: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []

    def require_text(path: str, value: Any) -> str:
        cleaned = str(value or "").strip()
        if not cleaned:
            errors.append(f"Missing {path}.")
        return cleaned

    output = str(receipt.get("output_text") or "")
    if not output.strip():
        errors.append("Missing output_text.")
    output_sha = require_text("output_text_sha256", receipt.get("output_text_sha256"))
    if output and output_sha and hashlib.sha256(output.encode("utf-8")).hexdigest() != output_sha:
        errors.append("Output text SHA-256 does not match the immutable receipt.")

    for field in (
        "receipt_sha256",
        "request_content_sha256",
        "prompt_sha256",
        "provider_system_sha256",
        "provider_user_prompt_sha256",
        "validator_sidecar_sha256",
        "validator_contract_sha256",
    ):
        require_text(field, receipt.get(field))

    target = receipt.get("target_output") or {}
    require_text(
        "target_output.chapter_direction_authority_sha256",
        target.get("chapter_direction_authority_sha256"),
    )

    two_pass = receipt.get("two_pass_execution") or {}
    composition = two_pass.get("composition_pass") or {}
    editorial = two_pass.get("editorial_pass") or {}
    require_text("two_pass_execution.composition_pass.role", composition.get("role"))
    require_text("two_pass_execution.editorial_pass.role", editorial.get("role"))
    require_text("two_pass_execution.composition_pass.stop_reason", composition.get("stop_reason"))
    require_text("two_pass_execution.editorial_pass.stop_reason", editorial.get("stop_reason"))
    if str(composition.get("role") or "").lower() != "composition":
        errors.append("Composition pass role is not composition.")
    if str(editorial.get("role") or "").lower() != "editorial":
        errors.append("Editorial pass role is not editorial.")

    quality = receipt.get("generation_quality_gate") or {}
    if quality.get("passed") is not True:
        blockers = list(quality.get("blockers") or [])
        details = ", ".join(
            str(item.get("metric") or item.get("code") or "unknown blocker")
            for item in blockers
            if isinstance(item, dict)
        )
        errors.append(
            "The final generation quality gate failed"
            + (f": {details}." if details else ".")
        )
    metrics = quality.get("deterministic_metrics") or {}
    word_metric = metrics.get("word_count") or {}
    actual_words = int(word_metric.get("measurement") or 0)
    target_contract = target.get("word_count_contract") or {}
    minimum_words = int(
        target_contract.get("minimum_words")
        or target_contract.get("minimum")
        or word_metric.get("minimum")
        or 0
    )
    if minimum_words and actual_words < minimum_words:
        errors.append(
            f"Final word count {actual_words} is below the required {minimum_words}."
        )

    usage_rows = [
        receipt.get("composition_usage_event") or {},
        receipt.get("editorial_usage_event") or {},
        receipt.get("usage_event") or {},
    ]
    seen_usage: set[str] = set()
    total_cost = Decimal("0")
    for row in usage_rows:
        identity = str(row.get("usage_event_id") or "").strip()
        if not identity or identity in seen_usage:
            continue
        seen_usage.add(identity)
        if not row.get("provider_id") or not row.get("model_id"):
            errors.append(f"Usage event {identity} lacks provider/model lineage.")
        try:
            cost = Decimal(str(row.get("actual_cost")))
        except Exception:
            errors.append(f"Usage event {identity} has an invalid actual cost.")
            continue
        if cost < 0:
            errors.append(f"Usage event {identity} has a negative cost.")
        total_cost += cost

    if len(seen_usage) < 2:
        errors.append("The receipt does not contain distinct composition and editorial usage events.")

    return {
        "passed": not errors,
        "errors": errors,
        "generation_id": str(receipt.get("generation_id") or ""),
        "provider_id": str(receipt.get("provider_id") or ""),
        "model_id": str(receipt.get("model_id") or ""),
        "actual_word_count": actual_words,
        "minimum_words": minimum_words,
        "usage_event_count": len(seen_usage),
        "actual_cost": format(total_cost, "f"),
        "currency": str((receipt.get("usage_event") or {}).get("currency") or ""),
        "final_selection": str(two_pass.get("final_selection") or ""),
        "bounded_repair_used": bool(two_pass.get("bounded_repair_pass")),
        "word_count_repair_used": bool(two_pass.get("word_count_repair_pass")),
    }

