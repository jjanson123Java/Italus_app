from __future__ import annotations

import json
import unittest

from app.services import two_pass_editorial_service


class TwoPassDirectionPreservationTests(unittest.TestCase):
    def test_editorial_and_repair_requests_preserve_exact_direction_authority(self) -> None:
        authority = {
            "chapter_direction": {"development_type": "continue"},
            "required_beats": [{"beat_id": "beat-1", "instruction": "Advance the route."}],
            "advisory_beats": [],
            "active_developments": [{"development_id": "route-problem"}],
            "authority_dependencies": {"authority_sha256": "authority-1"},
        }
        manifest = two_pass_editorial_service.build_correction_manifest(
            composition_text="A complete composition.",
            composition_quality_gate={"passed": True, "deterministic_metrics": {}},
            system_text="system authority",
            target_output={"word_count_contract": {"minimum_words": 4000}},
            validation_rules=[],
            generation_task=authority,
        )
        editorial = two_pass_editorial_service.build_editorial_request(
            system_text="system authority",
            composition_text="A complete composition.",
            target_output={"word_count_contract": {"minimum_words": 4000}},
            correction_manifest=manifest,
            author_voice_style_context={},
        )
        self.assertEqual(
            json.loads(editorial["prompt_text"].split("GENERATION_AUTHORITY_JSON\n", 1)[1].split("\n\n", 1)[0]),
            authority,
        )

        repair = two_pass_editorial_service.build_bounded_repair_request(
            system_text="system authority",
            editorial_text="A short editorial draft.",
            editorial_quality_gate={
                "deterministic_metrics": {
                    "word_count": {
                        "passed": False,
                        "measurement": 100,
                        "threshold": {"minimum": 4000},
                    }
                }
            },
            target_output={"word_count_contract": {"minimum_words": 4000, "drafting_target_words": 4300}},
            simile_screen={},
            repair_reasons=["word_count"],
            generation_authority=authority,
        )
        self.assertEqual(json.loads(repair["prompt_text"].split("GENERATION_AUTHORITY_JSON\n", 1)[1].split("\n\n", 1)[0]), authority)


if __name__ == "__main__":
    unittest.main()
