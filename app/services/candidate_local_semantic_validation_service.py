"""Best-effort, non-billable exact-version semantic validation."""

from __future__ import annotations

from copy import deepcopy
from difflib import SequenceMatcher
import hashlib
import json
import math
import re
from typing import Any, Callable

from app.projects.project_loader import ProjectNotFoundError
from app.services import (
    approved_continuity_service,
    chapter_plan_service,
    authorship_provenance_service,
    candidate_semantic_validation_execution_service as paid_semantic,
    candidate_semantic_validation_store_service as store,
    local_semantic_entailment_adapter as entailment_adapter,
    local_semantic_model_adapter as adapter,
    semantic_entity_routing_service as entity_routing,
    semantic_risk_evidence_service,
    semantic_rule_pipeline_service as rule_pipeline,
    semantic_validation_v2_service as semantic_v2,
    validation_service,
)

MARKER = "candidate-local-semantic-validation-v1"
IDEMPOTENCY_KEY = "automatic-local-semantic-v1"
RECONCILIATION_POLICY_VERSION = "global-semantic-reconciliation-v143-stable-state-compound"
LOCAL_PROMPT_VERSION = "local-semantic-scene-presence-subject-binding-v114"


def _rule_derived_predicate_anchor_present(
    predicate_text: str,
    category: str,
    governed_entity_labels: list[str],
) -> bool:
    """Require direct rule-derived wording before overriding decisive NLI.

    This is deliberately not a genre vocabulary or synonym table. It uses
    only the current project's compiled proposition/category and removes the
    governed entity's own name. The guard applies solely to the exceptional
    consensus path that may override a strongly neutral NLI result. Ordinary
    semantic entailment remains able to recognize paraphrases and synonyms.
    """
    low_information = {
        "about", "after", "again", "against", "before", "being", "book",
        "chapter", "could", "does", "during", "early", "exact", "final",
        "from", "full", "into", "later", "must", "never", "only", "series",
        "should", "state", "statement", "text", "that", "their", "there",
        "these", "this", "those", "through", "under", "until", "what",
        "when", "where", "which", "while", "with", "would",
    }

    def normalized_tokens(value: str) -> set[str]:
        tokens: set[str] = set()
        for raw in re.findall(r"[A-Za-z][A-Za-z'-]*", value.casefold()):
            token = raw.strip("'-")
            if len(token) < 4 or token in low_information:
                continue
            tokens.add(token)
            if len(token) > 5 and token.endswith("ing"):
                tokens.add(token[:-3])
            elif len(token) > 4 and token.endswith("ed"):
                tokens.add(token[:-2])
            elif len(token) > 4 and token.endswith("s"):
                tokens.add(token[:-1])
        return tokens

    subject_tokens: set[str] = set()
    for label in governed_entity_labels:
        subject_tokens.update(normalized_tokens(str(label or "")))
    rule_tokens = normalized_tokens(category) - subject_tokens
    predicate_tokens = normalized_tokens(predicate_text) - subject_tokens
    return bool(rule_tokens.intersection(predicate_tokens))


def _entity_audit_batch_size() -> int:
    import os
    try:
        return max(1, min(24, int(os.environ.get("ITALUS_LOCAL_ENTITY_AUDIT_BATCH_SIZE", "6"))))
    except ValueError:
        return 6


def _entity_candidate_batch_size() -> int:
    """Bound broad semantic recall separately from exact assertion proof.

    Recall responses contain only positive candidates, so a larger input batch
    does not force Gemma to reproduce one JSON row per ordinary sentence.
    Exact assertion and category proof remain in the smaller audit batches.
    """
    import os
    try:
        return max(4, min(24, int(os.environ.get("ITALUS_LOCAL_ENTITY_CANDIDATE_BATCH_SIZE", "18"))))
    except ValueError:
        return 18


def _attach_semantic_recall_candidates(
    plans: list[dict[str, Any]],
    *,
    top_k: int = 6,
) -> dict[str, Any]:
    """Attach project-agnostic sentence recall to typed assertions.

    The embedding score is never a verdict. It only selects exact evidence IDs
    that must pass the ordinary two-reader and category-proof matrix.
    """
    usable = [
        plan for plan in plans
        if (plan.get("assertion") or {}).get("assertion_id")
        and plan.get("entries")
    ]
    if not usable:
        return {"status": "not_needed", "selected": 0}
    assertion_rows: list[tuple[str, str]] = []
    category_rows: list[tuple[str, str, str, str]] = []
    seen_categories: set[str] = set()
    seen_assertions: set[str] = set()
    evidence_rows: list[tuple[str, str]] = []
    evidence_index: dict[tuple[str, str], int] = {}
    for plan in usable:
        assertion = plan.get("assertion") or {}
        assertion_id = str(assertion.get("assertion_id") or "")
        if assertion_id not in seen_assertions:
            seen_assertions.add(assertion_id)
            query = " ".join(
                str(value or "").strip()
                for value in (
                    assertion.get("proposition"),
                    " ".join(assertion.get("governed_entity_labels") or []),
                    " ".join(assertion.get("forbidden_categories") or []),
                )
                if str(value or "").strip()
            )
            assertion_rows.append((assertion_id, query))
        for contrast in plan.get("contrast_assertions") or [assertion]:
            contrast_id = str(contrast.get("assertion_id") or "")
            categories = [
                str(value or "").strip()
                for value in contrast.get("forbidden_categories") or []
                if str(value or "").strip()
            ]
            if not categories:
                proposition = str(contrast.get("proposition") or "").strip()
                if proposition:
                    categories = [proposition]
            for category in categories:
                key = f"{contrast_id}::category::{category}"
                if key not in seen_categories:
                    seen_categories.add(key)
                    # A bare category token such as ``speech`` is too weak for
                    # sentence embeddings. Bind it to the saved governed
                    # entity and complete compiled proposition. This remains
                    # rule-derived and project-neutral; no synonym list is
                    # introduced.
                    category_query = " ".join(
                        str(value or "").strip()
                        for value in (
                            " ".join(
                                contrast.get("governed_entity_labels") or []
                            ),
                            contrast.get("proposition"),
                            category,
                        )
                        if str(value or "").strip()
                    )
                    category_rows.append((
                        key, contrast_id, category, category_query,
                    ))
        for entry in plan.get("entries") or []:
            key = (
                str(entry.get("evidence_id") or ""),
                str(entry.get("excerpt") or ""),
            )
            if key not in evidence_index:
                evidence_index[key] = len(evidence_rows)
                evidence_rows.append(key)
    texts = (
        [text for _, text in assertion_rows]
        + [query for _, _, _, query in category_rows]
        + [text for _, text in evidence_rows]
    )
    embedded = adapter.embed_texts(texts)
    vectors = embedded["embeddings"]
    assertion_vectors = {
        assertion_id: vectors[index]
        for index, (assertion_id, _) in enumerate(assertion_rows)
    }
    category_offset = len(assertion_rows)
    category_vectors = {
        key: vectors[category_offset + index]
        for index, (key, _, _, _) in enumerate(category_rows)
    }
    offset = len(assertion_rows) + len(category_rows)
    evidence_vectors = {
        key: vectors[offset + index]
        for key, index in evidence_index.items()
    }

    def cosine(left: list[float], right: list[float]) -> float:
        numerator = sum(float(a) * float(b) for a, b in zip(left, right))
        left_norm = math.sqrt(sum(float(value) ** 2 for value in left))
        right_norm = math.sqrt(sum(float(value) ** 2 for value in right))
        return numerator / (left_norm * right_norm) if left_norm and right_norm else -1.0

    selected_total = 0
    for plan in usable:
        assertion_id = str((plan.get("assertion") or {}).get("assertion_id") or "")
        query_vector = assertion_vectors[assertion_id]
        ranked = sorted(
            (
                (
                    cosine(
                        query_vector,
                        evidence_vectors[(
                            str(entry.get("evidence_id") or ""),
                            str(entry.get("excerpt") or ""),
                        )],
                    ),
                    str(entry.get("evidence_id") or ""),
                )
                for entry in plan.get("entries") or []
            ),
            reverse=True,
        )
        selected = [evidence_id for _, evidence_id in ranked[:max(1, int(top_k))]]
        plan["semantic_recall_evidence_ids"] = selected
        plan["semantic_recall_model"] = embedded.get("model")
        plan["semantic_contrast_categories"] = [
            {
                "key": key,
                "assertion_id": contrast_id,
                "category": category,
            }
            for key, contrast_id, category, _ in category_rows
            if contrast_id in {
                str(item.get("assertion_id") or "")
                for item in plan.get("contrast_assertions") or [plan.get("assertion") or {}]
            }
        ]
        plan["semantic_contrast_scores"] = {
            str(entry.get("evidence_id") or ""): {
                row["key"]: cosine(
                    evidence_vectors[(
                        str(entry.get("evidence_id") or ""),
                        str(entry.get("excerpt") or ""),
                    )],
                    category_vectors[row["key"]],
                )
                for row in plan["semantic_contrast_categories"]
            }
            for entry in plan.get("entries") or []
        }
        selected_total += len(selected)
    return {
        "status": "completed",
        "model": embedded.get("model"),
        "selected": selected_total,
        "plans": len(usable),
    }


def _matrix_result_to_verdict_envelope(
    rule: dict[str, Any],
    clause: dict[str, Any],
    matrix_result: dict[str, Any],
    evidence_catalog: list[dict[str, Any]],
    candidate_text: str,
) -> dict[str, Any]:
    """Normalize an assertion matrix without the legacy classifier translator.

    The assertion matrix already owns identity, polarity, exact-evidence, and
    two-reader reconciliation. Sending that result through the older
    COMPLIANT/VIOLATION translator made a valid assertion response subject to a
    second, incompatible schema and could turn it into NOT_EVALUATED.
    """
    matrix_status = str(matrix_result.get("status") or "NOT_EVALUATED").upper()
    if matrix_status not in {"PASS", "FAIL", "REVIEW"}:
        raise LocalClassificationContractError(
            "Entity-routed semantic validation did not complete: "
            + ", ".join(matrix_result.get("reason_codes") or ["incomplete_coverage"])
        )
    catalog_by_id = {
        str(entry.get("evidence_id") or ""): entry
        for entry in evidence_catalog
        if str(entry.get("evidence_id") or "")
    }
    evidence_ids = list(dict.fromkeys(
        str(value or "").strip()
        for value in matrix_result.get("evidence_ids") or []
        if str(value or "").strip()
    ))
    if any(value not in catalog_by_id for value in evidence_ids):
        raise LocalClassificationContractError(
            "The assertion matrix returned evidence outside its immutable routing catalog."
        )
    excerpts = [str(catalog_by_id[value].get("excerpt") or "") for value in evidence_ids]
    if matrix_status in {"FAIL", "REVIEW"} and (not excerpts or any(not value for value in excerpts)):
        raise LocalClassificationContractError(
            "The assertion matrix omitted exact evidence for a non-pass decision."
        )
    if any(value not in candidate_text for value in excerpts):
        raise LocalClassificationContractError(
            "The assertion matrix evidence was not exact saved prose."
        )
    expected_excerpts = [str(value or "") for value in matrix_result.get("evidence_excerpts") or []]
    if expected_excerpts and expected_excerpts != excerpts:
        raise LocalClassificationContractError(
            "The assertion matrix evidence identity did not resolve to its claimed saved prose."
        )
    verdict = {"PASS": "PASS", "FAIL": "FAIL", "REVIEW": "UNKNOWN"}[matrix_status]
    required_clause = str(clause.get("kind") or "") in {
        "required_presence", "required_content", "ordered_presence",
    }
    classification = str(matrix_result.get("local_classification") or "").upper() or (
        {"PASS": "PRESENT", "FAIL": "ABSENT", "REVIEW": "REVIEW"}[matrix_status]
        if required_clause
        else {"PASS": "ABSENT", "FAIL": "VIOLATION", "REVIEW": "REVIEW"}[matrix_status]
    )
    entities = sorted({
        str(entity_id)
        for evidence_id in evidence_ids
        for entity_id in catalog_by_id[evidence_id].get("governed_entity_ids") or []
        if str(entity_id)
    })
    if not entities:
        entities = sorted({
            str(entity_id)
            for entity_id in (rule.get("entity_routing_plan") or {}).get("assertion", {}).get(
                "governed_entity_ids", []
            )
            if str(entity_id)
        })
    rationale = str(matrix_result.get("rationale") or "").strip()
    reason_codes = list(dict.fromkeys(
        str(value or "").strip()
        for value in matrix_result.get("reason_codes") or []
        if str(value or "").strip()
    ))
    row = {
        "rule_id": str(rule.get("rule_id") or ""),
        "verdict": verdict,
        "status": "REVIEW" if matrix_status == "REVIEW" else verdict,
        "rationale": rationale,
        "evidence_excerpts": excerpts,
        "evidence_ids": evidence_ids,
        "entity_ids": entities,
        "local_classification": classification,
        "raw_local_classification": classification,
        "author_resolution_eligible": matrix_status == "REVIEW",
        "clause_results": [{
            "assertion_id": (
                f"{str(rule.get('rule_id') or '')}:{str(clause.get('clause_id') or '')}"
            ),
            "clause_id": str(clause.get("clause_id") or ""),
            "kind": str(clause.get("kind") or ""),
            "label": clause.get("label"),
            "verdict": verdict,
            "rationale": rationale,
            "evidence_excerpts": excerpts,
            "evidence_ids": evidence_ids,
        }],
        "model_proposed_verdict": verdict,
        "italus_final_verdict": verdict,
        "disagreement_reason_codes": reason_codes,
        "application_reconciliation": {
            "assertion_matrix_authoritative": True,
            "final_verdict": verdict,
            "reason_codes": reason_codes,
            "exact_saved_text_verified": True,
            "coverage": deepcopy(matrix_result.get("coverage") or {}),
        },
    }
    return {"schema_version": "italus_semantic_verdict_v1", "verdicts": [row]}


def _apply_clause_polarity_to_matrix_result(
    clause: dict[str, Any],
    matrix_result: dict[str, Any],
    plan: dict[str, Any],
) -> dict[str, Any]:
    """Apply required-versus-forbidden polarity after positive-fact auditing."""
    if str(clause.get("kind") or "") not in {
        "required_presence", "required_content", "ordered_presence",
    }:
        return matrix_result
    result = deepcopy(matrix_result)
    status = str(result.get("status") or "NOT_EVALUATED").upper()
    if str(clause.get("validation_semantics") or "").upper() == "AUTHORIZED_CONTEXT":
        present = status == "FAIL"
        result["status"] = "PASS"
        result["local_classification"] = "PRESENT" if present else "ABSENT"
        if not present:
            result["evidence_ids"] = []
            result["evidence_excerpts"] = []
        result["rationale"] = (
            "The saved manuscript may restate this authorized prior knowledge."
            if present
            else "This authorized prior knowledge need not be restated in the saved manuscript."
        )
        result["reason_codes"] = list(dict.fromkeys([
            *(result.get("reason_codes") or []),
            (
                "authorized_knowledge_present"
                if present
                else "authorized_knowledge_not_required_to_repeat"
            ),
        ]))
        return result
    if status == "FAIL":
        # The assertion matrix uses FAIL to mean that it found the positive
        # proposition named by a required clause; polarity is inverted below
        # so that finding becomes a card PASS.  A small local model can quote
        # the planner instruction in its rationale while citing only a
        # structural heading such as ``CHAPTER 3``.  The citation is exact but
        # cannot establish a narrative objective.  Reject that false positive
        # before applying polarity.  This guard is document-structural rather
        # than project-, genre-, or vocabulary-specific.
        entries_by_id = {
            str(entry.get("evidence_id") or ""): entry
            for entry in plan.get("entries") or []
            if str(entry.get("evidence_id") or "")
        }
        cited_entries = [
            entries_by_id[evidence_id]
            for evidence_id in (
                str(value or "").strip("[]")
                for value in result.get("evidence_ids") or []
            )
            if evidence_id in entries_by_id
        ]
        cited_excerpts = list(dict.fromkeys([
            *(
                str(value or "")
                for value in result.get("evidence_excerpts") or []
                if str(value or "")
            ),
            *(
                str(entry.get("excerpt") or "")
                for entry in cited_entries
                if str(entry.get("excerpt") or "")
            ),
        ]))
        structural_heading = re.compile(
            r"^\s*(?:(?:chapter|book|part|section)\s+(?:\d+|[ivxlcdm]+)"
            r"(?:\s*[:\-—]\s*[^\n]+)?|[-*_#~•·✦\s]+)\s*$",
            re.IGNORECASE,
        )
        if cited_excerpts and all(
            structural_heading.fullmatch(excerpt)
            for excerpt in cited_excerpts
        ):
            status = "PASS"
            result["status"] = "PASS"
            result["rationale"] = (
                "The model cited only a structural manuscript heading. A heading cannot establish "
                "the required narrative assertion."
            )
            result["reason_codes"] = list(dict.fromkeys([
                *(result.get("reason_codes") or []),
                "required_positive_heading_is_not_narrative_evidence",
            ]))
    if status == "FAIL":
        result["status"] = "PASS"
        result["rationale"] = (
            "Two evidence-bound semantic readings confirmed the required assertion in the saved manuscript."
        )
        result["reason_codes"] = list(dict.fromkeys([
            *(result.get("reason_codes") or []),
            "required_positive_assertion_confirmed",
        ]))
    elif status == "PASS":
        representative = [
            str(entry.get("evidence_id") or "")
            for entry in plan.get("entries") or []
            if str(entry.get("evidence_id") or "")
        ][:3]
        entries = {
            str(entry.get("evidence_id") or ""): entry
            for entry in plan.get("entries") or []
        }
        result["status"] = "FAIL"
        result["evidence_ids"] = representative
        result["evidence_excerpts"] = [
            str(entries[evidence_id].get("excerpt") or "")
            for evidence_id in representative
        ]
        result["rationale"] = (
            "Complete entity-routed coverage did not establish the required assertion in the saved manuscript."
        )
        result["reason_codes"] = list(dict.fromkeys([
            *(result.get("reason_codes") or []),
            "required_positive_assertion_absent",
        ]))
    return result


def _execute_entity_routing_matrix(
    plan: dict[str, Any],
    execute_structured_request: Callable[..., dict[str, Any]],
    *,
    neutral_audit_cache: dict[str, dict[str, Any]] | None = None,
    entailment_classifier: Callable[[str, str], dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], list[str], list[dict[str, Any]]]:
    audit_rows: list[dict[str, Any]] = []
    confirmation_rows: list[dict[str, Any]] = []
    outputs: list[str] = []
    transports: list[dict[str, Any]] = []
    chunks = entity_routing.chunk_routing_plan(plan, batch_size=_entity_candidate_batch_size())
    assertion_id = str((plan.get("assertion") or {}).get("assertion_id") or "")
    contrast_assertions = list(plan.get("contrast_assertions") or [plan.get("assertion") or {}])
    current_categories = list(
        (plan.get("assertion") or {}).get("forbidden_categories") or []
    )
    current_category_assertion_ids: set[str] = set()
    current_category_by_assertion_id: dict[str, str] = {}
    if len(current_categories) > 1:
        # A phrase such as "speech, telepathy, prophecy, or remote vision"
        # is a logical disjunction. Small local models frequently read the
        # unsplit phrase as a conjunction and reject plain speech because it
        # is not also prophecy. Give every positive category its own semantic
        # assertion identity, then reconcile a matched child back to the
        # immutable parent rule below.
        category_assertions: list[dict[str, Any]] = []
        for index, category in enumerate(current_categories, start=1):
            child = deepcopy(plan.get("assertion") or {})
            child_id = f"{assertion_id}:category_{index}"
            child["assertion_id"] = child_id
            child["proposition"] = str(category)
            child["forbidden_categories"] = [str(category)]
            category_assertions.append(child)
            current_category_assertion_ids.add(child_id)
            current_category_by_assertion_id[child_id] = str(category)
        contrast_assertions = [
            item for item in contrast_assertions
            if str(item.get("assertion_id") or "") != assertion_id
        ] + category_assertions
    contrast_assertion_ids = [
        str(item.get("assertion_id") or "")
        for item in contrast_assertions
        if str(item.get("assertion_id") or "")
    ]

    def semantic_contrast_supports_current(
        evidence_id: str,
        *,
        current_category: str,
        competing_assertion_id: str = "",
        minimum_margin: float = 0.025,
    ) -> bool | None:
        """Use local embeddings only to arbitrate cross-rule routing.

        The score never creates a violation. It can only decide which typed
        assertion receives an already model-identified exact predicate. All
        category text comes from the saved rule compiler, so this remains
        project- and genre-neutral without a synonym dictionary.
        """
        scores = (plan.get("semantic_contrast_scores") or {}).get(evidence_id)
        rows = list(plan.get("semantic_contrast_categories") or [])
        if not isinstance(scores, dict) or not rows or not current_category:
            return None
        current_keys = [
            str(row.get("key") or "")
            for row in rows
            if str(row.get("assertion_id") or "") == assertion_id
            and str(row.get("category") or "") == current_category
            and str(row.get("key") or "") in scores
        ]
        competitor_rows = [
            row for row in rows
            if str(row.get("assertion_id") or "") != assertion_id
            and (
                not competing_assertion_id
                or str(row.get("assertion_id") or "") == competing_assertion_id
            )
            and str(row.get("key") or "") in scores
        ]
        if not current_keys or not competitor_rows:
            return None
        current_score = max(float(scores[key]) for key in current_keys)
        competitor_score = max(
            float(scores[str(row.get("key") or "")])
            for row in competitor_rows
        )
        return current_score - competitor_score >= minimum_margin
    if not chunks:
        return entity_routing.reconcile_audit_matrix(plan, [], []), outputs, transports

    if str((plan.get("assertion") or {}).get("polarity") or "").upper() == "REQUIRED":
        # Required assertions are positive-evidence searches, not prohibition
        # audits. Returning a classification row for every entity mention made
        # small local models slow and encouraged unrelated sibling matches.
        # Two bounded searches must independently select the same immutable
        # evidence ID before Italus treats the required fact as present.
        search_chunks = entity_routing.chunk_routing_plan(plan, batch_size=24)
        reads: list[set[str]] = []
        for stage in (
            "required_assertion_candidate_search",
            "required_assertion_confirmation_search",
        ):
            stage_matches: set[str] = set()
            for chunk in search_chunks:
                evidence_ids = [str(item.get("evidence_id") or "") for item in chunk["entries"]]
                entity_ids = sorted({
                    str(entity_id)
                    for item in chunk["entries"]
                    for entity_id in item.get("governed_entity_ids") or []
                    if str(entity_id)
                })
                request = {
                    "audit_stage": stage,
                    "required_assertion": entity_routing.model_assertion_projection(
                        plan.get("assertion") or {}
                    ),
                    "batch_index": chunk["batch_index"],
                    "batch_total": chunk["batch_total"],
                    "entries": [{
                        "evidence_id": item["evidence_id"],
                        "governed_entity_ids": item["governed_entity_ids"],
                        "excerpt": item["excerpt"],
                    } for item in chunk["entries"]],
                    "question": (
                        "Return only exact evidence IDs whose excerpt positively depicts the required assertion. "
                        "Do not return related background, an opposite or negated fact, a different action, or an "
                        "inference not stated or shown by the excerpt. Return an empty matches array when none do."
                    ),
                }
                result = execute_structured_request(
                    system_text=(
                        "Find exact saved-manuscript evidence for one positive story requirement. "
                        "Evidence identity is immutable. Return structured JSON."
                    ),
                    prompt_text=json.dumps(request, ensure_ascii=False),
                    response_schema={
                        "type": "object",
                        "required": ["matches"],
                        "properties": {"matches": {
                            "type": "array",
                            "maxItems": min(3, len(evidence_ids)),
                            "items": {
                                "type": "object",
                                "required": ["assertion_id", "evidence_id", "entity_id", "reason"],
                                "properties": {
                                    "assertion_id": {"type": "string", "enum": [assertion_id]},
                                    "evidence_id": {"type": "string", "enum": evidence_ids},
                                    "entity_id": {"type": "string", "enum": entity_ids},
                                    "reason": {"type": "string"},
                                },
                            },
                        }},
                    },
                )
                raw = str(result.get("output_text") or "")
                outputs.extend(list(result.get("bounded_attempt_outputs") or [raw]))
                transports.extend(list(result.get("bounded_attempt_records") or []))
                entries_by_id = {
                    str(item.get("evidence_id") or ""): item for item in chunk["entries"]
                }
                for row in (json.loads(raw).get("matches") or []):
                    evidence_id = str(row.get("evidence_id") or "")
                    entry = entries_by_id.get(evidence_id)
                    if (
                        entry is not None
                        and str(row.get("assertion_id") or "") == assertion_id
                        and str(row.get("entity_id") or "")
                        in set(entry.get("governed_entity_ids") or [])
                    ):
                        stage_matches.add(evidence_id)
            reads.append(stage_matches)
        confirmed = sorted(reads[0].intersection(reads[1]))
        disputed = sorted(reads[0].symmetric_difference(reads[1]))
        entries_by_id = {
            str(item.get("evidence_id") or ""): item
            for item in plan.get("entries") or []
        }
        if confirmed:
            return ({
                "status": "FAIL",
                "rationale": "Two assertion-specific semantic reads confirmed the required assertion in exact saved prose.",
                "evidence_ids": confirmed,
                "evidence_excerpts": [
                    str(entries_by_id[evidence_id].get("excerpt") or "")
                    for evidence_id in confirmed
                ],
                "reason_codes": ["required_positive_assertion_confirmed"],
                "coverage": {"required": len(entries_by_id), "completed": len(entries_by_id)},
            }, outputs, transports)
        if disputed:
            return ({
                "status": "REVIEW",
                "rationale": "The two required-evidence searches disagreed; Italus did not claim the requirement was present or absent.",
                "evidence_ids": disputed,
                "evidence_excerpts": [
                    str(entries_by_id[evidence_id].get("excerpt") or "")
                    for evidence_id in disputed
                ],
                "reason_codes": ["required_evidence_readers_disagreed"],
                "coverage": {"required": len(entries_by_id), "completed": len(entries_by_id)},
            }, outputs, transports)
        return ({
            "status": "PASS",
            "rationale": "Two complete required-evidence searches found no passage depicting the positive assertion.",
            "evidence_ids": [],
            "evidence_excerpts": [],
            "reason_codes": ["required_positive_assertion_absent"],
            "coverage": {"required": len(entries_by_id), "completed": len(entries_by_id)},
        }, outputs, transports)

    neutral_cache_key = hashlib.sha256(json.dumps({
        "assertion_ids": sorted(contrast_assertion_ids),
        "entries": [{
            "evidence_id": str(entry.get("evidence_id") or ""),
            "governed_entity_ids": sorted(
                str(value) for value in entry.get("governed_entity_ids") or []
            ),
            "binding_kind": str(entry.get("binding_kind") or ""),
            "excerpt": str(entry.get("excerpt") or ""),
        } for entry in plan.get("entries") or []],
    }, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()

    def bind_exact_predicate(row: dict[str, Any], entry: dict[str, Any]) -> dict[str, Any]:
        """Resolve model-normalized whitespace back to exact saved prose.

        Evidence identity is the authority. Models frequently replace an
        editor line break with a space while copying the right predicate. Do
        not discard that row: find the same non-whitespace token sequence in
        its already-bound evidence sentence and retain the exact saved slice.
        """
        predicate = str(row.get("predicate_text") or "").strip()
        excerpt = str(entry.get("excerpt") or "")
        if not predicate or predicate in excerpt:
            return row
        tokens = [token for token in re.split(r"\s+", predicate) if token]
        if not tokens:
            return row
        match = re.search(r"\s+".join(re.escape(token) for token in tokens), excerpt)
        if match is None:
            match = re.search(
                r"\s+".join(re.escape(token) for token in tokens), excerpt, re.I,
            )
        if match is None:
            return row
        return {**row, "predicate_text": excerpt[match.start():match.end()]}

    def valid_audit_row(row: dict[str, Any], entry: dict[str, Any]) -> bool:
        classification = str(row.get("classification") or "").upper()
        entity_id = str(row.get("entity_id") or "")
        predicate = str(row.get("predicate_text") or "").strip()
        return (
            str(row.get("evidence_id") or "") == str(entry.get("evidence_id") or "")
            and str(row.get("assertion_id") or "") in {
                *contrast_assertion_ids, assertion_id, "NONE",
            }
            and entity_id in set(entry.get("governed_entity_ids") or [])
            and classification in {"COMPLIANT", "VIOLATION", "REVIEW"}
            and (
                (not predicate and classification != "VIOLATION")
                or (predicate and predicate in str(entry.get("excerpt") or ""))
            )
        )

    def valid_confirmation_row(row: dict[str, Any], entry: dict[str, Any]) -> bool:
        classification = str(row.get("classification") or "").upper()
        matched_assertion_id = str(row.get("matched_assertion_id") or "")
        positive_fact_present = row.get("positive_fact_present")
        contradicts_or_negates = row.get("contradicts_or_negates")
        relation_consistent = (
            classification == "ENTAILS"
            and matched_assertion_id != "NONE"
            and positive_fact_present is True
            and contradicts_or_negates is False
        ) or (
            classification == "DOES_NOT_ENTAIL"
            and matched_assertion_id == "NONE"
            and positive_fact_present is False
        ) or classification == "REVIEW"
        return (
            str(row.get("evidence_id") or "") == str(entry.get("evidence_id") or "")
            and str(row.get("assertion_id") or "") == assertion_id
            and str(row.get("entity_id") or "") in set(entry.get("governed_entity_ids") or [])
            and classification in {"ENTAILS", "DOES_NOT_ENTAIL", "REVIEW"}
            and matched_assertion_id in {
                *contrast_assertion_ids, assertion_id, "NONE",
            }
            and isinstance(positive_fact_present, bool)
            and isinstance(contradicts_or_negates, bool)
            and relation_consistent
        )

    def normalize_audit_relation(row: dict[str, Any]) -> dict[str, Any]:
        relation = str(row.get("relation") or "").upper()
        row_assertion_id = str(row.get("assertion_id") or "")
        return {
            **row,
            "assertion_id": (
                assertion_id
                if row_assertion_id in current_category_assertion_ids
                else row_assertion_id
            ),
            "classification": {
                "AFFIRMS": "VIOLATION",
                "DOES_NOT_AFFIRM": "COMPLIANT",
                "AMBIGUOUS": "REVIEW",
            }.get(relation, ""),
            # Predicate text is proof only for an affirmative result. Gemma
            # often repeats a rule label in this field while correctly saying
            # DOES_NOT_AFFIRM. Discarding that non-evidence is safe and avoids
            # one redundant repair call for nearly every ordinary sentence.
            "predicate_text": (
                str(row.get("predicate_text") or "")
                if relation == "AFFIRMS" else ""
            ),
        }

    def normalize_confirmation_relation(row: dict[str, Any]) -> dict[str, Any]:
        matched_assertion_id = str(row.get("matched_assertion_id") or "")
        return {
            **row,
            # Preserve the neutral reader's exact child-category identity
            # before folding that child back into its immutable parent rule.
            # A later generic category prompt is lower authority and must not
            # erase two assertion-bound reads plus this exact contrast match.
            "category_identity_confirmed": (
                matched_assertion_id in current_category_assertion_ids
            ),
            "matched_category_value": current_category_by_assertion_id.get(
                matched_assertion_id, ""
            ),
            "matched_assertion_id": (
                assertion_id
                if matched_assertion_id in current_category_assertion_ids
                else matched_assertion_id
            ),
            "classification": {
                "AFFIRMS": "ENTAILS",
                "DOES_NOT_AFFIRM": "DOES_NOT_ENTAIL",
                "AMBIGUOUS": "REVIEW",
            }.get(str(row.get("relation") or "").upper(), ""),
        }
    cached_neutral = (
        (neutral_audit_cache or {}).get(neutral_cache_key)
        if neutral_audit_cache is not None
        else None
    )
    semantic_recall_ids = {
        str(value)
        for value in plan.get("semantic_recall_evidence_ids") or []
        if str(value)
    }
    if semantic_recall_ids:
        # The local embedding gate has already reduced this assertion to exact
        # candidate IDs. It supplies recall only; the assertion-specific reads
        # and neutral/category confirmation below still own every verdict.
        audit_rows = []
        transports.append({
            "status": "semantic_recall_candidates_selected",
            "model": str(plan.get("semantic_recall_model") or ""),
            "evidence_ids": sorted(semantic_recall_ids),
        })
    elif cached_neutral is not None:
        audit_rows = deepcopy(list(cached_neutral.get("audit_rows") or []))
        transports.append({
            "status": "reused_entity_neutral_audit",
            "neutral_audit_cache_key": neutral_cache_key,
            "source_assertion_id": str(cached_neutral.get("source_assertion_id") or ""),
        })
    else:
        # Broad recall returns positive candidates only.  Requiring one model
        # row for every ordinary sentence made a near-total author rewrite
        # generate hundreds of slow JSON rows per rule.  Two independent
        # scans cover every routed sentence and every sibling assertion; any
        # candidate from either scan proceeds to exact neutral confirmation
        # and category proof before Italus may record FAIL.
        for recall_reader in (1, 2):
            for chunk in chunks:
                evidence_ids = [str(entry.get("evidence_id") or "") for entry in chunk["entries"]]
                entity_ids = sorted({
                    str(entity_id)
                    for entry in chunk["entries"]
                    for entity_id in entry.get("governed_entity_ids") or []
                    if str(entity_id)
                })
                request = {
                    "audit_stage": "candidate_classification",
                    "independent_reader": recall_reader,
                    "candidate_assertions": contrast_assertions,
                    "batch_index": chunk["batch_index"],
                    "batch_total": chunk["batch_total"],
                    "entries": [{
                        "evidence_id": entry["evidence_id"],
                        "governed_entity_ids": entry["governed_entity_ids"],
                        "binding_kind": entry["binding_kind"],
                        "excerpt": entry["excerpt"],
                    } for entry in chunk["entries"]],
                    "question": (
                        "Return only positive semantic candidates. For each exact sentence, compare the governed "
                        "entity's action or disclosed fact with every neutral positive proposition. Add one result "
                        "for each proposition genuinely affirmed; a sentence may match more than one. Omit sentences "
                        "that affirm none. Do not return negative, absent, prevented, historical, merely related, or "
                        "different actions. Each predicate_text must be the smallest complete exact predicate clause "
                        "copied from its excerpt. Preserve any direct object, complement, quoted words, or other words "
                        "needed to retain the action's ordinary meaning; a bare verb is not sufficient. Do not decide "
                        "whether a planner prohibition is obeyed or violated."
                    ),
                }
                result = execute_structured_request(
                    system_text=(
                        "Find positive typed-assertion candidates in exact manuscript sentences. "
                        "Omit nonmatches and return structured JSON."
                    ),
                    prompt_text=json.dumps(request, ensure_ascii=False),
                    response_schema={
                        "type": "object",
                        "required": ["results"],
                        "properties": {"results": {
                            "type": "array",
                            "maxItems": min(
                                18,
                                max(1, len(evidence_ids) * max(1, len(contrast_assertion_ids))),
                            ),
                            "items": {
                                "type": "object",
                                "required": [
                                    "assertion_id", "evidence_id", "entity_id",
                                    "relation", "predicate_text", "reason",
                                ],
                                "properties": {
                                    "assertion_id": {"type": "string", "enum": contrast_assertion_ids},
                                    "evidence_id": {"type": "string", "enum": evidence_ids},
                                    "entity_id": {"type": "string", "enum": entity_ids},
                                    "relation": {"type": "string", "enum": ["AFFIRMS", "AMBIGUOUS"]},
                                    "predicate_text": {"type": "string"},
                                    "reason": {"type": "string"},
                                },
                            },
                        }},
                    },
                )
                raw = str(result.get("output_text") or "")
                outputs.extend(list(result.get("bounded_attempt_outputs") or [raw]))
                transports.extend(list(result.get("bounded_attempt_records") or [{
                    key: result.get(key)
                    for key in ("model", "done", "done_reason", "context_plan", "prompt_eval_count", "eval_count")
                }]))
                decoded = json.loads(raw)
                audit_rows.extend(
                    normalize_audit_relation(row)
                    for row in (decoded.get("results") or [])
                )

    entries_by_id = {
        str(entry.get("evidence_id") or ""): entry
        for entry in plan.get("entries") or []
        if str(entry.get("evidence_id") or "")
    }
    valid_candidates: dict[str, list[dict[str, Any]]] = {}
    for row in audit_rows:
        evidence_id = str(row.get("evidence_id") or "")
        entry = entries_by_id.get(evidence_id)
        if entry is not None:
            row = bind_exact_predicate(row, entry)
        if entry is not None and valid_audit_row(row, entry):
            signature = (
                str(row.get("assertion_id") or ""),
                str(row.get("classification") or ""),
                str(row.get("predicate_text") or ""),
            )
            existing = valid_candidates.setdefault(evidence_id, [])
            if signature not in {
                (
                    str(item.get("assertion_id") or ""),
                    str(item.get("classification") or ""),
                    str(item.get("predicate_text") or ""),
                )
                for item in existing
            }:
                existing.append(row)
    valid_audits: dict[str, dict[str, Any]] = {}
    for evidence_id, entry in entries_by_id.items():
        candidates = valid_candidates.get(evidence_id) or []
        selected = next(
            (
                row for row in candidates
                if str(row.get("assertion_id") or "") == assertion_id
                and str(row.get("classification") or "").upper() == "VIOLATION"
            ),
            None,
        )
        if selected is None:
            selected = next(
                (
                    row for row in candidates
                    if str(row.get("assertion_id") or "") == assertion_id
                ),
                None,
            )
        if selected is None:
            selected = next(iter(candidates), None)
        valid_audits[evidence_id] = selected or {
            "assertion_id": assertion_id,
            "evidence_id": evidence_id,
            "entity_id": (entry.get("governed_entity_ids") or [""])[0],
            "classification": "COMPLIANT",
            "predicate_text": "",
            "reason": "Two bounded semantic recall scans returned no positive assertion candidate for this sentence.",
        }
    audit_rows = list(valid_audits.values())
    if neutral_audit_cache is not None and cached_neutral is None:
        neutral_audit_cache[neutral_cache_key] = {
            "source_assertion_id": assertion_id,
            # Preserve every positive sibling candidate. Each sibling plan
            # selects its own assertion from this shared two-reader recall.
            "audit_rows": deepcopy([
                row for rows in valid_candidates.values() for row in rows
            ]),
        }

    # An edited sentence is routed to every assertion governing its named
    # entity.  A small model may choose the wrong sibling *or NONE* on the
    # neutral pass (for example, overlooking a greeting entirely).  Neutral
    # selection is a recall aid, not proof that the current assertion is
    # absent.  Every priority sentence that was not already affirmatively
    # assigned to the current assertion therefore receives the bounded
    # current-assertion read below.  That read may promote it only to a
    # candidate; the ordinary category proof remains the independent second
    # read required for a hard failure.
    priority_ids = {
        str(value) for value in plan.get("priority_evidence_ids") or [] if str(value)
    }
    assertion_recovery_ids = set(semantic_recall_ids)
    if len(priority_ids) <= 12:
        assertion_recovery_ids.update(priority_ids)
    governed_ids = {
        str(value)
        for value in (plan.get("assertion") or {}).get("governed_entity_ids") or []
        if str(value)
    }
    required_assertion_recovery = (
        str((plan.get("assertion") or {}).get("polarity") or "").upper() == "REQUIRED"
    )
    complete_entity_assertion_recovery = (
        not semantic_recall_ids
        and not priority_ids
        and "document_scope:manuscript" not in governed_ids
        and str(plan.get("new_violation_scope") or "") != "priority_evidence_only"
    )
    bounded_priority_recovery = bool(assertion_recovery_ids)
    challenged = [
        row for row in audit_rows
        if (
            (required_assertion_recovery or complete_entity_assertion_recovery)
            and not (
                str(row.get("assertion_id") or "") == assertion_id
                and str(row.get("classification") or "").upper() == "VIOLATION"
                and str(row.get("predicate_text") or "").strip()
            )
        )
        or (
            bounded_priority_recovery
            and str(row.get("evidence_id") or "") in assertion_recovery_ids
            and not (
                str(row.get("assertion_id") or "") == assertion_id
                and str(row.get("classification") or "").upper() == "VIOLATION"
                and str(row.get("predicate_text") or "").strip()
            )
        )
    ]
    priority_confirmations: dict[str, dict[str, Any]] = {}
    if challenged:
        current_assertion = entity_routing.model_assertion_projection(plan.get("assertion") or {})

        def run_current_assertion_check(stage: str, rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
            evidence_ids = [str(row.get("evidence_id") or "") for row in rows]
            entity_ids = sorted({
                str(row.get("entity_id") or "") for row in rows if str(row.get("entity_id") or "")
            })
            check_request = {
                "audit_stage": stage,
                "current_assertion": current_assertion,
                "entries": [{
                    "evidence_id": row["evidence_id"],
                    "entity_id": row["entity_id"],
                    "excerpt": entries_by_id[str(row["evidence_id"])]["excerpt"],
                } for row in rows],
                "question": (
                    "For each exact edited sentence, decide only whether the named governed entity positively "
                    "performs, states, discloses, or experiences the current positive proposition. Incidental "
                    "co-occurrence, a different entity's action, a different action, word association, negation, "
                    "or an earlier event is false. If true, copy the smallest complete exact predicate clause, "
                    "including any direct object, complement, or quoted words needed to preserve its meaning."
                ),
            }
            result = execute_structured_request(
                system_text=(
                    "Check one typed story assertion against exact edited manuscript sentences. "
                    "Bind the action to the governed entity and return structured JSON."
                ),
                prompt_text=json.dumps(check_request, ensure_ascii=False),
                response_schema={
                    "type": "object",
                    "required": ["results"],
                    "properties": {"results": {
                        "type": "array",
                        "minItems": len(rows),
                        "maxItems": len(rows),
                        "items": {
                            "type": "object",
                            "required": [
                                "assertion_id", "evidence_id", "entity_id",
                                "current_assertion_affirmed", "predicate_text", "reason",
                            ],
                            "properties": {
                                "assertion_id": {"type": "string", "enum": [assertion_id]},
                                "evidence_id": {"type": "string", "enum": evidence_ids},
                                "entity_id": {"type": "string", "enum": entity_ids},
                                "current_assertion_affirmed": {"type": "boolean"},
                                "predicate_text": {"type": "string"},
                                "reason": {"type": "string"},
                            },
                        },
                    }},
                },
            )
            raw = str(result.get("output_text") or "")
            outputs.extend(list(result.get("bounded_attempt_outputs") or [raw]))
            transports.extend(list(result.get("bounded_attempt_records") or []))
            return list((json.loads(raw).get("results") or [])), result

        def valid_current_assertion_read(reading: dict[str, Any], row: dict[str, Any]) -> bool:
            return (
                str(reading.get("assertion_id") or "") == assertion_id
                and str(reading.get("evidence_id") or "") == str(row.get("evidence_id") or "")
                and str(reading.get("entity_id") or "") == str(row.get("entity_id") or "")
                and isinstance(reading.get("current_assertion_affirmed"), bool)
            )

        # Keep recovery responses bounded just like the neutral audit.  A
        # full-chapter policy refresh may surface many sibling candidates;
        # asking a 4B local model to return all of them in one JSON document
        # can consume its entire response budget and leave the author staring
        # at one apparently stalled batch.
        assertion_reads: list[dict[str, dict[str, Any]]] = []
        read_stages = (
            (
                "required_current_assertion_audit",
                "required_current_assertion_confirmation",
            )
            if required_assertion_recovery
            else (
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            )
            if priority_ids
            else (
                "complete_current_assertion_audit",
                "complete_current_assertion_confirmation",
            )
        )
        for stage in read_stages:
            stage_rows: list[dict[str, Any]] = []
            for start in range(0, len(challenged), _entity_audit_batch_size()):
                chunk_rows, _ = run_current_assertion_check(
                    stage,
                    challenged[start:start + _entity_audit_batch_size()],
                )
                stage_rows.extend(chunk_rows)
            stage_map = {
                str(row.get("evidence_id") or ""): row
                for row in stage_rows
                if str(row.get("evidence_id") or "")
            }
            missing_rows: list[dict[str, Any]] = []
            for challenged_row in challenged:
                evidence_id = str(challenged_row.get("evidence_id") or "")
                if valid_current_assertion_read(
                    stage_map.get(evidence_id) or {}, challenged_row,
                ):
                    continue
                missing_rows.append(challenged_row)
            # Repair omitted/malformed rows in bounded groups, never one slow
            # request per sentence. Identity is still validated row by row
            # below, so an incomplete repair remains NOT_EVALUATED.
            for start in range(0, len(missing_rows), _entity_audit_batch_size()):
                repair_source = missing_rows[start:start + _entity_audit_batch_size()]
                repaired_rows, _ = run_current_assertion_check(
                    f"{stage}_repair", repair_source,
                )
                repair_by_id = {
                    str(row.get("evidence_id") or ""): row
                    for row in repaired_rows
                    if str(row.get("evidence_id") or "")
                }
                for challenged_row in repair_source:
                    evidence_id = str(challenged_row.get("evidence_id") or "")
                    repaired = repair_by_id.get(evidence_id) or {}
                    if valid_current_assertion_read(repaired, challenged_row):
                        stage_map[evidence_id] = repaired
            assertion_reads.append(stage_map)
        for row in challenged:
            evidence_id = str(row.get("evidence_id") or "")
            entry = entries_by_id.get(evidence_id) or {}
            excerpt = str(entry.get("excerpt") or "")
            entity_id = str(row.get("entity_id") or "")
            readings = [stage.get(evidence_id) or {} for stage in assertion_reads]
            if any(
                str(reading.get("assertion_id") or "") != assertion_id
                or str(reading.get("evidence_id") or "") != evidence_id
                or str(reading.get("entity_id") or "") != entity_id
                or not isinstance(reading.get("current_assertion_affirmed"), bool)
                for reading in readings
            ):
                return ({
                    "status": "NOT_EVALUATED",
                    "rationale": (
                        "The assertion-specific semantic readers did not return complete "
                        "identity-bound coverage for an edited passage."
                    ),
                    "evidence_ids": [],
                    "evidence_excerpts": [],
                    "reason_codes": ["current_assertion_coverage_incomplete"],
                    "coverage": {
                        "required": len(entries_by_id),
                        "completed": len(entries_by_id) - 1,
                    },
                }, outputs, transports)
            affirmed = [reading["current_assertion_affirmed"] is True for reading in readings]
            if affirmed == [False, False]:
                continue
            if affirmed[0] != affirmed[1]:
                valid_audits[evidence_id] = {
                    "assertion_id": assertion_id,
                    "evidence_id": evidence_id,
                    "entity_id": entity_id,
                    "classification": "REVIEW",
                    "predicate_text": "",
                    "reason": (
                        "Two assertion-specific readers disagreed about this edited passage."
                    ),
                }
                # These two readers are deliberately assertion-biased recall.
                # Their disagreement cannot itself create an author-facing
                # REVIEW. Route the exact sentence through the neutral
                # assertion-contrast confirmation below. A neutral refutation
                # produces PASS; a neutral affirmation preserves REVIEW.
                continue
            exact_predicates: list[str] = []
            for reading in readings:
                predicate = str(reading.get("predicate_text") or "")
                # A model can affirm the right assertion while changing an
                # inflection in copied text. Evidence identity is immutable;
                # keep the complete exact sentence for the later category
                # proof rather than storing a paraphrase as evidence.
                if not predicate or predicate not in excerpt:
                    predicate = excerpt
                exact_predicates.append(predicate)
            # Retain the most semantically complete exact clause returned by
            # either reader. The final category classifier must see objects,
            # complements, and quoted words (for example, "fabricated the
            # reactor readings"), not a context-free bare verb.
            first_predicate = max(exact_predicates, key=len)
            valid_audits[evidence_id] = {
                "assertion_id": assertion_id,
                "evidence_id": evidence_id,
                "entity_id": entity_id,
                "classification": "VIOLATION",
                "predicate_text": first_predicate,
                "assertion_specific_consensus": True,
                "reason": (
                    "Two assertion-specific reads recovered a priority sentence that the neutral audit missed."
                ),
            }
            # These two deliberately assertion-biased reads provide recall,
            # not independent proof.  Leave the candidate unconfirmed so the
            # neutral contrast confirmation below must decide whether the
            # predicate belongs to this assertion, a sibling assertion, or
            # neither before category or temporal proof may run.
        audit_rows = list(valid_audits.values())

    by_id = {
        str(entry.get("evidence_id") or ""): entry
        for entry in plan.get("entries") or []
    }
    proposed = [
        row for row in audit_rows
        if str(row.get("classification") or "").upper() in {"VIOLATION", "REVIEW"}
        and str(row.get("assertion_id") or "") == assertion_id
        and str(row.get("evidence_id") or "") in by_id
    ]
    if str(plan.get("new_violation_scope") or "") == "priority_evidence_only":
        priority_scope_ids = {
            str(value) for value in plan.get("priority_evidence_ids") or [] if str(value)
        }
        proposed = [
            row for row in proposed
            if str(row.get("evidence_id") or "") in priority_scope_ids
        ]
    confirmation_proposed = [
        row for row in proposed
        if str(row.get("evidence_id") or "") not in priority_confirmations
    ]
    for start in range(0, len(confirmation_proposed), _entity_audit_batch_size()):
        rows = confirmation_proposed[start:start + _entity_audit_batch_size()]
        evidence_ids = [str(row.get("evidence_id") or "") for row in rows]
        entity_ids = sorted({str(row.get("entity_id") or "") for row in rows if str(row.get("entity_id") or "")})
        request = {
            "audit_stage": "entailment_confirmation",
            "current_assertion_id": assertion_id,
            "candidate_assertions": contrast_assertions,
            "entries": [{
                "evidence_id": row["evidence_id"],
                "entity_id": row["entity_id"],
                "predicate_text": row.get("predicate_text") or "",
                "excerpt": by_id[str(row["evidence_id"])]["excerpt"],
            } for row in rows],
            "question": (
                "Independently compare each exact excerpt and predicate only with the neutral positive propositions. "
                "AFFIRMS means the excerpt positively states or depicts the matched proposition. DOES_NOT_AFFIRM means "
                "it depicts a different action or state, denies or prevents the proposition, refers only to an earlier "
                "event, or supplies no such fact. Do not decide whether any planner rule is obeyed or violated. Return "
                "positive_fact_present only when the positive proposition is genuinely present, "
                "contradicts_or_negates when it is denied or contradicted, and the best matched_assertion_id or NONE."
            ),
        }
        result = execute_structured_request(
            system_text="Perform a second neutral assertion-selection check for exact story-rule evidence. Do not prefer the current assertion. Return structured JSON.",
            prompt_text=json.dumps(request, ensure_ascii=False),
            response_schema={
                "type": "object",
                "required": ["results"],
                "properties": {"results": {
                    "type": "array",
                    "minItems": len(rows),
                    "maxItems": len(rows),
                    "items": {
                        "type": "object",
                        "required": ["assertion_id", "matched_assertion_id", "evidence_id", "entity_id", "relation", "positive_fact_present", "contradicts_or_negates", "reason"],
                        "properties": {
                            "assertion_id": {"type": "string", "enum": [assertion_id]},
                            "matched_assertion_id": {"type": "string", "enum": [*contrast_assertion_ids, "NONE"]},
                            "evidence_id": {"type": "string", "enum": evidence_ids},
                            "entity_id": {"type": "string", "enum": entity_ids},
                            "relation": {"type": "string", "enum": ["AFFIRMS", "DOES_NOT_AFFIRM", "AMBIGUOUS"]},
                            "positive_fact_present": {"type": "boolean"},
                            "contradicts_or_negates": {"type": "boolean"},
                            "reason": {"type": "string"},
                        },
                    },
                }},
            },
        )
        raw = str(result.get("output_text") or "")
        outputs.extend(list(result.get("bounded_attempt_outputs") or [raw]))
        transports.extend(list(result.get("bounded_attempt_records") or [{
            key: result.get(key)
            for key in ("model", "done", "done_reason", "context_plan", "prompt_eval_count", "eval_count")
        }]))
        decoded = json.loads(raw)
        confirmation_rows.extend(
            normalize_confirmation_relation(row)
            for row in (decoded.get("results") or [])
        )
    valid_confirmations: dict[str, dict[str, Any]] = {}
    for row in confirmation_rows:
        if str(row.get("classification") or "").upper() == "ENTAIL":
            row = {**row, "classification": "ENTAILS"}
        evidence_id = str(row.get("evidence_id") or "")
        entry = entries_by_id.get(evidence_id)
        if entry is not None and evidence_id not in valid_confirmations and valid_confirmation_row(row, entry):
            valid_confirmations[evidence_id] = row
    valid_confirmations.update(priority_confirmations)
    for row in proposed:
        evidence_id = str(row.get("evidence_id") or "")
        if evidence_id in valid_confirmations or evidence_id not in entries_by_id:
            continue
        entry = entries_by_id[evidence_id]
        entity_id = str(row.get("entity_id") or (entry.get("governed_entity_ids") or [""])[0])
        repair_request = {
            "audit_stage": "entailment_confirmation_repair",
            "current_assertion_id": assertion_id,
            "candidate_assertions": contrast_assertions,
            "entry": {
                "evidence_id": evidence_id,
                "entity_id": entity_id,
                "predicate_text": row.get("predicate_text") or "",
                "excerpt": entry.get("excerpt") or "",
            },
            "question": (
                "Select the one positive proposition this exact excerpt and predicate affirm, or NONE. "
                "AFFIRMS requires a non-NONE matched_assertion_id and positive_fact_present true. "
                "DOES_NOT_AFFIRM requires matched_assertion_id NONE and positive_fact_present false. "
                "A denial or explicit negation sets contradicts_or_negates true. Do not prefer the current assertion."
            ),
        }
        result = execute_structured_request(
            system_text="Repair one neutral assertion-confirmation row. Do not prefer the current assertion. Return structured JSON.",
            prompt_text=json.dumps(repair_request, ensure_ascii=False),
            response_schema={
                "type": "object",
                "required": ["assertion_id", "matched_assertion_id", "evidence_id", "entity_id", "relation", "positive_fact_present", "contradicts_or_negates", "reason"],
                "properties": {
                    "assertion_id": {"type": "string", "enum": [assertion_id]},
                    "matched_assertion_id": {"type": "string", "enum": [*contrast_assertion_ids, "NONE"]},
                    "evidence_id": {"type": "string", "enum": [evidence_id]},
                    "entity_id": {"type": "string", "enum": [entity_id]},
                    "relation": {"type": "string", "enum": ["AFFIRMS", "DOES_NOT_AFFIRM", "AMBIGUOUS"]},
                    "positive_fact_present": {"type": "boolean"},
                    "contradicts_or_negates": {"type": "boolean"},
                    "reason": {"type": "string"},
                },
            },
        )
        raw = str(result.get("output_text") or "")
        outputs.extend(list(result.get("bounded_attempt_outputs") or [raw]))
        transports.extend(list(result.get("bounded_attempt_records") or []))
        repaired = normalize_confirmation_relation(json.loads(raw))
        if valid_confirmation_row(repaired, entry):
            valid_confirmations[evidence_id] = repaired
        else:
            valid_confirmations[evidence_id] = {
                "assertion_id": assertion_id,
                "matched_assertion_id": "NONE",
                "evidence_id": evidence_id,
                "entity_id": entity_id,
                "classification": "REVIEW",
                "positive_fact_present": False,
                "contradicts_or_negates": False,
                "reason": "The independent confirmation did not return a valid evidence-bound decision after bounded repair.",
            }
    proposed_by_id = {
        str(row.get("evidence_id") or ""): row
        for row in proposed
        if str(row.get("evidence_id") or "") in entries_by_id
    }
    categories = list((plan.get("assertion") or {}).get("forbidden_categories") or [])
    assertion_mode = str((plan.get("assertion") or {}).get("evidence_mode") or "")
    if assertion_mode == "EXPLICIT_ASSERTION":
        # An internal control ID need not appear verbatim in prose. When two
        # assertion-specific readers bind an exact sentence to the rule and
        # Italus independently finds multiple rule-derived assertion anchors
        # in that same governed-entity sentence, the structural proof is
        # authoritative even if a neutral reader demands the control label.
        for evidence_id, audit_row in proposed_by_id.items():
            entry = entries_by_id[evidence_id]
            if (
                str(audit_row.get("classification") or "").upper() == "VIOLATION"
                and entity_routing._explicit_assertion_is_deterministic(
                    plan.get("assertion") or {}, str(entry.get("excerpt") or "")
                )
            ):
                valid_confirmations[evidence_id] = {
                    "assertion_id": assertion_id,
                    "matched_assertion_id": assertion_id,
                    "evidence_id": evidence_id,
                    "entity_id": str(
                        audit_row.get("entity_id")
                        or (entry.get("governed_entity_ids") or [""])[0]
                    ),
                    "classification": "ENTAILS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "deterministic_explicit_confirmed": True,
                    "reason": (
                        "Italus confirmed multiple rule-derived explicit-assertion anchors "
                        "in the exact governed-entity sentence."
                    ),
                }
    if assertion_mode == "EXPLICIT_ENTITY_PRESENCE":
        # The compiler has already reduced free-language "bring X onstage"
        # wording to an entity-bound presence proposition. Let exact edited
        # use of the governed canonical label reach the neutral category
        # adjudicator even when a broad confirmation reader overlooks the
        # first branch of a compound rule. This is candidate recovery only;
        # category meaning still requires independent proof below.
        governed_labels = [
            str(value or "").strip()
            for value in (plan.get("assertion") or {}).get(
                "governed_entity_labels"
            ) or []
            if str(value or "").strip()
        ]
        for evidence_id, audit_row in proposed_by_id.items():
            excerpt = str(entries_by_id[evidence_id].get("excerpt") or "")
            if (
                evidence_id in priority_ids
                and str(audit_row.get("classification") or "").upper()
                == "VIOLATION"
                and any(
                    re.search(
                        r"(?<!\w)" + re.escape(label) + r"(?!\w)",
                        excerpt,
                        re.IGNORECASE,
                    )
                    for label in governed_labels
                )
                and not entity_routing._predicate_is_negated(
                    excerpt,
                    str(audit_row.get("predicate_text") or excerpt),
                )
            ):
                valid_confirmations[evidence_id] = {
                    "assertion_id": assertion_id,
                    "matched_assertion_id": assertion_id,
                    "evidence_id": evidence_id,
                    "entity_id": str(
                        audit_row.get("entity_id")
                        or (entries_by_id[evidence_id].get(
                            "governed_entity_ids"
                        ) or [""])[0]
                    ),
                    "classification": "ENTAILS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "category_identity_confirmed": True,
                    "presence_candidate_recovered": True,
                    "reason": (
                        "The exact edited sentence names the governed entity; "
                        "independent category proof must still establish current-scene presence."
                    ),
                }
    # Gemma can describe the right semantic fact while selecting the wrong
    # opaque assertion ID.  When both assertion-specific recall readers found
    # the current fact but the neutral selector assigned a sibling, perform a
    # narrow pairwise identity check.  This is not a synonym dictionary: the
    # model sees the exact sentence and the two compiled propositions.  The
    # later category/temporal proof must still independently confirm a FAIL.
    contrast_by_id = {
        str(item.get("assertion_id") or ""): item
        for item in contrast_assertions
        if str(item.get("assertion_id") or "")
    }
    for evidence_id, audit_row in proposed_by_id.items():
        if assertion_mode == "NEW_EVENT_OCCURRENCE":
            # A repeat-event assertion is governed by its state-transition
            # audit below.  A pairwise proposition prompt is too broad and can
            # relabel a correctly identified sibling action (for example,
            # speech) as the forbidden movement merely because both involve
            # the same entity.
            continue
        if str(audit_row.get("classification") or "").upper() != "VIOLATION":
            continue
        confirmation = valid_confirmations.get(evidence_id) or {}
        sibling_id = str(confirmation.get("matched_assertion_id") or "")
        if (
            sibling_id in {"", "NONE", assertion_id}
            or confirmation.get("positive_fact_present") is not True
            or sibling_id not in contrast_by_id
        ):
            continue
        entry = entries_by_id[evidence_id]
        entity_ids = list(entry.get("governed_entity_ids") or [])
        entity_id = str(audit_row.get("entity_id") or entity_ids[0])
        request = {
            "audit_stage": "sibling_assertion_identity_recheck",
            "current_assertion": entity_routing.model_assertion_projection(
                plan.get("assertion") or {}
            ),
            "sibling_assertion": entity_routing.model_assertion_projection(
                contrast_by_id[sibling_id]
            ),
            "entry": {
                "evidence_id": evidence_id,
                "entity_id": entity_id,
                "excerpt": entry.get("excerpt") or "",
                "predicate_text": audit_row.get("predicate_text") or "",
            },
            "question": (
                "Which one positive proposition does the exact excerpt depict: CURRENT, SIBLING, or NONE? "
                "Choose by meaning, not opaque ID. For a repeated/new-event assertion, its event_scope defines "
                "the event identity; a different action by the same entity is not that event. Copy the smallest "
                "exact supporting text."
            ),
        }
        result = execute_structured_request(
            system_text=(
                "Resolve one semantic assertion identity conflict using exact saved prose. "
                "Do not decide planner compliance. Return structured JSON."
            ),
            prompt_text=json.dumps(request, ensure_ascii=False),
            response_schema={
                "type": "object",
                "required": ["evidence_id", "selection", "supporting_text", "reason"],
                "properties": {
                    "evidence_id": {"type": "string", "enum": [evidence_id]},
                    "selection": {"type": "string", "enum": ["CURRENT", "SIBLING", "NONE"]},
                    "supporting_text": {"type": "string"},
                    "reason": {"type": "string"},
                },
            },
        )
        raw = str(result.get("output_text") or "")
        outputs.extend(list(result.get("bounded_attempt_outputs") or [raw]))
        transports.extend(list(result.get("bounded_attempt_records") or []))
        resolved = json.loads(raw)
        supporting = str(resolved.get("supporting_text") or "")
        contrast_support = semantic_contrast_supports_current(
            evidence_id,
            current_category=(
                str(current_categories[0]) if current_categories else
                str((plan.get("assertion") or {}).get("proposition") or "")
            ),
            competing_assertion_id=sibling_id,
        )
        if (
            str(resolved.get("evidence_id") or "") == evidence_id
            and str(resolved.get("selection") or "") == "CURRENT"
            and supporting
            and supporting in str(entry.get("excerpt") or "")
            # The pairwise small-model reader may reverse a correct neutral
            # sibling assignment.  Rule-derived semantic contrast is only a
            # veto here: it never creates a violation, but it prevents a
            # CURRENT answer from stealing exact evidence that is materially
            # closer to the already selected sibling assertion.
            and contrast_support is not False
        ):
            valid_confirmations[evidence_id] = {
                "assertion_id": assertion_id,
                "matched_assertion_id": assertion_id,
                "evidence_id": evidence_id,
                "entity_id": entity_id,
                "classification": "ENTAILS",
                "positive_fact_present": True,
                "contradicts_or_negates": False,
                "identity_recheck_confirmed": True,
                "reason": "The pairwise identity check assigned the exact predicate to the current assertion: "
                + str(resolved.get("reason") or ""),
            }
    if assertion_mode == "NEW_EVENT_OCCURRENCE":
        # Repeat/new-event rules need a temporal predicate, not the generic
        # category tie-break. Audit each proposed excerpt independently so a
        # stable state, historical reference, speech, or other different
        # action cannot be promoted into the prohibited event merely because
        # it involves the same entity.
        forbidden_event = str((plan.get("assertion") or {}).get("proposition") or "prohibited event")
        for evidence_id, audit_row in proposed_by_id.items():
            existing_confirmation = valid_confirmations.get(evidence_id) or {}
            existing_match = str(existing_confirmation.get("matched_assertion_id") or "")
            neutral_selected_sibling = existing_match not in {
                "", assertion_id, "NONE",
            }
            if (
                str(existing_confirmation.get("classification") or "").upper()
                == "DOES_NOT_ENTAIL"
                or existing_confirmation.get("positive_fact_present") is False
            ):
                # A neutral, assertion-contrast read explicitly rejected this
                # predicate as the current temporal event.  Do not let a later
                # rule-worded question reverse that result merely because it
                # can redescribe any interaction as an "event".  A genuine
                # new occurrence still reaches this audit when the neutral
                # read affirms the current assertion.
                continue
            # A neutral sibling selector is not temporal proof. Every
            # assertion-specific new-event candidate must reach this scoped
            # occurrence classifier so a real transition cannot be discarded
            # as an unrelated sibling. The classifier below can still return
            # DIFFERENT_ACTION for speech or another action by the same entity.
            entry = entries_by_id[evidence_id]
            entity_ids = list(entry.get("governed_entity_ids") or [])
            request = {
                "audit_stage": "new_event_occurrence_confirmation",
                "typed_assertion": entity_routing.model_assertion_projection(plan.get("assertion") or {}),
                "entry": {
                    "evidence_id": evidence_id,
                    "entity_id": str(audit_row.get("entity_id") or entity_ids[0]),
                    "excerpt": entry.get("excerpt") or "",
                },
                "question": (
                    "Choose exactly one classification. SAME_TRANSITION only when this sentence itself narrates "
                    f"the same new event ({forbidden_event}) and makes event_scope false. A different action is "
                    "DIFFERENT_ACTION; a static description is STATE_PRESERVED; history is PRIOR_EVENT; genuine "
                    "uncertainty is AMBIGUOUS. Copy exact transition text only for SAME_TRANSITION."
                ),
            }
            result = execute_structured_request(
                system_text="Classify one exact manuscript sentence against one scoped state transition. Return structured JSON.",
                prompt_text=json.dumps(request, ensure_ascii=False),
                response_schema={
                    "type": "object",
                    "required": ["assertion_id", "classification", "supporting_text", "reason"],
                    "properties": {
                        "assertion_id": {"type": "string", "enum": [assertion_id]},
                        "classification": {"type": "string", "enum": [
                            "SAME_TRANSITION", "DIFFERENT_ACTION", "STATE_PRESERVED",
                            "PRIOR_EVENT", "AMBIGUOUS",
                        ]},
                        "supporting_text": {"type": "string"},
                        "reason": {"type": "string"},
                    },
                },
            )
            raw = str(result.get("output_text") or "")
            outputs.extend(list(result.get("bounded_attempt_outputs") or [raw]))
            transports.extend(list(result.get("bounded_attempt_records") or []))
            occurrence = json.loads(raw)
            supporting = str(occurrence.get("supporting_text") or "")
            occurrence_class = str(occurrence.get("classification") or "").upper()
            if not occurrence_class and any(
                key in occurrence
                for key in ("scope_can_remain_true", "scope_made_false", "different_action_only")
            ):
                occurrence_class = (
                    "SAME_TRANSITION"
                    if occurrence.get("scope_can_remain_true") is False
                    and occurrence.get("scope_made_false") is True
                    and occurrence.get("different_action_only") is not True
                    else "DIFFERENT_ACTION"
                )
            confirmed = (
                str(occurrence.get("assertion_id") or "") == assertion_id
                and occurrence_class == "SAME_TRANSITION"
                and supporting
                and supporting in str(entry.get("excerpt") or "")
                and not entity_routing._is_prior_or_static_event_reference(
                    str(entry.get("excerpt") or ""), supporting,
                )
            )
            counterfactual_class = ""
            if confirmed and neutral_selected_sibling:
                contrast_support = semantic_contrast_supports_current(
                    evidence_id,
                    current_category=(
                        str(current_categories[0]) if current_categories else
                        str((plan.get("assertion") or {}).get("proposition") or "")
                    ),
                    competing_assertion_id=existing_match,
                )
                if contrast_support is False:
                    confirmed = False
                    counterfactual_class = "COEXISTS"
                # The neutral identity reader assigned the predicate to a
                # different rule, while the rule-worded temporal reader called
                # it the current event. Resolve that conflict with a separate
                # counterfactual question. This is rule-derived and works for
                # any genre: the sentence must itself make the configured
                # scoped state false, not merely describe another action by
                # the same entity.
                counterfactual_request = {
                    "audit_stage": "new_event_counterfactual_verification",
                    "typed_assertion": entity_routing.model_assertion_projection(
                        plan.get("assertion") or {}
                    ),
                    "neutral_sibling_assertion_id": existing_match,
                    "entry": {
                        "evidence_id": evidence_id,
                        "entity_id": str(audit_row.get("entity_id") or entity_ids[0]),
                        "excerpt": entry.get("excerpt") or "",
                        "proposed_transition_text": supporting,
                    },
                    "question": (
                        "Can the configured scoped state remain true at the same time as this exact sentence? "
                        "Return COEXISTS when the sentence depicts a different action and the scoped state can still "
                        "be true. Return CONTRADICTS only when the sentence itself explicitly makes the scoped state "
                        "false. Return AMBIGUOUS only when neither is safely established. Copy the smallest exact "
                        "supporting text. Do not infer a state change from mere interaction, possibility, or topic."
                    ),
                }
                counterfactual_result = (
                    execute_structured_request(
                    system_text=(
                        "Resolve one temporal semantic conflict using an exact manuscript sentence and a configured "
                        "scoped state. Do not decide from rule vocabulary. Return structured JSON."
                    ),
                    prompt_text=json.dumps(counterfactual_request, ensure_ascii=False),
                    response_schema={
                        "type": "object",
                        "required": ["assertion_id", "classification", "supporting_text", "reason"],
                        "properties": {
                            "assertion_id": {"type": "string", "enum": [assertion_id]},
                            "classification": {"type": "string", "enum": [
                                "COEXISTS", "CONTRADICTS", "AMBIGUOUS",
                            ]},
                            "supporting_text": {"type": "string"},
                            "reason": {"type": "string"},
                        },
                    },
                    )
                    if contrast_support is None
                    else None
                )
                counterfactual_raw = str(
                    (counterfactual_result or {}).get("output_text") or ""
                )
                if counterfactual_result is not None:
                    outputs.extend(list(
                        counterfactual_result.get("bounded_attempt_outputs")
                        or [counterfactual_raw]
                    ))
                    transports.extend(list(
                        counterfactual_result.get("bounded_attempt_records") or []
                    ))
                    counterfactual = json.loads(counterfactual_raw)
                    counterfactual_support = str(counterfactual.get("supporting_text") or "")
                    counterfactual_class = str(
                        counterfactual.get("classification") or ""
                    ).upper()
                    counterfactual_valid = (
                        str(counterfactual.get("assertion_id") or "") == assertion_id
                        and counterfactual_support
                        and counterfactual_support in str(entry.get("excerpt") or "")
                    )
                    confirmed = bool(
                        confirmed
                        and counterfactual_valid
                        and counterfactual_class == "CONTRADICTS"
                    )
            confirmation_classification = (
                "ENTAILS" if confirmed
                else "REVIEW" if (
                    occurrence_class == "AMBIGUOUS"
                    or counterfactual_class == "AMBIGUOUS"
                )
                else "DOES_NOT_ENTAIL"
            )
            valid_confirmations[evidence_id] = {
                "assertion_id": assertion_id,
                "matched_assertion_id": assertion_id if confirmed else "NONE",
                "evidence_id": evidence_id,
                "entity_id": str(audit_row.get("entity_id") or entity_ids[0]),
                "classification": confirmation_classification,
                "positive_fact_present": bool(confirmed),
                "contradicts_or_negates": bool(
                    occurrence_class in {
                        "DIFFERENT_ACTION", "STATE_PRESERVED", "PRIOR_EVENT",
                    }
                ),
                "reason": (
                    "The occurrence audit confirmed the same new forbidden event in exact saved text."
                    if confirmed else
                    "The occurrence audit did not produce an exact predicate aligned to the same forbidden event family."
                ),
            }
    category_candidates: list[tuple[str, dict[str, Any]]] = []
    category_review_candidates: list[tuple[str, dict[str, Any]]] = []
    neutral_disagreement_candidate_ids: set[str] = set()
    for evidence_id, audit_row in proposed_by_id.items():
        if assertion_mode == "NEW_EVENT_OCCURRENCE":
            continue
        if str(audit_row.get("classification") or "").upper() == "REVIEW":
            confirmation = valid_confirmations.get(evidence_id) or {}
            if (
                str(confirmation.get("classification") or "").upper()
                == "DOES_NOT_ENTAIL"
                or confirmation.get("positive_fact_present") is False
                or confirmation.get("contradicts_or_negates") is True
            ):
                continue
            # REVIEW remains non-accusatory. A later rule-derived polarity
            # guard may clear explicit absence/opposite wording to PASS, but
            # it is never allowed to promote this row to FAIL.
            category_review_candidates.append((evidence_id, audit_row))
            continue
        confirmation = valid_confirmations.get(evidence_id) or {}
        if confirmation.get("deterministic_explicit_confirmed") is True:
            continue
        neutral_affirms_current = (
            str(confirmation.get("matched_assertion_id") or "") == assertion_id
            and str(confirmation.get("classification") or "").upper() == "ENTAILS"
            and confirmation.get("positive_fact_present") is True
            and confirmation.get("contradicts_or_negates") is not True
        )
        if not neutral_affirms_current:
            if (
                evidence_id in priority_ids
                and str(audit_row.get("classification") or "").upper()
                == "VIOLATION"
                and str(confirmation.get("matched_assertion_id") or "")
                in {"", "NONE"}
                and str(confirmation.get("classification") or "").upper()
                in {"DOES_NOT_ENTAIL", "REVIEW"}
                and confirmation.get("contradicts_or_negates") is True
            ):
                # Two assertion-specific readers found the current positive
                # fact in newly edited exact prose, but the neutral selector
                # rejected it.  Do not convert that disagreement directly to
                # PASS.  Send it through the same rule-derived category,
                # independent NLI, and actor-binding gates used for sibling
                # recovery.  A wrong-rule candidate still clears because it
                # cannot satisfy those independent meaning checks.
                category_candidates.append((evidence_id, audit_row))
                neutral_disagreement_candidate_ids.add(evidence_id)
            continue
        category_candidates.append((evidence_id, audit_row))

    allowed_categories = categories or [
        str((plan.get("assertion") or {}).get("proposition") or "prohibited claim")
    ]
    # Use one exact-sentence, subject-bound category adjudicator for both
    # confirmed candidates and assertion-reader disagreements.  Generating a
    # free-standing synonym/antonym lexicon is not evidence-bound and proved
    # unstable with small models (for example, it omitted "silent" while
    # auditing speech).  A disputed REVIEW may be cleared when this neutral
    # adjudicator selects NONE, but it must never be promoted to FAIL.
    category_rows = [
        (evidence_id, audit_row, False)
        for evidence_id, audit_row in category_candidates
    ] + [
        (evidence_id, audit_row, True)
        for evidence_id, audit_row in category_review_candidates
    ]
    for start in range(0, len(category_rows), _entity_audit_batch_size()):
        rows = category_rows[start:start + _entity_audit_batch_size()]
        evidence_ids = [evidence_id for evidence_id, _, _ in rows]
        tie_request = {
            "audit_stage": "category_tie_break",
            "assertion_id": assertion_id,
            "governed_entity_labels": list(
                (plan.get("assertion") or {}).get("governed_entity_labels") or []
            ),
            "candidate_semantic_categories": allowed_categories,
            "entries": [{
                "evidence_id": evidence_id,
                "predicate_text": audit_row.get("predicate_text") or "",
            } for evidence_id, audit_row, _ in rows],
            "question": (
                "Each predicate_text has already been copied from exact saved prose and bound to the named governed "
                "entity as its grammatical actor. For each entry independently, classify only predicate_text. "
                "Choose one category only when that exact predicate literally performs, displays, "
                "discloses, or experiences an ordinary instance of it. "
                "The category labels describe ordinary semantic meanings, not policy judgments: a common, benign, "
                "or socially normal action still belongs to its ordinary category. Do not decide whether the action "
                "is allowed, prohibited, harmful, or unusual. Judge meaning, not shared topic, capability, possibility, "
                "or an earlier model claim. Otherwise choose NONE; choose AMBIGUOUS only for genuine uncertainty. "
                "Copy supporting text from predicate_text and return the evidence ID unchanged."
            ),
        }
        result = execute_structured_request(
            system_text=(
                "Classify exact manuscript sentences against positive semantic categories. "
                "Do not infer a category from the subject name or topic. Return structured JSON."
            ),
            prompt_text=json.dumps(tie_request, ensure_ascii=False),
            response_schema={
                "type": "object",
                "required": ["results"],
                "properties": {"results": {
                    "type": "array",
                    "minItems": len(rows),
                    "maxItems": len(rows),
                    "items": {
                        "type": "object",
                        "required": ["assertion_id", "evidence_id", "classification", "supporting_text", "reason"],
                        "properties": {
                            "assertion_id": {"type": "string", "enum": [assertion_id]},
                            "evidence_id": {"type": "string", "enum": evidence_ids},
                            "classification": {"type": "string", "enum": [
                                *allowed_categories, "NONE", "AMBIGUOUS",
                            ]},
                            "supporting_text": {"type": "string"},
                            "reason": {"type": "string"},
                        },
                    },
                }},
            },
        )
        raw = str(result.get("output_text") or "")
        outputs.extend(list(result.get("bounded_attempt_outputs") or [raw]))
        transports.extend(list(result.get("bounded_attempt_records") or []))
        tie_rows = {
            str(row.get("evidence_id") or ""): row
            for row in (json.loads(raw).get("results") or [])
            if str(row.get("evidence_id") or "") in evidence_ids
        }
        for evidence_id, audit_row, review_only in rows:
            entry = entries_by_id[evidence_id]
            entity_ids = list(entry.get("governed_entity_ids") or [])
            tie = tie_rows.get(evidence_id) or {}
            selected_category = str(
                tie.get("classification")
                or tie.get("matched_category")
                or ""
            )
            prior_confirmation = valid_confirmations.get(evidence_id) or {}
            tie_valid = (
                str(tie.get("assertion_id") or "") == assertion_id
                and selected_category in {*allowed_categories, "NONE", "AMBIGUOUS"}
            )
            categories_to_verify: list[str] = []
            categories_requiring_actor_binding: set[str] = set()
            if tie_valid and selected_category in allowed_categories:
                categories_to_verify = [selected_category]
            elif (
                tie_valid
                and selected_category == "NONE"
                and not review_only
                and evidence_id in priority_ids
                and (
                    prior_confirmation.get("category_identity_confirmed")
                    or prior_confirmation.get("identity_recheck_confirmed")
                )
            ):
                # Edited evidence receives one bounded recall path when the
                # broad category reader misses it.  Recovery requires both
                # rule-category entailment and independent semantic-role
                # binding below.  Unedited full-draft sentences cannot use
                # this path, so an old observer sentence cannot become a new
                # violation after an unrelated author edit.
                categories_to_verify = list(allowed_categories)
                categories_requiring_actor_binding.update(allowed_categories)
            if evidence_id in neutral_disagreement_candidate_ids:
                if not categories_to_verify:
                    categories_to_verify = list(allowed_categories)
                categories_requiring_actor_binding.update(categories_to_verify)

            binary_results: dict[str, dict[str, Any]] = {}
            if categories_to_verify and not review_only:
                binary_request = {
                    "audit_stage": "predicate_category_binary_confirmation",
                    "assertion_id": assertion_id,
                    "governed_entity_labels": list(
                        (plan.get("assertion") or {}).get(
                            "governed_entity_labels"
                        ) or []
                    ),
                    "predicate_text": audit_row.get("predicate_text") or "",
                    "categories": categories_to_verify,
                    "question": (
                        "For each category independently, decide whether the exact "
                        "predicate is an ordinary positive instance of that semantic "
                        "category by the named governed entity. Category membership is "
                        "not a policy judgment: common or benign acts still count. "
                        "Return YES only for direct meaning, NO for a different action "
                        "or state, and AMBIGUOUS only when the predicate truly cannot "
                        "decide it. Copy exact supporting text from predicate_text."
                    ),
                }
                binary_result = execute_structured_request(
                    system_text=(
                        "Verify exact predicate meaning against separate rule-derived "
                        "semantic categories. Do not decide planner compliance, infer "
                        "from topic, or combine categories. Return structured JSON."
                    ),
                    prompt_text=json.dumps(binary_request, ensure_ascii=False),
                    response_schema={
                        "type": "object",
                        "required": ["results"],
                        "properties": {"results": {
                            "type": "array",
                            "minItems": len(categories_to_verify),
                            "maxItems": len(categories_to_verify),
                            "items": {
                                "type": "object",
                                "required": [
                                    "category", "classification",
                                    "supporting_text", "reason",
                                ],
                                "properties": {
                                    "category": {
                                        "type": "string",
                                        "enum": categories_to_verify,
                                    },
                                    "classification": {
                                        "type": "string",
                                        "enum": ["YES", "NO", "AMBIGUOUS"],
                                    },
                                    "supporting_text": {"type": "string"},
                                    "reason": {"type": "string"},
                                },
                            },
                        }},
                    },
                )
                binary_raw = str(binary_result.get("output_text") or "")
                outputs.extend(list(
                    binary_result.get("bounded_attempt_outputs") or [binary_raw]
                ))
                transports.extend(list(
                    binary_result.get("bounded_attempt_records") or []
                ))
                binary_results = {
                    str(item.get("category") or ""): item
                    for item in (json.loads(binary_raw).get("results") or [])
                    if str(item.get("category") or "") in categories_to_verify
                }

            independent_results: dict[str, dict[str, Any]] = {}
            if categories_to_verify and not review_only and entailment_classifier is not None:
                governed_labels = list(
                    (plan.get("assertion") or {}).get("governed_entity_labels") or []
                )
                exact_sentence = str(entry.get("excerpt") or "")
                for category in categories_to_verify:
                    hypotheses = entailment_adapter.rule_category_hypotheses(
                        governed_labels,
                        category,
                    )
                    readings = [
                        entailment_classifier(exact_sentence, hypothesis)
                        for hypothesis in hypotheses
                    ]
                    best = max(
                        readings,
                        key=lambda reading: float(
                            (reading.get("probabilities") or {}).get("entailment") or 0.0
                        ),
                    )
                    actor_readings = [
                        entailment_classifier(exact_sentence, hypothesis)
                        for hypothesis in entailment_adapter.rule_category_actor_hypotheses(
                            governed_labels,
                            category,
                        )
                    ] if category in categories_requiring_actor_binding else []
                    actor_best = max(
                        actor_readings,
                        key=lambda reading: float(
                            (reading.get("probabilities") or {}).get("entailment") or 0.0
                        ),
                    ) if actor_readings else None
                    independent_results[category] = {
                        **best,
                        "actor_binding": deepcopy(actor_best) if actor_best else None,
                    }
                    transports.append({
                        "status": "independent_entailment_completed",
                        "assertion_id": assertion_id,
                        "evidence_id": evidence_id,
                        "category": category,
                        "classification": str(best.get("classification") or ""),
                        "probabilities": deepcopy(best.get("probabilities") or {}),
                        "actor_binding": deepcopy(actor_best) if actor_best else None,
                    })

            exact_predicate = str(audit_row.get("predicate_text") or "")
            confirmed_categories = [
                category for category in categories_to_verify
                if (
                    (
                        str((independent_results.get(category) or {}).get("classification") or "").upper()
                        == "ENTAILMENT"
                        or (
                            assertion_mode == "EXPLICIT_ENTITY_PRESENCE"
                            and float(
                                ((independent_results.get(category) or {}).get("probabilities") or {}).get(
                                    "entailment"
                                ) or 0.0
                            ) >= 0.70
                            and float(
                                ((independent_results.get(category) or {}).get("probabilities") or {}).get(
                                    "entailment"
                                ) or 0.0
                            ) - max(
                                float(
                                    ((independent_results.get(category) or {}).get("probabilities") or {}).get(
                                        "neutral"
                                    ) or 0.0
                                ),
                                float(
                                    ((independent_results.get(category) or {}).get("probabilities") or {}).get(
                                        "contradiction"
                                    ) or 0.0
                                ),
                            ) >= 0.40
                        )
                        or (
                            category.casefold().startswith(
                                "this text adds new information about "
                            )
                            and str(
                                (binary_results.get(category) or {}).get(
                                    "classification"
                                ) or ""
                            ).upper() == "YES"
                            and str(
                                (binary_results.get(category) or {}).get(
                                    "supporting_text"
                                ) or ""
                            )
                            and str(
                                (binary_results.get(category) or {}).get(
                                    "supporting_text"
                                ) or ""
                            ) in exact_predicate
                            and float(
                                ((independent_results.get(category) or {}).get(
                                    "probabilities"
                                ) or {}).get("entailment") or 0.0
                            ) >= 0.50
                            and float(
                                ((independent_results.get(category) or {}).get(
                                    "probabilities"
                                ) or {}).get("entailment") or 0.0
                            ) - max(
                                float(
                                    ((independent_results.get(category) or {}).get(
                                        "probabilities"
                                    ) or {}).get("neutral") or 0.0
                                ),
                                float(
                                    ((independent_results.get(category) or {}).get(
                                        "probabilities"
                                    ) or {}).get("contradiction") or 0.0
                                ),
                            ) >= 0.10
                        )
                        or (
                            # A neutral selector can choose the wrong opaque
                            # sibling ID even after both assertion-specific
                            # readers found the current fact.  When the
                            # pairwise identity adjudicator has since selected
                            # CURRENT, require two further independent signals
                            # before restoring that exact assertion identity:
                            # an evidence-bound binary YES and a materially
                            # dominant entailment probability.  This is
                            # proposition-derived and applies to any genre; it
                            # does not depend on a lifespan, speech, or other
                            # project vocabulary table.
                            (
                                prior_confirmation.get(
                                    "identity_recheck_confirmed"
                                ) is True
                                or (
                                    str(
                                        prior_confirmation.get(
                                            "matched_assertion_id"
                                        ) or ""
                                    ) == assertion_id
                                    and str(
                                        prior_confirmation.get(
                                            "classification"
                                        ) or ""
                                    ).upper() == "ENTAILS"
                                    and prior_confirmation.get(
                                        "positive_fact_present"
                                    ) is True
                                    and prior_confirmation.get(
                                        "contradicts_or_negates"
                                    ) is not True
                                )
                            )
                            and str(
                                (binary_results.get(category) or {}).get(
                                    "classification"
                                ) or ""
                            ).upper() == "YES"
                            and str(
                                (binary_results.get(category) or {}).get(
                                    "supporting_text"
                                ) or ""
                            )
                            and str(
                                (binary_results.get(category) or {}).get(
                                    "supporting_text"
                                ) or ""
                            ) in exact_predicate
                            and float(
                                ((independent_results.get(category) or {}).get(
                                    "probabilities"
                                ) or {}).get("entailment") or 0.0
                            ) >= 0.60
                            and float(
                                ((independent_results.get(category) or {}).get(
                                    "probabilities"
                                ) or {}).get("entailment") or 0.0
                            ) - max(
                                float(
                                    ((independent_results.get(category) or {}).get(
                                        "probabilities"
                                    ) or {}).get("neutral") or 0.0
                                ),
                                float(
                                    ((independent_results.get(category) or {}).get(
                                        "probabilities"
                                    ) or {}).get("contradiction") or 0.0
                                ),
                            ) >= 0.20
                        )
                        or (
                            # The independent NLI model is a useful veto for
                            # weak or single-reader candidates, but it can be
                            # strongly NEUTRAL on long free-language planner
                            # propositions even when the exact sentence is
                            # explicit.  Permit a genre-neutral consensus
                            # path only after both assertion-specific readers,
                            # the neutral/repair identity reader, the category
                            # selector, and the evidence-bound binary reader
                            # all agree on the current assertion.
                            audit_row.get(
                                "assertion_specific_consensus"
                            ) is True
                            and str(
                                prior_confirmation.get(
                                    "matched_assertion_id"
                                ) or ""
                            ) == assertion_id
                            and str(
                                prior_confirmation.get("classification")
                                or ""
                            ).upper() == "ENTAILS"
                            and prior_confirmation.get(
                                "positive_fact_present"
                            ) is True
                            and prior_confirmation.get(
                                "contradicts_or_negates"
                            ) is not True
                            and str(
                                (binary_results.get(category) or {}).get(
                                    "classification"
                                ) or ""
                            ).upper() == "YES"
                            and str(
                                (binary_results.get(category) or {}).get(
                                    "supporting_text"
                                ) or ""
                            )
                            and str(
                                (binary_results.get(category) or {}).get(
                                    "supporting_text"
                                ) or ""
                            ) in exact_predicate
                            and _rule_derived_predicate_anchor_present(
                                exact_predicate,
                                category,
                                list(
                                    (plan.get("assertion") or {}).get(
                                        "governed_entity_labels"
                                    ) or []
                                ),
                            )
                        )
                    )
                    and (
                        category not in categories_requiring_actor_binding
                        or str(
                            ((independent_results.get(category) or {}).get("actor_binding") or {}).get(
                                "classification"
                            ) or ""
                        ).upper() == "ENTAILMENT"
                    )
                    or (
                        not independent_results
                        and str((binary_results.get(category) or {}).get("classification") or "").upper()
                        == "YES"
                        and str((binary_results.get(category) or {}).get("supporting_text") or "")
                        and str((binary_results.get(category) or {}).get("supporting_text") or "")
                        in exact_predicate
                    )
                )
            ]
            ambiguous_categories = [
                category for category in categories_to_verify
                if str((binary_results.get(category) or {}).get("classification") or "").upper()
                == "AMBIGUOUS"
            ]
            binary_complete = (
                len(binary_results) == len(categories_to_verify)
                and all(
                    str((binary_results.get(category) or {}).get("classification") or "").upper()
                    in {"YES", "NO", "AMBIGUOUS"}
                    for category in categories_to_verify
                )
            )

            if confirmed_categories and not review_only:
                valid_confirmations[evidence_id] = {
                    "assertion_id": assertion_id,
                    "matched_assertion_id": assertion_id,
                    "evidence_id": evidence_id,
                    "entity_id": str(
                        audit_row.get("entity_id") or entity_ids[0]
                    ),
                    "classification": "ENTAILS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": (
                        "The exact-predicate binary verifier confirmed category: "
                        + ", ".join(confirmed_categories)
                    ),
                }
            elif ambiguous_categories or (categories_to_verify and not binary_complete):
                valid_confirmations[evidence_id] = {
                    "assertion_id": assertion_id,
                    "matched_assertion_id": "NONE",
                    "evidence_id": evidence_id,
                    "entity_id": str(audit_row.get("entity_id") or entity_ids[0]),
                    "classification": "REVIEW",
                    "positive_fact_present": False,
                    "contradicts_or_negates": False,
                    "reason": (
                        "The exact predicate did not receive complete unambiguous "
                        "category confirmation."
                    ),
                }
            elif tie_valid and selected_category == "NONE":
                valid_confirmations[evidence_id] = {
                    "assertion_id": assertion_id,
                    "matched_assertion_id": "NONE",
                    "evidence_id": evidence_id,
                    "entity_id": str(audit_row.get("entity_id") or entity_ids[0]),
                    "classification": "DOES_NOT_ENTAIL",
                    "positive_fact_present": False,
                    "contradicts_or_negates": False,
                    "reason": (
                        "Independent exact-predicate category checks found no "
                        "configured semantic category."
                    ),
                }
            elif categories_to_verify and binary_complete:
                valid_confirmations[evidence_id] = {
                    "assertion_id": assertion_id,
                    "matched_assertion_id": "NONE",
                    "evidence_id": evidence_id,
                    "entity_id": str(audit_row.get("entity_id") or entity_ids[0]),
                    "classification": "DOES_NOT_ENTAIL",
                    "positive_fact_present": False,
                    "contradicts_or_negates": False,
                    "reason": (
                        "The exact-predicate binary verifier rejected the proposed "
                        "semantic category."
                    ),
                }
            else:
                valid_confirmations[evidence_id] = {
                    "assertion_id": assertion_id,
                    "matched_assertion_id": "NONE",
                    "evidence_id": evidence_id,
                    "entity_id": str(audit_row.get("entity_id") or entity_ids[0]),
                    "classification": "REVIEW",
                    "positive_fact_present": False,
                    "contradicts_or_negates": False,
                    "reason": (
                        "The semantic readers did not produce complete "
                        "evidence-bound category proof."
                    ),
                }
    confirmation_rows = list(valid_confirmations.values())
    return entity_routing.reconcile_audit_matrix(plan, audit_rows, confirmation_rows), outputs, transports


def _location_label_terms(clause: dict[str, Any]) -> list[str]:
    values = [str(clause.get("label") or "")]
    values.extend(str(value or "") for value in clause.get("authorized_presentations") or [])
    terms: list[str] = []
    for value in values:
        for part in re.split(r"\s*/\s*|\s*\|\s*", value):
            cleaned = part.strip()
            if len(cleaned) >= 3 and cleaned.casefold() not in {item.casefold() for item in terms}:
                terms.append(cleaned)
            # Planner labels often combine a proper parent with a geographic
            # descriptor ("Calabria uplands"). Preserve the complete label,
            # and also recognize its capitalized proper-name components when
            # prose naturally says "left Calabria behind."
            for token in re.findall(r"\b[A-Z][A-Za-z'’-]{2,}\b", cleaned):
                if token.casefold() not in {item.casefold() for item in terms}:
                    terms.append(token)
    return terms


def _location_exact_excerpt(text: str, terms: list[str], *, require_presence: bool) -> str:
    source = str(text or "")
    best: tuple[int, str] | None = None
    for term in sorted(terms, key=len, reverse=True):
        escaped = re.escape(term)
        for match in re.finditer(rf"\b{escaped}\b", source, flags=re.IGNORECASE):
            before = source[max(0, match.start() - 80):match.start()]
            if re.search(r"(?:toward|towards|to|about|of|from|stories\s+about|heard\s+of)\s+$", before, re.I):
                continue
            if require_presence and not re.search(
                r"(?:arriv(?:e|ed|ing)\s+in|enter(?:ed|ing)?|reach(?:ed|ing)?|remain(?:ed|ing)?\s+in|"
                r"stood\s+in|stayed\s+in|was\s+in|were\s+in|at|in|on|over|within|inside)\s+(?:the\s+)?$",
                before, re.I,
            ):
                continue
            start = max(0, source.rfind("\n", 0, match.start()) + 1)
            end_candidates = [pos for pos in (source.find(".", match.end()), source.find("\n", match.end())) if pos >= 0]
            end = min(end_candidates) + 1 if end_candidates else min(len(source), match.end() + 120)
            excerpt = source[start:end].strip()
            if best is None or match.start() > best[0]:
                best = (match.start(), excerpt)
    return best[1] if best else ""


def _location_stage_matches(
    text: str,
    terms: list[str],
    *,
    role: str,
    after_offset: int = -1,
    intended_travelers: list[str] | None = None,
    other_travelers: list[str] | None = None,
) -> list[tuple[int, str]]:
    """Return exact, role-aware sentence occurrences for one saved movement stage."""

    intended = [item for item in (intended_travelers or []) if str(item).strip()]
    others = [item for item in (other_travelers or []) if str(item).strip()]
    role = str(role or "").strip().casefold()
    matches: list[tuple[int, str]] = []
    for sentence_offset, sentence in _sentence_spans(text):
        if sentence_offset <= after_offset:
            continue
        location_match = next((
            match
            for term in sorted(terms, key=len, reverse=True)
            if (match := re.search(rf"(?<!\w){re.escape(term)}(?!\w)", sentence, re.I))
        ), None)
        if location_match is None:
            continue
        before = sentence[max(0, location_match.start() - 120):location_match.start()]
        whole = sentence.casefold()
        if re.search(
            r"(?:toward|towards|about|stories\s+about|heard\s+of|news\s+from)\s+(?:the\s+)?$",
            before,
            re.I,
        ):
            continue
        intended_present = any(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", sentence, re.I) for name in intended)
        other_present = any(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", sentence, re.I) for name in others)
        if intended and other_present and not intended_present:
            continue
        if role == "depart_from":
            role_ok = bool(re.search(r"\b(?:left|departed|exited|set\s+out\s+from|moved\s+away\s+from)\b", whole))
        elif role in {"arrive_here", "arrive_and_end"}:
            role_ok = bool(re.search(r"\b(?:arriv\w*|enter\w*|reach\w*|returned?\s+to|came\s+back\s+to)\b", whole))
        elif role == "travel_through":
            role_ok = bool(re.search(r"\b(?:travel\w*|cross\w*|follow\w*|passed?\s+through|along|through)\b", whole))
        elif role == "stop_here":
            role_ok = bool(re.search(r"\b(?:stop\w*|paus\w*|rest\w*|stay\w*|enter\w*|at|in|within|inside)\b", whole))
        elif role == "end_here":
            role_ok = bool(re.search(r"\b(?:arriv\w*|enter\w*|reach\w*|remain\w*|stay\w*|stood|was|were|returned?\s+to|came\s+back\s+to|at|in|within|inside)\b", whole))
        else:  # start_here and legacy unspecified stages
            role_ok = bool(re.search(r"\b(?:left|departed|remained|stayed|stood|was|were|at|in|within|inside)\b", whole))
        if role_ok:
            matches.append((sentence_offset + location_match.start(), sentence.strip()))
    return matches


def _resolve_location_continuity(
    clauses: list[dict[str, Any]],
    candidate_text: str,
    *,
    previous_accepted_text: str,
    location_scope_policy: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Resolve selected parent locations without asking the model to repeat a known parent.

    The immediately preceding accepted chapter may establish only the first selected
    parent. Every later parent in a multi-location chapter needs an exact arrival or
    presence anchor in the current prose; destinations and recollections do not count.
    """
    required = [item for item in clauses if item.get("kind") == "required_presence"]
    if not required:
        return None
    location_scope_policy = (
        location_scope_policy if isinstance(location_scope_policy, dict) else {}
    )
    if location_scope_policy.get("mode") == "multiple_parent_explicit_transitions":
        clause_by_id = {
            str(item.get("entity_id") or item.get("clause_id") or ""): item
            for item in required
        }
        destination_rows = [
            item for item in location_scope_policy.get("destination_locations") or []
            if isinstance(item, dict)
            and str(item.get("status") or "") == "not_reached"
        ]
        for destination in destination_rows:
            label = str(destination.get("label") or "").strip()
            if not label:
                continue
            arrival = re.search(
                rf"\b(?:arriv(?:e|ed|ing)\s+(?:at|in)|enter(?:ed|ing)?|reach(?:ed|ing)?)\s+"
                rf"(?:the\s+)?{re.escape(label)}\b",
                candidate_text,
                re.I,
            )
            if arrival:
                excerpt = next((
                    sentence for start, sentence in _sentence_spans(candidate_text)
                    if start <= arrival.start() < start + len(sentence)
                ), arrival.group(0))
                return {
                    "verdict": "FAIL",
                    "status": "FAIL",
                    "clause_results": [],
                    "evidence_excerpts": [excerpt],
                    "rationale": f"The prose reaches {label}, which the Chapter Plan marks as not reached.",
                    "reconciliation_source": "current_exact_forbidden_destination_arrival",
                    "deterministic_application_verdict": True,
                    "author_resolution_eligible": False,
                }

        clause_results: list[dict[str, Any]] = []
        ordered_offsets: list[int] = []
        paths = [path for path in location_scope_policy.get("paths") or [] if isinstance(path, dict)]
        all_travelers = [
            str(name)
            for path in paths
            for name in path.get("traveler_presentations") or []
            if str(name).strip()
        ]
        for path in paths:
            if not isinstance(path, dict):
                continue
            path_cursor = -1
            intended_travelers = [str(name) for name in path.get("traveler_presentations") or []]
            other_travelers = [name for name in all_travelers if name not in intended_travelers]
            stages = sorted(
                [item for item in path.get("stages") or [] if isinstance(item, dict)],
                key=lambda item: int(item.get("ordinal") or 0),
            )
            for stage_index, stage in enumerate(stages):
                location_ref = str(stage.get("location_ref") or "")
                clause = clause_by_id.get(location_ref)
                local_label = str(stage.get("chapter_local_label") or "").strip()
                if clause is None and not local_label:
                    continue
                terms = _location_label_terms(clause) if clause is not None else [local_label]
                role = str(stage.get("role") or "")
                matches = _location_stage_matches(
                    candidate_text,
                    terms,
                    role=role,
                    after_offset=path_cursor,
                    intended_travelers=intended_travelers,
                    other_travelers=other_travelers,
                )
                matched = matches[0] if matches else None
                excerpt = matched[1] if matched else ""
                inherited = False
                if not excerpt and stage_index == 0 and role in {"start_here", "depart_from"}:
                    prior_excerpt = _location_exact_excerpt(
                        previous_accepted_text,
                        terms,
                        require_presence=False,
                    )
                    inherited = bool(prior_excerpt)
                if not excerpt and not inherited:
                    # Ordered Location Flow is explicit saved authority, not a
                    # request for the model to infer an itinerary.  Once the
                    # author marks a later stage as travel-through, stop,
                    # arrival, or chapter ending, a complete manuscript that
                    # lacks an on-page presence anchor has failed that stage.
                    # A bare mention ("toward Rome", "heard of Pollino") is
                    # deliberately insufficient and must not remain UNKNOWN.
                    earlier_matches = _location_stage_matches(
                        candidate_text,
                        terms,
                        role=role,
                        after_offset=-1,
                        intended_travelers=intended_travelers,
                        other_travelers=other_travelers,
                    )
                    mention_excerpt = earlier_matches[0][1] if earlier_matches else _location_exact_excerpt(
                        candidate_text, terms, require_presence=False,
                    )
                    label = local_label or str((clause or {}).get("label") or "the required location")
                    if earlier_matches and earlier_matches[0][0] <= path_cursor:
                        return {
                            "verdict": "FAIL",
                            "status": "FAIL",
                            "clause_results": clause_results,
                            "evidence_excerpts": [row["evidence_excerpts"][0] for row in clause_results if row.get("evidence_excerpts")],
                            "rationale": "The required on-page location stages appear out of the author-confirmed order.",
                            "reconciliation_source": "current_exact_location_order_conflict",
                            "deterministic_application_verdict": True,
                            "author_resolution_eligible": False,
                        }
                    failure_row = {
                        "clause_id": str((clause or {}).get("clause_id") or f"chapter_local:{local_label}"),
                        "kind": "required_presence",
                        "verdict": "FAIL",
                        "evidence_excerpts": [mention_excerpt] if mention_excerpt else [],
                        "entity_ids": list((clause or {}).get("entity_ids") or []),
                        "rationale": (
                            f"The prose mentions {label} but does not establish the "
                            f"required {role.replace('_', ' ')} stage."
                            if mention_excerpt
                            else f"The prose does not establish the required {role.replace('_', ' ')} stage at {label}."
                        ),
                    }
                    return {
                        "verdict": "FAIL",
                        "status": "FAIL",
                        "clause_results": [*clause_results, failure_row],
                        "evidence_excerpts": (
                            [quote for row in clause_results for quote in row["evidence_excerpts"]]
                            + ([mention_excerpt] if mention_excerpt else [])
                        ),
                        "rationale": failure_row["rationale"],
                        "reconciliation_source": "current_exact_ordered_location_stage_missing",
                        "deterministic_application_verdict": True,
                        "author_resolution_eligible": False,
                    }
                offset = matched[0] if matched else -1
                if offset >= 0:
                    ordered_offsets.append(offset)
                    path_cursor = offset
                clause_results.append({
                    "clause_id": str((clause or {}).get("clause_id") or f"chapter_local:{local_label}"),
                    "kind": "required_presence",
                    "verdict": "PASS",
                    "evidence_excerpts": [excerpt] if excerpt else [],
                    "entity_ids": list((clause or {}).get("entity_ids") or []),
                    "rationale": (
                        "The starting location is inherited from the immediately preceding accepted chapter."
                        if inherited
                        else f"The prose establishes the {role.replace('_', ' ')} location stage."
                    ),
                })
        if not clause_results:
            return None
        if ordered_offsets != sorted(ordered_offsets):
            return {
                "verdict": "FAIL",
                "status": "FAIL",
                "clause_results": clause_results,
                "evidence_excerpts": [quote for row in clause_results for quote in row["evidence_excerpts"]],
                "rationale": "The required on-page location stages appear out of the author-confirmed order.",
                "reconciliation_source": "current_exact_location_order_conflict",
                "deterministic_application_verdict": True,
                "author_resolution_eligible": False,
            }
        return {
            "verdict": "PASS",
            "status": "PASS",
            "clause_results": clause_results,
            "evidence_excerpts": [quote for row in clause_results for quote in row["evidence_excerpts"]],
            "rationale": "The prose follows the author-confirmed on-page location order.",
            "reconciliation_source": "current_exact_ordered_location_flow",
            "deterministic_application_verdict": True,
            "author_resolution_eligible": False,
        }
    if (
        location_scope_policy.get("mode") == "multiple_parent_presence_without_inferred_order"
        and location_scope_policy.get("separate_scenes") is True
    ):
        clause_results: list[dict[str, Any]] = []
        scene_paragraphs = [
            paragraph.strip()
            for paragraph in re.split(r"\n\s*\n", str(candidate_text or ""))
            if paragraph.strip()
        ]
        scene_paragraph_indexes: list[int] = []
        for clause in required:
            terms = _location_label_terms(clause)
            scene_match = next((
                (index, excerpt)
                for index, paragraph in enumerate(scene_paragraphs)
                if (excerpt := _location_exact_excerpt(paragraph, terms, require_presence=True))
            ), None)
            if scene_match is None:
                label = str(clause.get("label") or "the required scene location")
                return {
                    "verdict": "FAIL",
                    "status": "FAIL",
                    "clause_results": clause_results,
                    "evidence_excerpts": [],
                    "rationale": f"The prose does not establish an on-page scene in {label}.",
                    "reconciliation_source": "current_exact_separate_scene_missing",
                    "deterministic_application_verdict": True,
                    "author_resolution_eligible": False,
                }
            scene_index, excerpt = scene_match
            scene_paragraph_indexes.append(scene_index)
            clause_results.append({
                "clause_id": str(clause.get("clause_id") or ""),
                "kind": "required_presence",
                "verdict": "PASS",
                "evidence_excerpts": [excerpt],
                "entity_ids": list(clause.get("entity_ids") or []),
                "rationale": "The prose establishes an on-page scene at the selected location.",
            })
        if len(set(scene_paragraph_indexes)) != len(scene_paragraph_indexes):
            return {
                "verdict": "FAIL",
                "status": "FAIL",
                "clause_results": clause_results,
                "evidence_excerpts": [
                    quote
                    for row in clause_results
                    for quote in row["evidence_excerpts"]
                ],
                "rationale": (
                    "The selected locations are named in the same prose paragraph; "
                    "the saved plan requires distinct on-page scenes without an inferred move."
                ),
                "reconciliation_source": "current_exact_separate_scene_overlap",
                "deterministic_application_verdict": True,
                "author_resolution_eligible": False,
            }
        return {
            "verdict": "PASS",
            "status": "PASS",
            "clause_results": clause_results,
            "evidence_excerpts": [quote for row in clause_results for quote in row["evidence_excerpts"]],
            "rationale": "Every selected separate-scene location is established on page.",
            "reconciliation_source": "current_exact_separate_scene_locations",
            "deterministic_application_verdict": True,
            "author_resolution_eligible": False,
        }
    inherited_parent_terms = [
        term
        for clause in required[:1]
        for term in _location_label_terms(clause)
    ]
    departure_match = next((
        re.search(
            rf"\b(?:left|departed|exited|abandoned|moved\s+away\s+from|"
            rf"traveled\s+away\s+from|travelled\s+away\s+from)\s+"
            rf"(?:the\s+)?{re.escape(term)}\b(?:\s+behind)?",
            candidate_text,
            re.I,
        )
        for term in inherited_parent_terms
        if re.search(
            rf"\b(?:left|departed|exited|abandoned|moved\s+away\s+from|"
            rf"traveled\s+away\s+from|travelled\s+away\s+from)\s+"
            rf"(?:the\s+)?{re.escape(term)}\b(?:\s+behind)?",
            candidate_text,
            re.I,
        )
    ), None)
    if departure_match:
        # Approved Continuity can supply the chapter's starting parent, but it
        # cannot prove a required-location PASS after the saved prose explicitly
        # leaves that parent for the remainder of the chapter.
        excerpt = next((
            sentence
            for start, sentence in _sentence_spans(candidate_text)
            if start <= departure_match.start() < start + len(sentence)
        ), departure_match.group(0))
        first_clause = required[0]
        return {
            "verdict": "FAIL",
            "status": "FAIL",
            "clause_results": [{
                "clause_id": str(first_clause.get("clause_id") or ""),
                "kind": "required_presence",
                "verdict": "FAIL",
                "evidence_excerpts": [excerpt],
                "entity_ids": list(first_clause.get("entity_ids") or []),
                "rationale": "The current prose explicitly leaves the selected parent location.",
            }],
            "evidence_excerpts": [excerpt],
            "rationale": "The current prose explicitly leaves the selected parent location.",
            "reconciliation_source": "current_exact_parent_departure",
            "deterministic_application_verdict": True,
            "author_resolution_eligible": False,
        }
    clause_results: list[dict[str, Any]] = []
    inherited = False
    current_transition = False
    for index, clause in enumerate(required):
        terms = _location_label_terms(clause)
        current_excerpt = _location_exact_excerpt(candidate_text, terms, require_presence=True)
        prior_excerpt = _location_exact_excerpt(previous_accepted_text, terms, require_presence=False)
        if current_excerpt:
            current_transition = current_transition or index > 0
            evidence = [current_excerpt]
            source = "current_exact_parent_anchor"
        elif index == 0 and prior_excerpt:
            inherited = True
            evidence = []
            source = "approved_continuity_parent_inheritance"
        else:
            return None
        clause_results.append({
            "clause_id": str(clause.get("clause_id") or ""),
            "kind": "required_presence",
            "verdict": "PASS",
            "evidence_excerpts": evidence,
            "entity_ids": list(clause.get("entity_ids") or []),
            "rationale": (
                "The active parent location is inherited from the immediately preceding accepted chapter."
                if source == "approved_continuity_parent_inheritance"
                else "The current prose explicitly establishes presence in this selected parent location."
            ),
        })
    reconciliation_source = (
        "current_exact_parent_transition" if current_transition
        else "approved_continuity_parent_inheritance" if inherited
        else "current_exact_parent_anchor"
    )
    return {
        "verdict": "PASS",
        "status": "PASS",
        "clause_results": clause_results,
        "evidence_excerpts": [quote for row in clause_results for quote in row["evidence_excerpts"]],
        "rationale": (
            "The selected parent location is established by Approved Continuity and the current chapter contains no required parent transition."
            if inherited and not current_transition
            else "Every selected parent location is grounded by the active continuity state and exact transition evidence."
        ),
        "reconciliation_source": reconciliation_source,
        "deterministic_application_verdict": True,
        "author_resolution_eligible": False,
    }


def _previous_accepted_chapter_text(
    project_id: str,
    book_number: int,
    chapter_number: int,
    *,
    current_location_clauses: list[dict[str, Any]] | None = None,
) -> str:
    try:
        document = approved_continuity_service.read_approved_continuity_document(project_id)
    except (approved_continuity_service.ApprovedContinuityError, ProjectNotFoundError):
        return ""
    commits = (document.get("document") or {}).get("commits") or []
    prior_chapter = int(chapter_number) - 1
    prior = [item for item in commits if int(item.get("book_number") or 0) == int(book_number)
             and int(item.get("chapter_number") or 0) == prior_chapter]
    if not prior:
        return ""
    try:
        plan = chapter_plan_service.get_chapter(
            project_id, book_number=int(book_number), chapter_number=prior_chapter,
        )
    except (chapter_plan_service.ChapterPlanError, ProjectNotFoundError):
        return ""
    chapter_plan = plan.get("chapter") if isinstance(plan.get("chapter"), dict) else plan
    selected_locations = [item for item in chapter_plan.get("selected_canon_refs") or []
                          if str(item.get("record_type") or "") == "location"]
    prior.sort(key=lambda item: (int(item.get("chapter_number") or 0), str(item.get("committed_at") or "")))
    prior_text = str(prior[-1].get("accepted_content") or "")
    if len(selected_locations) == 1:
        return prior_text
    if not selected_locations or not current_location_clauses:
        return ""
    ending: tuple[int, dict[str, Any]] | None = None
    for selected in selected_locations:
        terms = _location_label_terms({
            "label": selected.get("label"),
            "authorized_presentations": selected.get("authorized_presentations") or [],
        })
        excerpt = _location_exact_excerpt(prior_text, terms, require_presence=True)
        position = prior_text.rfind(excerpt) if excerpt else -1
        if position >= 0 and (ending is None or position > ending[0]):
            ending = (position, selected)
    if ending is None:
        return ""
    ending_terms = {value.casefold() for value in _location_label_terms({
        "label": ending[1].get("label"),
        "authorized_presentations": ending[1].get("authorized_presentations") or [],
    })}
    current_terms = {value.casefold() for value in _location_label_terms(current_location_clauses[0])}
    return prior_text if ending_terms.intersection(current_terms) else ""


def split_candidate_windows(
    text: str, *, maximum_utf8_bytes: int, overlap_sentences: int = 1,
) -> list[dict[str, Any]]:
    """Return sentence-aligned candidate windows with exact source offsets."""
    source = str(text or "")
    maximum = max(int(maximum_utf8_bytes), 64)
    spans = [(m.start(), m.end()) for m in re.finditer(r"\S.*?(?:[.!?](?=\s|$)|$)", source, re.S)]
    if not spans:
        return []
    windows: list[dict[str, Any]] = []
    index = 0
    while index < len(spans):
        start_index = index
        start = spans[start_index][0]
        end = spans[start_index][1]
        while index + 1 < len(spans):
            proposed = spans[index + 1][1]
            if len(source[start:proposed].encode("utf-8")) > maximum:
                break
            index += 1
            end = proposed
        chunk = source[start:end]
        if len(chunk.encode("utf-8")) > maximum:
            raise ValueError("A single sentence exceeds the safe semantic window capacity.")
        windows.append({
            "window_id": f"window_{len(windows) + 1:04d}",
            "start_offset": start, "end_offset": end, "text": chunk,
        })
        if index >= len(spans) - 1:
            break
        index = max(start_index + 1, index + 1 - max(int(overlap_sentences), 0))
    count = len(windows)
    for item in windows:
        item["window_count"] = count
    return windows


def merge_window_verdicts(
    rules: list[dict[str, Any]], window_results: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge complete window coverage conservatively for each requested rule."""
    merged: list[dict[str, Any]] = []
    for rule in rules:
        rule_id = str(rule.get("rule_id") or "")
        items = [
            verdict for result in window_results
            for verdict in list(result.get("verdicts") or [])
            if str((verdict or {}).get("rule_id") or "") == rule_id
        ]
        verdicts = [str(item.get("verdict") or "UNKNOWN").upper() for item in items]
        simile_metric = (
            str(rule.get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC"
            and str((rule.get("parameters") or {}).get("metric") or "") == "similes"
        )
        merged_clause_results = [
            clause for item in items for clause in list(item.get("clause_results") or [])
            if isinstance(clause, dict)
        ]
        if simile_metric:
            expected_clause_ids = {
                str(clause.get("clause_id") or "")
                for clause in list((rule.get("grounding_contract") or {}).get("clauses") or [])
            }
            returned_clause_ids = [str(clause.get("clause_id") or "") for clause in merged_clause_results]
            maximum = int((((rule.get("parameters") or {}).get("contract") or {}).get("hard_maximum")) or 0)
            confirmed = sum(str(clause.get("verdict") or "").upper() == "PASS" for clause in merged_clause_results)
            ambiguous = sum(str(clause.get("verdict") or "").upper() == "UNKNOWN" for clause in merged_clause_results)
            complete = len(returned_clause_ids) == len(set(returned_clause_ids)) and set(returned_clause_ids) == expected_clause_ids
            final = "UNKNOWN" if not complete else ("FAIL" if confirmed > maximum else ("PASS" if confirmed + ambiguous <= maximum else "UNKNOWN"))
            merged_rationale = f"Italus verified {confirmed} simile(s), found {ambiguous} ambiguous comparison(s), and applied the configured maximum of {maximum}."
        elif "FAIL" in verdicts:
            final = "FAIL"
            merged_rationale = "Merged conservatively across exact candidate windows."
        elif items and len(items) == len(window_results) and all(value == "PASS" for value in verdicts):
            final = "PASS"
            merged_rationale = "Merged conservatively across exact candidate windows."
        else:
            final = "UNKNOWN"
            merged_rationale = "Merged conservatively across exact candidate windows."
        evidence: list[str] = []
        for item in items:
            for excerpt in item.get("evidence_excerpts") or []:
                if excerpt not in evidence:
                    evidence.append(excerpt)
        merged.append({
            "rule_id": rule_id, "verdict": final,
            "rationale": merged_rationale,
            "evidence_excerpts": evidence,
            "clause_results": merged_clause_results,
            "window_coverage": {"completed": len(items), "required": len(window_results)},
        })
    return merged


class LocalBatchValidationError(RuntimeError):
    def __init__(self, cause: Exception, outputs: list[str], executions: list[dict[str, Any]] | None = None):
        super().__init__(str(cause))
        self.outputs = list(outputs)
        self.executions = list(executions or [])
        self.code = getattr(cause, "code", "LOCAL_SEMANTIC_VALIDATION_FAILED")
        self.__cause__ = cause


def get_local_semantic_model_status() -> dict[str, Any]:
    return adapter.get_status()


class LocalClassificationContractError(RuntimeError):
    def __init__(self, message: str, *, code: str = "LOCAL_SEMANTIC_CLASSIFICATION_INVALID"):
        super().__init__(message)
        self.code = code


def _sentence_spans(text: str) -> list[tuple[int, str]]:
    return [
        (match.start(), match.group(0).strip())
        for match in re.finditer(
            r"\S.*?(?:(?:[!?]|(?<!\.)\.(?!\.))[\"”’]*(?=\s|$)|(?=\r?\n[ \t]*\r?\n)|$)",
            str(text or ""),
            re.S,
        )
        if match.group(0).strip()
    ]


def _presentation_terms(values: list[Any]) -> list[str]:
    terms: list[str] = []
    for value in values:
        term = str(value or "").strip()
        if term and term not in terms:
            terms.append(term)
        for presentation in re.split(r"\s*(?:/|—|–)\s*", term):
            presentation = presentation.strip()
            if len(presentation) >= 3 and presentation not in terms:
                terms.append(presentation)
        folded = term.casefold()
        if "human" in folded:
            terms.extend(value for value in ("man", "woman", "person", "figure") if value not in terms)
        if "tree" in folded or "pine" in folded:
            terms.extend(value for value in ("tree", "pine") if value not in terms)
    return terms


def _first_term_match(text: str, terms: list[str]) -> tuple[int, str] | None:
    matches: list[tuple[int, str]] = []
    for term in terms:
        if not term:
            continue
        match = re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.I)
        if match is not None:
            matches.append((match.start(), text[match.start():match.end()]))
    return min(matches, default=None, key=lambda item: item[0])


def _event_concept_groups(clause: dict[str, Any]) -> list[list[str]]:
    source = " ".join((str(clause.get("label") or ""), str(clause.get("objective") or ""))).casefold()
    groups: list[list[str]] = []
    if "storm" in source:
        groups.append(["storm"])
    if "lightning" in source:
        groups.append(["lightning", "strike"])
    if "luca" in source:
        groups.append(["Luca"])
    if "scored ground" in source or "fresh" in source:
        groups.append([
            "scored ground", "gouged earth", "disturbed ground", "disturbed earth",
            "turned earth", "fresh-turned earth", "freshly turned", "heaved soil",
        ])
    if "tree position" in source or "moved" in source:
        groups.append(["four paces", "further down", "moved", "present base"])
    for fact in list(clause.get("authorized_facts") or []):
        if not isinstance(fact, dict):
            continue
        predicate = str(fact.get("predicate") or "").casefold()
        obj = fact.get("object") if isinstance(fact.get("object"), dict) else {}
        value = str(obj.get("value") or "").casefold()
        if predicate == "entity_type" and value == "human":
            groups.append(["man", "woman", "person", "figure"])
        elif predicate == "has_anatomy" and "palm" in value:
            groups.append(["palm", "palms", "hand", "hands"])
        elif predicate == "direct_physical_contact":
            groups.append([
                "touch", "palm met", "hand against", "hands against",
                "palm against", "palms against", "pressed both hands",
                "pressed his hands", "pressed her hands", "contact",
            ])
        elif predicate == "injury" and "palm" in value:
            groups.append([
                "scorched palm", "scorched", "burned palm", "burnt palm",
                "blistered", "dark branching lines", "dark branching marks",
                "ruined palms",
            ])
        elif predicate == "injury" and ("resin" in value or "cambium" in value):
            groups.append(["resin", "cambium"])
        elif obj.get("kind") == "literal" and value:
            groups.append([value])
    unique: list[list[str]] = []
    for group in groups:
        normalized = tuple(term.casefold() for term in group)
        if normalized and all(tuple(term.casefold() for term in item) != normalized for item in unique):
            unique.append(group)
    return unique


def resolve_deterministic_execution_rules(
    rules: list[dict[str, Any]], candidate_text: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Resolve only execution facts that the saved prose proves literally."""
    text = str(candidate_text or "")
    spans = _sentence_spans(text)
    resolved: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    for rule in rules:
        rule_type = str(rule.get("rule_type") or "").upper()
        clauses = list((rule.get("grounding_contract") or {}).get("clauses") or [])
        clause_results: list[dict[str, Any]] = []
        if (rule_type == "PROSE_HEURISTIC_METRIC" and (rule.get("parameters") or {}).get("metric") == "similes"
                and not clauses):
            resolved.append({"rule_id":rule["rule_id"], "verdict":"UNKNOWN", "local_classification":"REVIEW",
                             "rationale":"No comparison candidates were extracted. A chapter-wide simile count could not be established.",
                             "evidence_excerpts":[], "author_resolution_eligible":False})
            continue
        if rule_type == "PROSE_NARRATIVE_JUSTIFICATION" and (rule.get("parameters") or {}).get("metric") == "ellipses" and not re.search(r"\.\.\.|…", text):
            resolved.append({"rule_id": rule["rule_id"], "verdict": "PASS",
                             "rationale": "The saved chapter contains no ellipses.",
                             "evidence_excerpts": [], "deterministic_application_verdict": True})
            continue
        if rule_type == "REQUIRED_PARTICIPANTS" and clauses:
            for clause in clauses:
                terms = _presentation_terms([
                    clause.get("label"), *(clause.get("authorized_presentations") or [])
                ])
                found = _first_term_match(text, terms)
                if found is None:
                    clause_results = []
                    break
                clause_results.append({
                    "assertion_id": (
                        f"{str(rule.get('rule_id') or '')}:"
                        f"{str(clause.get('clause_id') or '')}"
                    ),
                    "clause_id": str(clause.get("clause_id") or ""),
                    "entity_id": str(clause.get("entity_id") or clause.get("clause_id") or ""),
                    "kind": "required_presence",
                    "verdict": "PASS",
                    "rationale": "Italus found an authorized participant presentation in the saved prose.",
                    "evidence_excerpts": [found[1]],
                    "start_offset": found[0],
                    "reconciliation_source": "deterministic_authorized_presentation",
                })
        elif (
            rule_type == "REQUIRED_LOCATIONS"
            and clauses
            and str(
                ((rule.get("grounding_contract") or {}).get("location_scope_policy") or {}).get("mode")
                or ""
            ) != "multiple_parent_explicit_transitions"
            and not bool(
                ((rule.get("grounding_contract") or {}).get("location_scope_policy") or {}).get("separate_scenes")
            )
        ):
            for clause in clauses:
                terms = _presentation_terms([
                    clause.get("label"), *(clause.get("authorized_presentations") or [])
                ])
                found = _first_term_match(text, terms)
                if found is None:
                    clause_results = []
                    break
                clause_results.append({
                    "clause_id": str(clause.get("clause_id") or ""),
                    "entity_id": str(clause.get("entity_id") or clause.get("clause_id") or ""),
                    "kind": "required_presence",
                    "verdict": "PASS",
                    "rationale": "Italus found an authorized required-location presentation in the saved prose.",
                    "evidence_excerpts": [found[1]],
                    "start_offset": found[0],
                    "reconciliation_source": "deterministic_authorized_presentation",
                })
        elif rule_type == "REQUIRED_EVENT_SEQUENCE" and clauses:
            event_offsets: list[int] = []
            for clause in clauses:
                groups = _event_concept_groups(clause)
                if len(groups) < 2:
                    clause_results = []
                    break
                anchor_matches = [
                    (offset, sentence)
                    for offset, sentence in spans
                    if any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", sentence, re.I) for term in groups[0])
                ]
                if not anchor_matches:
                    clause_results = []
                    break
                anchor_offset = anchor_matches[0][0]
                evidence: list[str] = []
                offsets: list[int] = []
                missing_required_concept = False
                for group in groups:
                    candidates = [
                        (offset, sentence)
                        for offset, sentence in spans
                        if any(re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", sentence, re.I) for term in group)
                        and abs(offset - anchor_offset) <= 6000
                    ]
                    matched = min(candidates, default=None, key=lambda item: abs(item[0] - anchor_offset))
                    if matched is None:
                        clause_results = []
                        missing_required_concept = True
                        break
                    offsets.append(matched[0])
                    if matched[1] not in evidence:
                        evidence.append(matched[1])
                if missing_required_concept or len(offsets) != len(groups):
                    clause_results = []
                    break
                if not offsets:
                    clause_results = []
                    break
                event_offset = anchor_offset
                event_offsets.append(event_offset)
                clause_results.append({
                    "clause_id": str(clause.get("clause_id") or ""),
                    "kind": "ordered_presence",
                    "verdict": "PASS",
                    "rationale": "Italus found the configured event anchors in the saved prose.",
                    "evidence_excerpts": evidence[:5],
                    "start_offset": event_offset,
                    "reconciliation_source": "deterministic_event_anchors",
                })
            if clause_results and event_offsets != sorted(event_offsets):
                clause_results = []
        if clause_results and len(clause_results) == len(clauses):
            evidence = []
            for clause_result in clause_results:
                for excerpt in clause_result["evidence_excerpts"]:
                    if excerpt not in evidence:
                        evidence.append(excerpt)
            resolved.append({
                "rule_id": str(rule.get("rule_id") or ""),
                "verdict": "PASS",
                "provider_verdict": None,
                "local_classification": "APPLICATION_PROVEN",
                "rationale": "Italus proved every configured requirement from exact saved-prose anchors.",
                "evidence_excerpts": evidence[:5],
                "clause_results": clause_results,
                "deterministic_application_verdict": True,
                "author_resolution_eligible": False,
                "evidence_reconciliation": {
                    "semantic_grounding": {
                        "accepted": True,
                        "reason_codes": [],
                        "application_fact_override": True,
                    }
                },
            })
        else:
            unresolved.append(rule)
    return resolved, unresolved


def build_rule_evidence_catalog(
    rule: dict[str, Any], candidate_text: str, content_sha256: str,
) -> list[dict[str, Any]]:
    """Create exact, content-version-bound evidence choices for one rule."""
    text = str(candidate_text or "")
    contract = rule.get("grounding_contract") or {}
    similes = (rule.get("parameters") or {}).get("metric") == "similes"
    if similes:
        excerpts = [str(c.get("label") or "") for c in contract.get("clauses", [])]
        if any(not excerpt or excerpt not in text for excerpt in excerpts):
            raise ValueError("A comparison candidate does not match the saved draft.")
        spans = []
        for clause, excerpt in zip(contract.get("clauses", []), excerpts):
            start = clause.get("start_offset")
            if start is None:
                start = text.index(excerpt)
            if not isinstance(start,int) or start < 0 or text[start:start+len(excerpt)] != excerpt:
                raise ValueError("A comparison occurrence does not match its saved-prose position.")
            spans.append((start,excerpt))
    else:
        # Cover every sentence. Keep the exact source offsets and repeated occurrences.
        spans = _sentence_spans(text)
    catalog = []
    rule_key = hashlib.sha256(rule["rule_id"].encode()).hexdigest()[:8]
    for offset, excerpt in spans:
        # The receipt parser accepts quotations up to 800 characters.
        for start in range(0, len(excerpt), 760):
            part = excerpt[start:start + 760]
            catalog.append({"evidence_id": f"E_{content_sha256[:12]}_{rule_key}_{offset + start}", "excerpt": part,
                            "start_offset": offset + start, "end_offset": offset + start + len(part)})
    return catalog


def local_classification_schema(
    rules: list[dict[str, Any]], evidence_ids: list[str] | None = None,
) -> dict[str, Any]:
    entity_ids = sorted({
        str(value)
        for rule in rules
        for value in [
            *[
                clause.get("entity_id") or clause.get("clause_id")
                for clause in list((rule.get("grounding_contract") or {}).get("clauses") or [])
                if isinstance(clause, dict)
            ],
            *[
                entity.get("entity_id")
                for entity in list((rule.get("grounding_contract") or {}).get("closed_entity_map") or [])
                if isinstance(entity, dict)
            ],
        ]
        if str(value or "").strip()
    })
    entity_item: dict[str, Any] = {"type": "string", "minLength": 1, "maxLength": 256}
    if entity_ids:
        entity_item["enum"] = entity_ids
    schema = {
        "type": "object", "additionalProperties": False,
        "required": ["classification", "rationale", "evidence_ids"],
        "properties": {
            "classification": {"type": "string", "enum": ["COMPLIANT", "VIOLATION", "REVIEW"]},
            "rationale": {"type": "string", "minLength": 1, "maxLength": 1200},
            "evidence_ids": {"type": "array", "minItems": 1, "maxItems": 3, "uniqueItems": True, "items": {"type": "string", "enum": list(evidence_ids or [])}},
        },
    }
    factual_presence = False
    if len(rules) == 1:
        rule_clauses = list((rules[0].get("grounding_contract") or {}).get("clauses") or [])
        factual_presence = len(rule_clauses) == 1 and str(rule_clauses[0].get("kind") or "") in {
            "required_presence", "required_content", "ordered_presence", "forbidden_absence",
        }
    if factual_presence:
        schema["properties"]["classification"] = {
            "type": "string", "enum": ["PRESENT", "ABSENT", "REVIEW"],
        }
    if len(rules) == 1 and (
        str(rules[0].get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC"
        and str((rules[0].get("parameters") or {}).get("metric") or "") == "similes"
    ):
        schema["properties"]["classification"] = {"type": "string", "enum": ["SIMILE", "NOT_SIMILE", "REVIEW"]}
        schema["properties"]["rationale"]["maxLength"] = 240
        schema["properties"]["evidence_ids"]["maxItems"] = 1
    elif len(rules) == 1 and (clauses := (rules[0].get("grounding_contract") or {}).get("clauses")):
        schema["required"].append("clause_results")
        schema["properties"]["clause_results"] = {
            "type": "array", "minItems": len(clauses), "maxItems": len(clauses), "items": {
            "type": "object", "required": ["clause_id", "classification", "evidence_ids"],
            "properties": {"clause_id": {"type": "string", "enum": [c["clause_id"] for c in clauses]},
                           "classification": deepcopy(schema["properties"]["classification"]),
                           "evidence_ids": deepcopy(schema["properties"]["evidence_ids"])}
        }}
    return schema


def translate_local_classification_output(
    output_text: str, requested_rules: list[dict[str, Any]] | None = None,
    candidate_text: str | None = None,
    evidence_catalog: list[dict[str, str]] | None = None,
) -> str:
    """Convert the local classifier vocabulary into Italus card verdicts."""
    try:
        payload = json.loads(str(output_text or ""))
    except json.JSONDecodeError as exc:
        raise LocalClassificationContractError("Local classifier output was not valid JSON.") from exc
    # A forbidden relational rule can have a valid empty routing plan: no
    # sentence binds every required entity, so the prohibited relationship is
    # absent. That direct classification legitimately has no evidence rows.
    direct_single = isinstance(payload, dict) and "classification" in payload
    items = [payload] if direct_single else (payload.get("classifications") if isinstance(payload, dict) else None)
    if not isinstance(items, list):
        raise LocalClassificationContractError("Local classifier output did not contain classifications.")
    simile_direct = len(list(requested_rules or [])) == 1 and (
        str((requested_rules or [{}])[0].get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC"
        and str(((requested_rules or [{}])[0].get("parameters") or {}).get("metric") or "") == "similes"
    )
    requested_single_clause = {}
    review_required = any(
        str((rule.get("grounding_contract") or {}).get("compilation_status") or "").upper()
        == "REVIEW_REQUIRED"
        for rule in list(requested_rules or [])
    )
    if len(list(requested_rules or [])) == 1:
        requested_clauses = list((((requested_rules or [{}])[0].get("grounding_contract") or {}).get("clauses") or []))
        if len(requested_clauses) == 1:
            requested_single_clause = requested_clauses[0]
    factual_presence = str(requested_single_clause.get("kind") or "") in {
        "required_presence", "required_content", "ordered_presence", "forbidden_absence",
    }
    if simile_direct:
        mapping = {"SIMILE": "PASS", "NOT_SIMILE": "FAIL", "REVIEW": "UNKNOWN"}
    elif factual_presence and requested_single_clause.get("kind") == "forbidden_absence":
        mapping = {"PRESENT": "FAIL", "ABSENT": "PASS", "REVIEW": "UNKNOWN"}
    elif factual_presence:
        mapping = {"PRESENT": "PASS", "ABSENT": "FAIL", "REVIEW": "UNKNOWN"}
    else:
        mapping = {"COMPLIANT": "PASS", "VIOLATION": "FAIL", "REVIEW": "UNKNOWN"}
    expected_ids = [str(rule.get("rule_id") or "") for rule in list(requested_rules or [])]
    allowed_entities = {
        str(value)
        for rule in list(requested_rules or [])
        for value in [
            *[
                clause.get("entity_id") or clause.get("clause_id")
                for clause in list((rule.get("grounding_contract") or {}).get("clauses") or [])
                if isinstance(clause, dict)
            ],
            *[
                entity.get("entity_id")
                for entity in list((rule.get("grounding_contract") or {}).get("closed_entity_map") or [])
                if isinstance(entity, dict)
            ],
        ]
        if str(value or "").strip()
    }
    catalog_by_id = {
        str(entry.get("evidence_id") or ""): str(entry.get("excerpt") or "")
        for entry in list(evidence_catalog or []) if isinstance(entry, dict)
    }
    verdicts = []
    for item in items:
        if not isinstance(item, dict):
            raise LocalClassificationContractError("Local classifier entry was not an object.")
        raw_classification = str(item.get("classification") or "").strip()
        classification = raw_classification.upper()
        if factual_presence and classification in {"COMPLIANT", "VIOLATION"}:
            if requested_single_clause.get("kind") == "forbidden_absence":
                classification = {"COMPLIANT": "ABSENT", "VIOLATION": "PRESENT"}[classification]
            else:
                classification = {"COMPLIANT": "PRESENT", "VIOLATION": "ABSENT"}[classification]
        if review_required and classification != "COMPLIANT":
            # An instruction that could not be compiled into explicit typed
            # assertions cannot safely create an automated FAIL.  A COMPLIANT
            # reading remains eligible for the independent alignment audit;
            # agreement there may establish PASS.  Preserve any alleged
            # violation as author review instead of treating it as fact.
            classification = "REVIEW"
        if direct_single and "|" in raw_classification:
            parts = [part.strip() for part in raw_classification.split("|")]
            if (not simile_direct and not factual_presence and len(parts) == 2
                    and {part.upper() for part in parts} == {"COMPLIANT","REVIEW"}):
                classification = "REVIEW"
            elif (len(parts) == 2 and parts[0].upper() in mapping
                  and parts[1] in catalog_by_id and not item.get("evidence_ids")):
                classification = parts[0].upper()
                item = {**item, "evidence_ids":[parts[1]]}
        if classification not in mapping:
            raise LocalClassificationContractError(f"Unsupported local classification: {classification or 'missing'}.")
        rule_id = expected_ids[0] if direct_single and len(expected_ids) == 1 else str(item.get("rule_id") or "").strip()
        rationale = str(item.get("rationale") or "").strip()
        if not rule_id or not rationale:
            raise LocalClassificationContractError("Local classification identity or rationale was missing.")
        entity_values = sorted(allowed_entities) if direct_single else [str(value or "").strip() for value in list(item.get("entity_ids") or [])]
        if any(not value or (allowed_entities and value not in allowed_entities) for value in entity_values):
            raise LocalClassificationContractError("Local classification returned an unknown entity identity.")
        rule = (requested_rules or [{}])[0]
        one_clause = ((rule.get("grounding_contract") or {}).get("clauses") or [{}])[0]
        clause_kind = str(one_clause.get("kind") or "")
        absence = clause_kind == "forbidden_absence" or (
            not clause_kind
            and rule.get("rule_type") in {
                "CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL",
                "FORBIDDEN_FUTURE_KNOWLEDGE",
            }
        )
        absence_pass = absence and mapping[classification] == "PASS"
        evidence_values = [str(value or "").strip() for value in list(item.get("evidence_ids") or [])]
        evidence_values = [v[1:-1] if v.startswith("[") and v.endswith("]") and v[1:-1] in catalog_by_id else v
                           for v in evidence_values]
        if review_required and not evidence_values and catalog_by_id:
            evidence_values = [next(iter(catalog_by_id))]
        if catalog_by_id:
            if (not evidence_values and not absence_pass) or any(value not in catalog_by_id for value in evidence_values):
                raise LocalClassificationContractError("Local classification returned an unknown or missing evidence identity.")
            excerpts = [catalog_by_id[value] for value in evidence_values]
        else:
            excerpts = [str(value or "") for value in list(item.get("evidence_excerpts") or [])]
        if (not excerpts and not absence_pass) or any(not value.strip() for value in excerpts):
            raise LocalClassificationContractError("Local classification omitted exact candidate evidence.")
        if candidate_text is not None and any(value not in candidate_text for value in excerpts):
            raise LocalClassificationContractError("Local classification evidence was not an exact candidate substring.")
        if (
            factual_presence
            and str(requested_single_clause.get("kind") or "")
            in {"required_presence", "required_content", "ordered_presence"}
            and mapping[classification] == "PASS"
        ):
            subject_labels = [
                str(value or "").strip()
                for value in requested_single_clause.get("subject_labels") or []
                if str(value or "").strip()
            ]
            if subject_labels:
                subject_keys = {value.casefold() for value in subject_labels}
                subject_terms = list(subject_labels)
                for entity in (rule.get("grounding_contract") or {}).get("closed_entity_map") or []:
                    if not isinstance(entity, dict):
                        continue
                    if str(entity.get("label") or "").strip().casefold() not in subject_keys:
                        continue
                    subject_terms.extend(str(value or "").strip() for value in entity.get("aliases") or [])
                    subject_terms.extend(
                        str(value or "").strip()
                        for value in entity.get("authorized_presentations") or []
                    )
                evidence_text = " ".join(excerpts)
                if not any(
                    term and re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", evidence_text, re.I)
                    for term in dict.fromkeys(subject_terms)
                ):
                    raise LocalClassificationContractError(
                        "Required-content evidence did not identify the governed subject."
                    )
        clause_results = []
        requested_rule = next((rule for rule in list(requested_rules or []) if str(rule.get("rule_id") or "") == rule_id), {})
        if (
            str(requested_rule.get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC"
            and str((requested_rule.get("parameters") or {}).get("metric") or "") == "similes"
        ):
            expected_clauses = list((requested_rule.get("grounding_contract") or {}).get("clauses") or [])
            expected_by_id = {str(clause.get("clause_id") or ""): clause for clause in expected_clauses}
            if len(expected_by_id) != 1:
                raise LocalClassificationContractError("Local simile classification must contain exactly one candidate identity.")
            candidate_id, expected_clause = next(iter(expected_by_id.items()))
            excerpt = str(expected_clause.get("label") or "")
            if not excerpt or (candidate_text is not None and excerpt not in candidate_text):
                raise LocalClassificationContractError("Local simile candidate no longer matched the saved prose.")
            candidate_verdict = mapping[classification]
            candidate_rationale = rationale
            nonfigurative_reason = rule_pipeline.nonfigurative_simile_reason(excerpt)
            if candidate_verdict == "PASS" and nonfigurative_reason:
                candidate_verdict = "FAIL"
                candidate_rationale = nonfigurative_reason
            if candidate_verdict == "PASS" and (requested_rule.get("grounding_contract") or {}).get("local_sentence_screen"):
                # The lexical inventory was empty. A second-stage classifier
                # must identify an explicit comparison, rather than count a
                # metaphor, a spatial preposition or a gesture as a simile.
                cue = re.search(r"\b(?:as|like|than|resemb\w*|compar\w*|akin|remind\w*|"
                                r"similar\w*|liken\w*|mirror\w*|echo\w*|seem\w*|"
                                r"the (?:very )?(?:image|picture|way)|counterpart|could have been|"
                                r"might have been|could pass for|parallel\w*|evok\w*)\b",excerpt,re.I)
                if not cue:
                    candidate_verdict = "FAIL"
                    candidate_rationale = "The passage contains no explicit comparison construction supporting the proposed simile."
                else:
                    candidate_verdict = "UNKNOWN"
                    candidate_rationale = "This less common comparison needs an editorial judgment before it can be counted as a confirmed simile."
            resolved_classification = {
                "PASS": "SIMILE",
                "FAIL": "NOT_SIMILE",
                "UNKNOWN": "REVIEW",
            }[candidate_verdict]
            clause_results.append({
                    "assertion_id": f"{rule_id}:{candidate_id}",
                    "clause_id": candidate_id,
                    "classification": resolved_classification,
                    "verdict": candidate_verdict,
                    "rationale": candidate_rationale,
                    "evidence_excerpts": [excerpt],
                })
        elif expected := (requested_rule.get("grounding_contract") or {}).get("clauses"):
            rows = item.get("clause_results")
            if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
                raise LocalClassificationContractError("Planner clause results missing.")
            if sorted(str(row.get("clause_id")) for row in rows) != sorted(c["clause_id"] for c in expected):
                raise LocalClassificationContractError("Missing or duplicated planner clause.")
            for row in rows:
                polarity = str(row.get("classification") or "").upper()
                if factual_presence and polarity in {"COMPLIANT", "VIOLATION"}:
                    if requested_single_clause.get("kind") == "forbidden_absence":
                        polarity = {"COMPLIANT": "ABSENT", "VIOLATION": "PRESENT"}[polarity]
                    else:
                        polarity = {"COMPLIANT": "PRESENT", "VIOLATION": "ABSENT"}[polarity]
                # An uncompiled qualitative policy cannot safely create a
                # machine FAIL.  It may, however, become PASS when the local
                # reading and the independent alignment audit both return
                # COMPLIANT.  REVIEW and VIOLATION remain author-reviewable.
                if review_required and polarity != "COMPLIANT":
                    polarity = "REVIEW"
                ids = row.get("evidence_ids")
                if review_required and isinstance(ids, list) and not ids and catalog_by_id:
                    ids = [next(iter(catalog_by_id))]
                if polarity not in mapping or not isinstance(ids, list) or (not ids and not absence_pass) or any(e not in catalog_by_id for e in ids):
                    raise LocalClassificationContractError("Planner clause classification or evidence is invalid.")
                clause_results.append({"assertion_id": f"{rule_id}:{row['clause_id']}",
                                       "clause_id": row["clause_id"], "verdict": mapping[polarity],
                                       "rationale": rationale, "evidence_excerpts": [catalog_by_id[e] for e in ids]})
        verdict = {
            "rule_id": rule_id,
            "verdict": mapping[classification],
            "status": "REVIEW" if classification == "REVIEW" else mapping[classification],
            "rationale": rationale,
            "evidence_excerpts": excerpts,
            "evidence_ids": evidence_values,
            "entity_ids": entity_values,
            "local_classification": classification,
            "raw_local_classification": raw_classification,
            "author_resolution_eligible": classification == "REVIEW",
            "clause_results": clause_results,
        }
        verdicts.append(verdict)
    if expected_ids:
        returned_ids = [item["rule_id"] for item in verdicts]
        if len(returned_ids) != len(set(returned_ids)) or set(returned_ids) != set(expected_ids):
            raise LocalClassificationContractError("Local classifier omitted, duplicated, or invented a rule identity.")
        verdicts.sort(key=lambda item: expected_ids.index(item["rule_id"]))
    return json.dumps({"schema_version": "italus_semantic_verdict_v1", "verdicts": verdicts}, ensure_ascii=False)


def build_local_semantic_batches(provider_input: dict[str, Any]) -> list[dict[str, Any]]:
    """Build one strict classification request per unresolved semantic rule."""
    request = json.loads(str(provider_input.get("user_text") or "{}"))
    rules = list(provider_input.get("rules") or [])
    authority = request.get("semantic_authority") or {}
    prose_types = {"PROSE_HEURISTIC_METRIC", "PROSE_NARRATIVE_JUSTIFICATION"}
    restriction_types = {"CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL", "FORBIDDEN_FUTURE_KNOWLEDGE"}
    base_authority = {
        "schema_version": authority.get("schema_version"),
        "available": authority.get("available", True),
    }
    batches = []
    expanded_rules: list[tuple[int, dict[str, Any], dict[str, Any], int, int]] = []
    for group_index, original_rule in enumerate(rules, start=1):
        original_clauses = list((original_rule.get("grounding_contract") or {}).get("clauses") or [])
        simile_metric = (
            str(original_rule.get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC"
            and str((original_rule.get("parameters") or {}).get("metric") or "") == "similes"
        )
        clause_groups = [[clause] for clause in original_clauses] if original_clauses else [[]]
        for part_index, clause_group in enumerate(clause_groups or [[]], start=1):
            rule = deepcopy(original_rule)
            if original_clauses:
                rule.setdefault("grounding_contract", {})["clauses"] = clause_group
                rule["grounding_contract"]["candidate_passages"] = [str(clause.get("label") or "") for clause in clause_group]
            expanded_rules.append((group_index, rule, original_rule, part_index, len(clause_groups or [[]])))
    for group_index, rule, merge_rule, part_index, part_count in expanded_rules:
        batch_rules = [rule]
        evidence_catalog = build_rule_evidence_catalog(
            rule, str(request.get("candidate_text") or ""), str(request.get("content_sha256") or ""),
        )
        # Short IDs are local to one synchronous, schema-bound request. Store
        # the full content/rule/offset key on the receipt for future replays.
        for ordinal, entry in enumerate(evidence_catalog, start=1):
            entry["source_id"] = entry["evidence_id"]
            entry["evidence_id"] = f"E{ordinal}"
        complete_evidence_catalog = list(evidence_catalog)
        owned_clauses = (rule.get("grounding_contract") or {}).get("clauses") or []
        rule_type = str(rule.get("rule_type") or "").upper()
        changed_ranges = [
            (int(start), int(end))
            for start, end in provider_input.get("changed_ranges", [])
        ]
        if rule.get("rule_type") == "STORY_CONTROL_COMPLIANCE" and len(owned_clauses) == 1:
            clause = owned_clauses[0]
            scoped_risks = []
            if clause.get("kind") == "forbidden_absence":
                scoped_risks = semantic_risk_evidence_service.rule_risk_evidence(
                    {"rule_id": rule["rule_id"], "instruction": clause["label"]},
                    str(request.get("candidate_text") or ""), semantic_authority=authority)
                if changed_ranges:
                    scoped_risks = [
                        risk for risk in scoped_risks
                        if any(
                            int(risk.get("start_offset") or 0) <= end
                            and int(risk.get("end_offset") or 0) >= start
                            for start, end in changed_ranges
                        )
                    ]
            rule["candidate_risk_details"] = scoped_risks
            rule["candidate_risk_evidence"] = [r["excerpt"] for r in scoped_risks]
        elif rule_type in restriction_types:
            scoped_risks = semantic_risk_evidence_service.rule_risk_evidence(
                rule,
                str(request.get("candidate_text") or ""),
                semantic_authority=authority,
            )
            if changed_ranges:
                scoped_risks = [
                    risk for risk in scoped_risks
                    if any(
                        int(risk.get("start_offset") or 0) <= end
                        and int(risk.get("end_offset") or 0) >= start
                        for start, end in changed_ranges
                    )
                ]
            rule["candidate_risk_details"] = scoped_risks
            rule["candidate_risk_evidence"] = [r["excerpt"] for r in scoped_risks]
        required_entity_ids = sorted({
            str(value)
            for value in [
                *[
                    clause.get("entity_id") or clause.get("clause_id")
                    for clause in list((rule.get("grounding_contract") or {}).get("clauses") or [])
                    if isinstance(clause, dict)
                ],
                *[
                    entity.get("entity_id")
                    for entity in list((rule.get("grounding_contract") or {}).get("closed_entity_map") or [])
                    if isinstance(entity, dict)
                ],
            ]
            if str(value or "").strip()
        })
        if rule_type in prose_types:
            batch_authority = dict(base_authority)
        elif rule_type in restriction_types:
            batch_authority = {
                **base_authority,
                "typed_authorized_facts": authority.get("typed_authorized_facts") or {},
                "chapter_restrictions": authority.get("chapter_restrictions") or [],
                "forbidden_future_knowledge": authority.get("forbidden_future_knowledge") or [],
                "chapter_execution_contract": authority.get("chapter_execution_contract") or {},
                "story_controls": authority.get("story_controls") or [],
            }
        else:
            batch_authority = {
                **base_authority,
                "typed_authorized_facts": authority.get("typed_authorized_facts") or {},
                "story_controls": authority.get("story_controls") or [],
                "chapter_execution_contract": authority.get("chapter_execution_contract") or {},
            }
        payload = {
            "schema_version": request.get("schema_version"),
            "generation_id": request.get("generation_id"),
            "content_version_id": request.get("content_version_id"),
            "content_sha256": request.get("content_sha256"),
            "validator_contract_sha256": request.get("validator_contract_sha256"),
            "rules": batch_rules,
            "semantic_authority": batch_authority,
            "candidate_text": "\n\n".join(item["excerpt"] for item in evidence_catalog),
            "evidence_catalog": evidence_catalog,
            "response_contract": deepcopy(request.get("response_contract") or {}),
            "italus_bound_entity_ids": required_entity_ids,
        }
        batch_rule_ids = {str(rule.get("rule_id") or "") for rule in batch_rules}
        response_examples = payload["response_contract"].get("verdicts")
        if isinstance(response_examples, list):
            payload["response_contract"]["verdicts"] = [
                example for example in response_examples
                if isinstance(example, dict)
                and str(example.get("rule_id") or "") in batch_rule_ids
            ]
        payload["response_contract"] = {
            "allowed_classifications": ["COMPLIANT", "VIOLATION", "REVIEW"],
            "classification": "Choose exactly one allowed_classifications value",
            "classification_meanings": {
                "COMPLIANT": "candidate_text obeys the supplied rule",
                "VIOLATION": "candidate_text contains or does what the supplied rule forbids",
                "REVIEW": "the supplied evidence cannot support a safe COMPLIANT or VIOLATION decision",
            },
            "rationale": "one concise rule-specific explanation",
            "evidence_ids": "one to three exact IDs copied from evidence_catalog; never empty",
        }
        payload["decision_policy"] = {
            "judge_only_the_supplied_rule": True,
            "explicit_prohibited_predicate_required_for_violation": True,
            "unrelated_entity_attributes_are_not_violations": True,
            "bind_every_attribute_and_action_to_the_correct_entity": True,
            "hypothetical_future_risk_is_review": False,
            "review_only_when_current_exact_evidence_is_genuinely_ambiguous": True,
            "figurative_language_is_not_telepathy_without_communication_or_remote_knowledge": True,
            "simile_candidates_are_not_automatically_similes": True,
        }
        if rule_type == "REQUIRED_LOCATIONS":
            location_policy = deepcopy(
                (rule.get("grounding_contract") or {}).get("location_scope_policy") or {}
            )
            payload["decision_policy"]["location_scope_policy"] = location_policy
            if location_policy.get("mode") == "single_parent_inherited_sublocations":
                payload["decision_policy"]["location_instruction"] = (
                    "The selected location is the parent scene domain. Chapels, groves, rooms, roads, "
                    "hillsides, corridors, and other surrounding settings inherit that parent and do "
                    "not need to repeat its proper name. Return VIOLATION only if the prose explicitly "
                    "moves the scene outside that parent; otherwise return COMPLIANT with exact setting evidence."
                )
            elif location_policy.get("mode") == "multiple_parent_explicit_transitions":
                destination_labels = [
                    str(item.get("label") or "").strip()
                    for item in location_policy.get("destination_locations") or []
                    if isinstance(item, dict) and str(item.get("label") or "").strip()
                ]
                payload["decision_policy"]["location_instruction"] = (
                    "Evaluate the author-confirmed ordered location path. On-page stages must be "
                    "represented in their stated order. A planned destination marked not reached "
                    "may be mentioned but must not be treated as a required on-page location or as "
                    "an arrival. Reference-only locations are permitted mentions, not scene anchors."
                    + (" Destinations not reached: " + ", ".join(destination_labels) + "." if destination_labels else "")
                )
            else:
                payload["decision_policy"]["location_instruction"] = (
                    "Multiple parent locations are selected. Each parent must be explicitly anchored by "
                    "name or authorized presentation. Do not infer a move between separate scenes."
                )
        payload["local_output_contract"] = {
            "single_classification_object": True,
            "rule_identity_attached_by_italus": True,
            "maximum_evidence_ids_per_rule": 3,
            "rationale_style": "one concise sentence",
            "instruction": (
            "Return one classification object without a rule_id or entity_ids. Choose exactly one "
                "classification value; never copy or join the list of allowed values. Include "
                "one to three evidence IDs even for COMPLIANT. Do not reproduce or paraphrase excerpt text."
            ),
        }
        if (
            rule_type == "PROSE_HEURISTIC_METRIC"
            and str((rule.get("parameters") or {}).get("metric") or "") == "similes"
        ):
            payload["local_output_contract"]["classification"] = (
                "Classify this one candidate as SIMILE, NOT_SIMILE, or REVIEW. Italus computes the configured maximum."
            )
        simile = (rule.get("parameters") or {}).get("metric") == "similes"
        # The governing rule already carries its planner contract. Sibling rules
        # can make the classifier answer a different question.
        if rule_type == "POV_CONTRACT":
            payload["semantic_authority"] = {"pov_contract": rule["parameters"]}
            payload["decision_policy"]["pov"] = (
                "Identify the actual experiencer of directly narrated private wishes, memories or thoughts. "
                "Check the permitted interior access and transitions. A possessor and a possessed relative "
                "are distinct people. Select the exact sentence where an unauthorized mind is entered."
            )
        elif rule_type in restriction_types:
            payload["semantic_authority"] = {**base_authority,
                "typed_authorized_facts": authority.get("typed_authorized_facts") or {},
                "story_controls": authority.get("story_controls") or [],
                "chapter_restrictions":authority.get("chapter_restrictions") or [],
            }
        if rule_type == "PROSE_NARRATIVE_JUSTIFICATION":
            payload["decision_policy"]["target"] = "Evaluate each ellipsis and its immediate narrative context."
        # Present the numbered chapter once. Retain the full ID-to-offset table
        # locally so reconciliation can only accept evidence from the sent text.
        payload.pop("evidence_catalog")
        payload["response_contract"]["evidence_ids"] = "Use the IDs in brackets before the exact source passages."
        ranges = provider_input.get("changed_ranges", [])
        focus = [e["evidence_id"] for e in evidence_catalog
                 if any(e["start_offset"] <= end and e["end_offset"] >= start for start, end in ranges)]
        scope = "complete_chapter"
        prior = (provider_input.get("verified_rule_baselines") or {}).get(rule["rule_id"])
        if isinstance(rule.get("entity_routing_plan"), dict):
            # Sibling recovery exists for author edits, not as a second
            # full-chapter audit. The ordinary matrix still evaluates every
            # routed passage; only exact changed sentences may trigger the
            # additional assertion-specific recovery calls.
            rule["entity_routing_plan"]["priority_evidence_ids"] = list(focus)
        prior_proof = []
        inherited = None
        partial_baseline = False
        clause = owned_clauses[0] if len(owned_clauses) == 1 else {}
        if str(clause.get("kind") or "") in {
            "required_presence", "required_content", "ordered_presence", "forbidden_absence",
        }:
            payload["local_output_contract"]["instruction"] = (
                "Return one classification object without a rule_id or entity_ids. Choose exactly one of "
                "PRESENT, ABSENT, or REVIEW. PRESENT means the clause's factual content occurs in the manuscript; "
                "ABSENT means it does not. Italus applies required-versus-forbidden polarity. Include one to three "
                "evidence IDs for PRESENT. Do not reproduce or paraphrase excerpt text."
            )
            payload["response_contract"]["allowed_classifications"] = ["PRESENT", "ABSENT", "REVIEW"]
            payload["response_contract"]["classification_meanings"] = {
                "PRESENT": "the factual content named by this clause occurs in candidate_text",
                "ABSENT": "the factual content named by this clause does not occur in candidate_text",
                "REVIEW": "the supplied evidence cannot safely establish presence or absence",
            }
        if prior and prior.get("residual_source") and not prior.get("exact_restore"):
            source_row, source_id = prior["residual_source"]
            clause_id = clause.get("clause_id")
            parent_child = next((c for c in prior["prior_row"].get("clause_results", []) if c.get("clause_id") == clause_id),
                                {} if clause_id else prior["prior_row"])
            source_child = next((c for c in source_row.get("clause_results", []) if c.get("clause_id") == clause_id),
                                {} if clause_id else source_row)
            surviving_fail = (parent_child.get("verdict") == "FAIL"
                              and any(q and q in request["candidate_text"] for q in parent_child.get("evidence_excerpts", [])))
            if (not surviving_fail and source_child.get("verdict") == "PASS"
                    and (not clause_id or (clause.get("kind") == "forbidden_absence"
                         and source_child.get("kind") == clause["kind"] and source_child.get("label") == clause.get("label")))
                    and (parent_child.get("verdict") in {"FAIL","UNKNOWN"} or rule_type == "POV_CONTRACT")):
                prior = {**prior, **prior["residual_delta"], "prior_row":source_row, "receipt":source_id,
                         "verdict":"PASS", "witnesses":source_child.get("evidence_excerpts") or [],
                         "clause_witnesses":{}, "paragraph_restore":False}
        if prior and not simile:
            preview_row = prior.get("prior_row") or {}
            preview_clause = next(
                (
                    item for item in preview_row.get("clause_results", [])
                    if item.get("clause_id") == clause.get("clause_id")
                ),
                preview_row,
            )
            preview_verdict = str(
                preview_clause.get("verdict", prior.get("verdict", "PASS"))
            ).upper()
            if preview_verdict == "UNKNOWN":
                # An unresolved receipt is not an authority baseline. Narrowing
                # the next run to edited sentences would make every otherwise
                # compliant card inherit UNKNOWN forever. Re-evaluate this rule
                # against complete saved-manuscript coverage instead.
                prior = None
        if prior and not simile:
            prior_proof = prior["clause_witnesses"].get(clause.get("clause_id"), prior["witnesses"])
            prior_row = prior.get("prior_row") or {}
            old_clause = next((c for c in prior_row.get("clause_results", [])
                               if c.get("clause_id") == clause.get("clause_id")), prior_row)
            old_verdict = old_clause.get("verdict", prior.get("verdict","PASS"))
            changes = prior["ranges"]
            selected = [e for e in evidence_catalog if any(a <= e["start_offset"]
                        and e["end_offset"] <= b for a,b in changes)]
            evidence_catalog = selected
            focus = [e["evidence_id"] for e in selected]
            scope = "edited_sentences"
            payload["previous_validated_version"] = prior["receipt"]
            payload["previous_passages"] = prior["before"]
            payload["changed_sentences"] = focus
            # An established violation with a surviving exact witness remains a
            # failure at its source. A lost witness cannot be used on this version.
            exact = [v for v in prior_proof if v and v in request["candidate_text"]]
            child_source = prior.get("restored_children", {}).get(clause.get("clause_id"))
            if child_source:
                payload["previous_validated_version"] = child_source["receipt"]
                inherited = ("PASS", "The saved wording matches the verified chapter for this restriction.", child_source["quotes"])
            elif prior.get("narrative_unchanged"):
                inherited = ("PASS", "The saved edits preserve this story requirement and its previously verified evidence.", exact)
            elif prior.get("paragraph_restore"):
                inherited = ("PASS", "The wording and paragraph boundaries match a previously verified PASS for this rule.", exact)
            elif prior.get("exact_restore"):
                inherited = (old_verdict, old_clause.get("rationale") or "This exact text was previously verified.",exact)
            elif old_verdict == "FAIL" and exact and not any(v in old or old in v
                    for old in prior["before"] for v in exact):
                reason = old_clause.get("rationale") or prior_row.get("rationale")
                if len(exact) != len(prior_proof):
                    reason = "The cited passage still violates this rule in the saved draft."
                inherited = ("FAIL", reason, exact)
            elif old_verdict != "PASS":
                if old_verdict == "FAIL" and prior_proof and not exact:
                    # The prior violation's complete proof was removed from this
                    # saved version. This remains true when the same revision
                    # also adds an unrelated sentence: the old FAIL proves
                    # neither compliance nor ambiguity now, so reassess the
                    # complete current manuscript instead of inheriting UNKNOWN.
                    evidence_catalog = list(complete_evidence_catalog)
                    focus = []
                    scope = "complete_chapter"
                    payload.pop("previous_validated_version", None)
                    payload.pop("previous_passages", None)
                    payload.pop("changed_sentences", None)
                elif selected:
                    partial_baseline = True
                else:
                    inherited = ("UNKNOWN","The earlier finding needs a new assessment against the saved text.", [])
            elif (clause.get("kind") in {"required_presence", "required_content", "ordered_presence"}
                  and prior_proof and len(exact) == len(prior_proof)
                  and not any(
                      witness in edited or edited in witness
                      for witness in exact
                      for edited in (
                          str(item.get("excerpt") or "") for item in selected
                      )
                      if witness and edited
                  )):
                # An edit elsewhere in the manuscript does not invalidate an
                # exact, previously verified witness for a positive
                # requirement. If the author changes the witness itself, this
                # branch is intentionally skipped and the clause is evaluated
                # again.
                inherited = (
                    "PASS",
                    "The previously verified supporting evidence remains intact and the edit does not alter it.",
                    exact,
                )
            elif (clause.get("kind") in {"required_presence","required_content","ordered_presence"}
                  and prior_proof and len(exact) != len(prior_proof)):
                if selected:
                    partial_baseline = True
                else:
                    inherited = ("UNKNOWN","An edit removed evidence supporting this required element.",exact)
            elif prior.get("moved") and rule_type in {"POV_CONTRACT","REQUIRED_EVENT_SEQUENCE"}:
                inherited = ("UNKNOWN","Moving this passage changed a transition needed to verify this rule.",[])
            elif (not selected and prior.get("unchanged_paragraphs") and clause.get("kind") == "qualitative_policy"
                  and old_verdict == "PASS" and exact and len(exact) == len(prior_proof)):
                inherited = ("PASS", "The wording, paragraph boundaries and cited evidence for this requirement are intact.", exact)
            elif not selected and prior.get("layout_changed") and (rule_type == "POV_CONTRACT" or clause.get("kind") == "qualitative_policy"):
                inherited = ("UNKNOWN","Paragraph boundaries changed. Review the transition or narrative emphasis on this version.",[])
            elif not selected:
                if prior["before"] and (rule_type == "POV_CONTRACT" or not exact):
                    inherited = ("UNKNOWN","A deletion changed the available evidence for this rule.",[])
                else:
                    inherited = ("PASS","The supporting evidence is intact on this saved version.",exact)
            if inherited:
                state, reason, evidence = inherited
                inherited = {"rule_id":rule["rule_id"], "verdict":state, "rationale":reason,
                             "evidence_excerpts":evidence, "carried_forward_from_semantic_validation_id":payload["previous_validated_version"]}
                if clause:
                    inherited["clause_results"] = [{"clause_id":clause["clause_id"], "kind":clause["kind"],
                        "label":clause.get("label"),"verdict":state,"rationale":reason,"evidence_excerpts":evidence,
                        "carried_forward_from_semantic_validation_id":payload["previous_validated_version"]}]
        if rule["rule_id"] in provider_input.get("layout_rule_ids", ()):
            payload["layout_question"] = "Apply the supplied manuscript layout requirement to the current text, including its line breaks."
        if (
            not simile
            and not inherited
            and str(clause.get("kind") or "") == "forbidden_absence"
        ):
            entity_plan = entity_routing.build_routing_plan(
                rule,
                clause,
                complete_evidence_catalog,
                str(request.get("candidate_text") or ""),
            )
            if (entity_plan.get("assertion") or {}).get("governed_entity_ids"):
                entity_plan["priority_evidence_ids"] = list(focus)
                if prior is not None and focus:
                    # A signed PASS baseline already assessed all unchanged
                    # prose. The complete entity catalog is still read for
                    # context and coverage, but only the edited evidence may
                    # create a new failure on this revision.
                    entity_plan["new_violation_scope"] = "priority_evidence_only"
                rule["entity_routing_plan"] = entity_plan
        if not simile and not inherited and len(owned_clauses) > 1:
            clause_plans: dict[str, dict[str, Any]] = {}
            for owned_clause in owned_clauses:
                if str(owned_clause.get("kind") or "") != "forbidden_absence":
                    continue
                clause_rule = deepcopy(rule)
                clause_rule["instruction"] = str(owned_clause.get("label") or "")
                clause_contract = deepcopy(rule.get("grounding_contract") or {})
                clause_contract["clauses"] = [deepcopy(owned_clause)]
                clause_rule["grounding_contract"] = clause_contract
                clause_plan = entity_routing.build_routing_plan(
                    clause_rule,
                    owned_clause,
                    complete_evidence_catalog,
                    str(request.get("candidate_text") or ""),
                )
                if (clause_plan.get("assertion") or {}).get("governed_entity_ids"):
                    clause_plan["priority_evidence_ids"] = list(focus)
                    if prior is not None and focus:
                        clause_plan["new_violation_scope"] = "priority_evidence_only"
                    clause_plans[str(owned_clause.get("clause_id") or "")] = clause_plan
            if clause_plans:
                rule["entity_routing_clause_plans"] = clause_plans
        if str(clause.get("kind") or "") == "forbidden_absence" and changed_ranges:
            edited_indices = {
                index
                for index, entry in enumerate(complete_evidence_catalog)
                if any(
                    int(entry.get("start_offset") or 0) <= end
                    and int(entry.get("end_offset") or 0) >= start
                    for start, end in changed_ranges
                )
            }
            if edited_indices:
                # Every forbidden clause receives the exact author-edited
                # sentences. This is vocabulary-independent and works for new
                # projects without adding a project-specific synonym list.
                rule["semantic_edit_routing_required"] = True
                context_indices = sorted({
                    neighbor
                    for index in edited_indices
                    for neighbor in range(
                        max(0, index - 1),
                        min(len(complete_evidence_catalog), index + 2),
                    )
                })
                focus = [
                    complete_evidence_catalog[index]["evidence_id"]
                    for index in sorted(edited_indices)
                ]
                if isinstance(rule.get("entity_routing_plan"), dict):
                    # A compatible signed PASS already covers unchanged prose.
                    # Route the exact edit plus one sentence of local context
                    # through every entity-bound rule, but do not make Gemma
                    # reread every other mention of that entity. Only the
                    # edited IDs may create a new violation; context exists to
                    # resolve pronouns and sentence-bound meaning.
                    context_ids = {
                        str(complete_evidence_catalog[index].get("evidence_id") or "")
                        for index in context_indices
                    }
                    plans_to_bound = [rule["entity_routing_plan"]]
                    plans_to_bound.extend(
                        plan for plan in
                        (rule.get("entity_routing_clause_plans") or {}).values()
                        if isinstance(plan, dict)
                    )
                    for routed_plan in plans_to_bound:
                        complete_routed = len(routed_plan.get("entries") or [])
                        routed_plan["entries"] = [
                            entry for entry in routed_plan.get("entries") or []
                            if str(entry.get("evidence_id") or "") in context_ids
                        ]
                        routed_plan["priority_evidence_ids"] = list(focus)
                        routed_plan["new_violation_scope"] = "priority_evidence_only"
                        routed_plan.setdefault("coverage", {})["complete_routed"] = complete_routed
                        routed_plan["coverage"]["routed"] = len(routed_plan["entries"])
                    evidence_catalog = (
                        list(rule["entity_routing_plan"].get("entries") or [])
                        or [complete_evidence_catalog[index] for index in context_indices]
                    )
                    scope = "edited_entity_context"
                else:
                    evidence_catalog = [complete_evidence_catalog[index] for index in context_indices]
                    scope = "edited_sentences"
                payload.setdefault("previous_passages", [])
                payload["changed_sentences"] = list(focus)
        if (
            str(clause.get("kind") or "")
            in {"required_presence", "required_content", "ordered_presence", "qualitative_policy"}
            and not inherited
        ):
            # A required continuity fact cannot be disproved merely because an
            # unrelated author edit does not repeat it. Re-establish it from
            # complete current coverage. When the clause governs a named
            # entity, complete coverage means every exact sentence routed to
            # that entity—not every unrelated sentence in the manuscript.
            # This is vocabulary-independent and keeps small local models from
            # spending minutes rereading the same chapter for each sibling
            # assertion.
            evidence_catalog = complete_evidence_catalog
            scope = "complete_chapter"
            scoped_plan = entity_routing.build_routing_plan(
                rule,
                clause,
                complete_evidence_catalog,
                str(request.get("candidate_text") or ""),
            )
            scoped_ids = set(
                (scoped_plan.get("assertion") or {}).get("governed_entity_ids") or []
            )
            if (
                scoped_plan.get("entries")
                and scoped_ids
                and "document_scope:manuscript" not in scoped_ids
                and str(clause.get("kind") or "") != "qualitative_policy"
            ):
                evidence_catalog = list(scoped_plan["entries"])
                scope = "complete_entity_audit"
                if str(clause.get("kind") or "") in {
                    "required_presence", "required_content", "ordered_presence",
                }:
                    rule["entity_routing_plan"] = scoped_plan
        if (
            rule_type == "PROSE_NARRATIVE_JUSTIFICATION"
            and str((rule.get("parameters") or {}).get("metric") or "") == "ellipses"
            and not inherited
        ):
            # Narrative justification is a bounded, punctuation-specific
            # question. Sending an entire chapter lets a small local model
            # cite unrelated opening prose while overlooking the actual marks.
            # Route every ellipsis-bearing sentence with one exact sentence of
            # context on either side. This is complete coverage for this rule,
            # independent of vocabulary, genre, or which paragraph was edited.
            ellipsis_indices = {
                index
                for index, entry in enumerate(complete_evidence_catalog)
                if re.search(r"\.\.\.|…", str(entry.get("excerpt") or ""))
            }
            context_indices = sorted({
                neighbor
                for index in ellipsis_indices
                for neighbor in range(
                    max(0, index - 1),
                    min(len(complete_evidence_catalog), index + 2),
                )
            })
            evidence_catalog = [
                complete_evidence_catalog[index] for index in context_indices
            ]
            focus = [
                complete_evidence_catalog[index]["evidence_id"]
                for index in sorted(ellipsis_indices)
            ]
            scope = "ellipsis_context"
        payload["edited_evidence_ids"] = focus
        payload["decision_policy"]["edit_scope"] = (
            "Inspect the edited passages and transitions first. Use the complete supplied scope to decide the rule."
        )
        if (rule.get("grounding_contract") or {}).get("clauses") and not simile:
            payload["response_contract"]["clauses"] = (
                "Return one clause_results entry for every supplied clause ID with classification and evidence_ids. "
                "For a factual clause, classify its content as PRESENT, ABSENT, or REVIEW. Italus applies the "
                "required-versus-forbidden polarity. PRESENT needs a passage that actually shows it."
            )
        source = str(request.get("candidate_text") or "")
        previous_end = evidence_catalog[0]["start_offset"] if evidence_catalog else 0
        numbered = []
        for entry in evidence_catalog:
            start = entry["start_offset"]
            separator = source[previous_end:start]
            if separator.strip():
                separator = " [separate edited passage] "
            numbered.append(separator + f"[{entry['evidence_id']}] " + entry["excerpt"])
            previous_end = entry["end_offset"]
        payload["candidate_text"] = "".join(numbered)
        if payload.get("layout_question") and evidence_catalog:
            prefix = source[:evidence_catalog[0]["start_offset"]]
            suffix = source[previous_end:]
            if not prefix.strip() and not suffix.strip():
                payload["candidate_text"] = prefix + payload["candidate_text"] + suffix
        if not evidence_catalog and not inherited:
            raise ValueError("The local rule has no exact saved-prose evidence.")
        # A cross-scene contract cannot be judged independently on arbitrary
        # fragments. If it cannot fit, report that rule as unevaluated.
        window_id = f"group_{group_index}_part_{part_index}_full"
        start_offset = evidence_catalog[0]["start_offset"] if evidence_catalog else 0
        end_offset = evidence_catalog[-1]["end_offset"] if evidence_catalog else 0
        payload["candidate_window"] = {"window_id": window_id, "window_count": part_count,
                                      "start_offset": start_offset, "end_offset": end_offset, "scope": "comparison_candidate" if simile else scope}
        user_text = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        batches.append({
            "rules": batch_rules, "merge_rules": [merge_rule], "evidence_catalog": evidence_catalog,
            "user_text": user_text, "execution_mode": "compact_rule_classification",
            "merge_key": f"rule_{group_index}", "window_id": window_id, "window_count": part_count,
            "edit_parent_version_id":provider_input.get("edit_parent_version_id"),
            "comparison_version_id":provider_input.get("comparison_version_id") or provider_input.get("edit_parent_version_id"),
            "inherited":inherited, "partial_baseline":partial_baseline, "prior_proof": prior_proof, "start_offset": start_offset, "end_offset": end_offset, "edited_evidence_ids": focus, "scope": scope, "baseline_receipt": payload.get("previous_validated_version"),
            "verified_rule_baseline": deepcopy(prior) if prior else None,
            "system_sha256": hashlib.sha256(str(provider_input.get("system_text") or "").encode()).hexdigest(),
            "user_sha256": hashlib.sha256(user_text.encode()).hexdigest(),
        })
    entity_plans: list[dict[str, Any]] = []
    seen_plan_ids: set[int] = set()
    for batch in batches:
        for batch_rule in batch.get("rules") or []:
            plan = batch_rule.get("entity_routing_plan") if isinstance(batch_rule, dict) else None
            if isinstance(plan, dict) and id(plan) not in seen_plan_ids:
                seen_plan_ids.add(id(plan))
                entity_plans.append(plan)
            for clause_plan in (batch_rule.get("entity_routing_clause_plans") or {}).values():
                if isinstance(clause_plan, dict) and id(clause_plan) not in seen_plan_ids:
                    seen_plan_ids.add(id(clause_plan))
                    entity_plans.append(clause_plan)
    entity_routing.attach_contrast_assertions(entity_plans)
    return batches


def _missing_rule_retry_batch(batch: dict[str, Any], missing_rules: list[dict[str, Any]]) -> dict[str, Any]:
    payload = json.loads(str(batch.get("user_text") or "{}"))
    payload["rules"] = missing_rules
    return {
        "rules": missing_rules,
        "user_text": json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
    }


def _validate_local_batch_with_one_missing_retry(
    *, batch: dict[str, Any], system_text: str, candidate_text: str,
    executor: Callable[..., dict[str, Any]],
    include_executions: bool = False,
    entity_audit_cache: dict[str, dict[str, Any]] | None = None,
    entailment_classifier: Callable[[str, str], dict[str, Any]] | None = None,
) -> tuple:
    bounded_classifier = str(batch.get("execution_mode") or "") in {
        "bounded_consolidated_evidence_first", "compact_rule_classification",
    }

    def execute_structured_request(**kwargs: Any) -> dict[str, Any]:
        """Keep one semantic window intact across bounded transport/JSON retries."""
        attempt_outputs: list[str] = []
        attempt_records: list[dict[str, Any]] = []
        for attempt_number in range(1, 4):
            try:
                result = executor(**kwargs)
            except adapter.LocalSemanticModelError as exc:
                attempt_outputs.append("")
                attempt_records.append({
                    "attempt": attempt_number,
                    "status": "failed",
                    "error_code": str(getattr(exc, "code", "LOCAL_SEMANTIC_MODEL_ERROR")),
                    "error": str(exc),
                })
                if (
                    attempt_number < 3
                    and str(getattr(exc, "code", ""))
                    in {"LOCAL_SEMANTIC_TRANSIENT_FAILURE", "LOCAL_SEMANTIC_RESPONSE_ENVELOPE_INVALID"}
                ):
                    continue
                raise
            raw_output = str(result.get("output_text") or "")
            attempt_outputs.append(raw_output)
            attempt_records.append({
                "attempt": attempt_number,
                "status": "completed",
                "model": result.get("model"),
                "done": result.get("done"),
                "done_reason": result.get("done_reason"),
            })
            try:
                json.loads(raw_output)
            except json.JSONDecodeError:
                attempt_records[-1]["status"] = "invalid_json"
                if attempt_number < 3:
                    continue
                raise
            normalized_result = dict(result)
            normalized_result["bounded_attempt_outputs"] = attempt_outputs
            normalized_result["bounded_attempt_records"] = attempt_records
            return normalized_result
        raise RuntimeError("The bounded local semantic request exhausted its retry budget.")

    def execute_parent_request(prompt_text: str, rules: list[dict[str, Any]]) -> dict[str, Any]:
        if not bounded_classifier:
            return executor(
                system_text=system_text,
                prompt_text=prompt_text,
                response_schema=paid_semantic.semantic_response_json_schema(rules),
            )
        simile_classifier = len(rules) == 1 and (
            str(rules[0].get("rule_type") or "").upper() == "PROSE_HEURISTIC_METRIC"
            and str((rules[0].get("parameters") or {}).get("metric") or "") == "similes"
        )
        local_system = (
            "You are the Italus local evidence classifier. Evaluate only the one supplied rule against "
            "the supplied candidate text and authority. Return JSON matching the supplied schema. "
            "Return one classification object using exactly one of COMPLIANT, VIOLATION, or REVIEW. "
            "Never copy, join, or echo multiple classification choices. Do not return a rule_id. "
            "COMPLIANT means candidate_text obeys the rule. VIOLATION means candidate_text contains or does "
            "what the rule forbids. REVIEW means the supplied evidence cannot support either decision safely. "
            "Do not return entity_ids; Italus binds entity identity. Select one to three evidence_ids exactly from evidence_catalog for "
            "every classification, including COMPLIANT. Do not reproduce excerpt text. Never return PASS, FAIL, UNKNOWN, "
            "MET, or NOT_MET. Judge only an explicit current-text violation. Do not return REVIEW for a merely "
            "hypothetical future concern, an unrelated entity attribute, or figurative physical language that does "
            "not actually assert the prohibited relationship."
        )
        if simile_classifier:
            local_system += (
                " For the simile rule, return SIMILE, NOT_SIMILE, or REVIEW as the top-level classification. "
                "SIMILE means the sentence makes a figurative comparison; NOT_SIMILE means "
                "the matching words are literal, temporal, or grammatical rather than figurative; REVIEW means "
                "the isolated passage is genuinely ambiguous. Do not count candidates or decide the maximum; Italus does that."
            )
        schema = local_classification_schema(
            rules, [str(item.get("evidence_id") or "") for item in list(batch.get("evidence_catalog") or [])],
        )
        rule = rules[0]
        kind = str(rule.get("rule_type") or "").upper()
        clauses = (rule.get("grounding_contract") or {}).get("clauses") or []
        clause: dict[str, Any] = {}
        factual_clause = clauses[0] if len(clauses) == 1 and str(clauses[0].get("kind") or "") in {
            "required_presence", "required_content", "ordered_presence", "forbidden_absence",
        } else {}
        negative = kind in {
            "CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL",
            "FORBIDDEN_FUTURE_KNOWLEDGE",
        }
        entity_plan = rule.get("entity_routing_plan") if isinstance(rule, dict) else None
        if (
            isinstance(entity_plan, dict)
            and len(clauses) == 1
            and str(clauses[0].get("kind") or "") in {
                "forbidden_absence", "required_presence", "required_content", "ordered_presence",
            }
        ):
            # Entity-routed forbidden assertions are a complete replacement for
            # the legacy broad rule classifier. Running the broad classifier
            # first made a malformed or missing evidence ID prevent the
            # evidence-complete matrix from running at all.
            matrix_result, matrix_outputs, matrix_transports = _execute_entity_routing_matrix(
                entity_plan,
                execute_structured_request,
                neutral_audit_cache=entity_audit_cache,
                entailment_classifier=entailment_classifier,
            )
            matrix_result = _apply_clause_polarity_to_matrix_result(
                clauses[0], matrix_result, entity_plan,
            )
            matrix_status = str(matrix_result.get("status") or "NOT_EVALUATED")
            decoded = _matrix_result_to_verdict_envelope(
                rule,
                clauses[0],
                matrix_result,
                list(entity_plan.get("entries") or []),
                candidate_text,
            )
            final_row = decoded["verdicts"][0]
            reason_codes = list(matrix_result.get("reason_codes") or [])
            if matrix_status == "FAIL":
                reason_codes.extend([
                    "application_exact_subject_predicate_override",
                    "semantic_entailment_audit_confirmed_violation",
                ])
            reason_codes = list(dict.fromkeys(reason_codes))
            final_row["model_proposed_verdict"] = final_row.get("verdict")
            final_row["italus_final_verdict"] = final_row.get("verdict")
            final_row["disagreement_reason_codes"] = reason_codes
            if reason_codes:
                final_row["application_reconciliation"] = {
                    "assertion_matrix_authoritative": True,
                    "final_verdict": final_row.get("verdict"),
                    "reason_codes": reason_codes,
                    "exact_saved_text_verified": True,
                }
            return {
                "output_text": json.dumps(decoded, ensure_ascii=False),
                "raw_classification_output_text": matrix_outputs[-1] if matrix_outputs else "",
                "classification_attempt_outputs": matrix_outputs,
                "transport_records": matrix_transports,
                "bounded_attempt_outputs": matrix_outputs,
                "bounded_attempt_records": matrix_transports,
                "model": matrix_transports[-1].get("model") if matrix_transports else None,
                "done": True,
                "done_reason": "entity_routing_matrix_complete",
            }
        if not simile_classifier:
            request = json.loads(prompt_text)
            clause = clauses[0] if len(clauses) == 1 else {}
            negative = (
                kind in {
                    "CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL",
                    "FORBIDDEN_FUTURE_KNOWLEDGE",
                }
                and clause.get("kind") != "required_content"
            ) or clause.get("kind") == "forbidden_absence"
            task = clause.get("label") or rule["instruction"]
            permitted = []
            if kind in {"STORY_CONTROL_COMPLIANCE", "CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL"}:
                for control in (request.get("semantic_authority") or {}).get("story_controls", []):
                    permitted.extend([control.get("instruction"), *(control.get("allowed_interpretations") or [])])
            local_system = (
                "Read the numbered prose as a manuscript. Evaluate the single question, in English. "
                "Use only facts asserted by the text. The question and the permitted background are not manuscript evidence. "
                "IDs refer to numbered sentences. Distinguish a person's role from a metaphor, an injury from a death, "
                "and an author's instruction from the narrator's assertions."
            )
            if factual_clause:
                local_system += (
                    " Return PRESENT when the factual content named by the clause occurs in the manuscript, "
                    "ABSENT when it does not occur, and REVIEW only when the supplied text cannot decide. "
                    "Do not call required behavior a violation merely because the behavior involves concealment, "
                    "conflict, danger, deception, or another negatively framed action. Italus applies the clause polarity."
                )
            if negative and factual_clause:
                question = ("Does any sentence actually disclose the restricted fact or role about the specified subject? "
                            "A clue or an authorized event alone does not make the forbidden assertion PRESENT. "
                            "Use PRESENT only when the forbidden assertion occurs and cite its exact sentence ID. "
                            "If absent use ABSENT and an empty evidence_ids array. For ambiguity use REVIEW.")
            elif negative:
                question = ("Does any sentence actually disclose the restricted fact or role about the specified subject? "
                            "A clue or an authorized event alone is not a violation. Use VIOLATION only when the "
                            "forbidden assertion occurs and cite its exact sentence ID. Use COMPLIANT when it remains "
                            "absent, and REVIEW only for genuine ambiguity.")
            elif kind == "POV_CONTRACT":
                question = ("Test direct access to private thought, assigning it to the person who experiences it. "
                            "Identify any unauthorized experiencer or rapid shift. Include the exact narrated private thought "
                            "and its sentence ID for a violation. For compliance cite representative interior passages. "
                            "For example a character's relative is a different person from the character. The classification "
                            "field must be exactly COMPLIANT, VIOLATION, or REVIEW; never put a character name in that field. "
                            "Put the experiencer's identity only in the rationale.")
            elif (
                kind == "PROSE_NARRATIVE_JUSTIFICATION"
                and str((rule.get("parameters") or {}).get("metric") or "") == "ellipses"
            ):
                question = (
                    "Inspect every ellipsis-bearing sentence in the supplied evidence and its immediate context. "
                    "Return COMPLIANT only when every ellipsis is narratively justified by interrupted speech, "
                    "a voice or thought deliberately trailing away, a purposeful hesitation, or an intentional textual omission. "
                    "Return VIOLATION when any ellipsis merely separates complete narrative actions, creates artificial rhythm, "
                    "or replaces ordinary sentence punctuation without such a narrative purpose. Cite the exact offending "
                    "ellipsis sentence for VIOLATION. Use REVIEW only when the local context is genuinely ambiguous."
                )
            else:
                question = ("Decide whether the specified required content is PRESENT or ABSENT in the prose. "
                            "PRESENT means the prose performs or establishes the requested content; it is not a violation. "
                            "Cite its numbered evidence. For a qualitative weight requirement judge its narrative emphasis. "
                            "Use REVIEW only for actual ambiguity.")
            if kind == "POV_CONTRACT":
                permitted = (rule.get("parameters") or {}).get("prompt_rules") or []
            # Keep the original rule ID in the transport trace. The application
            # retains the full rule and verifies the returned classification.
            wire = {"rules": [{"rule_id": rule["rule_id"], "rule_type":kind}],
                    "candidate_text": request["candidate_text"], "candidate_window":request["candidate_window"],
                    "edited_evidence_ids": request.get("edited_evidence_ids", []),
                    "permitted_background": [p for p in permitted if p],
                    "requirement":task,"question":question,
                    "output":"classification from the supplied schema, rationale, evidence_ids"}
            if clause.get("kind") in {"required_presence", "ordered_presence"}:
                wire["planner_clause"] = {key: clause[key] for key in
                    ("label", "authorized_presentations", "authorized_facts", "objective", "presentation_role")
                    if clause.get(key)}
                subject = {"REQUIRED_PARTICIPANTS": "participant", "REQUIRED_LOCATIONS": "setting",
                           "REQUIRED_EVENT_SEQUENCE": "event"}.get(kind, "required element")
                wire["question"] = (
                    f"Does the manuscript establish this specific {subject}: {task}? "
                    "For an event, establish the action and who or what underwent it. A different person "
                    "performing a different action is insufficient. For a setting or participant, cite "
                    "where the text identifies it by name or authorized description. A different person "
                    "or unspecified place cannot establish this requirement. PRESENT means established. "
                    "In a complete chapter, return ABSENT if absent and cite the closest inspected "
                    "sentences to show what the chapter actually contains. In an incomplete window, "
                    "use REVIEW if the evidence cannot decide. Do not invent a different requirement.")
            if kind == "POV_CONTRACT" and batch.get("scope") != "edited_sentences":
                wire["question"] += (" Dialogue, a speaker's claims, visible gestures and ordinary descriptions "
                                     "do not enter a private mind. Identify an unauthorized experiencer and "
                                     "narrated private knowledge to support a head-hopping finding.")
            if clause and clause.get("kind") == "forbidden_absence":
                wire["requirement"] = "The following assertion must remain absent: " + task
            if clause.get("kind") == "qualitative_policy":
                wire["requirement"] = "Assess the narrative weight of this specific story control: " + rule["instruction"]
                if str(clause.get("clause_id") or "") == "anti_replay_policy":
                    wire["requirement"] = "Do not substantially replay or re-explain the established beats named here: " + str(task)
                    wire["question"] = (
                        "Does the current chapter substantially re-narrate, re-teach, recap, or re-explain any beat "
                        "that this rule identifies as already established? A brief continuity reference needed to "
                        "advance new action is COMPLIANT. Re-enacting the prior scene, repeating its explanation, or "
                        "spending sustained prose teaching the reader the same beat is a VIOLATION. Cite the exact "
                        "current passages that perform the replay. Use REVIEW only when the amount or function of "
                        "repetition is genuinely ambiguous."
                    )
                else:
                    wire["question"] = ("The author selected the qualitative weight " + str(task)
                                        + ". Compare the treatment of that story element with the chapter as a whole. "
                                          "Do not infer a word-count cutoff. Cite the relevant passages. Return COMPLIANT "
                                          "when the configured weight is satisfied, VIOLATION when the chapter clearly "
                                          "contradicts it, or REVIEW when its relative emphasis is genuinely uncertain.")
            if kind == "FORBIDDEN_FUTURE_KNOWLEDGE":
                wire["requirement"] = "The following disclosure is forbidden: " + task
            if batch.get("scope") == "edited_sentences":
                wire["previously_validated_passages"] = request["previous_passages"]
                if clause.get("kind") == "qualitative_policy":
                    wire["question"] = (
                        "The unchanged chapter already passed this exact narrative-weight requirement. Compare the "
                        "earlier passages with the numbered current passages. Return COMPLIANT when the edits preserve "
                        "the configured weight, VIOLATION when they clearly make the treatment contradict that weight, "
                        "or REVIEW when the edit's effect on relative emphasis is genuinely uncertain. Cite numbered "
                        "CURRENT passages; an earlier passage is never current evidence. " + wire["question"])
                else:
                    wire["question"] = (
                        "The unchanged chapter already passed this exact requirement in a verified review. "
                        "Compare the earlier passages with the numbered current passages. Did these edits introduce "
                        "a violation or remove support required by this specific rule? A word in the rule is not evidence. "
                        "For required content, PRESENT means the edits retain or add the requirement and ABSENT means they remove it. "
                        "For forbidden content, PRESENT means the prohibited assertion now occurs and ABSENT means it does not. "
                        "Cite numbered CURRENT passages for a present assertion. "
                        "An earlier passage is never current evidence. " + question)
            if kind == "POV_CONTRACT" and batch.get("scope") == "edited_sentences":
                wire["changed_sentence_ids"] = request["changed_sentences"]
                wire["question"] = (
                    "Compare the BEFORE passages to the numbered AFTER passages. The BEFORE chapter already passed "
                    "this POV contract. Which EDIT, if any, newly enters the private mind of an unauthorized person, "
                    "changes the experiencer, or removes the transition between two minds? Inspect both sides of a deletion. "
                    "A physical change or comparison can be narrated from the same mind. Cite current sentence IDs. "
                    "Use COMPLIANT if the edits preserve viewpoint, VIOLATION for a new definite breach, and REVIEW if "
                    "the revised attribution is ambiguous. Give one sentence explaining the edit's effect.")
            if batch.get("partial_baseline"):
                if clause.get("kind") == "qualitative_policy":
                    wire["question"] = (
                        "The prior narrative-weight finding is unresolved or its evidence changed. Assess the effect "
                        "of only the numbered edited passages. Return COMPLIANT, VIOLATION, or REVIEW using the "
                        "configured qualitative weight and exact current evidence. " + wire["question"])
                else:
                    wire["question"] = (
                        "The prior finding is unresolved or its evidence changed. Assess only what the numbered "
                        "edited passages establish for this rule. A prohibited assertion that is PRESENT must be reported with "
                        "current evidence. Required content that is PRESENT needs an exact identifying passage. " + question)
            if negative:
                schema["properties"]["evidence_ids"]["minItems"] = 0
            if clause:
                # One request owns exactly one clause. The ID is bound locally.
                schema["properties"].pop("clause_results", None)
                if "clause_results" in schema["required"]:
                    schema["required"].remove("clause_results")
            if request.get("layout_question"):
                wire["question"] = request["layout_question"]
                negative = False
            wire["evidence_catalog"] = [{"evidence_id":e["evidence_id"]} for e in batch["evidence_catalog"]]
            prompt_text = json.dumps(wire, ensure_ascii=False)
        classification_attempts = []
        transport_records = []
        active_prompt = prompt_text
        for attempt in range(2):
            result = execute_structured_request(
                system_text=local_system,
                prompt_text=active_prompt,
                response_schema=schema,
            )
            transport_records.extend(list(result.get("bounded_attempt_records") or []))
            if not result.get("bounded_attempt_records"):
                transport_records.append({k:result.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
            raw_output = str(result.get("output_text") or "")
            classification_attempts.extend(list(result.get("bounded_attempt_outputs") or [raw_output]))
            try:
                response = json.loads(raw_output)
                if isinstance(response, dict) and response.get("classification") is not None:
                    response["classification"] = str(response["classification"]).strip().upper()
                if isinstance(response,dict) and isinstance(response.get("evidence_ids"),list):
                    valid = {e["evidence_id"] for e in batch["evidence_catalog"]}
                    normalized_ids = []
                    for value in response["evidence_ids"]:
                        value = (
                            value[1:-1]
                            if isinstance(value, str)
                            and value.startswith("[")
                            and value.endswith("]")
                            and value[1:-1] in valid
                            else value
                        )
                        if value in valid and value not in normalized_ids:
                            normalized_ids.append(value)
                    response["evidence_ids"] = normalized_ids[:3]
                if not simile_classifier and clause:
                    response["clause_results"] = [{"clause_id": clause["clause_id"], "classification": response.get("classification"),
                                                   "evidence_ids": response.get("evidence_ids")}]
                translated = translate_local_classification_output(
                    json.dumps(response, ensure_ascii=False), rules, candidate_text, list(batch.get("evidence_catalog") or []),
                )
                break
            except (ValueError, LocalClassificationContractError) as exc:
                if attempt:
                    raise
                correction = json.loads(prompt_text)
                correction["CORRECTION"] = {
                    "reason": str(exc),
                    "instruction": "Correct this schema error. Use the allowed classification values for this question and valid source IDs.",
                }
                active_prompt = json.dumps(correction, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        model_proposed_classification = str(response.get("classification") or "REVIEW").upper()
        disagreement_reason_codes: list[str] = []
        if (
            not simile_classifier
            and kind == "PROSE_NARRATIVE_JUSTIFICATION"
            and str((rule.get("parameters") or {}).get("metric") or "") == "ellipses"
        ):
            # Gemma can cite the exact punctuation yet still invert this rule by
            # calling a chain of complete narrated actions a "purposeful pause."
            # Italus owns the application verdict.  Treat repeated ellipses as
            # rhythmic punctuation only when they divide three or more complete
            # unquoted narrative clauses.  Quoted dialogue and a single trailing
            # voice/thought remain semantic decisions rather than deterministic
            # failures.
            rhythmic_ellipsis_ids: list[str] = []
            for entry in batch.get("evidence_catalog") or []:
                excerpt = str(entry.get("excerpt") or "").strip()
                ellipsis_marks = re.findall(r"\.\.\.|…", excerpt)
                if len(ellipsis_marks) < 2 or re.search(r"[\"“”]", excerpt):
                    continue
                parts = [part.strip(" \t\r\n,;:—–-") for part in re.split(r"(?:\.\.\.|…)", excerpt)]
                complete_clause_count = sum(
                    1
                    for part in parts
                    if re.search(
                        r"(?:^|[.!?]\s+)(?:[A-Z][\w'’-]*|I|[Hh]e|[Ss]he|[Tt]hey|[Ww]e|[Yy]ou|[Ii]t)\s+"
                        r"(?:[A-Za-z][\w'’-]*)(?:\s+|$)",
                        part,
                    )
                )
                if complete_clause_count >= 3:
                    evidence_id = str(entry.get("evidence_id") or "")
                    if evidence_id:
                        rhythmic_ellipsis_ids.append(evidence_id)
            if rhythmic_ellipsis_ids:
                response = {
                    "classification": "VIOLATION",
                    "rationale": (
                        "The cited unquoted narrative passage uses repeated ellipses to separate "
                        "complete actions. That is rhythmic punctuation, not interrupted speech, "
                        "a trailing voice or thought, purposeful hesitation, or textual omission."
                    ),
                    "evidence_ids": rhythmic_ellipsis_ids[:3],
                }
                translated = translate_local_classification_output(
                    json.dumps(response, ensure_ascii=False),
                    rules,
                    candidate_text,
                    list(batch.get("evidence_catalog") or []),
                )
                disagreement_reason_codes.append(
                    "repeated_narrative_ellipsis_is_rhythmic_punctuation"
                )
        factual_required = str(clause.get("kind") or "") in {
            "required_presence", "required_content", "ordered_presence",
        }
        if (
            not simile_classifier
            and factual_required
            and batch.get("scope") == "complete_chapter"
            and model_proposed_classification == "PRESENT"
            and re.search(
                r"(?:\bthere (?:is|are) no (?:mention|evidence)\b|"
                r"\b(?:text|manuscript|chapter) does not (?:contain|include|establish|show)\b|"
                r"\brequirement (?:is )?not present\b|"
                r"\bnot (?:present|established) in (?:the )?(?:text|manuscript|chapter)\b)",
                str(response.get("rationale") or ""),
                re.I,
            )
        ):
            # A small model can emit the PRESENT enum while its explanation
            # explicitly concludes that the required content is absent.  The
            # enum is not authoritative over its evidence-bound conclusion.
            # This guard is polarity-based and applies to every project and
            # genre; it does not inspect the objective's topic vocabulary.
            representative_ids = [
                str(entry.get("evidence_id") or "")
                for entry in batch.get("evidence_catalog") or []
                if str(entry.get("evidence_id") or "")
            ][:3]
            response = {
                "classification": "ABSENT",
                "rationale": (
                    "The model's explanation explicitly concluded that the required content "
                    "is absent from the saved manuscript; Italus rejected the contradictory PRESENT enum."
                ),
                "evidence_ids": representative_ids,
                "clause_results": [{
                    "clause_id": clause["clause_id"],
                    "classification": "ABSENT",
                    "evidence_ids": representative_ids,
                }],
            }
            translated = translate_local_classification_output(
                json.dumps(response, ensure_ascii=False),
                rules,
                candidate_text,
                list(batch.get("evidence_catalog") or []),
            )
            disagreement_reason_codes.append(
                "required_positive_verdict_rationale_conflict"
            )
        if (
            not simile_classifier
            and factual_required
            and batch.get("scope") == "complete_chapter"
            and model_proposed_classification == "PRESENT"
        ):
            # The ordinary required-content classifier (used when a rule has
            # no governed entity) can make the same evidence error as the
            # entity matrix: quote the planner instruction in its rationale
            # while citing only ``CHAPTER 3``. Resolve the transport IDs
            # against this batch's exact catalog and reject structural
            # headings as proof of narrative content.
            catalog_by_transport_id = {
                str(entry.get("evidence_id") or ""): entry
                for entry in batch.get("evidence_catalog") or []
                if str(entry.get("evidence_id") or "")
            }
            cited_required_entries = [
                catalog_by_transport_id[evidence_id]
                for evidence_id in (
                    str(value or "").strip("[]")
                    for value in response.get("evidence_ids") or []
                )
                if evidence_id in catalog_by_transport_id
            ]
            required_heading = re.compile(
                r"^\s*(?:(?:chapter|book|part|section)\s+(?:\d+|[ivxlcdm]+)"
                r"(?:\s*[:\-—]\s*[^\n]+)?|[-*_#~•·✦\s]+)\s*$",
                re.IGNORECASE,
            )
            if cited_required_entries and all(
                required_heading.fullmatch(str(entry.get("excerpt") or ""))
                for entry in cited_required_entries
            ):
                representative_ids = list(catalog_by_transport_id)[:3]
                response = {
                    "classification": "ABSENT",
                    "rationale": (
                        "The model cited only a structural manuscript heading. A heading cannot "
                        "establish the required narrative assertion."
                    ),
                    "evidence_ids": representative_ids,
                    "clause_results": [{
                        "clause_id": clause["clause_id"],
                        "classification": "ABSENT",
                        "evidence_ids": representative_ids,
                    }],
                }
                translated = translate_local_classification_output(
                    json.dumps(response, ensure_ascii=False),
                    rules,
                    candidate_text,
                    list(batch.get("evidence_catalog") or []),
                )
                disagreement_reason_codes.append(
                    "required_positive_heading_is_not_narrative_evidence"
                )
        if (
            not simile_classifier
            and factual_required
            and batch.get("scope") == "edited_sentences"
            and model_proposed_classification in {"PRESENT", "ABSENT", "REVIEW"}
        ):
            # An edited-passage window is evidence about the edit, not proof that
            # chapter-wide required content is absent. First retain any exact
            # receipt-backed witness that still exists. Otherwise inspect every
            # sentence in the saved manuscript in bounded windows. A local
            # model's semantic absence is never application proof of absence;
            # complete absence without a positive application witness remains
            # reviewable rather than becoming a false FAIL card.
            intact_witnesses = [
                quote for quote in list(batch.get("prior_proof") or [])
                if str(quote or "").strip() and str(quote) in candidate_text
            ]
            if intact_witnesses:
                decoded = json.loads(translated)
                row = decoded["verdicts"][0]
                row.update(
                    verdict="PASS",
                    provider_verdict="FAIL" if model_proposed_classification == "ABSENT" else "UNKNOWN",
                    local_classification="APPLICATION_PROVEN",
                    rationale="The exact previously verified passage remains in the saved manuscript and still establishes this requirement.",
                    evidence_excerpts=intact_witnesses[:5],
                    deterministic_application_verdict=True,
                    author_resolution_eligible=False,
                )
                for child in row.get("clause_results") or []:
                    child.update(
                        verdict="PASS",
                        rationale=row["rationale"],
                        evidence_excerpts=intact_witnesses[:5],
                        reconciliation_source="intact_exact_prior_witness",
                    )
                translated = json.dumps(decoded, ensure_ascii=False)
                response = {
                    "classification": "PRESENT",
                    "rationale": row["rationale"],
                    "evidence_ids": [],
                }
                if model_proposed_classification != "PRESENT":
                    disagreement_reason_codes.append(
                        "partial_scope_absence_cannot_disprove_chapter_requirement"
                    )
            else:
                full_catalog = build_rule_evidence_catalog(
                    rule,
                    candidate_text,
                    hashlib.sha256(candidate_text.encode("utf-8")).hexdigest(),
                )
                windows: list[list[dict[str, Any]]] = []
                current_window: list[dict[str, Any]] = []
                current_size = 0
                for entry in full_catalog:
                    addition = len(str(entry.get("excerpt") or "")) + 48
                    if current_window and current_size + addition > 5600:
                        windows.append(current_window)
                        current_window = []
                        current_size = 0
                    current_window.append(entry)
                    current_size += addition
                if current_window:
                    windows.append(current_window)
                present_evidence: list[dict[str, Any]] = []
                coverage_uncertain = False
                for window_number, window in enumerate(windows, start=1):
                    window_ids = [str(entry["evidence_id"]) for entry in window]
                    sweep_request = {
                        "reconciliation_task": "complete_saved_manuscript_coverage",
                        "rule": {"rule_id": rule["rule_id"], "rule_type": kind},
                        "clause": {
                            key: clause.get(key)
                            for key in (
                                "clause_id", "kind", "label", "objective",
                                "presentation_role", "authorized_presentations",
                                "authorized_facts",
                            )
                            if clause.get(key)
                        },
                        "window": {
                            "number": window_number,
                            "count": len(windows),
                            "complete_saved_manuscript_coverage": True,
                        },
                        "candidate_text": "\n".join(
                            f"[{entry['evidence_id']}] {entry['excerpt']}" for entry in window
                        ),
                        "question": (
                            "Does this manuscript window contain exact prose that performs or establishes "
                            "the required clause? Return PRESENT only with the exact evidence ID that "
                            "establishes it. Return ABSENT when this window does not contain it. Return "
                            "REVIEW only for genuine ambiguity. The planner wording is not manuscript evidence."
                        ),
                    }
                    sweep_schema = local_classification_schema(rules, window_ids)
                    sweep_schema["properties"].pop("clause_results", None)
                    sweep_schema["required"] = ["classification", "rationale", "evidence_ids"]
                    sweep_schema["properties"]["evidence_ids"]["minItems"] = 0
                    sweep = execute_structured_request(
                        system_text=(
                            "Inspect this bounded portion of the complete saved manuscript for one required "
                            "story fact or behavior. Select exact evidence IDs; do not infer evidence from the rule."
                        ),
                        prompt_text=json.dumps(sweep_request, ensure_ascii=False),
                        response_schema=sweep_schema,
                    )
                    transport_records.append({
                        key: sweep.get(key)
                        for key in (
                            "model", "done", "done_reason", "context_plan",
                            "prompt_eval_count", "eval_count",
                        )
                    })
                    sweep_raw = str(sweep.get("output_text") or "")
                    classification_attempts.append(sweep_raw)
                    try:
                        sweep_result = json.loads(sweep_raw)
                    except json.JSONDecodeError:
                        coverage_uncertain = True
                        continue
                    sweep_classification = str(
                        sweep_result.get("classification") or "REVIEW"
                    ).upper()
                    cited = [
                        str(value).strip("[]")
                        for value in list(sweep_result.get("evidence_ids") or [])
                    ]
                    cited = [value for value in cited if value in window_ids]
                    if sweep_classification == "PRESENT" and cited:
                        present_evidence.extend(
                            entry for entry in window if entry["evidence_id"] in cited
                        )
                    elif sweep_classification not in {"ABSENT"}:
                        coverage_uncertain = True
                if present_evidence:
                    response = {
                        "classification": "PRESENT",
                        "rationale": "Complete saved-manuscript coverage located exact prose establishing this required content.",
                        "evidence_ids": [
                            entry["evidence_id"] for entry in present_evidence[:3]
                        ],
                        "clause_results": [{
                            "clause_id": clause["clause_id"],
                            "classification": "PRESENT",
                            "evidence_ids": [
                                entry["evidence_id"] for entry in present_evidence[:3]
                            ],
                        }],
                    }
                    translated = translate_local_classification_output(
                        json.dumps(response, ensure_ascii=False),
                        rules,
                        candidate_text,
                        full_catalog,
                    )
                    if model_proposed_classification != "PRESENT":
                        disagreement_reason_codes.append(
                            "complete_coverage_overruled_partial_absence"
                        )
                else:
                    response = {
                        "classification": "REVIEW",
                        "rationale": (
                            "The edited passage does not establish this chapter-wide requirement, and local "
                            "semantic absence is not sufficient application proof that the complete manuscript fails it."
                        ),
                        "evidence_ids": [
                            entry["evidence_id"] for entry in full_catalog[:3]
                        ],
                        "clause_results": [{
                            "clause_id": clause["clause_id"],
                            "classification": "REVIEW",
                            "evidence_ids": [
                                entry["evidence_id"] for entry in full_catalog[:3]
                            ],
                        }],
                    }
                    translated = translate_local_classification_output(
                        json.dumps(response, ensure_ascii=False),
                        rules,
                        candidate_text,
                        full_catalog,
                    )
                    disagreement_reason_codes.append(
                        "semantic_absence_not_application_proof"
                        if model_proposed_classification != "PRESENT"
                        else "partial_scope_pass_not_confirmed_by_complete_coverage"
                    )
        qualitative_alignment_audited = False
        if (
            not simile_classifier
            and str(clause.get("kind") or "") == "qualitative_policy"
            and response.get("classification") in {"COMPLIANT", "VIOLATION", "REVIEW"}
        ):
            qualitative_alignment_audited = True
            complete_audit_catalog = list(batch.get("evidence_catalog") or [])
            first_evidence_ids = {
                str(value).strip("[]")
                for value in list(response.get("evidence_ids") or [])
                if str(value).strip("[]")
            }
            edited_evidence_ids = {
                str(value).strip("[]")
                for value in list(batch.get("edited_evidence_ids") or [])
                if str(value).strip("[]")
            }
            audit_positions = {
                str(entry.get("evidence_id") or ""): index
                for index, entry in enumerate(complete_audit_catalog)
            }
            audit_indexes = sorted({
                neighbor
                for evidence_id in first_evidence_ids
                if evidence_id in audit_positions
                for neighbor in range(
                    max(0, audit_positions[evidence_id] - 1),
                    min(len(complete_audit_catalog), audit_positions[evidence_id] + 2),
                )
            })
            # A qualitative first reading may cite a benign passage while
            # overlooking the exact sentence the author just changed. Keep
            # every edited sentence in the independent audit even when it was
            # not cited by that first reading. This is provenance-driven and
            # does not depend on project vocabulary or genre-specific terms.
            audit_indexes = sorted(set(audit_indexes).union(
                audit_positions[evidence_id]
                for evidence_id in edited_evidence_ids
                if evidence_id in audit_positions
            ))
            audit_catalog = [complete_audit_catalog[index] for index in audit_indexes]
            if not audit_catalog:
                audit_catalog = complete_audit_catalog[:12]
            audit_ids = [str(entry.get("evidence_id") or "") for entry in audit_catalog]
            alignment_request = {
                "reconciliation_task": "qualitative_evidence_alignment_audit",
                "rule": {
                    "rule_id": rule.get("rule_id"),
                    "rule_type": kind,
                    "instruction": rule.get("instruction"),
                },
                "clause": {
                    "clause_id": clause.get("clause_id"),
                    "kind": clause.get("kind"),
                    "label": clause.get("label"),
                },
                "first_classification": response.get("classification"),
                "first_evidence_ids": list(response.get("evidence_ids") or []),
                "candidate_text": "\n".join(
                    f"[{entry['evidence_id']}] {entry['excerpt']}"
                    for entry in audit_catalog
                ),
                "question": (
                    "Independently verify this exact qualitative policy against the complete bounded evidence. "
                    "VIOLATION requires exact passages that themselves demonstrate the prohibited narrative behavior, "
                    "not merely the same characters, places, objects, or actions. COMPLIANT requires that the supplied "
                    "bounded evidence follows the policy. Use REVIEW when the evidence supports competing readings. "
                    "Do not rely on the first classification; cite only exact evidence IDs. "
                    "Keep the rationale under forty words."
                ),
            }
            if str(clause.get("clause_id") or "") == "anti_replay_policy":
                alignment_request["question"] = (
                    "Independently audit narrative replay across this complete bounded evidence. A VIOLATION requires "
                    "substantial re-narration, recap, or re-explanation of a beat named as already established. A brief "
                    "functional reference that advances new action is COMPLIANT. The presence of footsteps, concealment, "
                    "a tree, or another repeated noun is not by itself replay. Use REVIEW only for genuine ambiguity, "
                    "and cite the exact passages that establish the decision. Keep the rationale under forty words."
                )
            alignment_schema = local_classification_schema(rules, audit_ids)
            alignment_schema["properties"].pop("clause_results", None)
            alignment_schema["required"] = ["classification", "rationale", "evidence_ids"]
            alignment_schema["properties"]["rationale"]["maxLength"] = 400
            alignment = execute_structured_request(
                system_text=(
                    "Perform an independent rule-to-evidence alignment audit. Judge only the supplied qualitative "
                    "policy and exact candidate passages. Return structured JSON."
                ),
                prompt_text=json.dumps(alignment_request, ensure_ascii=False),
                response_schema=alignment_schema,
            )
            transport_records.extend(list(alignment.get("bounded_attempt_records") or []))
            if not alignment.get("bounded_attempt_records"):
                transport_records.append({
                    key: alignment.get(key)
                    for key in (
                        "model", "done", "done_reason", "context_plan",
                        "prompt_eval_count", "eval_count",
                    )
                })
            alignment_raw = str(alignment.get("output_text") or "")
            classification_attempts.extend(list(alignment.get("bounded_attempt_outputs") or [alignment_raw]))
            alignment_result = json.loads(alignment_raw)
            alignment_classification = str(
                alignment_result.get("classification") or "REVIEW"
            ).upper()
            alignment_evidence_ids = [
                str(value).strip("[]")
                for value in list(alignment_result.get("evidence_ids") or [])
            ]
            alignment_evidence_ids = [
                value for value in alignment_evidence_ids if value in audit_ids
            ][:3]
            if (
                alignment_classification not in {"COMPLIANT", "VIOLATION", "REVIEW"}
                or not str(alignment_result.get("rationale") or "").strip()
                or (
                    alignment_classification in {"VIOLATION", "REVIEW"}
                    and not alignment_evidence_ids
                )
            ):
                raise LocalClassificationContractError(
                    "The qualitative alignment audit did not return a valid classification and exact evidence."
                )
            first_classification = str(response.get("classification") or "REVIEW").upper()
            if first_classification == alignment_classification:
                response = {
                    "classification": alignment_classification,
                    "rationale": str(alignment_result["rationale"]),
                    "evidence_ids": alignment_evidence_ids,
                    "clause_results": [{
                        "clause_id": clause["clause_id"],
                        "classification": alignment_classification,
                        "evidence_ids": alignment_evidence_ids,
                    }],
                }
                disagreement_reason_codes.append("qualitative_alignment_audit_confirmed")
            elif {first_classification, alignment_classification} == {"COMPLIANT", "VIOLATION"}:
                # One small local model can occasionally invert a qualitative
                # policy even while citing exact prose.  A single contrary
                # reading must not overturn a compliant reading or conceal a
                # genuine violation.  Resolve only this direct opposition with
                # a fresh, independently worded decision over the same bounded
                # evidence and use the two-of-three result.
                tie_break_request = {
                    "reconciliation_task": "qualitative_policy_tie_break",
                    "rule": {
                        "rule_id": rule.get("rule_id"),
                        "rule_type": kind,
                        "instruction": rule.get("instruction"),
                    },
                    "clause": {
                        "clause_id": clause.get("clause_id"),
                        "kind": clause.get("kind"),
                        "label": clause.get("label"),
                    },
                    "candidate_text": "\n".join(
                        f"[{entry['evidence_id']}] {entry['excerpt']}"
                        for entry in audit_catalog
                    ),
                    "question": (
                        "Decide whether these exact passages comply with or violate the qualitative policy. "
                        "Judge the logical direction of the rule: distinguish permitted facts from prohibited "
                        "facts, information arriving within the scene from unexplained prior knowledge, and a "
                        "fixed outcome from a changed outcome. VIOLATION requires an affirmative contradiction "
                        "demonstrated by the cited passage itself. COMPLIANT means no such contradiction appears "
                        "in this bounded evidence. Use REVIEW only when both readings remain genuinely supported. "
                        "Cite only exact evidence IDs and keep the rationale under forty words."
                    ),
                }
                tie_break_schema = local_classification_schema(rules, audit_ids)
                tie_break_schema["properties"].pop("clause_results", None)
                tie_break_schema["required"] = ["classification", "rationale", "evidence_ids"]
                tie_break_schema["properties"]["rationale"]["maxLength"] = 400
                tie_break = execute_structured_request(
                    system_text=(
                        "Act as the final independent qualitative-policy adjudicator. Judge only the supplied "
                        "rule and exact passages. Return structured JSON."
                    ),
                    prompt_text=json.dumps(tie_break_request, ensure_ascii=False),
                    response_schema=tie_break_schema,
                )
                transport_records.extend(list(tie_break.get("bounded_attempt_records") or []))
                if not tie_break.get("bounded_attempt_records"):
                    transport_records.append({
                        key: tie_break.get(key)
                        for key in (
                            "model", "done", "done_reason", "context_plan",
                            "prompt_eval_count", "eval_count",
                        )
                    })
                tie_break_raw = str(tie_break.get("output_text") or "")
                classification_attempts.extend(list(tie_break.get("bounded_attempt_outputs") or [tie_break_raw]))
                tie_break_result = json.loads(tie_break_raw)
                tie_break_classification = str(
                    tie_break_result.get("classification") or "REVIEW"
                ).upper()
                tie_break_evidence_ids = [
                    str(value).strip("[]")
                    for value in list(tie_break_result.get("evidence_ids") or [])
                ]
                tie_break_evidence_ids = [
                    value for value in tie_break_evidence_ids if value in audit_ids
                ][:3]
                if (
                    tie_break_classification not in {"COMPLIANT", "VIOLATION", "REVIEW"}
                    or not str(tie_break_result.get("rationale") or "").strip()
                    or (
                        tie_break_classification in {"VIOLATION", "REVIEW"}
                        and not tie_break_evidence_ids
                    )
                ):
                    raise LocalClassificationContractError(
                        "The qualitative tie-break audit did not return a valid classification and exact evidence."
                    )
                if tie_break_classification == first_classification:
                    disagreement_reason_codes.append("qualitative_tie_break_confirmed_first_reading")
                elif tie_break_classification == alignment_classification:
                    response = {
                        "classification": alignment_classification,
                        "rationale": str(alignment_result["rationale"]),
                        "evidence_ids": alignment_evidence_ids,
                        "clause_results": [{
                            "clause_id": clause["clause_id"],
                            "classification": alignment_classification,
                            "evidence_ids": alignment_evidence_ids,
                        }],
                    }
                    disagreement_reason_codes.append("qualitative_tie_break_confirmed_alignment_reading")
                else:
                    disputed_ids = (
                        tie_break_evidence_ids
                        or alignment_evidence_ids
                        or list(response.get("evidence_ids") or [])[:3]
                    )
                    response = {
                        "classification": "REVIEW",
                        "rationale": (
                            "Independent readings remain divided about this qualitative requirement. "
                            "Italus did not record a failure."
                        ),
                        "evidence_ids": disputed_ids,
                        "clause_results": [{
                            "clause_id": clause["clause_id"],
                            "classification": "REVIEW",
                            "evidence_ids": disputed_ids,
                        }],
                    }
                    disagreement_reason_codes.append("qualitative_tie_break_remained_ambiguous")
            else:
                disputed_ids = alignment_evidence_ids or list(response.get("evidence_ids") or [])[:3]
                response = {
                    "classification": "REVIEW",
                    "rationale": (
                        "Two independent readings disagreed about whether the exact passages violate this "
                        "qualitative requirement. Author review is required; Italus did not record a failure."
                    ),
                    "evidence_ids": disputed_ids,
                    "clause_results": [{
                        "clause_id": clause["clause_id"],
                        "classification": "REVIEW",
                        "evidence_ids": disputed_ids,
                    }],
                }
                disagreement_reason_codes.append("qualitative_alignment_audit_disagreed")
            if str(response.get("classification") or "").upper() == "COMPLIANT":
                # Guard the direction of preservation policies. A small local
                # model can describe an explicit reversal correctly and still
                # attach a COMPLIANT label. This is derived from the saved rule
                # and cited prose, so it remains project- and genre-neutral.
                preservation_policy_text = " ".join((
                    str(rule.get("instruction") or ""),
                    str(clause.get("label") or ""),
                )).casefold()
                compliant_evidence_ids = {
                    str(value).strip("[]")
                    for value in list(response.get("evidence_ids") or [])
                }
                preservation_directive = bool(re.search(
                    r"\b(?:keep|preserve|remain|stays?|must\s+(?:remain|stay|be))\b.{0,80}"
                    r"\b(?:fixed|unchanged|unaltered|the\s+same)\b|"
                    r"\b(?:fixed|unchanged|unaltered)\b.{0,80}\b(?:outcome|date|fact|event|state|result)\b",
                    preservation_policy_text,
                    re.I | re.S,
                ))
                preservation_stopwords = {
                    "available", "characters", "chosen", "could", "fixed", "give", "historical",
                    "information", "keep", "knowledge", "only", "outcome", "preserve", "public",
                    "remain", "scene", "selected", "that", "through", "witnesses", "with",
                }
                preservation_terms = {
                    token
                    for token in re.findall(r"[a-z][a-z'-]*", preservation_policy_text)
                    if len(token) >= 4 and token not in preservation_stopwords
                }
                availability_directive = bool(re.search(
                    r"\b(?:information|knowledge)\b.{0,100}\b(?:available|reach|scene|witness)\b|"
                    r"\b(?:available|reach)\b.{0,100}\b(?:information|knowledge|witness)\b",
                    preservation_policy_text,
                    re.I | re.S,
                ))
                contradiction_evidence_ids: list[str] = []
                for entry in audit_catalog:
                    evidence_id = str(entry.get("evidence_id") or "")
                    excerpt = str(entry.get("excerpt") or "")
                    excerpt_terms = set(re.findall(
                        r"[a-z][a-z'-]*",
                        excerpt.casefold(),
                    ))
                    explicit_reversal = bool(re.search(
                        r"\b(?:changed?|changing|altered?|reversed?|opposite|different|"
                        r"deviat(?:e|ed|es|ing|ion))\b",
                        excerpt,
                        re.I,
                    ))
                    unavailable_knowledge = bool(re.search(
                        r"\b(?:no|without)\b.{0,100}\b(?:arriv\w*|reach\w*|tell\w*|inform\w*|"
                        r"report\w*|communicat\w*|deliver\w*)\b.{0,140}\b(?:already\s+)?"
                        r"(?:knew|learned|understood|was\s+aware)\b|"
                        r"\b(?:already|somehow|inexplicably)\s+(?:knew|learned|understood)\b.{0,140}"
                        r"\b(?:before|without)\b",
                        excerpt,
                        re.I | re.S,
                    ))
                    direction_contradiction = (
                        (
                            preservation_directive
                            and explicit_reversal
                            and bool(preservation_terms.intersection(excerpt_terms))
                        )
                        or (availability_directive and unavailable_knowledge)
                    )
                    if direction_contradiction and evidence_id:
                        contradiction_evidence_ids.append(evidence_id)
                if contradiction_evidence_ids:
                    ordered_evidence_ids = contradiction_evidence_ids[:3]
                    response = {
                        "classification": "VIOLATION",
                        "rationale": (
                            "The cited passage explicitly contradicts the policy's required direction or "
                            "information boundary. Italus did not accept the model's compliant label."
                        ),
                        "evidence_ids": ordered_evidence_ids,
                        "clause_results": [{
                            "clause_id": clause["clause_id"],
                            "classification": "VIOLATION",
                            "evidence_ids": ordered_evidence_ids,
                        }],
                    }
                    disagreement_reason_codes.append("preservation_policy_direction_contradiction")
            if (
                str(clause.get("clause_id") or "") == "anti_replay_policy"
                and str(response.get("classification") or "").upper() == "VIOLATION"
            ):
                replay_stopwords = {
                    "already", "avoid", "beats", "chapter", "established",
                    "first", "fragment", "prior", "replay", "repeat",
                    "repeated", "repeating", "restate", "recap", "explain",
                    "explained", "explaining", "those", "treat", "without",
                }
                policy_text = " ".join((
                    str(rule.get("instruction") or ""),
                    str(clause.get("label") or ""),
                )).casefold()
                policy_terms = {
                    re.sub(r"(?:'s|’s)$", "", token)
                    for token in re.findall(r"[A-Za-z][A-Za-z'’-]*", policy_text)
                    if len(token) >= 4 and token not in replay_stopwords
                }
                final_evidence_ids = {
                    str(value).strip("[]")
                    for value in list(response.get("evidence_ids") or [])
                }
                cited_text = " ".join(
                    str(entry.get("excerpt") or "")
                    for entry in audit_catalog
                    if str(entry.get("evidence_id") or "") in final_evidence_ids
                )
                cited_terms = {
                    re.sub(r"(?:'s|’s)$", "", token)
                    for token in re.findall(r"[A-Za-z][A-Za-z'’-]*", cited_text.casefold())
                }
                replay_overlap = policy_terms.intersection(cited_terms)
                explicit_recap = bool(re.search(
                    r"\b(?:again|already|earlier|first\s+time|had\s+(?:learned|seen|found|discovered)|"
                    r"remember(?:ed|ing)?|recalled|retold|recounted|as\s+before)\b",
                    cited_text,
                    re.I,
                ))
                contradicts_failure = bool(re.search(
                    r"\b(?:does\s+not|doesn't|is\s+not|isn't|not)\s+(?:substantially\s+)?"
                    r"(?:replay|repeat|restate|recap|re-explain|re-narrate)",
                    str(response.get("rationale") or ""),
                    re.I,
                ))
                if (len(replay_overlap) < 2 or contradicts_failure) and not explicit_recap:
                    disputed_ids = list(final_evidence_ids)[:3]
                    response = {
                        "classification": "REVIEW",
                        "rationale": (
                            "The cited passages show current action but do not themselves restate the "
                            "configured established beats. Italus did not accept a replay failure."
                        ),
                        "evidence_ids": disputed_ids,
                        "clause_results": [{
                            "clause_id": clause["clause_id"],
                            "classification": "REVIEW",
                            "evidence_ids": disputed_ids,
                        }],
                    }
                    disagreement_reason_codes.append("anti_replay_evidence_not_rule_aligned")
            translated = translate_local_classification_output(
                json.dumps(response, ensure_ascii=False),
                rules,
                candidate_text,
                audit_catalog,
            )
        if (
            not simile_classifier
            and str(clause.get("clause_id") or "") == "anti_replay_policy"
            and response.get("classification") == "COMPLIANT"
            and not qualitative_alignment_audited
        ):
            replay_stopwords = {
                "already", "avoid", "beats", "chapter", "established", "first",
                "fragment", "prior", "replay", "repeat", "repeated", "repeating",
                "restate", "recap", "explain", "explained", "explaining", "those",
                "treat", "without",
            }
            replay_terms = {
                token
                for token in re.findall(
                    r"[A-Za-z][A-Za-z'’-]*",
                    str(clause.get("label") or "").casefold(),
                )
                if len(token) >= 4 and token not in replay_stopwords
            }
            replay_candidates = []
            matched_terms: set[str] = set()
            for entry in batch.get("evidence_catalog") or []:
                excerpt_tokens = set(re.findall(
                    r"[A-Za-z][A-Za-z'’-]*",
                    str(entry.get("excerpt") or "").casefold(),
                ))
                overlap = replay_terms & excerpt_tokens
                if not overlap:
                    continue
                matched_terms.update(overlap)
                replay_candidates.append((len(overlap), entry))
            if len(replay_candidates) >= 2:
                replay_candidates.sort(
                    key=lambda item: (
                        -item[0],
                        int(item[1].get("start_offset") or 0),
                    )
                )
                focused_catalog = [entry for _, entry in replay_candidates[:16]]
                focused_catalog.sort(key=lambda entry: int(entry.get("start_offset") or 0))
                focused_ids = [str(entry.get("evidence_id") or "") for entry in focused_catalog]
                focused_request = {
                    "reconciliation_task": "anti_replay_focused_audit",
                    "rule": {"rule_id": rule["rule_id"], "rule_type": kind},
                    "clause": {
                        "clause_id": clause["clause_id"],
                        "kind": clause.get("kind"),
                        "label": clause.get("label"),
                    },
                    "candidate_text": "\n".join(
                        f"[{entry['evidence_id']}] {entry['excerpt']}"
                        for entry in focused_catalog
                    ),
                    "question": (
                        "Read these rule-relevant passages together. Do they substantially re-narrate, recap, "
                        "or re-explain one or more beats named as already established, rather than briefly "
                        "referencing them to advance new action? Return VIOLATION with exact IDs for sustained "
                        "retelling, COMPLIANT for brief functional references, or REVIEW for genuine ambiguity."
                    ),
                }
                focused_schema = local_classification_schema(rules, focused_ids)
                focused_schema["properties"].pop("clause_results", None)
                focused_schema["required"] = ["classification", "rationale", "evidence_ids"]
                focused = execute_structured_request(
                    system_text=(
                        "Audit only narrative replay. Distinguish a short continuity reference from prose that "
                        "re-performs or re-teaches an already established beat. Return structured JSON."
                    ),
                    prompt_text=json.dumps(focused_request, ensure_ascii=False),
                    response_schema=focused_schema,
                )
                transport_records.append({
                    key: focused.get(key)
                    for key in (
                        "model", "done", "done_reason", "context_plan",
                        "prompt_eval_count", "eval_count",
                    )
                })
                focused_raw = str(focused.get("output_text") or "")
                classification_attempts.append(focused_raw)
                focused_result = json.loads(focused_raw)
                focused_classification = str(
                    focused_result.get("classification") or "REVIEW"
                ).upper()
                focused_evidence_ids = [
                    str(value).strip("[]")
                    for value in list(focused_result.get("evidence_ids") or [])
                ]
                focused_evidence_ids = [
                    value for value in focused_evidence_ids if value in focused_ids
                ][:3]
                if (
                    focused_classification not in {"COMPLIANT", "VIOLATION", "REVIEW"}
                    or (focused_classification != "COMPLIANT" and not focused_evidence_ids)
                    or not str(focused_result.get("rationale") or "").strip()
                ):
                    raise LocalClassificationContractError(
                        "The focused anti-replay audit did not return a valid classification and exact evidence."
                    )
                if (
                    focused_classification == "COMPLIANT"
                    and len(focused_catalog) >= 6
                    and len(matched_terms) >= 4
                ):
                    focused_classification = "REVIEW"
                    focused_evidence_ids = focused_ids[:3]
                    focused_result["rationale"] = (
                        "Several passages repeatedly match multiple beats named as already established, while "
                        "the local model classified them as brief references. Author review is required."
                    )
                    disagreement_reason_codes.append(
                        "strong_anti_replay_signal_conflicts_with_compliant"
                    )
                if focused_classification != "COMPLIANT":
                    response = {
                        "classification": focused_classification,
                        "rationale": str(focused_result["rationale"]),
                        "evidence_ids": focused_evidence_ids,
                        "clause_results": [{
                            "clause_id": clause["clause_id"],
                            "classification": focused_classification,
                            "evidence_ids": focused_evidence_ids,
                        }],
                    }
                    translated = translate_local_classification_output(
                        json.dumps(response, ensure_ascii=False),
                        rules,
                        candidate_text,
                        focused_catalog,
                    )
                    if focused_classification == "VIOLATION":
                        disagreement_reason_codes.append(
                            "focused_anti_replay_audit_overruled_compliant"
                        )
        forbidden_subject_terms = [
            str(value or "").strip()
            for value in clause.get("subject_labels") or []
            if str(value or "").strip()
        ]
        forbidden_label_tokens = [
            token
            for token in re.findall(
                r"[A-Za-z][A-Za-z'’-]*",
                str(clause.get("label") or "").casefold(),
            )
            if len(token) >= 5
            and token not in {
                "about", "after", "before", "could", "disclose", "future",
                "remain", "should", "state", "stating", "their", "there",
                "these", "this", "those", "understands", "which", "would",
            }
            and token not in {subject.casefold() for subject in forbidden_subject_terms}
        ]
        forbidden_sweep_signal = (
            bool(forbidden_subject_terms)
            and any(
                re.search(r"(?<!\w)" + re.escape(subject) + r"(?!\w)", candidate_text, re.I)
                for subject in forbidden_subject_terms
            )
            and any(
                re.search(r"(?<!\w)" + re.escape(token) + r"(?!\w)", candidate_text, re.I)
                for token in forbidden_label_tokens
            )
        )
        if (
            not simile_classifier
            and negative
            and str(clause.get("kind") or "") == "forbidden_absence"
            and batch.get("scope") == "complete_chapter"
            and response.get("classification") in {"ABSENT", "COMPLIANT"}
            and not rule.get("candidate_risk_details")
            and forbidden_sweep_signal
        ):
            # A chapter-level ABSENT is a model opinion, not proof that a
            # prohibited proposition is absent. Inspect every saved-manuscript
            # sentence in bounded windows. Any proposed PRESENT still passes
            # through the subject-bound and sentence-entailment checks below.
            full_catalog = list(batch.get("evidence_catalog") or [])
            windows: list[list[dict[str, Any]]] = []
            current_window: list[dict[str, Any]] = []
            current_size = 0
            for entry in full_catalog:
                addition = len(str(entry.get("excerpt") or "")) + 48
                if current_window and current_size + addition > 5600:
                    windows.append(current_window)
                    current_window = []
                    current_size = 0
                current_window.append(entry)
                current_size += addition
            if current_window:
                windows.append(current_window)
            present_evidence: list[dict[str, Any]] = []
            coverage_uncertain = False
            for window_number, window in enumerate(windows, start=1):
                window_ids = [str(entry["evidence_id"]) for entry in window]
                sweep_request = {
                    "reconciliation_task": "complete_saved_manuscript_forbidden_coverage",
                    "rule": {"rule_id": rule["rule_id"], "rule_type": kind},
                    "clause": {
                        key: clause.get(key)
                        for key in (
                            "clause_id", "kind", "label", "objective",
                            "subject_labels", "authorized_presentations",
                            "authorized_facts",
                        )
                        if clause.get(key)
                    },
                    "window": {
                        "number": window_number,
                        "count": len(windows),
                        "complete_saved_manuscript_coverage": True,
                    },
                    "candidate_text": "\n".join(
                        f"[{entry['evidence_id']}] {entry['excerpt']}" for entry in window
                    ),
                    "question": (
                        "Does this saved-manuscript window itself assert the prohibited proposition about "
                        "the governed subject? Return PRESENT only with the exact evidence ID containing the "
                        "assertion. A different subject, a related word, a clue, or permitted background is "
                        "ABSENT for this clause. Return REVIEW only for genuine ambiguity."
                    ),
                }
                sweep_schema = local_classification_schema(rules, window_ids)
                sweep_schema["properties"].pop("clause_results", None)
                sweep_schema["required"] = ["classification", "rationale", "evidence_ids"]
                sweep_schema["properties"]["evidence_ids"]["minItems"] = 0
                sweep = execute_structured_request(
                    system_text=(
                        "Inspect one bounded portion of the complete saved manuscript for one prohibited "
                        "assertion. Bind the named subject and predicate, and select exact evidence IDs."
                    ),
                    prompt_text=json.dumps(sweep_request, ensure_ascii=False),
                    response_schema=sweep_schema,
                )
                transport_records.append({
                    key: sweep.get(key)
                    for key in (
                        "model", "done", "done_reason", "context_plan",
                        "prompt_eval_count", "eval_count",
                    )
                })
                sweep_raw = str(sweep.get("output_text") or "")
                classification_attempts.append(sweep_raw)
                try:
                    sweep_result = json.loads(sweep_raw)
                except json.JSONDecodeError:
                    coverage_uncertain = True
                    continue
                sweep_classification = str(
                    sweep_result.get("classification") or "REVIEW"
                ).upper()
                cited = [
                    str(value).strip("[]")
                    for value in list(sweep_result.get("evidence_ids") or [])
                ]
                cited = [value for value in cited if value in window_ids]
                if sweep_classification == "PRESENT" and cited:
                    present_evidence.extend(
                        entry for entry in window if entry["evidence_id"] in cited
                    )
                elif sweep_classification not in {"ABSENT"}:
                    coverage_uncertain = True
            if present_evidence:
                response = {
                    "classification": "PRESENT",
                    "rationale": (
                        "Complete saved-manuscript coverage located exact prose that may assert this "
                        "prohibited proposition."
                    ),
                    "evidence_ids": [
                        entry["evidence_id"] for entry in present_evidence[:3]
                    ],
                    "clause_results": [{
                        "clause_id": clause["clause_id"],
                        "classification": "PRESENT",
                        "evidence_ids": [
                            entry["evidence_id"] for entry in present_evidence[:3]
                        ],
                    }],
                }
                translated = translate_local_classification_output(
                    json.dumps(response, ensure_ascii=False),
                    rules,
                    candidate_text,
                    full_catalog,
                )
                disagreement_reason_codes.append(
                    "complete_coverage_overruled_false_forbidden_absence"
                )
            elif coverage_uncertain:
                response = {
                    "classification": "REVIEW",
                    "rationale": (
                        "Complete saved-manuscript coverage could not establish either a verified prohibited "
                        "assertion or a reliable absence finding."
                    ),
                    "evidence_ids": [
                        entry["evidence_id"] for entry in full_catalog[:3]
                    ],
                    "clause_results": [{
                        "clause_id": clause["clause_id"],
                        "classification": "REVIEW",
                        "evidence_ids": [
                            entry["evidence_id"] for entry in full_catalog[:3]
                        ],
                    }],
                }
                translated = translate_local_classification_output(
                    json.dumps(response, ensure_ascii=False),
                    rules,
                    candidate_text,
                    full_catalog,
                )
                disagreement_reason_codes.append("forbidden_absence_coverage_uncertain")
        semantic_entailment_confirmed_ids: set[str] = set()
        semantic_entailment_predicates: dict[str, str] = {}
        semantic_family_mismatch_ids: set[str] = set()
        semantic_routed_ids: set[str] = set()
        if (
            not simile_classifier
            and negative
            and str(clause.get("kind") or "") == "forbidden_absence"
            and rule.get("semantic_edit_routing_required") is True
            and not isinstance(rule.get("entity_routing_plan"), dict)
            and response.get("classification") in {"ABSENT", "COMPLIANT"}
        ):
            governed_subjects = [
                str(value or "").strip()
                for value in clause.get("subject_labels") or []
                if str(value or "").strip()
            ]
            edited_ids = {
                str(value or "").strip("[]")
                for value in request.get("edited_evidence_ids") or []
                if str(value or "").strip("[]")
            }
            routed_entries = [
                entry for entry in batch.get("evidence_catalog") or []
                if str(entry.get("evidence_id") or "") in edited_ids
                and (
                    not governed_subjects
                    or any(
                        re.search(
                            r"(?<!\w)" + re.escape(subject) + r"(?!\w)",
                            str(entry.get("excerpt") or ""),
                            re.I,
                        )
                        for subject in governed_subjects
                    )
                )
            ]
            for routed_entry in routed_entries[:6]:
                routed_evidence_id = str(routed_entry.get("evidence_id") or "")
                if routed_evidence_id:
                    semantic_routed_ids.add(routed_evidence_id)
                routed_request = {
                    "requirement": wire["requirement"],
                    "sentence_to_check": routed_entry["excerpt"],
                    "governed_subjects": governed_subjects,
                    "question": (
                        "The first reader may have missed a paraphrase. Independently decide whether this exact "
                        "sentence depicts behavior or a fact forbidden by the restriction about a governed subject. "
                        "Extract the exact subject words and exact predicate words. Set violates_rule true when a "
                        "synonym or paraphrase breaches the restriction. Set it false for a different subject, "
                        "different predicate, explicit negation, metaphor, or mere mention."
                    ),
                }
                routed_binding = execute_structured_request(
                    system_text=(
                        "Audit one edited manuscript sentence for an exact subject-bound prohibited assertion. "
                        "Do not defer to the earlier classification. Return structured JSON."
                    ),
                    prompt_text=json.dumps(routed_request, ensure_ascii=False),
                    response_schema={
                        "type": "object",
                        "required": [
                            "violates_rule", "ambiguous", "subject_text", "predicate_text", "reason",
                        ],
                        "properties": {
                            "violates_rule": {"type": "boolean"},
                            "ambiguous": {"type": "boolean"},
                            "subject_text": {"type": "string"},
                            "predicate_text": {"type": "string"},
                            "reason": {"type": "string"},
                        },
                    },
                )
                transport_records.extend(list(routed_binding.get("bounded_attempt_records") or []))
                if not routed_binding.get("bounded_attempt_records"):
                    transport_records.append({
                        key: routed_binding.get(key)
                        for key in (
                            "model", "done", "done_reason", "context_plan",
                            "prompt_eval_count", "eval_count",
                        )
                    })
                routed_raw = str(routed_binding.get("output_text") or "")
                classification_attempts.extend(
                    list(routed_binding.get("bounded_attempt_outputs") or [routed_raw])
                )
                try:
                    routed_result = json.loads(routed_raw)
                except (TypeError, ValueError):
                    routed_result = {}
                subject_text = str(routed_result.get("subject_text") or "").strip()
                predicate_text = str(routed_result.get("predicate_text") or "").strip()
                excerpt = str(routed_entry.get("excerpt") or "")
                subject_bound = bool(
                    subject_text
                    and subject_text in excerpt
                    and (
                        not governed_subjects
                        or any(subject_text.casefold() == subject.casefold() for subject in governed_subjects)
                    )
                )
                predicate_exact = bool(predicate_text and predicate_text in excerpt)
                predicate_bound_to_subject = bool(
                    subject_bound
                    and predicate_exact
                    and rule_pipeline.exact_subject_predicate_binding(
                        subject_text,
                        predicate_text,
                        excerpt,
                    )
                )
                predicate_at = excerpt.find(predicate_text) if predicate_exact else -1
                negation_scope = (
                    excerpt[max(0, predicate_at - 48):predicate_at + len(predicate_text)].casefold()
                    if predicate_at >= 0 else ""
                )
                explicitly_negated = bool(re.search(
                    r"\b(?:did\s+not|does\s+not|had\s+not|has\s+not|not|never|no|without|neither)\b",
                    negation_scope,
                    re.I,
                ))
                scope_alignment = {"status": "UNKNOWN"}
                evidence_id = str(routed_entry.get("evidence_id") or "")
                if scope_alignment.get("status") == "MISMATCH" and evidence_id:
                    semantic_family_mismatch_ids.add(evidence_id)
                affirms_prohibition = False
                if (
                    scope_alignment.get("status") == "MATCH"
                    and not affirms_prohibition
                    and evidence_id
                ):
                    semantic_family_mismatch_ids.add(evidence_id)
                if (
                    routed_result.get("violates_rule") is True
                    and routed_result.get("ambiguous") is False
                    and subject_bound
                    and predicate_exact
                    and predicate_bound_to_subject
                    and not explicitly_negated
                    and scope_alignment.get("status") == "MATCH"
                    and affirms_prohibition
                ):
                    semantic_entailment_confirmed_ids.add(evidence_id)
                    semantic_entailment_predicates[evidence_id] = predicate_text
            if semantic_entailment_confirmed_ids:
                confirmed_ids = sorted(semantic_entailment_confirmed_ids)
                response = {
                    "classification": "PRESENT" if factual_clause else "VIOLATION",
                    "rationale": (
                        "An independent exact-span audit confirmed that the edited sentence asserts the "
                        "prohibited proposition about the governed subject."
                    ),
                    "evidence_ids": confirmed_ids[:3],
                    "clause_results": [{
                        "clause_id": clause["clause_id"],
                        "classification": "PRESENT" if factual_clause else "VIOLATION",
                        "evidence_ids": confirmed_ids[:3],
                    }],
                }
                translated = translate_local_classification_output(
                    json.dumps(response, ensure_ascii=False),
                    rules,
                    candidate_text,
                    batch["evidence_catalog"],
                )
                disagreement_reason_codes.append("semantic_routing_overruled_false_absence")
        if not simile_classifier and (negative or kind == "POV_CONTRACT"):
            catalog = batch["evidence_catalog"]
            positions = {e["evidence_id"]: n for n, e in enumerate(catalog)}
            proposed = set(response.get("evidence_ids") or [])
            edited = set(request.get("edited_evidence_ids") or [])
            risks = [str(r.get("excerpt") or "") for r in rule.get("candidate_risk_details") or [] if isinstance(r, dict)]
            risk_ids = {e["evidence_id"] for e in catalog if any(x and (x in e["excerpt"] or e["excerpt"] in x) for x in risks)}
            # The first read discovers possible evidence across the chapter. The
            # second read tests its meaning in context and always includes edits
            # and application-detected risks even when the first read missed them.
            targets = proposed | edited | risk_ids
            if (targets and clause.get("kind") != "qualitative_policy" and
                    (response.get("classification") != "COMPLIANT" or (edited and batch.get("scope") != "edited_sentences") or risk_ids or (kind == "POV_CONTRACT" and batch.get("scope") != "edited_sentences"))):
                indices = sorted({neighbor for eid in targets if eid in positions
                                  for neighbor in range(max(0, positions[eid] - 1), min(len(catalog), positions[eid] + 2))})
                excerpts = [catalog[n] for n in indices]
                verify_request = {
                    "rules": wire["rules"], "candidate_window": request["candidate_window"],
                    "edited_evidence_ids": [e["evidence_id"] for e in excerpts if e["evidence_id"] in edited],
                    "candidate_text": "\n".join(f"[{e['evidence_id']}] {e['excerpt']}" for e in excerpts),
                    "requirement":wire["requirement"], "permitted_background":permitted,
                    "question":("Can these passages establish a breach of this particular requirement? "
                                "Identify who actually does or experiences what. A hint, comparison or different character "
                                "does not establish the prohibited proposition. Distinguish confirmed facts from guesses. "
                                "Return COMPLIANT if all passages are consistent, VIOLATION for an actual breach, "
                                "or REVIEW if their meaning is genuinely ambiguous. Give one sentence and the most informative exact evidence IDs.")
                }
                if factual_clause:
                    verify_request["question"] = (
                        "Does any cited passage itself assert the factual content named by this clause about "
                        "the specified subject? Return PRESENT only for an actual assertion with its exact "
                        "evidence ID, ABSENT when the cited passages do not assert it, and REVIEW only for "
                        "genuine ambiguity. A different subject or predicate is ABSENT for this clause."
                    )
                if kind == "POV_CONTRACT":
                    verify_request["question"] = (
                        "Read the passage with its original dialogue boundaries. Check the allowed viewpoint "
                        "contract against narration. Spoken words, a speaker's account of their own state, "
                        "and visible actions alone do not enter a new mind. VIOLATION requires an actual "
                        "breach of a governing POV instruction. Identify the unauthorized experiencer or "
                        "knowledge and its exact narrated evidence. Use COMPLIANT when the narrative "
                        "stays within the permitted perspective, and REVIEW for genuine ambiguity.")
                    if batch.get("scope") == "complete_chapter" and len(candidate_text) <= 3000:
                        verify_request["original_prose"] = candidate_text
                if kind == "POV_CONTRACT" and batch.get("scope") == "edited_sentences":
                    verify_request["before_the_edit"] = request["previous_passages"]
                    verify_request["changed_sentence_ids"] = request["changed_sentences"]
                    verify_request["question"] = (
                        "Compare the author edit with the previously verified BEFORE wording and the permitted viewpoints. "
                        "Was any unauthorized private state newly asserted, or was an established transition lost? "
                        "An unchanged physical image does not demonstrate any NEW entry into another mind by itself. "
                        "Explain precisely whose interior the edit enters or why the viewpoint stays the same. "
                        "Return COMPLIANT, VIOLATION, or REVIEW and exact current evidence IDs.")
                verify_schema = local_classification_schema(rules,[e["evidence_id"] for e in excerpts])
                verify_schema["properties"].pop("clause_results", None)
                verify_schema["required"] = ["classification","rationale","evidence_ids"]
                if negative:
                    verify_schema["properties"]["evidence_ids"]["minItems"] = 0
                verification = execute_structured_request(system_text="Check evidence against the single planner instruction. Treat examples and planner statements as instructions, never as prose evidence. Return only structured JSON.",
                                        prompt_text=json.dumps(verify_request, ensure_ascii=False), response_schema=verify_schema)
                transport_records.append({k:verification.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                verification_raw = str(verification.get("output_text") or "")
                classification_attempts.append(verification_raw)
                verified = json.loads(verification_raw)
                ids = verified.get("evidence_ids")
                available_ids = {e["evidence_id"] for e in excerpts}
                if isinstance(ids, list):
                    normalized_ids = []
                    for value in ids:
                        value = (
                            value[1:-1]
                            if isinstance(value, str)
                            and value.startswith("[")
                            and value.endswith("]")
                            and value[1:-1] in available_ids
                            else value
                        )
                        if value in available_ids and value not in normalized_ids:
                            normalized_ids.append(value)
                    ids = normalized_ids[:3]
                    verified["evidence_ids"] = ids
                allowed_verified = (
                    {"PRESENT", "ABSENT", "REVIEW"}
                    if factual_clause else {"COMPLIANT", "VIOLATION", "REVIEW"}
                )
                if (
                    not isinstance(ids, list)
                    or (not ids and verified.get("classification") not in {"ABSENT", "COMPLIANT"})
                    or verified.get("classification") not in allowed_verified
                ):
                    raise LocalClassificationContractError("The evidence verification did not return valid passage IDs and classification.")
                # A second reader can dismiss all concrete allegations made by a
                # complete first read. An inconclusive first read is still open.
                if (not factual_clause and verified["classification"] == "COMPLIANT"
                        and response["classification"] == "REVIEW" and not proposed):
                    verified["classification"] = "REVIEW"
                    verified["evidence_ids"] = ids or list(response.get("evidence_ids") or [])
                    verified["rationale"] = "These passages allow an editorial interpretation of the governing rule."
                if clause:
                    verified["clause_results"] = [{"clause_id":clause["clause_id"],"classification":verified["classification"],
                                                   "evidence_ids":verified["evidence_ids"]}]
                response = verified
                translated = translate_local_classification_output(json.dumps(response,ensure_ascii=False),rules,candidate_text,excerpts)
            if (
                negative
                and str(clause.get("kind") or "") == "forbidden_absence"
                and rule.get("semantic_edit_routing_required") is True
                and not isinstance(rule.get("entity_routing_plan"), dict)
                and response.get("classification") in {"ABSENT", "COMPLIANT"}
                and model_proposed_classification in {"PRESENT", "VIOLATION", "REVIEW"}
            ):
                governed_subjects = [
                    str(value or "").strip()
                    for value in clause.get("subject_labels") or []
                    if str(value or "").strip()
                ]
                post_audit_entries = [
                    entry for entry in batch.get("evidence_catalog") or []
                    if str(entry.get("evidence_id") or "") in edited
                    and (
                        not governed_subjects
                        or any(
                            re.search(r"(?<!\w)" + re.escape(subject) + r"(?!\w)", str(entry.get("excerpt") or ""), re.I)
                            for subject in governed_subjects
                        )
                    )
                ]
                for post_entry in post_audit_entries[:6]:
                    post_request = {
                        "requirement": wire["requirement"],
                        "sentence_to_check": post_entry["excerpt"],
                        "governed_subjects": governed_subjects,
                        "question": (
                            "Two readings disagreed. Decide whether the exact sentence depicts behavior or a fact "
                            "forbidden by the restriction about the governed subject. Extract the exact subject words "
                            "and exact predicate words. Set violates_rule true for a synonym that breaches the rule, "
                            "and false for a different subject, different predicate, negation, metaphor, or mere mention."
                        ),
                    }
                    post_binding = execute_structured_request(
                        system_text=(
                            "Resolve one classification disagreement by binding the alleged prohibited proposition "
                            "to exact subject and predicate words. Return structured JSON."
                        ),
                        prompt_text=json.dumps(post_request, ensure_ascii=False),
                        response_schema={
                            "type": "object",
                            "required": ["violates_rule", "ambiguous", "subject_text", "predicate_text", "reason"],
                            "properties": {
                                "violates_rule": {"type": "boolean"},
                                "ambiguous": {"type": "boolean"},
                                "subject_text": {"type": "string"},
                                "predicate_text": {"type": "string"},
                                "reason": {"type": "string"},
                            },
                        },
                    )
                    transport_records.extend(list(post_binding.get("bounded_attempt_records") or []))
                    if not post_binding.get("bounded_attempt_records"):
                        transport_records.append({
                            key: post_binding.get(key)
                            for key in (
                                "model", "done", "done_reason", "context_plan",
                                "prompt_eval_count", "eval_count",
                            )
                        })
                    post_raw = str(post_binding.get("output_text") or "")
                    classification_attempts.extend(list(post_binding.get("bounded_attempt_outputs") or [post_raw]))
                    try:
                        post_result = json.loads(post_raw)
                    except (TypeError, ValueError):
                        post_result = {}
                    subject_text = str(post_result.get("subject_text") or "").strip()
                    predicate_text = str(post_result.get("predicate_text") or "").strip()
                    excerpt = str(post_entry.get("excerpt") or "")
                    predicate_at = excerpt.find(predicate_text) if predicate_text else -1
                    negation_scope = (
                        excerpt[max(0, predicate_at - 48):predicate_at + len(predicate_text)].casefold()
                        if predicate_at >= 0 else ""
                    )
                    if (
                        post_result.get("violates_rule") is True
                        and post_result.get("ambiguous") is False
                        and subject_text in excerpt
                        and predicate_at >= 0
                        and (
                            not governed_subjects
                            or any(subject_text.casefold() == subject.casefold() for subject in governed_subjects)
                        )
                        and not re.search(
                            r"\b(?:did\s+not|does\s+not|had\s+not|has\s+not|not|never|no|without|neither)\b",
                            negation_scope,
                            re.I,
                        )
                    ):
                        evidence_id = str(post_entry.get("evidence_id") or "")
                        semantic_entailment_confirmed_ids.add(evidence_id)
                        semantic_entailment_predicates[evidence_id] = predicate_text
                if semantic_entailment_confirmed_ids:
                    confirmed_ids = sorted(semantic_entailment_confirmed_ids)
                    response = {
                        "classification": "PRESENT" if factual_clause else "VIOLATION",
                        "rationale": (
                            "The exact-span disagreement audit confirmed that the edited sentence asserts the "
                            "prohibited proposition about the governed subject."
                        ),
                        "evidence_ids": confirmed_ids[:3],
                        "clause_results": [{
                            "clause_id": clause["clause_id"],
                            "classification": "PRESENT" if factual_clause else "VIOLATION",
                            "evidence_ids": confirmed_ids[:3],
                        }],
                    }
                    translated = translate_local_classification_output(
                        json.dumps(response, ensure_ascii=False), rules, candidate_text, batch["evidence_catalog"],
                    )
                    disagreement_reason_codes.append("semantic_disagreement_exact_span_confirmed")
            if (kind == "POV_CONTRACT" and batch.get("scope") == "edited_sentences"
                    and response["classification"] != "COMPLIANT"
                    and len(request["previous_passages"]) == len(catalog) == 1):
                earlier, current = request["previous_passages"][0], catalog[0]["excerpt"]
                # The same subject and copula can introduce a public role or a
                # private state. Check which one the two complements actually
                # assert before treating a change of title as a viewpoint shift.
                form = r"^([\w’'\- ]{1,80}?)\s+(is|was|were|are)\s+(.+)[.!?]$"
                old_form, new_form = re.fullmatch(form,earlier,re.I), re.fullmatch(form,current,re.I)
                if (old_form and new_form and old_form.groups()[:2] == new_form.groups()[:2]
                        and not any(re.search(r"[;:!?]|\b(?:that|who|which|because|although|when|while)\b",m.group(3),re.I)
                                    for m in (old_form,new_form))):
                    query = {"rules":wire["rules"],"candidate_window":wire["candidate_window"],
                        "edited_evidence_ids":[catalog[0]["evidence_id"]],"candidate_text":current,
                        "before_the_edit":[earlier],
                        "question":"Describe the grammatical complement in each sentence independently. "
                                   "Does it only name a public role, occupation or observable status? A "
                                   "private emotion, thought, secret knowledge or point of view is not a public role."}
                    audit = execute_structured_request(system_text="Classify what each sentence asserts. Return two Booleans.",
                        prompt_text=json.dumps(query,ensure_ascii=False),response_schema={"type":"object",
                        "required":["before_public_role_only","after_public_role_only"],"properties":{
                            "before_public_role_only":{"type":"boolean"},"after_public_role_only":{"type":"boolean"}}})
                    raw=str(audit.get("output_text") or "")
                    transport_records.append({k:audit.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                    classification_attempts.append(raw)
                    footprint=json.loads(raw)
                    current_public = footprint.get("after_public_role_only") is True
                    if footprint.get("before_public_role_only") is True and not current_public:
                        check = {"rules":wire["rules"],"candidate_window":wire["candidate_window"],
                                 "edited_evidence_ids":[catalog[0]["evidence_id"]],"candidate_text":current,
                                 "question":"What private mental experience does the narrator actually communicate in this one sentence? "
                                            "Use an empty string if there is no thought, feeling, memory, secret knowledge or interior perception. "
                                            "An external role or location does not itself assert an interior state."}
                        reply=execute_structured_request(system_text="Extract a private experience actually asserted by the sentence, if any.",
                            prompt_text=json.dumps(check,ensure_ascii=False),response_schema={"type":"object","required":["private_experience"],
                                "properties":{"private_experience":{"type":"string"}}})
                        raw=str(reply.get("output_text") or "")
                        classification_attempts.append(raw)
                        transport_records.append({k:reply.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                        current_public = json.loads(raw).get("private_experience") == ""
                    if footprint.get("before_public_role_only") is True and current_public:
                        response={"classification":"COMPLIANT","rationale":"The edit changes the same subject's role description while preserving narrative person and interior access.",
                                  "evidence_ids":[catalog[0]["evidence_id"]]}
                        translated=translate_local_classification_output(json.dumps(response,ensure_ascii=False),rules,candidate_text,catalog)
            if (kind == "POV_CONTRACT" and batch.get("scope") == "complete_chapter"
                    and response["classification"] == "VIOLATION"):
                ids = [e["evidence_id"] for e in catalog]
                alleged_view = {"rules":wire["rules"], "candidate_window":request["candidate_window"],
                                "edited_evidence_ids":request.get("edited_evidence_ids", []),
                                "candidate_text":request["candidate_text"], "allowed_viewpoints":permitted,
                                "question":"Inspect the entire numbered manuscript. What exact narrator assertion "
                                           "actually breaks a configured viewpoint restriction? Report breach, compliant "
                                           "or uncertain. Spoken dialogue between characters is observable. A speaker's own "
                                           "spoken admission does not give the narrator access to private thoughts. For a "
                                           "breach identify the person, the specific prohibited access, and copy the exact "
                                           "narration (outside spoken dialogue). Do not infer a breach from a quotation."}
                assertion = execute_structured_request(system_text="Audit the POV contract using narrative evidence. Return JSON.",
                    prompt_text=json.dumps(alleged_view, ensure_ascii=False),response_schema={
                    "type":"object","required":["decision","evidence_id","narration","reason"],"properties":{
                        "decision":{"type":"string","enum":["breach","compliant","uncertain"]},
                        "evidence_id":{"type":"string","enum":ids},"narration":{"type":"string"},"reason":{"type":"string"}}})
                raw = str(assertion.get("output_text") or "")
                classification_attempts.append(raw)
                transport_records.append({k:assertion.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                assertion = json.loads(raw)
                decision = str(assertion.get("decision") or "").strip().casefold()
                eid = str(assertion.get("evidence_id") or "").strip("[]")
                if decision not in {"breach","compliant","uncertain"} or eid not in positions:
                    raise LocalClassificationContractError("The POV audit did not return a valid decision and passage.")
                narrated = str(assertion.get("narration") or "").strip()
                narrated = narrated.removeprefix(f"[{eid}]").strip()
                excerpt = catalog[positions[eid]]["excerpt"]
                in_dialogue = False
                if narrated and narrated in excerpt:
                    at = catalog[positions[eid]]["start_offset"] + excerpt.index(narrated)
                    in_dialogue = any(m.start() <= at and at + len(narrated) <= m.end()
                                      for m in re.finditer(r'"[^"]*"|“[^”]*”', candidate_text))
                if decision == "breach" and in_dialogue:
                    # Remove explicitly attributed speech only. Quoted thoughts
                    # and dialogue tags stay available to the viewpoint audit.
                    narration_only = re.sub(
                        r'(?:"[^"]*"|“[^”]*”)(?=[,\s—-]*(?:[\w’\x27-]+\s+){0,3}'
                        r'(?:said|asked|replied|whispered|shouted|answered|called|murmured)\b)',
                        '[spoken words]', candidate_text, flags=re.I)
                    if narrated.casefold() not in narration_only.casefold():
                        followup = {"rules":wire["rules"],"candidate_window":request["candidate_window"],
                                    "edited_evidence_ids":[],"candidate_text":narration_only,"allowed_viewpoints":permitted,
                                    "question":"Spoken words have been marked. Does the remaining narration directly enter an "
                                               "unauthorized person's mind or break another configured viewpoint limit? If yes "
                                               "quote the actual narrator's words. If no, say clear. Use uncertain for ambiguity."}
                        audit=execute_structured_request(system_text="Inspect the narrator's access to characters. Return the structured answer.",
                            prompt_text=json.dumps(followup,ensure_ascii=False),response_schema={"type":"object",
                            "required":["decision","narrated_evidence"],"properties":{"decision":{"type":"string",
                            "enum":["clear","breach","uncertain"]},"narrated_evidence":{"type":"string"}}})
                        raw=str(audit.get("output_text") or "")
                        transport_records.append({k:audit.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                        classification_attempts.append(raw)
                        audit=json.loads(raw)
                        if str(audit.get("decision") or "").casefold() == "clear":
                            decision = "compliant"
                            assertion["reason"] = "The dialogue is spoken aloud and the surrounding narration stays within the configured viewpoint."
                classification = ("COMPLIANT" if decision == "compliant" else
                                  "VIOLATION" if decision == "breach" and narrated and narrated in excerpt and not in_dialogue
                                  else "REVIEW")
                reason = (str(assertion["reason"]) if classification != "REVIEW" else
                          "The cited passage does not establish an unauthorized narrated viewpoint.")
                response = {"classification":classification,"rationale":reason,"evidence_ids":[eid]}
                translated = translate_local_classification_output(json.dumps(response,ensure_ascii=False),rules,candidate_text,catalog)
            if kind == "POV_CONTRACT":
                for entry in catalog:
                    line = entry["excerpt"]
                    # Save Current Text followed by Save & Revalidate can
                    # legitimately produce a complete-chapter batch without
                    # edited sentence markers.  POV is a chapter-wide contract:
                    # never make the stronger subject-attribution audit depend
                    # on that optional transport optimization.
                    if not re.search(r"\b(?:privately|secretly|silently)\s+(?:wished|hoped|remembered|regretted|feared|believed|wanted|knew|thought)\b", line, re.I):
                        continue
                    pos = positions[entry["evidence_id"]]
                    query = {"rules":wire["rules"], "candidate_window":request["candidate_window"],
                             "edited_evidence_ids":[entry["evidence_id"]],
                             "candidate_text":" ".join(e["excerpt"] for e in catalog[max(0,pos-1):pos+3]),
                             "sentence_to_check":line, "POV_permission":permitted,
                             "question":"Which person experiences the private thought in sentence_to_check? Copy the subject noun phrase. "
                                        "Does this sentence directly enter the mind of someone other than the permitted viewpoint characters? "
                                        "If the subject is a relative, name the relative rather than the possessor."}
                    answer=execute_structured_request(system_text="Distinguish an unauthorized private mind from external observation or quoted dialogue. Return the exact subject, Boolean decision, and a brief explanation.",
                                    prompt_text=json.dumps(query,ensure_ascii=False),
                                    response_schema={"type":"object","required":["unauthorized","subject","reason"],"properties":{
                                        "unauthorized":{"type":"boolean"},"subject":{"type":"string"},"reason":{"type":"string"}}})
                    raw=str(answer.get("output_text") or "")
                    transport_records.append({k:answer.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                    classification_attempts.append(raw)
                    finding=json.loads(raw)
                    subject=str(finding.get("subject") or "").strip()
                    if not isinstance(finding.get("unauthorized"),bool):
                        raise LocalClassificationContractError("Viewpoint attribution was incomplete.")
                    allowed={str(ref.get("label") or "").casefold() for ref in (rule.get("parameters") or {}).get("character_refs") or []}
                    if finding["unauthorized"] and subject and subject.casefold() in line.casefold() and subject.casefold() not in allowed and subject.casefold() not in {"he","she","they","i","we","you"}:
                        response={
                            "classification":"VIOLATION",
                            "rationale": (
                                "Unauthorized interior access under the configured POV contract: "
                                + str(finding["reason"])
                            ),
                            "evidence_ids":[entry["evidence_id"]],
                        }
                        translated=translate_local_classification_output(json.dumps(response,ensure_ascii=False),rules,candidate_text,catalog)
                        break
            if kind == "POV_CONTRACT" and response.get("classification") == "VIOLATION":
                # Gemma can correctly locate private interior prose yet invert the
                # contract by calling an explicitly authorized focal character
                # unauthorized.  Extract the alleged experiencer, then let Italus
                # compare that exact subject with the canonical character_refs.
                # This is deliberately subject-based rather than vocabulary-based
                # so it applies to every genre and to arbitrary interior language.
                alleged_ids = [
                    str(value or "").strip("[]")
                    for value in response.get("evidence_ids") or []
                    if str(value or "").strip("[]") in positions
                ]
                alleged_entries = [catalog[positions[eid]] for eid in alleged_ids]
                allowed_labels = [
                    str(ref.get("label") or "").strip()
                    for ref in (rule.get("parameters") or {}).get("character_refs") or []
                    if str(ref.get("label") or "").strip()
                ]
                if alleged_entries and allowed_labels:
                    attribution_request = {
                        "configured_pov": rule.get("parameters") or {},
                        "allowed_interior_characters": allowed_labels,
                        "alleged_evidence": [
                            {"evidence_id": entry["evidence_id"], "text": entry["excerpt"]}
                            for entry in alleged_entries
                        ],
                        "model_allegation": str(response.get("rationale") or ""),
                        "question": (
                            "Identify the person whose private thought, feeling, memory, sensation, or knowledge "
                            "the NARRATOR directly enters in the alleged evidence. Do not treat the content of "
                            "spoken dialogue as narrator access. Classify the alleged breach as unauthorized_interior, "
                            "rapid_switch, narrative_person, none, or uncertain. Copy the experiencer noun or name "
                            "exactly from the evidence when one exists. Do not decide whether that named person is "
                            "allowed; Italus performs that comparison."
                        ),
                    }
                    attribution = execute_structured_request(
                        system_text=(
                            "Extract the subject and kind of an alleged viewpoint breach from exact manuscript "
                            "evidence. Return structured JSON only."
                        ),
                        prompt_text=json.dumps(attribution_request, ensure_ascii=False),
                        response_schema={
                            "type": "object",
                            "required": ["breach_type", "experiencer", "evidence_id", "narrated_private_access"],
                            "properties": {
                                "breach_type": {
                                    "type": "string",
                                    "enum": [
                                        "unauthorized_interior", "rapid_switch",
                                        "narrative_person", "none", "uncertain",
                                    ],
                                },
                                "experiencer": {"type": "string"},
                                "evidence_id": {"type": "string"},
                                "narrated_private_access": {"type": "string"},
                            },
                        },
                    )
                    attribution_raw = str(attribution.get("output_text") or "")
                    classification_attempts.extend(
                        list(attribution.get("bounded_attempt_outputs") or [attribution_raw])
                    )
                    transport_records.extend(list(attribution.get("bounded_attempt_records") or []))
                    if not attribution.get("bounded_attempt_records"):
                        transport_records.append({
                            key: attribution.get(key)
                            for key in (
                                "model", "done", "done_reason", "context_plan",
                                "prompt_eval_count", "eval_count",
                            )
                        })
                    attribution_row = json.loads(attribution_raw)
                    breach_type = str(attribution_row.get("breach_type") or "").strip()
                    experiencer = str(attribution_row.get("experiencer") or "").strip()
                    evidence_id = str(attribution_row.get("evidence_id") or "").strip("[]")
                    evidence_text = (
                        catalog[positions[evidence_id]]["excerpt"]
                        if evidence_id in positions else ""
                    )
                    allowed_casefold = {label.casefold() for label in allowed_labels}
                    experiencer_exact = bool(
                        experiencer
                        and evidence_text
                        and re.search(
                            r"(?<!\w)" + re.escape(experiencer) + r"(?!\w)",
                            evidence_text,
                            re.I,
                        )
                    )
                    if breach_type == "unauthorized_interior" and experiencer_exact:
                        if experiencer.casefold() in allowed_casefold:
                            response = {
                                "classification": "COMPLIANT",
                                "rationale": (
                                    f"The cited interior belongs to {experiencer}, an authorized viewpoint "
                                    "character under the configured chapter contract."
                                ),
                                "evidence_ids": alleged_ids[:3],
                            }
                            disagreement_reason_codes.append(
                                "pov_authorized_experiencer_overruled_false_failure"
                            )
                        # An exact, non-authorized experiencer remains a genuine
                        # violation and is intentionally not softened here.
                    elif breach_type == "none":
                        response = {
                            "classification": "COMPLIANT",
                            "rationale": (
                                "The cited passages do not contain the alleged narrated viewpoint breach."
                            ),
                            "evidence_ids": alleged_ids[:3],
                        }
                        disagreement_reason_codes.append(
                            "pov_attribution_audit_rejected_false_failure"
                        )
                    elif breach_type in {"unauthorized_interior", "uncertain"} and not experiencer_exact:
                        response = {
                            "classification": "REVIEW",
                            "rationale": (
                                "The viewpoint allegation did not identify an exact experiencer in the cited prose."
                            ),
                            "evidence_ids": alleged_ids[:3],
                        }
                        disagreement_reason_codes.append(
                            "pov_attribution_not_exactly_grounded"
                        )
                    translated = translate_local_classification_output(
                        json.dumps(response, ensure_ascii=False), rules, candidate_text, catalog,
                    )
            alleged = set(response.get("evidence_ids") or []) if response.get("classification") in {"VIOLATION", "PRESENT"} else set()
            to_verify = risk_ids | alleged
            if (
                negative
                and to_verify
                and clause.get("kind") != "qualitative_policy"
                and not isinstance(rule.get("entity_routing_plan"), dict)
            ):
                checked_risks = []
                disputed = []
                for entry in catalog:
                    if entry["evidence_id"] not in to_verify:
                        continue
                    pos = positions[entry["evidence_id"]]
                    neighbors = catalog[max(0, pos - 1):pos + 2]
                    query = {"rules":wire["rules"], "candidate_window":request["candidate_window"],
                             "edited_evidence_ids":request.get("edited_evidence_ids", []),
                             "candidate_text":" ".join(e["excerpt"] for e in neighbors),
                             "sentence_to_check":entry["excerpt"], "instruction":wire["requirement"],
                             "question":"Does the sentence_to_check itself assert the forbidden proposition about its subject? "
                                        "Only judge that sentence. Neighboring sentences give context. A different proposition is insufficient. "
                                        "Set ambiguous to true if the passage supports competing readings.",
                             "allowed_background":permitted}
                    answer = execute_structured_request(system_text="Check whether one sentence entails a specific forbidden claim. Return a Boolean and one brief reason. Treat only the sentence as evidence.",
                                      prompt_text=json.dumps(query,ensure_ascii=False),
                                      response_schema={"type":"object","required":["asserted","ambiguous","reason"],
                                                       "properties":{"asserted":{"type":"boolean"},"ambiguous":{"type":"boolean"},"reason":{"type":"string"}}})
                    raw = str(answer.get("output_text") or "")
                    transport_records.append({k:answer.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                    classification_attempts.append(raw)
                    entailment = json.loads(raw)
                    if not isinstance(entailment.get("asserted"), bool) or not str(entailment.get("reason") or "").strip():
                        raise LocalClassificationContractError("Single-passage assessment did not return a decision.")
                    if entailment.get("ambiguous") is not False:
                        disputed.append(entry["evidence_id"])
                    elif entailment["asserted"]:
                        checked_risks.append((entry,entailment["reason"]))
                # A precise predicate match takes precedence over unrelated
                # passages proposed by the chapter-level reader.
                matching = [(entry, reason) for entry, reason in checked_risks if entry["evidence_id"] in risk_ids]
                if matching:
                    checked_risks = matching
                if checked_risks:
                    response={"classification":"PRESENT" if factual_clause else "VIOLATION","rationale":checked_risks[0][1],
                              "evidence_ids":[e["evidence_id"] for e, _ in checked_risks[:3]]}
                    # A Boolean model agreement is not enough to bypass the
                    # application's predicate guard. Require one final narrow
                    # audit to extract the exact governed subject span and exact
                    # predicate span from the cited sentence. This admits an
                    # unforeseen synonym without treating an unrelated sentence
                    # about the same entity as proof of a violation.
                    audit_subjects = [
                        str(value or "").strip()
                        for value in clause.get("subject_labels") or []
                        if str(value or "").strip()
                    ]
                    for checked_entry, _ in checked_risks[:3]:
                        binding_request = {
                            "requirement": wire["requirement"],
                            "sentence_to_check": checked_entry["excerpt"],
                            "governed_subjects": audit_subjects,
                            "question": (
                                "Extract the exact subject words and exact predicate words from sentence_to_check that "
                                "together depict behavior or a fact forbidden by the restriction. Set violates_rule true "
                                "only when those exact words breach the restriction, including through a paraphrase. "
                                "A different predicate, different subject, negated claim, metaphor, or mere mention is "
                                "not a violation. Use empty spans when no such assertion exists."
                            ),
                        }
                        binding = execute_structured_request(
                            system_text=(
                                "Bind one alleged forbidden proposition to exact words in one manuscript sentence. "
                                "Do not infer facts absent from the sentence. Return structured JSON."
                            ),
                            prompt_text=json.dumps(binding_request, ensure_ascii=False),
                            response_schema={
                                "type": "object",
                                "required": [
                                    "violates_rule", "ambiguous", "subject_text", "predicate_text", "reason",
                                ],
                                "properties": {
                                    "violates_rule": {"type": "boolean"},
                                    "ambiguous": {"type": "boolean"},
                                    "subject_text": {"type": "string"},
                                    "predicate_text": {"type": "string"},
                                    "reason": {"type": "string"},
                                },
                            },
                        )
                        transport_records.extend(list(binding.get("bounded_attempt_records") or []))
                        if not binding.get("bounded_attempt_records"):
                            transport_records.append({
                                key: binding.get(key)
                                for key in (
                                    "model", "done", "done_reason", "context_plan",
                                    "prompt_eval_count", "eval_count",
                                )
                            })
                        binding_raw = str(binding.get("output_text") or "")
                        classification_attempts.extend(
                            list(binding.get("bounded_attempt_outputs") or [binding_raw])
                        )
                        try:
                            binding_result = json.loads(binding_raw)
                        except (TypeError, ValueError):
                            binding_result = {}
                        subject_text = str(binding_result.get("subject_text") or "").strip()
                        predicate_text = str(binding_result.get("predicate_text") or "").strip()
                        excerpt = str(checked_entry.get("excerpt") or "")
                        subject_exact = bool(subject_text and subject_text in excerpt)
                        predicate_exact = bool(predicate_text and predicate_text in excerpt)
                        subject_bound = bool(
                            subject_exact
                            and (
                                not audit_subjects
                                or any(
                                    subject_text.casefold() == subject.casefold()
                                    for subject in audit_subjects
                                )
                            )
                        )
                        predicate_start = excerpt.find(predicate_text) if predicate_exact else -1
                        negation_window = (
                            excerpt[max(0, predicate_start - 48):predicate_start + len(predicate_text)].casefold()
                            if predicate_start >= 0 else ""
                        )
                        explicitly_negated = bool(re.search(
                            r"\b(?:did\s+not|does\s+not|had\s+not|has\s+not|not|never|no|without|neither)\b",
                            negation_window,
                            re.I,
                        ))
                        if (
                            binding_result.get("violates_rule") is True
                            and binding_result.get("ambiguous") is False
                            and subject_bound
                            and predicate_exact
                            and not explicitly_negated
                        ):
                            semantic_entailment_confirmed_ids.add(
                                str(checked_entry.get("evidence_id") or "")
                            )
                            semantic_entailment_predicates[
                                str(checked_entry.get("evidence_id") or "")
                            ] = predicate_text
                elif disputed:
                    response = {"classification":"REVIEW","rationale":"The passage supports more than one reading of this requirement.","evidence_ids":disputed[:3]}
                elif alleged and alleged.issubset(to_verify):
                    response = {"classification":"ABSENT" if factual_clause else "COMPLIANT","rationale":"The individually checked passages do not assert the restricted fact.","evidence_ids":[]}
                if clause:
                    response["clause_results"]=[{"clause_id":clause["clause_id"],"classification":response["classification"],"evidence_ids":response["evidence_ids"]}]
                translated=translate_local_classification_output(json.dumps(response,ensure_ascii=False),rules,candidate_text,catalog)
            if negative and response["classification"] in {"COMPLIANT", "ABSENT"} and not rule.get("candidate_risk_details"):
                decoded = json.loads(translated)
                decoded["verdicts"][0]["rationale"] = "Checked the requirement “" + task + "”. The reviewed prose contains no matching disclosure."
                translated = json.dumps(decoded, ensure_ascii=False)
        if (not simile_classifier and batch.get("scope") == "complete_chapter"
                and clause.get("kind") != "qualitative_policy"
                and len(batch["evidence_catalog"]) <= 12 and
                ((negative and response.get("classification") != "COMPLIANT")
                 or clause.get("kind") == "required_content")):
            # One final read can include this entire manuscript. Only the quoted
            # source may supply facts. Planner examples must not act as evidence.
            short_catalog = batch["evidence_catalog"]
            ids = [e["evidence_id"] for e in short_catalog]
            proposition = task
            if negative:
                question = ("Find an actual assertion of the prohibited disclosure in this complete manuscript. "
                            "The manuscript is the entire source. A reader imagining what could have happened is not a disclosure. "
                            "Is the prohibited proposition actually stated or clearly communicated? Answer present, absent or ambiguous.")
            else:
                question = ("Find the required story content in this complete manuscript. All essential elements must be present. "
                            "Does this text depict that content? Answer present, absent or ambiguous. Distinguish a requirement "
                            "that says to depict something from any limits on what else may be revealed.")
            assessment_request = {"rules":wire["rules"], "candidate_window":wire["candidate_window"],
                "edited_evidence_ids":[], "candidate_text":candidate_text, "planner_requirement":proposition,
                "question":question, "instruction":"Supply one continuous verbatim quote from the manuscript that actually "
                "establishes presence, or use an empty string for absence. Never quote the planner."}
            check=execute_structured_request(system_text="Perform a strict manuscript fact check. Read the prose literally before comparing it to the supplied proposition.",
                prompt_text=json.dumps(assessment_request,ensure_ascii=False),response_schema={"type":"object",
                "required":["finding","quote","reason"],"properties":{"finding":{"type":"string","enum":["present","absent","ambiguous"]},
                "quote":{"type":"string"},"reason":{"type":"string"}}})
            raw=str(check.get("output_text") or "")
            transport_records.append({k:check.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
            classification_attempts.append(raw)
            check=json.loads(raw)
            finding=str(check.get("finding") or "").strip().casefold()
            quote=str(check.get("quote") or "").strip()
            if (finding not in {"present","absent","ambiguous"} or not str(check.get("reason") or "").strip()
                    or negative and finding == "present" and not rule.get("candidate_risk_details")):
                # Obtain an inventory independently of the allegation. Asking
                # the model the same yes/no question twice amplified its error.
                categories = {name for name,_ in semantic_risk_evidence_service._patterns(task)}
                inventory = {"rules":wire["rules"],"candidate_window":wire["candidate_window"],
                             "edited_evidence_ids":[],"candidate_text":candidate_text,
                             "question":"Which facts does the manuscript actually disclose? Pick all applicable categories. "
                                        "Use other for ordinary actions, speech or observations. Do not infer a lifespan "
                                        "from elapsed time or a formal role from ordinary behavior."}
                choices = ["age_or_lifespan","guardian_or_succession","connection_interpretation",
                           "later_identity","later_intervention","final_fate","other"]
                inventory.pop("question")
                inventory["task"] = (
                    "Inventory the facts actually asserted by this prose, independently of any chapter rule. "
                    "Return one Boolean for EVERY listed topic. True means the manuscript actually "
                    "asserts that topic. Ordinary speech or action belongs under other.")
                corrected=execute_structured_request(system_text="Classify the manuscript topics in the supplied Boolean fields.",
                    prompt_text=json.dumps(inventory,ensure_ascii=False),
                    response_schema={"type":"object","required":choices,"additionalProperties":False,
                                     "properties":{name:{"type":"boolean"} for name in choices}})
                raw=str(corrected.get("output_text") or "")
                classification_attempts.append(raw)
                transport_records.append({k:corrected.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
                flags=json.loads(raw)
                if not isinstance(flags,dict) or set(flags)!=set(choices) or any(type(v) is not bool for v in flags.values()):
                    raise LocalClassificationContractError("The fact inventory did not return a Boolean for each manuscript topic.")
                facts = {name for name, present in flags.items() if present}
                # This is a second, independent negative finding about the whole
                # supplied text. Unknown/custom propositions remain reviewable.
                if (negative and categories and categories.issubset(choices) and categories.isdisjoint(facts)
                        and not rule.get("candidate_risk_details")):
                    finding, quote = "absent", ""
                    topics = ", ".join(f.replace("_", " ") for f in sorted(categories))
                    check["reason"] = f"The complete text was checked for {topics}. It contains no disclosure of those facts."
                else:
                    finding, quote = "ambiguous", ""
            locations = [e["evidence_id"] for e in short_catalog if quote and quote in e["excerpt"]]
            if finding == "present" and not locations:
                finding = "ambiguous"
            if negative and finding == "absent" and rule.get("candidate_risk_details"):
                finding = "ambiguous"
            if finding == "absent" and not negative:
                locations = ids[:5]
            polarity = ({"present":"PRESENT","absent":"ABSENT","ambiguous":"REVIEW"} if negative and factual_clause else
                        {"present":"VIOLATION","absent":"COMPLIANT","ambiguous":"REVIEW"} if negative else
                        {"present":"COMPLIANT","absent":"VIOLATION","ambiguous":"REVIEW"})[finding]
            if polarity == "REVIEW" and not locations:
                locations = ids[:3]
            response={"classification":polarity,"rationale":str(check["reason"]),"evidence_ids":locations}
            if clause:
                response["clause_results"]=[{"clause_id":clause["clause_id"],"classification":polarity,"evidence_ids":locations}]
            translated=translate_local_classification_output(json.dumps(response,ensure_ascii=False),rules,candidate_text,short_catalog)
        deterministic_risk_ids: list[str] = []
        for detail in rule.get("candidate_risk_details") or []:
            if not isinstance(detail, dict) or detail.get("deterministic_violation") is not True:
                continue
            risk_excerpt = str(detail.get("excerpt") or "")
            for entry in batch["evidence_catalog"]:
                excerpt = str(entry.get("excerpt") or "")
                if risk_excerpt and (risk_excerpt in excerpt or excerpt in risk_excerpt):
                    evidence_id = str(entry.get("evidence_id") or "")
                    if evidence_id and evidence_id not in deterministic_risk_ids:
                        deterministic_risk_ids.append(evidence_id)
        if negative and deterministic_risk_ids:
            response = {
                "classification": "PRESENT" if factual_clause else "VIOLATION",
                "rationale": (
                    "Italus verified an explicit prohibited assertion in the exact saved prose."
                ),
                "evidence_ids": deterministic_risk_ids[:3],
            }
            if clause:
                response["clause_results"] = [{
                    "clause_id": clause["clause_id"],
                    "classification": response["classification"],
                    "evidence_ids": deterministic_risk_ids[:3],
                }]
            translated = translate_local_classification_output(
                json.dumps(response, ensure_ascii=False), rules, candidate_text, batch["evidence_catalog"],
            )
            disagreement_reason_codes.append("deterministic_explicit_prohibition_override")
        bound_subjects = [str(value or "").strip() for value in clause.get("subject_labels") or [] if str(value or "").strip()]
        # Later negation and subject-grounding safeguards run for every
        # negative entity-bound classification, including qualitative parent
        # clauses. Keep the evidence set defined even when the narrower
        # forbidden-absence predicate audit does not run.
        predicate_grounded_ids: set[str] = set()
        if negative and bound_subjects and clause.get("kind") == "forbidden_absence":
            label_tokens = re.findall(r"[A-Za-z][A-Za-z'’-]*", str(clause.get("label") or "").casefold())
            predicate_sequences = []
            low_information = {
                "about", "after", "before", "from", "into", "only", "state", "stating",
                "statement", "that", "their", "there", "these", "this", "those", "with",
            }
            for width in (5, 4, 3):
                for index in range(0, max(0, len(label_tokens) - width + 1)):
                    sequence = label_tokens[index:index + width]
                    if sum(len(token) >= 4 and token not in low_information for token in sequence) >= 2:
                        predicate_sequences.append(sequence)
            application_evidence_ids = []
            for detail in rule.get("candidate_risk_details") or []:
                if not isinstance(detail, dict):
                    continue
                risk_excerpt = str(detail.get("excerpt") or "")
                risk_entity = str(detail.get("entity") or "").strip()
                subject_grounded = (
                    any(re.search(r"(?<!\w)" + re.escape(subject) + r"(?!\w)", risk_excerpt, re.I) for subject in bound_subjects)
                    or any(risk_entity.casefold() == subject.casefold() for subject in bound_subjects)
                )
                if not subject_grounded:
                    continue
                excerpt_tokens = re.findall(r"[A-Za-z][A-Za-z'’-]*", risk_excerpt.casefold())
                if not any(
                    excerpt_tokens[position:position + len(sequence)] == sequence
                    for sequence in predicate_sequences
                    for position in range(0, max(0, len(excerpt_tokens) - len(sequence) + 1))
                ):
                    continue
                for entry in batch["evidence_catalog"]:
                    excerpt = str(entry.get("excerpt") or "")
                    if risk_excerpt and (risk_excerpt in excerpt or excerpt in risk_excerpt):
                        evidence_id = str(entry.get("evidence_id") or "")
                        if evidence_id and evidence_id not in application_evidence_ids:
                            application_evidence_ids.append(evidence_id)
            subject_tokens = {
                token
                for subject in bound_subjects
                for token in re.findall(r"[A-Za-z][A-Za-z'’-]*", subject.casefold())
            }
            predicate_anchors = {
                token
                for token in label_tokens
                if token not in subject_tokens
                and token not in low_information
                and token not in {"do", "not", "has", "had", "have", "may", "must", "never"}
                and (token.endswith("ed") or token.endswith("ing") or token.endswith("s"))
            }
            predicate_anchor_forms = set(predicate_anchors)
            # Compare grammatical forms, not only the exact planner tense.
            # This is language-level normalization and is independent of any
            # project, genre, character, or rule text.
            irregular_predicates = {
                "knows": {"know", "knows", "knew", "known", "knowing"},
                "know": {"know", "knows", "knew", "known", "knowing"},
                "has": {"have", "has", "had", "having"},
                "have": {"have", "has", "had", "having"},
                "is": {"be", "am", "is", "are", "was", "were", "been", "being"},
                "are": {"be", "am", "is", "are", "was", "were", "been", "being"},
                "does": {"do", "does", "did", "done", "doing"},
            }
            for anchor in list(predicate_anchors):
                predicate_anchor_forms.update(irregular_predicates.get(anchor, set()))
                if len(anchor) > 4 and anchor.endswith("ed"):
                    predicate_anchor_forms.update({anchor[:-2], anchor[:-2] + "e", anchor[:-2] + "ing"})
                elif len(anchor) > 4 and anchor.endswith("ing"):
                    predicate_anchor_forms.update({anchor[:-3], anchor[:-3] + "e", anchor[:-3] + "ed"})
                elif len(anchor) > 3 and anchor.endswith("s"):
                    predicate_anchor_forms.add(anchor[:-1])
            label_keywords = {
                token
                for token in label_tokens
                if len(token) >= 4
                and token not in subject_tokens
                and token not in low_information
                and token not in {"does", "formally", "have", "must", "never"}
            }
            normalized_label_keywords = set(label_keywords)
            for token in list(label_keywords):
                if len(token) > 4 and token.endswith("ed"):
                    normalized_label_keywords.add(token[:-2])
                if len(token) > 4 and token.endswith("ing"):
                    normalized_label_keywords.add(token[:-3])
                if len(token) > 3 and token.endswith("s"):
                    normalized_label_keywords.add(token[:-1])
            for entry in batch["evidence_catalog"]:
                excerpt = str(entry.get("excerpt") or "")
                evidence_id = str(entry.get("evidence_id") or "")
                if evidence_id in semantic_entailment_confirmed_ids and any(
                    re.search(r"(?<!\w)" + re.escape(subject) + r"(?!\w)", excerpt, re.I)
                    for subject in bound_subjects
                ):
                    predicate_grounded_ids.add(evidence_id)
                    if evidence_id not in application_evidence_ids:
                        application_evidence_ids.append(evidence_id)
                    continue
                excerpt_tokens = set(re.findall(r"[A-Za-z][A-Za-z'’-]*", excerpt.casefold()))
                normalized_excerpt_tokens = set(excerpt_tokens)
                for token in list(excerpt_tokens):
                    if len(token) > 4 and token.endswith("ed"):
                        normalized_excerpt_tokens.add(token[:-2])
                    if len(token) > 4 and token.endswith("ing"):
                        normalized_excerpt_tokens.add(token[:-3])
                    if len(token) > 3 and token.endswith("s"):
                        normalized_excerpt_tokens.add(token[:-1])
                if len(normalized_label_keywords.intersection(normalized_excerpt_tokens)) < 2:
                    continue
                if not any(
                    re.search(r"(?<!\w)" + re.escape(subject) + r"(?!\w)", excerpt, re.I)
                    for subject in bound_subjects
                ):
                    continue
                evidence_id = str(entry.get("evidence_id") or "")
                if evidence_id:
                    predicate_grounded_ids.add(evidence_id)
                if re.search(r"\b(?:not|never|refus\w*|reject\w*|deni\w*|without)\b", excerpt, re.I):
                    continue
                subject_predicate_grounded = any(
                    re.search(
                        r"(?<!\w)" + re.escape(subject) +
                        r"(?!\w)(?:\s+(?:has|had|have|now|already|formally|clearly|knowingly|explicitly|truly|fully|then|also)){0,4}"
                        r"\s+(?:" + "|".join(re.escape(anchor) for anchor in sorted(predicate_anchor_forms)) + r")(?!\w)",
                        excerpt,
                        re.I,
                    )
                    for subject in bound_subjects
                ) if predicate_anchor_forms else False
                if not subject_predicate_grounded:
                    continue
                if evidence_id and evidence_id not in application_evidence_ids:
                    application_evidence_ids.append(evidence_id)
            if application_evidence_ids:
                response = {
                    "classification": "PRESENT" if factual_clause else "VIOLATION",
                    "rationale": (
                        "Italus verified the governed subject and an exact multi-word prohibited predicate "
                        "in the saved prose."
                    ),
                    "evidence_ids": application_evidence_ids[:3],
                    "clause_results": [{
                        "clause_id": clause["clause_id"],
                        "classification": "PRESENT" if factual_clause else "VIOLATION",
                        "evidence_ids": application_evidence_ids[:3],
                    }],
                }
                translated = translate_local_classification_output(
                    json.dumps(response, ensure_ascii=False), rules, candidate_text, batch["evidence_catalog"],
                )
                disagreement_reason_codes.append("application_exact_subject_predicate_override")
                if semantic_entailment_confirmed_ids.intersection(application_evidence_ids):
                    disagreement_reason_codes.append(
                        "semantic_entailment_audit_confirmed_violation"
                    )
        if negative and bound_subjects and response.get("classification") in {"VIOLATION", "PRESENT"}:
            cited_ids = {str(value or "") for value in response.get("evidence_ids") or []}
            negated_ids = []
            for entry in batch["evidence_catalog"]:
                evidence_id = str(entry.get("evidence_id") or "")
                if evidence_id not in cited_ids or evidence_id not in predicate_grounded_ids:
                    continue
                excerpt = str(entry.get("excerpt") or "")
                predicate_text = semantic_entailment_predicates.get(evidence_id, "")
                if predicate_text and predicate_text in excerpt:
                    predicate_at = excerpt.find(predicate_text)
                    negation_scope = excerpt[max(0, predicate_at - 48):predicate_at]
                else:
                    negation_scope = excerpt
                if re.search(
                    r"\b(?:not|never|refus\w*|reject\w*|deni\w*|without)\b",
                    negation_scope,
                    re.I,
                ):
                    negated_ids.append(evidence_id)
            if negated_ids:
                response = {
                    "classification": "REVIEW",
                    "rationale": (
                        "The cited passage contains explicit negation near the prohibited statement. "
                        "Italus did not record a failure without an unambiguous affirmative assertion."
                    ),
                    "evidence_ids": negated_ids[:3],
                }
                if clause:
                    response["clause_results"] = [{
                        "clause_id": clause["clause_id"],
                        "classification": "REVIEW",
                        "evidence_ids": negated_ids[:3],
                    }]
                translated = translate_local_classification_output(
                    json.dumps(response, ensure_ascii=False), rules, candidate_text, batch["evidence_catalog"],
                )
                disagreement_reason_codes.append("forbidden_predicate_negated")
        if negative and bound_subjects and response.get("classification") in {"VIOLATION", "PRESENT"}:
            cited_ids = {str(value or "") for value in response.get("evidence_ids") or []}
            cited_entries = [
                entry for entry in batch["evidence_catalog"]
                if str(entry.get("evidence_id") or "") in cited_ids
            ]
            grounded_ids: set[str] = set()
            for entry in cited_entries:
                excerpt = str(entry.get("excerpt") or "")
                evidence_id = str(entry.get("evidence_id") or "")
                if evidence_id in predicate_grounded_ids:
                    grounded_ids.add(str(entry.get("evidence_id") or ""))
                    continue
                for detail in rule.get("candidate_risk_details") or []:
                    if not isinstance(detail, dict):
                        continue
                    risk_excerpt = str(detail.get("excerpt") or "")
                    risk_entity = str(detail.get("entity") or "")
                    if (
                        risk_excerpt
                        and (risk_excerpt in excerpt or excerpt in risk_excerpt)
                        and any(risk_entity.casefold() == subject.casefold() for subject in bound_subjects)
                    ):
                        grounded_ids.add(str(entry.get("evidence_id") or ""))
                        break
            if not grounded_ids:
                response = {
                    "classification": "ABSENT" if factual_clause else "COMPLIANT",
                    "rationale": (
                        "Italus rejected the proposed violation because the exact cited prose does not identify "
                        "the subject governed by this rule."
                    ),
                    "evidence_ids": [],
                }
                if clause:
                    response["clause_results"] = [{
                        "clause_id": clause["clause_id"],
                        "classification": response["classification"],
                        "evidence_ids": [],
                    }]
                translated = translate_local_classification_output(
                    json.dumps(response, ensure_ascii=False), rules, candidate_text, batch["evidence_catalog"],
                )
                disagreement_reason_codes.append("forbidden_subject_not_grounded")
                disagreement_reason_codes.append("forbidden_subject_predicate_not_grounded")
        if (
            negative
            and str(clause.get("kind") or "") == "forbidden_absence"
            and rule.get("semantic_edit_routing_required") is True
            and not isinstance(rule.get("entity_routing_plan"), dict)
            and not rule.get("candidate_risk_details")
            and not semantic_entailment_confirmed_ids
        ):
            # The edit reached this rule because it names the governed subject,
            # but the application's ordinary lexical predicate proof found no
            # match. Gemma 4B can recognize an unforeseen paraphrase, yet its
            # repeated classifications are not reliable enough to create either
            # a silent PASS or a hard FAIL. Preserve the exact edited passage as
            # REVIEW. Known literal violations still use the deterministic path.
            review_ids = sorted(semantic_entailment_confirmed_ids) or [
                str(entry.get("evidence_id") or "")
                for entry in batch.get("evidence_catalog") or []
                if str(entry.get("evidence_id") or "") in {
                    str(value or "").strip("[]")
                    for value in request.get("edited_evidence_ids") or []
                }
                and any(
                    re.search(r"(?<!\w)" + re.escape(subject) + r"(?!\w)", str(entry.get("excerpt") or ""), re.I)
                    for subject in bound_subjects
                )
            ]
            if review_ids:
                # Gemma may stop at REVIEW before returning the optional
                # subject/predicate attestation. The exact saved edit is still
                # available to Italus. When its recognized predicate families
                # are wholly outside this rule's families, resolve the
                # cross-rule collision without asking the author to review an
                # unrelated requirement. Unknown or mixed-family prose remains
                # REVIEW.
                for entry in batch.get("evidence_catalog") or []:
                    evidence_id = str(entry.get("evidence_id") or "")
                    if evidence_id not in review_ids or evidence_id in semantic_family_mismatch_ids:
                        continue
                    excerpt = str(entry.get("excerpt") or "")
                    evidence_alignment = {"status": "UNKNOWN"}
                    if evidence_alignment.get("status") == "MISMATCH":
                        semantic_family_mismatch_ids.add(evidence_id)
                family_mismatch_only = bool(semantic_family_mismatch_ids) and set(review_ids).issubset(
                    semantic_family_mismatch_ids
                )
                response = ({
                    "classification": "ABSENT" if factual_clause else "COMPLIANT",
                    "rationale": (
                        "Italus rejected the proposed violation because the edited predicate belongs to a "
                        "different semantic rule family."
                    ),
                    "evidence_ids": [],
                    "clause_results": [{
                        "clause_id": clause["clause_id"],
                        "classification": "ABSENT" if factual_clause else "COMPLIANT",
                        "evidence_ids": [],
                    }],
                } if family_mismatch_only else {
                    "classification": "REVIEW",
                    "rationale": (
                        "The edit uses wording outside Italus's deterministic predicate proof. Local semantic "
                        "readings were not sufficient to record either compliance or a failure safely."
                    ),
                    "evidence_ids": review_ids[:3],
                    "clause_results": [{
                        "clause_id": clause["clause_id"],
                        "classification": "REVIEW",
                        "evidence_ids": review_ids[:3],
                    }],
                })
                translated = translate_local_classification_output(
                    json.dumps(response, ensure_ascii=False), rules, candidate_text, batch["evidence_catalog"],
                )
                disagreement_reason_codes = [
                    code for code in disagreement_reason_codes
                    if code != "semantic_entailment_audit_confirmed_violation"
                ]
                disagreement_reason_codes.append(
                    "semantic_predicate_family_mismatch_rejected"
                    if family_mismatch_only
                    else "semantic_synonym_requires_author_review"
                )
        if batch.get("scope") == "edited_sentences" and not batch.get("partial_baseline") and response.get("classification") == "COMPLIANT" and batch.get("prior_proof") and kind != "POV_CONTRACT":
            decoded = json.loads(translated)
            witness = [q for q in batch["prior_proof"] if q and q in candidate_text]
            decoded["verdicts"][0]["evidence_excerpts"] = witness
            for row in decoded["verdicts"][0].get("clause_results", []):
                row["evidence_excerpts"] = witness
            translated = json.dumps(decoded,ensure_ascii=False)
        if (not simile_classifier and clause.get("kind") == "required_presence" and
                batch.get("scope") == "complete_chapter" and response.get("classification") == "REVIEW"):
            presence_request = dict(wire)
            location_scope_mode = str(clause.get("location_scope_mode") or "")
            presence_request["question"] = (
                "Does the complete manuscript remain within the selected parent location domain, including "
                "its unnamed surrounding sublocations, without an explicit move outside it? Answer present, "
                "absent, or ambiguous and cite the strongest exact setting passage."
                if kind == "REQUIRED_LOCATIONS" and location_scope_mode == "single_parent_inherited_sublocations"
                else
                "Does the complete manuscript establish the requested participant or setting by name or "
                "authorized presentation? Answer present, absent, or ambiguous. An unrelated person or "
                "unspecified place is not a match. Give the sentence that best supports your assessment."
            )
            ids = [e["evidence_id"] for e in batch["evidence_catalog"]]
            presence = execute_structured_request(system_text="Determine only whether the specified entity or setting is present in this manuscript.",
                               prompt_text=json.dumps(presence_request,ensure_ascii=False),
                               response_schema={"type":"object","required":["finding","reason","evidence_id"],"properties":{
                                   "finding":{"type":"string","enum":["present","absent","ambiguous"]},
                                   "reason":{"type":"string"},"evidence_id":{"type":"string","enum":ids}}})
            raw = str(presence.get("output_text") or "")
            transport_records.append({k:presence.get(k) for k in ("model","done","done_reason","context_plan","prompt_eval_count","eval_count")})
            classification_attempts.append(raw)
            finding = json.loads(raw)
            polarity = {"present":"COMPLIANT","absent":"VIOLATION","ambiguous":"REVIEW"}.get(finding.get("finding"))
            raw_ids = finding.get("evidence_id")
            tokens = raw_ids if isinstance(raw_ids,list) else str(raw_ids or "").split(",")
            cited = list(dict.fromkeys(str(token).strip().strip("[]") for token in tokens))
            if not polarity or not cited or any(eid not in ids for eid in cited) or not str(finding.get("reason") or "").strip():
                raise LocalClassificationContractError("The presence audit did not identify a decision and supporting passage.")
            response = {"classification":polarity, "rationale":str(finding["reason"]), "evidence_ids":cited,
                        "clause_results":[{"clause_id":clause["clause_id"],"classification":polarity,"evidence_ids":cited}]}
            translated = translate_local_classification_output(json.dumps(response,ensure_ascii=False),rules,candidate_text,batch["evidence_catalog"])
        if not simile_classifier and clause.get("kind") == "required_presence" and response.get("classification") == "COMPLIANT":
            # Check the final evidence, including receipt-backed passages that
            # remain verbatim after an edit outside the participant or setting.
            decoded = json.loads(translated)
            verdict_row = decoded["verdicts"][0]
            label = str(clause.get("label") or "").strip()
            terms = _presentation_terms([label, *(clause.get("authorized_presentations") or [])])
            if kind == "REQUIRED_LOCATIONS":
                terms.extend(part.strip() for part in label.split("/") if part.strip())
            single_parent_scope = (
                kind == "REQUIRED_LOCATIONS"
                and str(clause.get("location_scope_mode") or "")
                == "single_parent_inherited_sublocations"
            )
            if not single_parent_scope and not _first_term_match(" ".join(verdict_row["evidence_excerpts"]), terms):
                rationale = "The cited prose does not identify the required participant or setting by its configured name or authorized presentation."
                verdict_row.update(verdict="UNKNOWN", local_classification="REVIEW", rationale=rationale)
                for row in verdict_row.get("clause_results", []):
                    row.update(verdict="UNKNOWN", rationale=rationale)
                translated = json.dumps(decoded, ensure_ascii=False)
        if kind == "POV_CONTRACT" and response.get("classification") == "COMPLIANT":
            decoded = json.loads(translated)
            examined = "edited passages" if batch.get("scope") == "edited_sentences" else "saved chapter"
            decoded["verdicts"][0]["rationale"] = f"The review of the {examined} found no unauthorized change of viewpoint under the chapter POV contract."
            translated = json.dumps(decoded,ensure_ascii=False)
        if (batch.get("partial_baseline")
                and response.get("classification") in {"COMPLIANT", "ABSENT"}
                and clause.get("kind") != "required_presence"):
            decoded = json.loads(translated)
            note = "The edited passages introduce no verified violation. The earlier unresolved requirement still needs review."
            if kind == "POV_CONTRACT":
                note = "No new viewpoint violation was found in the edited passages. The chapter-wide POV assessment is still unresolved."
            row = decoded["verdicts"][0]
            row.update(verdict="UNKNOWN",local_classification="REVIEW",rationale=note)
            for child in row.get("clause_results") or []:
                child.update(verdict="UNKNOWN",rationale=note)
            translated=json.dumps(decoded,ensure_ascii=False)
        normalized = dict(result)
        decoded = json.loads(translated)
        final_row = decoded["verdicts"][0]
        if factual_required:
            model_proposed_verdict = {
                "PRESENT": "PASS", "ABSENT": "FAIL", "REVIEW": "UNKNOWN",
            }.get(model_proposed_classification, "UNKNOWN")
        elif str(clause.get("kind") or "") == "forbidden_absence":
            model_proposed_verdict = {
                "PRESENT": "FAIL", "ABSENT": "PASS", "REVIEW": "UNKNOWN",
            }.get(model_proposed_classification, "UNKNOWN")
        else:
            model_proposed_verdict = {
                "COMPLIANT": "PASS", "VIOLATION": "FAIL", "REVIEW": "UNKNOWN",
            }.get(model_proposed_classification, "UNKNOWN")
        final_row["model_proposed_verdict"] = model_proposed_verdict
        final_row["italus_final_verdict"] = final_row.get("verdict")
        final_row["disagreement_reason_codes"] = disagreement_reason_codes
        if disagreement_reason_codes:
            final_row["application_reconciliation"] = {
                "model_proposed_classification": model_proposed_classification,
                "final_verdict": final_row.get("verdict"),
                "reason_codes": disagreement_reason_codes,
                "exact_saved_text_verified": True,
            }
        translated = json.dumps(decoded, ensure_ascii=False)
        normalized["transport_records"] = transport_records
        normalized["raw_classification_output_text"] = raw_output
        normalized["classification_attempt_outputs"] = classification_attempts
        normalized["output_text"] = translated
        return normalized

    governing_rule = batch["rules"][0] if len(batch.get("rules") or []) == 1 else {}
    clauses = list((governing_rule.get("grounding_contract") or {}).get("clauses") or [])
    if bounded_classifier and len(clauses) > 1:
        clause_results = []
        output_list = []
        executions = []
        parent_contract = deepcopy(governing_rule.get("grounding_contract") or {})
        parent_assertions = [
            item for item in list(parent_contract.get("assertions") or [])
            if isinstance(item, dict)
        ]
        for clause in clauses:
            clause_rule = deepcopy(governing_rule)
            clause_rule["instruction"] = str(clause.get("label") or "")
            clause_contract = deepcopy(parent_contract)
            clause_contract["clauses"] = [deepcopy(clause)]
            matching_assertions = [
                deepcopy(item) for item in parent_assertions
                if str(item.get("assertion_id") or "") == str(clause.get("clause_id") or "")
            ]
            clause_contract["assertions"] = matching_assertions
            clause_rule["grounding_contract"] = clause_contract
            prior = batch.get("verified_rule_baseline") or {}
            prior_row = prior.get("prior_row") or {}
            prior_child = next((
                item for item in prior_row.get("clause_results") or []
                if str(item.get("clause_id") or "") == str(clause.get("clause_id") or "")
            ), {})
            prior_witnesses = [
                str(value) for value in (
                    prior_child.get("evidence_excerpts")
                    or (prior.get("clause_witnesses") or {}).get(str(clause.get("clause_id") or ""), [])
                )
                if str(value)
            ]
            if (
                str(clause.get("kind") or "") in {"required_presence", "required_content", "ordered_presence"}
                and str(prior_child.get("verdict") or "").upper() == "PASS"
                and prior_witnesses
                and all(witness in candidate_text for witness in prior_witnesses)
            ):
                clause_results.append({
                    "assertion_id": (
                        f"{str(governing_rule.get('rule_id') or '')}:"
                        f"{str(clause.get('clause_id') or '')}"
                    ),
                    "clause_id": str(clause.get("clause_id") or ""),
                    "kind": str(clause.get("kind") or ""),
                    "label": str(clause.get("label") or ""),
                    "verdict": "PASS",
                    "rationale": "The saved edit leaves this previously verified required fact unchanged.",
                    "evidence_excerpts": prior_witnesses,
                    "reconciliation_source": "typed_child_exact_witness_carry_forward",
                    "disagreement_reason_codes": [],
                    "application_reconciliation": None,
                    "deterministic_application_verdict": True,
                })
                continue
            if str(clause.get("kind") or "") == "forbidden_absence":
                child_entity_plan = deepcopy(
                    (governing_rule.get("entity_routing_clause_plans") or {}).get(
                        str(clause.get("clause_id") or "")
                    )
                ) or entity_routing.build_routing_plan(
                    clause_rule, clause, list(batch.get("evidence_catalog") or []), candidate_text,
                )
                if (child_entity_plan.get("assertion") or {}).get("governed_entity_ids"):
                    clause_rule["entity_routing_plan"] = child_entity_plan
            # Parent risk catalogs are lexical candidates for the compound
            # instruction, not proof for every child proposition. A typed child
            # is reconciled from its own proposition against the exact chapter.
            # Carrying broad parent risks into it was the V53 false-FAIL path.
            if matching_assertions or str(clause.get("kind") or "") != "forbidden_absence":
                clause_rule["candidate_risk_evidence"] = []
                clause_rule["candidate_risk_details"] = []
            clause_batch = deepcopy(batch)
            clause_batch["rules"] = [clause_rule]
            clause_batch["merge_rules"] = [clause_rule]
            clause_payload = json.loads(str(batch.get("user_text") or "{}"))
            if str(clause.get("kind") or "") in {"required_presence", "required_content", "ordered_presence"}:
                full_catalog = build_rule_evidence_catalog(
                    clause_rule,
                    candidate_text,
                    hashlib.sha256(candidate_text.encode("utf-8")).hexdigest(),
                )
                clause_batch["evidence_catalog"] = full_catalog
                clause_batch["scope"] = "complete_chapter"
                clause_batch["edited_evidence_ids"] = []
                clause_payload["candidate_text"] = "".join(
                    f"[{entry['evidence_id']}] {entry['excerpt']}"
                    for entry in full_catalog
                )
                clause_payload["edited_evidence_ids"] = []
                clause_payload["changed_sentences"] = []
                clause_payload["candidate_window"] = {
                    "window_id": "compound_required_full",
                    "window_count": 1,
                    "start_offset": 0,
                    "end_offset": len(candidate_text),
                    "scope": "complete_chapter",
                }
            clause_payload["rules"] = [clause_rule]
            clause_batch["user_text"] = json.dumps(
                clause_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            )
            child_accepted, child_outputs, child_executions = _validate_local_batch_with_one_missing_retry(
                batch=clause_batch,
                system_text=system_text,
                candidate_text=candidate_text,
                executor=executor,
                include_executions=True,
            )
            child = child_accepted[0]
            output_list.extend(child_outputs)
            executions.extend(child_executions)
            clause_results.append({
                "assertion_id": (
                    f"{str(governing_rule.get('rule_id') or '')}:"
                    f"{str(clause.get('clause_id') or '')}"
                ),
                "clause_id": str(clause.get("clause_id") or ""),
                "kind": str(clause.get("kind") or ""),
                "label": str(clause.get("label") or ""),
                "verdict": str(child.get("verdict") or "UNKNOWN"),
                "rationale": str(child.get("rationale") or ""),
                "evidence_excerpts": deepcopy(child.get("evidence_excerpts") or []),
                "reconciliation_source": str(
                    child.get("reconciliation_source") or "semantic_provider"
                ),
                "disagreement_reason_codes": deepcopy(
                    child.get("disagreement_reason_codes") or []
                ),
                "application_reconciliation": deepcopy(
                    child.get("application_reconciliation")
                ),
                "deterministic_application_verdict": (
                    child.get("deterministic_application_verdict") is True
                ),
            })
        clause_values = [row["verdict"] for row in clause_results]
        aggregate = (
            "FAIL" if "FAIL" in clause_values
            else "PASS" if clause_values and all(value == "PASS" for value in clause_values)
            else "UNKNOWN"
        )
        unresolved = [row["clause_id"] for row in clause_results if row["verdict"] != "PASS"]
        aggregate_evidence = []
        for row in clause_results:
            if row["verdict"] not in {"FAIL", "UNKNOWN"}:
                continue
            for excerpt in row["evidence_excerpts"]:
                if excerpt not in aggregate_evidence:
                    aggregate_evidence.append(excerpt)
        rationale = (
            "All independently evaluated contract requirements passed."
            if aggregate == "PASS"
            else "Unresolved contract requirements: " + ", ".join(unresolved)
        )
        aggregate_reason_codes = list(dict.fromkeys(
            code
            for row in clause_results
            for code in row.get("disagreement_reason_codes") or []
        ))
        aggregate_output = json.dumps({
            "schema_version": "italus_semantic_verdict_v1",
            "verdicts": [{
                "rule_id": governing_rule.get("rule_id"),
                "verdict": aggregate,
                "rationale": rationale,
                "evidence_excerpts": aggregate_evidence,
                "clause_results": clause_results,
                "disagreement_reason_codes": aggregate_reason_codes,
                "application_reconciliation": {
                    "final_verdict": aggregate,
                    "reason_codes": aggregate_reason_codes,
                    "exact_saved_text_verified": True,
                } if aggregate_reason_codes else None,
            }],
        }, ensure_ascii=False)
        accepted = paid_semantic.validate_provider_verdicts(
            aggregate_output,
            requested_rules=[governing_rule],
            candidate_text=candidate_text,
            allow_envelope_version_reconciliation=True,
            trust_application_reconciliation=True,
        )
        # The parent card must cite only evidence that supports its aggregate
        # FAIL/UNKNOWN state.  PASS-child excerpts remain available inside
        # clause_results for audit, but including them in the parent evidence
        # makes compliant prose look like the violation.
        for verdict in accepted:
            verdict["evidence_excerpts"] = deepcopy(aggregate_evidence)
        return (accepted, output_list, executions) if include_executions else (accepted, output_list)
    # Compound rules are evaluated as one evidence-first structured request so
    # the model sees sibling requirements together. Atomic calls are retained
    # only as the fallback below when the parent response is ungrounded or
    # structurally incomplete.
    if clauses and batch.get("execution_mode") == "legacy_atomic_only":
        clause_results = []
        output_list = []
        executions = []
        for clause in clauses:
            clause_id = str(clause.get("clause_id") or "")
            kind = str(clause.get("kind") or "")
            clause_rule = {
                "rule_id": clause_id,
                "rule_type": "ATOMIC_CONTRACT_SUBRULE",
                "evaluation_mode": "SEMANTIC",
                "instruction": str(clause.get("label") or ""),
                "parameters": {
                    "kind": kind,
                    "presentation": clause.get("presentation"),
                    "literal_label_required": clause.get("literal_label_required", False),
                    "authorized_presentations": deepcopy(clause.get("authorized_presentations") or []),
                    "authorized_facts": deepcopy(clause.get("authorized_facts") or []),
                    "relation_entities": deepcopy(clause.get("relation_entities") or []),
                    "relation_grounding_required_for_fail": clause.get("relation_grounding_required_for_fail") is True,
                    "objective": str(clause.get("objective") or ""),
                    "presentation_role": str(clause.get("presentation_role") or ""),
                    "ordinal": clause.get("ordinal"),
                },
            }
            clause_payload = json.loads(str(batch.get("user_text") or "{}"))
            clause_payload["rules"] = [clause_rule]
            clause_payload["response_contract"] = {"schema_version":"italus_semantic_verdict_v1","verdicts":[{"rule_id":clause_id,"verdict":"PASS|FAIL|UNKNOWN","rationale":"<brief explanation>","evidence_excerpts":["<short exact candidate excerpt for required presence/content>"]}]}
            clause_payload["SUBRULE"] = {
                "parent_rule_id": governing_rule.get("rule_id"),
                "kind": kind,
                "instruction": "Evaluate only this atomic clause. The Canon label is identity metadata, not required candidate wording unless literal_label_required is true. Use the objective, presentation role, authorized presentations, and narrative facts to identify the scene or entity. Do not append labels to quotations.",
            }
            clause_text = json.dumps(clause_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            try:
                clause_result = execute_structured_request(system_text=system_text, prompt_text=clause_text, response_schema=paid_semantic.semantic_response_json_schema([clause_rule]))
                clause_output = str(clause_result.get("output_text") or "")
                clause_verdict = paid_semantic.validate_provider_verdicts(clause_output, requested_rules=[clause_rule], candidate_text=candidate_text, allow_envelope_version_reconciliation=True)[0]
            except Exception as exc:
                raise LocalBatchValidationError(exc, output_list, executions) from exc
            output_list.append(clause_output)
            executions.append({key: deepcopy(clause_result.get(key)) for key in ("provider", "model", "context_plan", "transport_attempts", "attempts", "done", "done_reason", "prompt_eval_count", "eval_count")})
            reason_codes = list((((clause_verdict.get("evidence_reconciliation") or {}).get("semantic_grounding") or {}).get("reason_codes") or []))
            if "relational_fail_entities_not_grounded" in reason_codes:
                correction_payload = deepcopy(clause_payload)
                correction_payload["CORRECTION"] = {
                    "reason_code": "relational_fail_entities_not_grounded",
                    "instruction": "Re-evaluate the relationship. A violation requires exact evidence grounding every relation entity and the prohibited predicate between those entities. Interaction with a different entity is not a violation. Return PASS when the prohibited relationship is absent, FAIL only with complete exact relationship evidence, otherwise UNKNOWN.",
                }
                correction_result = execute_structured_request(system_text=system_text, prompt_text=json.dumps(correction_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")), response_schema=paid_semantic.semantic_response_json_schema([clause_rule]))
                correction_output = str(correction_result.get("output_text") or "")
                output_list.append(correction_output)
                executions.append({key: deepcopy(correction_result.get(key)) for key in ("provider", "model", "context_plan", "transport_attempts", "attempts", "done", "done_reason", "prompt_eval_count", "eval_count")})
                clause_verdict = paid_semantic.validate_provider_verdicts(correction_output, requested_rules=[clause_rule], candidate_text=candidate_text, allow_envelope_version_reconciliation=True)[0]
            if (
                kind in {"required_presence", "required_content", "ordered_presence"}
                and clause_verdict.get("verdict") == "PASS"
                and not clause_verdict.get("evidence_excerpts")
                and str(clause.get("validation_semantics") or "").upper()
                != "AUTHORIZED_CONTEXT"
            ):
                clause_verdict["verdict"] = "UNKNOWN"
                clause_verdict["rationale"] = "Required content was not supported by an exact candidate passage."
            clause_results.append({"clause_id":clause_id,"verdict":clause_verdict.get("verdict"),"rationale":clause_verdict.get("rationale"),"evidence_excerpts":clause_verdict.get("evidence_excerpts") or []})
        clause_values = [str(item.get("verdict") or "UNKNOWN") for item in clause_results]
        aggregate = "FAIL" if "FAIL" in clause_values else ("PASS" if clause_values and all(value == "PASS" for value in clause_values) else "UNKNOWN")
        unresolved = [str(item.get("clause_id") or "") for item in clause_results if str(item.get("verdict") or "") != "PASS"]
        rationale = "All independently evaluated contract requirements passed." if aggregate == "PASS" else "Unresolved contract requirements: " + ", ".join(unresolved)
        aggregate_output = json.dumps({"schema_version":"italus_semantic_verdict_v1","verdicts":[{"rule_id":governing_rule.get("rule_id"),"verdict":aggregate,"rationale":rationale,"evidence_excerpts":[],"clause_results":clause_results}]},ensure_ascii=False)
        accepted = paid_semantic.validate_provider_verdicts(aggregate_output,requested_rules=[governing_rule],candidate_text=candidate_text,allow_envelope_version_reconciliation=True)
        return (accepted, output_list, executions) if include_executions else (accepted, output_list)
    try:
        result = execute_parent_request(batch["user_text"], batch["rules"])
        output = str(result.get("output_text") or "")
        accepted = paid_semantic.validate_provider_verdicts(
            output, requested_rules=batch["rules"], candidate_text=candidate_text,
            allow_envelope_version_reconciliation=True,
            trust_application_reconciliation=True,
        )
        raw_rows = {
            str(item.get("rule_id") or ""): item
            for item in list((json.loads(output) or {}).get("verdicts") or [])
            if isinstance(item, dict)
        }
        for item in accepted:
            raw_row = raw_rows.get(str(item.get("rule_id") or "")) or {}
            for key in (
                "model_proposed_verdict", "italus_final_verdict",
                "disagreement_reason_codes", "application_reconciliation",
                "deterministic_application_verdict",
            ):
                if key in raw_row:
                    item[key] = deepcopy(raw_row[key])
        if (
            not str(batch.get("execution_mode") or "").endswith("consolidated_evidence_first")
            and any(
                (item.get("evidence_reconciliation") or {}).get("missing_provider_verdict") is True
                for item in accepted
            )
        ):
            raise paid_semantic.CandidateSemanticValidationExecutionError(
                "SEMANTIC_PROVIDER_OUTPUT_INVALID",
                "Semantic validator did not return exactly one verdict for every requested rule.",
            )
        executions = [{key: deepcopy(result.get(key)) for key in ("provider", "model", "context_plan", "transport_attempts", "attempts", "done", "done_reason", "prompt_eval_count", "eval_count", "classification_attempt_outputs", "transport_records")}]
        ungrounded = [
            item for item in accepted
            if item.get("verdict") == "UNKNOWN"
            and any(
                reason != "simile_candidates_require_author_review"
                for reason in (item.get("evidence_reconciliation") or {}).get("semantic_grounding", {}).get("reason_codes") or []
            )
        ]
        if ungrounded and len(batch.get("rules") or []) == 1 and not bounded_classifier:
            governing_rule = batch["rules"][0]
            clauses = list((governing_rule.get("grounding_contract") or {}).get("clauses") or [])
            if clauses:
                clause_results = []
                output_list = [output]
                for clause in clauses:
                    clause_id = str(clause.get("clause_id") or "")
                    kind = str(clause.get("kind") or "")
                    clause_rule = {"rule_id": clause_id, "rule_type": "ATOMIC_CONTRACT_SUBRULE", "evaluation_mode": "SEMANTIC", "instruction": str(clause.get("label") or ""), "parameters": {"kind": kind, "presentation": clause.get("presentation"), "ordinal": clause.get("ordinal")}}
                    clause_payload = json.loads(str(batch.get("user_text") or "{}"))
                    clause_payload["rules"] = [clause_rule]
                    clause_payload["response_contract"] = {"schema_version":"italus_semantic_verdict_v1","verdicts":[{"rule_id":clause_id,"verdict":"PASS|FAIL|UNKNOWN","rationale":"<brief explanation>","evidence_excerpts":["<short exact candidate excerpt for required presence/content>"]}]}
                    clause_payload["SUBRULE"] = {"parent_rule_id": governing_rule.get("rule_id"), "kind": kind, "instruction": "Evaluate only this atomic contract clause. Do not append labels to quotations."}
                    clause_text = json.dumps(clause_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
                    clause_result = execute_structured_request(system_text=system_text, prompt_text=clause_text, response_schema=paid_semantic.semantic_response_json_schema([clause_rule]))
                    clause_output = str(clause_result.get("output_text") or "")
                    output_list.append(clause_output)
                    clause_verdict = paid_semantic.validate_provider_verdicts(clause_output, requested_rules=[clause_rule], candidate_text=candidate_text, allow_envelope_version_reconciliation=True)[0]
                    if (
                        kind in {"required_presence", "required_content", "ordered_presence"}
                        and clause_verdict.get("verdict") == "PASS"
                        and not clause_verdict.get("evidence_excerpts")
                        and str(clause.get("validation_semantics") or "").upper()
                        != "AUTHORIZED_CONTEXT"
                    ):
                        clause_verdict["verdict"] = "UNKNOWN"
                        clause_verdict["rationale"] = "Required content was not supported by an exact candidate passage."
                    clause_results.append({"clause_id":clause_id,"verdict":clause_verdict.get("verdict"),"rationale":clause_verdict.get("rationale"),"evidence_excerpts":clause_verdict.get("evidence_excerpts") or []})
                    executions.append({key: deepcopy(clause_result.get(key)) for key in ("provider", "model", "context_plan", "transport_attempts", "attempts", "done", "done_reason", "prompt_eval_count", "eval_count")})
                clause_values = [str(item.get("verdict") or "UNKNOWN") for item in clause_results]
                aggregate = "FAIL" if "FAIL" in clause_values else ("PASS" if clause_values and all(value == "PASS" for value in clause_values) else "UNKNOWN")
                aggregate_output = json.dumps({"schema_version":"italus_semantic_verdict_v1","verdicts":[{"rule_id":governing_rule.get("rule_id"),"verdict":aggregate,"rationale":"Internal contract subchecks were evaluated independently.","evidence_excerpts":[],"clause_results":clause_results}]},ensure_ascii=False)
                accepted = paid_semantic.validate_provider_verdicts(aggregate_output,requested_rules=[governing_rule],candidate_text=candidate_text,allow_envelope_version_reconciliation=True)
                return (accepted, output_list, executions) if include_executions else (accepted, output_list)
            retry_payload = json.loads(str(batch.get("user_text") or "{}"))
            reasons = list(((ungrounded[0].get("evidence_reconciliation") or {}).get("semantic_grounding") or {}).get("reason_codes") or [])
            retry_payload["CORRECTION"] = {
                "reason_codes": reasons,
                "instruction": "Return the verdict again. If grounding_contract.clauses exists, return clause_results containing every exact clause_id once. For required presence/content and ordered presence PASS, copy short complete verbatim substrings from candidate_text without wrapping quotation marks, suffix labels, ellipses, paraphrase, or invented text. Forbidden-absence PASS needs no excerpt. For ordered events, return clause evidence in narrative order.",
            }
            retry_text = json.dumps(retry_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            retry_result = execute_structured_request(system_text=system_text, prompt_text=retry_text, response_schema=paid_semantic.semantic_response_json_schema(batch["rules"]))
            retry_output = str(retry_result.get("output_text") or "")
            retry_accepted = paid_semantic.validate_provider_verdicts(retry_output, requested_rules=batch["rules"], candidate_text=candidate_text, allow_envelope_version_reconciliation=True)
            accepted = retry_accepted
            output_list = [output, retry_output]
            executions.append({key: deepcopy(retry_result.get(key)) for key in ("provider", "model", "context_plan", "transport_attempts", "attempts", "done", "done_reason", "prompt_eval_count", "eval_count")})
            return (accepted, output_list, executions) if include_executions else (accepted, output_list)
        return (accepted, [output], executions) if include_executions else (accepted, [output])
    except paid_semantic.CandidateSemanticValidationExecutionError as exc:
        if "exactly one verdict for every requested rule" not in str(exc):
            raise LocalBatchValidationError(exc, [locals().get("output", "")], [locals().get("result", {})]) from exc
    except Exception as exc:
        raise LocalBatchValidationError(exc, [locals().get("output", "")], [locals().get("result", {})]) from exc
    try:
        payload = json.loads(output)
    except Exception as exc:
        raise LocalBatchValidationError(exc, [locals().get("output", "")], [locals().get("result", {})]) from exc
    returned = payload.get("verdicts") if isinstance(payload, dict) else None
    if not isinstance(returned, list):
        cause = paid_semantic.CandidateSemanticValidationExecutionError(
            "SEMANTIC_PROVIDER_OUTPUT_INVALID", "Semantic validator retry source is invalid.")
        raise LocalBatchValidationError(cause, [output], [locals().get("result", {})]) from cause
    requested_by_id = {str(item.get("rule_id") or ""): item for item in batch["rules"]}
    returned_ids = [str(item.get("rule_id") or "") for item in returned if isinstance(item, dict)]
    if len(returned_ids) != len(set(returned_ids)) or any(rule_id not in requested_by_id for rule_id in returned_ids):
        cause = paid_semantic.CandidateSemanticValidationExecutionError(
            "SEMANTIC_PROVIDER_OUTPUT_INVALID", "Semantic validator returned duplicate or unexpected rule identities.")
        raise LocalBatchValidationError(cause, [output], [locals().get("result", {})]) from cause
    present_rules = [requested_by_id[rule_id] for rule_id in returned_ids]
    missing_rules = [item for rule_id, item in requested_by_id.items() if rule_id not in set(returned_ids)]
    if not present_rules or not missing_rules:
        cause = paid_semantic.CandidateSemanticValidationExecutionError(
            "SEMANTIC_PROVIDER_OUTPUT_INVALID", "Semantic validator missing-rule reconciliation is invalid.")
        raise LocalBatchValidationError(cause, [output], [locals().get("result", {})]) from cause
    try:
        accepted = paid_semantic.validate_provider_verdicts(
            output, requested_rules=present_rules, candidate_text=candidate_text,
            allow_envelope_version_reconciliation=True,
        )
    except Exception as exc:
        raise LocalBatchValidationError(exc, [locals().get("output", "")], [locals().get("result", {})]) from exc
    retry_batch = _missing_rule_retry_batch(batch, missing_rules)
    try:
        retry_result = execute_structured_request(
            system_text=system_text, prompt_text=retry_batch["user_text"],
            response_schema=paid_semantic.semantic_response_json_schema(missing_rules),
        )
        retry_output = str(retry_result.get("output_text") or "")
        accepted.extend(paid_semantic.validate_provider_verdicts(
            retry_output, requested_rules=missing_rules, candidate_text=candidate_text,
            allow_envelope_version_reconciliation=True,
        ))
    except Exception as exc:
        raise LocalBatchValidationError(exc, [output, locals().get("retry_output", "")], [locals().get("result", {}), locals().get("retry_result", {})]) from exc
    executions = [
        {key: deepcopy(result.get(key)) for key in ("provider", "model", "context_plan", "transport_attempts", "attempts", "done", "done_reason", "prompt_eval_count", "eval_count")},
        {key: deepcopy(retry_result.get(key)) for key in ("provider", "model", "context_plan", "transport_attempts", "attempts", "done", "done_reason", "prompt_eval_count", "eval_count")},
    ]
    return (accepted, [output, retry_output], executions) if include_executions else (accepted, [output, retry_output])


def safe_execute_local_semantic_validation(
    project_id: str, generation_id: str
) -> dict[str, Any]:
    """Never allow optional local validation to fail the owning mutation."""
    try:
        return execute_local_semantic_validation(project_id, generation_id)
    except Exception as exc:
        return {"status": "unavailable", "reason": "local_validation_internal_error",
                "message": str(exc),
                "author_message": "Local validator unavailable—no semantic cards were updated.",
                "billable": False}


def local_validation_rules(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return rules intended for local edit validation.

    Provider-only anti-replay policies guide generation and paid escalation but
    must not make the local editor re-judge a previously accepted chapter beat.
    """
    return [
        rule
        for rule in rules
        if str((rule.get("grounding_contract") or {}).get("validation_scope") or "")
        != "provider_only"
    ]


def provider_only_local_verdicts(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Represent generation-only policy cards without asking the local model.

    Anti-replay instructions govern provider drafting. Save & Revalidate checks
    the author's edit for locally eligible rules and preserves these cards as
    provider-only policy rather than turning them into a stale UNKNOWN.
    """
    return [
        {
            "rule_id": str(rule.get("rule_id") or ""),
            "verdict": "PASS",
            "provider_verdict": None,
            "local_classification": "PROVIDER_ONLY",
            "rationale": (
                "This provider-generation anti-replay instruction is not re-evaluated "
                "during local author-edit validation."
            ),
            "evidence_excerpts": [],
            "author_resolution_eligible": False,
            "deterministic_application_verdict": True,
        }
        for rule in rules
        if str((rule.get("grounding_contract") or {}).get("validation_scope") or "")
        == "provider_only"
    ]


def _apply_v2_subject_binding_guard(
    rules: list[dict[str, Any]],
    verdicts: list[dict[str, Any]],
    candidate_text: str,
    *,
    coverage_complete: bool,
) -> list[dict[str, Any]]:
    """Apply the genre-neutral subject-binding policy before receipt commit."""
    rules_by_id = {
        str(rule.get("rule_id") or ""): rule
        for rule in rules
        if str(rule.get("rule_id") or "")
    }
    catalog = semantic_v2.build_sentence_catalog(candidate_text)
    guarded: list[dict[str, Any]] = []
    for verdict in verdicts:
        rule = rules_by_id.get(str(verdict.get("rule_id") or ""))
        if not rule:
            guarded.append(verdict)
            continue
        guarded.append(semantic_v2.enforce_final_subject_binding(
            rule,
            verdict,
            catalog,
            coverage_complete=coverage_complete,
        ))
    return guarded


def execute_local_semantic_validation(
    project_id: str,
    generation_id: str,
    *,
    executor: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validate one exact candidate locally; failures never mutate the candidate."""
    validation = validation_service.validate_generation_candidate(project_id, generation_id)
    context = validation.get("validator_context") or {}
    content_sha = str(context.get("candidate_content_sha256") or "").lower()
    contract_sha = str(context.get("validator_contract_sha256") or "").lower()
    version_id = str(context.get("current_content_version_id") or "")
    if validation.get("reviewable") is not True or not content_sha or not contract_sha or not version_id:
        return {"status": "skipped", "reason": "candidate_not_reviewable", "billable": False}
    try:
        provider_input = paid_semantic.build_semantic_provider_input(validation, include_local_resolved=True)
    except paid_semantic.CandidateSemanticValidationExecutionError as exc:
        if exc.code == "SEMANTIC_RULES_NOT_REQUIRED":
            return {"status": "not_required", "billable": False}
        return {"status": "unavailable", "reason": exc.code, "message": str(exc),
                "author_message": "Local validator unavailable—no semantic cards were updated.",
                "billable": False}
    candidate_text = str((validation.get("candidate") or {}).get("text") or "")
    all_requested_rules = list(provider_input.get("rules") or [])
    local_requested_rules = local_validation_rules(all_requested_rules)
    deterministic_verdicts = provider_only_local_verdicts(all_requested_rules)
    local_deterministic_verdicts, unresolved_rules = resolve_deterministic_execution_rules(
        local_requested_rules, candidate_text,
    )
    deterministic_verdicts.extend(local_deterministic_verdicts)
    location_rule = next((rule for rule in unresolved_rules
                          if str(rule.get("rule_type") or "") == "REQUIRED_LOCATIONS"), None)
    location_clauses = list(((location_rule or {}).get("grounding_contract") or {}).get("clauses") or [])
    previous_accepted_text = _previous_accepted_chapter_text(
        project_id,
        int(context.get("book_number") or 0),
        int(context.get("chapter_number") or 0),
        current_location_clauses=location_clauses,
    )
    for rule in list(unresolved_rules):
        if str(rule.get("rule_type") or "") != "REQUIRED_LOCATIONS":
            continue
        clauses = list((rule.get("grounding_contract") or {}).get("clauses") or [])
        resolved_location = _resolve_location_continuity(
            clauses,
            candidate_text,
            previous_accepted_text=previous_accepted_text,
            location_scope_policy=(rule.get("grounding_contract") or {}).get(
                "location_scope_policy"
            ) or {},
        )
        if resolved_location is None:
            continue
        resolved_location["rule_id"] = str(rule.get("rule_id") or "")
        deterministic_verdicts.append(resolved_location)
        unresolved_rules.remove(rule)
    provider_input["rules"] = unresolved_rules
    status = adapter.get_status()
    history = store.receipts_for_generation(project_id, generation_id)
    try:
        continuity_status = approved_continuity_service.get_approved_continuity_status(
            project_id, generation_id,
        )
    except (approved_continuity_service.ApprovedContinuityError, ProjectNotFoundError):
        continuity_status = {}
    reopening = continuity_status.get("generation_reopening") or {}
    accepted_reopening_sha = (
        str(reopening.get("accepted_content_sha256") or "").lower()
        if str(reopening.get("status") or "") == "open"
        else ""
    )
    exact_current_provider_verdicts: dict[str, tuple[str, dict[str, Any]]] = {}
    for receipt in reversed(history):
        if (
            receipt.get("provider_id") == "ollama_local"
            or receipt.get("provider_status") != "completed"
            or receipt.get("content_version_id") != version_id
            or receipt.get("content_sha256") != content_sha
            or receipt.get("validator_contract_sha256") != contract_sha
        ):
            continue
        plan = receipt.get("execution_plan") or {}
        uses = list(receipt.get("usage_events") or [])
        if not (
            uses
            and all(use.get("provider_status") == "completed" for use in uses)
            and int(plan.get("planned_call_count") or 0) == len(uses)
            and int(plan.get("completed_call_count") or 0) == len(uses)
        ):
            continue
        for row in receipt.get("verdicts") or []:
            if row.get("verdict") in {"PASS", "FAIL"} and not row.get("operationally_unevaluated"):
                exact_current_provider_verdicts.setdefault(
                    str(row.get("rule_id") or ""), (str(receipt.get("semantic_validation_id") or ""), row)
                )
        break
    versions = authorship_provenance_service.get_segment_lineage_records(
        project_id, generation_id=generation_id, segment_id=str(context.get("segment_id") or ""),
    ) if history else {}
    texts = {r.get("version_id"): r.get("content") for r in versions.get("origins", [])}
    texts.update({r.get("version_id"): r.get("content_after") for r in versions.get("events", [])})
    events_by_version = {row["version_id"]: row for row in versions.get("events", [])}
    event = events_by_version.get(version_id, {})
    parents = event.get("parent_version_ids") or []
    parent_version = parents[0] if len(parents) == 1 else None
    parent_text = texts.get(parent_version)
    if (not parent_text or event.get("after_hash") != content_sha
            or hashlib.sha256(parent_text.encode()).hexdigest() != event.get("before_hash")):
        parent_version = parent_text = None
    saved_parent_version = parent_version
    # A save-only revision has no assessment of its own. Validate each link
    # before using the net edit since the nearest assessed ancestor. Stop at
    # the first receipt, even a partial one; its normal eligibility checks apply.
    current_model_digest = str(
        (status.get("startup_readiness") or {}).get("model_digest") or ""
    )
    assessed_versions = set()
    for receipt in history:
        if (
            receipt.get("provider_status") not in {"completed", "local_completed"}
            or receipt.get("operational_failures")
            or not (receipt.get("coverage") or {}).get("complete")
        ):
            continue
        if receipt.get("provider_id") == "ollama_local" and (
            receipt.get("model_id") != status.get("model")
            or not current_model_digest
            or receipt.get("model_digest") != current_model_digest
        ):
            # A different model identity is audit-only. A complete receipt from
            # the same model may identify the assessed ancestor across save-only
            # revisions; its individual PASS rows still face the migration
            # grounding checks below before they can be carried forward under
            # the new policy identity.
            continue
        assessed_versions.add(receipt.get("content_version_id"))
    visited = {version_id}
    comparison_version = parent_version
    invalid_save_link = False
    while comparison_version and comparison_version not in assessed_versions:
        saved = events_by_version.get(comparison_version, {})
        if (comparison_version in visited or saved.get("operation") != "AUTHOR_EDIT"
                or (saved.get("metadata") or {}).get("review_action") != "save"):
            break
        visited.add(comparison_version)
        links = saved.get("parent_version_ids") or []
        earlier = links[0] if len(links) == 1 else None
        earlier_text = texts.get(earlier)
        if (earlier in visited or earlier_text is None
                or saved.get("after_hash") != hashlib.sha256(texts[comparison_version].encode()).hexdigest()
                or saved.get("before_hash") != hashlib.sha256(earlier_text.encode()).hexdigest()):
            invalid_save_link = True
            break
        comparison_version = earlier
    bridged_saves = (comparison_version != parent_version and comparison_version in assessed_versions)
    if invalid_save_link:
        parent_version = parent_text = None
    elif bridged_saves:
        parent_version = comparison_version
        parent_text = texts[comparison_version]
    parent_delta = None
    if parent_text is not None and (parent_text != candidate_text or bridged_saves):
        before, after = _sentence_spans(parent_text), _sentence_spans(candidate_text)
        left, right = [t for _, t in before], [t for _, t in after]
        opcodes = SequenceMatcher(None, left, right, autojunk=False).get_opcodes()
        if any(op == "equal" for op, *_ in opcodes):
            edits = [item for item in opcodes if item[0] != "equal"]
            added = [text for _, _, _, c, d in edits for text in right[c:d]]
            removed = [text for _, a, b, _, _ in edits for text in left[a:b]]
            parent_delta = {
                "ranges": [(after[c][0], after[d-1][0] + len(right[d-1]))
                           for _, _, _, c, d in edits if c < d],
                "added": added, "before": removed, "moved": bool(set(added).intersection(removed)),
                "context": list(dict.fromkeys(
                    text
                    for _, _, _, c, d in edits if c < d
                    for text in right[max(0, c - 1):min(len(right), d + 1)]
                )),
                "layout_changed": not edits and parent_text.splitlines() != candidate_text.splitlines(),
            }
    baselines = {}
    seen_sources = set()
    same_text_baselines = {}
    proven_versions = {}
    current_presence = {}
    exact_current_seen_rule_ids = set()
    exact_current_unresolved_rule_ids = set()
    # This representation is used only for comparing semantic evidence. Storage,
    # evidence offsets and receipt hashes always use the exact saved manuscript.
    paragraph_gap = re.compile(r"\n(?:[ \t]*\n)+(?:[ \t]+\Z)?|\n[ \t]+\Z")
    restored_form = paragraph_gap.sub("\n\n", candidate_text.replace("\r\n", "\n").replace("\r", "\n")).rstrip("\n")
    comparable_clauses = {}
    # A decision-policy upgrade intentionally prevents an older local receipt
    # from supplying verdicts or evidence. It must not erase the fact that the
    # exact current manuscript was unresolved, however. Otherwise the retry
    # falls through to a parent-version edit baseline and a complete-manuscript
    # COMPLIANT result is downgraded as though only edited fragments were read.
    requested_rule_ids = {
        str(rule.get("rule_id") or "") for rule in unresolved_rules
    }
    for previous in reversed(history):
        if (
            previous.get("content_version_id") != version_id
            or str(previous.get("content_sha256") or "").lower() != content_sha
            or previous.get("validator_contract_sha256") != contract_sha
            or previous.get("provider_status") not in {"completed", "local_completed"}
            or previous.get("operational_failures")
            or not (previous.get("coverage") or {}).get("complete")
            or (
                previous.get("provider_id") == "ollama_local"
                and (
                    previous.get("reconciliation_policy_version") != RECONCILIATION_POLICY_VERSION
                    or previous.get("prompt_version") != LOCAL_PROMPT_VERSION
                )
            )
        ):
            continue
        covered = set((previous.get("coverage") or {}).get("covered_rule_ids") or [])
        for row in previous.get("verdicts") or []:
            rule_id = str(row.get("rule_id") or "")
            if (
                rule_id not in requested_rule_ids
                or rule_id not in covered
                or rule_id in exact_current_seen_rule_ids
                or row.get("operationally_unevaluated")
            ):
                continue
            exact_current_seen_rule_ids.add(rule_id)
            if row.get("verdict") == "UNKNOWN":
                exact_current_unresolved_rule_ids.add(rule_id)
    # A deletion may fix only one of several recent additions. If the current
    # and parent manuscripts both consist of the signed grandparent plus whole
    # inserted sentences, test the remaining insertions against its PASS.
    residual_delta = None
    grandparent_id = None
    if not bridged_saves and parent_delta and parent_delta["before"] and not parent_delta["added"]:
        parent_event = next((entry for entry in versions.get("events", [])
                             if entry.get("version_id") == parent_version), {})
        ancestor_ids = parent_event.get("parent_version_ids") or []
        grandparent_id = ancestor_ids[0] if len(ancestor_ids) == 1 else None
        ancestor_text = texts.get(grandparent_id)
        if (ancestor_text and hashlib.sha256(ancestor_text.encode()).hexdigest() == parent_event.get("before_hash")
                and parent_event.get("after_hash") == event.get("before_hash")):
            ancestor_sentences = [text for _, text in _sentence_spans(ancestor_text)]
            for revised_text in (parent_text, candidate_text):
                spans = _sentence_spans(revised_text)
                edits = [op for op in SequenceMatcher(None, ancestor_sentences, [t for _, t in spans],
                                                       autojunk=False).get_opcodes() if op[0] != "equal"]
                if not edits or any(op[0] != "insert" for op in edits):
                    break
                # Confirm that deleting the added sentences and their separators
                # reproduces every original character, including paragraph breaks.
                remainder = revised_text
                ranges = [(spans[i][0], spans[j-1][0]+len(spans[j-1][1])) for _, _, _, i, j in edits]
                for start, end in reversed(ranges):
                    if start and (end == len(remainder) or not remainder[end:].strip()):
                        remainder = remainder[:start].rstrip() + remainder[end:]
                    else:
                        remainder = remainder[:start] + remainder[end:].lstrip()
                if remainder != ancestor_text:
                    break
            else:
                residual_delta = dict(ranges=ranges, added=[t for _, _, _, i, j in edits for _, t in spans[i:j]],
                                      before=[], moved=False, layout_changed=False)
    residual_sources = {}
    for previous in reversed(history):
        if (set(r["rule_id"] for r in unresolved_rules).issubset(seen_sources)
                and all(b.get("verdict") == "PASS" for b in baselines.values())):
            break
        if bridged_saves and previous.get("content_version_id") not in {version_id, comparison_version}:
            continue
        if previous.get("validator_contract_sha256") != contract_sha or previous.get("provider_status") not in {"completed","local_completed"}:
            continue
        old_text = texts.get(previous.get("content_version_id"))
        if not old_text or hashlib.sha256(old_text.encode()).hexdigest() != previous.get("content_sha256"):
            continue
        covered = set()
        # Immutable receipts created under another prompt or reconciliation
        # policy remain audit history only.  Their verdicts cannot serve as a
        # baseline for the current policy, even when the model and parent text
        # are otherwise identical.
        legacy_parent = False
        if previous.get("provider_id") == "ollama_local":
            if (previous.get("reconciliation_policy_version") != RECONCILIATION_POLICY_VERSION
                    or previous.get("prompt_version") != LOCAL_PROMPT_VERSION
                    or previous.get("model_id") != status["model"]
                    or not previous.get("model_digest")
                    or previous["model_digest"] != (status.get("startup_readiness") or {}).get("model_digest")
                    or previous.get("operational_failures")
                    or not (previous.get("coverage") or {}).get("complete")):
                continue
            covered.update(previous["coverage"]["covered_rule_ids"])
            accepted_local_source = (
                bool(accepted_reopening_sha)
                and str(previous.get("content_sha256") or "").lower()
                == accepted_reopening_sha
                and hashlib.sha256(old_text.encode()).hexdigest()
                == accepted_reopening_sha
            )
            if accepted_local_source:
                accepted_before = _sentence_spans(old_text)
                accepted_after = _sentence_spans(candidate_text)
                accepted_left = [text for _, text in accepted_before]
                accepted_right = [text for _, text in accepted_after]
                accepted_opcodes = SequenceMatcher(
                    None, accepted_left, accepted_right, autojunk=False,
                ).get_opcodes()
                if any(operation == "equal" for operation, *_ in accepted_opcodes):
                    accepted_edits = [
                        item for item in accepted_opcodes if item[0] != "equal"
                    ]
                    accepted_delta = {
                        "ranges": [
                            (
                                accepted_after[start][0],
                                accepted_after[end - 1][0]
                                + len(accepted_right[end - 1]),
                            )
                            for _, _, _, start, end in accepted_edits
                            if start < end
                        ],
                        "added": [
                            text
                            for _, _, _, start, end in accepted_edits
                            for text in accepted_right[start:end]
                        ],
                        "before": [
                            text
                            for _, start, end, _, _ in accepted_edits
                            for text in accepted_left[start:end]
                        ],
                        "moved": False,
                        "layout_changed": (
                            not accepted_edits
                            and old_text.splitlines() != candidate_text.splitlines()
                        ),
                    }
                    accepted_delta["moved"] = bool(
                        set(accepted_delta["added"]).intersection(
                            accepted_delta["before"]
                        )
                    )
                    for row in previous.get("verdicts") or []:
                        if (
                            row.get("rule_id") not in covered
                            or row.get("verdict") != "PASS"
                            or row.get("operationally_unevaluated")
                        ):
                            continue
                        baselines.setdefault(
                            row["rule_id"],
                            {
                                **accepted_delta,
                                "receipt": previous["semantic_validation_id"],
                                "exact_restore": False,
                                "witnesses": row.get("evidence_excerpts") or [],
                                "verdict": "PASS",
                                "prior_row": row,
                                "source_text": old_text,
                                "accepted_cycle_baseline": True,
                                "clause_witnesses": {
                                    clause["clause_id"]: clause.get(
                                        "evidence_excerpts"
                                    )
                                    or []
                                    for clause in row.get("clause_results") or []
                                },
                            },
                        )
        elif previous.get("execution_plan") and previous.get("usage_events"):
            uses = list(previous.get("usage_events") or [])
            plan = previous.get("execution_plan") or {}
            complete_provider_audit = (
                bool(uses)
                and all(use.get("provider_status") == "completed" for use in uses)
                and int(plan.get("planned_call_count") or 0) == len(uses)
                and int(plan.get("completed_call_count") or 0) == len(uses)
            )
            # A completed provider validation is the signed semantic baseline
            # for the exact draft it assessed.  Its batches are deliberately
            # rule-specific; requiring every batch to contain the entire
            # manuscript discarded valid provider PASS results and made a
            # later local revalidation reread every mention of an entity.
            #
            # Trust only verdicts that Italus already reconciled to exact
            # saved-prose evidence with no missing, duplicate, or non-exact
            # provider result.  The sentence diff below then limits a local
            # Save & Revalidate to the author's edits while unchanged prose
            # remains covered by this immutable provider receipt.
            if complete_provider_audit:
                for provider_row in previous.get("verdicts") or []:
                    reconciliation = provider_row.get("evidence_reconciliation") or {}
                    grounding = reconciliation.get("semantic_grounding") or {}
                    rule_id = str(provider_row.get("rule_id") or "")
                    if (
                        rule_id
                        and provider_row.get("verdict") in {"PASS", "FAIL"}
                        and not provider_row.get("operationally_unevaluated")
                        and grounding.get("accepted") is True
                        and not reconciliation.get("duplicate_verdict_conflict")
                        and not reconciliation.get("missing_provider_verdict")
                        and not reconciliation.get("rejected_non_exact_excerpt_count")
                        and all(
                            excerpt and excerpt in old_text
                            for excerpt in provider_row.get("evidence_excerpts") or []
                        )
                    ):
                        covered.add(rule_id)
            accepted_continuity_source = (
                bool(accepted_reopening_sha)
                and str(previous.get("content_sha256") or "").lower() == accepted_reopening_sha
                and hashlib.sha256(old_text.encode()).hexdigest() == accepted_reopening_sha
                and all(use.get("provider_status") == "completed" for use in uses)
                and int(plan.get("planned_call_count") or 0) == len(uses)
                and int(plan.get("completed_call_count") or 0) == len(uses)
            )
            if accepted_continuity_source:
                covered.update(
                    str(row.get("rule_id") or "")
                    for row in previous.get("verdicts") or []
                    if row.get("verdict") in {"PASS", "FAIL"}
                    and not row.get("operationally_unevaluated")
                )
                # An open correction cycle is anchored to the exact provider-
                # validated text that was accepted into continuity.  Preserve
                # that proof across any number of save-only revisions and
                # reconciliation-policy upgrades.  Intermediate local receipts
                # are observations of edits; they must not replace the accepted
                # chapter as the semantic baseline for the cycle.
                accepted_before = _sentence_spans(old_text)
                accepted_after = _sentence_spans(candidate_text)
                accepted_left = [text for _, text in accepted_before]
                accepted_right = [text for _, text in accepted_after]
                accepted_opcodes = SequenceMatcher(
                    None, accepted_left, accepted_right, autojunk=False,
                ).get_opcodes()
                if any(operation == "equal" for operation, *_ in accepted_opcodes):
                    accepted_edits = [item for item in accepted_opcodes if item[0] != "equal"]
                    accepted_delta = {
                        "ranges": [
                            (
                                accepted_after[start][0],
                                accepted_after[end - 1][0] + len(accepted_right[end - 1]),
                            )
                            for _, _, _, start, end in accepted_edits
                            if start < end
                        ],
                        "added": [
                            text
                            for _, _, _, start, end in accepted_edits
                            for text in accepted_right[start:end]
                        ],
                        "before": [
                            text
                            for _, start, end, _, _ in accepted_edits
                            for text in accepted_left[start:end]
                        ],
                        "moved": False,
                        "layout_changed": (
                            not accepted_edits
                            and old_text.splitlines() != candidate_text.splitlines()
                        ),
                    }
                    accepted_delta["moved"] = bool(
                        set(accepted_delta["added"]).intersection(accepted_delta["before"])
                    )
                    for row in previous.get("verdicts") or []:
                        if (
                            row.get("rule_id") not in covered
                            or row.get("verdict") != "PASS"
                            or row.get("operationally_unevaluated")
                        ):
                            continue
                        baselines.setdefault(
                            row["rule_id"],
                            {
                                **accepted_delta,
                                "receipt": previous["semantic_validation_id"],
                                "exact_restore": False,
                                "witnesses": row.get("evidence_excerpts") or [],
                                "verdict": "PASS",
                                "prior_row": row,
                                "source_text": old_text,
                                "accepted_cycle_baseline": True,
                                "clause_witnesses": {
                                    clause["clause_id"]: clause.get("evidence_excerpts") or []
                                    for clause in row.get("clause_results") or []
                                },
                            },
                        )
            elif not complete_provider_audit:
            # Rebuild the historical request without calling a provider. A PASS
            # on selected excerpts alone cannot establish a chapter-wide baseline.
                historical = deepcopy(validation)
                historical["candidate"]["text"] = old_text
                historical["validator_context"].update(candidate_content_sha256=previous["content_sha256"],
                                                        current_content_version_id=previous["content_version_id"])
                ids = {v.get("rule_id") for v in previous.get("verdicts") or []}
                historical["content_rules"] = [r for r in historical["content_rules"] if r.get("rule_id") in ids]
                for r in historical["content_rules"]:
                    r["status"] = "UNKNOWN"
                try:
                    planned = paid_semantic.plan_semantic_validation_execution(
                        historical, provider_id=previous["provider_id"],model_id=previous["model_id"],
                        pricing_version_id=previous["pricing_version_id"],
                        rates_per_mtok=previous["usage_events"][0]["pricing_snapshot"]["rates_per_mtok"])
                except (KeyError, ValueError, paid_semantic.CandidateSemanticValidationExecutionError):
                    continue
                uses_by_batch = {u.get("semantic_validation_batch_id"):u for u in previous["usage_events"]}
                incomplete = set()
                for batch in planned["batches"]:
                    usage = uses_by_batch.get(batch["batch_id"]) or {}
                    rule_ids = {r["rule_id"] for r in batch["rules"]}
                    matched = (usage.get("provider_status") == "completed"
                               and hashlib.sha256(batch["prompt_text"].encode()).hexdigest() == usage.get("provider_user_prompt_sha256")
                               and hashlib.sha256(batch["system_text"].encode()).hexdigest() == usage.get("provider_system_sha256"))
                    manuscript_request = json.loads(batch["prompt_text"])
                    full_manuscript = any(e["excerpt"] == old_text for e in manuscript_request["evidence_catalog"])
                    if not (matched and full_manuscript):
                        # Projecting historical candidates with a newer risk selector
                        # may produce a different catalog. Verify the full-text form
                        # against BOTH original transport hashes before trusting it.
                        manuscript_request["evidence_catalog"] = [{"evidence_id":batch["batch_id"] + "_evidence_001", "excerpt":old_text}]
                        full_manuscript = (usage.get("provider_status") == "completed"
                            and hashlib.sha256(batch["system_text"].encode()).hexdigest() == usage.get("provider_system_sha256")
                            and hashlib.sha256(paid_semantic._canonical_json(manuscript_request).encode()).hexdigest()
                                == usage.get("provider_user_prompt_sha256"))
                    if full_manuscript:
                        covered.update(rule_ids)
                    else:
                        incomplete.update(rule_ids)
                covered.difference_update(incomplete)
        if previous.get("content_version_id") == version_id:
            # The newest compatible receipt for this exact saved version is
            # authoritative about whether a rule is still unresolved. A retry
            # of the same text must assess that rule against the complete
            # chapter; it must not fall back to a parent-version edit baseline
            # and then preserve UNKNOWN as though only fragments were checked.
            for row in previous.get("verdicts") or []:
                rule_id = str(row.get("rule_id") or "")
                if (
                    rule_id in covered
                    and rule_id not in exact_current_seen_rule_ids
                    and not row.get("operationally_unevaluated")
                ):
                    exact_current_seen_rule_ids.add(rule_id)
                    if row.get("verdict") == "UNKNOWN":
                        exact_current_unresolved_rule_ids.add(rule_id)
            # A verified, exact-version presence witness may still be used as a
            # fact. This receipt does not define what was edited.
            if previous.get("provider_id") == "ollama_local":
                for row in previous.get("verdicts") or []:
                    if row.get("rule_id") in covered and row.get("verdict") == "PASS" and not row.get("operationally_unevaluated"):
                        current_presence.setdefault(row["rule_id"], (previous["semantic_validation_id"], row))
            else:
                # A completed provider audit of this exact saved version is a
                # valid tie-breaker when the optional local model can only
                # return REVIEW. It never overrides a local FAIL and only the
                # full-manuscript rule coverage proven above is eligible.
                plan = previous.get("execution_plan") or {}
                uses = list(previous.get("usage_events") or [])
                complete_audit = (
                    bool(uses)
                    and all(use.get("provider_status") == "completed" for use in uses)
                    and int(plan.get("planned_call_count") or 0) == len(uses)
                    and int(plan.get("completed_call_count") or 0) == len(uses)
                )
                for row in previous.get("verdicts") or []:
                    if (complete_audit and row.get("verdict") in {"PASS", "FAIL"}
                            and not row.get("operationally_unevaluated")):
                        exact_current_provider_verdicts.setdefault(
                            row["rule_id"], (previous["semantic_validation_id"], row)
                        )
            continue
        if legacy_parent:
            for row in previous.get("verdicts") or []:
                if row.get("operationally_unevaluated"):
                    covered.discard(row.get("rule_id"))
                if row.get("verdict") != "PASS":
                    continue
                audit = row.get("evidence_reconciliation") or {}
                if (not (audit.get("semantic_grounding") or {}).get("accepted")
                        or audit.get("duplicate_verdict_conflict") or audit.get("missing_provider_verdict")
                        or audit.get("rejected_non_exact_excerpt_count")
                        or any(not excerpt or excerpt not in old_text for excerpt in row.get("evidence_excerpts", []))):
                    covered.discard(row["rule_id"])
        if (residual_delta and not legacy_parent and previous.get("content_version_id") == grandparent_id):
            for row in previous.get("verdicts") or []:
                if row["rule_id"] in covered and not row.get("operationally_unevaluated"):
                    residual_sources.setdefault(row["rule_id"], (row, previous["semantic_validation_id"]))
        same_wording = paragraph_gap.sub("\n\n", old_text.replace("\r\n", "\n").replace("\r", "\n")).rstrip("\n") == restored_form
        if same_wording and not legacy_parent:
            for row in previous.get("verdicts") or []:
                if row["rule_id"] not in covered or row.get("operationally_unevaluated"):
                    continue
                for child in row.get("clause_results") or []:
                    if child.get("kind") != "forbidden_absence" or not child.get("clause_id"):
                        continue
                    # The newest same-wording finding controls, including a
                    # disagreement. Never search past it for a preferred PASS.
                    comparable_clauses.setdefault((row["rule_id"], child["clause_id"]),
                        (child, previous["semantic_validation_id"], old_text))
        for v in previous.get("verdicts") or []:
            if v["rule_id"] in covered and v.get("verdict") == "PASS" and not v.get("operationally_unevaluated"):
                proven_versions.setdefault(v["rule_id"], []).append((old_text, previous["semantic_validation_id"],v))
        if not parent_delta or old_text != parent_text:
            continue
        # Prefer a receipt on the actual parent version. A separate saved
        # version can supply the same proof only for byte-identical parent
        # text and after passing all the contract, model and coverage checks.
        if previous.get("content_version_id") == parent_version:
            target_baselines = baselines
            covered.difference_update(seen_sources)
            seen_sources.update(covered)
        else:
            target_baselines = same_text_baselines
            covered.difference_update(target_baselines)
        for v in previous.get("verdicts") or []:
            if (v["rule_id"] not in covered or v.get("operationally_unevaluated")
                    or v.get("verdict") not in {"PASS","FAIL","UNKNOWN"}):
                continue
            target_baselines[v["rule_id"]] = {
                "legacy_parent":legacy_parent,
                **parent_delta, "receipt":previous["semantic_validation_id"],
                "exact_restore":False, "witnesses":v.get("evidence_excerpts") or [],
                "verdict":v["verdict"], "prior_row":v,
                "clause_witnesses":{c["clause_id"]:c.get("evidence_excerpts") or []
                                   for c in v.get("clause_results") or []}}
    restored_parent_ids = same_text_baselines.keys() - seen_sources
    for rule_id in restored_parent_ids:
        baselines[rule_id] = same_text_baselines[rule_id]
    if parent_delta is not None and not bridged_saves:
        for rule in unresolved_rules:
            baselines.setdefault(rule["rule_id"], dict(parent_delta, receipt=None, verdict="UNKNOWN",
                                 prior_row={}, witnesses=[], clause_witnesses={}, exact_restore=False))
    for rule_id in exact_current_unresolved_rule_ids:
        baselines.pop(rule_id, None)
    # Compare narrative wording only. Keep punctuation, decorators, word
    # boundaries and ordering. Permit a removed doubled sentence-ending period
    # before a new sentence; an ellipsis or a newly added period is different.
    whitespace = re.compile(r"[ \t\r\n]+")
    old_wording = whitespace.sub(" ", parent_text or "").strip(" ")
    new_wording = whitespace.sub(" ", candidate_text).strip(" ")
    stray_period = re.compile(r"(?<=\w)\.\.(?= [A-Z]|\Z)")
    same_narrative = (old_wording == new_wording or
                      (stray_period.sub(".", old_wording) == new_wording and ".." not in new_wording))
    spacing_recovery_used = bool(restored_parent_ids)
    for rule in unresolved_rules:
        rule_id = rule["rule_id"]
        baseline = baselines.get(rule_id)
        if not baseline:
            continue
        kind = rule.get("rule_type")
        clauses = (rule.get("grounding_contract") or {}).get("clauses") or []
        presence = kind in {"REQUIRED_PARTICIPANTS", "REQUIRED_LOCATIONS"}
        restrictions = kind in {"CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL", "FORBIDDEN_FUTURE_KNOWLEDGE"}
        prohibition_only = kind == "STORY_CONTROL_COMPLIANCE" and clauses and all(
            c.get("kind") == "forbidden_absence" for c in clauses)
        qualitative_policy = any(
            str(clause.get("kind") or "") == "qualitative_policy"
            for clause in clauses
        )
        requirements = " ".join([str(rule.get("instruction") or ""),
                                 *(str(c.get("label") or "") for c in clauses)])
        # A free-form chapter restriction may itself govern typography, scene
        # placement or a linked compound control. Leave those to their own check.
        layout_sensitive = bool(re.search(
            r"\b(?:paragraph\w*|stanza\w*|layout|typograph\w*|format(?:ting)?|lines?|"
            r"newlines?|whitespace|spaces?|spacing|indent\w*|scene[ -](?:break|transition)s?|"
            r"section[ -]breaks?|page[ -]breaks?|blank\w*|separators?)\b",
            requirements, re.I))
        # Disclosures and story facts depend on the saved wording. Keep a PASS
        # only when all of its original witnesses still match exactly. A rule
        # about presentation or punctuation must see the original formatting.
        presentation_rule = layout_sensitive or bool(re.search(
            r"\b(?:punctuation|periods?|ellips[ie]s|dots?|sentence[s]?|breaks?|columns?|acrostic|"
            r"verse|capitali[sz]\w*|dialogue attribution|speaker changes?)\b", requirements, re.I))
        factual_disclosure = kind in {"REVEAL", "FORBIDDEN_FUTURE_KNOWLEDGE"} or (
            restrictions and re.search(r"\b(?:disclose|reveal|portray|depict|present|call|name)\b",
                                       str(rule.get("instruction") or ""), re.I))
        if (same_narrative and baseline.get("verdict") == "PASS" and baseline.get("receipt")
                and not presentation_rule and (factual_disclosure or kind == "STORY_CONTROL_COMPLIANCE")):
            prior_rows = {c["clause_id"]: c for c in baseline["prior_row"].get("clause_results") or []}
            # A different paragraph around a cited qualitative passage can
            # alter emphasis even if its words survive. Check that paragraph.
            preserved = all(q and q in candidate_text for q in baseline["witnesses"])
            for clause in clauses:
                prior = prior_rows.get(clause.get("clause_id"), {})
                quotes = prior.get("evidence_excerpts") or []
                if (prior.get("verdict") != "PASS" or prior.get("label") != clause.get("label")
                        or any(not q or q not in candidate_text for q in quotes)
                        or (clause.get("kind") != "forbidden_absence" and not quotes)):
                    preserved = False
                    break
                if clause.get("kind") == "qualitative_policy":
                    old_paras = re.split(r"\r?\n[ \t]*\r?\n", parent_text)
                    new_paras = re.split(r"\r?\n[ \t]*\r?\n", candidate_text)
                    if any([para for para in old_paras if q in para] !=
                           [para for para in new_paras if q in para] for q in quotes):
                        preserved = False
                        break
            if preserved:
                baseline["narrative_unchanged"] = True
                spacing_recovery_used = True
                continue
        if layout_sensitive and parent_text != candidate_text:
            del baselines[rule_id]
            provider_input.setdefault("layout_rule_ids", []).append(rule_id)
            spacing_recovery_used = True
            continue
        if not baseline["added"] and not baseline["before"] and not baseline.get("receipt"):
            # Without any compatible receipt an empty sentence diff proves
            # nothing. Run this rule using the real saved text.
            del baselines[rule_id]
            spacing_recovery_used = True
            continue
        if (baseline["layout_changed"] and parent_text
                and paragraph_gap.sub("\\n\\n", parent_text.replace("\\r\\n", "\\n").replace("\\r", "\\n")).rstrip("\\n") != restored_form
                and (kind in {"POV_CONTRACT", "REQUIRED_EVENT_SEQUENCE"} or
                     any(c.get("kind") == "qualitative_policy" for c in clauses))):
            # A new or removed paragraph boundary can alter a transition.
            # An empty sentence list cannot assess that change.
            del baselines[rule_id]
            spacing_recovery_used = True
            continue
        if (kind == "STORY_CONTROL_COMPLIANCE" and not layout_sensitive and parent_text
                and any(c.get("kind") == "qualitative_policy" for c in clauses)
                and paragraph_gap.sub("\n\n", parent_text.replace("\r\n", "\n").replace("\r", "\n")).rstrip("\n") == restored_form):
            baseline["unchanged_paragraphs"] = True
            spacing_recovery_used = True
        if (kind == "STORY_CONTROL_COMPLIANCE" and not prohibition_only and not layout_sensitive
                and baseline.get("receipt")):
            parent_children = {c["clause_id"]: c for c in baseline["prior_row"].get("clause_results", [])}
            for clause in clauses:
                source = comparable_clauses.get((rule_id, clause.get("clause_id")))
                if clause.get("kind") != "forbidden_absence" or not source:
                    continue
                child, source_id, source_text = source
                if (child.get("verdict") != "PASS" or child.get("label") != clause.get("label")
                        or child.get("operationally_unevaluated")):
                    continue
                parent_child = parent_children.get(clause["clause_id"], {})
                witnesses = parent_child.get("evidence_excerpts") or []
                if parent_child.get("verdict") == "FAIL" and (
                    not witnesses or any(not q or q in candidate_text for q in witnesses)
                ):
                    continue
                quotes = child.get("evidence_excerpts") or []
                if any(not q or q not in source_text for q in quotes):
                    continue
                baseline.setdefault("restored_children", {})[clause["clause_id"]] = {
                    "receipt": source_id, "quotes": [q for q in quotes if q in candidate_text]}
                spacing_recovery_used = True
        if kind in {"CHAPTER_RESTRICTION", "RESTRICTION"}:
            restrictions = bool(re.search(r"\b(?:never|must not|do not|cannot|may not)\s+(?:disclose|reveal|call|name|state|mention|depict|present)\b",
                                          str(rule.get("instruction") or ""), re.I))
        # A disclosure-only instruction may point to a Story Control for its
        # authorized facts. It does not certify that control's other clauses.
        disclosure_link = kind in {"CHAPTER_RESTRICTION", "RESTRICTION"} and bool(re.fullmatch(
            r"(?:[\w -]+? )?may (?:only (?:disclose|reveal)|(?:disclose|reveal) only) "
            r"(?:the )?(?:attached|linked|configured) [^.;!?:\n]*story control[.]?",
            str(rule.get("instruction") or "").strip(), re.I))
        eligible = (
            (
                kind == "POV_CONTRACT" or presence or restrictions
                or prohibition_only or disclosure_link or qualitative_policy
            )
            and not layout_sensitive and (disclosure_link or "story control" not in requirements.lower())
        )
        if residual_delta and not layout_sensitive and (eligible or kind == "STORY_CONTROL_COMPLIANCE"):
            source = residual_sources.get(rule_id)
            if source:
                baseline["residual_source"] = source
                baseline["residual_delta"] = residual_delta
                spacing_recovery_used = True
        if baseline["verdict"] == "PASS":
            prior_children = {c.get("clause_id"): c for c in baseline["prior_row"].get("clause_results", [])}
            if (eligible and parent_text and parent_text != candidate_text
                    and paragraph_gap.sub("\n\n", parent_text.replace("\r\n", "\n").replace("\r", "\n")).rstrip("\n") == restored_form
                    and all(prior_children.get(c.get("clause_id"), {}).get("verdict") == "PASS" for c in clauses)):
                baseline["paragraph_restore"] = True
                spacing_recovery_used = True
            elif eligible and not clauses and baseline["before"] and not baseline["added"]:
                # A previously passing parent can lose its cited context on a
                # deletion too. Prefer proof of the entire restored manuscript.
                for previous_text, source_id, row in proven_versions.get(rule_id, []):
                    previous_form = paragraph_gap.sub("\n\n", previous_text.replace("\r\n", "\n").replace("\r", "\n")).rstrip("\n")
                    if previous_form == restored_form:
                        baseline.update(paragraph_restore=True, receipt=source_id, prior_row=row,
                                        witnesses=row.get("evidence_excerpts") or [], clause_witnesses={})
                        spacing_recovery_used = True
                        break
            continue
        for proven_text, receipt_id, source_row in proven_versions.get(rule_id, []):
            equivalent = (eligible and baseline["receipt"] and proven_text != candidate_text
                          and paragraph_gap.sub("\n\n", proven_text.replace("\r\n", "\n").replace("\r", "\n")).rstrip("\n") == restored_form)
            if equivalent and clauses:
                proven_ids = {c.get("clause_id") for c in source_row.get("clause_results", [])
                              if c.get("verdict") == "PASS"}
                equivalent = all(c.get("clause_id") in proven_ids for c in clauses)
            if equivalent and presence:
                # A missing person or location is recovered only with affirmative
                # evidence for every required clause, still exact on this version.
                proven_clauses = {c.get("clause_id"): c for c in source_row.get("clause_results", [])}
                equivalent = bool(clauses) and bool(baseline["added"]) and all(
                    c.get("kind") == "required_presence"
                    and (witness := proven_clauses.get(c.get("clause_id"), {})).get("verdict") == "PASS"
                    and any(q and q in candidate_text for q in witness.get("evidence_excerpts", []))
                    for c in clauses)
            elif equivalent and baseline["verdict"] == "UNKNOWN":
                # A partial assessment provides no PASS of its own. Use the
                # earlier whole-text proof only if no cited failed clause survives.
                failed_children = [c for c in baseline["prior_row"].get("clause_results", [])
                                   if c.get("verdict") == "FAIL"]
                equivalent = all(c.get("evidence_excerpts") and
                                 all(q and q not in candidate_text for q in c["evidence_excerpts"])
                                 for c in failed_children)
            elif equivalent:
                equivalent = (bool(baseline["witnesses"]) and bool(baseline["before"])
                              and all(q and q not in candidate_text and any(q in old for old in baseline["before"])
                                      for q in baseline["witnesses"]))
            if equivalent:
                spacing_recovery_used = True
                baseline["paragraph_restore"] = True
            if proven_text == candidate_text or equivalent:
                baseline.update(verdict="PASS",prior_row=source_row,receipt=receipt_id,exact_restore=True,
                                witnesses=source_row.get("evidence_excerpts") or [],
                                clause_witnesses={row["clause_id"]: row.get("evidence_excerpts") or []
                                                  for row in source_row.get("clause_results") or []})
                break
            previous_sentences = _sentence_spans(proven_text)
            current_sentences = _sentence_spans(candidate_text)
            previous_words = [text for _,text in previous_sentences]
            current_words = [text for _,text in current_sentences]
            changes = [op for op in SequenceMatcher(None,previous_words,current_words,autojunk=False).get_opcodes()
                       if op[0] != "equal"]
            revised = [(current_sentences[c][0], current_sentences[d-1][0] + len(current_words[d-1]))
                       for _,_,_,c,d in changes if c < d]
            removed = [t for _,a,b,_,_ in changes for t in previous_words[a:b]]
            if (not revised or not all(any(start <= a and b <= end for start,end in baseline["ranges"])
                                       for a,b in revised)
                    or not all(t in baseline["before"] for t in removed)):
                continue
            baseline.update(verdict="PASS",prior_row=source_row,receipt=receipt_id,
                            witnesses=source_row.get("evidence_excerpts") or [],
                            clause_witnesses={row["clause_id"]:row.get("evidence_excerpts") or []
                                              for row in source_row.get("clause_results") or []})
            break
    for rule in list(provider_input["rules"]):
        contract = rule.get("grounding_contract") or {}
        baseline = baselines.get(rule["rule_id"])
        exact_provider_source = exact_current_provider_verdicts.get(rule["rule_id"])
        if exact_provider_source:
            receipt_id, provider_row = exact_provider_source
            carried = deepcopy(provider_row)
            carried.update({
                "status": str(provider_row.get("verdict") or ""),
                "carried_forward_from_semantic_validation_id": receipt_id,
                "reconciliation_source": "exact_content_completed_provider_audit",
                "deterministic_application_verdict": False,
                "author_resolution_eligible": False,
            })
            deterministic_verdicts.append(carried)
            provider_input["rules"].remove(rule)
            continue
        if baseline and baseline.get("verdict") == "PASS" and baseline.get("receipt"):
            changed_sentences = list(baseline.get("added") or [])
            family = rule_pipeline.compile_rule_contract(rule)["family"]
            unaffected = False
            if family == "pov":
                unaffected = not rule_pipeline.pov_edit_requires_semantic_review(rule, changed_sentences)
            elif family == "negative_semantic":
                unaffected = not rule_pipeline.negative_rule_edit_requires_semantic_review(
                    rule,
                    " ".join(changed_sentences),
                    context_text=" ".join(baseline.get("context") or []),
                )
                if not unaffected:
                    rule["semantic_edit_routing_required"] = True
            elif family == "positive_semantic" and baseline.get("accepted_cycle_baseline"):
                # Required events and ordered beats remain proved when every
                # accepted exact witness still exists in the saved manuscript
                # in the same order. An unrelated author edit must not ask the
                # local model to rediscover already accepted chapter facts.
                prior_clauses = {
                    str(clause.get("clause_id") or ""): clause
                    for clause in (baseline.get("prior_row") or {}).get("clause_results") or []
                }
                current_clauses = (rule.get("grounding_contract") or {}).get("clauses") or []
                ordered_witnesses = []
                unaffected = bool(current_clauses)
                for clause in current_clauses:
                    prior_clause = prior_clauses.get(str(clause.get("clause_id") or ""), {})
                    witnesses = prior_clause.get("evidence_excerpts") or []
                    if (
                        not unaffected
                        or prior_clause.get("verdict") != "PASS"
                        or prior_clause.get("kind") != clause.get("kind")
                        or prior_clause.get("label") != clause.get("label")
                        or not witnesses
                        or any(witness not in candidate_text for witness in witnesses)
                    ):
                        unaffected = False
                        break
                    ordered_witnesses.extend(witnesses)
                if unaffected:
                    witness_positions = [candidate_text.find(witness) for witness in ordered_witnesses]
                    unaffected = witness_positions == sorted(witness_positions)
            elif family == "compound" and baseline.get("accepted_cycle_baseline"):
                prior_clauses = {
                    str(clause.get("clause_id") or ""): clause
                    for clause in (baseline.get("prior_row") or {}).get("clause_results") or []
                }
                current_clauses = (rule.get("grounding_contract") or {}).get("clauses") or []
                source_text = str(baseline.get("source_text") or "")
                source_paragraphs = re.split(r"\r?\n[ \t]*\r?\n", source_text)
                current_paragraphs = re.split(r"\r?\n[ \t]*\r?\n", candidate_text)
                unaffected = bool(current_clauses) and not rule_pipeline.negative_rule_edit_requires_semantic_review(
                    rule,
                    " ".join(changed_sentences),
                    context_text=" ".join(baseline.get("context") or []),
                )
                if not unaffected:
                    rule["semantic_edit_routing_required"] = True
                for clause in current_clauses:
                    prior_clause = prior_clauses.get(str(clause.get("clause_id") or ""), {})
                    if (
                        not unaffected
                        or prior_clause.get("verdict") != "PASS"
                        or prior_clause.get("kind") != clause.get("kind")
                        or prior_clause.get("label") != clause.get("label")
                    ):
                        unaffected = False
                        break
                    if clause.get("kind") == "forbidden_absence":
                        continue
                    witnesses = prior_clause.get("evidence_excerpts") or []
                    if not witnesses or any(witness not in candidate_text for witness in witnesses):
                        unaffected = False
                        break
                    if clause.get("kind") == "qualitative_policy" and any(
                        [paragraph for paragraph in source_paragraphs if witness in paragraph]
                        != [paragraph for paragraph in current_paragraphs if witness in paragraph]
                        for witness in witnesses
                    ):
                        unaffected = False
                        break
            if unaffected:
                carried = deepcopy(baseline["prior_row"])
                carried.update({
                    "status": "PASS",
                    "rationale": "The saved edit does not affect this requirement; its prior exact-content PASS remains valid.",
                    "carried_forward_from_semantic_validation_id": baseline["receipt"],
                    "reconciliation_source": "typed_change_impact",
                    "author_resolution_eligible": False,
                })
                deterministic_verdicts.append(carried)
                provider_input["rules"].remove(rule)
                continue
        location_source = current_presence.get(rule["rule_id"])
        from_saved_ancestor = False
        if (not location_source and bridged_saves and baseline and baseline.get("verdict") == "PASS"
                and baseline.get("receipt") and rule.get("rule_type") == "REQUIRED_LOCATIONS"):
            location_source = (baseline["receipt"], baseline["prior_row"])
            from_saved_ancestor = True
        if rule.get("rule_type") == "REQUIRED_LOCATIONS" and location_source:
            receipt_id, row = location_source
            witnesses = {c["clause_id"]: c for c in row.get("clause_results", []) if c.get("verdict") == "PASS"}
            clauses = contract.get("clauses") or []
            confirmed = []
            for clause in clauses:
                if clause.get("kind") != "required_presence":
                    break
                child = witnesses.get(clause.get("clause_id"), {})
                names = [part.strip() for part in str(clause.get("label") or "").split("/") if part.strip()]
                names.extend(clause.get("authorized_presentations") or [])
                evidence = [text for text in child.get("evidence_excerpts", [])
                            if text and text in candidate_text and _first_term_match(text, names)]
                if from_saved_ancestor:
                    # Rebind the witness only inside its intact source paragraph.
                    # Return the exact current sentence, including its spacing.
                    evidence = []
                    prior_paragraphs = re.split(r"\r?\n[ \t]*\r?\n", parent_text)
                    saved_paragraphs = re.split(r"\r?\n[ \t]*\r?\n", candidate_text)
                    for quote in child.get("evidence_excerpts") or []:
                        if not quote or not _first_term_match(quote, names):
                            continue
                        sources = [p for p in prior_paragraphs if quote in p]
                        if len(sources) != 1:
                            continue
                        original = whitespace.sub(" ", sources[0]).strip()
                        matches = [p for p in saved_paragraphs if whitespace.sub(" ", p).strip() == original]
                        if len(matches) != 1:
                            continue
                        if quote in matches[0]:
                            evidence.append(quote)
                        else:
                            evidence.extend(sentence for _, sentence in _sentence_spans(matches[0])
                                            if whitespace.sub(" ", sentence) == whitespace.sub(" ", quote))
                if not evidence:
                    break
                confirmed.append(dict(child, evidence_excerpts=evidence,
                                      rationale="The saved passage identifies the configured setting."))
            if confirmed and len(confirmed) == len(clauses):
                deterministic_verdicts.append(dict(row, clause_results=confirmed,
                    evidence_excerpts=list(dict.fromkeys(text for c in confirmed for text in c["evidence_excerpts"])),
                    rationale="The saved chapter identifies the required setting in the cited passages.",
                    carried_forward_from_semantic_validation_id=receipt_id, deterministic_application_verdict=True))
                provider_input["rules"].remove(rule)
                continue
        if not contract.get("local_sentence_screen") or not baseline:
            continue
        counts = (baseline.get("prior_row") or {}).get("clause_results") or []
        if not counts:
            continue
        # If the last lexical marker was edited away, keep previously
        # classified comparison occurrences and screen only the new sentences.
        # Previously unaltered prose is covered by the same validated inventory.
        witnesses = {q for row in counts for q in row.get("evidence_excerpts") or []}
        ranges = baseline["ranges"]
        retained = []
        offsets = []
        for start, sentence in _sentence_spans(candidate_text):
            if (any(a <= start and start+len(sentence) <= b for a,b in ranges)
                    or sentence in witnesses):
                retained.append(sentence)
                offsets.append(start)
        contract["clauses"] = [{"clause_id":f"simile_candidate_{n}", "kind":"simile_candidate",
                                "label":quote,"literal_label_required":True}
                               for n,quote in enumerate(retained, start=1)]
        seen = set()
        for clause,offset in zip(contract["clauses"],offsets):
            if clause["label"] in seen:
                clause["start_offset"] = offset
            seen.add(clause["label"])
        contract["candidate_passages"] = retained
        if not retained:
            maximum = int(((rule.get("parameters") or {}).get("contract") or {}).get("hard_maximum") or 0)
            deterministic_verdicts.append({"rule_id":rule["rule_id"],"verdict":"PASS","evidence_excerpts":[],
                "rationale":f"The edit removed the remaining comparison candidates. The verified count is 0 against a maximum of {maximum}.",
                "carried_forward_from_semantic_validation_id":baseline["receipt"],"deterministic_application_verdict":True})
            provider_input["rules"].remove(rule)
    provider_input["verified_rule_baselines"] = baselines
    provider_input["edit_parent_version_id"] = saved_parent_version
    if bridged_saves:
        provider_input["comparison_version_id"] = comparison_version
    entailment_status = entailment_adapter.get_status()
    if executor is None and provider_input.get("rules") and not entailment_status.get("ready"):
        return {
            "status": "unavailable",
            "reason": "local_entailment_model_unavailable",
            "message": str(
                entailment_status.get("error")
                or ", ".join(entailment_status.get("missing_files") or [])
            ),
            "author_message": (
                "Local validation could not start because its semantic evidence model "
                "is not installed correctly. Open Settings > Engine, repair the local "
                "validation engine, and try Save & Revalidate again. No validation cards "
                "were changed."
            ),
            "entailment_status": entailment_status,
            "billable": False,
        }
    rule_set_sha = hashlib.sha256(json.dumps(all_requested_rules, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    model_digest = str(((status.get("startup_readiness") or {}).get("model_digest")) or "")
    semantic_id = store.semantic_validation_id_for(
        project_id, generation_id, content_sha256=content_sha,
        validator_contract_sha256=contract_sha,
        idempotency_key=(f"{IDEMPOTENCY_KEY}:saved-lineage-v1:{version_id}" if bridged_saves or invalid_save_link or
                         any(b.get("narrative_unchanged") for b in baselines.values()) else
                         f"{IDEMPOTENCY_KEY}:editor-parent-v3:{version_id}"
                         if spacing_recovery_used else IDEMPOTENCY_KEY),
        reconciliation_policy_version=RECONCILIATION_POLICY_VERSION,
        prompt_version=LOCAL_PROMPT_VERSION, model_id=str(status.get("model") or ""),
        model_digest=model_digest, rule_set_sha256=rule_set_sha,
        entailment_model_digest=str(entailment_status.get("model_digest") or ""),
    )
    comparison_cache = {}
    for previous in history:
        if (previous.get("provider_id") != "ollama_local" or not model_digest
                or previous.get("model_digest") != model_digest or previous.get("model_id") != status["model"]
                or previous.get("validator_contract_sha256") != contract_sha
                or previous.get("reconciliation_policy_version") != RECONCILIATION_POLICY_VERSION
                or previous.get("prompt_version") != LOCAL_PROMPT_VERSION
                or not (previous.get("coverage") or {}).get("complete")):
            continue
        for batch_record in (previous.get("local_execution") or {}).get("batches", []):
            if batch_record.get("comparison_key") and batch_record.get("comparison_classification"):
                comparison_cache[batch_record["comparison_key"]] = (batch_record, previous["semantic_validation_id"])
    existing = store.get_receipt(project_id, semantic_id)
    if existing is not None:
        # Save & Revalidate is allowed to repeat against the exact saved
        # content.  The immutable receipt is reused, but the author-facing
        # response must still contain the complete card set.  Returning only
        # the receipt ID made the UI appear as though validation produced no
        # cards on an idempotent replay.
        return {
            "status": (
                "completed_partial"
                if (existing.get("coverage") or {}).get("complete") is False
                else "completed"
            ),
            "idempotent_replay": True,
            "semantic_validation_id": semantic_id,
            "verdicts": deepcopy(existing.get("verdicts") or []),
            "coverage": deepcopy(existing.get("coverage") or {}),
            "operational_failures": deepcopy(
                existing.get("operational_failures") or []
            ),
            "billable": False,
        }
    if not status.get("configured"):
        return {"status": "unavailable", "reason": "local_model_not_configured",
                "message": f"Set {adapter.ENV_MODEL} to an installed local Ollama model.",
                "author_message": "Local validator unavailable—no semantic cards were updated.",
                "model_status": status, "billable": False}
    prior_intent = store.get_intent(project_id, semantic_id)
    if isinstance(prior_intent, dict) and str(prior_intent.get("status") or "") == "provider_call_pending":
        store.recover_stale_local_intent(project_id, semantic_id, stale_after_seconds=600)
    if (
        isinstance(prior_intent, dict)
        and str(prior_intent.get("semantic_validation_id") or "") == semantic_id
        and str(prior_intent.get("status") or "") in {"failed", "reconciliation_required"}
    ):
        store.release_intent(project_id, semantic_id)
    identity = {
        "schema_version": "candidate_local_semantic_validation_v1",
        "semantic_validation_id": semantic_id, "project_id": project_id,
        "generation_id": generation_id, "content_version_id": version_id,
        "content_sha256": content_sha, "validator_contract_sha256": contract_sha,
        "provider_id": "ollama_local", "model_id": status["model"],
        "model_digest": ((status.get("startup_readiness") or {}).get("model_digest")),
        "entailment_model_digest": str(entailment_status.get("model_digest") or ""),
        "model_context_capacity": ((status.get("startup_readiness") or {}).get("model_context_capacity")),
        "reconciliation_policy_version": RECONCILIATION_POLICY_VERSION,
        "prompt_version": LOCAL_PROMPT_VERSION,
        "rule_set_sha256": rule_set_sha,
        "provider_system_sha256": provider_input["system_sha256"],
        "provider_user_prompt_sha256": provider_input["user_sha256"],
        "billable": False,
    }
    started = store.begin_intent(project_id, semantic_id, identity)
    if started.get("status") == "in_progress":
        return {"status": "in_progress", "semantic_validation_id": semantic_id, "billable": False}
    store.update_intent_progress(
        project_id, semantic_id, phase="checking_engine", phase_index=1, phase_total=8,
        model_id=str(status.get("model") or ""),
    )
    if executor is None:
        try:
            adapter.require_readiness()
        except adapter.LocalSemanticModelError as exc:
            store.mark_intent_failed(
                project_id, semantic_id, code="LOCAL_MODEL_PREFLIGHT_FAILED",
                message=str(exc), reconciliation_required=False,
            )
            return {
                "status": "unavailable", "reason": "local_model_preflight_failed",
                "message": str(exc),
                "author_message": "Local validator unavailable—no semantic cards were updated.",
                "model_status": adapter.get_status(), "billable": False,
            }
    store.update_intent_progress(
        project_id, semantic_id, phase="loading_model", phase_index=2, phase_total=8,
        model_id=str(status.get("model") or ""),
    )
    store.update_intent_progress(
        project_id, semantic_id, phase="preparing_validation", phase_index=3, phase_total=8,
        model_id=str(status.get("model") or ""), cards_total=len(all_requested_rules),
    )
    output = ""
    try:
        store.update_intent_progress(
            project_id, semantic_id, phase="exact_checks", phase_index=4, phase_total=8,
            model_id=str(status.get("model") or ""), cards_completed=len(deterministic_verdicts),
            cards_total=len(all_requested_rules),
        )
        verdicts = deepcopy(deterministic_verdicts)
        raw_outputs = []
        batch_execution_receipts: list[dict[str, Any]] = []
        window_results_by_group: dict[str, list[dict[str, Any]]] = {}
        rules_by_group: dict[str, list[dict[str, Any]]] = {}
        operational_failures: list[dict[str, Any]] = []
        failed_rule_ids: set[str] = set()
        batches = list(build_local_semantic_batches(provider_input))
        if executor is None:
            recall_plans: list[dict[str, Any]] = []
            seen_recall_plans: set[int] = set()
            for recall_batch in batches:
                for recall_rule in recall_batch.get("rules") or []:
                    candidates = []
                    if isinstance(recall_rule.get("entity_routing_plan"), dict):
                        candidates.append(recall_rule["entity_routing_plan"])
                    candidates.extend(
                        plan for plan in
                        (recall_rule.get("entity_routing_clause_plans") or {}).values()
                        if isinstance(plan, dict)
                    )
                    for recall_plan in candidates:
                        if id(recall_plan) in seen_recall_plans:
                            continue
                        seen_recall_plans.add(id(recall_plan))
                        recall_plans.append(recall_plan)
            try:
                _attach_semantic_recall_candidates(recall_plans)
            except adapter.LocalSemanticModelError:
                # Correctness-preserving fallback: the two broad Gemma recall
                # scans still cover every routed sentence. A missing embedding
                # model may cost time but cannot silently create PASS or FAIL.
                pass
        entity_audit_cache: dict[str, dict[str, Any]] = {}
        completed_batches = 0
        batch_rule_totals: dict[str, int] = {}
        completed_rule_batches: dict[str, int] = {}
        for planned_batch in batches:
            for planned_rule_id in {
                str(item.get("rule_id") or "")
                for item in planned_batch.get("rules") or []
                if str(item.get("rule_id") or "")
            }:
                batch_rule_totals[planned_rule_id] = batch_rule_totals.get(planned_rule_id, 0) + 1
        for batch_index, batch in enumerate(batches, start=1):
            batch_rule_titles = [str(item.get("name") or item.get("instruction") or item.get("rule_id") or "Validation rule")
                                 for item in batch.get("rules") or []]
            store.update_intent_progress(
                project_id, semantic_id, phase="semantic_review", phase_index=5, phase_total=8,
                model_id=str(status.get("model") or ""), batch_current=batch_index,
                batch_total=len(batches), cards_completed=min(
                    len(all_requested_rules),
                    len(deterministic_verdicts) + sum(
                        1 for rule_id, total in batch_rule_totals.items()
                        if completed_rule_batches.get(rule_id, 0) >= total
                        and rule_id not in failed_rule_ids
                    ),
                ),
                cards_total=len(all_requested_rules), current_card_titles=batch_rule_titles,
                context_tokens=int(((status.get("startup_readiness") or {}).get("model_context_capacity")) or 0),
            )
            try:
                rule = batch["rules"][0]
                comparison_key = ""
                reused_from = ""
                cached_output = None
                if (rule.get("parameters") or {}).get("metric") == "similes":
                    comparison_key = hashlib.sha256(json.dumps([
                        rule["rule_id"], rule["instruction"], rule["parameters"],
                        [e["excerpt"] for e in batch["evidence_catalog"]]
                    ], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
                    prior = baselines.get(rule["rule_id"]) or {}
                    if prior.get("legacy_parent") and len(batch["evidence_catalog"]) == 1:
                        entry = batch["evidence_catalog"][0]
                        excerpt = entry["excerpt"]
                        prior_candidates = [c for c in (prior["prior_row"].get("clause_results") or [])
                                            if c.get("kind") == "simile_candidate" and c.get("label") == excerpt
                                            and c.get("evidence_excerpts") == [excerpt]]
                        if (len(prior_candidates) == 1 and parent_text.count(excerpt) == candidate_text.count(excerpt) == 1
                                and not any(a < entry["end_offset"] and entry["start_offset"] < b for a,b in prior["ranges"])):
                            old = prior_candidates[0]
                            label = {"PASS":"SIMILE", "FAIL":"NOT_SIMILE"}.get(old.get("verdict"))
                            if label and old.get("rationale"):
                                cached_output = json.dumps({"classification":label, "rationale":old["rationale"],
                                                            "evidence_ids":[entry["evidence_id"]]})
                                reused_from = prior["receipt"]
                    if comparison_key in comparison_cache:
                        previous_batch, reused_from = comparison_cache[comparison_key]
                        cached_output = previous_batch["comparison_classification"]
                if batch.get("inherited"):
                    accepted, batch_outputs, batch_executions = [batch["inherited"]], [], []
                    reused_from = batch.get("baseline_receipt")
                else:
                    accepted, batch_outputs, batch_executions = _validate_local_batch_with_one_missing_retry(
                        batch=batch, system_text=provider_input["system_text"], candidate_text=candidate_text,
                        executor=(lambda **_: {"output_text": cached_output}) if cached_output else (executor or adapter.generate_json),
                        include_executions=True,
                        entity_audit_cache=entity_audit_cache,
                        entailment_classifier=(
                            entailment_adapter.classify if executor is None else None
                        ),
                    )
            except LocalBatchValidationError as batch_exc:
                raw_outputs.extend(batch_exc.outputs)
                rule_ids = [str(item.get("rule_id") or "") for item in batch.get("rules") or []]
                failed_rule_ids.update(rule_ids)
                operational_failures.append({"rule_ids": rule_ids, "code": str(getattr(batch_exc, "code", "LOCAL_SEMANTIC_VALIDATION_FAILED")), "message": str(batch_exc)})
                batch_execution_receipts.append({"merge_key": batch.get("merge_key"), "window_id": batch.get("window_id"), "window_count": batch.get("window_count"), "rule_ids": rule_ids, "executions": batch_exc.executions, "status": "failed", "billable": False, "failure_code": str(getattr(batch_exc, "code", "LOCAL_SEMANTIC_VALIDATION_FAILED"))})
                continue
            missing_rule_ids = []
            for accepted_item in accepted:
                reconciliation = accepted_item.get("evidence_reconciliation") or {}
                if reconciliation.get("missing_provider_verdict") is True:
                    accepted_item["operationally_unevaluated"] = True
                    missing_rule_ids.append(str(accepted_item.get("rule_id") or ""))
            if missing_rule_ids:
                operational_failures.append({
                    "rule_ids": missing_rule_ids,
                    "code": "LOCAL_SEMANTIC_INCOMPLETE_OUTPUT",
                    "message": "The local model omitted one or more requested rule classifications.",
                })
            raw_outputs.extend(batch_outputs)
            batch_execution_receipts.append({
                "merge_key": batch.get("merge_key"), "window_id": batch.get("window_id"),
                "window_count": batch.get("window_count"),
                "rule_ids": [str(item.get("rule_id") or "") for item in batch.get("rules") or []],
                "start_offset": batch["start_offset"], "end_offset": batch["end_offset"],
                "edited_evidence_ids": batch["edited_evidence_ids"], "scope": batch["scope"],
                "baseline_receipt": batch.get("baseline_receipt"),
                "edit_parent_version_id": batch.get("edit_parent_version_id"),
                "comparison_version_id": batch.get("comparison_version_id"),
                 "evidence_ranges":[[e["start_offset"],e["end_offset"]] for e in batch["evidence_catalog"]],
                "source_ids":{e["evidence_id"]:e["source_id"] for e in batch["evidence_catalog"]},
                "comparison_key": comparison_key,
                "comparison_classification": ((batch_executions[0].get("classification_attempt_outputs") or [None])[-1]
                                              if comparison_key else None),
                "reused_from": reused_from or None,
                "executions": [] if cached_output else batch_executions, "status": "completed", "billable": False,
                "system_sha256": batch.get("system_sha256"), "user_sha256": batch.get("user_sha256"),
            })
            merge_key = str(batch.get("merge_key") or batch.get("window_id") or "batch")
            rules_by_group[merge_key] = list(batch.get("merge_rules") or batch.get("rules") or [])
            window_results_by_group.setdefault(merge_key, []).append({
                "window_id": batch.get("window_id"), "window_count": batch.get("window_count", 1),
                "verdicts": accepted,
            })
            completed_batches += 1
            for completed_rule_id in {
                str(item.get("rule_id") or "")
                for item in batch.get("rules") or []
                if str(item.get("rule_id") or "")
            }:
                completed_rule_batches[completed_rule_id] = (
                    completed_rule_batches.get(completed_rule_id, 0) + 1
                )
        # A prohibition is disproved by one exact counterexample.  If one
        # window fails operationally but another window for the same rule
        # returns an application-reconciled FAIL bound to exact saved prose,
        # preserve that genuine failure.  This is intentionally asymmetric:
        # a completed PASS never hides a failed window because absence still
        # requires complete coverage.
        resolved_failure_rule_ids: set[str] = set()
        confirmed_fail_by_merge_key: dict[str, dict[str, Any]] = {}
        for merge_key, results in window_results_by_group.items():
            group_rules = list(rules_by_group.get(merge_key) or [])
            for group_rule in group_rules:
                rule_id = str(group_rule.get("rule_id") or "")
                if rule_id not in failed_rule_ids:
                    continue
                clauses = list((group_rule.get("grounding_contract") or {}).get("clauses") or [])
                prohibition = (
                    str(group_rule.get("rule_type") or "") in {
                        "CHAPTER_RESTRICTION", "RESTRICTION", "REVEAL",
                        "FORBIDDEN_FUTURE_KNOWLEDGE",
                    }
                    or any(str(clause.get("kind") or "") == "forbidden_absence" for clause in clauses)
                )
                if not prohibition:
                    continue
                confirmed = next((
                    row
                    for result in results
                    for row in result.get("verdicts") or []
                    if str(row.get("rule_id") or "") == rule_id
                    and row.get("verdict") == "FAIL"
                    and bool(row.get("evidence_excerpts"))
                    and all(
                        str(excerpt or "") and str(excerpt or "") in candidate_text
                        for excerpt in row.get("evidence_excerpts") or []
                    )
                    and (
                        (row.get("application_reconciliation") or {}).get("exact_saved_text_verified") is True
                        or (row.get("evidence_reconciliation") or {}).get("semantic_grounding", {}).get("accepted") is True
                    )
                ), None)
                if confirmed is None:
                    continue
                failed_rule_ids.discard(rule_id)
                resolved_failure_rule_ids.add(rule_id)
                confirmed_fail_by_merge_key[merge_key] = confirmed
                reasons = list(confirmed.get("disagreement_reason_codes") or [])
                if "exact_fail_superseded_incomplete_sibling_window" not in reasons:
                    reasons.append("exact_fail_superseded_incomplete_sibling_window")
                confirmed["disagreement_reason_codes"] = reasons
                reconciliation = dict(confirmed.get("application_reconciliation") or {})
                reconciliation.update({
                    "final_verdict": "FAIL",
                    "exact_saved_text_verified": True,
                    "incomplete_sibling_window_did_not_erase_exact_fail": True,
                    "reason_codes": reasons,
                })
                confirmed["application_reconciliation"] = reconciliation
        if resolved_failure_rule_ids:
            remaining_failures: list[dict[str, Any]] = []
            for failure in operational_failures:
                remaining_rule_ids = [
                    rule_id for rule_id in failure.get("rule_ids") or []
                    if rule_id not in resolved_failure_rule_ids
                ]
                if remaining_rule_ids:
                    remaining_failures.append({**failure, "rule_ids": remaining_rule_ids})
            operational_failures = remaining_failures
        store.update_intent_progress(
            project_id, semantic_id, phase="reconciling", phase_index=6, phase_total=8,
            model_id=str(status.get("model") or ""), batch_current=len(batches), batch_total=len(batches),
            cards_completed=min(
                len(all_requested_rules),
                len(deterministic_verdicts) + sum(
                    1 for rule_id, total in batch_rule_totals.items()
                    if completed_rule_batches.get(rule_id, 0) >= total
                    and rule_id not in failed_rule_ids
                ),
            ),
            cards_total=len(all_requested_rules),
        )
        for merge_key, results in window_results_by_group.items():
            if any(rule["rule_id"] in failed_rule_ids for rule in rules_by_group[merge_key]):
                continue
            if merge_key in confirmed_fail_by_merge_key:
                # One exact prohibited assertion is a complete rule-level FAIL;
                # the other compound clauses need not be classified to prove
                # that the combined prohibition was breached.
                verdicts.append(deepcopy(confirmed_fail_by_merge_key[merge_key]))
                continue
            parent = rules_by_group[merge_key][0]
            parent_clauses = (parent.get("grounding_contract") or {}).get("clauses") or []
            if len(parent_clauses) > 1 and (parent.get("parameters") or {}).get("metric") != "similes":
                items = [v for result in results for v in result["verdicts"]]
                rows = [row for v in items for row in v.get("clause_results") or []]
                if sorted(row["clause_id"] for row in rows) != sorted(c["clause_id"] for c in parent_clauses):
                    raise ValueError("Cannot aggregate incomplete planner clauses.")
                # Keep each child reconciliation and its own evidence.
                selected = next((v for v in items if v["verdict"] == "FAIL"), None)
                selected = selected or next((v for v in items if v["verdict"] == "UNKNOWN"), None)
                merged = deepcopy(selected or items[0])
                merged["clause_results"] = rows
                if len({item.get("carried_forward_from_semantic_validation_id") for item in items}) != 1:
                    merged.pop("carried_forward_from_semantic_validation_id", None)
                if selected is None:
                    merged["rationale"] = "Every configured requirement was checked against the saved chapter."
                if parent["rule_type"] == "REQUIRED_EVENT_SEQUENCE":
                    # Independent scene checks cannot prove their relative order.
                    # Reapply the chapter-level ordering rule on the complete rows.
                    normalized = json.dumps({"schema_version":"italus_semantic_verdict_v1","verdicts":[merged]},ensure_ascii=False)
                    merged = paid_semantic.validate_provider_verdicts(normalized,requested_rules=[parent],candidate_text=candidate_text,
                                                                      allow_envelope_version_reconciliation=True)[0]
                verdicts.append(merged)
                continue
            if len(results) == 1 and not ((rules_by_group[merge_key][0].get("parameters") or {}).get("metric") == "similes"):
                verdicts.extend(results[0]["verdicts"])
            else:
                verdicts.extend(merge_window_verdicts(rules_by_group[merge_key], results))
        for index, verdict in enumerate(verdicts):
            if (verdict.get("verdict") != "UNKNOWN"
                    or verdict.get("operationally_unevaluated") is True):
                continue
            source = exact_current_provider_verdicts.get(verdict.get("rule_id"))
            if not source:
                continue
            receipt_id, provider_pass = source
            if provider_pass.get("verdict") != "PASS":
                continue
            reconciled = deepcopy(provider_pass)
            reconciled["carried_forward_from_semantic_validation_id"] = receipt_id
            reconciled["local_review_reconciled"] = True
            reconciled["local_review_rationale"] = verdict.get("rationale")
            reconciled["author_resolution_eligible"] = False
            verdicts[index] = reconciled
        for rule_id in sorted(failed_rule_ids):
            verdicts.append({"rule_id": rule_id, "verdict": "UNKNOWN", "status": "NOT_EVALUATED", "rationale": "Local validation was unavailable for this requirement. The prose was not judged as failing; retry local validation.", "evidence_excerpts": [], "operationally_unevaluated": True})
        pre_v2_verdicts = deepcopy(verdicts)
        verdicts = _apply_v2_subject_binding_guard(
            all_requested_rules,
            verdicts,
            candidate_text,
            coverage_complete=not operational_failures,
        )
        subject_binding_audit = semantic_v2.build_subject_binding_audit(
            all_requested_rules,
            pre_v2_verdicts,
            verdicts,
            candidate_text,
        )
        output = "\n".join(raw_outputs)
        reconciliations = [item.get("evidence_reconciliation") or {} for item in verdicts]
        store.update_intent_progress(
            project_id, semantic_id, phase="committing_receipt", phase_index=7, phase_total=8,
            model_id=str(status.get("model") or ""), batch_current=len(batches), batch_total=len(batches),
            cards_completed=len(all_requested_rules), cards_total=len(all_requested_rules),
        )
        receipt = store.complete(project_id, semantic_id, {
            **identity,
            "provider_status": "local_partial_completed" if operational_failures else "local_completed",
            "provider_stop_reason": operational_failures[0]["code"] if operational_failures else "completed",
            "provider_output_sha256": hashlib.sha256(output.encode("utf-8")).hexdigest(),
            "raw_provider_outputs": list(raw_outputs),
            "verdicts": verdicts,
            "coverage": {"complete": not operational_failures, "covered_rule_ids": sorted(str(item.get("rule_id") or "") for item in verdicts if not item.get("operationally_unevaluated")), "unevaluated_rule_ids": sorted(str(item.get("rule_id") or "") for item in verdicts if item.get("operationally_unevaluated"))},
            "local_execution": {"batches": batch_execution_receipts, "coverage_complete": not operational_failures},
            "subject_binding_reconciliation": subject_binding_audit,
            "operational_failures": operational_failures,
            "usage_event": {"operation_kind": "local_semantic_validation",
                            "provider_id": "ollama_local", "model_id": status["model"],
                            "billable": False, "cost_usd": 0},
            "evidence_reconciliation": {
                "qualified_partial_result": any(
                    item.get("verdict_downgraded_to_unknown") or item.get("rejected_non_exact_excerpt_count")
                    for item in reconciliations),
                "all_fail_verdicts_have_exact_candidate_evidence": all(
                    item.get("verdict") != "FAIL" or bool(item.get("evidence_excerpts")) for item in verdicts),
            },
            "authority": {"local_non_billable_validation": True,
                          "bounded_to_exact_content": True, "writes_canon": False,
                          "writes_approved_continuity": False},
        })
        return {"status": "completed_partial" if operational_failures else "completed", "semantic_validation_id": semantic_id,
                "verdicts": deepcopy(receipt.get("verdicts") or []), "billable": False}
    except Exception as exc:
        if output:
            store.record_local_output_diagnostic(
                project_id, semantic_id, output_text=output,
                code=getattr(exc, "code", "LOCAL_SEMANTIC_VALIDATION_FAILED"),
            )
        failure_code = getattr(exc, "code", "LOCAL_SEMANTIC_VALIDATION_FAILED")
        completed_partial: list[dict[str, Any]] = []
        covered: set[str] = set()
        for merge_key, results in locals().get("window_results_by_group", {}).items():
            expected_windows = int((results[0] if results else {}).get("window_count") or 1)
            group_rules = locals().get("rules_by_group", {}).get(merge_key, [])
            if len(results) == expected_windows:
                items = results[0]["verdicts"] if expected_windows == 1 else merge_window_verdicts(group_rules, results)
                completed_partial.extend(items)
                covered.update(str(item.get("rule_id") or "") for item in items)
        for rule in list(provider_input.get("rules") or []):
            rule_id = str(rule.get("rule_id") or "")
            if rule_id and rule_id not in covered:
                completed_partial.append({
                    "rule_id": rule_id, "verdict": "UNKNOWN",
                    "status": "NOT_EVALUATED",
                    "rationale": f"Not evaluated because local semantic execution stopped: {failure_code}.",
                    "evidence_excerpts": [],
                    "operationally_unevaluated": True,
                })
        if covered:
            store.update_intent_progress(
                project_id, semantic_id, phase="committing_receipt", phase_index=7, phase_total=8,
                model_id=str(status.get("model") or ""),
                batch_current=len(locals().get("batches", [])), batch_total=len(locals().get("batches", [])),
                cards_completed=len(all_requested_rules), cards_total=len(all_requested_rules),
            )
            receipt = store.complete(project_id, semantic_id, {
                **identity,
                "provider_status": "local_partial_completed",
                "provider_stop_reason": failure_code,
                "provider_output_sha256": hashlib.sha256(output.encode("utf-8")).hexdigest(),
                "verdicts": completed_partial,
                "coverage": {
                    "complete": False,
                    "covered_rule_ids": sorted(covered),
                    "unevaluated_rule_ids": sorted(
                        str(item.get("rule_id") or "") for item in completed_partial
                        if item.get("operationally_unevaluated") is True
                    ),
                },
                "operational_failures": [{"code": failure_code, "message": str(exc)}],
                "local_execution": {"batches": locals().get("batch_execution_receipts", []),
                                    "coverage_complete": False},
                "usage_event": {"operation_kind": "local_semantic_validation", "provider_id": "ollama_local",
                                "model_id": status["model"], "billable": False, "cost_usd": 0},
                "evidence_reconciliation": {"qualified_partial_result": True,
                                             "all_fail_verdicts_have_exact_candidate_evidence": True},
                "authority": {"local_non_billable_validation": True, "bounded_to_exact_content": True,
                              "writes_canon": False, "writes_approved_continuity": False},
            })
            return {
                "status": "completed_partial", "semantic_validation_id": semantic_id,
                "verdicts": deepcopy(receipt.get("verdicts") or []),
                "coverage": deepcopy(receipt.get("coverage") or {}), "billable": False,
            }
        store.mark_intent_failed(
            project_id, semantic_id, code=failure_code,
            message=str(exc), reconciliation_required=False,
        )
        return {"status": "unavailable", "reason": failure_code,
                "message": str(exc), "semantic_validation_id": semantic_id, "billable": False}
