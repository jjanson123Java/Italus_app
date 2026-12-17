"""Experimental forward-only progressive beat generation.

This module is intentionally separate from ``two_pass_editorial_service``.
It does not replace, wrap, or alter the production two-pass workflow.  Its
output is an experiment result until a caller deliberately promotes it through
the normal immutable receipt and validation boundaries.
"""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from typing import Any, Callable

from app.services import generation_quality_gate_service, prose_rulebook_service


SCHEMA_VERSION = "progressive_beat_generation_experiment_v1"
DEFAULT_BEAT_COUNT = 6
MAXIMUM_CONTINUATION_CALLS = 2
SHORT_BEAT_RATIO = 0.75


class ProgressiveBeatGenerationError(RuntimeError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        completed_calls: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = str(code)
        self.completed_calls = [
            dict(item) for item in list(completed_calls or []) if isinstance(item, dict)
        ]


def _sha(text: str) -> str:
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()


def _positive_int(value: Any, *, name: str) -> int:
    if isinstance(value, bool):
        raise ProgressiveBeatGenerationError("PROGRESSIVE_CONTRACT_INVALID", f"{name} must be positive.")
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ProgressiveBeatGenerationError(
            "PROGRESSIVE_CONTRACT_INVALID", f"{name} must be positive."
        ) from exc
    if parsed < 1:
        raise ProgressiveBeatGenerationError("PROGRESSIVE_CONTRACT_INVALID", f"{name} must be positive.")
    return parsed


def build_progressive_beat_plan(
    generation_task: dict[str, Any],
    *,
    minimum_words: int,
    drafting_target_words: int,
    beat_count: int = DEFAULT_BEAT_COUNT,
) -> dict[str, Any]:
    """Build a non-Canon execution schedule from existing chapter authority."""

    task = dict(generation_task or {})
    kickoff = str(task.get("generation_kickoff") or "").strip()
    objective = str(task.get("chapter_objective") or "").strip()
    if not kickoff:
        raise ProgressiveBeatGenerationError(
            "PROGRESSIVE_KICKOFF_MISSING",
            "Progressive generation requires the saved chapter kickoff.",
        )
    if not objective:
        raise ProgressiveBeatGenerationError(
            "PROGRESSIVE_OBJECTIVE_MISSING",
            "Progressive generation requires the saved chapter objective.",
        )
    minimum = _positive_int(minimum_words, name="minimum_words")
    target = _positive_int(drafting_target_words, name="drafting_target_words")
    count = _positive_int(beat_count, name="beat_count")
    if target < minimum or count < 4 or count > 8:
        raise ProgressiveBeatGenerationError(
            "PROGRESSIVE_CONTRACT_INVALID",
            "Progressive generation requires 4-8 beats and a drafting target at or above the minimum.",
        )

    base_budget, remainder = divmod(target, count)
    budgets = [base_budget + (1 if index < remainder else 0) for index in range(count)]
    roles = ["opening"] + ["development"] * (count - 3) + ["pre_closing", "closing"]
    events = [
        dict(item) for item in list(task.get("required_event_sequence") or [])
        if isinstance(item, dict)
    ]
    surfaces = [
        str(value).strip()
        for value in list(task.get("authorized_expansion_surfaces") or [])
        if isinstance(value, str) and str(value).strip()
    ]
    beats: list[dict[str, Any]] = []
    cumulative_budget = 0
    for index, (role, budget) in enumerate(zip(roles, budgets), start=1):
        cumulative_budget += budget
        event_index = index - 2
        event = events[event_index] if 0 <= event_index < len(events) else None
        if role == "opening":
            instruction = (
                "Execute the saved generation kickoff as immediate on-page action. "
                "Establish the chapter's physical and causal starting state without recap."
            )
        elif role == "closing":
            instruction = (
                "Complete the saved chapter objective and close on its resulting action, decision, "
                "or consequence. Do not summarize the chapter or invent a later-chapter event."
            )
        elif role == "pre_closing":
            instruction = (
                "Advance the authorized objective to the decision or consequence that makes the "
                "saved ending possible, but do not write the closing passage yet."
            )
        else:
            instruction = (
                "Advance the saved chapter objective through new consequential action, reaction, "
                "dialogue, or setting interaction already permitted by the chapter authority."
            )
        beat: dict[str, Any] = {
            "beat_number": index,
            "role": role,
            "budget_words": budget,
            "cumulative_budget_words": cumulative_budget,
            "instruction": instruction,
            "chapter_objective": objective,
            "generation_kickoff": kickoff,
            "authorized_expansion_surfaces": surfaces,
        }
        if event is not None:
            beat["required_event"] = event
        beats.append(beat)

    closing_budget = budgets[-1]
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "experimental_progressive_beat",
        "minimum_words": minimum,
        "drafting_target_words": target,
        "pre_closing_floor_words": max(minimum - closing_budget, 1),
        "maximum_continuation_calls": MAXIMUM_CONTINUATION_CALLS,
        "beats": beats,
        "source_task_sha256": _sha(
            json.dumps(task, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        ),
    }


def _parse_composition_prompt(composition_prompt_text: str) -> dict[str, Any]:
    try:
        payload = json.loads(str(composition_prompt_text or ""))
    except json.JSONDecodeError as exc:
        raise ProgressiveBeatGenerationError(
            "PROGRESSIVE_PROMPT_INVALID",
            "The provider composition prompt is not valid JSON.",
        ) from exc
    if not isinstance(payload, dict):
        raise ProgressiveBeatGenerationError(
            "PROGRESSIVE_PROMPT_INVALID",
            "The provider composition prompt must be a JSON object.",
        )
    return payload


def _beat_prompt(
    base_payload: dict[str, Any],
    *,
    plan: dict[str, Any],
    beat: dict[str, Any],
    approved_text: str,
    requested_words: int,
    continuation: bool,
) -> str:
    payload = deepcopy(base_payload)
    task = dict(payload.get("generation_task") or {})
    overall_contract = dict(task.get("word_count_contract") or {})
    task.update(
        {
            "task": "draft_progressive_chapter_beat",
            "target_words": int(requested_words),
            "word_count_contract": {
                "section_budget_words": int(requested_words),
                "chapter_minimum_words": int(plan["minimum_words"]),
                "chapter_drafting_target_words": int(plan["drafting_target_words"]),
                "section_is_not_a_complete_chapter": True,
            },
            "progressive_beat_execution": {
                **dict(beat),
                "continuation": bool(continuation),
                "requested_words": int(requested_words),
                "approved_chapter_word_count": prose_rulebook_service.measure_prose(approved_text)["word_count"],
                "pre_closing_floor_words": int(plan["pre_closing_floor_words"]),
                "overall_provider_word_contract": overall_contract,
            },
            "approved_chapter_so_far": approved_text,
            "length_instruction": (
                f"Write only this section, approximately {int(requested_words)} words. "
                "Do not begin the following beat."
            ),
            "section_instruction": (
                (
                    "Continue directly from your last sentence. Complete the current beat only. "
                    if continuation
                    else "Continue directly from the approved chapter-so-far and write this beat only. "
                )
                + "Do not recap, restart, summarize prior prose, add a title, or close the chapter unless this is the closing beat. "
                "Return only new prose to append after the approved text."
            ),
        }
    )
    payload["generation_task"] = task
    payload["progressive_generation"] = {
        "schema_version": SCHEMA_VERSION,
        "forward_only": True,
        "full_chapter_rewrite_allowed": False,
        "beat_plan_sha256": _sha(
            json.dumps(plan, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        ),
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _record_call(role: str, beat: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    text = str(result.get("output_text") or "")
    return {
        "role": role,
        "beat_number": int(beat.get("beat_number") or 0),
        "beat_role": str(beat.get("role") or ""),
        "text": text,
        "text_sha256": _sha(text),
        "word_count": prose_rulebook_service.measure_prose(text)["word_count"],
        "stop_reason": str(result.get("stop_reason") or "").strip() or None,
        "provider_status": str(result.get("provider_status") or "").strip(),
        "provider_request_id": str(result.get("provider_request_id") or "").strip() or None,
        "returned_model_id": str(result.get("returned_model_id") or "").strip(),
        "received_at": result.get("received_at"),
        "usage": dict(result.get("usage") or {}),
    }


def _require_usable_call(record: dict[str, Any], calls: list[dict[str, Any]]) -> None:
    if not str(record.get("text") or "").strip():
        raise ProgressiveBeatGenerationError(
            "PROGRESSIVE_EMPTY_SECTION",
            "A progressive beat returned no prose.",
            completed_calls=calls,
        )
    if str(record.get("stop_reason") or "").casefold() in {
        "max_tokens", "max_output_tokens", "length", "token_limit",
    }:
        raise ProgressiveBeatGenerationError(
            "PROGRESSIVE_SECTION_TRUNCATED",
            "A progressive beat reached the provider output limit.",
            completed_calls=calls + [record],
        )


def _require_section_validation(
    validator: Callable[[str, dict[str, Any]], dict[str, Any]] | None,
    cumulative_text: str,
    beat: dict[str, Any],
    calls: list[dict[str, Any]],
) -> dict[str, Any]:
    if validator is None:
        return {"passed": True, "blockers": [], "mode": "deferred_to_final_validation"}
    report = validator(cumulative_text, dict(beat))
    report = dict(report or {})
    if report.get("passed") is True:
        return report
    blockers = [item for item in list(report.get("blockers") or []) if isinstance(item, dict)]
    message = next(
        (str(item.get("message") or "").strip() for item in blockers if str(item.get("message") or "").strip()),
        "The progressive section failed its validation gate.",
    )
    raise ProgressiveBeatGenerationError(
        "PROGRESSIVE_SECTION_VALIDATION_FAILED",
        message,
        completed_calls=calls,
    )


def execute_progressive_beats(
    *,
    executor: Callable[..., dict[str, Any]],
    provider_id: str,
    model_id: str,
    system_text: str,
    composition_prompt_text: str,
    max_output_tokens: int,
    api_key: str,
    timeout_seconds: float,
    minimum_words: int,
    drafting_target_words: int,
    hard_prose_metrics: dict[str, Any],
    section_validator: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Generate a chapter forward-only and return a non-promoted experiment result."""

    base_payload = _parse_composition_prompt(composition_prompt_text)
    generation_task = dict(base_payload.get("generation_task") or {})
    plan = build_progressive_beat_plan(
        generation_task,
        minimum_words=minimum_words,
        drafting_target_words=drafting_target_words,
    )
    common = {
        "provider_id": str(provider_id),
        "model_id": str(model_id),
        "system_text": str(system_text),
        "max_output_tokens": int(max_output_tokens),
        "api_key": str(api_key),
        "timeout_seconds": float(timeout_seconds),
        "disable_reasoning": True,
    }
    completed_calls: list[dict[str, Any]] = []
    approved_sections: list[str] = []
    validation_reports: list[dict[str, Any]] = []
    continuation_calls = 0
    beats = list(plan["beats"])

    for beat_index, raw_beat in enumerate(beats):
        beat = dict(raw_beat)
        approved_text = "\n\n".join(approved_sections)
        current_words = prose_rulebook_service.measure_prose(approved_text)["word_count"]
        if beat.get("role") == "closing" and current_words < int(plan["pre_closing_floor_words"]):
            raise ProgressiveBeatGenerationError(
                "PROGRESSIVE_PRE_CLOSING_FLOOR_NOT_MET",
                (
                    f"Progressive generation reached {current_words} words before the closing beat; "
                    f"the pre-closing floor is {int(plan['pre_closing_floor_words'])}. "
                    "The chapter cannot close without another author-approved beat."
                ),
                completed_calls=completed_calls,
            )

        remaining_target = max(int(plan["drafting_target_words"]) - current_words, 0)
        remaining_beats = max(len(beats) - beat_index, 1)
        redistributed_budget = max(
            int(beat.get("budget_words") or 0),
            (remaining_target + remaining_beats - 1) // remaining_beats,
        )
        if beat.get("role") == "closing":
            redistributed_budget = max(
                redistributed_budget,
                int(plan["minimum_words"]) - current_words,
            )
        if progress_callback:
            progress_callback({
                "phase": "beat_started",
                "beat_number": int(beat["beat_number"]),
                "beat_total": len(beats),
                "role": str(beat["role"]),
                "current_word_count": current_words,
                "requested_words": redistributed_budget,
            })
        prompt = _beat_prompt(
            base_payload,
            plan=plan,
            beat=beat,
            approved_text=approved_text,
            requested_words=redistributed_budget,
            continuation=False,
        )
        result = executor(prompt_text=prompt, **common)
        record = _record_call("beat", beat, result)
        _require_usable_call(record, completed_calls)
        completed_calls.append(record)
        approved_sections.append(str(record["text"]).strip())
        cumulative = "\n\n".join(approved_sections)
        validation_reports.append(
            _require_section_validation(section_validator, cumulative, beat, completed_calls)
        )

        short_threshold = max(int(redistributed_budget * SHORT_BEAT_RATIO), 1)
        if (
            int(record["word_count"]) < short_threshold
            and beat.get("role") != "closing"
            and continuation_calls < MAXIMUM_CONTINUATION_CALLS
        ):
            continuation_calls += 1
            shortage = max(redistributed_budget - int(record["word_count"]), 1)
            continuation_prompt = _beat_prompt(
                base_payload,
                plan=plan,
                beat=beat,
                approved_text=cumulative,
                requested_words=shortage,
                continuation=True,
            )
            continuation_result = executor(prompt_text=continuation_prompt, **common)
            continuation_record = _record_call("continuation", beat, continuation_result)
            _require_usable_call(continuation_record, completed_calls)
            completed_calls.append(continuation_record)
            approved_sections.append(str(continuation_record["text"]).strip())
            cumulative = "\n\n".join(approved_sections)
            validation_reports.append(
                _require_section_validation(section_validator, cumulative, beat, completed_calls)
            )
        if progress_callback:
            progress_callback({
                "phase": "beat_completed",
                "beat_number": int(beat["beat_number"]),
                "beat_total": len(beats),
                "role": str(beat["role"]),
                "current_word_count": prose_rulebook_service.measure_prose(cumulative)["word_count"],
            })

    final_text = "\n\n".join(approved_sections)
    final_word_count = prose_rulebook_service.measure_prose(final_text)["word_count"]
    final_stop_reason = str(completed_calls[-1].get("stop_reason") or "") if completed_calls else ""
    quality_gate = generation_quality_gate_service.evaluate_output(
        final_text,
        stop_reason=final_stop_reason,
        hard_prose_metrics=dict(hard_prose_metrics or {}),
    )
    final_call = dict(completed_calls[-1]) if completed_calls else {}
    final_result = {
        "output_text": final_text,
        "stop_reason": final_call.get("stop_reason"),
        "provider_status": final_call.get("provider_status"),
        "provider_request_id": final_call.get("provider_request_id"),
        "returned_model_id": final_call.get("returned_model_id"),
        "received_at": final_call.get("received_at"),
        "usage": dict(final_call.get("usage") or {}),
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "experimental_progressive_beat",
        "promoted_to_author_review": False,
        "beat_plan": plan,
        "calls": completed_calls,
        "continuation_call_count": continuation_calls,
        "section_validation_reports": validation_reports,
        "final_text": final_text,
        "final_text_sha256": _sha(final_text),
        "final_word_count": final_word_count,
        "final_result": final_result,
        "quality_gate": quality_gate,
    }
