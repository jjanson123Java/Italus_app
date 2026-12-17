"""Optional Chapter Beat schema, normalization, and stable dependency hashing."""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from typing import Any


BEAT_SCHEMA_VERSION = "chapter_beat_v1"
BEAT_POLICY_VERSION = "chapter_beat_policy_v1"
BEAT_ORIGINS = frozenset({"author", "extracted", "suggested"})


class ChapterBeatContractError(ValueError):
    """Raised when explicit optional-beat data is structurally invalid."""


def normalize_beats(
    values: list[dict[str, Any]],
    *,
    authority: dict[str, Any],
) -> list[dict[str, Any]]:
    if values is None:
        return []
    if not isinstance(values, list):
        raise ChapterBeatContractError("optional_beats must be an array.")
    authority = authority if isinstance(authority, dict) else {}
    normalized: list[tuple[int, int, dict[str, Any]]] = []
    seen_ids: set[str] = set()
    for index, value in enumerate(values):
        if not isinstance(value, dict):
            raise ChapterBeatContractError("optional_beats entries must be objects.")
        beat = deepcopy(value)
        origin = _clean(value.get("origin") or "author").casefold()
        if origin not in BEAT_ORIGINS:
            raise ChapterBeatContractError("Beat origin must be author, extracted, or suggested.")
        title = _clean(value.get("title"))
        instruction = _clean(value.get("instruction"))
        if not title or not instruction:
            raise ChapterBeatContractError("Each beat requires a title and instruction.")
        ordinal = _nonnegative_int(value.get("ordinal"), default=index + 1)
        beat.update(
            {
                "schema_version": BEAT_SCHEMA_VERSION,
                "parent_direction_item_id": _clean(
                    value.get("parent_direction_item_id") or "progression_obligation"
                ),
                "title": title,
                "instruction": instruction,
                "origin": origin,
                "source_refs": _clean_list(value.get("source_refs")),
                "approved": value.get("approved") is True,
                "required_in_prose": value.get("required_in_prose") is True,
                "pinned": value.get("pinned") is True,
                "dependencies": _clean_list(value.get("dependencies")),
                "ordinal": ordinal,
                "source_plan_sha256": _clean(
                    authority.get("source_plan_sha256", value.get("source_plan_sha256"))
                ),
                "source_continuity_sha256": _clean(
                    authority.get(
                        "source_continuity_sha256",
                        value.get("source_continuity_sha256"),
                    )
                ),
                "policy_version": BEAT_POLICY_VERSION,
            }
        )
        beat_id = _clean(value.get("beat_id")) or _derived_beat_id(beat, authority)
        if beat_id in seen_ids:
            raise ChapterBeatContractError(f"Duplicate beat_id: {beat_id}.")
        seen_ids.add(beat_id)
        beat["beat_id"] = beat_id
        beat["dependency_hash"] = beat_dependency_hash(beat=beat, authority=authority)
        normalized.append((ordinal, index, beat))
    return [beat for _, _, beat in sorted(normalized, key=lambda item: (item[0], item[1]))]


def beat_dependency_hash(*, beat: dict[str, Any], authority: dict[str, Any]) -> str:
    if not isinstance(beat, dict):
        raise ChapterBeatContractError("beat must be an object.")
    authority = authority if isinstance(authority, dict) else {}
    payload = {
        "beat_id": _clean(beat.get("beat_id")),
        "parent_direction_item_id": _clean(beat.get("parent_direction_item_id")),
        "title": _clean(beat.get("title")),
        "instruction": _clean(beat.get("instruction")),
        "source_refs": sorted(_clean_list(beat.get("source_refs"))),
        "dependencies": sorted(_clean_list(beat.get("dependencies"))),
        "required_in_prose": beat.get("required_in_prose") is True,
        "source_plan_sha256": _clean(
            authority.get("source_plan_sha256", beat.get("source_plan_sha256"))
        ),
        "source_continuity_sha256": _clean(
            authority.get(
                "source_continuity_sha256",
                beat.get("source_continuity_sha256"),
            )
        ),
        "policy_version": BEAT_POLICY_VERSION,
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _derived_beat_id(beat: dict[str, Any], authority: dict[str, Any]) -> str:
    payload = {
        "parent": _clean(beat.get("parent_direction_item_id")),
        "title": _clean(beat.get("title")),
        "instruction": _clean(beat.get("instruction")),
        "origin": _clean(beat.get("origin")),
        "source_refs": sorted(_clean_list(beat.get("source_refs"))),
        "authority": {
            "plan": _clean(authority.get("source_plan_sha256")),
            "continuity": _clean(authority.get("source_continuity_sha256")),
        },
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return "beat_" + hashlib.sha256(encoded).hexdigest()[:24]


def _nonnegative_int(value: Any, *, default: int) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError):
        result = default
    if result < 0:
        raise ChapterBeatContractError("Beat ordinal must be zero or greater.")
    return result


def _clean_list(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ChapterBeatContractError("Beat reference lists must be arrays.")
    return list(dict.fromkeys(_clean(item) for item in value if _clean(item)))


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split()).strip()
