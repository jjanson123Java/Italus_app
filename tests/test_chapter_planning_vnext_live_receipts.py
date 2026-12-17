from __future__ import annotations

import hashlib
import unittest

from tests.chapter_planning_vnext_live_assertions import (
    validate_generation_receipt,
    validate_request_authority,
)


def _usage(identity: str, cost: str) -> dict:
    return {
        "usage_event_id": identity,
        "provider_id": "anthropic",
        "model_id": "claude-sonnet-5",
        "actual_cost": cost,
        "currency": "USD",
    }


def _receipt() -> dict:
    prose = "word " * 4300
    return {
        "generation_id": "gen_" + "1" * 32,
        "provider_id": "anthropic",
        "model_id": "claude-sonnet-5",
        "receipt_sha256": "receipt-sha",
        "request_content_sha256": "request-sha",
        "prompt_sha256": "prompt-sha",
        "provider_system_sha256": "system-sha",
        "provider_user_prompt_sha256": "user-sha",
        "validator_sidecar_sha256": "sidecar-sha",
        "validator_contract_sha256": "contract-sha",
        "output_text": prose,
        "output_text_sha256": hashlib.sha256(prose.encode("utf-8")).hexdigest(),
        "target_output": {
            "chapter_direction_authority_sha256": "direction-sha",
            "word_count_contract": {"minimum_words": 4000},
        },
        "generation_quality_gate": {
            "passed": True,
            "blockers": [],
            "deterministic_metrics": {
                "word_count": {"measurement": 4300, "minimum": 4000, "passed": True}
            }
        },
        "two_pass_execution": {
            "composition_pass": {"role": "composition", "stop_reason": "end_turn"},
            "editorial_pass": {"role": "editorial", "stop_reason": "end_turn"},
            "final_selection": "editorial_pass",
        },
        "composition_usage_event": _usage("usage-composition", "0.10"),
        "editorial_usage_event": _usage("usage-editorial", "0.12"),
        "usage_event": _usage("usage-editorial", "0.12"),
    }


class ChapterPlanningVNextLiveReceiptTests(unittest.TestCase):
    def test_request_authority_verifies_required_beat_and_exact_hash(self) -> None:
        envelope = {
            "prompt": {
                "generation_task": {
                    "chapter_direction": {
                        "development_type": "introduce",
                        "chapter_shape": "multiple_scenes",
                    },
                    "required_beats": [
                        {
                            "beat_id": "beat-one",
                            "approved": True,
                            "enabled": True,
                            "required_in_prose": True,
                        }
                    ],
                    "authority_dependencies": {"authority_sha256": "authority-sha"},
                    "required_event_sequence": [{"event": {"record_id": "evt-one"}}],
                    "required_participants": [{"label": "Luca"}],
                    "required_locations": [{"label": "Calabria uplands"}],
                    "pov_contract": {"configured": True, "pov_type": "third_person_omniscient"},
                }
            },
            "target_output": {"chapter_direction_authority_sha256": "authority-sha"},
        }
        result = validate_request_authority(envelope, "new_reveal_beats_on")
        self.assertTrue(result["passed"], result["errors"])
        self.assertEqual(result["required_beat_count"], 1)
        self.assertEqual(result["event_count"], 1)

    def test_request_authority_rejects_wrong_transition_shape(self) -> None:
        envelope = {
            "prompt": {
                "generation_task": {
                    "chapter_direction": {
                        "development_type": "transition",
                        "chapter_shape": "continuous_scene",
                    },
                    "required_beats": [],
                    "authority_dependencies": {"authority_sha256": "authority-sha"},
                    "required_event_sequence": [],
                    "required_participants": [{"label": "Luca"}],
                    "required_locations": [{"label": "Calabria uplands"}, {"label": "Pollino grove"}],
                    "pov_contract": {"configured": True, "pov_type": "third_person_omniscient"},
                }
            },
            "target_output": {"chapter_direction_authority_sha256": "authority-sha"},
        }
        result = validate_request_authority(envelope, "location_transition")
        self.assertFalse(result["passed"])
        self.assertIn("transition shape", " ".join(result["errors"]))

    def test_complete_two_pass_receipt_passes(self) -> None:
        result = validate_generation_receipt(_receipt())
        self.assertTrue(result["passed"], result["errors"])
        self.assertEqual("0.22", result["actual_cost"])
        self.assertEqual(2, result["usage_event_count"])

    def test_short_final_prose_fails(self) -> None:
        receipt = _receipt()
        receipt["generation_quality_gate"]["deterministic_metrics"]["word_count"][
            "measurement"
        ] = 3900
        result = validate_generation_receipt(receipt)
        self.assertFalse(result["passed"])
        self.assertTrue(any("below the required" in item for item in result["errors"]))

    def test_failed_final_quality_gate_cannot_be_reported_as_live_pass(self) -> None:
        receipt = _receipt()
        receipt["generation_quality_gate"]["passed"] = False
        receipt["generation_quality_gate"]["blockers"] = [
            {"metric": "colons", "measurement": 4, "threshold": 3}
        ]
        receipt["two_pass_execution"]["final_selection"] = {
            "selected_pass": "editorial",
            "reason": "no_compliant_pass_available",
        }
        result = validate_generation_receipt(receipt)
        self.assertFalse(result["passed"])
        self.assertIn(
            "final generation quality gate failed",
            " ".join(result["errors"]).casefold(),
        )

    def test_missing_editorial_receipt_fails(self) -> None:
        receipt = _receipt()
        receipt["two_pass_execution"]["editorial_pass"] = None
        receipt["editorial_usage_event"] = None
        receipt["usage_event"] = receipt["composition_usage_event"]
        result = validate_generation_receipt(receipt)
        self.assertFalse(result["passed"])
        self.assertTrue(any("editorial" in item.lower() for item in result["errors"]))

    def test_changed_output_fails_integrity(self) -> None:
        receipt = _receipt()
        receipt["output_text"] += "changed"
        result = validate_generation_receipt(receipt)
        self.assertFalse(result["passed"])
        self.assertTrue(any("SHA-256" in item for item in result["errors"]))


if __name__ == "__main__":
    unittest.main()

