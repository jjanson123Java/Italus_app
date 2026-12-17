from __future__ import annotations

import unittest
import json

from app.services import semantic_entity_routing_service as routing
from app.services import candidate_local_semantic_validation_service as local_validation
from app.services import candidate_semantic_validation_execution_service as provider_validation


def _rule(instruction: str, clause_id: str = "forbidden_1") -> tuple[dict, dict]:
    clause = {
        "clause_id": clause_id,
        "kind": "forbidden_absence",
        "label": instruction,
        "typed_assertion": {"proposition": instruction},
        "subject_labels": ["Vesper"],
    }
    rule = {
        "rule_id": "chapter.restriction.vesper",
        "rule_type": "CHAPTER_RESTRICTION",
        "instruction": instruction,
        "grounding_contract": {
            "closed_entity_map": [{
                "entity_id": "ai_vesper",
                "label": "Vesper",
                "aliases": ["the station intelligence"],
                "authorized_presentations": [],
            }],
            "clauses": [clause],
        },
    }
    return rule, clause


def _binary_category_output(prompt: dict) -> dict:
    predicate = str(prompt.get("predicate_text") or "").casefold()
    results = []
    for category in prompt.get("categories") or []:
        folded = str(category).casefold()
        affirmative = (
            any(term in folded for term in ("address", "speech", "communicat"))
            and any(term in predicate for term in ("address", "said", "greet", "speaker"))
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


def _plan(instruction: str, excerpt: str) -> dict:
    rule, clause = _rule(instruction)
    catalog = [{
        "evidence_id": "E_saved_rule_0",
        "source_id": "E_saved_rule_0",
        "excerpt": excerpt,
        "start_offset": 0,
        "end_offset": len(excerpt),
    }]
    return routing.build_routing_plan(rule, clause, catalog, excerpt)


def _italus_rule(instruction: str, rule_id: str, clause_id: str) -> tuple[dict, dict]:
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


class AssertionBoundSemanticRoutingTests(unittest.TestCase):
    def test_rule_text_entity_name_scopes_missing_subject_metadata(self) -> None:
        clause = {
            "clause_id": "speech_1",
            "kind": "forbidden_absence",
            "label": "No speech, telepathy, prophecy, or remote vision from Italus.",
            "typed_assertion": {
                "proposition": "No speech, telepathy, prophecy, or remote vision from Italus."
            },
        }
        rule = {
            "rule_id": "chapter.restriction.speech",
            "rule_type": "CHAPTER_RESTRICTION",
            "instruction": clause["label"],
            "grounding_contract": {
                "closed_entity_map": [
                    {
                        "entity_id": "tree_italus",
                        "label": "Italus",
                        "aliases": ["the old pine"],
                        "authorized_presentations": ["the tree"],
                    },
                    {
                        "entity_id": "human_luca",
                        "label": "Luca",
                        "aliases": ["the shepherd boy"],
                        "authorized_presentations": ["the boy"],
                    },
                ],
                "clauses": [clause],
            },
        }
        first = "Luca crossed the clearing."
        second = "Italus greeted Luca saying good morning Luca."
        manuscript = first + " " + second
        catalog = [
            {
                "evidence_id": "E1", "source_id": "saved-E1", "excerpt": first,
                "start_offset": 0, "end_offset": len(first),
            },
            {
                "evidence_id": "E2", "source_id": "saved-E2", "excerpt": second,
                "start_offset": len(first) + 1, "end_offset": len(manuscript),
            },
        ]

        plan = routing.build_routing_plan(rule, clause, catalog, manuscript)

        self.assertEqual(["tree_italus"], plan["assertion"]["governed_entity_ids"])
        self.assertEqual(["E2"], [row["evidence_id"] for row in plan["entries"]])

    def test_new_genre_synonym_can_fail_without_a_vocabulary_family(self) -> None:
        plan = _plan(
            "Vesper must never deceive the crew.",
            "Vesper fabricated the reactor readings for Commander Oyelaran.",
        )
        self.assertEqual("Vesper deceive the crew", plan["assertion"]["proposition"])
        self.assertNotIn(
            "never",
            json.dumps(routing.model_assertion_projection(plan["assertion"])).casefold(),
        )
        assertion_id = plan["assertion"]["assertion_id"]
        audit = [{
            "assertion_id": assertion_id,
            "evidence_id": "E_saved_rule_0",
            "entity_id": "ai_vesper",
            "classification": "VIOLATION",
            "predicate_text": "fabricated the reactor readings",
            "reason": "Fabricated readings deceive the crew.",
        }]
        confirmation = [{
            "assertion_id": assertion_id,
            "matched_assertion_id": assertion_id,
            "positive_fact_present": True,
            "contradicts_or_negates": False,
            "evidence_id": "E_saved_rule_0",
            "entity_id": "ai_vesper",
            "classification": "ENTAILS",
            "reason": "The exact predicate entails the prohibited assertion.",
        }]

        result = routing.reconcile_audit_matrix(plan, audit, confirmation)

        self.assertEqual("FAIL", result["status"])
        self.assertEqual(["E_saved_rule_0"], result["evidence_ids"])

    def test_wrong_sibling_assertion_identity_cannot_fail_the_rule(self) -> None:
        plan = _plan(
            "Vesper must never deceive the crew.",
            "Vesper dimmed the bridge lights as the night shift began.",
        )
        audit = [{
            "assertion_id": "chapter.restriction.vesper:movement_sibling",
            "evidence_id": "E_saved_rule_0",
            "entity_id": "ai_vesper",
            "classification": "VIOLATION",
            "predicate_text": "dimmed the bridge lights",
            "reason": "This belongs to a different rule.",
        }]
        confirmation = [{
            "assertion_id": "chapter.restriction.vesper:movement_sibling",
            "matched_assertion_id": "chapter.restriction.vesper:movement_sibling",
            "positive_fact_present": True,
            "contradicts_or_negates": False,
            "evidence_id": "E_saved_rule_0",
            "entity_id": "ai_vesper",
            "classification": "ENTAILS",
            "reason": "Wrong assertion identity.",
        }]

        result = routing.reconcile_audit_matrix(plan, audit, confirmation)

        self.assertEqual("NOT_EVALUATED", result["status"])
        self.assertIn("audit_assertion_id_outside_contrast_set", result["reason_codes"])

    def test_exact_negation_overrides_two_model_violation_claims(self) -> None:
        plan = _plan(
            "Vesper must never deceive the crew.",
            "Vesper did not fabricate the reactor readings.",
        )
        assertion_id = plan["assertion"]["assertion_id"]
        audit = [{
            "assertion_id": assertion_id,
            "evidence_id": "E_saved_rule_0",
            "entity_id": "ai_vesper",
            "classification": "VIOLATION",
            "predicate_text": "fabricate the reactor readings",
            "reason": "Model ignored the negation.",
        }]
        confirmation = [{
            "assertion_id": assertion_id,
            "matched_assertion_id": assertion_id,
            "positive_fact_present": True,
            "contradicts_or_negates": False,
            "evidence_id": "E_saved_rule_0",
            "entity_id": "ai_vesper",
            "classification": "ENTAILS",
            "reason": "Second model also ignored the negation.",
        }]

        result = routing.reconcile_audit_matrix(plan, audit, confirmation)

        self.assertEqual("PASS", result["status"])
        self.assertIn("explicit_negation_overrode_model", result["reason_codes"])

    def test_entity_alias_routes_without_rule_word_overlap(self) -> None:
        rule, clause = _rule("Vesper must never deceive the crew.")
        excerpt = "The station intelligence fabricated the reactor readings."
        catalog = [{
            "evidence_id": "E_saved_rule_0",
            "source_id": "E_saved_rule_0",
            "excerpt": excerpt,
            "start_offset": 0,
            "end_offset": len(excerpt),
        }]

        plan = routing.build_routing_plan(rule, clause, catalog, excerpt)

        self.assertEqual(1, plan["coverage"]["routed"])
        self.assertEqual(["ai_vesper"], plan["entries"][0]["governed_entity_ids"])

    def test_local_model_contract_requires_and_returns_assertion_identity(self) -> None:
        plan = _plan(
            "Vesper must never deceive the crew.",
            "Vesper fabricated the reactor readings for Commander Oyelaran.",
        )
        assertion_id = plan["assertion"]["assertion_id"]

        def schema_driven_model(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            schema = request["response_schema"]
            stage = prompt["audit_stage"]
            if stage == "candidate_classification":
                required = schema["properties"]["results"]["items"]["required"]
                row = {
                    "evidence_id": "E_saved_rule_0",
                    "entity_id": "ai_vesper",
                    "relation": "AFFIRMS",
                    "predicate_text": "fabricated the reactor readings",
                    "reason": "The exact action deceives the crew.",
                }
                if "assertion_id" in required:
                    row["assertion_id"] = assertion_id
                output = {"results": [row]}
            elif stage == "entailment_confirmation":
                required = schema["properties"]["results"]["items"]["required"]
                row = {
                    "evidence_id": "E_saved_rule_0",
                    "entity_id": "ai_vesper",
                    "relation": "AFFIRMS",
                    "reason": "The exact predicate entails this assertion.",
                }
                if "assertion_id" in required:
                    row["assertion_id"] = assertion_id
                if "matched_assertion_id" in required:
                    row["matched_assertion_id"] = assertion_id
                if "positive_fact_present" in required:
                    row["positive_fact_present"] = True
                if "contradicts_or_negates" in required:
                    row["contradicts_or_negates"] = False
                output = {"results": [row]}
            elif stage == "category_tie_break":
                output = {"results": [{
                    "assertion_id": assertion_id,
                    "evidence_id": entry["evidence_id"],
                    "classification": prompt["candidate_semantic_categories"][0],
                    "supporting_text": "fabricated the reactor readings",
                    "reason": "Fabricating the readings deceives the crew.",
                } for entry in prompt["entries"]]}
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected local semantic stage: {stage}")
            return {
                "output_text": json.dumps(output),
                "bounded_attempt_outputs": [json.dumps(output)],
                "bounded_attempt_records": [],
            }

        result, _, _ = local_validation._execute_entity_routing_matrix(
            plan, schema_driven_model,
        )

        self.assertEqual("FAIL", result["status"])

    def test_entity_free_genre_rule_uses_assertion_scope_instead_of_vocabulary(self) -> None:
        instruction = "Never describe the jump gate as reversing a traveler's memories."
        clause = {
            "clause_id": "forbidden_1",
            "kind": "forbidden_absence",
            "label": instruction,
            "typed_assertion": {"proposition": instruction},
            "subject_labels": [],
        }
        rule = {
            "rule_id": "chapter.restriction.memory_gate",
            "rule_type": "CHAPTER_RESTRICTION",
            "instruction": instruction,
            "grounding_contract": {"closed_entity_map": [], "clauses": [clause]},
        }
        excerpt = "Crossing the aperture unwound every recollection Mara had formed that morning."
        catalog = [{
            "evidence_id": "E_saved_rule_0",
            "source_id": "E_saved_rule_0",
            "excerpt": excerpt,
            "start_offset": 0,
            "end_offset": len(excerpt),
        }]

        plan = routing.build_routing_plan(rule, clause, catalog, excerpt)

        self.assertEqual(1, plan["coverage"]["routed"])
        self.assertEqual(
            ["document_scope:manuscript"],
            plan["entries"][0]["governed_entity_ids"],
        )

    def test_sibling_assertions_are_contrasted_without_predicate_word_lists(self) -> None:
        excerpt = "Italus remained motionless while Luca crossed the clearing."
        speech_rule, speech_clause = _italus_rule(
            "Italus must not communicate through language.",
            "chapter.restriction.speech",
            "speech_1",
        )
        movement_rule, movement_clause = _italus_rule(
            "Italus must not move again in this chapter.",
            "chapter.restriction.movement",
            "movement_1",
        )
        catalog = [{
            "evidence_id": "E_saved_rule_0",
            "source_id": "E_saved_rule_0",
            "excerpt": excerpt,
            "start_offset": 0,
            "end_offset": len(excerpt),
        }]
        speech_plan = routing.build_routing_plan(speech_rule, speech_clause, catalog, excerpt)
        movement_plan = routing.build_routing_plan(movement_rule, movement_clause, catalog, excerpt)

        routing.attach_contrast_assertions([speech_plan, movement_plan])

        self.assertEqual(
            {
                "chapter.restriction.speech:speech_1",
                "chapter.restriction.movement:movement_1",
            },
            {row["assertion_id"] for row in speech_plan["contrast_assertions"]},
        )

    def test_contrast_assertions_require_the_same_governed_entity_scope(self) -> None:
        """A two-entity relation must not veto a one-entity action rule."""
        speech_plan = {
            "assertion": {
                "assertion_id": "speech",
                "governed_entity_ids": ["tree_italus"],
                "proposition": "Italus performs speech.",
            }
        }
        movement_plan = {
            "assertion": {
                "assertion_id": "movement",
                "governed_entity_ids": ["tree_italus"],
                "proposition": "Italus moves again.",
            }
        }
        coupling_plan = {
            "assertion": {
                "assertion_id": "coupling",
                "governed_entity_ids": ["tree_italus", "farovald"],
                "proposition": "Italus and Farovald communicate remotely.",
            }
        }

        routing.attach_contrast_assertions([
            speech_plan, movement_plan, coupling_plan,
        ])

        self.assertEqual(
            {"speech", "movement"},
            {
                row["assertion_id"]
                for row in speech_plan["contrast_assertions"]
            },
        )
        self.assertEqual(
            {"coupling"},
            {
                row["assertion_id"]
                for row in coupling_plan["contrast_assertions"]
            },
        )

    def test_sibling_match_cannot_become_current_rule_failure(self) -> None:
        excerpt = "Italus remained motionless while Luca crossed the clearing."
        speech_rule, speech_clause = _italus_rule(
            "Italus must not communicate through language.",
            "chapter.restriction.speech",
            "speech_1",
        )
        movement_rule, movement_clause = _italus_rule(
            "Italus must not move again in this chapter.",
            "chapter.restriction.movement",
            "movement_1",
        )
        catalog = [{
            "evidence_id": "E_saved_rule_0",
            "source_id": "E_saved_rule_0",
            "excerpt": excerpt,
            "start_offset": 0,
            "end_offset": len(excerpt),
        }]
        speech_plan = routing.build_routing_plan(speech_rule, speech_clause, catalog, excerpt)
        movement_plan = routing.build_routing_plan(movement_rule, movement_clause, catalog, excerpt)
        routing.attach_contrast_assertions([speech_plan, movement_plan])
        speech_id = speech_plan["assertion"]["assertion_id"]
        movement_id = movement_plan["assertion"]["assertion_id"]

        result = routing.reconcile_audit_matrix(
            speech_plan,
            [{
                "assertion_id": speech_id,
                "evidence_id": "E_saved_rule_0",
                "entity_id": "tree_italus",
                "classification": "VIOLATION",
                "predicate_text": "remained motionless",
                "reason": "The first read chose the wrong sibling rule.",
            }],
            [{
                "assertion_id": speech_id,
                "matched_assertion_id": movement_id,
                "positive_fact_present": True,
                "contradicts_or_negates": False,
                "evidence_id": "E_saved_rule_0",
                "entity_id": "tree_italus",
                "classification": "ENTAILS",
                "reason": "The predicate belongs to movement, not speech.",
            }],
        )

        self.assertEqual("PASS", result["status"])
        self.assertIn("sibling_assertion_match_overrode_model", result["reason_codes"])

    def test_paid_provider_clause_contract_requires_unique_assertion_identity(self) -> None:
        rule, clause = _rule("Vesper must never deceive the crew.")

        schema = provider_validation._batch_response_schema([rule], ["E1"])
        clause_schema = schema["properties"]["verdicts"]["items"]["properties"]["clause_results"]["items"]

        self.assertIn("assertion_id", clause_schema["required"])
        self.assertEqual(
            ["chapter.restriction.vesper:forbidden_1"],
            clause_schema["properties"]["assertion_id"]["enum"],
        )

    def test_local_contrast_stage_corrects_first_reader_sibling_drift(self) -> None:
        excerpt = "Italus remained motionless while Luca crossed the clearing."
        speech_rule, speech_clause = _italus_rule(
            "Italus must not communicate through language.",
            "chapter.restriction.speech",
            "speech_1",
        )
        movement_rule, movement_clause = _italus_rule(
            "Italus must not move again in this chapter.",
            "chapter.restriction.movement",
            "movement_1",
        )
        catalog = [{
            "evidence_id": "E_saved_rule_0",
            "source_id": "E_saved_rule_0",
            "excerpt": excerpt,
            "start_offset": 0,
            "end_offset": len(excerpt),
        }]
        speech_plan = routing.build_routing_plan(speech_rule, speech_clause, catalog, excerpt)
        movement_plan = routing.build_routing_plan(movement_rule, movement_clause, catalog, excerpt)
        routing.attach_contrast_assertions([speech_plan, movement_plan])
        speech_id = speech_plan["assertion"]["assertion_id"]
        movement_id = movement_plan["assertion"]["assertion_id"]

        def drifting_first_reader(**request: object) -> dict:
            prompt = json.loads(str(request["prompt_text"]))
            stage = prompt["audit_stage"]
            if stage == "candidate_classification":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "evidence_id": "E_saved_rule_0",
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "predicate_text": "remained motionless",
                    "reason": "The first reader confused sibling rules.",
                }]}
            elif stage == "entailment_confirmation":
                output = {"results": [{
                    "assertion_id": speech_id,
                    "matched_assertion_id": movement_id,
                    "positive_fact_present": True,
                    "contradicts_or_negates": False,
                    "evidence_id": "E_saved_rule_0",
                    "entity_id": "tree_italus",
                    "relation": "AFFIRMS",
                    "reason": "The predicate matches movement, not speech.",
                }]}
            elif stage == "sibling_assertion_identity_recheck":
                output = {
                    "evidence_id": "E_saved_rule_0",
                    "selection": "SIBLING",
                    "supporting_text": "remained motionless",
                    "reason": "The state belongs to movement rather than speech.",
                }
            elif stage == "predicate_category_binary_confirmation":
                output = _binary_category_output(prompt)
            else:
                self.fail(f"Unexpected local semantic stage: {stage}")
            encoded = json.dumps(output)
            return {
                "output_text": encoded,
                "bounded_attempt_outputs": [encoded],
                "bounded_attempt_records": [],
            }

        result, _, _ = local_validation._execute_entity_routing_matrix(
            speech_plan, drifting_first_reader,
        )

        self.assertEqual("PASS", result["status"])
        self.assertIn("sibling_assertion_match_overrode_model", result["reason_codes"])

    def test_model_assertion_projection_exposes_positive_fact_not_negative_directive(self) -> None:
        rule, clause = _italus_rule(
            "Italus must not communicate through language.",
            "chapter.restriction.speech",
            "speech_1",
        )
        assertion = routing.compile_typed_assertion(rule, clause)

        projected = routing.model_assertion_projection(assertion)

        self.assertEqual("Italus communicate through language", projected["proposition"])
        self.assertNotIn("source_proposition", projected)
        self.assertNotIn("must not", json.dumps(projected).casefold())

    def test_new_event_assertion_preserves_author_planner_event_scope(self) -> None:
        rule, clause = _italus_rule(
            "Italus and the stone markers remain physically stable during this chapter. "
            "Do not create a second movement event.",
            "chapter.restriction.movement",
            "movement_1",
        )

        assertion = routing.compile_typed_assertion(rule, clause)
        projected = routing.model_assertion_projection(assertion)

        self.assertEqual("NEW_EVENT_OCCURRENCE", assertion["evidence_mode"])
        self.assertEqual(
            "Italus and the stone markers remain physically stable during this chapter",
            projected["event_scope"],
        )
        self.assertEqual(
            "A new current event makes this scoped state cease to be true: "
            "Italus and the stone markers remain physically stable during this chapter",
            projected["proposition"],
        )
        self.assertNotIn("Do not", projected["event_scope"])

    def test_onstage_directive_compiles_to_global_entity_presence_assertion(self) -> None:
        rule, clause = _rule(
            "Do not bring Vesper onstage or add new information about its past."
        )

        assertion = routing.compile_typed_assertion(rule, clause)

        self.assertEqual("EXPLICIT_ENTITY_PRESENCE", assertion["evidence_mode"])
        self.assertEqual(
            "Vesper is physically present in the current scene",
            assertion["forbidden_categories"][0],
        )
        self.assertIn(
            "This text adds new information about Vesper's past",
            assertion["forbidden_categories"],
        )
        self.assertIn(
            "Do not bring Vesper onstage",
            assertion["source_proposition"],
        )

    def test_forbidden_future_fragment_compiles_to_subject_bound_declarative_category(self) -> None:
        rule, clause = _rule(
            "Vesper's later cover identities and later interventions unless the reveal is selected."
        )
        rule["rule_type"] = "FORBIDDEN_FUTURE_KNOWLEDGE"

        assertion = routing.compile_typed_assertion(rule, clause)

        self.assertEqual(
            ["Vesper's later cover identities and later interventions"],
            assertion["forbidden_categories"],
        )
        self.assertEqual(
            "Vesper's later cover identities and later interventions",
            assertion["proposition"],
        )

    def test_onstage_presence_is_not_inferred_from_memory_or_explicit_absence(self) -> None:
        rule, clause = _rule(
            "Do not bring Vesper onstage or add new information about its past."
        )
        remembered = _plan(
            rule["instruction"],
            "Luca remembered that Vesper had once watched the ridge.",
        )
        absent = _plan(
            rule["instruction"],
            "Vesper was not present in the grove.",
        )

        self.assertEqual("EXPLICIT_ENTITY_PRESENCE", remembered["assertion"]["evidence_mode"])
        self.assertEqual("EXPLICIT_ENTITY_PRESENCE", absent["assertion"]["evidence_mode"])
        self.assertFalse(
            routing._explicit_assertion_is_deterministic(
                remembered["assertion"],
                "Luca remembered that Vesper had once watched the ridge.",
            )
        )
        self.assertFalse(
            routing._explicit_assertion_is_deterministic(
                absent["assertion"],
                "Vesper was not present in the grove.",
            )
        )

    def test_confirmation_that_identifies_contradiction_cannot_produce_failure(self) -> None:
        plan = _plan(
            "Vesper must never deceive the crew.",
            "Vesper preserved the reactor readings exactly as recorded.",
        )
        assertion_id = plan["assertion"]["assertion_id"]
        result = routing.reconcile_audit_matrix(
            plan,
            [{
                "assertion_id": assertion_id,
                "evidence_id": "E_saved_rule_0",
                "entity_id": "ai_vesper",
                "classification": "VIOLATION",
                "predicate_text": "preserved the reactor readings exactly",
                "reason": "The first read inverted the rule.",
            }],
            [{
                "assertion_id": assertion_id,
                "matched_assertion_id": assertion_id,
                "evidence_id": "E_saved_rule_0",
                "entity_id": "ai_vesper",
                "classification": "ENTAILS",
                "positive_fact_present": False,
                "contradicts_or_negates": True,
                "reason": "The excerpt contradicts rather than affirms deception.",
            }],
        )

        self.assertEqual("PASS", result["status"])
        self.assertIn("positive_assertion_not_affirmed", result["reason_codes"])

    def test_assertion_reconciliation_matrix_is_stable_under_stress(self) -> None:
        plan = _plan(
            "Vesper must never deceive the crew.",
            "Vesper fabricated the reactor readings for Commander Oyelaran.",
        )
        assertion_id = plan["assertion"]["assertion_id"]
        base = {
            "assertion_id": assertion_id,
            "evidence_id": "E_saved_rule_0",
            "entity_id": "ai_vesper",
        }
        matrices = [
            (
                [{**base, "classification": "COMPLIANT", "predicate_text": "", "reason": "No positive fact."}],
                [],
                "PASS",
            ),
            (
                [{**base, "classification": "VIOLATION", "predicate_text": "fabricated the reactor readings", "reason": "Affirmed."}],
                [{**base, "matched_assertion_id": assertion_id, "classification": "ENTAILS", "positive_fact_present": True, "contradicts_or_negates": False, "reason": "Confirmed."}],
                "FAIL",
            ),
            (
                [{**base, "classification": "VIOLATION", "predicate_text": "fabricated the reactor readings", "reason": "Possible."}],
                [{**base, "matched_assertion_id": assertion_id, "classification": "REVIEW", "positive_fact_present": True, "contradicts_or_negates": False, "reason": "Ambiguous."}],
                "REVIEW",
            ),
            (
                [{**base, "classification": "VIOLATION", "predicate_text": "fabricated the reactor readings", "reason": "Unconfirmed."}],
                [],
                "NOT_EVALUATED",
            ),
            (
                [{**base, "classification": "VIOLATION", "predicate_text": "fabricated the reactor readings", "reason": "Inverted."}],
                [{**base, "matched_assertion_id": assertion_id, "classification": "ENTAILS", "positive_fact_present": False, "contradicts_or_negates": True, "reason": "Contradicted."}],
                "PASS",
            ),
        ]

        for _ in range(100):
            for audits, confirmations, expected in matrices:
                self.assertEqual(
                    expected,
                    routing.reconcile_audit_matrix(plan, audits, confirmations)["status"],
                )


if __name__ == "__main__":
    unittest.main()
