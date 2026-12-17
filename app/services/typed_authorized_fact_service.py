"""Validation for reveal-safe, chapter-scoped typed provider facts."""

from __future__ import annotations

from copy import deepcopy
import re
from typing import Any


SCHEMA_VERSION = "typed_authorized_facts_v1"
_TOKEN = re.compile(r"^[a-z][a-z0-9_]{0,79}$")
_RECORD_TYPES = {"character", "event", "location", "world", "organization", "object"}
_ENTITY_TYPES = {"character", "human", "tree", "animal", "location", "event", "organization", "object", "concept"}
_DEFAULT_ENTITY_TYPE = {
    "character": "character",
    "event": "event",
    "location": "location",
    "world": "concept",
    "organization": "organization",
    "object": "object",
}


class TypedAuthorizedFactError(ValueError):
    pass


def resolve_chapter_contract(
    *,
    chapter_plan: Any,
    typed_chapter_contracts: Any,
    book_number: int,
    chapter_number: int,
    record_entity_types: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Resolve one executable typed contract from the saved Chapter Plan.

    Every selected Canon or event record becomes an explicit chapter-scoped
    presence obligation. A project may additionally provide one specialized
    contract for the same chapter; those claims are validated and merged with
    the plan-derived obligations. This keeps specialized anatomy or reveal-safe
    facts without requiring hand-authored contracts for every future chapter.
    """

    if not isinstance(chapter_plan, dict):
        raise TypedAuthorizedFactError("A saved Chapter Plan is required.")
    try:
        resolved_book = int(book_number)
        resolved_chapter = int(chapter_number)
    except (TypeError, ValueError) as exc:
        raise TypedAuthorizedFactError("Valid chapter position is required.") from exc
    if resolved_book < 1 or resolved_chapter < 1:
        raise TypedAuthorizedFactError("Valid chapter position is required.")

    selected_refs: list[dict[str, str]] = []
    selected_ids: set[str] = set()
    for field in ("selected_canon_refs", "assigned_event_refs", "pov"):
        values = chapter_plan.get(field) or []
        if not isinstance(values, list):
            raise TypedAuthorizedFactError("Chapter Plan selected references are invalid.")
        for raw in values:
            if not isinstance(raw, dict):
                raise TypedAuthorizedFactError("Chapter Plan selected reference is invalid.")
            record_id = str(raw.get("record_id") or "").strip()
            record_type = str(raw.get("record_type") or "").strip()
            if not record_id or record_type not in _RECORD_TYPES:
                raise TypedAuthorizedFactError("Chapter Plan selected reference is invalid.")
            if record_id in selected_ids:
                continue
            selected_ids.add(record_id)
            selected_refs.append({"record_id": record_id, "record_type": record_type})
    if not selected_refs:
        raise TypedAuthorizedFactError(
            "Select at least one Canon or event record before preparing Chapter Knowledge."
        )

    entity_types = dict(record_entity_types or {})
    if any(value not in _ENTITY_TYPES for value in entity_types.values()):
        raise TypedAuthorizedFactError("Record permission entity type is invalid.")

    derived_claims: list[dict[str, Any]] = []
    for ordinal, ref in enumerate(selected_refs, start=1):
        record_type = ref["record_type"]
        derived_claims.append({
            "claim_id": f"chapter_selection_{ordinal:03d}",
            "subject": {
                "kind": "record_ref",
                "record_id": ref["record_id"],
                "record_type": record_type,
                "role": f"required_{record_type}_{ordinal:03d}",
                "entity_type": entity_types.get(
                    ref["record_id"], _DEFAULT_ENTITY_TYPE[record_type]
                ),
            },
            "predicate": "selected_for_chapter",
            "object": {"kind": "literal", "value_type": "boolean", "value": True},
            "scope": {
                "book_number": resolved_book,
                "chapter_number": resolved_chapter,
            },
            "required": True,
        })

    if typed_chapter_contracts is None:
        typed_chapter_contracts = []
    if not isinstance(typed_chapter_contracts, list):
        raise TypedAuthorizedFactError("Typed chapter contracts must be a list.")
    matching = [
        item for item in typed_chapter_contracts
        if isinstance(item, dict)
        and (item.get("book_number"), item.get("chapter_number"))
        == (resolved_book, resolved_chapter)
    ]
    if len(matching) > 1:
        raise TypedAuthorizedFactError(
            "Only one specialized typed authorized-fact contract is allowed for the chapter."
        )

    forbidden_categories: list[str] = []
    if matching:
        specialized = validate_contract(
            matching[0].get("contract"),
            selected_record_ids=selected_ids,
            book_number=resolved_book,
            chapter_number=resolved_chapter,
        )
        specialized_ids = {str(item.get("claim_id") or "") for item in specialized["claims"]}
        if any(item["claim_id"] in specialized_ids for item in derived_claims):
            raise TypedAuthorizedFactError(
                "Specialized typed claim identity conflicts with a Chapter Plan claim."
            )
        derived_claims.extend(deepcopy(specialized["claims"]))
        forbidden_categories = list(specialized["forbidden_reveal_categories"])

    return validate_contract(
        {
            "schema_version": SCHEMA_VERSION,
            "claims": derived_claims,
            "forbidden_reveal_categories": forbidden_categories,
        },
        selected_record_ids=selected_ids,
        book_number=resolved_book,
        chapter_number=resolved_chapter,
    )


def resolve_chapter_authorization(
    *,
    chapter_plan: Any,
    authorization_document: Any,
    available_record_ids: set[str],
    book_number: int,
    chapter_number: int,
) -> dict[str, Any]:
    """Validate the complete optional authorization document for one chapter."""

    selected_ref_map: dict[str, str] = {}
    if not isinstance(chapter_plan, dict):
        raise TypedAuthorizedFactError("A saved Chapter Plan is required.")
    for field in ("selected_canon_refs", "assigned_event_refs", "pov"):
        for ref in chapter_plan.get(field) or []:
            if not isinstance(ref, dict):
                raise TypedAuthorizedFactError("Chapter Plan selected reference is invalid.")
            record_id = str(ref.get("record_id") or "").strip()
            record_type = str(ref.get("record_type") or "").strip()
            if record_id and record_id not in selected_ref_map:
                selected_ref_map[record_id] = record_type

    entries: Any = []
    record_entries: Any = []
    chapter_constraints: Any = []
    typed_contracts: Any = []
    if authorization_document is not None:
        if (
            not isinstance(authorization_document, dict)
            or authorization_document.get("schema_version") != 2
        ):
            raise TypedAuthorizedFactError(
                "Chapter-safe Canon permissions have an invalid schema."
            )
        entries = authorization_document.get("chapter_permissions")
        record_entries = authorization_document.get("record_permissions") or []
        chapter_constraints = authorization_document.get("chapter_constraints") or []
        typed_contracts = authorization_document.get("typed_chapter_contracts")
        if not isinstance(entries, list) or not isinstance(record_entries, list):
            raise TypedAuthorizedFactError("Chapter-safe Canon permissions must be lists.")
        if not isinstance(chapter_constraints, list):
            raise TypedAuthorizedFactError("Provider-safe chapter constraints must be a list.")

    active_control_ids = set(chapter_plan.get("story_control_refs") or [])
    safe_by_id: dict[str, dict[str, Any]] = {}
    safe_order: list[str] = []
    record_entity_types: dict[str, str] = {}
    provider_safe_constraints: list[str] = []

    def add_constraints(values: Any) -> None:
        if values is None:
            return
        if (
            not isinstance(values, list)
            or any(
                not isinstance(value, str)
                or not value.strip()
                or len(value) > 400
                for value in values
            )
        ):
            raise TypedAuthorizedFactError(
                "Provider-safe constraints must be non-empty bounded strings."
            )
        for value in values:
            normalized = value.strip()
            if normalized not in provider_safe_constraints:
                provider_safe_constraints.append(normalized)

    current_position = (int(book_number), int(chapter_number))
    permission_items: list[tuple[dict[str, Any], str]] = [
        (item, "global") for item in record_entries
    ]
    for item in entries:
        if not isinstance(item, dict):
            continue
        item_position = (item.get("book_number"), item.get("chapter_number"))
        if item_position == current_position:
            permission_items.append((item, "current_chapter"))
            continue
        # Positive, reveal-safe facts become established knowledge after their
        # authorized chapter. They may be reused only when the same record is
        # explicitly selected again in a later chapter of the same book.
        # Story-Control-bound permissions are reveal grants, not durable facts,
        # and never carry forward. Neither constraints nor reveal boundaries
        # are promoted by this path.
        try:
            prior_same_book = (
                int(item.get("book_number") or 0) == current_position[0]
                and 0 < int(item.get("chapter_number") or 0) < current_position[1]
            )
        except (TypeError, ValueError):
            prior_same_book = False
        if (
            prior_same_book
            and not str(item.get("selected_story_control_id") or "").strip()
            and str(item.get("record_id") or "").strip() in selected_ref_map
        ):
            permission_items.append((item, "established_fact"))

    for item, permission_scope in permission_items:
        if not isinstance(item, dict):
            raise TypedAuthorizedFactError("Chapter-safe permission entry is invalid.")
        record_id = str(item.get("record_id") or "")
        record_type = str(item.get("record_type") or "")
        control_id = str(item.get("selected_story_control_id") or "")
        facts = item.get("approved_facts")
        if (
            not record_id
            or record_type not in _RECORD_TYPES
            or record_id not in available_record_ids
            or not isinstance(facts, list)
            or not facts
            or len(facts) > 20
            or any(
                not isinstance(fact, str)
                or not fact.strip()
                or len(fact) > 400
                for fact in facts
            )
        ):
            raise TypedAuthorizedFactError(
                "Chapter-safe Canon facts are not authorized by current selections."
            )
        # Project-wide record permissions are inert unless the author selected
        # that record for this chapter. This lets a project describe durable
        # provider-safe facts for many entities without forcing every entity
        # into every chapter. Chapter-scoped permissions remain fail-closed.
        if permission_scope in {"global", "established_fact"} and record_id not in selected_ref_map:
            continue
        if (
            selected_ref_map.get(record_id) != record_type
            or (control_id and control_id not in active_control_ids)
        ):
            raise TypedAuthorizedFactError(
                "Chapter-safe Canon facts are not authorized by current selections."
            )
        entity_type = str(item.get("entity_type") or "").strip()
        if entity_type:
            if entity_type not in _ENTITY_TYPES:
                raise TypedAuthorizedFactError("Record permission entity type is invalid.")
            previous_type = record_entity_types.get(record_id)
            if previous_type and previous_type != entity_type:
                raise TypedAuthorizedFactError("Record permission entity type conflicts.")
            record_entity_types[record_id] = entity_type
        if record_id not in safe_by_id:
            safe_order.append(record_id)
            safe_by_id[record_id] = {
                "record_id": record_id,
                "record_type": record_type,
                "selected_story_control_id": control_id,
                "approved_facts": [],
            }
        elif control_id and safe_by_id[record_id]["selected_story_control_id"] not in {"", control_id}:
            raise TypedAuthorizedFactError("Chapter-safe permission control identity conflicts.")
        if control_id:
            safe_by_id[record_id]["selected_story_control_id"] = control_id
        for fact in facts:
            if fact not in safe_by_id[record_id]["approved_facts"]:
                safe_by_id[record_id]["approved_facts"].append(fact)
        # Only globally declared or current-chapter constraints are active.
        # A prior chapter's restrictions and reveal boundaries never migrate
        # merely because its positive facts became established knowledge.
        if permission_scope != "established_fact":
            add_constraints(item.get("provider_safe_constraints"))

    for item in chapter_constraints:
        if not isinstance(item, dict):
            raise TypedAuthorizedFactError("Provider-safe chapter constraint entry is invalid.")
        if (item.get("book_number"), item.get("chapter_number")) == (
            int(book_number), int(chapter_number)
        ):
            add_constraints(item.get("constraints"))

    chapter_safe_facts = [safe_by_id[record_id] for record_id in safe_order]

    typed_authorized_facts = resolve_chapter_contract(
        chapter_plan=chapter_plan,
        typed_chapter_contracts=typed_contracts,
        book_number=book_number,
        chapter_number=chapter_number,
        record_entity_types=record_entity_types,
    )
    return {
        "chapter_safe_canon_facts": chapter_safe_facts,
        "typed_authorized_facts": typed_authorized_facts,
        "provider_safe_constraints": provider_safe_constraints,
    }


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
