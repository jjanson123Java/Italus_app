from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from app.services import (
    candidate_semantic_validation_execution_service,
    candidate_validation_resolution_service,
    chapter_knowledge_pack_service,
    validation_service,
)


class ChapterDirectionValidationTests(unittest.TestCase):
    def _authority(self, *, stale: bool = False) -> dict:
        return {
            "chapter_direction": {
                "development_type": "continue",
                "starting_state": {"summary": "Luca begins below the ridge."},
                "progression_obligation": {"summary": "Luca tests the safer route."},
                "ending_condition": {
                    "summary": "Luca learns the route costs him time.",
                    "development_state_after": "continuing",
                },
                "unresolved_refs": ["route-problem"],
                "author_confirmed": True,
                "source_plan_sha256": "old-plan" if stale else "plan-1",
                "source_continuity_sha256": "continuity-1",
            },
            "required_beats": [
                {
                    "beat_id": "beat-route",
                    "title": "Test the longer route",
                    "instruction": "Show Luca testing the longer route before reaching the ridge.",
                    "required_in_prose": True,
                }
            ],
            "advisory_beats": [
                {
                    "beat_id": "beat-weather",
                    "title": "Notice the weather",
                    "instruction": "Optionally notice the changing light.",
                    "required_in_prose": False,
                }
            ],
            "active_developments": [
                {"development_id": "route-problem", "kind": "author_development"}
            ],
            "authority_dependencies": {
                "chapter_plan_sha256": "plan-1",
                "approved_continuity_sha256": "continuity-1",
                "authority_sha256": "authority-1",
            },
        }

    def _sidecar(self, *, stale: bool = False) -> dict:
        return {
            "chapter_direction_authority": self._authority(stale=stale),
            "prose_rulebook": {"quantitative_metrics": {}},
        }

    def test_rule_projection_groups_direction_and_required_beats_only(self) -> None:
        rules = chapter_knowledge_pack_service.build_candidate_validation_rules(
            self._sidecar()
        )
        direction_rules = [rule for rule in rules if rule["rule_type"] == "CHAPTER_DIRECTION"]
        self.assertEqual(len(direction_rules), 1)
        rule = direction_rules[0]
        self.assertEqual(rule["rule_id"], "chapter.direction.grouped")
        self.assertEqual(rule["severity"], "BLOCKER")
        self.assertEqual(rule["parameters"]["authority_sha256"], "authority-1")
        self.assertEqual(
            [component["component_type"] for component in rule["parameters"]["components"]],
            ["starting_state", "progression", "ending_state", "unresolved_item", "required_beat"],
        )
        self.assertNotIn("Notice the weather", json.dumps(rule))

    def test_stale_direction_is_a_deterministic_stale_card(self) -> None:
        rules = chapter_knowledge_pack_service.build_candidate_validation_rules(
            self._sidecar(stale=True)
        )
        with patch.object(
            validation_service.prose_rulebook_service,
            "evaluate_deterministic_metrics",
            return_value={},
        ):
            result = validation_service._content_rule_results(
                {**self._sidecar(stale=True), "validation_rules": rules},
                current_content="Luca tested the longer route.",
                resolutions={},
                semantic_verdicts={},
            )
        card = next(item for item in result if item["rule_type"] == "CHAPTER_DIRECTION")
        self.assertEqual(card["status"], "STALE")
        self.assertTrue(card["required"])

    def test_semantic_pass_fail_review_and_unavailable_preserve_grouped_components(self) -> None:
        rules = chapter_knowledge_pack_service.build_candidate_validation_rules(self._sidecar())
        rule = next(item for item in rules if item["rule_type"] == "CHAPTER_DIRECTION")
        prose = (
            "Luca began below the ridge. He tested the longer route before reaching it. "
            "The detour cost him the morning, and the route problem remained unresolved."
        )
        clauses = [
            {
                "assertion_id": f"{rule['rule_id']}:{component['component_id']}",
                "clause_id": component["component_id"],
                "kind": "required_content",
                "label": component["requirement"],
                "verdict": "PASS",
                "rationale": "The requirement appears in the saved prose.",
                "evidence_excerpts": [prose.split(". ")[min(index, 2)].rstrip(".") + "."],
            }
            for index, component in enumerate(rule["parameters"]["components"])
        ]
        grounded_rule = {**rule, "grounding_contract": {"clauses": [
            {
                "clause_id": component["component_id"],
                "kind": "required_content",
                "label": component["requirement"],
            }
            for component in rule["parameters"]["components"]
        ]}}
        output = json.dumps({
            "schema_version": "italus_semantic_verdict_v1",
            "verdicts": [{
                "rule_id": rule["rule_id"],
                "verdict": "PASS",
                "rationale": "All direction requirements appear.",
                "evidence_excerpts": [prose],
                "clause_results": clauses,
            }],
        })
        cleaned = candidate_semantic_validation_execution_service.validate_provider_verdicts(
            output,
            requested_rules=[grounded_rule],
            candidate_text=prose,
        )[0]
        self.assertEqual(cleaned["verdict"], "PASS")
        self.assertEqual(len(cleaned["clause_results"]), len(clauses))

        missing_clause = json.loads(output)
        missing_clause["verdicts"][0]["clause_results"] = clauses[:-1]
        downgraded = candidate_semantic_validation_execution_service.validate_provider_verdicts(
            json.dumps(missing_clause),
            requested_rules=[grounded_rule],
            candidate_text=prose,
        )[0]
        self.assertEqual(downgraded["verdict"], "UNKNOWN")

        false_positive = json.loads(output)
        false_positive["verdicts"][0]["verdict"] = "FAIL"
        false_positive["verdicts"][0]["clause_results"][0].update(
            verdict="FAIL",
            evidence_excerpts=["This sentence is not in the saved chapter."],
        )
        rejected_false_positive = (
            candidate_semantic_validation_execution_service.validate_provider_verdicts(
                json.dumps(false_positive),
                requested_rules=[grounded_rule],
                candidate_text=prose,
            )[0]
        )
        self.assertEqual(rejected_false_positive["verdict"], "UNKNOWN")

        valid_failure = json.loads(output)
        valid_failure["verdicts"][0]["verdict"] = "FAIL"
        valid_failure["verdicts"][0]["clause_results"][1].update(
            verdict="FAIL",
            evidence_excerpts=["Luca began below the ridge."],
        )
        accepted_failure = (
            candidate_semantic_validation_execution_service.validate_provider_verdicts(
                json.dumps(valid_failure),
                requested_rules=[grounded_rule],
                candidate_text=prose,
                trust_application_reconciliation=True,
            )[0]
        )
        self.assertEqual(accepted_failure["verdict"], "FAIL")

        ambiguous = json.loads(output)
        ambiguous["verdicts"][0]["verdict"] = "UNKNOWN"
        ambiguous["verdicts"][0]["clause_results"][1].update(
            verdict="UNKNOWN",
            evidence_excerpts=["Luca began below the ridge."],
        )
        unresolved = candidate_semantic_validation_execution_service.validate_provider_verdicts(
            json.dumps(ambiguous),
            requested_rules=[grounded_rule],
            candidate_text=prose,
        )[0]
        self.assertEqual(unresolved["verdict"], "UNKNOWN")

        review = {**cleaned, "verdict": "UNKNOWN", "status": "REVIEW"}
        unavailable = {
            "rule_id": rule["rule_id"],
            "verdict": "UNKNOWN",
            "status": "NOT_EVALUATED",
            "operationally_unevaluated": True,
            "rationale": "The local validator timed out.",
        }
        with patch.object(
            validation_service.prose_rulebook_service,
            "evaluate_deterministic_metrics",
            return_value={},
        ):
            for semantic, expected in ((review, "REVIEW"), (unavailable, "NOT_EVALUATED")):
                cards = validation_service._content_rule_results(
                    {**self._sidecar(), "validation_rules": [rule]},
                    current_content=prose,
                    resolutions={},
                    semantic_verdicts={rule["rule_id"]: semantic},
                )
                self.assertEqual(cards[0]["status"], expected)

    def test_provider_input_compiles_every_direction_component_as_typed_required_content(self) -> None:
        rule = next(
            item
            for item in chapter_knowledge_pack_service.build_candidate_validation_rules(self._sidecar())
            if item["rule_type"] == "CHAPTER_DIRECTION"
        )
        validation = {
            "project_id": "task6-fixture",
            "candidate": {
                "text": "Luca began below the ridge and tested the longer route.",
                "content_sha256": "content-1",
                "content_version_id": "version-1",
            },
            "validator_context": {
                "generation_id": "gen-task6",
                "validator_contract_sha256": "contract-1",
            },
            "content_rules": [
                {
                    **rule,
                    "status": "UNKNOWN",
                    "details": {},
                }
            ],
            "semantic_authority": {
                "schema_version": "italus.semantic_authority.v1",
                "available": True,
                "typed_authorized_facts": {"claims": [{"claim_id": "claim-1"}]},
                "chapter_execution_contract": {"contract_version": "execution-1"},
                "chapter_direction_authority": self._authority(),
            },
        }
        provider_input = candidate_semantic_validation_execution_service.build_semantic_provider_input(
            validation
        )
        grounded = provider_input["rules"][0]
        self.assertEqual(grounded["rule_type"], "CHAPTER_DIRECTION")
        clauses = grounded["grounding_contract"]["clauses"]
        self.assertEqual(len(clauses), len(rule["parameters"]["components"]))
        self.assertTrue(all(clause["kind"] == "required_content" for clause in clauses))
        self.assertEqual(
            grounded["grounding_contract"]["authority_sha256"],
            rule["parameters"]["authority_sha256"],
        )

    def test_ambiguous_direction_review_is_author_resolvable_but_stale_is_not(self) -> None:
        review = {
            "rule_type": "CHAPTER_DIRECTION",
            "evaluation_mode": "SEMANTIC",
            "status": "REVIEW",
            "details": {
                "author_resolution_eligible": True,
                "local_classification": "REVIEW",
            },
        }
        stale = {
            **review,
            "status": "STALE",
            "details": {"author_resolution_eligible": False},
        }
        self.assertTrue(
            candidate_validation_resolution_service.is_author_editorial_resolution_eligible(review)
        )
        self.assertFalse(
            candidate_validation_resolution_service.is_author_editorial_resolution_eligible(stale)
        )


if __name__ == "__main__":
    unittest.main()
