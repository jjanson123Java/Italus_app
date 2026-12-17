from __future__ import annotations

import hashlib
import re
from typing import Any


_SENTENCE_RE = re.compile(
    r"\S.*?(?:(?:[!?]|(?<!\.)\.(?!\.))[\"”’]*(?=\s|$)|$)",
    flags=re.DOTALL,
)


def _fold(value: Any) -> str:
    return " ".join(str(value or "").casefold().split())


def _entity_id(entity: dict[str, Any]) -> str:
    return str(entity.get("entity_id") or entity.get("id") or "").strip()


def _entity_terms(entity: dict[str, Any]) -> list[str]:
    values = [
        entity.get("label"),
        entity.get("name"),
        *(entity.get("aliases") or []),
        *(entity.get("authorized_presentations") or []),
    ]
    return list(dict.fromkeys(
        str(value).strip()
        for value in values
        if str(value or "").strip()
    ))


def build_sentence_catalog(text: str) -> list[dict[str, Any]]:
    """Catalog every exact sentence with stable offsets and local context."""
    rows: list[dict[str, Any]] = []
    for index, match in enumerate(_SENTENCE_RE.finditer(str(text or "")), start=1):
        sentence = match.group(0).strip()
        if not sentence:
            continue
        leading = len(match.group(0)) - len(match.group(0).lstrip())
        start = match.start() + leading
        end = start + len(sentence)
        rows.append({
            "evidence_id": f"E{index}",
            "text": sentence,
            "start_offset": start,
            "end_offset": end,
        })
    for index, row in enumerate(rows):
        row["previous_sentence"] = rows[index - 1]["text"] if index else ""
        row["next_sentence"] = rows[index + 1]["text"] if index + 1 < len(rows) else ""
    return rows


def compile_atomic_assertions(rule: dict[str, Any]) -> list[dict[str, Any]]:
    """Project stored grounding clauses into genre-neutral atomic assertions."""
    grounding = rule.get("grounding_contract") or {}
    entities = list(grounding.get("closed_entity_map") or [])
    entities_by_id = {
        _entity_id(entity): entity
        for entity in entities
        if _entity_id(entity)
    }
    assertions: list[dict[str, Any]] = []
    for index, clause in enumerate(grounding.get("clauses") or [], start=1):
        clause_id = str(clause.get("clause_id") or f"clause_{index}")
        subject_ids = [
            str(value).strip()
            for value in clause.get("subject_entity_ids") or []
            if str(value or "").strip()
        ]
        if not subject_ids:
            labels = {_fold(value) for value in clause.get("subject_labels") or []}
            for entity_id, entity in entities_by_id.items():
                if labels.intersection({_fold(term) for term in _entity_terms(entity)}):
                    subject_ids.append(entity_id)
        proposition = str(
            (clause.get("typed_assertion") or {}).get("proposition")
            or clause.get("label")
            or rule.get("instruction")
            or ""
        ).strip()
        assertion_id = f"{rule.get('rule_id')}:{clause_id}"
        assertions.append({
            "assertion_id": assertion_id,
            "rule_id": str(rule.get("rule_id") or ""),
            "rule_type": str(rule.get("rule_type") or ""),
            "source_rule": str(rule.get("instruction") or ""),
            "clause_id": clause_id,
            "kind": str(clause.get("kind") or "qualitative_policy"),
            "proposition": proposition,
            "subject_entity_ids": list(dict.fromkeys(subject_ids)),
            "subject_entities": [
                {
                    "entity_id": entity_id,
                    "label": str(entities_by_id[entity_id].get("label") or ""),
                    "terms": _entity_terms(entities_by_id[entity_id]),
                }
                for entity_id in subject_ids
                if entity_id in entities_by_id
            ],
            "contract_sha256": hashlib.sha256(
                f"{rule.get('rule_id')}|{clause_id}|{proposition}".encode("utf-8")
            ).hexdigest(),
        })
    return assertions


def _explicit_subject_present(assertion: dict[str, Any], evidence_text: str) -> bool:
    folded = _fold(evidence_text)
    for entity in assertion.get("subject_entities") or []:
        for term in entity.get("terms") or []:
            candidate = _fold(term)
            if candidate and re.search(rf"(?<!\w){re.escape(candidate)}(?!\w)", folded):
                return True
    return False


def _result_is_subject_bound(
    assertion: dict[str, Any],
    evidence: dict[str, Any],
    result: dict[str, Any],
) -> bool:
    requested = str(result.get("requested_entity_id") or "")
    identified = str(result.get("identified_entity_id") or "")
    governed = set(assertion.get("subject_entity_ids") or [])
    if requested not in governed or identified != requested:
        return False
    binding = str(result.get("binding") or "").upper()
    if binding in {"EXACT_NAME", "ALIAS"}:
        return _explicit_subject_present(assertion, str(evidence.get("text") or ""))
    if binding == "CONTEXTUAL_PRONOUN":
        context = " ".join([
            str(evidence.get("previous_sentence") or ""),
            str(evidence.get("text") or ""),
        ])
        return _explicit_subject_present(assertion, context)
    return False


def reconcile_atomic_assertion(
    assertion: dict[str, Any],
    catalog: list[dict[str, Any]],
    model_response: dict[str, Any],
    *,
    coverage_complete: bool,
) -> dict[str, Any]:
    """Accept only exact, assertion-bound and subject-bound semantic results."""
    by_id = {str(row.get("evidence_id") or ""): row for row in catalog}
    affirmed: list[str] = []
    reviews: list[str] = []
    reason_codes: list[str] = []
    for result in model_response.get("results") or []:
        if str(result.get("assertion_id") or "") != assertion.get("assertion_id"):
            reason_codes.append("assertion_identity_rejected")
            continue
        evidence_id = str(result.get("evidence_id") or "")
        evidence = by_id.get(evidence_id)
        if not evidence:
            reason_codes.append("unknown_evidence_rejected")
            continue
        supporting = str(result.get("supporting_text") or "").strip()
        if supporting and supporting not in str(evidence.get("text") or ""):
            reason_codes.append("non_exact_support_rejected")
            continue
        binding = str(result.get("binding") or "").upper()
        if binding in {"AMBIGUOUS_PRONOUN", "UNRESOLVED"}:
            reviews.append(evidence_id)
            continue
        if not _result_is_subject_bound(assertion, evidence, result):
            reason_codes.append("subject_binding_rejected")
            continue
        relation = str(result.get("relation") or "").upper()
        if relation != "AFFIRMS":
            continue
        polarity = str(result.get("polarity") or "AFFIRMATIVE").upper()
        mode = str(result.get("mode") or "LITERAL").upper()
        if polarity in {"NEGATED", "NEGATIVE", "DENIED"}:
            reason_codes.append("negated_assertion_not_a_violation")
            continue
        if polarity != "AFFIRMATIVE" or mode not in {"LITERAL", "DIRECT"}:
            reviews.append(evidence_id)
            continue
        affirmed.append(evidence_id)

    affirmed = list(dict.fromkeys(affirmed))
    reviews = list(dict.fromkeys(reviews))
    forbidden = str(assertion.get("kind") or "").casefold() in {
        "forbidden_absence", "prohibited", "forbidden_future_absence"
    }
    if affirmed:
        return {
            "status": "FAIL" if forbidden else "PASS",
            "evidence_ids": affirmed,
            "reason_codes": reason_codes,
            "reconciliation_source": "subject_bound_assertion",
        }
    if reviews:
        return {
            "status": "REVIEW",
            "evidence_ids": reviews,
            "reason_codes": reason_codes or ["ambiguous_subject_binding"],
            "reconciliation_source": "subject_bound_assertion",
        }
    if not coverage_complete:
        return {
            "status": "NOT_EVALUATED",
            "evidence_ids": [],
            "reason_codes": reason_codes + ["incomplete_coverage"],
            "reconciliation_source": "subject_bound_assertion",
        }
    return {
        "status": "PASS" if forbidden else "REVIEW",
        "evidence_ids": [],
        "reason_codes": list(dict.fromkeys(reason_codes)),
        "reconciliation_source": "verified_absence" if forbidden else "subject_bound_assertion",
    }


def enforce_final_subject_binding(
    rule: dict[str, Any],
    verdict: dict[str, Any],
    catalog: list[dict[str, Any]],
    *,
    coverage_complete: bool,
) -> dict[str, Any]:
    """Prevent final cards from attributing exact prose to the wrong entity."""
    result = {
        **verdict,
        "evidence_ids": list(verdict.get("evidence_ids") or []),
        "evidence_excerpts": list(verdict.get("evidence_excerpts") or []),
        "clause_results": [dict(row) for row in verdict.get("clause_results") or []],
        "application_reconciliation": dict(verdict.get("application_reconciliation") or {}),
    }
    assertions = {
        str(assertion.get("clause_id") or ""): assertion
        for assertion in compile_atomic_assertions(rule)
    }
    by_id = {str(row.get("evidence_id") or ""): row for row in catalog}
    invalid_ids: set[str] = set()
    subject_assertions = [
        assertion for assertion in assertions.values()
        if assertion.get("subject_entity_ids")
    ]
    top_level_ids = [str(value) for value in result["evidence_ids"]]
    if not top_level_ids and result["evidence_excerpts"]:
        top_level_excerpts = {
            str(value) for value in result["evidence_excerpts"]
        }
        top_level_ids = [
            evidence_id for evidence_id, row in by_id.items()
            if str(row.get("text") or "") in top_level_excerpts
        ]
    if subject_assertions:
        invalid_ids.update(
            evidence_id
            for evidence_id in top_level_ids
            if evidence_id not in by_id
            or not any(
                _explicit_subject_present(
                    assertion,
                    str(by_id[evidence_id].get("text") or ""),
                )
                for assertion in subject_assertions
            )
        )
    for clause in result["clause_results"]:
        assertion = assertions.get(str(clause.get("clause_id") or ""))
        if not assertion or not assertion.get("subject_entity_ids"):
            continue
        clause_ids = [str(value) for value in clause.get("evidence_ids") or []]
        if not clause_ids and clause.get("evidence_excerpts"):
            excerpts = set(str(value) for value in clause.get("evidence_excerpts") or [])
            clause_ids = [
                evidence_id for evidence_id, row in by_id.items()
                if str(row.get("text") or "") in excerpts
            ]
        valid_ids = [
            evidence_id for evidence_id in clause_ids
            if evidence_id in by_id
            and _explicit_subject_present(assertion, str(by_id[evidence_id].get("text") or ""))
        ]
        invalid_ids.update(set(clause_ids) - set(valid_ids))
        if len(valid_ids) == len(clause_ids):
            continue
        clause["evidence_ids"] = valid_ids
        clause["evidence_excerpts"] = [str(by_id[value]["text"]) for value in valid_ids]
        if not valid_ids and str(clause.get("verdict") or "").upper() == "PASS":
            clause["rationale"] = (
                "Complete subject-bound coverage found no confirmed prohibited assertion."
                if coverage_complete
                else "No subject-bound evidence was established in the completed coverage."
            )

    if invalid_ids:
        result["evidence_ids"] = [
            value for value in result["evidence_ids"] if str(value) not in invalid_ids
        ]
        invalid_excerpts = {
            str(by_id[value].get("text") or "")
            for value in invalid_ids if value in by_id
        }
        result["evidence_excerpts"] = [
            value for value in result["evidence_excerpts"]
            if str(value) not in invalid_excerpts
        ]
        reconciliation = result["application_reconciliation"]
        reasons = list(reconciliation.get("reason_codes") or [])
        reasons.append("subject_binding_rejected")
        reconciliation["reason_codes"] = list(dict.fromkeys(reasons))
        reconciliation["subject_binding_verified"] = False
        if str(result.get("verdict") or "").upper() == "FAIL":
            result["verdict"] = "UNKNOWN"
            result["status"] = "REVIEW"
            result["author_resolution_eligible"] = True
            result["rationale"] = (
                "The cited passages do not bind the governed entity to the prohibited behavior. "
                "Review is required; Italus did not record a failure."
            )
        elif not result["evidence_ids"]:
            result["rationale"] = (
                "Complete subject-bound coverage found no confirmed prohibited assertion."
                if coverage_complete
                else "No subject-bound evidence was established in the completed coverage."
            )
    return result


def build_subject_binding_audit(
    rules: list[dict[str, Any]],
    proposed_verdicts: list[dict[str, Any]],
    final_verdicts: list[dict[str, Any]],
    candidate_text: str,
) -> dict[str, Any]:
    """Describe the v2 reconciliation without duplicating the manuscript."""
    rules_by_id = {
        str(rule.get("rule_id") or ""): rule
        for rule in rules
        if str(rule.get("rule_id") or "")
    }
    proposed_by_id = {
        str(verdict.get("rule_id") or ""): verdict
        for verdict in proposed_verdicts
        if str(verdict.get("rule_id") or "")
    }
    final_by_id = {
        str(verdict.get("rule_id") or ""): verdict
        for verdict in final_verdicts
        if str(verdict.get("rule_id") or "")
    }
    rows: list[dict[str, Any]] = []
    for rule_id in sorted(set(proposed_by_id) | set(final_by_id)):
        proposed = proposed_by_id.get(rule_id) or {}
        final = final_by_id.get(rule_id) or {}
        submitted = [str(value) for value in proposed.get("evidence_excerpts") or []]
        accepted = [str(value) for value in final.get("evidence_excerpts") or []]
        rows.append({
            "rule_id": rule_id,
            "assertions": [
                {
                    "assertion_id": assertion.get("assertion_id"),
                    "clause_id": assertion.get("clause_id"),
                    "kind": assertion.get("kind"),
                    "proposition": assertion.get("proposition"),
                    "subject_entity_ids": assertion.get("subject_entity_ids") or [],
                    "contract_sha256": assertion.get("contract_sha256"),
                }
                for assertion in compile_atomic_assertions(rules_by_id.get(rule_id) or {})
            ],
            "proposed_verdict": str(proposed.get("verdict") or ""),
            "final_verdict": str(final.get("verdict") or ""),
            "submitted_evidence_sha256": [
                hashlib.sha256(value.encode("utf-8")).hexdigest()
                for value in submitted
            ],
            "accepted_evidence_sha256": [
                hashlib.sha256(value.encode("utf-8")).hexdigest()
                for value in accepted
            ],
            "removed_evidence_sha256": [
                hashlib.sha256(value.encode("utf-8")).hexdigest()
                for value in submitted
                if value not in accepted
            ],
            "reason_codes": list(dict.fromkeys(
                (final.get("application_reconciliation") or {}).get("reason_codes") or []
            )),
        })
    catalog = build_sentence_catalog(candidate_text)
    return {
        "schema_version": "semantic_subject_binding_audit_v1",
        "candidate_sha256": hashlib.sha256(
            str(candidate_text or "").encode("utf-8")
        ).hexdigest(),
        "sentence_count": len(catalog),
        "sentence_catalog_sha256": hashlib.sha256(
            "\n".join(
                f"{row['evidence_id']}|{row['start_offset']}|{row['end_offset']}|{row['text']}"
                for row in catalog
            ).encode("utf-8")
        ).hexdigest(),
        "rules": rows,
    }
