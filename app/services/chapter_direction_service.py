"""Genre-neutral Chapter Direction schema and deterministic recommendation.

This module owns planning metadata only.  It does not persist plans, call a
model/provider, prepare Chapter Knowledge, or change generation authority.
"""

from __future__ import annotations

from copy import deepcopy
import os
from typing import Any


DIRECTION_SCHEMA_VERSION = "chapter_direction_v1"
DIRECTION_POLICY_VERSION = "chapter_direction_policy_v1"
ENV_FEATURE_MODE = "ITALUS_CHAPTER_PLANNING_VNEXT"

DEVELOPMENT_TYPES = (
    "introduce",
    "continue",
    "escalate",
    "apex",
    "resolve",
    "aftermath",
    "transition",
)
DEVELOPMENT_REF_KINDS = frozenset(
    {
        "canon_event",
        "story_control",
        "book_arc",
        "relationship",
        "mystery",
        "continuity_obligation",
        "author_development",
    }
)
CHAPTER_SHAPES = frozenset(
    {"", "continuous_scene", "multiple_scenes", "transition", "aftermath"}
)


class ChapterDirectionContractError(ValueError):
    """Raised when an explicitly supplied direction is structurally invalid."""


def chapter_planning_vnext_state() -> dict[str, Any]:
    """Return the provider-inert capability state; absent configuration is off."""

    requested = str(os.getenv(ENV_FEATURE_MODE, "off") or "off").strip().casefold()
    mode = requested if requested in {"off", "shadow", "on"} else "off"
    return {
        "mode": mode,
        "enabled": mode == "on",
        "shadow": mode == "shadow",
        "provider_projection_enabled": False,
        "schema_version": DIRECTION_SCHEMA_VERSION,
        "policy_version": DIRECTION_POLICY_VERSION,
    }


def recommend_development(
    *,
    plan: dict[str, Any],
    continuity: dict[str, Any],
    book_plan: dict[str, Any],
) -> dict[str, Any]:
    """Return an explainable, unsaved recommendation without mutating inputs."""

    plan_copy = deepcopy(plan) if isinstance(plan, dict) else {}
    continuity_copy = deepcopy(continuity) if isinstance(continuity, dict) else {}
    book_copy = deepcopy(book_plan) if isinstance(book_plan, dict) else {}

    explicit = _development_type(
        (plan_copy.get("chapter_development") or {}).get("selected_type")
        if isinstance(plan_copy.get("chapter_development"), dict)
        else plan_copy.get("development_type")
    )
    if explicit:
        recommendation = explicit
        reason = "The author already selected this Chapter Development."
    elif _truthy_signal(book_copy, "planned_resolution", "resolves_here", "resolution"):
        recommendation = "resolve"
        reason = "The Book Plan schedules completion of an active development here."
    elif _truthy_signal(book_copy, "planned_apex", "apex_here", "decisive_turn"):
        recommendation = "apex"
        reason = "The Book Plan schedules the decisive turn here."
    elif _truthy_signal(plan_copy, "location_transition", "time_transition", "viewpoint_transition"):
        recommendation = "transition"
        reason = "The plan changes location, time period, or viewpoint focus."
    elif _truthy_signal(plan_copy, "aftermath", "consequence_only"):
        recommendation = "aftermath"
        reason = "The plan focuses on consequences of an established event."
    elif _truthy_signal(plan_copy, "increases_certainty", "increases_conflict", "increases_danger", "escalates"):
        recommendation = "escalate"
        reason = "The selected authority increases certainty, conflict, danger, or cost."
    elif plan_copy.get("assigned_event_refs") and not _truthy_signal(
        continuity_copy, "selected_event_established", "event_established"
    ):
        recommendation = "introduce"
        reason = "A selected event is not yet established in Approved Continuity."
    elif continuity_copy.get("active_developments") or continuity_copy.get("unresolved_obligations"):
        recommendation = "continue"
        reason = "Approved Continuity contains an unresolved active development."
    else:
        recommendation = ""
        reason = (
            "Italus cannot determine whether this chapter introduces, continues, "
            "or changes a development. The author must choose the intended direction."
        )

    return {
        "recommended_development_type": recommendation,
        "reason": reason,
        "method": "deterministic",
        "persisted": False,
        "policy_version": DIRECTION_POLICY_VERSION,
    }


def normalize_direction(value: dict[str, Any], *, authority: dict[str, Any]) -> dict[str, Any]:
    """Normalize a direction while preserving forward-compatible unknown fields."""

    if value is None:
        value = {}
    if not isinstance(value, dict):
        raise ChapterDirectionContractError("chapter_direction must be an object.")
    authority = authority if isinstance(authority, dict) else {}
    normalized = deepcopy(value)

    development_type = _development_type(value.get("development_type"), strict=True)
    shape = _clean(value.get("chapter_shape"))
    if shape not in CHAPTER_SHAPES:
        raise ChapterDirectionContractError(
            "chapter_shape must be continuous_scene, multiple_scenes, transition, or aftermath."
        )

    normalized.update(
        {
            "schema_version": DIRECTION_SCHEMA_VERSION,
            "development_type": development_type,
            "primary_development_ref": _normalize_development_ref(
                value.get("primary_development_ref")
            ),
            "secondary_development_refs": _normalize_development_refs(
                value.get("secondary_development_refs")
            ),
            "starting_state": _normalize_summary_block(
                value.get("starting_state"),
                extra_boolean_keys=("locked",),
            ),
            "progression_obligation": _normalize_summary_block(
                value.get("progression_obligation"),
                list_keys=("source_refs",),
            ),
            "ending_condition": _normalize_summary_block(
                value.get("ending_condition"),
                text_keys=("development_state_after",),
            ),
            "chapter_shape": shape,
            "unresolved_refs": _clean_list(value.get("unresolved_refs")),
            "author_confirmed": value.get("author_confirmed") is True,
            "source_plan_sha256": _clean(
                authority.get("source_plan_sha256", value.get("source_plan_sha256"))
            ),
            "source_continuity_sha256": _clean(
                authority.get(
                    "source_continuity_sha256",
                    value.get("source_continuity_sha256"),
                )
            ),
            "policy_version": DIRECTION_POLICY_VERSION,
        }
    )
    return normalized


def compile_direction(
    *,
    plan: dict[str, Any],
    continuity: dict[str, Any],
    book_plan: dict[str, Any],
) -> dict[str, Any]:
    """Compile saved direction fields only; recommendation remains explicitly unsaved."""

    plan = plan if isinstance(plan, dict) else {}
    authority = {
        "source_plan_sha256": _clean(
            plan.get("source_plan_sha256", plan.get("content_hash"))
        ),
        "source_continuity_sha256": _clean(
            continuity.get("source_continuity_sha256", continuity.get("content_hash"))
            if isinstance(continuity, dict)
            else ""
        ),
    }
    direction = normalize_direction(plan.get("chapter_direction") or {}, authority=authority)
    development = plan.get("chapter_development") or {}
    selected = (
        development.get("selected_type") if isinstance(development, dict) else ""
    )
    if not direction["development_type"] and selected:
        direction["development_type"] = _development_type(selected, strict=True)
    direction["recommendation"] = recommend_development(
        plan=plan,
        continuity=continuity,
        book_plan=book_plan,
    )
    return direction


def _development_type(value: Any, *, strict: bool = False) -> str:
    cleaned = _clean(value).casefold().replace("reach_apex", "apex").replace("show_aftermath", "aftermath")
    if not cleaned:
        return ""
    if cleaned not in DEVELOPMENT_TYPES:
        if strict:
            raise ChapterDirectionContractError(
                "development_type must be introduce, continue, escalate, apex, resolve, aftermath, or transition."
            )
        return ""
    return cleaned


def _normalize_development_ref(value: Any) -> dict[str, Any]:
    if value in (None, ""):
        return {}
    if not isinstance(value, dict):
        raise ChapterDirectionContractError("A development reference must be an object.")
    result = deepcopy(value)
    kind = _clean(value.get("kind"))
    development_id = _clean(value.get("development_id"))
    if kind and kind not in DEVELOPMENT_REF_KINDS:
        raise ChapterDirectionContractError(f"Unsupported development reference kind: {kind}.")
    if kind and not development_id:
        raise ChapterDirectionContractError("A development reference requires development_id.")
    result.update({"kind": kind, "development_id": development_id})
    if "label" in value:
        result["label"] = _clean(value.get("label"))
    return result


def _normalize_development_refs(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ChapterDirectionContractError("secondary_development_refs must be an array.")
    return [_normalize_development_ref(item) for item in value if item not in (None, "")]


def _normalize_summary_block(
    value: Any,
    *,
    extra_boolean_keys: tuple[str, ...] = (),
    list_keys: tuple[str, ...] = (),
    text_keys: tuple[str, ...] = (),
) -> dict[str, Any]:
    if value in (None, ""):
        value = {}
    if not isinstance(value, dict):
        raise ChapterDirectionContractError("Chapter Direction sections must be objects.")
    result = deepcopy(value)
    result["summary"] = _clean(value.get("summary"))
    for key in extra_boolean_keys:
        result[key] = value.get(key) is True
    for key in list_keys:
        result[key] = _clean_list(value.get(key))
    for key in text_keys:
        result[key] = _clean(value.get(key))
    return result


def _truthy_signal(value: dict[str, Any], *keys: str) -> bool:
    return any(value.get(key) not in (None, "", False, [], {}) for key in keys)


def _clean_list(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ChapterDirectionContractError("Direction reference lists must be arrays.")
    return list(dict.fromkeys(_clean(item) for item in value if _clean(item)))


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()
