"""Validation for reveal-safe, chapter-scoped typed provider facts."""

from __future__ import annotations

from copy import deepcopy
import re
from typing import Any


SCHEMA_VERSION = "typed_authorized_facts_v1"
_TOKEN = re.compile(r"^[a-z][a-z0-9_]{0,79}$")
_RECORD_TYPES = {"character", "event", "location", "world", "organization", "object"}
_ENTITY_TYPES = {"human", "tree", "animal", "location", "event", "organization", "object", "concept"}


class TypedAuthorizedFactError(ValueError):
    pass


def validate_contract(
    value: Any,
    *,
    selected_record_ids: set[str],
    book_number: int,
    chapter_number: int,
) -> dict[str, Any]:
    if not isinstance(value, dict) or value.get("schema_version") != SCHEMA_VERSION:
        raise TypedAuthorizedFactError("Typed authorized facts have an invalid schema.")
    claims = value.get("claims")
    categories = value.get("forbidden_reveal_categories")
    if not isinstance(claims, list) or not claims:
        raise TypedAuthorizedFactError("At least one typed authorized claim is required.")
    if not isinstance(categories, list) or any(not isinstance(v, str) or not _TOKEN.fullmatch(v) for v in categories):
        raise TypedAuthorizedFactError("Forbidden reveal categories must be non-secret category codes.")
    if len(categories) != len(set(categories)):
        raise TypedAuthorizedFactError("Forbidden reveal categories must be unique.")

    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw in claims:
        if not isinstance(raw, dict):
            raise TypedAuthorizedFactError("Typed claim must be an object.")
        claim_id = str(raw.get("claim_id") or "")
        predicate = str(raw.get("predicate") or "")
        if not _TOKEN.fullmatch(claim_id) or claim_id in seen or not _TOKEN.fullmatch(predicate):
            raise TypedAuthorizedFactError("Typed claim identity or predicate is invalid or duplicated.")
        seen.add(claim_id)
        subject = _validate_endpoint(raw.get("subject"), selected_record_ids, allow_literal=False)
        obj = _validate_endpoint(raw.get("object"), selected_record_ids, allow_literal=True)
        scope = raw.get("scope")
        if not isinstance(scope, dict) or int(scope.get("book_number") or 0) != int(book_number) or int(scope.get("chapter_number") or 0) != int(chapter_number):
            raise TypedAuthorizedFactError("Typed claim scope does not match the current chapter.")
        event_id = str(scope.get("event_id") or "")
        if event_id and event_id not in selected_record_ids:
            raise TypedAuthorizedFactError("Typed claim event scope is not selected.")
        if raw.get("required") is not True:
            raise TypedAuthorizedFactError("Provider typed claims must be explicitly required.")
        normalized.append({
            "claim_id": claim_id,
            "subject": subject,
            "predicate": predicate,
            "object": obj,
            "scope": {"book_number": int(book_number), "chapter_number": int(chapter_number), **({"event_id": event_id} if event_id else {})},
            "required": True,
        })
    return {"schema_version": SCHEMA_VERSION, "claims": normalized, "forbidden_reveal_categories": list(categories)}


def _validate_endpoint(value: Any, selected: set[str], *, allow_literal: bool) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise TypedAuthorizedFactError("Typed claim endpoint must be an object.")
    kind = str(value.get("kind") or "")
    if kind == "record_ref":
        record_id = str(value.get("record_id") or "")
        record_type = str(value.get("record_type") or "")
        role = str(value.get("role") or "")
        entity_type = str(value.get("entity_type") or "")
        if record_id not in selected or record_type not in _RECORD_TYPES or not _TOKEN.fullmatch(role) or entity_type not in _ENTITY_TYPES:
            raise TypedAuthorizedFactError("Typed record endpoint is invalid or not selected.")
        return {"kind": kind, "record_id": record_id, "record_type": record_type, "role": role, "entity_type": entity_type}
    if allow_literal and kind == "literal":
        value_type = str(value.get("value_type") or "")
        literal = value.get("value")
        if value_type not in {"text", "boolean", "integer"} or isinstance(literal, (dict, list)) or literal is None:
            raise TypedAuthorizedFactError("Typed literal endpoint is invalid.")
        if value_type == "text" and (not isinstance(literal, str) or not literal.strip() or len(literal) > 160):
            raise TypedAuthorizedFactError("Typed text literal is invalid.")
        if value_type == "boolean" and not isinstance(literal, bool):
            raise TypedAuthorizedFactError("Typed boolean literal is invalid.")
        if value_type == "integer" and (isinstance(literal, bool) or not isinstance(literal, int)):
            raise TypedAuthorizedFactError("Typed integer literal is invalid.")
        return {"kind": kind, "value_type": value_type, "value": literal}
    raise TypedAuthorizedFactError("Typed claim endpoint kind is invalid.")
