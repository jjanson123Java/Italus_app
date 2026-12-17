from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import re
from typing import Any


ASSERTION_SCHEMA_VERSION = "italus_semantic_assertion_v4"
ROUTING_SCHEMA_VERSION = "italus_semantic_entity_routing_v4"

_REQUIRED_KINDS = {"required_presence", "required_content", "ordered_presence"}
_PRONOUN_CONTINUATION = re.compile(
    r"^\s*(?:[\"'“‘]\s*)?(?:"
    r"(?:he|she|it|they|this|that|these|those)\b|"
    r"(?:the\s+)?[A-Za-z'’-]+(?:\s+[A-Za-z'’-]+){0,3}\s+(?:in\s+)?(?:his|her|its|their)\b"
    r")",
    re.IGNORECASE,
)
_ASSERTION_ANCHOR_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "being", "by",
    "do", "does", "fact", "formally", "has", "have", "he", "her", "his",
    "in", "is", "it", "its", "know", "knows", "not", "of", "or", "she",
    "state", "states", "that", "the", "their", "them", "they", "this",
    "to", "understand", "understands", "was", "were", "what", "when",
    "where", "which", "who", "why", "with",
}


def _canonical_sha256(value: Any) -> str:
    content = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _entity_id(entity: dict[str, Any]) -> str:
    return str(entity.get("entity_id") or entity.get("record_id") or "").strip()


def _entity_label(entity: dict[str, Any]) -> str:
    return str(entity.get("label") or "").strip()


def _closed_entities(rule: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        deepcopy(entity)
        for entity in (rule.get("grounding_contract") or {}).get("closed_entity_map") or []
        if isinstance(entity, dict) and (_entity_id(entity) or _entity_label(entity))
    ]


def _governed_entities(rule: dict[str, Any], clause: dict[str, Any]) -> list[dict[str, Any]]:
    entities = _closed_entities(rule)
    subject_labels = {
        str(value or "").strip().casefold()
        for value in clause.get("subject_labels") or []
        if str(value or "").strip()
    }
    relation_ids = {
        str(value.get("record_id") or value.get("entity_id") or "").strip().casefold()
        for value in clause.get("relation_entities") or []
        if isinstance(value, dict)
    }
    if subject_labels or relation_ids:
        selected = [
            entity for entity in entities
            if _entity_label(entity).casefold() in subject_labels
            or _entity_id(entity).casefold() in relation_ids
        ]
        if selected:
            return selected
    # Some older and migrated contracts preserve the entity name in the
    # immutable planner wording but omit subject_labels. Scope those rules by
    # exact canon entity labels before falling back to the whole closed map.
    # This is project data, not a genre vocabulary or synonym table.
    rule_text = " ".join(
        value for value in (
            str(clause.get("label") or "").strip(),
            str((clause.get("typed_assertion") or {}).get("proposition") or "").strip(),
            str(rule.get("instruction") or "").strip(),
        )
        if value
    )
    primary_mentions = [
        entity for entity in entities
        if _entity_label(entity)
        and re.search(
            r"(?<!\w)" + re.escape(_entity_label(entity)) + r"(?!\w)",
            rule_text,
            re.IGNORECASE,
        )
    ]
    if primary_mentions:
        return primary_mentions
    alias_mentions = [
        entity for entity in entities
        if any(
            str(alias or "").strip()
            and re.search(
                r"(?<!\w)" + re.escape(str(alias).strip()) + r"(?!\w)",
                rule_text,
                re.IGNORECASE,
            )
            for alias in entity.get("aliases") or []
        )
    ]
    if alias_mentions:
        return alias_mentions
    return entities


def compile_typed_assertion(rule: dict[str, Any], clause: dict[str, Any]) -> dict[str, Any]:
    kind = str(clause.get("kind") or "").strip()
    if kind == "forbidden_absence":
        polarity = "PROHIBITED"
    elif kind in _REQUIRED_KINDS:
        polarity = "REQUIRED"
    else:
        polarity = "REVIEW"
    governed = _governed_entities(rule, clause)
    rule_id = str(rule.get("rule_id") or "").strip()
    rule_type = str(rule.get("rule_type") or "").strip()
    clause_id = str(clause.get("clause_id") or "").strip()
    proposition = str(
        (clause.get("typed_assertion") or {}).get("proposition")
        or clause.get("label")
        or rule.get("instruction")
        or ""
    ).strip()
    source_proposition = proposition
    forbidden_categories: list[str] = []
    evidence_mode = "SEMANTIC_ACTION_OR_FACT"
    event_scope = ""
    anchor_terms: list[str] = []
    if polarity == "PROHIBITED":
        directive_matches = list(re.finditer(
            r"(?i)(?:^|(?<=[.!?])\s+)(?:do\s+not|never|no\b)",
            proposition,
        ))
        if directive_matches:
            proposition = proposition[directive_matches[-1].start():].strip()
        directive_proposition = proposition
        category_source = re.sub(r"^\s*(?:no|do\s+not|never)\s+", "", proposition, flags=re.IGNORECASE)
        category_source = re.sub(
            r"\b(?:must|may|should|can|could|will|would)\s+(?:not|never)\s+",
            "",
            category_source,
            flags=re.IGNORECASE,
        )
        category_source = category_source.rstrip(". ")
        if re.match(r"^\s*no\b", proposition, re.IGNORECASE):
            forbidden_categories = [
                re.sub(r"^\s*(?:and|or)\s+", "", item, flags=re.IGNORECASE).strip()
                for item in re.split(r"\s*,\s*|\s+or\s+", category_source, flags=re.IGNORECASE)
                if item.strip()
            ]
        elif category_source:
            forbidden_categories = [category_source]
        # Categories describe actions or facts, not the entity name. Keeping
        # the governed subject inside a category makes a small model treat any
        # sentence mentioning that entity as a topical match. Entity identity
        # is carried separately by the closed entity map and routing plan.
        governed_terms = sorted(
            {
                str(value or "").strip()
                for entity in governed
                for value in (
                    _entity_label(entity),
                    *(entity.get("aliases") or []),
                    *(entity.get("authorized_presentations") or []),
                )
                if str(value or "").strip()
            },
            key=len,
            reverse=True,
        )
        normalized_categories: list[str] = []
        for category in forbidden_categories:
            normalized = str(category or "").strip()
            if rule_type == "FORBIDDEN_FUTURE_KNOWLEDGE":
                # The active validation contract already means any planner
                # exception (for example, a selected later-book reveal) did
                # not apply. Preserve the governed subject and remove only the
                # inactive exception so the independent entailment model sees
                # a grammatical, entity-bound future fact rather than a noun
                # fragment detached from its subject.
                normalized = re.split(
                    r"\s+unless\b",
                    normalized,
                    maxsplit=1,
                    flags=re.IGNORECASE,
                )[0].strip(" .")
            else:
                for term in governed_terms:
                    normalized = re.sub(
                        r"^\s*" + re.escape(term) + r"(?:'s)?\s+",
                        "",
                        normalized,
                        count=1,
                        flags=re.IGNORECASE,
                    )
            if normalized:
                normalized_categories.append(normalized)
        forbidden_categories = normalized_categories
        # "Bring <entity> onstage" is a structured scene-presence rule, not
        # a loose topical prohibition. Compile it to a positive, entity-bound
        # proposition so any project or genre receives the same semantics.
        # The author wording remains unchanged in source_proposition.
        governed_labels = [
            _entity_label(entity)
            for entity in governed
            if _entity_label(entity)
        ]
        onstage_labels = [
            label for label in governed_labels
            if re.search(
                r"\bbring\s+" + re.escape(label) + r"\s+onstage\b",
                source_proposition,
                re.IGNORECASE,
            )
        ]
        if onstage_labels:
            evidence_mode = "EXPLICIT_ENTITY_PRESENCE"
            structured_categories: list[str] = []
            information_match = re.search(
                r"\bor\s+add\s+new\s+information\s+about\s+(.+?)\.?\s*$",
                source_proposition,
                re.IGNORECASE,
            )
            for label in onstage_labels:
                structured_categories.append(
                    f"{label} is physically present in the current scene"
                )
                if information_match:
                    attributes = re.sub(
                        r"^\s*(?:his|her|its|their)\s+",
                        "",
                        information_match.group(1),
                        count=1,
                        flags=re.IGNORECASE,
                    )
                    for attribute in re.split(
                        r"\s*,\s*|\s+or\s+",
                        attributes,
                        flags=re.IGNORECASE,
                    ):
                        normalized_attribute = re.sub(
                            r"^\s*(?:and|or)\s+",
                            "",
                            attribute,
                            flags=re.IGNORECASE,
                        ).strip(" .")
                        if normalized_attribute:
                            structured_categories.append(
                                "This text adds new information about "
                                f"{label}'s {normalized_attribute}"
                            )
            forbidden_categories = list(dict.fromkeys(structured_categories))
        # Model-facing assertions describe the positive forbidden fact or
        # event. The negative planner directive remains immutable in
        # source_proposition. Asking whether prose entails "do not X" reverses
        # polarity and makes compliant static prose look like a violation.
        proposition = category_source
        if rule_type == "FORBIDDEN_FUTURE_KNOWLEDGE" and forbidden_categories:
            proposition = forbidden_categories[0]
        if re.search(
            r"\bpresent\b.+\bas\s+(?:a\s+)?new\s+"
            r"(?:discovery|revelation|realization|piece\s+of\s+knowledge)\b",
            category_source,
            re.IGNORECASE,
        ):
            # This is a narrative-framing restriction, not a prohibition on
            # using knowledge or performing an ordinary learned action.  The
            # positive assertion must therefore require both sides of the
            # contradiction: the prose frames something as newly learned and
            # also identifies it as information established beforehand.  The
            # structure is project- and genre-neutral; its subject matter
            # remains entirely in the planner-authored rule and manuscript.
            evidence_mode = "NEW_DISCOVERY_FRAMING"
            proposition = (
                "The narration explicitly frames information established before this chapter "
                "as newly discovered or newly learned in the current chapter."
            )
            forbidden_categories = [proposition]
        elif (
            re.search(r"\badvance\b.+\breveal\b", category_source, re.IGNORECASE)
            or re.search(
                r"\bintroduce\b.+\bprotected\s+disclosure\b",
                category_source,
                re.IGNORECASE,
            )
        ):
            # "New disclosure" is temporal. Information explicitly identified
            # in the exact prose as already established cannot, by that same
            # sentence, advance a scheduled reveal or introduce a different
            # protected fact. Preserve the model's semantic judgment for all
            # other subject matter; only the temporal contradiction is gated.
            evidence_mode = "NEW_PROTECTED_DISCLOSURE"
        if (
            re.search(r"\b(?:second|another|again|repeat(?:ed|s|ing)?)\b", category_source, re.I)
            or (
                re.search(r"\bnew\b", category_source, re.I)
                and re.search(r"\b(?:event|occurrence|action|movement|displacement)\b", category_source, re.I)
            )
        ):
            evidence_mode = "NEW_EVENT_OCCURRENCE"
            # Preserve the author-authored event identity that precedes the
            # negative directive.  Reducing a compound rule to only "create a
            # second event" makes any different action by the same entity look
            # like a repeat.  This scope is derived from every project's own
            # planner text; it is not a project vocabulary table.
            if directive_matches:
                event_scope = source_proposition[:directive_matches[-1].start()].strip(" .")
            if event_scope:
                proposition = (
                    "A new current event makes this scoped state cease to be true: "
                    + event_scope
                )
        if re.match(
            r"^\s*(?:do\s+not|never)\s+(?:state|say|call|identify|label|declare|show|depict|reveal|disclose)\b",
            directive_proposition,
            re.I,
        ):
            evidence_mode = "EXPLICIT_ASSERTION"
            entity_terms = {
                token.casefold()
                for entity in governed
                for value in [
                    _entity_label(entity),
                    *(entity.get("aliases") or []),
                    *(entity.get("authorized_presentations") or []),
                ]
                for token in re.findall(r"[A-Za-z][A-Za-z'-]+", str(value or ""))
            }
            anchor_terms = list(dict.fromkeys(
                token.casefold()
                for token in re.findall(r"[A-Za-z][A-Za-z'-]+", category_source)
                if token.casefold() not in _ASSERTION_ANCHOR_STOPWORDS
                and token.casefold() not in entity_terms
                and len(token) >= 4
            ))
        elif re.search(r"\bknows?\s+why\b", directive_proposition, re.I):
            evidence_mode = "SPECIFIC_KNOWLEDGE_CAUSE"
            entity_terms = {
                token.casefold()
                for entity in governed
                for value in [
                    _entity_label(entity),
                    *(entity.get("aliases") or []),
                    *(entity.get("authorized_presentations") or []),
                ]
                for token in re.findall(r"[A-Za-z][A-Za-z'-]+", str(value or ""))
            }
            causal_object = re.split(r"\bknows?\s+why\b", directive_proposition, maxsplit=1, flags=re.I)[-1]
            anchor_terms = list(dict.fromkeys(
                token.casefold()
                for token in re.findall(r"[A-Za-z][A-Za-z'-]+", causal_object)
                if token.casefold() not in _ASSERTION_ANCHOR_STOPWORDS
                and token.casefold() not in entity_terms
                and len(token) >= 4
            ))
    source = {
        "rule_id": rule_id,
        "rule_type": rule_type,
        "clause_id": clause_id,
        "clause_kind": kind,
        "polarity": polarity,
        "proposition": proposition,
        "source_proposition": source_proposition,
        "governed_entity_ids": [_entity_id(entity) for entity in governed if _entity_id(entity)],
    }
    return {
        "schema_version": ASSERTION_SCHEMA_VERSION,
        "assertion_id": f"{rule_id}:{clause_id}",
        "polarity": polarity,
        "proposition": proposition,
        "source_proposition": source_proposition,
        "governed_entity_ids": list(source["governed_entity_ids"]),
        "governed_entity_labels": [
            _entity_label(entity) for entity in governed if _entity_label(entity)
        ],
        "relation_entity_ids": (
            list(source["governed_entity_ids"])
            if clause.get("relation_grounding_required_for_fail") is True
            else []
        ),
        "forbidden_categories": forbidden_categories,
        "evidence_mode": evidence_mode,
        "event_scope": event_scope,
        "assertion_anchor_terms": anchor_terms,
        "source_rule_id": rule_id,
        "source_rule_type": rule_type,
        "source_clause_id": clause_id,
        "source_clause_kind": kind,
        "source_sha256": _canonical_sha256(source),
    }


def model_assertion_projection(assertion: dict[str, Any]) -> dict[str, Any]:
    """Return the positive, identity-bound assertion safe for model judgment.

    The immutable negative planner directive remains in the stored assertion,
    but exposing it beside the positive prohibited proposition encourages
    small models to reverse polarity (for example, treating "motionless" as a
    breach of "must not communicate").
    """
    return {
        key: deepcopy(assertion.get(key))
        for key in (
            "schema_version", "assertion_id", "proposition", "event_scope",
            "governed_entity_ids", "governed_entity_labels", "relation_entity_ids",
            "forbidden_categories", "evidence_mode",
        )
        if key in assertion
    }


def _term_rows(entities: list[dict[str, Any]]) -> list[dict[str, str]]:
    presentations: dict[str, set[str]] = {}
    for entity in entities:
        entity_id = _entity_id(entity)
        for value in entity.get("authorized_presentations") or []:
            term = str(value or "").strip()
            if term:
                presentations.setdefault(term.casefold(), set()).add(entity_id)
    rows: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for entity in entities:
        entity_id = _entity_id(entity)
        for kind, values in (
            ("label", [_entity_label(entity)]),
            ("alias", entity.get("aliases") or []),
            ("authorized_presentation", entity.get("authorized_presentations") or []),
        ):
            for value in values:
                term = str(value or "").strip()
                key = (entity_id.casefold(), term.casefold())
                if not entity_id or len(term) < 2 or key in seen:
                    continue
                seen.add(key)
                rows.append({
                    "entity_id": entity_id,
                    "term": term,
                    "kind": kind,
                    "ambiguous": kind == "authorized_presentation"
                    and len(presentations.get(term.casefold(), set())) > 1,
                })
    return sorted(rows, key=lambda row: len(row["term"]), reverse=True)


def _paragraph_index(text: str, offset: int) -> int:
    return sum(1 for match in re.finditer(r"\n[ \t]*\n", text) if match.start() < offset)


def _explicit_bindings(
    excerpt: str,
    terms: list[dict[str, str]],
    active_entity_ids: set[str],
) -> dict[str, str]:
    bound: dict[str, str] = {}
    for row in terms:
        if not re.search(r"(?<!\w)" + re.escape(row["term"]) + r"(?!\w)", excerpt, re.IGNORECASE):
            continue
        if row["ambiguous"] and row["entity_id"] not in active_entity_ids:
            continue
        current = bound.get(row["entity_id"])
        if current is None or len(row["term"]) > len(current):
            bound[row["entity_id"]] = row["term"]
    return bound


def build_routing_plan(
    rule: dict[str, Any],
    clause: dict[str, Any],
    catalog: list[dict[str, Any]],
    candidate_text: str,
) -> dict[str, Any]:
    assertion = compile_typed_assertion(rule, clause)
    all_entities = _closed_entities(rule)
    governed_entities = _governed_entities(rule, clause)
    governed_ids = {_entity_id(entity) for entity in governed_entities if _entity_id(entity)}
    document_scope_id = ""
    if not governed_ids:
        document_scope_id = "document_scope:manuscript"
        governed_ids = {document_scope_id}
        assertion["governed_entity_ids"] = [document_scope_id]
    relation_ids = set(assertion.get("relation_entity_ids") or [])
    all_terms = _term_rows(all_entities)
    routed: list[dict[str, Any]] = []
    active_entity_ids: set[str] = set()
    active_paragraph = -1
    for entry in catalog:
        excerpt = str(entry.get("excerpt") or "")
        paragraph = _paragraph_index(candidate_text, int(entry.get("start_offset") or 0))
        if paragraph != active_paragraph:
            active_entity_ids = set()
            active_paragraph = paragraph
        bindings = _explicit_bindings(excerpt, all_terms, active_entity_ids)
        governed_bindings = {key: value for key, value in bindings.items() if key in governed_ids}
        binding_kind = ""
        binding_terms: list[str] = []
        entity_ids: set[str] = set(governed_bindings)
        if document_scope_id:
            entity_ids = {document_scope_id}
            binding_kind = "document_scope"
            binding_terms = []
        elif governed_bindings:
            term_kinds = {
                row["kind"]
                for row in all_terms
                for term in governed_bindings.values()
                if row["entity_id"] in governed_bindings and row["term"].casefold() == term.casefold()
            }
            binding_kind = (
                "authorized_presentation" if "authorized_presentation" in term_kinds
                else "alias" if "alias" in term_kinds
                else "explicit_label"
            )
            binding_terms = list(governed_bindings.values())
        elif len(active_entity_ids & governed_ids) == 1 and _PRONOUN_CONTINUATION.search(excerpt):
            entity_ids = active_entity_ids & governed_ids
            binding_kind = "pronoun_continuation"
            binding_terms = [_PRONOUN_CONTINUATION.search(excerpt).group(0).strip()]
        if entity_ids and (not relation_ids or relation_ids.issubset(entity_ids)):
            routed.append({
                "evidence_id": str(entry.get("evidence_id") or ""),
                "source_id": str(entry.get("source_id") or ""),
                "excerpt": excerpt,
                "start_offset": int(entry.get("start_offset") or 0),
                "end_offset": int(entry.get("end_offset") or 0),
                "paragraph_index": paragraph,
                "governed_entity_ids": sorted(entity_ids),
                "binding_kind": binding_kind,
                "binding_terms": binding_terms,
            })
        explicit_ids = set(bindings)
        if explicit_ids:
            active_entity_ids = explicit_ids
    return {
        "schema_version": ROUTING_SCHEMA_VERSION,
        "assertion": assertion,
        "entries": routed,
        "coverage": {
            "catalog_sentences": len(catalog),
            "routed": len(routed),
            "truncated": False,
        },
    }


def attach_contrast_assertions(plans: list[dict[str, Any]]) -> None:
    """Attach assertion choices that govern at least one shared entity scope.

    The model must select among immutable assertion IDs instead of relying on
    a Python synonym dictionary. Every plan is mutated in place before its
    semantic audit is executed.
    """
    assertions = [
        deepcopy(plan.get("assertion") or {})
        for plan in plans
        if str((plan.get("assertion") or {}).get("assertion_id") or "")
    ]
    for plan in plans:
        current = plan.get("assertion") or {}
        governed = set(current.get("governed_entity_ids") or [])
        contrasts = [
            model_assertion_projection(assertion)
            for assertion in assertions
            # Contrast only assertions with the same complete governed-entity
            # scope. A relation governing Italus plus Farovald is not a sibling
            # alternative to a rule governing Italus alone; allowing a partial
            # overlap lets unrelated relational categories veto a correctly
            # bound one-entity predicate.
            if governed == set(assertion.get("governed_entity_ids") or [])
        ]
        plan["contrast_assertions"] = contrasts or [model_assertion_projection(current)]


def chunk_routing_plan(plan: dict[str, Any], *, batch_size: int) -> list[dict[str, Any]]:
    size = max(1, int(batch_size))
    entries = list(plan.get("entries") or [])
    total = (len(entries) + size - 1) // size
    return [
        {
            "schema_version": str(plan.get("schema_version") or ROUTING_SCHEMA_VERSION),
            "assertion": deepcopy(plan.get("assertion") or {}),
            "contrast_assertions": deepcopy(plan.get("contrast_assertions") or []),
            "batch_index": index // size + 1,
            "batch_total": total,
            "entries": deepcopy(entries[index:index + size]),
        }
        for index in range(0, len(entries), size)
    ]


def _predicate_is_negated(excerpt: str, predicate: str) -> bool:
    predicate_at = excerpt.find(predicate)
    if predicate_at < 0:
        return False
    scope = excerpt[max(0, predicate_at - 64):predicate_at + len(predicate)]
    return bool(re.search(
        r"\b(?:did\s+not|does\s+not|had\s+not|has\s+not|was\s+not|were\s+not|"
        r"not|never|no|without|neither)\b",
        scope,
        re.IGNORECASE,
    ))


def _is_prior_or_static_event_reference(excerpt: str, predicate: str) -> bool:
    """Return true when prose cannot establish a new repeat event.

    This is deliberately project-neutral. Repeat-event prohibitions require a
    current narrated event; a prior-event reference or an expressly stable
    state cannot satisfy that temporal predicate even if a model says it does.
    """
    source = f"{excerpt} {predicate}".casefold()
    explicit_repeat = bool(re.search(
        r"\b(?:again|another|second|new(?:ly)?|further|once\s+more|a\s+second\s+time)\b",
        source,
    ))
    if explicit_repeat:
        return False
    prior_reference = bool(re.search(
        r"\b(?:had\s+(?:already\s+)?\w+ed|earlier|previously|before\s+this|"
        r"the\s+first\s+time|what\s+had\s+happened|since\s+the\s+\w+)\b",
        source,
    ))
    static_state = bool(re.search(
        r"\b(?:remain(?:ed|s|ing)?\s+(?:still|stable|unchanged|rooted)|"
        r"stood\s+where\b|had\s+always\s+stood|motionless|unmoving|"
        r"exactly\s+what\s+(?:it|he|she|they)\s+had\s+always\s+been|"
        r"(?:standing|stands?|stood)\s+rooted|"
        r"did\s+not\s+move|had\s+not\s+moved|no\s+(?:new\s+)?movement)\b",
        source,
    ))
    return prior_reference or static_state


def _anchor_term_present(term: str, excerpt: str) -> bool:
    folded = excerpt.casefold()
    token = str(term or "").casefold().strip()
    if not token:
        return False
    stems = {token}
    if token.endswith("ed") and len(token) > 4:
        stems.add(token[:-2])
        stems.add(token[:-1])
    if token.endswith("ing") and len(token) > 5:
        stems.add(token[:-3])
    return any(re.search(r"(?<!\w)" + re.escape(stem) + r"\w*(?!\w)", folded) for stem in stems)


def _explicit_assertion_is_deterministic(assertion: dict[str, Any], excerpt: str) -> bool:
    anchors = list(dict.fromkeys(
        str(value or "").casefold().strip()
        for value in assertion.get("assertion_anchor_terms") or []
        if str(value or "").strip()
    ))
    matched = [term for term in anchors if _anchor_term_present(term, excerpt)]
    return len(matched) >= min(2, len(anchors)) if anchors else False


def _specific_causal_assertion_is_deterministic(assertion: dict[str, Any], excerpt: str) -> bool:
    proposition = str(assertion.get("proposition") or "")
    match = re.fullmatch(r"\s*(.+?)\s+(?:knows|know)\s+why\s+(.+?)\.?\s*", proposition, re.I)
    if not match:
        return False
    subject = match.group(1).strip()
    fact = match.group(2).strip()
    if not re.search(r"(?<!\w)" + re.escape(subject) + r"(?!\w)", excerpt, re.I):
        return False
    causal = re.search(
        r"\b(?:know|knows|knew|known|understand|understands|understood)\b[^.!?]{0,64}\bwhy\b",
        excerpt,
        re.I,
    )
    if not causal or re.search(
        r"\b(?:not|never|didn['’]t|doesn['’]t|cannot|can['’]t|couldn['’]t)\b",
        excerpt[:causal.end()],
        re.I,
    ):
        return False
    anchors = [
        str(value or "").casefold().strip()
        for value in assertion.get("assertion_anchor_terms") or []
        if str(value or "").strip()
    ]
    matched = [term for term in anchors if _anchor_term_present(term, excerpt)]
    return bool(anchors) and len(matched) >= min(2, len(set(anchors)))


def _has_prior_established_cue(excerpt: str) -> bool:
    return bool(re.search(
        r"\b(?:already|previously|earlier|beforehand|before\s+this|"
        r"in\s+(?:an?\s+)?(?:earlier|previous|prior)\s+chapter|"
        r"had\s+(?:long\s+)?known|was\s+not\s+new|inherited|"
        r"established\s+(?:before|earlier|previously))\b",
        str(excerpt or ""),
        re.IGNORECASE,
    ))


def _new_discovery_framing_state(excerpt: str) -> str:
    """Classify whether exact prose contains both halves of a replay claim.

    A hard failure needs explicit new-learning narration *and* an exact cue
    that the information was already established.  A character merely using
    a skill, remembering something, or performing ordinary action is neither
    half of that contradiction.  These are narrative operators, not a table
    of project vocabulary or genre synonyms.
    """
    text = str(excerpt or "")
    discovery = bool(re.search(
        r"\b(?:discover(?:ed|s|ing)?|learn(?:ed|t|s|ing)?|"
        r"realiz(?:e|ed|es|ing)|understand(?:s|ing|stood)?|"
        r"finds?\s+out|found\s+out)\b",
        text,
        re.IGNORECASE,
    ))
    novelty = bool(re.search(
        r"\b(?:only\s+now|now|newly|for\s+the\s+first\s+time|"
        r"first\s+learned|first\s+discovered|at\s+last|finally)\b",
        text,
        re.IGNORECASE,
    ))
    if not (discovery and novelty):
        return "ABSENT"
    established_before = _has_prior_established_cue(text)
    return "CONFIRMED" if established_before else "AMBIGUOUS"


def reconcile_audit_matrix(
    plan: dict[str, Any],
    audit_rows: list[dict[str, Any]],
    confirmation_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Apply Italus's evidence-first two-stage semantic decision matrix."""
    entries = {
        str(entry.get("evidence_id") or ""): entry
        for entry in plan.get("entries") or []
        if str(entry.get("evidence_id") or "")
    }
    assertion = plan.get("assertion") or {}
    assertion_id = str(assertion.get("assertion_id") or "")
    allowed_assertion_ids = {
        str(item.get("assertion_id") or "")
        for item in plan.get("contrast_assertions") or [assertion]
        if str(item.get("assertion_id") or "")
    }
    allowed_assertion_ids.add(assertion_id)
    audits: dict[str, dict[str, Any]] = {}
    invalid_codes: list[str] = []
    for row in audit_rows:
        evidence_id = str(row.get("evidence_id") or "")
        entry = entries.get(evidence_id)
        classification = str(row.get("classification") or "").upper()
        entity_id = str(row.get("entity_id") or "")
        row_assertion_id = str(row.get("assertion_id") or "")
        if not assertion_id or row_assertion_id not in {*allowed_assertion_ids, "NONE"}:
            invalid_codes.append("audit_assertion_id_outside_contrast_set")
            continue
        if evidence_id in audits:
            invalid_codes.append("duplicate_audit_evidence_id")
            continue
        if entry is None:
            invalid_codes.append("audit_evidence_id_outside_routing_plan")
            continue
        if classification not in {"COMPLIANT", "VIOLATION", "REVIEW"}:
            invalid_codes.append("invalid_audit_classification")
            continue
        if entity_id not in set(entry.get("governed_entity_ids") or []):
            invalid_codes.append("audit_entity_id_not_routed")
            continue
        predicate = str(row.get("predicate_text") or "").strip()
        if (
            (classification == "VIOLATION" and not predicate)
            or (predicate and predicate not in str(entry.get("excerpt") or ""))
        ):
            invalid_codes.append("audit_predicate_not_exact_saved_text")
            continue
        audits[evidence_id] = {**deepcopy(row), "classification": classification}

    completed = len(audits)
    coverage = {"required": len(entries), "completed": completed}
    missing = sorted(set(entries) - set(audits))
    if invalid_codes or missing:
        return {
            "status": "NOT_EVALUATED",
            "rationale": "The local semantic audit did not return complete, valid evidence coverage.",
            "evidence_ids": [],
            "evidence_excerpts": [],
            "reason_codes": list(dict.fromkeys(invalid_codes + (["incomplete_entity_audit_coverage"] if missing else []))),
            "coverage": coverage,
        }

    confirmations: dict[str, dict[str, Any]] = {}
    for row in confirmation_rows:
        evidence_id = str(row.get("evidence_id") or "")
        classification = str(row.get("classification") or "").upper()
        entity_id = str(row.get("entity_id") or "")
        if not assertion_id or str(row.get("assertion_id") or "") != assertion_id:
            invalid_codes.append("confirmation_assertion_id_not_routed")
            continue
        matched_assertion_id = str(row.get("matched_assertion_id") or "")
        if matched_assertion_id not in {*allowed_assertion_ids, "NONE"}:
            invalid_codes.append("confirmation_matched_assertion_id_outside_contrast_set")
            continue
        if not isinstance(row.get("positive_fact_present"), bool) or not isinstance(
            row.get("contradicts_or_negates"), bool
        ):
            invalid_codes.append("confirmation_positive_polarity_missing")
            continue
        if evidence_id in confirmations:
            invalid_codes.append("duplicate_confirmation_evidence_id")
            continue
        if evidence_id not in entries:
            invalid_codes.append("confirmation_evidence_id_outside_routing_plan")
            continue
        if classification not in {"ENTAILS", "DOES_NOT_ENTAIL", "REVIEW"}:
            invalid_codes.append("invalid_confirmation_classification")
            continue
        if entity_id not in set(entries[evidence_id].get("governed_entity_ids") or []):
            invalid_codes.append("confirmation_entity_id_not_routed")
            continue
        confirmations[evidence_id] = {**deepcopy(row), "classification": classification}
    if invalid_codes:
        return {
            "status": "NOT_EVALUATED",
            "rationale": "The local semantic confirmation returned invalid evidence identity.",
            "evidence_ids": [],
            "evidence_excerpts": [],
            "reason_codes": list(dict.fromkeys(invalid_codes)),
            "coverage": coverage,
        }

    failures: list[str] = []
    review_ids: list[str] = []
    reason_codes: list[str] = []
    priority_only = str(plan.get("new_violation_scope") or "") == "priority_evidence_only"
    priority_evidence_ids = {
        str(value) for value in plan.get("priority_evidence_ids") or [] if str(value)
    }
    evidence_mode = str(assertion.get("evidence_mode") or "SEMANTIC_ACTION_OR_FACT")
    anchor_terms = [
        str(value).casefold()
        for value in assertion.get("assertion_anchor_terms") or []
        if str(value).strip()
    ]
    for evidence_id, audit in audits.items():
        if str(audit.get("assertion_id") or "") != assertion_id:
            reason_codes.append("sibling_or_no_assertion_match_overrode_model")
            continue
        if priority_only and evidence_id not in priority_evidence_ids:
            # The previous exact-content version passed this rule. Unchanged
            # passages remain context, not newly accusatory evidence. This
            # prevents local-model drift from overturning a signed baseline
            # after an unrelated author edit.
            reason_codes.append("unchanged_pass_baseline_evidence_not_promoted")
            continue
        classification = audit["classification"]
        excerpt_folded = str(entries[evidence_id].get("excerpt") or "").casefold()
        anchored = (
            not anchor_terms
            or any(
                re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", excerpt_folded)
                for term in anchor_terms
            )
        )
        if classification == "REVIEW":
            predicate = str(audit.get("predicate_text") or "")
            excerpt = str(entries[evidence_id].get("excerpt") or "")
            if predicate and _predicate_is_negated(excerpt, predicate):
                reason_codes.append("explicit_negation_overrode_model_review")
                continue
            if evidence_mode in {"EXPLICIT_ASSERTION", "SPECIFIC_KNOWLEDGE_CAUSE"} and not anchored:
                reason_codes.append("assertion_anchor_absent_overrode_model_review")
                continue
            if evidence_mode == "NEW_EVENT_OCCURRENCE" and _is_prior_or_static_event_reference(
                excerpt,
                predicate,
            ):
                reason_codes.append("prior_or_static_event_reference_overrode_model")
                continue
            if evidence_mode == "NEW_DISCOVERY_FRAMING":
                framing_state = _new_discovery_framing_state(excerpt)
                if framing_state == "ABSENT":
                    reason_codes.append("new_discovery_framing_absent_overrode_model")
                    continue
            if evidence_mode == "NEW_PROTECTED_DISCLOSURE" and _has_prior_established_cue(excerpt):
                reason_codes.append("previously_established_fact_is_not_new_disclosure")
                continue
            confirmation = confirmations.get(evidence_id)
            if confirmation is None:
                return {
                    "status": "NOT_EVALUATED",
                    "rationale": "A proposed review did not receive the required second semantic check.",
                    "evidence_ids": [],
                    "evidence_excerpts": [],
                    "reason_codes": ["missing_second_semantic_review_check"],
                    "coverage": coverage,
                }
            if (
                confirmation.get("positive_fact_present") is not True
                or confirmation.get("contradicts_or_negates") is True
            ):
                reason_codes.append("positive_assertion_not_affirmed")
                continue
            if (
                confirmation["classification"] != "DOES_NOT_ENTAIL"
                and str(confirmation.get("matched_assertion_id") or "") == assertion_id
            ):
                review_ids.append(evidence_id)
            elif str(confirmation.get("matched_assertion_id") or "") != assertion_id:
                reason_codes.append("sibling_assertion_match_overrode_model_review")
            continue
        if classification != "VIOLATION":
            continue
        predicate = str(audit.get("predicate_text") or "")
        if _predicate_is_negated(str(entries[evidence_id].get("excerpt") or ""), predicate):
            reason_codes.append("explicit_negation_overrode_model")
            continue
        if evidence_mode in {"EXPLICIT_ASSERTION", "SPECIFIC_KNOWLEDGE_CAUSE"} and not anchored:
            reason_codes.append("explicit_assertion_anchor_absent_overrode_model")
            continue
        if evidence_mode == "NEW_EVENT_OCCURRENCE" and _is_prior_or_static_event_reference(
            str(entries[evidence_id].get("excerpt") or ""),
            predicate,
        ):
            reason_codes.append("prior_or_static_event_reference_overrode_model")
            continue
        if evidence_mode == "NEW_DISCOVERY_FRAMING":
            framing_state = _new_discovery_framing_state(
                str(entries[evidence_id].get("excerpt") or "")
            )
            if framing_state == "ABSENT":
                reason_codes.append("new_discovery_framing_absent_overrode_model")
                continue
        if evidence_mode == "NEW_PROTECTED_DISCLOSURE" and _has_prior_established_cue(
            str(entries[evidence_id].get("excerpt") or "")
        ):
            reason_codes.append("previously_established_fact_is_not_new_disclosure")
            continue
        confirmation = confirmations.get(evidence_id)
        if confirmation is None:
            return {
                "status": "NOT_EVALUATED",
                "rationale": "A proposed violation did not receive the required second semantic confirmation.",
                "evidence_ids": [],
                "evidence_excerpts": [],
                "reason_codes": ["missing_second_semantic_confirmation"],
                "coverage": coverage,
            }
        if (
            confirmation.get("positive_fact_present") is not True
            or confirmation.get("contradicts_or_negates") is True
        ):
            reason_codes.append("positive_assertion_not_affirmed")
            continue
        if str(confirmation.get("matched_assertion_id") or "") != assertion_id:
            reason_codes.append("sibling_assertion_match_overrode_model")
            continue
        excerpt = str(entries[evidence_id].get("excerpt") or "")
        deterministic_explicit = (
            evidence_mode == "EXPLICIT_ASSERTION"
            and _explicit_assertion_is_deterministic(assertion, excerpt)
        )
        deterministic_causal = (
            evidence_mode == "SPECIFIC_KNOWLEDGE_CAUSE"
            and _specific_causal_assertion_is_deterministic(assertion, excerpt)
        )
        if deterministic_explicit or deterministic_causal:
            failures.append(evidence_id)
            reason_codes.append("deterministic_typed_assertion_overrode_model")
            continue
        if evidence_mode in {"EXPLICIT_ASSERTION", "SPECIFIC_KNOWLEDGE_CAUSE"}:
            # Typed assertions have stronger structural requirements than a
            # broad semantic-family match.  Without the explicit anchors or
            # complete causal form, even an ENTAILS model response remains a
            # review candidate rather than a failure.
            review_ids.append(evidence_id)
            reason_codes.append("typed_assertion_structure_not_proven")
            continue
        if evidence_mode == "NEW_DISCOVERY_FRAMING":
            if framing_state == "CONFIRMED" and confirmation["classification"] == "ENTAILS":
                failures.append(evidence_id)
                reason_codes.append("new_discovery_framing_confirmed")
            else:
                review_ids.append(evidence_id)
                reason_codes.append("new_discovery_prior_state_not_proven")
            continue
        if confirmation["classification"] == "ENTAILS":
            # Scope authority is the immutable assertion identity carried by
            # both semantic reads.  Vocabulary-family tables are deliberately
            # not consulted: exact evidence, exact predicate, routed entity,
            # polarity, temporal guards, and two assertion-bound readings are
            # the proof required for a hard failure.
            failures.append(evidence_id)
        else:
            review_ids.append(evidence_id)
    if failures:
        return {
            "status": "FAIL",
            "rationale": "Two independent assertion-specific semantic reads identified the prohibited claim in exact saved prose.",
            "evidence_ids": failures,
            "evidence_excerpts": [str(entries[evidence_id].get("excerpt") or "") for evidence_id in failures],
            "reason_codes": list(dict.fromkeys([
                "two_stage_semantic_entailment_confirmed", *reason_codes,
            ])),
            "coverage": coverage,
        }
    if review_ids:
        return {
            "status": "REVIEW",
            "rationale": "The local semantic readers disagreed or requested author review; Italus did not record a failure.",
            "evidence_ids": list(dict.fromkeys(review_ids)),
            "evidence_excerpts": [str(entries[evidence_id].get("excerpt") or "") for evidence_id in dict.fromkeys(review_ids)],
            "reason_codes": ["semantic_readers_disagreed"],
            "coverage": coverage,
        }
    return {
        "status": "PASS",
        "rationale": "Complete routed evidence coverage found no confirmed prohibited assertion.",
        "evidence_ids": [],
        "evidence_excerpts": [],
        "reason_codes": list(dict.fromkeys(reason_codes)),
        "coverage": coverage,
    }
