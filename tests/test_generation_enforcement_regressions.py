from __future__ import annotations

import json
from pathlib import Path
import unittest

from app.services import candidate_local_semantic_validation_service as local_semantic
from app.services import candidate_semantic_validation_execution_service as semantic_execution
from app.services import chapter_plan_service
from app.services import prose_rulebook_service
from app.services import two_pass_editorial_service


class PlannerRestrictionNormalizationTests(unittest.TestCase):
    def test_stability_restriction_compiles_positive_and_prohibited_assertions(self) -> None:
        instruction = (
            "Italus and the stone markers remain physically stable during this chapter. "
            "Do not create a second movement event."
        )
        validation = {
            "candidate": {
                "text": (
                    "Italus stood motionless above the ridge. "
                    "Luca found every concealed stone exactly where he had placed it."
                )
            },
            "validator_context": {},
            "semantic_authority": {
                "available": True,
                "typed_authorized_facts": {"claims": []},
                "chapter_execution_contract": {"required_participant_refs": []},
                "chapter_narrative_source": {},
                "story_controls": [],
            },
            "content_rules": [{
                "rule_id": "chapter.restriction.stability",
                "rule_type": "CHAPTER_RESTRICTION",
                "evaluation_mode": "MANUAL",
                "status": "UNKNOWN",
                "instruction": instruction,
                "parameters": {},
                "details": {},
            }],
        }

        rule = semantic_execution.build_semantic_provider_input(
            validation,
            include_local_resolved=True,
        )["rules"][0]
        clauses = rule["grounding_contract"]["clauses"]

        self.assertEqual(
            [item["kind"] for item in clauses],
            ["required_content", "forbidden_absence"],
        )
        self.assertIn("remain physically stable", clauses[0]["label"])
        self.assertIn("Do not create a second movement event", clauses[1]["label"])

    def test_planner_explains_that_visual_wrapping_is_not_a_new_rule(self) -> None:
        workspace = Path("frontend/workspace.js").read_text(encoding="utf-8")

        self.assertIn(
            "Enter one complete restriction per line. Let long text wrap automatically; "
            "do not press Enter within a restriction.",
            workspace,
        )

    def test_rule_compiler_change_invalidates_older_reconciliation_receipts(self) -> None:
        self.assertEqual(
            local_semantic.RECONCILIATION_POLICY_VERSION,
            "global-semantic-reconciliation-v143-stable-state-compound",
        )


class RequiredParticipantReconciliationTests(unittest.TestCase):
    def test_pov_pass_is_rejected_when_only_unauthorized_interior_remains(self) -> None:
        candidate_text = (
            "Marco wondered whether the monk had recognized him, and privately feared "
            "what the answer might mean."
        )
        pov_contract = {
            "configured": True,
            "pov_type": "third_person_omniscient",
            "interior_access": "multiple_authorized_characters",
            "character_refs": [{"record_id": "char_luca", "label": "Luca"}],
        }
        rule = {
            "rule_id": "chapter.execution.pov_contract",
            "rule_type": "POV_CONTRACT",
            "instruction": "Confirm the current prose follows the configured POV contract.",
            "parameters": pov_contract,
            "grounding_contract": {"pov_contract": pov_contract},
        }
        output = json.dumps({
            "schema_version": "italus_semantic_verdict_v1",
            "verdicts": [{
                "rule_id": rule["rule_id"],
                "verdict": "PASS",
                "local_classification": "COMPLIANT",
                "rationale": "No unauthorized viewpoint was found.",
                "evidence_ids": ["E1"],
            }],
        })

        result = semantic_execution.validate_provider_verdicts(
            output,
            requested_rules=[rule],
            candidate_text=candidate_text,
            evidence_catalog=[{"evidence_id": "E1", "excerpt": candidate_text}],
            trust_application_reconciliation=True,
        )[0]

        self.assertEqual(result["verdict"], "FAIL", result)
        self.assertEqual(result["local_classification"], "VIOLATION")
        self.assertEqual(result["evidence_excerpts"], [candidate_text])

    def test_pov_pass_remains_valid_for_authorized_interior(self) -> None:
        candidate_text = "Luca wondered whether the monk had recognized him."
        pov_contract = {
            "configured": True,
            "pov_type": "third_person_omniscient",
            "character_refs": [{"record_id": "char_luca", "label": "Luca"}],
        }
        rule = {
            "rule_id": "chapter.execution.pov_contract",
            "rule_type": "POV_CONTRACT",
            "instruction": "Confirm the current prose follows the configured POV contract.",
            "parameters": pov_contract,
            "grounding_contract": {
                "pov_contract": pov_contract,
                "authorized_interior_presentations": ["Luca"],
            },
        }
        output = json.dumps({
            "schema_version": "italus_semantic_verdict_v1",
            "verdicts": [{
                "rule_id": rule["rule_id"],
                "verdict": "PASS",
                "local_classification": "COMPLIANT",
                "rationale": "Interior access remains with Luca.",
                "evidence_ids": ["E1"],
            }],
        })

        result = semantic_execution.validate_provider_verdicts(
            output,
            requested_rules=[rule],
            candidate_text=candidate_text,
            evidence_catalog=[{"evidence_id": "E1", "excerpt": candidate_text}],
            trust_application_reconciliation=True,
        )[0]

        self.assertEqual(result["verdict"], "PASS", result)

    def test_named_kickoff_subject_is_compiled_from_required_participants(self) -> None:
        instruction = "Keep the opening in Luca's present experience."
        validation = {
            "candidate": {"text": "Roadside news reached Marco."},
            "validator_context": {},
            "semantic_authority": {
                "available": True,
                "typed_authorized_facts": {"claims": []},
                "chapter_execution_contract": {
                    "required_participant_refs": [{
                        "record_id": "char_luca",
                        "label": "Luca",
                    }],
                },
                "chapter_narrative_source": {},
                "story_controls": [],
            },
            "content_rules": [{
                "rule_id": "chapter.kickoff.test",
                "rule_type": "CHAPTER_KICKOFF_REQUIREMENT",
                "evaluation_mode": "MANUAL",
                "status": "UNKNOWN",
                "instruction": instruction,
                "parameters": {},
                "details": {},
            }],
        }

        rule = semantic_execution.build_semantic_provider_input(
            validation,
            include_local_resolved=True,
        )["rules"][0]
        clause = rule["grounding_contract"]["clauses"][0]

        self.assertEqual(clause["required_subject_labels"], ["Luca"])
        self.assertEqual(clause["subject_entity_ids"], ["char_luca"])

    def test_required_content_cannot_pass_when_its_named_subject_is_absent(self) -> None:
        candidate_text = "Roadside news reached Marco before he rounded the bend."
        rule = {
            "rule_id": "chapter.kickoff.test",
            "rule_type": "CHAPTER_KICKOFF_REQUIREMENT",
            "instruction": "Keep the opening in Luca's present experience.",
            "grounding_contract": {
                "clauses": [{
                    "clause_id": "generation_kickoff",
                    "kind": "required_content",
                    "label": "Keep the opening in Luca's present experience.",
                    "required_subject_labels": ["Luca"],
                    "subject_entity_ids": ["char_luca"],
                }],
            },
        }
        output = json.dumps({
            "schema_version": "italus_semantic_verdict_v1",
            "verdicts": [{
                "rule_id": rule["rule_id"],
                "verdict": "PASS",
                "local_classification": "PRESENT",
                "rationale": "Roadside news opens the scene.",
                "evidence_ids": ["E1"],
                "clause_results": [{
                    "assertion_id": f"{rule['rule_id']}:generation_kickoff",
                    "clause_id": "generation_kickoff",
                    "verdict": "PASS",
                    "rationale": "Roadside news opens the scene.",
                    "evidence_ids": ["E1"],
                }],
            }],
        })

        result = semantic_execution.validate_provider_verdicts(
            output,
            requested_rules=[rule],
            candidate_text=candidate_text,
            evidence_catalog=[{"evidence_id": "E1", "excerpt": candidate_text}],
            trust_application_reconciliation=True,
        )[0]

        self.assertEqual(result["verdict"], "FAIL", result)
        self.assertEqual(result["local_classification"], "ABSENT")
        self.assertEqual(
            result["clause_results"][0]["reconciliation_source"],
            "deterministic_required_subject_absence",
        )

    def test_unrelated_exact_evidence_cannot_satisfy_required_participant(self) -> None:
        candidate_text = (
            "Marco listened while the monk described King Charles to the crowd. "
            "Both knees were patched with coarse thread."
        )
        rule = {
            "rule_id": "chapter.execution.required_participants",
            "rule_type": "REQUIRED_PARTICIPANTS",
            "instruction": "Confirm every required participant appears in the chapter.",
            "grounding_contract": {
                "clauses": [{
                    "clause_id": "char_luca",
                    "entity_id": "char_luca",
                    "kind": "required_presence",
                    "label": "Luca",
                    "authorized_presentations": ["Luca", "shepherd boy"],
                    "literal_label_required": False,
                }],
            },
        }
        unrelated_evidence = "the monk described King Charles to the crowd."
        output = json.dumps({
            "schema_version": "italus_semantic_verdict_v1",
            "verdicts": [{
                "rule_id": rule["rule_id"],
                "verdict": "PASS",
                "local_classification": "PRESENT",
                "rationale": "The monk identifies King Charles.",
                "evidence_ids": ["E1"],
                "clause_results": [{
                    "assertion_id": f"{rule['rule_id']}:char_luca",
                    "clause_id": "char_luca",
                    "verdict": "PASS",
                    "rationale": "The monk identifies King Charles.",
                    "evidence_ids": ["E1"],
                }],
            }],
        })

        result = semantic_execution.validate_provider_verdicts(
            output,
            requested_rules=[rule],
            candidate_text=candidate_text,
            evidence_catalog=[{"evidence_id": "E1", "excerpt": unrelated_evidence}],
            trust_application_reconciliation=True,
        )[0]

        self.assertEqual(result["verdict"], "FAIL", result)
        self.assertEqual(result["local_classification"], "ABSENT")
        self.assertEqual(
            result["clause_results"][0]["reconciliation_source"],
            "deterministic_required_entity_absence",
        )

    def test_exact_authorized_identity_evidence_can_satisfy_required_participant(self) -> None:
        candidate_text = "The shepherd boy crossed the ridge before sunrise."
        rule = {
            "rule_id": "chapter.execution.required_participants",
            "rule_type": "REQUIRED_PARTICIPANTS",
            "instruction": "Confirm every required participant appears in the chapter.",
            "grounding_contract": {
                "clauses": [{
                    "clause_id": "char_luca",
                    "entity_id": "char_luca",
                    "kind": "required_presence",
                    "label": "Luca",
                    "authorized_presentations": ["Luca", "shepherd boy"],
                    "literal_label_required": False,
                }],
            },
        }
        output = json.dumps({
            "schema_version": "italus_semantic_verdict_v1",
            "verdicts": [{
                "rule_id": rule["rule_id"],
                "verdict": "PASS",
                "local_classification": "PRESENT",
                "rationale": "The shepherd boy is present in the scene.",
                "evidence_ids": ["E1"],
                "clause_results": [{
                    "assertion_id": f"{rule['rule_id']}:char_luca",
                    "clause_id": "char_luca",
                    "verdict": "PASS",
                    "rationale": "The shepherd boy is present in the scene.",
                    "evidence_ids": ["E1"],
                }],
            }],
        })

        result = semantic_execution.validate_provider_verdicts(
            output,
            requested_rules=[rule],
            candidate_text=candidate_text,
            evidence_catalog=[{"evidence_id": "E1", "excerpt": candidate_text}],
            trust_application_reconciliation=True,
        )[0]

        self.assertEqual(result["verdict"], "PASS", result)
        self.assertEqual(
            result["clause_results"][0]["reconciliation_source"],
            "semantic_authorized_entity_identity",
        )

    def test_pdf_wrapped_restriction_is_saved_as_one_rule(self) -> None:
        restrictions = chapter_plan_service._normalize_restriction_list(
            [
                "Keep the date and public outcome fixed. Give the on-page witnesses only information that could reach them by the",
                "chosen scene.",
                "Do not advance the next scheduled reveal.",
            ]
        )

        self.assertEqual(
            restrictions,
            [
                "Keep the date and public outcome fixed. Give the on-page witnesses only information that could reach them by the chosen scene.",
                "Do not advance the next scheduled reveal.",
            ],
        )

    def test_deliberate_short_restrictions_remain_separate(self) -> None:
        self.assertEqual(
            chapter_plan_service._normalize_restriction_list(["No speech", "No telepathy"]),
            ["No speech", "No telepathy"],
        )

    def test_uncompiled_fragment_cannot_become_a_prohibition(self) -> None:
        candidate_text = "The travelers gathered in the chosen scene before noon."
        validation = {
            "project_id": "nonexistent-test-project",
            "candidate": {"text": candidate_text},
            "validator_context": {},
            "semantic_authority": {
                "available": True,
                "typed_authorized_facts": {"claims": []},
                "chapter_execution_contract": {},
                "chapter_narrative_source": {},
                "story_controls": [],
            },
            "content_rules": [{
                "rule_id": "chapter.restriction.fragment",
                "rule_type": "CHAPTER_RESTRICTION",
                "source_type": "CHAPTER_PLAN",
                "evaluation_mode": "MANUAL",
                "status": "UNKNOWN",
                "instruction": "chosen scene.",
                "parameters": {},
                "details": {},
            }],
        }

        provider_input = semantic_execution.build_semantic_provider_input(
            validation,
            include_local_resolved=True,
        )
        contract = provider_input["rules"][0]["grounding_contract"]

        self.assertEqual(contract["compilation_status"], "REVIEW_REQUIRED")
        self.assertEqual(contract["clauses"][0]["kind"], "qualitative_policy")
        self.assertTrue(contract["clauses"][0]["requires_author_review"])

        rule = provider_input["rules"][0]
        result = semantic_execution.validate_provider_verdicts(
            json.dumps({
                "schema_version": "italus_semantic_verdict_v1",
                "verdicts": [{
                    "rule_id": rule["rule_id"],
                    "verdict": "FAIL",
                    "local_classification": "VIOLATION",
                    "rationale": "The passage contains the chosen scene.",
                    "evidence_ids": ["E1"],
                    "clause_results": [{
                        "clause_id": "uncompiled_policy_review",
                        "verdict": "FAIL",
                        "rationale": "The passage contains the chosen scene.",
                        "evidence_ids": ["E1"],
                    }],
                }],
            }),
            requested_rules=[rule],
            candidate_text=candidate_text,
            evidence_catalog=[{"evidence_id": "E1", "excerpt": candidate_text}],
            trust_application_reconciliation=True,
        )[0]

        self.assertEqual(result["verdict"], "UNKNOWN", result)

    def test_qualitative_adjective_is_not_inferred_as_a_governed_entity(self) -> None:
        instruction = (
            "Preserve fixed historical outcomes and give characters only knowledge "
            "available through the selected scene."
        )
        validation = {
            "project_id": "nonexistent-test-project",
            "candidate": {"text": "Roadside news reached Luca through a messenger."},
            "validator_context": {},
            "semantic_authority": {
                "available": True,
                "typed_authorized_facts": {"claims": []},
                "chapter_execution_contract": {},
                "chapter_narrative_source": {},
                "story_controls": [],
            },
            "content_rules": [{
                "rule_id": "chapter.restriction.scene_knowledge",
                "rule_type": "CHAPTER_RESTRICTION",
                "source_type": "CHAPTER_PLAN",
                "evaluation_mode": "MANUAL",
                "status": "UNKNOWN",
                "instruction": instruction,
                "parameters": {},
                "details": {},
            }],
        }

        provider_input = semantic_execution.build_semantic_provider_input(
            validation,
            include_local_resolved=True,
        )
        contract = provider_input["rules"][0]["grounding_contract"]

        self.assertEqual(contract["clauses"][0]["kind"], "qualitative_policy")
        self.assertFalse(any(
            str(entity.get("record_id") or "") == "rule_subject:fixed"
            for entity in contract.get("closed_entity_map") or []
        ))
        self.assertNotIn("fixed", contract["clauses"][0].get("subject_labels") or [])

    def test_forbidden_future_rule_type_compiles_noun_phrase_as_prohibition(self) -> None:
        candidate_text = "Farovald would later use the cover name Brother Aurelian."
        validation = {
            "project_id": "nonexistent-test-project",
            "candidate": {"text": candidate_text},
            "validator_context": {},
            "semantic_authority": {
                "available": True,
                "typed_authorized_facts": {"claims": []},
                "chapter_execution_contract": {},
                "chapter_narrative_source": {},
                "story_controls": [],
            },
            "content_rules": [{
                "rule_id": "reveal.forbidden_future.cover",
                "rule_type": "FORBIDDEN_FUTURE_KNOWLEDGE",
                "source_type": "CHAPTER_PLAN",
                "evaluation_mode": "MANUAL",
                "status": "UNKNOWN",
                "instruction": "Farovald's later cover identities and later-book interventions.",
                "parameters": {},
                "details": {},
            }],
        }

        provider_input = semantic_execution.build_semantic_provider_input(
            validation,
            include_local_resolved=True,
        )
        contract = provider_input["rules"][0]["grounding_contract"]

        self.assertEqual("COMPILED", contract["compilation_status"])
        self.assertEqual("forbidden_absence", contract["clauses"][0]["kind"])
        self.assertIn("later cover identities", contract["clauses"][0]["label"])


class WordCountRepairTests(unittest.TestCase):
    def test_editorial_hard_punctuation_failure_gets_single_bounded_repair(self) -> None:
        outputs = iter(
            [
                "Italus spoke softly to Luca.",
                "Italus remained still: Luca watched: goats grazed: wind faded: morning passed.",
                "Italus remained still. Luca watched. Goats grazed. Wind faded. Morning passed.",
            ]
        )
        calls: list[dict[str, object]] = []

        def executor(**kwargs):
            calls.append(dict(kwargs))
            return {
                "output_text": next(outputs),
                "stop_reason": "end_turn",
                "provider_status": "completed",
            }

        metrics = {
            name: dict(contract)
            for name, contract in prose_rulebook_service.QUANTITATIVE_METRICS.items()
            if name in prose_rulebook_service.DETERMINISTIC_METRICS
        }
        metrics["word_count"] = {"minimum": 1}
        result = two_pass_editorial_service.execute_two_pass(
            executor=executor,
            provider_id="test_provider",
            model_id="test_model",
            system_text="Obey the supplied rules.",
            composition_prompt_text="{}",
            max_output_tokens=1000,
            api_key="test",
            timeout_seconds=10,
            hard_prose_metrics=metrics,
            target_output={"word_count_contract": {"minimum_words": 1}},
            validation_rules=[
                {
                    "rule_id": "chapter.restriction.test",
                    "rule_type": "CHAPTER_RESTRICTION",
                    "source_type": "CHAPTER_PLAN",
                    "evaluation_mode": "MANUAL",
                    "instruction": "Keep Italus biological and non-linguistic. No speech.",
                }
            ],
        )

        self.assertTrue(result["correction_manifest"]["rule_specific_corrections"])
        self.assertEqual(len(calls), 3)
        self.assertIn("colons", result["bounded_repair"]["repair_reasons"])
        self.assertEqual(result["final_selection"]["selected_pass"], "bounded_repair")
        self.assertEqual(result["final_selection"]["reason"], "bounded_repair_accepted")
        self.assertTrue(result["bounded_repair_quality_gate"]["passed"])
        self.assertIn("colons", str(calls[2]["prompt_text"]))

    def test_word_count_only_failure_repairs_even_with_rule_specific_corrections(self) -> None:
        outputs = iter(
            [
                "Italus spoke softly to Luca now.",
                "Italus remained beside Luca through the quiet morning.",
                "Italus remained beside Luca through the quiet morning while the valley slowly awakened below them.",
            ]
        )
        calls: list[dict[str, object]] = []

        def executor(**kwargs):
            calls.append(dict(kwargs))
            return {
                "output_text": next(outputs),
                "stop_reason": "end_turn",
                "provider_status": "completed",
            }

        metrics = {
            name: dict(contract)
            for name, contract in prose_rulebook_service.QUANTITATIVE_METRICS.items()
            if name in prose_rulebook_service.DETERMINISTIC_METRICS
        }
        metrics["word_count"] = {"minimum": 10}
        result = two_pass_editorial_service.execute_two_pass(
            executor=executor,
            provider_id="test_provider",
            model_id="test_model",
            system_text="Obey the supplied rules.",
            composition_prompt_text="{}",
            max_output_tokens=1000,
            api_key="test",
            timeout_seconds=10,
            hard_prose_metrics=metrics,
            target_output={"word_count_contract": {"minimum_words": 10, "preferred_maximum_words": 20}},
            validation_rules=[
                {
                    "rule_id": "chapter.restriction.test",
                    "rule_type": "CHAPTER_RESTRICTION",
                    "source_type": "CHAPTER_PLAN",
                    "evaluation_mode": "MANUAL",
                    "instruction": "Keep Italus biological and non-linguistic. No speech, telepathy, prophecy, or remote vision.",
                }
            ],
        )

        self.assertTrue(result["correction_manifest"]["rule_specific_corrections"])
        self.assertEqual(len(calls), 3)
        self.assertEqual(result["final_selection"]["selected_pass"], "word_count_repair")
        self.assertEqual(result["final_selection"]["reason"], "word_count_repair_accepted")
        self.assertTrue(result["word_count_repair_quality_gate"]["passed"])

    def test_simile_limit_triggers_single_bounded_repair(self) -> None:
        excessive = " ".join(
            f"The stone {index} shone like a bell in rain."
            for index in range(1, 14)
        )
        compliant = " ".join(
            f"The stone {index} shone like a bell in rain."
            for index in range(1, 13)
        )
        outputs = iter([excessive, excessive, compliant])
        calls: list[dict[str, object]] = []

        def executor(**kwargs):
            calls.append(dict(kwargs))
            return {
                "output_text": next(outputs),
                "stop_reason": "end_turn",
                "provider_status": "completed",
            }

        metrics = {
            name: dict(contract)
            for name, contract in prose_rulebook_service.QUANTITATIVE_METRICS.items()
            if name in prose_rulebook_service.DETERMINISTIC_METRICS
        }
        metrics["word_count"] = {"minimum": 1}
        result = two_pass_editorial_service.execute_two_pass(
            executor=executor,
            provider_id="test_provider",
            model_id="test_model",
            system_text="Obey the supplied rules.",
            composition_prompt_text="{}",
            max_output_tokens=1000,
            api_key="test",
            timeout_seconds=10,
            hard_prose_metrics=metrics,
            target_output={"word_count_contract": {"minimum_words": 1}},
            validation_rules=[{
                "rule_id": "prose.similes.hard_maximum",
                "rule_type": "PROSE_HEURISTIC_METRIC",
                "evaluation_mode": "MANUAL",
                "instruction": "Confirm the current prose satisfies the rulebook simile limit.",
                "parameters": {"metric": "similes", "contract": {"hard_maximum": 12}},
            }],
        )

        self.assertEqual(len(calls), 3)
        self.assertIn("simile_limit", result["bounded_repair"]["repair_reasons"])
        self.assertEqual(result["final_selection"]["selected_pass"], "bounded_repair")
        self.assertEqual(result["final_selection"]["reason"], "bounded_repair_accepted")
        self.assertEqual(result["bounded_repair_quality_gate"]["simile_screen"]["candidate_count"], 12)
        self.assertIn('"hard_maximum":12', str(calls[2]["prompt_text"]))
        self.assertIn('"minimum_new_words_to_insert":0', str(calls[2]["prompt_text"]))
        self.assertIn("reduce figurative comparisons", str(calls[2]["prompt_text"]).lower())

    def test_simile_compliant_editorial_does_not_add_provider_call(self) -> None:
        compliant = " ".join(
            f"The stone {index} shone like a bell in rain."
            for index in range(1, 13)
        )
        outputs = iter([compliant, compliant])
        calls: list[dict[str, object]] = []

        def executor(**kwargs):
            calls.append(dict(kwargs))
            return {
                "output_text": next(outputs),
                "stop_reason": "end_turn",
                "provider_status": "completed",
            }

        metrics = {
            name: dict(contract)
            for name, contract in prose_rulebook_service.QUANTITATIVE_METRICS.items()
            if name in prose_rulebook_service.DETERMINISTIC_METRICS
        }
        metrics["word_count"] = {"minimum": 1}
        result = two_pass_editorial_service.execute_two_pass(
            executor=executor,
            provider_id="test_provider",
            model_id="test_model",
            system_text="Obey the supplied rules.",
            composition_prompt_text="{}",
            max_output_tokens=1000,
            api_key="test",
            timeout_seconds=10,
            hard_prose_metrics=metrics,
            target_output={"word_count_contract": {"minimum_words": 1}},
            validation_rules=[{
                "rule_id": "prose.similes.hard_maximum",
                "rule_type": "PROSE_HEURISTIC_METRIC",
                "evaluation_mode": "MANUAL",
                "instruction": "Confirm the current prose satisfies the rulebook simile limit.",
                "parameters": {"metric": "similes", "contract": {"hard_maximum": 12}},
            }],
        )

        self.assertEqual(len(calls), 2)
        self.assertEqual(result["final_selection"]["selected_pass"], "editorial")
        self.assertFalse(result["bounded_repair"]["automatic_call_started"])


class SimileReconciliationTests(unittest.TestCase):
    def _rule(self, excerpt: str) -> dict[str, object]:
        return {
            "rule_id": "prose.similes.hard_maximum",
            "rule_type": "PROSE_HEURISTIC_METRIC",
            "instruction": "Confirm the current prose satisfies the rulebook simile limit.",
            "parameters": {"metric": "similes", "contract": {"hard_maximum": 12}},
            "grounding_contract": {
                "metric": "similes",
                "hard_maximum": 12,
                "clauses": [
                    {
                        "clause_id": "simile_candidate_1",
                        "kind": "simile_candidate",
                        "label": excerpt,
                        "literal_label_required": True,
                    }
                ],
            },
        }

    def test_temporal_as_construction_cannot_reenter_pipeline_as_confirmed_simile(self) -> None:
        excerpt = "I carry the request south as I was asked to carry it, for as long as my legs hold out under me."
        rule = self._rule(excerpt)
        translated = local_semantic.translate_local_classification_output(
            json.dumps(
                {
                    "classification": "SIMILE",
                    "rationale": "The sentence makes a figurative comparison.",
                    "evidence_ids": ["E1"],
                }
            ),
            requested_rules=[rule],
            candidate_text=excerpt,
            evidence_catalog=[{"evidence_id": "E1", "excerpt": excerpt}],
        )
        translated_payload = json.loads(translated)
        translated_clause = translated_payload["verdicts"][0]["clause_results"][0]

        self.assertEqual(translated_clause["classification"], "NOT_SIMILE")
        self.assertEqual(translated_clause["verdict"], "FAIL")

        reconciled = semantic_execution.validate_provider_verdicts(
            translated,
            requested_rules=[rule],
            candidate_text=excerpt,
            evidence_catalog=[{"evidence_id": "E1", "excerpt": excerpt}],
            trust_application_reconciliation=True,
        )
        self.assertEqual(reconciled[0]["verdict"], "PASS")
        self.assertEqual(reconciled[0]["clause_results"][0]["classification"], "NOT_SIMILE")
        self.assertEqual(reconciled[0]["clause_results"][0]["verdict"], "FAIL")

    def test_distance_and_equality_constructions_are_not_confirmed_similes(self) -> None:
        excerpts = [
            "Will you come as far as the chapel before noon?",
            "If that were true, the mountain had not been as empty as he believed.",
            "The road was just as long as Luca remembered.",
        ]
        for excerpt in excerpts:
            with self.subTest(excerpt=excerpt):
                rule = self._rule(excerpt)
                translated = json.loads(
                    local_semantic.translate_local_classification_output(
                        json.dumps(
                            {
                                "classification": "SIMILE",
                                "rationale": "The sentence makes a figurative comparison.",
                                "evidence_ids": ["E1"],
                            }
                        ),
                        requested_rules=[rule],
                        candidate_text=excerpt,
                        evidence_catalog=[{"evidence_id": "E1", "excerpt": excerpt}],
                    )
                )
                clause = translated["verdicts"][0]["clause_results"][0]
                self.assertEqual(clause["classification"], "NOT_SIMILE")
                self.assertEqual(clause["verdict"], "FAIL")

    def test_literal_hypothetical_and_idiomatic_markers_are_not_counted_as_similes(self) -> None:
        excerpts = [
            "He had knelt that morning with his fingers pressed into ground exactly like that.",
            "A traveler like that would remember the road.",
            "He turned away without looking as though he were fleeing.",
            "The monk nodded as though this were the expected answer.",
            "As if we did not have enough kings and dukes already.",
            "The soil looked as though something had disturbed it only hours earlier.",
        ]
        for excerpt in excerpts:
            with self.subTest(excerpt=excerpt):
                rule = self._rule(excerpt)
                translated = json.loads(
                    local_semantic.translate_local_classification_output(
                        json.dumps(
                            {
                                "classification": "SIMILE",
                                "rationale": "The sentence makes a figurative comparison.",
                                "evidence_ids": ["E1"],
                            }
                        ),
                        requested_rules=[rule],
                        candidate_text=excerpt,
                        evidence_catalog=[{"evidence_id": "E1", "excerpt": excerpt}],
                    )
                )
                clause = translated["verdicts"][0]["clause_results"][0]
                self.assertEqual(clause["classification"], "NOT_SIMILE")
                self.assertEqual(clause["verdict"], "FAIL")

    def test_explicit_cross_domain_comparisons_remain_confirmed_similes(self) -> None:
        excerpts = [
            "His staff stood like a stake driven into the earth.",
            "Fear settled over the household like a second blanket.",
            "The heavy roots crossed like folded arms.",
            "The soil folded back like earth lifted by a slow-rising plowshare.",
            "The figures near the walls were small as ants.",
        ]
        for excerpt in excerpts:
            with self.subTest(excerpt=excerpt):
                rule = self._rule(excerpt)
                translated = json.loads(
                    local_semantic.translate_local_classification_output(
                        json.dumps(
                            {
                                "classification": "SIMILE",
                                "rationale": "The sentence compares one concrete image to another.",
                                "evidence_ids": ["E1"],
                            }
                        ),
                        requested_rules=[rule],
                        candidate_text=excerpt,
                        evidence_catalog=[{"evidence_id": "E1", "excerpt": excerpt}],
                    )
                )
                clause = translated["verdicts"][0]["clause_results"][0]
                self.assertEqual(clause["classification"], "SIMILE")
                self.assertEqual(clause["verdict"], "PASS")


class QualitativeReviewReconciliationTests(unittest.TestCase):
    def _rule(self) -> dict[str, object]:
        return {
            "rule_id": "chapter.restriction.scene_knowledge",
            "rule_type": "CHAPTER_RESTRICTION",
            "instruction": (
                "Keep the date and public outcome fixed. Give the on-page witnesses "
                "only information that could reach them by the chosen scene."
            ),
            "grounding_contract": {
                "compilation_status": "REVIEW_REQUIRED",
                "clauses": [{
                    "clause_id": "uncompiled_policy_review",
                    "kind": "qualitative_policy",
                    "label": (
                        "Keep the date and public outcome fixed. Give the on-page witnesses "
                        "only information that could reach them by the chosen scene."
                    ),
                    "requires_author_review": True,
                }],
            },
        }

    def test_compliant_qualitative_reading_is_not_forced_to_review(self) -> None:
        excerpt = "The monk repeated only the roadside news that had reached the valley."
        translated = json.loads(
            local_semantic.translate_local_classification_output(
                json.dumps({
                    "classification": "COMPLIANT",
                    "rationale": "The witnesses receive only scene-available information.",
                    "evidence_ids": ["E1"],
                    "clause_results": [{
                        "clause_id": "uncompiled_policy_review",
                        "classification": "COMPLIANT",
                        "evidence_ids": ["E1"],
                    }],
                }),
                requested_rules=[self._rule()],
                candidate_text=excerpt,
                evidence_catalog=[{"evidence_id": "E1", "excerpt": excerpt}],
            )
        )

        verdict = translated["verdicts"][0]
        self.assertEqual(verdict["verdict"], "PASS")
        self.assertEqual(verdict["clause_results"][0]["verdict"], "PASS")

    def test_uncompiled_qualitative_violation_remains_author_review(self) -> None:
        excerpt = "The witness recited a secret outcome that had not yet happened."
        translated = json.loads(
            local_semantic.translate_local_classification_output(
                json.dumps({
                    "classification": "VIOLATION",
                    "rationale": "The witness states unavailable future information.",
                    "evidence_ids": ["E1"],
                    "clause_results": [{
                        "clause_id": "uncompiled_policy_review",
                        "classification": "VIOLATION",
                        "evidence_ids": ["E1"],
                    }],
                }),
                requested_rules=[self._rule()],
                candidate_text=excerpt,
                evidence_catalog=[{"evidence_id": "E1", "excerpt": excerpt}],
            )
        )

        verdict = translated["verdicts"][0]
        self.assertEqual(verdict["verdict"], "UNKNOWN")
        self.assertEqual(verdict["clause_results"][0]["verdict"], "UNKNOWN")


class LocationContinuityReconciliationTests(unittest.TestCase):
    @staticmethod
    def _ordered_clauses() -> list[dict]:
        return [
            {
                "clause_id": "calabria",
                "entity_id": "calabria",
                "kind": "required_presence",
                "label": "Calabria uplands",
                "authorized_presentations": [],
            },
            {
                "clause_id": "road",
                "entity_id": "road",
                "kind": "required_presence",
                "label": "market road",
                "authorized_presentations": [],
            },
        ]

    @staticmethod
    def _ordered_policy(*, destination: bool = False) -> dict:
        return {
            "mode": "multiple_parent_explicit_transitions",
            "paths": [{
                "path_id": "main",
                "stages": [
                    {"location_ref": "calabria", "role": "depart_from", "ordinal": 1},
                    {"location_ref": "road", "role": "end_here", "ordinal": 2},
                ],
            }],
            "destination_locations": (
                [{"location_ref": "rome", "label": "Rome", "status": "not_reached"}]
                if destination else []
            ),
        }

    def test_ordered_flow_requires_presence_not_a_future_mention(self) -> None:
        resolved = local_semantic._resolve_location_continuity(
            self._ordered_clauses(),
            "Luca left the Calabria uplands and followed the path toward the market road.",
            previous_accepted_text="",
            location_scope_policy=self._ordered_policy(),
        )
        self.assertEqual(resolved["verdict"], "FAIL")
        self.assertEqual(
            resolved["reconciliation_source"],
            "current_exact_ordered_location_stage_missing",
        )
        self.assertIn("end here", resolved["rationale"])

    def test_ordered_flow_fails_when_end_location_is_only_referenced(self) -> None:
        resolved = local_semantic._resolve_location_continuity(
            self._ordered_clauses(),
            (
                "Luca left the Calabria uplands at dawn. An old shepherd told "
                "him stories about the market road, but Luca stayed on the ridge."
            ),
            previous_accepted_text="",
            location_scope_policy=self._ordered_policy(),
        )
        self.assertEqual(resolved["verdict"], "FAIL")
        self.assertEqual(
            resolved["reconciliation_source"],
            "current_exact_ordered_location_stage_missing",
        )

    def test_ordered_flow_passes_exact_departure_then_arrival(self) -> None:
        resolved = local_semantic._resolve_location_continuity(
            self._ordered_clauses(),
            "Luca left the Calabria uplands at dawn. By noon he reached market road.",
            previous_accepted_text="",
            location_scope_policy=self._ordered_policy(),
        )
        self.assertEqual(resolved["verdict"], "PASS")
        self.assertEqual(resolved["reconciliation_source"], "current_exact_ordered_location_flow")

    def test_ordered_flow_fails_when_not_reached_destination_is_reached(self) -> None:
        resolved = local_semantic._resolve_location_continuity(
            self._ordered_clauses(),
            "Luca left the Calabria uplands. He reached market road, then entered Rome before dusk.",
            previous_accepted_text="",
            location_scope_policy=self._ordered_policy(destination=True),
        )
        self.assertEqual(resolved["verdict"], "FAIL")
        self.assertEqual(
            resolved["reconciliation_source"],
            "current_exact_forbidden_destination_arrival",
        )

    def test_ordered_flow_allows_not_reached_destination_as_reference(self) -> None:
        resolved = local_semantic._resolve_location_continuity(
            self._ordered_clauses(),
            "Luca left the Calabria uplands. He reached market road. Rome remained days ahead.",
            previous_accepted_text="",
            location_scope_policy=self._ordered_policy(destination=True),
        )
        self.assertEqual(resolved["verdict"], "PASS")

    def test_ordered_flow_rejects_out_of_order_locations_in_one_paragraph(self) -> None:
        resolved = local_semantic._resolve_location_continuity(
            self._ordered_clauses(),
            "Luca stood in market road. He then left the Calabria uplands.",
            previous_accepted_text="",
            location_scope_policy=self._ordered_policy(),
        )
        self.assertEqual(resolved["verdict"], "FAIL")
        self.assertEqual(resolved["reconciliation_source"], "current_exact_location_order_conflict")

    def test_ordered_flow_requires_chapter_local_stop(self) -> None:
        policy = self._ordered_policy()
        policy["paths"][0]["stages"].insert(1, {
            "chapter_local_label": "Roadside shrine",
            "parent_location_ref": "calabria",
            "role": "stop_here",
            "ordinal": 2,
        })
        policy["paths"][0]["stages"][2]["ordinal"] = 3
        resolved = local_semantic._resolve_location_continuity(
            self._ordered_clauses(),
            "Luca left the Calabria uplands. He reached market road.",
            previous_accepted_text="",
            location_scope_policy=policy,
        )
        self.assertEqual(resolved["verdict"], "FAIL")
        self.assertIn("Roadside shrine", resolved["rationale"])

    def test_parallel_paths_bind_locations_to_their_travelers(self) -> None:
        clauses = [
            {"clause_id": "road", "entity_id": "road", "kind": "required_presence", "label": "market road", "authorized_presentations": []},
            {"clause_id": "grove", "entity_id": "grove", "kind": "required_presence", "label": "olive grove", "authorized_presentations": []},
        ]
        policy = {
            "mode": "multiple_parent_explicit_transitions",
            "paths": [
                {"path_id": "luca", "traveler_refs": ["luca"], "traveler_presentations": ["Luca"], "stages": [{"location_ref": "road", "role": "end_here", "ordinal": 1}]},
                {"path_id": "farovald", "traveler_refs": ["farovald"], "traveler_presentations": ["Farovald"], "stages": [{"location_ref": "grove", "role": "end_here", "ordinal": 1}]},
            ],
        }
        resolved = local_semantic._resolve_location_continuity(
            clauses,
            "Farovald stood on market road. Luca remained in the olive grove.",
            previous_accepted_text="",
            location_scope_policy=policy,
        )
        self.assertEqual(resolved["verdict"], "FAIL")
        self.assertEqual(resolved["reconciliation_source"], "current_exact_ordered_location_stage_missing")

    def test_repeated_location_route_uses_distinct_occurrences(self) -> None:
        clauses = [
            {"clause_id": "pollino", "entity_id": "pollino", "kind": "required_presence", "label": "Pollino", "authorized_presentations": []},
            {"clause_id": "rome", "entity_id": "rome", "kind": "required_presence", "label": "Rome", "authorized_presentations": []},
        ]
        policy = {
            "mode": "multiple_parent_explicit_transitions",
            "paths": [{"path_id": "main", "traveler_presentations": ["Luca"], "stages": [
                {"location_ref": "pollino", "role": "depart_from", "ordinal": 1},
                {"location_ref": "rome", "role": "arrive_here", "ordinal": 2},
                {"location_ref": "pollino", "role": "end_here", "ordinal": 3},
            ]}],
        }
        resolved = local_semantic._resolve_location_continuity(
            clauses,
            "Luca left Pollino. He reached Rome. At dusk Luca returned to Pollino.",
            previous_accepted_text="",
            location_scope_policy=policy,
        )
        self.assertEqual(resolved["verdict"], "PASS")

    def test_separate_scenes_rejects_locations_that_are_only_referenced(self) -> None:
        resolved = local_semantic._resolve_location_continuity(
            self._ordered_clauses(),
            "Luca stayed in his village and heard old stories about the Calabria uplands and market road.",
            previous_accepted_text="",
            location_scope_policy={"mode": "multiple_parent_presence_without_inferred_order", "separate_scenes": True},
        )
        self.assertEqual(resolved["verdict"], "FAIL")
        self.assertEqual(resolved["reconciliation_source"], "current_exact_separate_scene_missing")

    def test_separate_scenes_rejects_two_locations_in_one_scene_paragraph(self) -> None:
        resolved = local_semantic._resolve_location_continuity(
            self._ordered_clauses(),
            (
                "Luca stood in the Calabria uplands while Farovald waited on the "
                "market road in the same uninterrupted scene paragraph."
            ),
            previous_accepted_text="",
            location_scope_policy={"mode": "multiple_parent_presence_without_inferred_order", "separate_scenes": True},
        )
        self.assertEqual(resolved["verdict"], "FAIL")
        self.assertEqual(resolved["reconciliation_source"], "current_exact_separate_scene_overlap")

    def test_separate_scenes_accepts_distinct_on_page_scene_paragraphs(self) -> None:
        resolved = local_semantic._resolve_location_continuity(
            self._ordered_clauses(),
            (
                "Luca stood in the Calabria uplands and watched the flock.\n\n"
                "Elsewhere, Farovald waited on the market road beneath the rain."
            ),
            previous_accepted_text="",
            location_scope_policy={"mode": "multiple_parent_presence_without_inferred_order", "separate_scenes": True},
        )
        self.assertEqual(resolved["verdict"], "PASS")
        self.assertEqual(resolved["reconciliation_source"], "current_exact_separate_scene_locations")

    def test_explicit_departure_cannot_inherit_required_parent_location(self) -> None:
        clauses = [{
            "clause_id": "calabria",
            "kind": "required_presence",
            "label": "Calabria uplands",
            "authorized_presentations": [],
        }]
        candidate = (
            "Luca left Calabria behind and now stood in Rome, where the rest "
            "of the chapter took place."
        )
        prior = "Luca remained in the Calabria uplands through the previous chapter."

        resolved = local_semantic._resolve_location_continuity(
            clauses,
            candidate,
            previous_accepted_text=prior,
        )

        self.assertEqual(resolved["verdict"], "FAIL")
        self.assertEqual(resolved["reconciliation_source"], "current_exact_parent_departure")
        self.assertEqual(resolved["evidence_excerpts"], [candidate])


class SemanticCardReconciliationTests(unittest.TestCase):
    def test_single_required_event_inherits_kickoff_as_authorized_presentation(self) -> None:
        kickoff = (
            "Open with Roadside news. A monk on the road speaks of a Frankish king "
            "whose power keeps widening beyond the mountains."
        )
        validation = {
            "project_id": "nonexistent-test-project",
            "candidate": {"text": "Roadside news reached Luca before the crowd did."},
            "validator_context": {},
            "semantic_authority": {
                "available": True,
                "typed_authorized_facts": {"claims": []},
                "chapter_execution_contract": {
                    "required_event_sequence": [{
                        "event_ref": {
                            "record_id": "event_charles",
                            "label": "789 — Charlemagne consolidates Frankish power",
                        },
                        "objective": "",
                        "chapter_role": "historical_anchor",
                        "position": "opening",
                        "placement_explicit": True,
                    }],
                },
                "chapter_narrative_source": {
                    "generation_kickoff": kickoff,
                    "chapter_objective": "",
                },
                "story_controls": [],
            },
            "content_rules": [{
                "rule_id": "chapter.execution.required_event_sequence",
                "rule_type": "REQUIRED_EVENT_SEQUENCE",
                "evaluation_mode": "MANUAL",
                "status": "UNKNOWN",
                "instruction": "Confirm every required event appears.",
                "parameters": {},
                "details": {},
            }],
        }

        provider_input = semantic_execution.build_semantic_provider_input(
            validation,
            include_local_resolved=True,
        )
        clause = provider_input["rules"][0]["grounding_contract"]["clauses"][0]

        self.assertIn(kickoff, clause["authorized_presentations"])

    def test_pov_pass_is_not_downgraded_by_generic_restriction_risk(self) -> None:
        text = (
            "Within a few minutes two of the older boys trailed after him, drawn by "
            "the ordinary pull that follows any break in a quiet morning."
        )
        rule = {
            "rule_id": "chapter.execution.pov_contract",
            "rule_type": "POV_CONTRACT",
            "instruction": (
                "Confirm the current prose follows the configured POV contract, including "
                "authorized interior access and head-hopping limits."
            ),
            "candidate_risk_details": [{
                "evidence_type": "entity_aware_candidate_risk",
                "risk_category": "configured_restriction",
                "entity": "Unresolved subject",
                "matched_text": "follow follows",
                "excerpt": text,
                "start_offset": 0,
                "end_offset": len(text),
            }],
        }
        output = json.dumps({
            "schema_version": "italus_semantic_verdict_v1",
            "verdicts": [{
                "rule_id": rule["rule_id"],
                "verdict": "PASS",
                "local_classification": "COMPLIANT",
                "rationale": "No unauthorized change of viewpoint was found.",
                "evidence_ids": ["E1"],
            }],
        })

        result = semantic_execution.validate_provider_verdicts(
            output,
            requested_rules=[rule],
            candidate_text=text,
            evidence_catalog=[{"evidence_id": "E1", "excerpt": text}],
            trust_application_reconciliation=True,
        )[0]

        self.assertEqual(result["verdict"], "PASS", result)
        self.assertEqual(result["local_classification"], "COMPLIANT")
        self.assertFalse(result["author_resolution_eligible"])

    def test_other_characters_speech_cannot_leave_italus_policy_in_review(self) -> None:
        monk = (
            "A monk stood at the fork, speaking in a hoarse voice that carried over "
            "the road and the indifferent goats."
        )
        rule = {
            "rule_id": "chapter.restriction.italus_language",
            "rule_type": "CHAPTER_RESTRICTION",
            "instruction": (
                "Keep Italus's behavior biological and non-linguistic. "
                "No speech, telepathy, prophecy, or remote vision."
            ),
            "grounding_contract": {
                "closed_entity_map": [{
                    "record_id": "italus",
                    "label": "Italus",
                    "authorized_presentations": ["the old pine"],
                }],
                "clauses": [
                    {
                        "assertion_id": "chapter.restriction.italus_language:compound_required_1",
                        "clause_id": "compound_required_1",
                        "kind": "qualitative_policy",
                        "label": "Keep Italus's behavior biological and non-linguistic.",
                        "subject_labels": ["Italus", "the old pine"],
                    },
                    {
                        "assertion_id": "chapter.restriction.italus_language:compound_forbidden_1",
                        "clause_id": "compound_forbidden_1",
                        "kind": "forbidden_absence",
                        "label": "No speech, telepathy, prophecy, or remote vision.",
                        "subject_labels": ["Italus", "the old pine"],
                    },
                ],
            },
        }
        output = json.dumps({
            "schema_version": "italus_semantic_verdict_v1",
            "verdicts": [{
                "rule_id": rule["rule_id"],
                "verdict": "UNKNOWN",
                "local_classification": "REVIEW",
                "rationale": "Two readings disagreed.",
                "evidence_ids": ["E1"],
                "clause_results": [
                    {
                        "assertion_id": "chapter.restriction.italus_language:compound_required_1",
                        "clause_id": "compound_required_1",
                        "verdict": "UNKNOWN",
                        "rationale": "The monk speaks.",
                        "evidence_ids": ["E1"],
                    },
                    {
                        "assertion_id": "chapter.restriction.italus_language:compound_forbidden_1",
                        "clause_id": "compound_forbidden_1",
                        "verdict": "PASS",
                        "rationale": "No prohibited assertion about Italus was found.",
                        "evidence_ids": [],
                    },
                ],
            }],
        })

        result = semantic_execution.validate_provider_verdicts(
            output,
            requested_rules=[rule],
            candidate_text=monk,
            evidence_catalog=[{"evidence_id": "E1", "excerpt": monk}],
            trust_application_reconciliation=True,
        )[0]

        self.assertEqual(result["verdict"], "PASS", result)
        self.assertTrue(all(row["verdict"] == "PASS" for row in result["clause_results"]))
        self.assertFalse(result["author_resolution_eligible"])

    def test_subject_absence_override_does_not_depend_on_model_assertion_identity(self) -> None:
        monk = "The monk spoke quietly to the travelers beside the road."
        rule = {
            "rule_id": "chapter.restriction.italus_language",
            "rule_type": "CHAPTER_RESTRICTION",
            "instruction": "Keep Italus biological and non-linguistic.",
            "grounding_contract": {
                "clauses": [{
                    "clause_id": "policy",
                    "kind": "qualitative_policy",
                    "label": "Keep Italus biological and non-linguistic.",
                    "subject_labels": ["Italus", "the old pine"],
                }],
            },
        }
        output = json.dumps({
            "schema_version": "italus_semantic_verdict_v1",
            "verdicts": [{
                "rule_id": rule["rule_id"],
                "verdict": "UNKNOWN",
                "rationale": "The monk speaks.",
                "evidence_excerpts": [monk],
                "clause_results": [{
                    "clause_id": "policy",
                    "verdict": "UNKNOWN",
                    "rationale": "The monk speaks.",
                    "evidence_excerpts": [monk],
                }],
            }],
        })

        result = semantic_execution.validate_provider_verdicts(
            output,
            requested_rules=[rule],
            candidate_text=monk,
            trust_application_reconciliation=True,
        )[0]

        self.assertEqual(result["verdict"], "PASS", result)
        self.assertEqual(
            result["clause_results"][0]["reconciliation_source"],
            "deterministic_subject_absence",
        )

    def test_authorized_event_presentation_rejects_literal_name_absence_failure(self) -> None:
        opening = "Roadside news reached Luca before he saw its source."
        event_passage = (
            "The monk spoke of the Frankish king Charles, whose power had widened through "
            "Pavia, the Saxon forests, and toward Benevento."
        )
        text = opening + " " + event_passage
        rule = {
            "rule_id": "chapter.execution.required_event_sequence",
            "rule_type": "REQUIRED_EVENT_SEQUENCE",
            "instruction": "Confirm every required event appears in the configured sequence.",
            "grounding_contract": {
                "clauses": [{
                    "clause_id": "charlemagne_event",
                    "kind": "ordered_presence",
                    "label": "789 — Charlemagne consolidates Frankish power in western Europe",
                    "literal_label_required": False,
                    "authorized_presentations": [
                        "A monk on the road speaks of a Frankish king whose power keeps widening beyond the mountains."
                    ],
                }],
            },
        }
        output = json.dumps({
            "schema_version": "italus_semantic_verdict_v1",
            "verdicts": [{
                "rule_id": rule["rule_id"],
                "verdict": "FAIL",
                "local_classification": "ABSENT",
                "rationale": "The prose does not literally identify Charles as Charlemagne.",
                "evidence_ids": ["E1"],
                "clause_results": [{
                    "assertion_id": "chapter.execution.required_event_sequence:charlemagne_event",
                    "clause_id": "charlemagne_event",
                    "verdict": "FAIL",
                    "rationale": "Charlemagne is not named literally.",
                    "evidence_ids": ["E1"],
                }],
            }],
        })

        result = semantic_execution.validate_provider_verdicts(
            output,
            requested_rules=[rule],
            candidate_text=text,
            evidence_catalog=[
                {"evidence_id": "E1", "excerpt": opening},
                {"evidence_id": "E2", "excerpt": event_passage},
            ],
            trust_application_reconciliation=True,
        )[0]

        self.assertEqual(result["verdict"], "PASS", result)
        self.assertIn("authorized", result["rationale"].casefold())


if __name__ == "__main__":
    unittest.main()
