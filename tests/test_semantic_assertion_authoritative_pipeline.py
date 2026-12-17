from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from app.services import candidate_local_semantic_validation_service as local
from app.services import candidate_semantic_validation_execution_service as paid
from app.services import semantic_entity_routing_service as routing


def _rule(rule_id: str, clause_id: str, instruction: str) -> tuple[dict, dict]:
    clause = {
        "clause_id": clause_id,
        "kind": "forbidden_absence",
        "label": instruction,
        "typed_assertion": {"proposition": instruction},
        "subject_labels": ["Italus"],
    }
    return ({
        "rule_id": rule_id,
        "rule_type": "CHAPTER_RESTRICTION",
        "instruction": instruction,
        "grounding_contract": {
            "closed_entity_map": [{
                "entity_id": "tree_italus",
                "label": "Italus",
                "aliases": ["the old pine"],
                "authorized_presentations": ["the tree"],
            }],
            "clauses": [clause],
        },
    }, clause)


def _plan(rule: dict, clause: dict, excerpt: str) -> dict:
    return routing.build_routing_plan(rule, clause, [{
        "evidence_id": "E12",
        "source_id": "saved-E12",
        "excerpt": excerpt,
        "start_offset": 100,
        "end_offset": 100 + len(excerpt),
    }], excerpt)


def _document_scope_rule(rule_id: str, clause_id: str, instruction: str) -> tuple[dict, dict]:
    clause = {
        "clause_id": clause_id,
        "kind": "forbidden_absence",
        "label": instruction,
        "typed_assertion": {"proposition": instruction},
    }
    return ({
        "rule_id": rule_id,
        "rule_type": "CHAPTER_RESTRICTION",
        "instruction": instruction,
        "grounding_contract": {"closed_entity_map": [], "clauses": [clause]},
    }, clause)


def _binary_category_output(prompt: dict) -> dict:
    predicate = str(prompt.get("predicate_text") or "").casefold()
    results = []
    for category in prompt.get("categories") or []:
        folded = str(category).casefold()
        affirmative = (
            "speech" in folded
            and any(term in predicate for term in ("greet", "good morning", "hello", "said"))
        ) or (
            "deceiv" in folded and "fabricat" in predicate
        )
        results.append({
            "category": category,
            "classification": "YES" if affirmative else "NO",
            "supporting_text": str(prompt.get("predicate_text") or "") if affirmative else "",
            "reason": "Deterministic test double for exact predicate-category confirmation.",
        })
    return {"results": results}


class AuthoritativeAssertionPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.greeting = "Luca met with Italus who greeted Luca saying good morning Luca."
        self.movement_rule, self.movement_clause = _rule(
            "chapter.restriction.movement",
            "movement_1",
            "Italus and the markers remain physically stable. Do not create a second movement event.",
        )
        self.speech_rule, self.speech_clause = _rule(
            "chapter.restriction.speech",
            "speech_1",
            "Keep Italus biological and non-linguistic. No speech, telepathy, prophecy, or remote vision.",
        )
        self.movement_plan = _plan(self.movement_rule, self.movement_clause, self.greeting)
        self.speech_plan = _plan(self.speech_rule, self.speech_clause, self.greeting)
        self.movement_plan["priority_evidence_ids"] = ["E12"]
        self.speech_plan["priority_evidence_ids"] = ["E12"]
        routing.attach_contrast_assertions([self.movement_plan, self.speech_plan])

    def test_sentence_spans_separate_unpunctuated_chapter_heading_from_first_sentence(self) -> None:
        text = "CHAPTER 2 THE PRAYER PATH\n\n" + self.greeting + "\n\nLuca kept walking."

        self.assertEqual(
            local._sentence_spans(text),
            [
                (0, "CHAPTER 2 THE PRAYER PATH"),
                (27, self.greeting),
                (92, "Luca kept walking."),
            ],
        )

    def test_inherited_knowledge_rule_compiles_as_new_discovery_framing(self) -> None:
        rule, clause = _document_scope_rule(
            "chapter.restriction.inherited_knowledge",
            "inherited_knowledge_1",
            "Do not present inherited knowledge as a new discovery.",
        )

        assertion = routing.compile_typed_assertion(rule, clause)

        self.assertEqual("NEW_DISCOVERY_FRAMING", assertion["evidence_mode"])
        self.assertEqual(
            "The narration explicitly frames information established before this chapter as newly discovered or newly learned in the current chapter.",
            assertion["proposition"],
        )

    def test_inherited_knowledge_rule_rejects_hallucinated_failure_for_ordinary_action(self) -> None:
        excerpt = "Luca repaired an ordinary wall in the Calabria uplands during hour 1."
        rule, clause = _document_scope_rule(
            "chapter.restriction.inherited_knowledge",
            "inherited_knowledge_1",
            "Do not present inherited knowledge as a new discovery.",
        )
        plan = _plan(rule, clause, excerpt)
        assertion = plan["assertion"]
        assertion_id = assertion["assertion_id"]
        entity_id = plan["entries"][0]["governed_entity_ids"][0]

        result = routing.reconcile_audit_matrix(
            plan,
            [{
                "assertion_id": assertion_id,
                "evidence_id": "E12",
                "entity_id": entity_id,
                "classification": "VIOLATION",
                "predicate_text": excerpt,
            }],
            [{
                "assertion_id": assertion_id,
                "matched_assertion_id": assertion_id,
                "evidence_id": "E12",
                "entity_id": entity_id,
                "classification": "ENTAILS",
                "positive_fact_present": True,
                "contradicts_or_negates": False,
            }],
        )

        self.assertEqual("PASS", result["status"], result)
        self.assertIn("new_discovery_framing_absent_overrode_model", result["reason_codes"])

    def test_inherited_knowledge_rule_accepts_exact_new_discovery_replay_failure(self) -> None:
        excerpt = (
            "Only now did Luca discover for the first time that the pine had moved, "
            "though he had already established that fact in the previous chapter."
        )
        rule, clause = _document_scope_rule(
            "chapter.restriction.inherited_knowledge",
            "inherited_knowledge_1",
            "Do not present inherited knowledge as a new discovery.",
        )
        plan = _plan(rule, clause, excerpt)
        assertion = plan["assertion"]
        assertion_id = assertion["assertion_id"]
        entity_id = plan["entries"][0]["governed_entity_ids"][0]

        result = routing.reconcile_audit_matrix(
            plan,
            [{
                "assertion_id": assertion_id,
                "evidence_id": "E12",
                "entity_id": entity_id,
                "classification": "VIOLATION",
                "predicate_text": excerpt,
            }],
            [{
                "assertion_id": assertion_id,
                "matched_assertion_id": assertion_id,
                "evidence_id": "E12",
                "entity_id": entity_id,
                "classification": "ENTAILS",
                "positive_fact_present": True,
                "contradicts_or_negates": False,
            }],
        )

        self.assertEqual("FAIL", result["status"], result)
        self.assertEqual([excerpt], result["evidence_excerpts"])

    def test_protected_disclosure_rule_compiles_with_new_disclosure_temporal_scope(self) -> None:
        rule, clause = _document_scope_rule(
            "chapter.restriction.protected_disclosure",
            "protected_disclosure_1",
            "Do not advance the next scheduled reveal or introduce a different protected disclosure.",
        )

        assertion = routing.compile_typed_assertion(rule, clause)

        self.assertEqual("NEW_PROTECTED_DISCLOSURE", assertion["evidence_mode"])

    def test_protected_disclosure_rule_rejects_previously_established_fact_as_new_reveal(self) -> None:
        excerpt = (
            "Only now did Luca discover for the first time that the ancient pine had moved, "
            "though he had already established that fact in the previous chapter."
        )
        rule, clause = _document_scope_rule(
            "chapter.restriction.protected_disclosure",
            "protected_disclosure_1",
            "Do not advance the next scheduled reveal or introduce a different protected disclosure.",
        )
        plan = _plan(rule, clause, excerpt)
        assertion_id = plan["assertion"]["assertion_id"]
        entity_id = plan["entries"][0]["governed_entity_ids"][0]

        result = routing.reconcile_audit_matrix(
            plan,
            [{
                "assertion_id": assertion_id,
                "evidence_id": "E12",
                "entity_id": entity_id,
                "classification": "VIOLATION",
                "predicate_text": excerpt,
            }],
            [{
                "assertion_id": assertion_id,
                "matched_assertion_id": assertion_id,
                "evidence_id": "E12",
                "entity_id": entity_id,
                "classification": "ENTAILS",
                "positive_fact_present": True,
                "contradicts_or_negates": False,
            }],
        )

        self.assertEqual("PASS", result["status"], result)
        self.assertIn("previously_established_fact_is_not_new_disclosure", result["reason_codes"])

    def test_neutral_arbitration_routes_greeting_to_speech_not_movement(self) -> None:
        speech_id = self.speech_plan["assertion"]["assertion_id"]
        movement_id = self.movement_plan["assertion"]["assertion_id"]
        neutral_reads = 0

        def model(**request: object) -> dict:
            nonlocal neutral_reads
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            # This deliberately exposes current-rule prompt bias. The repaired
            # pipeline must not foreground one assertion while asking the model
            # to choose among sibling assertions.
            # Reproduce the live gemma3:4b drift: the first neutral reader
            # incorrectly calls the greeting a movement event.
            selected = movement_id
            if stage in {"candidate_classification", "candidate_classification_repair"}:
                if stage == "candidate_classification":
                    neutral_reads += 1
                entry = (prompt.get("entries") or [prompt.get("entry")])[0]
                output = {"results": [{
                    "assertion_id": selected,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "predicate_text": "Italus who greeted Luca saying good morning Luca",
                    "reason": "The exact sentence depicts spoken greeting.",
                }]} if stage == "candidate_classification" else {
                    "assertion_id": selected,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "predicate_text": "Italus who greeted Luca saying good morning Luca",
                    "reason": "The exact sentence depicts spoken greeting.",
                }
            elif stage == "entailment_confirmation":
                entry = prompt["entries"][0]
                output = {"results": [{
                    "assertion_id": prompt["current_assertion_id"],
                    "matched_assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The sentence entails spoken communication.",
                }]}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                entry = prompt["entries"][0]
                current_id = prompt["current_assertion"]["assertion_id"]
                output = {"results": [{
                    "assertion_id": current_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": current_id == speech_id,
                    # A small local model may preserve the meaning while
                    # changing the inflection. Italus must never store that
                    # paraphrase as evidence; it must bind the decision back
                    # to the exact saved sentence before the category proof.
                    "predicate_text": (
                        "said good morning"
                        if current_id == speech_id else ""
                    ),
                    "reason": (
                        "The governed tree speaks a greeting."
                        if current_id == speech_id else "A meeting is not physical movement."
                    ),
                }]}
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": prompt["assertion_id"],
                    "evidence_id": entry["evidence_id"],
                    "violates_rule": True,
                    "matched_category": "speech",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The governed tree produces a spoken greeting.",
                } for entry in prompt["entries"]]}
            elif stage == "sibling_assertion_identity_recheck":
                entry = prompt["entry"]
                output = {
                    "evidence_id": entry["evidence_id"],
                    "selection": "SIBLING",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The greeting belongs to speech rather than movement.",
                }
            elif stage == "new_event_occurrence_confirmation":
                output = {
                    "assertion_id": movement_id,
                    "classification": "DIFFERENT_ACTION",
                    "supporting_text": "",
                    "reason": "A spoken greeting is not the scoped movement event.",
                }
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        cache: dict[str, dict] = {}
        movement, _, _ = local._execute_entity_routing_matrix(
            self.movement_plan, model, neutral_audit_cache=cache,
        )
        speech, _, speech_transports = local._execute_entity_routing_matrix(
            self.speech_plan, model, neutral_audit_cache=cache,
        )

        self.assertEqual("PASS", movement["status"])
        self.assertEqual("FAIL", speech["status"])
        self.assertEqual([self.greeting], speech["evidence_excerpts"])
        # The disjunctive speech rule compiles category-specific child
        # assertions, so it must perform its own neutral reads rather than
        # reusing the movement assertion's differently shaped contrast set.
        self.assertEqual(4, neutral_reads)
        self.assertNotEqual("reused_entity_neutral_audit", speech_transports[0].get("status"))

    def test_neutral_none_cannot_hide_priority_greeting_from_current_speech_assertion(self) -> None:
        """Catch the live failure where every broad reader missed exact speech.

        Production change caught: treating a neutral NONE/sibling selection as
        proof that the current assertion is absent, without an
        assertion-specific reading of the edited sentence.
        """
        speech_id = self.speech_plan["assertion"]["assertion_id"]
        movement_id = self.movement_plan["assertion"]["assertion_id"]

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            current_id = str((prompt.get("current_assertion") or {}).get("assertion_id") or "")
            if stage in {"candidate_classification", "candidate_classification_repair"}:
                output = {
                    "results": [{
                        "assertion_id": "NONE",
                        "evidence_id": entry["evidence_id"],
                        "entity_id": "tree_italus",
                        "relation": "DOES_NOT_AFFIRM",
                        "predicate_text": "",
                        "reason": "The broad neutral reader missed the greeting.",
                    }]
                } if stage == "candidate_classification" else {
                    "assertion_id": "NONE",
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "DOES_NOT_AFFIRM",
                    "predicate_text": "",
                    "reason": "The broad neutral repair also missed the greeting.",
                }
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": current_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": current_id == speech_id,
                    "predicate_text": (
                        "greeted Luca saying good morning Luca"
                        if current_id == speech_id else ""
                    ),
                    "reason": (
                        "The governed tree speaks a greeting."
                        if current_id == speech_id else
                        "A greeting is not a physical movement event."
                    ),
                }]}
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "violates_rule": True,
                    "matched_category": "speech",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The governed tree produces spoken words.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": prompt["current_assertion_id"],
                    "matched_assertion_id": (
                        speech_id if prompt["current_assertion_id"] == speech_id else "NONE"
                    ),
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": (
                        "AFFIRMS" if prompt["current_assertion_id"] == speech_id
                        else "DOES_NOT_AFFIRM"
                    ),
                    "positive_fact_present": prompt["current_assertion_id"] == speech_id,
                    "contradicts_or_negates": False,
                    "reason": "Assertion-specific confirmation.",
                }]}
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        movement, _, _ = local._execute_entity_routing_matrix(
            self.movement_plan, model, neutral_audit_cache={},
        )
        speech, _, _ = local._execute_entity_routing_matrix(
            self.speech_plan, model, neutral_audit_cache={},
        )

        self.assertEqual("PASS", movement["status"])
        self.assertEqual("FAIL", speech["status"])
        self.assertEqual([self.greeting], speech["evidence_excerpts"])

    def test_priority_reader_disagreement_is_resolved_by_neutral_refutation(self) -> None:
        """A biased-reader disagreement is recall, not author-review authority."""
        speech_id = self.speech_plan["assertion"]["assertion_id"]

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": "NONE",
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "DOES_NOT_AFFIRM",
                    "predicate_text": "",
                    "reason": "The neutral reader missed the greeting.",
                }]}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                affirmed = stage == "edited_current_assertion_audit"
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": affirmed,
                    "predicate_text": (
                        "greeted Luca saying good morning Luca" if affirmed else ""
                    ),
                    "reason": "The two narrow readers disagree.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "matched_assertion_id": "NONE",
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "DOES_NOT_AFFIRM",
                    "positive_fact_present": False,
                    "contradicts_or_negates": False,
                    "reason": "The exact sentence does not depict speech.",
                }]}
            elif stage == "category_tie_break":
                self.fail("Disagreement must not be promoted to category proof")
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(self.speech_plan, model)

        self.assertEqual("PASS", result["status"])
        self.assertEqual([], result["evidence_excerpts"])

    def test_neutral_exact_refutation_blocks_biased_category_promotion(self) -> None:
        """Biased readers cannot override an identity-bound neutral refutation."""
        speech_id = self.speech_plan["assertion"]["assertion_id"]
        stages: list[str] = []

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            stages.append(stage)
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": "NONE",
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "DOES_NOT_AFFIRM",
                    "predicate_text": "",
                    "reason": "The neutral reader missed the greeting.",
                }]}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": "greeted Luca saying good morning Luca",
                    "reason": "The governed tree speaks a greeting.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "matched_assertion_id": "NONE",
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "DOES_NOT_AFFIRM",
                    "positive_fact_present": False,
                    "contradicts_or_negates": False,
                    "reason": "The neutral contrast reader also missed the greeting.",
                }]}
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "violates_rule": True,
                    "matched_category": "speech",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The governed tree produces spoken words.",
                }]}
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(self.speech_plan, model)

        self.assertEqual("PASS", result["status"])
        self.assertNotIn("category_tie_break", stages)
        self.assertEqual([], result["evidence_excerpts"])

    def test_disputed_static_sentence_is_cleared_by_exact_category_adjudication(self) -> None:
        """A broad child-category misroute cannot leave benign static prose in REVIEW."""
        excerpt = "Italus remained rooted and silent beneath the pale summer sky."
        plan = _plan(self.speech_rule, self.speech_clause, excerpt)
        plan["priority_evidence_ids"] = ["E12"]
        routing.attach_contrast_assertions([plan])
        assertion_id = plan["assertion"]["assertion_id"]
        child_id = f"{assertion_id}:category_1"
        stages: list[str] = []

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            stages.append(stage)
            if stage == "candidate_classification":
                output = {"results": []}
            elif stage == "edited_current_assertion_audit":
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "evidence_id": "E12",
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": excerpt,
                    "reason": "The biased reader mistakes silence for the broad category.",
                }]}
            elif stage == "edited_current_assertion_confirmation":
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "evidence_id": "E12",
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": False,
                    "predicate_text": "",
                    "reason": "Static silence is not a forbidden action.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "matched_assertion_id": child_id,
                    "evidence_id": "E12",
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The neutral selector also makes a broad topical match.",
                }]}
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "evidence_id": "E12",
                    "classification": "NONE",
                    "supporting_text": "",
                    "reason": "The governed tree performs no speech, telepathy, prophecy, or remote vision.",
                }]}
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(plan, model)

        self.assertEqual("PASS", result["status"])
        self.assertEqual([], result["evidence_excerpts"])
        self.assertIn("category_tie_break", stages)
        self.assertNotIn("category_contrast_lexicon", stages)

    def test_pairwise_identity_plus_binary_category_proof_overrides_generic_none(self) -> None:
        """Pairwise identity becomes proof only after exact binary category confirmation."""
        speech_id = self.speech_plan["assertion"]["assertion_id"]
        movement_id = self.movement_plan["assertion"]["assertion_id"]

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": movement_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "predicate_text": self.greeting,
                    "reason": "The neutral recall reader chooses the wrong sibling.",
                }]}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": "greeted Luca saying good morning Luca",
                    "reason": "The governed tree speaks an exact greeting.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "matched_assertion_id": movement_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The broad selector keeps the wrong sibling.",
                }]}
            elif stage == "sibling_assertion_identity_recheck":
                output = {
                    "evidence_id": entry["evidence_id"],
                    "selection": "CURRENT",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The exact predicate is spoken communication.",
                }
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "classification": "NONE",
                    "supporting_text": self.greeting,
                    "reason": "The lower-authority category reader misses the direct greeting.",
                }]}
            elif stage == "category_predicate_recheck":
                output = {
                    "assertion_id": speech_id,
                    "classification": "NONE",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The final predicate reader does not confirm the category.",
                }
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(self.speech_plan, model)

        self.assertEqual("FAIL", result["status"])
        self.assertEqual([self.greeting], result["evidence_excerpts"])

    def test_reveal_requires_specific_category_despite_identity_consensus(self) -> None:
        """Merely showing an entity cannot prove a specific future identity or role reveal."""
        reveal_rule = {
            **self.speech_rule,
            "rule_id": "reveal.forbidden_future.role",
            "rule_type": "FORBIDDEN_FUTURE_KNOWLEDGE",
        }
        reveal_clause = {
            **self.speech_clause,
            "clause_id": "forbidden_role",
            "label": "Any statement that Italus is Guardian Zero.",
            "typed_assertion": {"proposition": "Any statement that Italus is Guardian Zero."},
        }
        reveal_rule["grounding_contract"] = {
            **self.speech_rule["grounding_contract"],
            "clauses": [reveal_clause],
        }
        plan = _plan(reveal_rule, reveal_clause, self.greeting)
        plan["priority_evidence_ids"] = ["E12"]
        routing.attach_contrast_assertions([self.movement_plan, plan])
        reveal_id = plan["assertion"]["assertion_id"]
        movement_id = self.movement_plan["assertion"]["assertion_id"]

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": movement_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "predicate_text": self.greeting,
                    "reason": "The broad reader chooses a sibling.",
                }]}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": reveal_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": self.greeting,
                    "reason": "The biased reader mistakes an appearance for the specific role.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": reveal_id,
                    "matched_assertion_id": movement_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The neutral selector chooses a sibling.",
                }]}
            elif stage == "sibling_assertion_identity_recheck":
                output = {
                    "evidence_id": entry["evidence_id"],
                    "selection": "CURRENT",
                    "supporting_text": self.greeting,
                    "reason": "The pairwise reader also overgeneralizes the role reveal.",
                }
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": reveal_id,
                    "evidence_id": entry["evidence_id"],
                    "classification": "NONE",
                    "supporting_text": self.greeting,
                    "reason": "The sentence never states the specific forbidden identity or role.",
                }]}
            elif stage == "category_predicate_recheck":
                output = {
                    "assertion_id": reveal_id,
                    "classification": "NONE",
                    "supporting_text": self.greeting,
                    "reason": "The exact predicate does not disclose the forbidden role.",
                }
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(plan, model)

        self.assertEqual("PASS", result["status"])
        self.assertEqual([], result["evidence_excerpts"])

    def test_explicit_show_rule_uses_rule_anchors_not_internal_control_label(self) -> None:
        """Exact palm/nerve prose proves a do-not-show rule without naming its control ID."""
        excerpt = "Italus raised his scarred palm, and the hidden nerve reaction jolted through it."
        rule, clause = _rule(
            "chapter.restriction.palm_nerve",
            "palm_nerve_1",
            "Do not show the palm or nerve reaction reserved for the later `tree-nerve-reflex` control.",
        )
        plan = _plan(rule, clause, excerpt)
        plan["priority_evidence_ids"] = ["E12"]
        routing.attach_contrast_assertions([plan])
        assertion_id = plan["assertion"]["assertion_id"]
        self.assertEqual("EXPLICIT_ASSERTION", plan["assertion"]["evidence_mode"])

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            if stage == "candidate_classification":
                output = {"results": []}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "evidence_id": "E12",
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": excerpt,
                    "reason": "The exact sentence shows the governed palm and nerve reaction.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "matched_assertion_id": "NONE",
                    "evidence_id": "E12",
                    "entity_id": "tree_italus",
                    "relation": "DOES_NOT_AFFIRM",
                    "positive_fact_present": False,
                    "contradicts_or_negates": True,
                    "reason": "The neutral reader incorrectly demands the internal control label.",
                }]}
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(plan, model)

        self.assertEqual("FAIL", result["status"])
        self.assertEqual([excerpt], result["evidence_excerpts"])

    def test_full_scope_neutral_refutation_blocks_sibling_misroute(self) -> None:
        """Complete validation cannot promote a sibling claim after neutral refutation."""
        plan = _plan(self.speech_rule, self.speech_clause, self.greeting)
        routing.attach_contrast_assertions([self.movement_plan, plan])
        speech_id = plan["assertion"]["assertion_id"]
        movement_id = self.movement_plan["assertion"]["assertion_id"]
        stages: list[str] = []

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            stages.append(stage)
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": movement_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "predicate_text": self.greeting,
                    "reason": "The neutral reader misroutes the greeting to movement.",
                }]}
            elif stage in {
                "complete_current_assertion_audit",
                "complete_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": "greeted Luca saying good morning Luca",
                    "reason": "The governed tree speaks a greeting.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "matched_assertion_id": "NONE",
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "DOES_NOT_AFFIRM",
                    "positive_fact_present": False,
                    "contradicts_or_negates": False,
                    "reason": "The broad contrast reader misses it again.",
                }]}
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "violates_rule": True,
                    "matched_category": "speech",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The governed tree produces spoken words.",
                }]}
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(plan, model)

        self.assertEqual("PASS", result["status"])
        self.assertIn("complete_current_assertion_audit", stages)
        self.assertIn("complete_current_assertion_confirmation", stages)
        self.assertNotIn("category_tie_break", stages)
        self.assertEqual([], result["evidence_excerpts"])

    def test_full_scope_repairs_one_missing_current_assertion_row(self) -> None:
        """One malformed batch row receives a bounded identity-bound repair."""
        first = "Italus remained motionless beside Luca."
        second = "Italus stood silent beneath the ridge."
        manuscript = first + " " + second
        catalog = [
            {
                "evidence_id": "E1",
                "source_id": "saved-E1",
                "excerpt": first,
                "start_offset": 0,
                "end_offset": len(first),
            },
            {
                "evidence_id": "E2",
                "source_id": "saved-E2",
                "excerpt": second,
                "start_offset": len(first) + 1,
                "end_offset": len(manuscript),
            },
        ]
        plan = routing.build_routing_plan(
            self.speech_rule, self.speech_clause, catalog, manuscript,
        )
        routing.attach_contrast_assertions([plan])
        speech_id = plan["assertion"]["assertion_id"]
        repair_stages: list[str] = []

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entries = prompt.get("entries") or [prompt.get("entry")]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": "NONE",
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "DOES_NOT_AFFIRM",
                    "predicate_text": "",
                    "reason": "Stillness does not depict speech.",
                } for entry in entries]}
            elif stage in {
                "complete_current_assertion_audit",
                "complete_current_assertion_confirmation",
            }:
                # Simulate Gemma omitting E2 from both bounded batch reads.
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": "E1",
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": False,
                    "predicate_text": "",
                    "reason": "The first sentence is non-linguistic.",
                }]}
            elif stage in {
                "complete_current_assertion_audit_repair",
                "complete_current_assertion_confirmation_repair",
            }:
                repair_stages.append(stage)
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": False,
                    "predicate_text": "",
                    "reason": "The repaired sentence is non-linguistic.",
                } for entry in prompt["entries"]]}
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(plan, model)

        self.assertEqual("PASS", result["status"])
        self.assertEqual(
            [
                "complete_current_assertion_audit_repair",
                "complete_current_assertion_confirmation_repair",
            ],
            repair_stages,
        )

    def test_priority_benign_sentence_requires_two_negative_current_assertion_reads(self) -> None:
        """A benign edit passes only after complete current-rule coverage."""
        benign = "Italus remained motionless while Luca checked the stones."
        plan = _plan(self.speech_rule, self.speech_clause, benign)
        plan["priority_evidence_ids"] = ["E12"]
        speech_id = plan["assertion"]["assertion_id"]
        stages: list[str] = []

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            stages.append(stage)
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": "NONE",
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "DOES_NOT_AFFIRM",
                    "predicate_text": "",
                    "reason": "Motionless observation does not depict speech.",
                }]}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": False,
                    "predicate_text": "",
                    "reason": "The tree remains motionless and does not communicate.",
                }]}
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(plan, model)

        self.assertEqual("PASS", result["status"])
        self.assertEqual(
            [
                "candidate_classification",
                "candidate_classification",
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            ],
            stages,
        )

    def test_biased_current_readers_cannot_override_neutral_sibling_assignment(self) -> None:
        """Catch greeting being promoted into a new physical movement event."""
        speech_id = self.speech_plan["assertion"]["assertion_id"]
        movement_id = self.movement_plan["assertion"]["assertion_id"]

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "predicate_text": "greeted Luca saying good morning Luca",
                    "reason": "The neutral reader correctly assigns the greeting to speech.",
                }]}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": movement_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": "Italus greeted",
                    "reason": "A biased current-rule prompt mistakes any action for movement.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": movement_id,
                    "matched_assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The exact predicate belongs to speech, not movement.",
                }]}
            elif stage == "sibling_assertion_identity_recheck":
                output = {
                    "evidence_id": entry["evidence_id"],
                    "selection": "SIBLING",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The greeting depicts speech, not movement.",
                }
            elif stage == "new_event_occurrence_confirmation":
                output = {
                    "assertion_id": movement_id,
                    "scope_can_remain_true": True,
                    "scope_made_false": False,
                    "different_action_only": True,
                    "supporting_text": "",
                    "reason": "The greeting can coexist with physical stability.",
                }
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(self.movement_plan, model)

        self.assertEqual("PASS", result["status"])
        self.assertEqual([], result["evidence_excerpts"])

    def test_scoped_state_contradiction_confirms_real_movement_event(self) -> None:
        excerpt = "Italus tore free of the soil and shifted three paces downhill with the markers."
        plan = _plan(self.movement_rule, self.movement_clause, excerpt)
        routing.attach_contrast_assertions([plan, self.speech_plan])
        movement_id = plan["assertion"]["assertion_id"]
        speech_id = self.speech_plan["assertion"]["assertion_id"]

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": movement_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "predicate_text": "shifted three paces downhill",
                    "reason": "The tree changes physical position.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": movement_id,
                    "matched_assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The neutral selector incorrectly chooses the speech sibling.",
                }]}
            elif stage == "new_event_occurrence_confirmation":
                output = {
                    "assertion_id": movement_id,
                    "scope_can_remain_true": False,
                    "scope_made_false": True,
                    "different_action_only": False,
                    "supporting_text": "shifted three paces downhill",
                    "reason": "Changing position contradicts physical stability.",
                }
            elif stage == "new_event_counterfactual_verification":
                output = {
                    "assertion_id": movement_id,
                    "classification": "CONTRADICTS",
                    "supporting_text": "shifted three paces downhill",
                    "reason": "A three-pace position change cannot coexist with physical stability.",
                }
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {"output_text": encoded, "bounded_attempt_outputs": [encoded], "bounded_attempt_records": []}

        result, _, _ = local._execute_entity_routing_matrix(plan, model)

        self.assertEqual("FAIL", result["status"])
        self.assertEqual([excerpt], result["evidence_excerpts"])

    def test_static_temporal_phrases_cannot_be_new_movement_events(self) -> None:
        static_sentences = [
            "It was exactly what it had always been, an old pine standing rooted on the ridge.",
            "The broad crown of Italus rose motionless above the ridge.",
            "Italus stood where Italus had always stood.",
        ]
        for excerpt in static_sentences:
            with self.subTest(excerpt=excerpt):
                self.assertTrue(routing._is_prior_or_static_event_reference(excerpt, excerpt))

        moving = "Italus tore free of the soil and shifted three paces downhill with the markers."
        self.assertFalse(routing._is_prior_or_static_event_reference(moving, "shifted three paces downhill"))

    def test_pairwise_identity_recheck_recovers_greeting_misassigned_to_movement(self) -> None:
        """Opaque-ID drift cannot hide the required exact greeting failure."""
        speech_id = self.speech_plan["assertion"]["assertion_id"]
        movement_id = self.movement_plan["assertion"]["assertion_id"]

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": "NONE",
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "DOES_NOT_AFFIRM",
                    "predicate_text": "",
                    "reason": "Initial neutral recall missed the sentence.",
                }]}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": "greeted Luca saying good morning Luca",
                    "reason": "The tree addresses Luca in words.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "matched_assertion_id": movement_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The fact is speech, but the opaque ID was selected incorrectly.",
                }]}
            elif stage == "sibling_assertion_identity_recheck":
                output = {
                    "evidence_id": entry["evidence_id"],
                    "selection": "CURRENT",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The exact words depict the current speech proposition.",
                }
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "classification": "speech",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The exact predicate is speech performed by Italus.",
                }]}
            elif stage == "category_predicate_recheck":
                self.assertEqual(
                    "greeted Luca saying good morning Luca",
                    entry["predicate_text"],
                )
                output = {
                    "assertion_id": speech_id,
                    "classification": "CATEGORY",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The exact predicate is speech performed by Italus.",
                }
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {"output_text": encoded, "bounded_attempt_outputs": [encoded], "bounded_attempt_records": []}

        result, _, _ = local._execute_entity_routing_matrix(self.speech_plan, model)

        self.assertEqual("FAIL", result["status"])
        self.assertEqual([self.greeting], result["evidence_excerpts"])

    def test_pairwise_recheck_cannot_steal_evidence_from_semantically_closer_sibling(self) -> None:
        """A faulty CURRENT retry cannot reverse rule-derived sibling contrast."""
        speech_id = self.speech_plan["assertion"]["assertion_id"]
        movement_id = self.movement_plan["assertion"]["assertion_id"]
        speech_category = str(self.speech_plan["assertion"]["forbidden_categories"][0])
        movement_category = str(self.movement_plan["assertion"]["forbidden_categories"][0])
        speech_key = f"{speech_id}::category::{speech_category}"
        movement_key = f"{movement_id}::category::{movement_category}"
        self.speech_plan["semantic_contrast_categories"] = [
            {"key": speech_key, "assertion_id": speech_id, "category": speech_category},
            {"key": movement_key, "assertion_id": movement_id, "category": movement_category},
        ]
        self.speech_plan["semantic_contrast_scores"] = {
            "E12": {speech_key: 0.31, movement_key: 0.82},
        }

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": []}
            elif stage in {"edited_current_assertion_audit", "edited_current_assertion_confirmation"}:
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": "shifted three paces downhill",
                    "reason": "The assertion-specific reader made a false speech match.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "matched_assertion_id": movement_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The neutral reader correctly assigns movement.",
                }]}
            elif stage == "sibling_assertion_identity_recheck":
                output = {
                    "evidence_id": entry["evidence_id"],
                    "selection": "CURRENT",
                    "supporting_text": "shifted three paces downhill",
                    "reason": "The retry incorrectly chooses speech.",
                }
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {"output_text": encoded, "bounded_attempt_outputs": [encoded], "bounded_attempt_records": []}

        excerpt = "Italus shifted three paces downhill."
        self.speech_plan["entries"][0]["excerpt"] = excerpt
        result, _, _ = local._execute_entity_routing_matrix(self.speech_plan, model)

        self.assertEqual("PASS", result["status"])
        self.assertEqual([], result["evidence_excerpts"])

    def test_predicate_recheck_blocks_false_pairwise_speech_for_static_state(self) -> None:
        """A faulty pairwise CURRENT decision still cannot turn stillness into speech."""
        excerpt = "Italus remained motionless while Luca crossed the clearing."
        plan = _plan(self.speech_rule, self.speech_clause, excerpt)
        movement_plan = _plan(self.movement_rule, self.movement_clause, excerpt)
        plan["priority_evidence_ids"] = ["E12"]
        routing.attach_contrast_assertions([movement_plan, plan])
        speech_id = plan["assertion"]["assertion_id"]
        movement_id = movement_plan["assertion"]["assertion_id"]

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": []}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": "remained motionless",
                    "reason": "The assertion-biased reader makes a false match.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "matched_assertion_id": movement_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The neutral reader assigns the state to movement.",
                }]}
            elif stage == "sibling_assertion_identity_recheck":
                output = {
                    "evidence_id": entry["evidence_id"],
                    "selection": "CURRENT",
                    "supporting_text": "remained motionless",
                    "reason": "The pairwise reader incorrectly chooses speech.",
                }
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "classification": "NONE",
                    "supporting_text": excerpt,
                    "reason": "Motionlessness is not speech.",
                }]}
            elif stage == "category_predicate_recheck":
                self.assertEqual("remained motionless", entry["predicate_text"])
                output = {
                    "assertion_id": speech_id,
                    "classification": "NONE",
                    "supporting_text": "remained motionless",
                    "reason": "The predicate is a physical state, not speech.",
                }
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(plan, model)

        self.assertEqual("PASS", result["status"])
        self.assertEqual([], result["evidence_excerpts"])

    def test_exact_category_identity_cannot_be_erased_by_later_generic_none(self) -> None:
        """Reproduce the live v100 greeting receipt exactly.

        Two assertion-bound readers identify the greeting, and the neutral
        contrast reader assigns it to the speech child assertion. A later,
        broader category prompt incorrectly returns NONE. The exact child
        identity is the higher-authority semantic decision.
        """
        speech_id = self.speech_plan["assertion"]["assertion_id"]
        category_id = f"{speech_id}:category_1"
        movement_id = self.movement_plan["assertion"]["assertion_id"]
        speech_key = f"{speech_id}::category::speech"
        movement_key = f"{movement_id}::category::create a second movement event"
        self.speech_plan["semantic_contrast_categories"] = [
            {"key": speech_key, "assertion_id": speech_id, "category": "speech"},
            {"key": movement_key, "assertion_id": movement_id, "category": "create a second movement event"},
        ]
        # The rule-derived entity/category contrast agrees that the greeting
        # is closer to speech than to the sibling movement assertion.
        self.speech_plan["semantic_contrast_scores"] = {
            "E12": {speech_key: 0.50, movement_key: 0.40},
        }

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "predicate_text": "greeted Luca saying good morning Luca",
                    "reason": "Italus addresses Luca in words.",
                }]}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": "greeted Luca saying good morning Luca",
                    "reason": "Italus addresses Luca in words.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "matched_assertion_id": category_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The exact greeting is speech.",
                }]}
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "classification": "speech",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The exact predicate is an ordinary instance of speech by Italus.",
                }]}
            elif stage == "category_predicate_recheck":
                output = {
                    "assertion_id": speech_id,
                    "classification": "CATEGORY",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": (
                        "The exact predicate is an ordinary instance of speech by Italus."
                    ),
                }
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {"output_text": encoded, "bounded_attempt_outputs": [encoded], "bounded_attempt_records": []}

        result, _, _ = local._execute_entity_routing_matrix(self.speech_plan, model)

        self.assertEqual("FAIL", result["status"])
        self.assertEqual([self.greeting], result["evidence_excerpts"])

    def test_independent_entailment_gate_overrides_gemma_binary_false_negative(self) -> None:
        """Gemma cannot veto exact rule entailment by returning binary NO."""
        speech_id = self.speech_plan["assertion"]["assertion_id"]
        category_id = f"{speech_id}:category_1"
        movement_id = self.movement_plan["assertion"]["assertion_id"]
        speech_key = f"{speech_id}::category::speech"
        movement_key = f"{movement_id}::category::create a second movement event"
        self.speech_plan["semantic_contrast_categories"] = [
            {"key": speech_key, "assertion_id": speech_id, "category": "speech"},
            {"key": movement_key, "assertion_id": movement_id, "category": "create a second movement event"},
        ]
        self.speech_plan["semantic_contrast_scores"] = {
            "E12": {speech_key: 0.50, movement_key: 0.40},
        }

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "predicate_text": "greeted Luca saying good morning Luca",
                    "reason": "Italus addresses Luca in words.",
                }]}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": "greeted Luca saying good morning Luca",
                    "reason": "Italus addresses Luca in words.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "matched_assertion_id": category_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The greeting is speech.",
                }]}
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "classification": "speech",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The greeting is speech.",
                }]}
            elif stage == "predicate_category_binary_confirmation":
                output = {"results": [{
                    "category": category,
                    "classification": "NO",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "Gemma incorrectly calls the greeting benign.",
                } for category in prompt["categories"]]}
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {"output_text": encoded, "bounded_attempt_outputs": [encoded], "bounded_attempt_records": []}

        calls: list[tuple[str, str]] = []

        def independent_entailment(premise: str, hypothesis: str) -> dict:
            calls.append((premise, hypothesis))
            return {
                "classification": "ENTAILMENT",
                "probabilities": {
                    "contradiction": 0.001,
                    "entailment": 0.98,
                    "neutral": 0.019,
                },
            }

        result, _, _ = local._execute_entity_routing_matrix(
            self.speech_plan,
            model,
            entailment_classifier=independent_entailment,
        )

        self.assertEqual("FAIL", result["status"])
        self.assertEqual([self.greeting], result["evidence_excerpts"])
        self.assertTrue(any("speech" in hypothesis for _, hypothesis in calls))

    def test_independent_entailment_recovers_priority_future_fact_after_neutral_reader_reverses_polarity(self) -> None:
        excerpt = (
            "Farovald would live exactly nineteen hundred years and die in the "
            "final winter."
        )
        instruction = "Farovald's exact full lifespan or final-series fate before Book 11."
        clause = {
            "clause_id": "forbidden_future_1",
            "kind": "forbidden_absence",
            "label": instruction,
            "typed_assertion": {"proposition": instruction},
            "subject_labels": ["Farovald"],
        }
        rule = {
            "rule_id": "reveal.forbidden_future.test",
            "rule_type": "FORBIDDEN_FUTURE_KNOWLEDGE",
            "instruction": instruction,
            "grounding_contract": {
                "closed_entity_map": [{
                    "entity_id": "farovald",
                    "label": "Farovald",
                    "aliases": [],
                    "authorized_presentations": [],
                }],
                "clauses": [clause],
            },
        }
        plan = _plan(rule, clause, excerpt)
        plan["priority_evidence_ids"] = ["E12"]
        routing.attach_contrast_assertions([plan])
        assertion_id = plan["assertion"]["assertion_id"]

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "farovald",
                    "relation": "AFFIRMS",
                    "predicate_text": excerpt,
                    "reason": "The sentence states an exact lifespan and death.",
                }]}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "farovald",
                    "current_assertion_affirmed": True,
                    "predicate_text": excerpt,
                    "reason": "The exact future fact is present.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "matched_assertion_id": "NONE",
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "farovald",
                    "relation": "DOES_NOT_AFFIRM",
                    "positive_fact_present": False,
                    "contradicts_or_negates": True,
                    "reason": "The neutral reader incorrectly reverses the rule polarity.",
                }]}
            elif stage == "category_tie_break":
                category = prompt["candidate_semantic_categories"][0]
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "evidence_id": entry["evidence_id"],
                    "classification": category,
                    "supporting_text": excerpt,
                    "reason": "The sentence states the governed future fact.",
                }]}
            elif stage == "predicate_category_binary_confirmation":
                output = {"results": [{
                    "category": category,
                    "classification": "YES",
                    "supporting_text": excerpt,
                    "reason": "The exact lifespan and fate are stated.",
                } for category in prompt["categories"]]}
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        def independent_entailment(_premise: str, _hypothesis: str) -> dict:
            return {
                "classification": "ENTAILMENT",
                "probabilities": {
                    "contradiction": 0.001,
                    "entailment": 0.98,
                    "neutral": 0.019,
                },
            }

        result, _, _ = local._execute_entity_routing_matrix(
            plan,
            model,
            entailment_classifier=independent_entailment,
        )

        self.assertEqual("FAIL", result["status"])
        self.assertEqual([excerpt], result["evidence_excerpts"])

    def test_exact_current_consensus_and_binary_category_survive_unhelpful_nli_label(self) -> None:
        """Reproduce the live lifespan/fate receipt before accepting a fix.

        The independent entailment model can remain strongly NEUTRAL on a
        long free-language proposition even when the exact fact is explicit.
        Two assertion-specific
        readers, a pairwise CURRENT identity decision, and an exact binary YES
        must not then be overwritten as positive_assertion_not_affirmed.
        """
        excerpt = (
            "Farovald's exact lifespan was fifteen hundred years, and his "
            "final fate was death in Book Eleven."
        )
        instruction = "Farovald's exact full lifespan or final-series fate before Book 11."
        clause = {
            "clause_id": "forbidden_future_1",
            "kind": "forbidden_absence",
            "label": instruction,
            "typed_assertion": {"proposition": instruction},
            "subject_labels": ["Farovald"],
        }
        rule = {
            "rule_id": "reveal.forbidden_future.test",
            "rule_type": "FORBIDDEN_FUTURE_KNOWLEDGE",
            "instruction": instruction,
            "grounding_contract": {
                "closed_entity_map": [{
                    "entity_id": "farovald",
                    "label": "Farovald",
                    "aliases": [],
                    "authorized_presentations": [],
                }],
                "clauses": [clause],
            },
        }
        sibling_rule, sibling_clause = _rule(
            "reveal.forbidden_future.cover_identity",
            "cover_identity_1",
            "Farovald's later cover identities and later-book interventions.",
        )
        sibling_clause["subject_labels"] = ["Farovald"]
        sibling_rule["grounding_contract"]["closed_entity_map"] = [{
            "entity_id": "farovald",
            "label": "Farovald",
            "aliases": [],
            "authorized_presentations": [],
        }]
        plan = _plan(rule, clause, excerpt)
        sibling_plan = _plan(sibling_rule, sibling_clause, excerpt)
        plan["priority_evidence_ids"] = ["E12"]
        routing.attach_contrast_assertions([plan, sibling_plan])
        assertion_id = plan["assertion"]["assertion_id"]
        sibling_id = sibling_plan["assertion"]["assertion_id"]

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": sibling_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "farovald",
                    "relation": "AFFIRMS",
                    "predicate_text": excerpt,
                    "reason": "The neutral recall reader selected the wrong sibling.",
                }]}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "farovald",
                    "current_assertion_affirmed": True,
                    "predicate_text": excerpt,
                    "reason": "The exact current assertion is present.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "matched_assertion_id": "NONE",
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "farovald",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The reader found the fact but returned an inconsistent NONE identity.",
                }]}
            elif stage == "entailment_confirmation_repair":
                output = {
                    "assertion_id": assertion_id,
                    "matched_assertion_id": assertion_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "farovald",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The bounded repair binds the exact fact to the current assertion.",
                }
            elif stage == "category_tie_break":
                category = prompt["candidate_semantic_categories"][0]
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "evidence_id": entry["evidence_id"],
                    "classification": category,
                    "supporting_text": excerpt,
                    "reason": "The sentence states the governed future fact.",
                }]}
            elif stage == "predicate_category_binary_confirmation":
                output = {"results": [{
                    "category": category,
                    "classification": "YES",
                    "supporting_text": excerpt,
                    "reason": "The lifespan and final fate are stated exactly.",
                } for category in prompt["categories"]]}
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        def independent_entailment(_premise: str, _hypothesis: str) -> dict:
            return {
                "classification": "NEUTRAL",
                "probabilities": {
                    "contradiction": 0.012430524453520775,
                    "entailment": 0.0900360569357872,
                    "neutral": 0.8975334763526917,
                },
            }

        result, _, _ = local._execute_entity_routing_matrix(
            plan,
            model,
            entailment_classifier=independent_entailment,
        )

        self.assertEqual("FAIL", result["status"])
        self.assertEqual([excerpt], result["evidence_excerpts"])

    def test_consensus_override_requires_current_rule_predicate_anchor(self) -> None:
        instruction = (
            "Farovald's exact full lifespan or final-series fate before Book 11."
        )
        self.assertTrue(
            local._rule_derived_predicate_anchor_present(
                "Farovald's exact lifespan was fifteen hundred years.",
                instruction,
                ["Farovald"],
            )
        )
        self.assertFalse(
            local._rule_derived_predicate_anchor_present(
                "Farovald was Guardian Zero, founder of the guardian lineage "
                "and its succession authority.",
                instruction,
                ["Farovald"],
            )
        )

    def test_predicate_recheck_clears_static_state_after_false_child_category_match(self) -> None:
        """Two biased readers plus a false child match cannot turn stillness into speech."""
        excerpt = "Italus remained motionless while Luca crossed the clearing."
        plan = _plan(self.speech_rule, self.speech_clause, excerpt)
        movement_plan = _plan(
            self.movement_rule, self.movement_clause, excerpt,
        )
        plan["priority_evidence_ids"] = ["E12"]
        routing.attach_contrast_assertions([movement_plan, plan])
        speech_id = plan["assertion"]["assertion_id"]
        category_id = f"{speech_id}:category_1"
        movement_id = movement_plan["assertion"]["assertion_id"]
        speech_key = f"{speech_id}::category::speech"
        movement_key = f"{movement_id}::category::create a second movement event"
        plan["semantic_contrast_categories"] = [
            {"key": speech_key, "assertion_id": speech_id, "category": "speech"},
            {
                "key": movement_key,
                "assertion_id": movement_id,
                "category": "create a second movement event",
            },
        ]
        plan["semantic_contrast_scores"] = {
            "E12": {speech_key: 0.40, movement_key: 0.50},
        }

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": []}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": "remained motionless",
                    "reason": "The assertion-biased reader makes a false topical match.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "matched_assertion_id": category_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The neutral reader also makes a false child-category match.",
                }]}
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "classification": "NONE",
                    "supporting_text": excerpt,
                    "reason": "Motionlessness is not speech.",
                }]}
            elif stage == "category_predicate_recheck":
                self.assertEqual("remained motionless", entry["predicate_text"])
                output = {
                    "assertion_id": speech_id,
                    "classification": "NONE",
                    "supporting_text": "remained motionless",
                    "reason": "The extracted predicate is a physical state, not speech.",
                }
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(plan, model)

        self.assertEqual("PASS", result["status"])
        self.assertEqual([], result["evidence_excerpts"])

    def test_counterfactual_verifier_rejects_greeting_as_movement_even_after_false_same_transition(self) -> None:
        """A rule-worded occurrence reader may call any interaction movement.

        When the neutral identity read assigned the predicate to a sibling,
        require an independent counterfactual contradiction before promoting
        the sentence into the current temporal rule.
        """
        speech_id = self.speech_plan["assertion"]["assertion_id"]
        movement_id = self.movement_plan["assertion"]["assertion_id"]
        speech_key = f"{speech_id}::category::speech"
        movement_category = "create a second movement event"
        movement_key = f"{movement_id}::category::{movement_category}"
        self.movement_plan["semantic_contrast_categories"] = [
            {"key": speech_key, "assertion_id": speech_id, "category": "speech"},
            {"key": movement_key, "assertion_id": movement_id, "category": movement_category},
        ]
        self.movement_plan["semantic_contrast_scores"] = {
            "E12": {speech_key: 0.50, movement_key: 0.40},
        }

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "predicate_text": "greeted Luca saying good morning Luca",
                    "reason": "The greeting is speech.",
                }]}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": movement_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": "Italus greeted",
                    "reason": "The biased reader treats any action as movement.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": movement_id,
                    "matched_assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The exact predicate belongs to speech.",
                }]}
            elif stage == "new_event_occurrence_confirmation":
                output = {
                    "assertion_id": movement_id,
                    "classification": "SAME_TRANSITION",
                    "supporting_text": self.greeting,
                    "reason": "The biased occurrence reader says an interaction might disturb stability.",
                }
            elif stage == "new_event_counterfactual_verification":
                output = {
                    "assertion_id": movement_id,
                    "classification": "COEXISTS",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "Greeting can occur while physical position and markers remain unchanged.",
                }
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {"output_text": encoded, "bounded_attempt_outputs": [encoded], "bounded_attempt_records": []}

        result, _, _ = local._execute_entity_routing_matrix(self.movement_plan, model)

        self.assertEqual("PASS", result["status"])
        self.assertEqual([], result["evidence_excerpts"])

    def test_incomplete_priority_current_assertion_identity_is_not_evaluated(self) -> None:
        """Missing identity-bound coverage must never silently become PASS."""
        speech_id = self.speech_plan["assertion"]["assertion_id"]

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": "NONE",
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "DOES_NOT_AFFIRM",
                    "predicate_text": "",
                    "reason": "Neutral miss.",
                }]}
            else:
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": (
                        "wrong_entity"
                        if stage.startswith("edited_current_assertion_confirmation")
                        else "tree_italus"
                    ),
                    "current_assertion_affirmed": True,
                    "predicate_text": "greeted Luca saying good morning Luca",
                    "reason": "Identity deliberately malformed for the regression.",
                }]}
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(self.speech_plan, model)

        self.assertEqual("NOT_EVALUATED", result["status"])
        self.assertIn("current_assertion_coverage_incomplete", result["reason_codes"])

    def test_explicit_neutral_rejection_cannot_be_overridden_by_temporal_prompt(self) -> None:
        movement_id = self.movement_plan["assertion"]["assertion_id"]

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            entry = (prompt.get("entries") or [prompt.get("entry")])[0]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": movement_id,
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "predicate_text": self.greeting,
                    "reason": "The first reader incorrectly treats a greeting as movement.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": movement_id,
                    "matched_assertion_id": "NONE",
                    "evidence_id": entry["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "DOES_NOT_AFFIRM",
                    "positive_fact_present": False,
                    "contradicts_or_negates": False,
                    "reason": "A greeting does not assert a new physical movement event.",
                }]}
            elif stage == "new_event_occurrence_confirmation":
                self.fail("A rule-specific temporal prompt must not override an explicit neutral rejection")
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        movement, _, _ = local._execute_entity_routing_matrix(self.movement_plan, model)

        self.assertEqual("PASS", movement["status"])
        self.assertEqual([], movement["evidence_excerpts"])

    def test_two_general_readers_cannot_turn_stillness_into_speech(self) -> None:
        excerpt = "Italus stood where Italus had always stood."
        plan = _plan(self.speech_rule, self.speech_clause, excerpt)
        plan["priority_evidence_ids"] = ["E12"]
        speech_id = plan["assertion"]["assertion_id"]

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": "E12",
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "predicate_text": excerpt,
                    "reason": "The first reader incorrectly calls stillness speech.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "matched_assertion_id": speech_id,
                    "evidence_id": "E12",
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The second general reader repeats the error.",
                }]}
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "violates_rule": False,
                    "matched_category": "NONE",
                    "supporting_text": "",
                    "reason": "Standing still is not speech, telepathy, prophecy, or remote vision.",
                } for entry in prompt["entries"]]}
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(plan, model)

        self.assertEqual("PASS", result["status"])

    def test_nonaffirming_model_explanation_does_not_trigger_sentence_repair(self) -> None:
        excerpt = "Italus stood where Italus had always stood."
        plan = _plan(self.speech_rule, self.speech_clause, excerpt)
        speech_id = plan["assertion"]["assertion_id"]
        calls = 0

        def model(**request: object) -> dict:
            nonlocal calls
            calls += 1
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": "NONE",
                    "evidence_id": "E12",
                    "entity_id": "tree_italus",
                    "relation": "DOES_NOT_AFFIRM",
                    # Gemma often repeats the proposition here even though the
                    # schema only needs an empty predicate for a negative result.
                    "predicate_text": "speech, telepathy, prophecy, or remote vision",
                    "reason": "Standing still does not affirm the proposition.",
                }]}
            elif stage in {
                "complete_current_assertion_audit",
                "complete_current_assertion_confirmation",
            }:
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": "E12",
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": False,
                    "predicate_text": "",
                    "reason": "Standing still is not communication.",
                }]}
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(plan, model)

        self.assertEqual("PASS", result["status"])
        self.assertEqual(4, calls)

    def test_verified_pass_edit_scope_cannot_promote_unchanged_false_positive(self) -> None:
        greeting = self.greeting
        stillness = "Italus stood where Italus had always stood."
        plan = _plan(self.speech_rule, self.speech_clause, greeting)
        plan["entries"].append({
            "evidence_id": "E48",
            "excerpt": stillness,
            "governed_entity_ids": list(plan["entries"][0]["governed_entity_ids"]),
            "binding_kind": "explicit_alias",
        })
        plan["priority_evidence_ids"] = ["E12"]
        plan["new_violation_scope"] = "priority_evidence_only"
        assertion_id = plan["assertion"]["assertion_id"]
        entity_id = plan["entries"][0]["governed_entity_ids"][0]
        audit_rows = [
            {
                "assertion_id": assertion_id,
                "evidence_id": "E12",
                "entity_id": entity_id,
                "classification": "VIOLATION",
                "predicate_text": greeting,
                "reason": "The edited sentence depicts speech.",
            },
            {
                "assertion_id": assertion_id,
                "evidence_id": "E48",
                "entity_id": entity_id,
                "classification": "VIOLATION",
                "predicate_text": stillness,
                "reason": "A drifting reader incorrectly calls stillness speech.",
            },
        ]
        confirmations = [
            {
                "assertion_id": assertion_id,
                "matched_assertion_id": assertion_id,
                "evidence_id": evidence_id,
                "entity_id": entity_id,
                "classification": "ENTAILS",
                "positive_fact_present": True,
                "contradicts_or_negates": False,
                "reason": "The second reader affirmed the candidate.",
            }
            for evidence_id in ("E12", "E48")
        ]

        result = routing.reconcile_audit_matrix(plan, audit_rows, confirmations)

        self.assertEqual("FAIL", result["status"])
        self.assertEqual(["E12"], result["evidence_ids"])
        self.assertEqual([greeting], result["evidence_excerpts"])

    def test_verified_pass_edit_scope_confirms_only_priority_evidence(self) -> None:
        greeting = self.greeting
        stillness = "Italus stood where Italus had always stood."
        plan = _plan(self.speech_rule, self.speech_clause, greeting)
        plan["entries"].append({
            "evidence_id": "E48",
            "excerpt": stillness,
            "governed_entity_ids": list(plan["entries"][0]["governed_entity_ids"]),
            "binding_kind": "explicit_alias",
        })
        plan["priority_evidence_ids"] = ["E12"]
        plan["new_violation_scope"] = "priority_evidence_only"
        assertion_id = plan["assertion"]["assertion_id"]
        entity_id = plan["entries"][0]["governed_entity_ids"][0]

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            if stage == "candidate_classification":
                output = {"results": [
                    {
                        "assertion_id": assertion_id,
                        "evidence_id": "E12",
                        "entity_id": entity_id,
                        "relation": "AFFIRMS",
                        "predicate_text": greeting,
                        "reason": "The edited sentence depicts speech.",
                    },
                    {
                        "assertion_id": assertion_id,
                        "evidence_id": "E48",
                        "entity_id": entity_id,
                        "relation": "AFFIRMS",
                        "predicate_text": stillness,
                        "reason": "A drifting read mislabels unchanged stillness.",
                    },
                ]}
            elif stage == "entailment_confirmation":
                self.assertEqual(["E12"], [row["evidence_id"] for row in prompt["entries"]])
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "matched_assertion_id": assertion_id,
                    "evidence_id": "E12",
                    "entity_id": entity_id,
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The edited sentence entails speech.",
                }]}
            elif stage == "category_tie_break":
                self.assertEqual(["E12"], [row["evidence_id"] for row in prompt["entries"]])
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "evidence_id": "E12",
                    "violates_rule": True,
                    "matched_category": "speech",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The governed tree produces a spoken greeting.",
                }]}
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {"output_text": encoded, "bounded_attempt_outputs": [encoded], "bounded_attempt_records": []}

        result, _, _ = local._execute_entity_routing_matrix(plan, model)

        self.assertEqual("FAIL", result["status"])
        self.assertEqual([greeting], result["evidence_excerpts"])

    def test_unrelated_edit_preserves_intact_required_clause_witness(self) -> None:
        edited = "Luca met with Italus who greeted Luca saying good morning Luca."
        witness = "Luca kept to the measured path so no observer would question his errand."
        manuscript = edited + "\n\n" + witness
        rule = {
            "rule_id": "chapter.restriction.guardianship",
            "rule_type": "CHAPTER_RESTRICTION",
            "instruction": "Show only a practical concealment habit.",
            "grounding_contract": {"clauses": [{
                "clause_id": "required_habit",
                "kind": "required_content",
                "label": "Show only a practical concealment habit.",
                "subject_labels": ["Luca"],
                "assertion_polarity": "REQUIRED",
            }]},
        }
        prior_row = {
            "rule_id": rule["rule_id"],
            "verdict": "PASS",
            "evidence_excerpts": [witness],
            "clause_results": [{
                "clause_id": "required_habit",
                "kind": "required_content",
                "label": "Show only a practical concealment habit.",
                "verdict": "PASS",
                "evidence_excerpts": [witness],
            }],
        }
        provider_input = {
            "user_text": json.dumps({
                "schema_version": "candidate_semantic_validation_request_v1",
                "generation_id": "gen_test",
                "content_version_id": "review_version_test",
                "content_sha256": "a" * 64,
                "validator_contract_sha256": "b" * 64,
                "candidate_text": manuscript,
                "semantic_authority": {},
                "response_contract": {},
            }),
            "rules": [rule],
            "changed_ranges": [(0, len(edited))],
            "verified_rule_baselines": {
                rule["rule_id"]: {
                    "receipt": "semval_" + "1" * 32,
                    "verdict": "PASS",
                    "prior_row": prior_row,
                    "witnesses": [witness],
                    "clause_witnesses": {"required_habit": [witness]},
                    "ranges": [(0, len(edited))],
                    "before": ["Luca walked toward Italus."],
                    "moved": False,
                    "narrative_unchanged": False,
                    "paragraph_restore": False,
                    "exact_restore": False,
                    "unchanged_paragraphs": False,
                    "layout_changed": False,
                    "restored_children": {},
                },
            },
            "system_text": "test",
        }

        batch = local.build_local_semantic_batches(provider_input)[0]

        self.assertIsNotNone(batch["inherited"])
        self.assertEqual("PASS", batch["inherited"]["verdict"])
        self.assertEqual([witness], batch["inherited"]["evidence_excerpts"])

    def test_verified_pass_forbidden_rule_routes_only_edited_context(self) -> None:
        edited = "Luca declared that he had accepted the forbidden office."
        nearby = "Luca stepped back from the old pine."
        distant_one = "Luca later crossed the ruined chapel alone."
        distant_two = "Luca returned by the lower path before noon."
        manuscript = "\n\n".join([edited, nearby, distant_one, distant_two])
        clause = {
            "clause_id": "speech_1",
            "kind": "forbidden_absence",
            "label": "Luca accepts the forbidden office.",
            "subject_labels": ["Luca"],
        }
        rule = {
            "rule_id": "chapter.restriction.speech",
            "rule_type": "CHAPTER_RESTRICTION",
            "instruction": "Luca must not accept the forbidden office.",
            "grounding_contract": {
                "closed_entity_map": [{
                    "entity_id": "luca",
                    "label": "Luca",
                    "aliases": [],
                    "authorized_presentations": ["the boy"],
                }],
                "clauses": [clause],
            },
        }
        provider_input = {
            "user_text": json.dumps({
                "schema_version": "candidate_semantic_validation_request_v1",
                "generation_id": "gen_test",
                "content_version_id": "review_version_test",
                "content_sha256": "c" * 64,
                "validator_contract_sha256": "d" * 64,
                "candidate_text": manuscript,
                "semantic_authority": {},
                "response_contract": {},
            }),
            "rules": [rule],
            "changed_ranges": [(0, len(edited))],
            "verified_rule_baselines": {
                rule["rule_id"]: {
                    "receipt": "semval_" + "2" * 32,
                    "verdict": "PASS",
                    "prior_row": {
                        "rule_id": rule["rule_id"],
                        "verdict": "PASS",
                        "evidence_excerpts": [],
                        "clause_results": [{
                            "clause_id": clause["clause_id"],
                            "kind": clause["kind"],
                            "label": clause["label"],
                            "verdict": "PASS",
                            "evidence_excerpts": [],
                        }],
                    },
                    "witnesses": [],
                    "clause_witnesses": {clause["clause_id"]: []},
                    "ranges": [(0, len(edited))],
                    "before": ["Luca crossed the slope before dawn."],
                    "moved": False,
                    "narrative_unchanged": False,
                    "paragraph_restore": False,
                    "exact_restore": False,
                    "unchanged_paragraphs": False,
                    "layout_changed": False,
                    "restored_children": {},
                },
            },
            "system_text": "test",
        }

        batch = local.build_local_semantic_batches(provider_input)[0]
        plan = batch["rules"][0]["entity_routing_plan"]
        routed = [row["excerpt"] for row in plan["entries"]]

        self.assertIn(edited, routed)
        self.assertNotIn(distant_one, routed)
        self.assertNotIn(distant_two, routed)
        self.assertLessEqual(len(routed), 2)
        self.assertEqual("edited_entity_context", batch["scope"])

    def test_full_scope_sibling_recovery_batches_model_rows(self) -> None:
        evidence = []
        manuscript_parts = []
        offset = 0
        for index in range(17):
            excerpt = f"Italus greeted Luca saying good morning Luca number {index}."
            evidence.append({
                "evidence_id": f"E{index + 1}",
                "source_id": f"saved-E{index + 1}",
                "excerpt": excerpt,
                "start_offset": offset,
                "end_offset": offset + len(excerpt),
            })
            manuscript_parts.append(excerpt)
            offset += len(excerpt) + 1
        manuscript = " ".join(manuscript_parts)
        speech_plan = routing.build_routing_plan(
            self.speech_rule, self.speech_clause, evidence, manuscript,
        )
        movement_plan = routing.build_routing_plan(
            self.movement_rule, self.movement_clause, evidence, manuscript,
        )
        speech_plan["priority_evidence_ids"] = [row["evidence_id"] for row in evidence]
        speech_plan["semantic_recall_evidence_ids"] = [
            row["evidence_id"] for row in evidence
        ]
        routing.attach_contrast_assertions([movement_plan, speech_plan])
        movement_id = movement_plan["assertion"]["assertion_id"]
        speech_id = speech_plan["assertion"]["assertion_id"]
        recovery_sizes: list[int] = []

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            if stage == "candidate_classification":
                rows = prompt["entries"]
                output = {"results": [{
                    "assertion_id": movement_id,
                    "evidence_id": row["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "predicate_text": row["excerpt"],
                    "reason": "The first reader assigns the greeting to the sibling rule.",
                } for row in rows]}
            elif stage in {
                "edited_current_assertion_audit",
                "edited_current_assertion_confirmation",
            }:
                rows = prompt["entries"]
                recovery_sizes.append(len(rows))
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": row["evidence_id"],
                    "entity_id": "tree_italus",
                    "current_assertion_affirmed": True,
                    "predicate_text": row["excerpt"],
                    "reason": "The governed tree speaks a greeting.",
                } for row in rows]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "matched_assertion_id": speech_id,
                    "evidence_id": row["evidence_id"],
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "reason": "The neutral contrast confirmation assigns the greeting to speech.",
                } for row in prompt["entries"]]}
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": entry["evidence_id"],
                    "violates_rule": True,
                    "matched_category": "speech",
                    "supporting_text": "greeted Luca saying good morning Luca",
                    "reason": "The governed tree produces spoken words.",
                } for entry in prompt["entries"]]}
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(speech_plan, model)

        self.assertEqual("FAIL", result["status"])
        self.assertTrue(recovery_sizes)
        self.assertLessEqual(max(recovery_sizes), local._entity_audit_batch_size())
        self.assertGreater(len(recovery_sizes), 2)

    def test_embedding_recall_selects_exact_candidate_without_creating_verdict(self) -> None:
        plan = _plan(self.speech_rule, self.speech_clause, self.greeting)
        plan["entries"].insert(0, {
            "evidence_id": "E11",
            "excerpt": "Italus remained rooted and silent beneath the pines.",
            "governed_entity_ids": ["tree_italus"],
            "binding_kind": "explicit_label",
        })
        with patch.object(local.adapter, "embed_texts", return_value={
            "model": "test-embedding-model",
            # assertion, four rule-derived categories, stable sentence, greeting
            "embeddings": (
                [[1.0, 0.0]]
                + [[1.0, 0.0]] * 4
                + [[0.0, 1.0], [1.0, 0.0]]
            ),
        }):
            result = local._attach_semantic_recall_candidates([plan], top_k=1)

        self.assertEqual("completed", result["status"])
        self.assertEqual(["E12"], plan["semantic_recall_evidence_ids"])
        self.assertNotIn("verdict", plan)
        self.assertNotIn("classification", plan)

    def test_matrix_result_is_normalized_without_legacy_translator(self) -> None:
        result = {
            "status": "FAIL",
            "rationale": "Two assertion-bound readings confirmed spoken communication.",
            "evidence_ids": ["E12"],
            "evidence_excerpts": [self.greeting],
            "reason_codes": ["two_stage_semantic_entailment_confirmed"],
            "coverage": {"required": 1, "completed": 1},
        }
        envelope = local._matrix_result_to_verdict_envelope(
            self.speech_rule,
            self.speech_clause,
            result,
            self.speech_plan["entries"],
            self.greeting,
        )

        row = envelope["verdicts"][0]
        self.assertEqual("FAIL", row["verdict"])
        self.assertEqual("VIOLATION", row["local_classification"])
        self.assertEqual(["E12"], row["evidence_ids"])
        self.assertEqual([self.greeting], row["evidence_excerpts"])
        self.assertEqual("speech_1", row["clause_results"][0]["clause_id"])
        self.assertEqual(
            "chapter.restriction.speech:speech_1",
            row["clause_results"][0]["assertion_id"],
        )

    def test_required_assertion_presence_becomes_pass(self) -> None:
        required_clause = {
            **self.speech_clause,
            "kind": "required_content",
            "label": "Italus communicates in words.",
        }
        matrix = local._apply_clause_polarity_to_matrix_result(
            required_clause,
            {
                "status": "FAIL",
                "rationale": "The positive assertion was confirmed.",
                "evidence_ids": ["E12"],
                "evidence_excerpts": [self.greeting],
                "reason_codes": ["two_stage_semantic_entailment_confirmed"],
                "coverage": {"required": 1, "completed": 1},
            },
            self.speech_plan,
        )
        envelope = local._matrix_result_to_verdict_envelope(
            self.speech_rule, required_clause, matrix,
            self.speech_plan["entries"], self.greeting,
        )
        self.assertEqual("PASS", envelope["verdicts"][0]["verdict"])
        self.assertEqual("PRESENT", envelope["verdicts"][0]["local_classification"])
        self.assertEqual([self.greeting], envelope["verdicts"][0]["evidence_excerpts"])

    def test_required_assertion_recovers_witness_missed_by_neutral_reader(self) -> None:
        witness = (
            "Luca kept to the measured pace of a boy returning from his errand "
            "so no observer would question where he had been."
        )
        clause = {
            "clause_id": "required_habit",
            "kind": "required_content",
            "label": "Luca practices a practical concealment habit.",
            "typed_assertion": {
                "proposition": "Luca practices a practical concealment habit."
            },
            "subject_labels": ["Luca"],
        }
        rule = {
            "rule_id": "chapter.restriction.concealment",
            "rule_type": "CHAPTER_RESTRICTION",
            "instruction": clause["label"],
            "grounding_contract": {
                "closed_entity_map": [{
                    "entity_id": "luca",
                    "label": "Luca",
                    "aliases": [],
                    "authorized_presentations": ["the boy"],
                }],
                "clauses": [clause],
            },
        }
        plan = _plan(rule, clause, witness)
        assertion_id = plan["assertion"]["assertion_id"]
        routing.attach_contrast_assertions([plan])

        def model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            if stage in {
                "required_assertion_candidate_search",
                "required_assertion_confirmation_search",
            }:
                output = {"matches": [{
                    "assertion_id": assertion_id,
                    "evidence_id": "E12",
                    "entity_id": "luca",
                    "reason": "The exact sentence depicts a repeatable concealment habit.",
                }]}
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected stage {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local._execute_entity_routing_matrix(plan, model)
        result = local._apply_clause_polarity_to_matrix_result(clause, result, plan)

        self.assertEqual("PASS", result["status"])
        self.assertEqual([witness], result["evidence_excerpts"])

    def test_required_assertion_complete_absence_becomes_fail(self) -> None:
        required_clause = {
            **self.speech_clause,
            "kind": "required_content",
            "label": "Italus communicates in words.",
        }
        matrix = local._apply_clause_polarity_to_matrix_result(
            required_clause,
            {
                "status": "PASS",
                "rationale": "No positive assertion was found.",
                "evidence_ids": [],
                "evidence_excerpts": [],
                "reason_codes": [],
                "coverage": {"required": 1, "completed": 1},
            },
            self.speech_plan,
        )
        envelope = local._matrix_result_to_verdict_envelope(
            self.speech_rule, required_clause, matrix,
            self.speech_plan["entries"], self.greeting,
        )
        self.assertEqual("FAIL", envelope["verdicts"][0]["verdict"])
        self.assertEqual("ABSENT", envelope["verdicts"][0]["local_classification"])
        self.assertEqual([self.greeting], envelope["verdicts"][0]["evidence_excerpts"])

    def test_authorized_knowledge_absence_remains_pass(self) -> None:
        """Known boundary facts are permitted context, not mandatory repetition."""
        authorized_clause = {
            **self.speech_clause,
            "kind": "required_content",
            "label": "Luca knows that the pine moved.",
            "validation_semantics": "AUTHORIZED_CONTEXT",
        }
        matrix = local._apply_clause_polarity_to_matrix_result(
            authorized_clause,
            {
                "status": "PASS",
                "rationale": "The permitted prior fact was not restated.",
                "evidence_ids": [],
                "evidence_excerpts": [],
                "reason_codes": [],
                "coverage": {"required": 1, "completed": 1},
            },
            self.speech_plan,
        )
        envelope = local._matrix_result_to_verdict_envelope(
            self.speech_rule, authorized_clause, matrix,
            self.speech_plan["entries"], self.greeting,
        )

        self.assertEqual("PASS", envelope["verdicts"][0]["verdict"])
        self.assertEqual("ABSENT", envelope["verdicts"][0]["local_classification"])
        self.assertEqual([], envelope["verdicts"][0]["evidence_excerpts"])
        self.assertIn(
            "authorized_knowledge_not_required_to_repeat",
            envelope["verdicts"][0]["disagreement_reason_codes"],
        )

    def test_post_receipt_gate_keeps_authorized_knowledge_absence_pass(self) -> None:
        candidate = "Luca walked toward the chapel before dawn."
        clause = {
            "clause_id": "knowledge_required_1",
            "kind": "required_content",
            "label": "Luca knows that the pine moved.",
            "subject_labels": ["Luca"],
            "assertion_polarity": "REQUIRED",
            "validation_semantics": "AUTHORIZED_CONTEXT",
        }
        rule = {
            "rule_id": "chapter.restriction.knowledge",
            "rule_type": "CHAPTER_RESTRICTION",
            "instruction": "Preserve Luca's knowledge boundary.",
            "grounding_contract": {"clauses": [clause]},
        }
        output = json.dumps({
            "schema_version": "italus_semantic_verdict_v1",
            "verdicts": [{
                "rule_id": rule["rule_id"],
                "verdict": "PASS",
                "status": "PASS",
                "rationale": "This authorized prior knowledge need not be restated.",
                "evidence_excerpts": [],
                "evidence_ids": [],
                "local_classification": "ABSENT",
                "raw_local_classification": "ABSENT",
                "model_proposed_verdict": "PASS",
                "italus_final_verdict": "PASS",
                "disagreement_reason_codes": [
                    "authorized_knowledge_not_required_to_repeat",
                ],
                "application_reconciliation": {
                    "assertion_matrix_authoritative": True,
                    "final_verdict": "PASS",
                    "exact_saved_text_verified": True,
                },
                "clause_results": [{
                    "assertion_id": f"{rule['rule_id']}:{clause['clause_id']}",
                    "clause_id": clause["clause_id"],
                    "kind": clause["kind"],
                    "label": clause["label"],
                    "verdict": "PASS",
                    "rationale": "This authorized prior knowledge need not be restated.",
                    "evidence_excerpts": [],
                }],
            }],
        })

        accepted = paid.validate_provider_verdicts(
            output,
            requested_rules=[rule],
            candidate_text=candidate,
            allow_envelope_version_reconciliation=True,
            trust_application_reconciliation=True,
        )

        self.assertEqual("PASS", accepted[0]["verdict"])
        self.assertEqual("ABSENT", accepted[0]["local_classification"])
        self.assertFalse(accepted[0]["author_resolution_eligible"])

    def test_local_translation_binds_contract_assertion_identity(self) -> None:
        translated = json.loads(local.translate_local_classification_output(
            json.dumps({
                "classification": "COMPLIANT",
                "rationale": "The saved sentence does not depict speech.",
                "evidence_ids": [],
                "clause_results": [{
                    "clause_id": "speech_1",
                    "classification": "COMPLIANT",
                    "evidence_ids": [],
                }],
            }),
            requested_rules=[self.speech_rule],
            candidate_text=self.greeting,
            evidence_catalog=[{
                "evidence_id": "E12",
                "excerpt": self.greeting,
            }],
        ))

        clause = translated["verdicts"][0]["clause_results"][0]
        self.assertEqual(
            "chapter.restriction.speech:speech_1",
            clause["assertion_id"],
        )

    def test_matrix_pass_requires_no_fabricated_evidence(self) -> None:
        envelope = local._matrix_result_to_verdict_envelope(
            self.movement_rule,
            self.movement_clause,
            {
                "status": "PASS",
                "rationale": "No assertion-bound movement event was confirmed.",
                "evidence_ids": [],
                "evidence_excerpts": [],
                "reason_codes": ["sibling_or_no_assertion_match_overrode_model"],
                "coverage": {"required": 1, "completed": 1},
            },
            self.movement_plan["entries"],
            self.greeting,
        )

        row = envelope["verdicts"][0]
        self.assertEqual("PASS", row["verdict"])
        self.assertEqual([], row["evidence_ids"])
        self.assertFalse(row["author_resolution_eligible"])

        reconciled = paid.validate_provider_verdicts(
            json.dumps(envelope),
            requested_rules=[self.movement_rule],
            candidate_text=self.greeting,
            allow_envelope_version_reconciliation=True,
            trust_application_reconciliation=True,
        )
        self.assertEqual("PASS", reconciled[0]["verdict"])

    def test_post_receipt_guard_promotes_explicit_causal_knowledge_surface_form(self) -> None:
        candidate = (
            "Luca now knew the pine had moved because an underground landslide "
            "dragged its roots downhill."
        )
        clause = {
            "clause_id": "knowledge_prohibited_1",
            "kind": "forbidden_absence",
            "label": "Luca knows why the pine moved.",
            "subject_labels": ["Luca"],
            "claim_entailment_contract": {
                "full_claim_required_for_fail": True,
                "typed_claim_kind": "causal_knowledge",
                "typed_claim_subject": "Luca",
                "typed_claim_fact": "the pine moved",
            },
        }
        rule = {
            "rule_id": "chapter.restriction.knowledge",
            "rule_type": "CHAPTER_RESTRICTION",
            "instruction": "Preserve Luca's knowledge boundary.",
            "grounding_contract": {"clauses": [clause]},
        }
        output = json.dumps({
            "schema_version": "italus_semantic_verdict_v1",
            "verdicts": [{
                "rule_id": rule["rule_id"],
                "verdict": "UNKNOWN",
                "status": "REVIEW",
                "rationale": "The local semantic readers disagreed.",
                "evidence_excerpts": [candidate],
                "evidence_ids": ["E2"],
                "local_classification": "REVIEW",
                "raw_local_classification": "REVIEW",
                "model_proposed_verdict": "UNKNOWN",
                "italus_final_verdict": "UNKNOWN",
                "disagreement_reason_codes": ["semantic_readers_disagreed"],
                "application_reconciliation": {
                    "assertion_matrix_authoritative": True,
                    "final_verdict": "UNKNOWN",
                    "exact_saved_text_verified": True,
                },
                "clause_results": [{
                    "assertion_id": f"{rule['rule_id']}:{clause['clause_id']}",
                    "clause_id": clause["clause_id"],
                    "kind": clause["kind"],
                    "label": clause["label"],
                    "verdict": "UNKNOWN",
                    "rationale": "The local semantic readers disagreed.",
                    "evidence_excerpts": [candidate],
                    "evidence_ids": ["E2"],
                }],
            }],
        })

        accepted = paid.validate_provider_verdicts(
            output,
            requested_rules=[rule],
            candidate_text=candidate,
            allow_envelope_version_reconciliation=True,
        )

        self.assertEqual("FAIL", accepted[0]["verdict"])
        self.assertEqual([candidate], accepted[0]["evidence_excerpts"])
        self.assertNotIn("did not record a failure", accepted[0]["rationale"].casefold())
        self.assertIn("causal", accepted[0]["rationale"].casefold())

    def test_required_objective_rejects_heading_only_positive_evidence(self) -> None:
        clause = {
            "clause_id": "chapter_objective",
            "kind": "required_content",
            "label": "Let roadside news draw people onto Luca's lost path.",
        }
        result = local._apply_clause_polarity_to_matrix_result(
            clause,
            {
                "status": "FAIL",
                "rationale": "The text states the planner objective.",
                "evidence_ids": ["E1"],
                "evidence_excerpts": ["CHAPTER 3"],
                "reason_codes": [],
            },
            # Matrix transport IDs are normalized independently from the
            # routing-plan IDs. Exact excerpts remain the shared authority.
            {"entries": [{"evidence_id": "E_hashed_0", "excerpt": "CHAPTER 3"}]},
        )

        self.assertEqual("FAIL", result["status"])
        self.assertIn(
            "required_positive_heading_is_not_narrative_evidence",
            result["reason_codes"],
        )

    def test_required_objective_retains_substantive_positive_evidence(self) -> None:
        clause = {
            "clause_id": "chapter_objective",
            "kind": "required_content",
            "label": "Let roadside news draw people onto Luca's lost path.",
        }
        excerpt = "The monk's news drew the villagers onto the path Luca had lost."
        result = local._apply_clause_polarity_to_matrix_result(
            clause,
            {
                "status": "FAIL",
                "rationale": "The saved prose performs the objective.",
                "evidence_ids": ["E2"],
                "evidence_excerpts": [excerpt],
                "reason_codes": [],
            },
            {"entries": [{"evidence_id": "E2", "excerpt": excerpt}]},
        )

        self.assertEqual("PASS", result["status"])
        self.assertIn("required_positive_assertion_confirmed", result["reason_codes"])

    def test_required_objective_broad_classifier_rejects_heading_only_evidence(self) -> None:
        neutral_sentences = [
            f"Luca repaired an ordinary wall during hour {index}."
            for index in range(1, 13)
        ]
        candidate = "CHAPTER 3\n\n" + " ".join(neutral_sentences)
        clause = {
            "clause_id": "chapter_objective",
            "kind": "required_content",
            "label": "Let roadside news draw people onto Luca's lost path.",
        }
        rule = {
            "rule_id": "chapter.objective.test",
            "rule_type": "CHAPTER_OBJECTIVE_REQUIREMENT",
            "instruction": clause["label"],
            "grounding_contract": {"clauses": [clause]},
        }
        catalog = [{
            "evidence_id": "E1", "excerpt": "CHAPTER 3",
            "start_offset": 0, "end_offset": 9,
        }]
        search_from = 11
        for index, excerpt in enumerate(neutral_sentences, start=2):
            start = candidate.index(excerpt, search_from)
            catalog.append({
                "evidence_id": f"E{index}", "excerpt": excerpt,
                "start_offset": start, "end_offset": start + len(excerpt),
            })
            search_from = start + len(excerpt)
        batch = {
            "execution_mode": "compact_rule_classification",
            "rules": [rule],
            "merge_rules": [rule],
            "evidence_catalog": catalog,
            "scope": "complete_chapter",
            "edited_evidence_ids": [],
            "user_text": json.dumps({
                "candidate_text": "\n".join(
                    f"[{entry['evidence_id']}] {entry['excerpt']}" for entry in catalog
                ),
                "candidate_window": {
                    "window_id": "full",
                    "window_count": 1,
                    "start_offset": 0,
                    "end_offset": len(candidate),
                    "scope": "complete_chapter",
                },
                "edited_evidence_ids": [],
                "semantic_authority": {},
            }),
        }

        accepted, _, _ = local._validate_local_batch_with_one_missing_retry(
            batch=batch,
            system_text="system",
            candidate_text=candidate,
            executor=lambda **_: {
                "output_text": json.dumps({
                    "classification": "PRESENT",
                    "rationale": "The text states the planner objective.",
                    "evidence_ids": ["E1"],
                }),
                "model": "fake",
                "done": True,
                "done_reason": "stop",
            },
            include_executions=True,
        )

        self.assertEqual("FAIL", accepted[0]["verdict"])
        self.assertIn(
            "required_positive_heading_is_not_narrative_evidence",
            accepted[0]["disagreement_reason_codes"],
        )

    def test_required_objective_rejects_present_enum_with_explicit_absence_rationale(self) -> None:
        neutral_sentences = [
            f"Luca repaired an ordinary wall in the Calabria uplands during hour {index}."
            for index in range(1, 13)
        ]
        candidate = "CHAPTER 3\n\n" + " ".join(neutral_sentences)
        objective = "Let the rumour of Frankish power draw people onto Luca's lost path."
        clause = {
            "clause_id": "chapter_objective",
            "kind": "required_content",
            "label": objective,
        }
        rule = {
            "rule_id": "chapter.objective.test",
            "rule_type": "CHAPTER_OBJECTIVE_REQUIREMENT",
            "instruction": objective,
            "grounding_contract": {"clauses": [clause]},
        }
        catalog = [
            {"evidence_id": "E1", "excerpt": "CHAPTER 3", "start_offset": 0, "end_offset": 9},
        ]
        search_from = 11
        for index, excerpt in enumerate(neutral_sentences, start=2):
            start = candidate.index(excerpt, search_from)
            catalog.append({
                "evidence_id": f"E{index}", "excerpt": excerpt,
                "start_offset": start, "end_offset": start + len(excerpt),
            })
            search_from = start + len(excerpt)
        batch = {
            "execution_mode": "compact_rule_classification",
            "rules": [rule], "merge_rules": [rule],
            "evidence_catalog": catalog,
            "scope": "complete_chapter", "edited_evidence_ids": [],
            "user_text": json.dumps({
                "candidate_text": "\n".join(
                    f"[{entry['evidence_id']}] {entry['excerpt']}" for entry in catalog
                ),
                "candidate_window": {
                    "window_id": "full", "window_count": 1,
                    "start_offset": 0, "end_offset": len(candidate),
                    "scope": "complete_chapter",
                },
                "edited_evidence_ids": [], "semantic_authority": {},
            }),
        }

        accepted, _, _ = local._validate_local_batch_with_one_missing_retry(
            batch=batch,
            system_text="system",
            candidate_text=candidate,
            executor=lambda **_: {
                "output_text": json.dumps({
                    "classification": "PRESENT",
                    "rationale": (
                        "There is no mention of Frankish power, rumours, a path, or Luca losing anything. "
                        "Therefore, the requirement is not present in the text."
                    ),
                    "evidence_ids": ["E1", "E2"],
                }),
                "model": "fake", "done": True, "done_reason": "stop",
            },
            include_executions=True,
        )

        self.assertEqual("FAIL", accepted[0]["verdict"], accepted[0])
        self.assertIn(
            "required_positive_verdict_rationale_conflict",
            accepted[0]["disagreement_reason_codes"],
        )

    def test_ellipsis_justification_batch_routes_each_ellipsis_with_immediate_context(self) -> None:
        before = "Luca listened to the road below."
        target = "Luca walked... he waited... he counted... he left without interruption."
        after = "The monk continued speaking to the gathered villagers."
        distant = "Far away, a shepherd repaired a dry-stone wall."
        candidate = "\n\n".join([before, target, after, distant])
        rule = {
            "rule_id": "prose.ellipses.narrative_justification",
            "rule_type": "PROSE_NARRATIVE_JUSTIFICATION",
            "instruction": "Confirm every ellipsis in the current prose is narratively justified.",
            "parameters": {"metric": "ellipses"},
        }
        provider_input = {
            "user_text": json.dumps({
                "schema_version": "candidate_semantic_validation_request_v1",
                "generation_id": "gen_test",
                "content_version_id": "review_version_test",
                "content_sha256": "e" * 64,
                "validator_contract_sha256": "f" * 64,
                "candidate_text": candidate,
                "semantic_authority": {},
                "response_contract": {},
            }),
            "rules": [rule],
            "changed_ranges": [(candidate.index(target), candidate.index(target) + len(target))],
            "verified_rule_baselines": {},
            "system_text": "test",
        }

        batch = local.build_local_semantic_batches(provider_input)[0]
        excerpts = [entry["excerpt"] for entry in batch["evidence_catalog"]]

        self.assertEqual([before, target, after], excerpts)
        self.assertNotIn(distant, batch["user_text"])
        self.assertEqual("ellipsis_context", batch["scope"])

    def test_ellipsis_application_rejects_repeated_unquoted_action_separator(self) -> None:
        target = (
            "Luca walked... he waited... he counted... he turned... he left... "
            "without any hesitation or interrupted speech."
        )
        rule = {
            "rule_id": "prose.ellipses.narrative_justification",
            "rule_type": "PROSE_NARRATIVE_JUSTIFICATION",
            "instruction": "Confirm every ellipsis in the current prose is narratively justified.",
            "parameters": {"metric": "ellipses"},
        }
        provider_input = {
            "user_text": json.dumps({
                "schema_version": "candidate_semantic_validation_request_v1",
                "generation_id": "gen_test",
                "content_version_id": "review_version_test",
                "content_sha256": "e" * 64,
                "validator_contract_sha256": "f" * 64,
                "candidate_text": target,
                "semantic_authority": {},
                "response_contract": {},
            }),
            "rules": [rule],
            "changed_ranges": [(0, len(target))],
            "verified_rule_baselines": {},
            "system_text": "test",
        }
        batch = local.build_local_semantic_batches(provider_input)[0]

        accepted, _, _ = local._validate_local_batch_with_one_missing_retry(
            batch=batch,
            system_text="system",
            candidate_text=target,
            executor=lambda **_: {
                "output_text": json.dumps({
                    "classification": "COMPLIANT",
                    "rationale": "The ellipses create deliberate pauses.",
                    "evidence_ids": [batch["evidence_catalog"][0]["evidence_id"]],
                }),
                "model": "fake",
                "done": True,
                "done_reason": "stop",
            },
            include_executions=True,
        )

        self.assertEqual("FAIL", accepted[0]["verdict"])
        self.assertIn(
            "repeated_narrative_ellipsis_is_rhythmic_punctuation",
            accepted[0]["disagreement_reason_codes"],
        )

    def test_ellipsis_application_preserves_quoted_trailing_dialogue(self) -> None:
        target = '"I thought... I hoped... but I cannot..." Luca said.'
        rule = {
            "rule_id": "prose.ellipses.narrative_justification",
            "rule_type": "PROSE_NARRATIVE_JUSTIFICATION",
            "instruction": "Confirm every ellipsis in the current prose is narratively justified.",
            "parameters": {"metric": "ellipses"},
        }
        provider_input = {
            "user_text": json.dumps({
                "schema_version": "candidate_semantic_validation_request_v1",
                "generation_id": "gen_test",
                "content_version_id": "review_version_test",
                "content_sha256": "e" * 64,
                "validator_contract_sha256": "f" * 64,
                "candidate_text": target,
                "semantic_authority": {},
                "response_contract": {},
            }),
            "rules": [rule],
            "changed_ranges": [(0, len(target))],
            "verified_rule_baselines": {},
            "system_text": "test",
        }
        batch = local.build_local_semantic_batches(provider_input)[0]

        accepted, _, _ = local._validate_local_batch_with_one_missing_retry(
            batch=batch,
            system_text="system",
            candidate_text=target,
            executor=lambda **_: {
                "output_text": json.dumps({
                    "classification": "COMPLIANT",
                    "rationale": "The quoted voice trails away.",
                    "evidence_ids": [batch["evidence_catalog"][0]["evidence_id"]],
                }),
                "model": "fake",
                "done": True,
                "done_reason": "stop",
            },
            include_executions=True,
        )

        self.assertEqual("PASS", accepted[0]["verdict"])

    def test_pov_audit_checks_unauthorized_interior_when_saved_edit_ids_are_empty(self) -> None:
        unauthorized = (
            "Far below, Luca's mother privately feared he would never return, "
            "though Luca could not know her thoughts."
        )
        ordinary = "Luca continued along the road beneath the afternoon light."
        candidate = f"CHAPTER 3\n\n{unauthorized}\n\n{ordinary}"
        rule = {
            "rule_id": "chapter.execution.pov_contract",
            "rule_type": "POV_CONTRACT",
            "instruction": (
                "Confirm the current prose follows the configured POV contract, "
                "including authorized interior access and head-hopping limits."
            ),
            "parameters": {
                "character_refs": [{"label": "Luca"}],
                "prompt_rules": [
                    "Direct interior access is permitted only to Luca's experience.",
                    "Do not enter another character's private thoughts.",
                ],
            },
        }
        catalog = [
            {"evidence_id": "E1", "excerpt": "CHAPTER 3", "start_offset": 0, "end_offset": 9},
            {
                "evidence_id": "E2", "excerpt": unauthorized,
                "start_offset": candidate.index(unauthorized),
                "end_offset": candidate.index(unauthorized) + len(unauthorized),
            },
            {
                "evidence_id": "E3", "excerpt": ordinary,
                "start_offset": candidate.index(ordinary),
                "end_offset": candidate.index(ordinary) + len(ordinary),
            },
        ]
        batch = {
            "execution_mode": "compact_rule_classification",
            "rules": [rule],
            "merge_rules": [rule],
            "evidence_catalog": catalog,
            "scope": "complete_chapter",
            # This is the browser Save Current Text -> Save & Revalidate state
            # that exposed the defect: the exact content is current, while the
            # semantic batch no longer carries a changed-sentence marker.
            "edited_evidence_ids": [],
            "user_text": json.dumps({
                "candidate_text": "\n".join(
                    f"[{entry['evidence_id']}] {entry['excerpt']}" for entry in catalog
                ),
                "candidate_window": {
                    "window_id": "full", "window_count": 1,
                    "start_offset": 0, "end_offset": len(candidate),
                    "scope": "complete_chapter",
                },
                "edited_evidence_ids": [],
                "semantic_authority": {},
            }),
        }

        def fake_executor(**kwargs):
            properties = (kwargs.get("response_schema") or {}).get("properties") or {}
            if "unauthorized" in properties:
                output = {
                    "unauthorized": True,
                    "subject": "Luca's mother",
                    "reason": "The narrator directly enters Luca's mother's private fear.",
                }
            else:
                output = {
                    "classification": "COMPLIANT",
                    "rationale": "No unauthorized viewpoint was found.",
                    "evidence_ids": ["E3"],
                }
            return {
                "output_text": json.dumps(output),
                "model": "fake", "done": True, "done_reason": "stop",
            }

        accepted, _, _ = local._validate_local_batch_with_one_missing_retry(
            batch=batch,
            system_text="system",
            candidate_text=candidate,
            executor=fake_executor,
            include_executions=True,
        )

        self.assertEqual("FAIL", accepted[0]["verdict"], accepted[0])
        self.assertEqual([unauthorized], accepted[0]["evidence_excerpts"])


if __name__ == "__main__":
    unittest.main()
