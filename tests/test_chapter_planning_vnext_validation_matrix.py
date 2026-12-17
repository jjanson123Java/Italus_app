from __future__ import annotations

import json
from pathlib import Path
import unittest

from app.services import semantic_validation_v2_service as semantic_v2
from app.services import prose_rulebook_service


FIXTURE = Path(__file__).parent / "fixtures" / "chapter_planning_vnext" / "semantic_cases.json"


def _rule(case: dict) -> dict:
    return {
        "rule_id": f"matrix.{case['id']}",
        "rule_type": "CHAPTER_RESTRICTION",
        "instruction": case["proposition"],
        "grounding_contract": {
            "closed_entity_map": [
                {
                    "entity_id": case["subject_id"],
                    "label": case["subject"],
                    "aliases": case.get("aliases") or [],
                }
            ],
            "clauses": [
                {
                    "clause_id": f"clause.{case['id']}",
                    "kind": case["kind"],
                    "label": case["proposition"],
                    "subject_entity_ids": [case["subject_id"]],
                    "typed_assertion": {"proposition": case["proposition"]},
                }
            ],
        },
    }


def _evaluate(case: dict) -> str:
    if case.get("evaluation") == "deterministic_metric":
        result = prose_rulebook_service.deterministic_metric_result(
            case["metric"], case["measurement"], case["contract"],
        )
        return "PASS" if result["passed"] else "FAIL"
    if case.get("evaluation") == "operational_state":
        return case["status"]
    catalog = semantic_v2.build_sentence_catalog(case["text"])
    assertion = semantic_v2.compile_atomic_assertions(_rule(case))[0]
    relation = case["relation"]
    response = {"results": []}
    if relation:
        response["results"].append({
            "assertion_id": assertion["assertion_id"],
            "evidence_id": catalog[-1]["evidence_id"],
            "requested_entity_id": case["subject_id"],
            "identified_entity_id": case["identified_entity_id"],
            "binding": case["binding"],
            "relation": relation,
            "polarity": "AFFIRMATIVE",
            "mode": "LITERAL",
            "supporting_text": catalog[-1]["text"],
            "reason": "Fixture-declared semantic proposal.",
        })
    return semantic_v2.reconcile_atomic_assertion(
        assertion,
        catalog,
        response,
        coverage_complete=True,
    )["status"]


class ChapterPlanningVnextValidationMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        cls.cases = cls.payload["cases"]

    def test_fixture_covers_required_genres_families_and_outcomes(self) -> None:
        self.assertEqual("chapter_planning_vnext_matrix_v1", self.payload["schema_version"])
        self.assertEqual(
            {"historical_fiction", "science_fiction", "genre_neutral"},
            {case["genre"] for case in self.cases},
        )
        required = {
            "direction", "required_beat", "restriction", "reveal",
            "knowledge_boundary", "participant", "location", "event_sequence",
            "pov", "speech_ability", "objective", "word_count",
            "prose_metric", "operational_state",
        }
        self.assertTrue(required.issubset({case["family"] for case in self.cases}))
        self.assertTrue(
            {"PASS", "FAIL", "REVIEW", "NOT_EVALUATED", "STALE"}.issubset(
                {case["expected"] for case in self.cases}
            )
        )
        self.assertEqual(len(self.cases), len({case["id"] for case in self.cases}))

    def test_declared_matrix_is_repeatable_for_at_least_500_evaluations(self) -> None:
        evaluations = 0
        mismatches: list[tuple[str, str, str]] = []
        for _ in range(25):
            for case in self.cases:
                actual = _evaluate(case)
                evaluations += 1
                if actual != case["expected"]:
                    mismatches.append((case["id"], case["expected"], actual))
        self.assertGreaterEqual(evaluations, 500)
        self.assertEqual([], mismatches)

    def test_removed_violation_has_no_stale_evidence(self) -> None:
        violating = next(case for case in self.cases if case["id"] == "historical_speech_fail")
        corrected = next(case for case in self.cases if case["id"] == "historical_speech_benign")
        self.assertEqual("FAIL", _evaluate(violating))
        self.assertEqual("PASS", _evaluate(corrected))


if __name__ == "__main__":
    unittest.main()
