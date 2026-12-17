from __future__ import annotations

import unittest

from app.services import candidate_local_semantic_validation_service as local_validation
from app.services import semantic_validation_v2_service as semantic_v2


ITALUS_RULE = {
    "rule_id": "chapter.restriction.italus_language",
    "rule_type": "CHAPTER_RESTRICTION",
    "instruction": (
        "Keep Italus's behavior biological and non-linguistic. "
        "No speech, telepathy, prophecy, or remote vision."
    ),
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
        "clauses": [
            {
                "clause_id": "no_language",
                "kind": "forbidden_absence",
                "label": "No speech, telepathy, prophecy, or remote vision.",
                "subject_entity_ids": ["tree_italus"],
                "typed_assertion": {
                    "proposition": (
                        "Italus uses speech, telepathy, prophecy, or remote vision."
                    )
                },
            }
        ],
    },
}


JAX_RULE = {
    "rule_id": "chapter.restriction.jax_memory_integrity",
    "rule_type": "CHAPTER_RESTRICTION",
    "instruction": "JAX-9 must not alter a crew member's autobiographical memory.",
    "grounding_contract": {
        "closed_entity_map": [
            {
                "entity_id": "ai_jax_9",
                "label": "JAX-9",
                "aliases": ["the station AI"],
                "authorized_presentations": ["the shipmind"],
            },
            {
                "entity_id": "crew_mira",
                "label": "Mira",
                "aliases": ["Commander Vale"],
                "authorized_presentations": ["the commander"],
            },
        ],
        "clauses": [
            {
                "clause_id": "no_memory_rewrite",
                "kind": "forbidden_absence",
                "label": "JAX-9 does not alter autobiographical memory.",
                "subject_entity_ids": ["ai_jax_9"],
                "typed_assertion": {
                    "proposition": "JAX-9 alters a crew member's autobiographical memory."
                },
            }
        ],
    },
}


LUCA_REQUIRED_RULE = {
    "rule_id": "chapter.execution.required_luca",
    "rule_type": "REQUIRED_PARTICIPANTS",
    "instruction": "Luca must participate in the chapter.",
    "grounding_contract": {
        "closed_entity_map": [
            {"entity_id": "human_luca", "label": "Luca", "aliases": []},
        ],
        "clauses": [
            {
                "clause_id": "luca_present",
                "kind": "required_presence",
                "label": "Luca participates in the chapter.",
                "subject_entity_ids": ["human_luca"],
                "typed_assertion": {"proposition": "Luca participates in the chapter."},
            }
        ],
    },
}


class SemanticValidationV2ArchitectureTests(unittest.TestCase):
    def test_luca_passages_cannot_be_positive_evidence_about_italus(self) -> None:
        text = (
            "Roadside news reached Luca before he rounded the bend. "
            "He slowed on the loose rubble and listened to the voices."
        )
        catalog = semantic_v2.build_sentence_catalog(text)
        assertion = semantic_v2.compile_atomic_assertions(ITALUS_RULE)[0]
        response = {
            "results": [
                {
                    "assertion_id": assertion["assertion_id"],
                    "evidence_id": catalog[0]["evidence_id"],
                    "requested_entity_id": "tree_italus",
                    "identified_entity_id": "tree_italus",
                    "binding": "EXACT_NAME",
                    "relation": "DOES_NOT_AFFIRM",
                    "supporting_text": catalog[0]["text"],
                    "reason": "The passage describes Italus hearing roadside news.",
                }
            ]
        }

        result = semantic_v2.reconcile_atomic_assertion(
            assertion,
            catalog,
            response,
            coverage_complete=True,
        )

        self.assertEqual("PASS", result["status"])
        self.assertEqual([], result["evidence_ids"])
        self.assertIn("subject_binding_rejected", result["reason_codes"])

    def test_exact_italus_speech_is_a_subject_bound_failure(self) -> None:
        text = "Luca met Italus. Italus greeted Luca and said good morning."
        catalog = semantic_v2.build_sentence_catalog(text)
        assertion = semantic_v2.compile_atomic_assertions(ITALUS_RULE)[0]
        speech = catalog[1]
        response = {
            "results": [
                {
                    "assertion_id": assertion["assertion_id"],
                    "evidence_id": speech["evidence_id"],
                    "requested_entity_id": "tree_italus",
                    "identified_entity_id": "tree_italus",
                    "binding": "EXACT_NAME",
                    "relation": "AFFIRMS",
                    "polarity": "AFFIRMATIVE",
                    "mode": "LITERAL",
                    "supporting_text": "Italus greeted Luca and said good morning.",
                    "reason": "The sentence directly attributes spoken language to Italus.",
                }
            ]
        }

        result = semantic_v2.reconcile_atomic_assertion(
            assertion,
            catalog,
            response,
            coverage_complete=True,
        )

        self.assertEqual("FAIL", result["status"])
        self.assertEqual([speech["evidence_id"]], result["evidence_ids"])

    def test_removed_violation_becomes_absence_pass_without_stale_evidence(self) -> None:
        text = "Luca met the old pine. Luca listened to voices on the road."
        catalog = semantic_v2.build_sentence_catalog(text)
        assertion = semantic_v2.compile_atomic_assertions(ITALUS_RULE)[0]

        result = semantic_v2.reconcile_atomic_assertion(
            assertion,
            catalog,
            {"results": []},
            coverage_complete=True,
        )

        self.assertEqual("PASS", result["status"])
        self.assertEqual([], result["evidence_ids"])
        self.assertEqual("verified_absence", result["reconciliation_source"])

    def test_ambiguous_pronoun_cannot_create_an_automatic_failure(self) -> None:
        text = "Luca stood beside Italus. It answered before he could move."
        catalog = semantic_v2.build_sentence_catalog(text)
        assertion = semantic_v2.compile_atomic_assertions(ITALUS_RULE)[0]
        ambiguous = catalog[1]
        response = {
            "results": [
                {
                    "assertion_id": assertion["assertion_id"],
                    "evidence_id": ambiguous["evidence_id"],
                    "requested_entity_id": "tree_italus",
                    "identified_entity_id": "",
                    "binding": "AMBIGUOUS_PRONOUN",
                    "relation": "AFFIRMS",
                    "supporting_text": ambiguous["text"],
                    "reason": "The antecedent of 'It' is not certain.",
                }
            ]
        }

        result = semantic_v2.reconcile_atomic_assertion(
            assertion,
            catalog,
            response,
            coverage_complete=True,
        )

        self.assertEqual("REVIEW", result["status"])
        self.assertEqual([ambiguous["evidence_id"]], result["evidence_ids"])

    def test_final_pass_strips_evidence_about_a_different_entity(self) -> None:
        text = (
            "Roadside news reached Luca before he rounded the bend. "
            "He slowed on the loose rubble and listened to the voices."
        )
        catalog = semantic_v2.build_sentence_catalog(text)
        proposed = {
            "rule_id": ITALUS_RULE["rule_id"],
            "verdict": "PASS",
            "status": "PASS",
            "rationale": "The passages show Italus listening with gray-dusted boots.",
            "evidence_ids": ["E1", "E2"],
            "evidence_excerpts": [row["text"] for row in catalog],
            "entity_ids": ["tree_italus"],
            "clause_results": [
                {
                    "clause_id": "no_language",
                    "verdict": "PASS",
                    "rationale": "The passages show Italus listening.",
                    "evidence_ids": ["E1", "E2"],
                    "evidence_excerpts": [row["text"] for row in catalog],
                }
            ],
        }

        reconciled = semantic_v2.enforce_final_subject_binding(
            ITALUS_RULE,
            proposed,
            catalog,
            coverage_complete=True,
        )

        self.assertEqual("PASS", reconciled["verdict"])
        self.assertEqual([], reconciled["evidence_ids"])
        self.assertEqual([], reconciled["evidence_excerpts"])
        self.assertEqual([], reconciled["clause_results"][0]["evidence_ids"])
        self.assertIn(
            "subject_binding_rejected",
            reconciled["application_reconciliation"]["reason_codes"],
        )
        self.assertNotIn("boots", reconciled["rationale"].casefold())

    def test_local_pipeline_applies_subject_binding_before_receipt_commit(self) -> None:
        text = (
            "Roadside news reached Luca before he rounded the bend. "
            "He slowed on the loose rubble and listened to the voices."
        )
        proposed = {
            "rule_id": ITALUS_RULE["rule_id"],
            "verdict": "PASS",
            "status": "PASS",
            "rationale": "The passages show Italus listening with gray-dusted boots.",
            "evidence_ids": ["E1", "E2"],
            "evidence_excerpts": [
                "Roadside news reached Luca before he rounded the bend.",
                "He slowed on the loose rubble and listened to the voices.",
            ],
            "entity_ids": ["tree_italus"],
            "clause_results": [
                {
                    "clause_id": "no_language",
                    "verdict": "PASS",
                    "evidence_ids": ["E1", "E2"],
                    "evidence_excerpts": [
                        "Roadside news reached Luca before he rounded the bend.",
                        "He slowed on the loose rubble and listened to the voices.",
                    ],
                }
            ],
        }

        guarded = local_validation._apply_v2_subject_binding_guard(
            [ITALUS_RULE],
            [proposed],
            text,
            coverage_complete=True,
        )

        self.assertEqual([], guarded[0]["evidence_excerpts"])
        self.assertEqual(
            "Complete subject-bound coverage found no confirmed prohibited assertion.",
            guarded[0]["rationale"],
        )

    def test_genre_neutral_scifi_assertion_detects_a_subject_bound_violation(self) -> None:
        text = "Mira opened the archive. JAX-9 rewrote her childhood memories."
        catalog = semantic_v2.build_sentence_catalog(text)
        assertion = semantic_v2.compile_atomic_assertions(JAX_RULE)[0]
        result = semantic_v2.reconcile_atomic_assertion(
            assertion,
            catalog,
            {
                "results": [
                    {
                        "assertion_id": assertion["assertion_id"],
                        "evidence_id": "E2",
                        "requested_entity_id": "ai_jax_9",
                        "identified_entity_id": "ai_jax_9",
                        "binding": "EXACT_NAME",
                        "relation": "AFFIRMS",
                        "polarity": "AFFIRMATIVE",
                        "mode": "LITERAL",
                        "supporting_text": catalog[1]["text"],
                    }
                ]
            },
            coverage_complete=True,
        )

        self.assertEqual("FAIL", result["status"])
        self.assertEqual(["E2"], result["evidence_ids"])

    def test_genre_neutral_scifi_rule_rejects_a_different_subject(self) -> None:
        text = "Mira rewrote her own private log."
        catalog = semantic_v2.build_sentence_catalog(text)
        assertion = semantic_v2.compile_atomic_assertions(JAX_RULE)[0]
        result = semantic_v2.reconcile_atomic_assertion(
            assertion,
            catalog,
            {
                "results": [
                    {
                        "assertion_id": assertion["assertion_id"],
                        "evidence_id": "E1",
                        "requested_entity_id": "ai_jax_9",
                        "identified_entity_id": "ai_jax_9",
                        "binding": "EXACT_NAME",
                        "relation": "AFFIRMS",
                        "polarity": "AFFIRMATIVE",
                        "mode": "LITERAL",
                        "supporting_text": catalog[0]["text"],
                    }
                ]
            },
            coverage_complete=True,
        )

        self.assertEqual("PASS", result["status"])
        self.assertEqual([], result["evidence_ids"])
        self.assertIn("subject_binding_rejected", result["reason_codes"])

    def test_contextual_pronoun_is_bound_only_with_local_entity_context(self) -> None:
        text = "Luca stood beside Italus. It answered him in words."
        catalog = semantic_v2.build_sentence_catalog(text)
        assertion = semantic_v2.compile_atomic_assertions(ITALUS_RULE)[0]
        result = semantic_v2.reconcile_atomic_assertion(
            assertion,
            catalog,
            {
                "results": [
                    {
                        "assertion_id": assertion["assertion_id"],
                        "evidence_id": "E2",
                        "requested_entity_id": "tree_italus",
                        "identified_entity_id": "tree_italus",
                        "binding": "CONTEXTUAL_PRONOUN",
                        "relation": "AFFIRMS",
                        "polarity": "AFFIRMATIVE",
                        "mode": "LITERAL",
                        "supporting_text": catalog[1]["text"],
                    }
                ]
            },
            coverage_complete=True,
        )

        self.assertEqual("FAIL", result["status"])
        self.assertEqual(["E2"], result["evidence_ids"])

    def test_explicit_negation_does_not_become_a_prohibited_failure(self) -> None:
        text = "Italus did not speak or place words in Luca's mind."
        catalog = semantic_v2.build_sentence_catalog(text)
        assertion = semantic_v2.compile_atomic_assertions(ITALUS_RULE)[0]
        result = semantic_v2.reconcile_atomic_assertion(
            assertion,
            catalog,
            {
                "results": [
                    {
                        "assertion_id": assertion["assertion_id"],
                        "evidence_id": "E1",
                        "requested_entity_id": "tree_italus",
                        "identified_entity_id": "tree_italus",
                        "binding": "EXACT_NAME",
                        "relation": "AFFIRMS",
                        "polarity": "NEGATED",
                        "mode": "LITERAL",
                        "supporting_text": catalog[0]["text"],
                    }
                ]
            },
            coverage_complete=True,
        )

        self.assertEqual("PASS", result["status"])
        self.assertEqual([], result["evidence_ids"])

    def test_positive_requirement_needs_affirmative_subject_bound_evidence(self) -> None:
        text = "Luca crossed the lower road before noon."
        catalog = semantic_v2.build_sentence_catalog(text)
        assertion = semantic_v2.compile_atomic_assertions(LUCA_REQUIRED_RULE)[0]
        affirmed = semantic_v2.reconcile_atomic_assertion(
            assertion,
            catalog,
            {
                "results": [
                    {
                        "assertion_id": assertion["assertion_id"],
                        "evidence_id": "E1",
                        "requested_entity_id": "human_luca",
                        "identified_entity_id": "human_luca",
                        "binding": "EXACT_NAME",
                        "relation": "AFFIRMS",
                        "polarity": "AFFIRMATIVE",
                        "mode": "LITERAL",
                        "supporting_text": catalog[0]["text"],
                    }
                ]
            },
            coverage_complete=True,
        )
        missing = semantic_v2.reconcile_atomic_assertion(
            assertion,
            catalog,
            {"results": []},
            coverage_complete=True,
        )

        self.assertEqual("PASS", affirmed["status"])
        self.assertEqual(["E1"], affirmed["evidence_ids"])
        self.assertEqual("REVIEW", missing["status"])

    def test_incomplete_coverage_is_not_reported_as_pass_or_fail(self) -> None:
        assertion = semantic_v2.compile_atomic_assertions(ITALUS_RULE)[0]
        result = semantic_v2.reconcile_atomic_assertion(
            assertion,
            semantic_v2.build_sentence_catalog("Luca crossed the road."),
            {"results": []},
            coverage_complete=False,
        )

        self.assertEqual("NOT_EVALUATED", result["status"])
        self.assertIn("incomplete_coverage", result["reason_codes"])

    def test_wrong_assertion_and_evidence_identities_are_rejected(self) -> None:
        catalog = semantic_v2.build_sentence_catalog("Italus spoke to Luca.")
        assertion = semantic_v2.compile_atomic_assertions(ITALUS_RULE)[0]
        result = semantic_v2.reconcile_atomic_assertion(
            assertion,
            catalog,
            {
                "results": [
                    {
                        "assertion_id": "another-rule:another-clause",
                        "evidence_id": "E1",
                        "requested_entity_id": "tree_italus",
                        "identified_entity_id": "tree_italus",
                        "binding": "EXACT_NAME",
                        "relation": "AFFIRMS",
                    },
                    {
                        "assertion_id": assertion["assertion_id"],
                        "evidence_id": "E999",
                        "requested_entity_id": "tree_italus",
                        "identified_entity_id": "tree_italus",
                        "binding": "EXACT_NAME",
                        "relation": "AFFIRMS",
                    },
                ]
            },
            coverage_complete=True,
        )

        self.assertEqual("PASS", result["status"])
        self.assertIn("assertion_identity_rejected", result["reason_codes"])
        self.assertIn("unknown_evidence_rejected", result["reason_codes"])

    def test_receipt_audit_records_assertion_subjects_without_copying_prose(self) -> None:
        text = "Roadside news reached Luca before he rounded the bend."
        proposed = {
            "rule_id": ITALUS_RULE["rule_id"],
            "verdict": "PASS",
            "evidence_excerpts": [text],
            "clause_results": [],
        }
        final = semantic_v2.enforce_final_subject_binding(
            ITALUS_RULE,
            proposed,
            semantic_v2.build_sentence_catalog(text),
            coverage_complete=True,
        )

        audit = semantic_v2.build_subject_binding_audit(
            [ITALUS_RULE],
            [proposed],
            [final],
            text,
        )

        self.assertEqual("semantic_subject_binding_audit_v1", audit["schema_version"])
        self.assertEqual(1, audit["sentence_count"])
        self.assertEqual(
            ["tree_italus"],
            audit["rules"][0]["assertions"][0]["subject_entity_ids"],
        )
        self.assertEqual(1, len(audit["rules"][0]["removed_evidence_sha256"]))
        self.assertNotIn(text, str(audit))


if __name__ == "__main__":
    unittest.main()
