from __future__ import annotations

import unittest

from app.services import provider_prompt_authority_verification_service


class GenerationAuthorityParityTests(unittest.TestCase):
    def _payload(self, role: str, authority_sha: str = "authority-1") -> dict:
        return {
            "role": role,
            "generation_task": {
                "chapter_direction": {"development_type": "continue"},
                "required_beats": [{"beat_id": "beat-1"}],
                "advisory_beats": [],
                "active_developments": [{"development_id": "route-problem"}],
                "authority_dependencies": {"authority_sha256": authority_sha},
            },
        }

    def test_all_provider_passes_share_exact_direction_authority(self) -> None:
        result = provider_prompt_authority_verification_service.verify_provider_authority_parity(
            [
                self._payload("composition"),
                self._payload("editorial"),
                self._payload("bounded_repair"),
                self._payload("replacement"),
                self._payload("escalation"),
            ]
        )
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["roles"], ["composition", "editorial", "bounded_repair", "replacement", "escalation"])

    def test_mismatched_authority_is_rejected_before_provider_call(self) -> None:
        with self.assertRaises(provider_prompt_authority_verification_service.ProviderPromptAuthorityError) as raised:
            provider_prompt_authority_verification_service.verify_provider_authority_parity(
                [self._payload("composition"), self._payload("editorial", "changed")]
            )
        self.assertEqual(raised.exception.code, "PROVIDER_DIRECTION_AUTHORITY_MISMATCH")

    def test_missing_direction_authority_is_rejected(self) -> None:
        with self.assertRaises(provider_prompt_authority_verification_service.ProviderPromptAuthorityError) as raised:
            provider_prompt_authority_verification_service.verify_provider_authority_parity(
                [{"role": "composition", "generation_task": {}}]
            )
        self.assertEqual(raised.exception.code, "PROVIDER_DIRECTION_AUTHORITY_MISSING")


if __name__ == "__main__":
    unittest.main()
