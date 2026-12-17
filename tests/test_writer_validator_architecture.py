from __future__ import annotations

import json
import unittest

from app.services import generation_service
from app.services import prose_rulebook_service
from app.services import two_pass_editorial_service


class WriterValidatorRulebookSeparationTests(unittest.TestCase):
    def test_provider_rulebook_omits_validator_only_policy_and_keeps_writing_rules(self) -> None:
        full = prose_rulebook_service.get_prose_rulebook_contract()
        provider = prose_rulebook_service.get_provider_generation_rulebook_contract(
            minimum_words=4000,
            drafting_target_words=4800,
        )

        self.assertEqual(provider["audience"], "provider_generation")
        self.assertEqual(provider["source_rulebook_sha256"], full["sha256"])
        self.assertNotEqual(provider["sha256"], full["sha256"])
        for heading in (
            "## 18. ENFORCEMENT CLASSES",
            "## 19. EFFECTIVE WORD CONTRACT",
            "## 21. SEMANTIC EVIDENCE RUBRIC",
            "## 22. BOUNDED REPAIR INSTRUCTIONS",
            "## 23. COMPLIANCE STATES",
            "### Nonblocking Editorial Observations",
        ):
            self.assertNotIn(heading, provider["prompt_text"])
        self.assertIn("## 20. EXPANSION PRIORITY", provider["prompt_text"])
        self.assertIn("Provider completion floor: 4,800 words", provider["prompt_text"])
        self.assertIn("Drafting target: 4,800 words", provider["prompt_text"])
        self.assertNotIn("4,000", provider["prompt_text"])
        self.assertIn("Similes", provider["prompt_text"])
        self.assertIn("HUMAN VARIATION", provider["prompt_text"])

    def test_full_rulebook_remains_validator_authority(self) -> None:
        text = prose_rulebook_service.get_prose_rulebook_contract()["prompt_text"]
        self.assertIn("## 18. ENFORCEMENT CLASSES", text)
        self.assertIn("## 21. SEMANTIC EVIDENCE RUBRIC", text)
        self.assertIn("## 23. COMPLIANCE STATES", text)


class ProviderLengthContractTests(unittest.TestCase):
    def test_length_contract_separates_hard_minimum_from_drafting_target(self) -> None:
        contract = generation_service.derive_output_length_contract(4000, 4000)

        self.assertEqual(contract["minimum_words"], 4000)
        self.assertEqual(contract["target_words"], 4800)
        self.assertEqual(contract["drafting_target_words"], 4800)
        self.assertEqual(contract["provider_completion_floor_words"], 4800)
        self.assertEqual(contract["hard_maximum_words"], 0)
        self.assertGreaterEqual(contract["output_capacity_words"], 5280)
        self.assertGreater(contract["requested_output_token_ceiling"], 12012)
        self.assertLess(contract["requested_output_token_ceiling"], 20000)


class ExpansionFirstEditorialTests(unittest.TestCase):
    def test_short_composition_makes_pass2_expansion_first_and_repair_targets_drafting_target(self) -> None:
        outputs = iter([
            "one two three four five six seven eight",
            "one two three four five six seven eight nine",
            "one two three four five six seven eight nine ten eleven twelve",
        ])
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
        composition_prompt = json.dumps({
            "generation_task": {
                "chapter_objective": "Luca must act on the roadside news.",
                "generation_kickoff": "Open with a concrete interruption.",
                "required_participants": [{"label": "Luca"}],
                "required_locations": [{"label": "Calabria uplands"}],
                "authorized_expansion_surfaces": [
                    "Deepen Luca's concrete response to the roadside news.",
                ],
            },
            "style_context": {},
        })
        target_output = {
            "word_count_contract": {
                "minimum_words": 10,
                "hard_maximum_words": 0,
            },
            "provider_word_count_contract": {
                "minimum_words": 12,
                "provider_completion_floor_words": 12,
                "drafting_target_words": 12,
                "target_words": 12,
                "hard_maximum_words": 0,
            }
        }

        result = two_pass_editorial_service.execute_two_pass(
            executor=executor,
            provider_id="test_provider",
            model_id="test_model",
            system_text="Obey the writer contract.",
            composition_prompt_text=composition_prompt,
            max_output_tokens=1000,
            api_key="test",
            timeout_seconds=10,
            hard_prose_metrics=metrics,
            target_output=target_output,
        )

        self.assertEqual(len(calls), 3)
        editorial_prompt = str(calls[1]["prompt_text"])
        self.assertIn("expansion-first", editorial_prompt.lower())
        self.assertIn('"must_not_reduce_below_words":8', editorial_prompt)
        self.assertIn('"minimum_words":12', editorial_prompt)
        self.assertIn("roadside news", editorial_prompt)
        repair_prompt = str(calls[2]["prompt_text"])
        self.assertIn('"repair_target_words":12', repair_prompt)
        self.assertIn("roadside news", repair_prompt)
        self.assertEqual(result["final_selection"]["selected_pass"], "word_count_repair")
        self.assertTrue(result["word_count_repair_quality_gate"]["passed"])

    def test_word_only_repair_uses_longer_safe_pass_instead_of_shorter_editorial(self) -> None:
        outputs = iter([
            "one two three four five six seven eight nine",
            "one two three four five six seven eight",
            "one two three four five six seven eight nine ten eleven twelve",
        ])
        calls: list[dict[str, object]] = []

        def executor(**kwargs):
            calls.append(dict(kwargs))
            return {"output_text": next(outputs), "stop_reason": "end_turn", "provider_status": "completed"}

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
            system_text="Obey the writer contract.",
            composition_prompt_text=json.dumps({"generation_task": {"authorized_expansion_surfaces": ["Authorized action."]}}),
            max_output_tokens=1000,
            api_key="test",
            timeout_seconds=10,
            hard_prose_metrics=metrics,
            target_output={
                "word_count_contract": {"minimum_words": 10},
                "provider_word_count_contract": {
                    "minimum_words": 12,
                    "provider_completion_floor_words": 12,
                    "drafting_target_words": 12,
                    "target_words": 12,
                },
            },
        )

        self.assertEqual(len(calls), 3)
        self.assertIn("one two three four five six seven eight nine", str(calls[2]["prompt_text"]))
        self.assertNotIn("one two three four five six seven eight\nEND_EXACT_PASS2_PROSE", str(calls[2]["prompt_text"]))
        self.assertEqual(result["bounded_repair"]["repair_base_pass"], "composition")


if __name__ == "__main__":
    unittest.main()
