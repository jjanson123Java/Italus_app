from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import patch

from app.services import candidate_validation_evidence_service
from app.services import prose_rulebook_service


def _categories(observations: list[dict[str, object]]) -> set[str]:
    return {str(item.get("category") or "") for item in observations}


class HumanizationObservationTests(unittest.TestCase):
    def test_active_rulebook_declares_nonblocking_humanization_addendum(self) -> None:
        contract = prose_rulebook_service.get_prose_rulebook_contract()

        self.assertEqual(contract["humanization_addendum_version"], "human-variation-v1-20261209")
        self.assertIs(contract["humanization_observations_blocking"], False)
        self.assertIn("HUMAN VARIATION AND STATISTICAL ANTI-PATTERNS", contract["prompt_text"])
        self.assertIn("do not create PASS, FAIL, or REVIEW validation states", contract["prompt_text"])

    def test_humanization_observations_find_repeated_templates_with_exact_evidence(self) -> None:
        prose = (
            "Walking into the room, Mara checked the lock. "
            "Listening at the wall, she counted three breaths. "
            "Turning toward the window, she watched the empty road. "
            "Yet the silence held. However, the lamp stayed dark. "
            "Yet she waited. However, she refused to leave. "
            "She barred the door. That was the only way to keep them safe. "
            "It was not fear but calculation. It was not panic but patience. "
            "She noticed the cold. She realized the room felt wrong. "
            "She knew the house was quiet. She felt the stillness around her. "
            "The air was quiet and the light was faint. "
            "A quiet pressure gathered beneath the faint gray sky."
        )

        observations = candidate_validation_evidence_service.humanization_observations(prose)
        categories = _categories(observations)

        self.assertIn("participial_openers", categories)
        self.assertIn("transition_openers", categories)
        self.assertIn("action_explanation", categories)
        self.assertIn("symmetrical_constructions", categories)
        self.assertIn("filtering_language", categories)
        self.assertIn("generic_atmosphere", categories)
        for observation in observations:
            self.assertIs(observation["blocking"], False)
            self.assertNotIn("status", observation)
            self.assertNotIn("passed", observation)
            self.assertNotIn("severity", observation)
            evidence = observation.get("evidence")
            self.assertIsInstance(evidence, list)
            self.assertTrue(evidence)
            for item in evidence:
                self.assertIn(str(item["excerpt"]), " ".join(prose.split()))

    def test_humanization_observations_do_not_comment_on_small_isolated_choices(self) -> None:
        prose = (
            "Mara crossed the yard and lifted the latch. "
            "Rain ticked against the shed roof. "
            "She waited beside the gate until Tomas appeared, then handed him the key. "
            "He thanked her and left by the lower road."
        )

        self.assertEqual(candidate_validation_evidence_service.humanization_observations(prose), [])

    def test_repeated_triads_and_uniform_rhythm_are_optional_observations(self) -> None:
        prose = " ".join(
            [
                "Mara packed bread, dried apples, and salt before sunrise.",
                "Tomas checked rope, iron hooks, and canvas near the gate.",
                "They crossed meadow, narrow woodland, and shale before noon.",
            ]
            + [
                f"The traveler crossed the empty field before the evening bell number {number}."
                for number in range(1, 13)
            ]
        )

        observations = candidate_validation_evidence_service.humanization_observations(prose)
        categories = _categories(observations)
        self.assertIn("mechanical_triads", categories)
        self.assertIn("uniform_sentence_rhythm", categories)

    def test_restored_backup_disables_the_addendum_without_code_changes(self) -> None:
        backup = (
            Path(__file__).resolve().parents[1]
            / "app"
            / "rules"
            / "archive"
            / "generic_prose_generation_rulebook_v1_2_pre_humanization_2026-12-09.md"
        )
        with patch.object(prose_rulebook_service, "PROSE_RULEBOOK_PATH", backup):
            contract = prose_rulebook_service.get_prose_rulebook_contract()
            self.assertEqual(contract["humanization_addendum_version"], "")
            self.assertFalse(prose_rulebook_service.humanization_addendum_enabled())


if __name__ == "__main__":
    unittest.main()
