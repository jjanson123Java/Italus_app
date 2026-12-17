from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.api.routes import project


class GenerationProgressHandoffTests(unittest.TestCase):
    def test_provider_receipt_waiting_for_local_validation_stays_below_complete(self) -> None:
        request = SimpleNamespace(headers={"Idempotency-Key": "browser-test"})
        with (
            patch.object(project.provider_generation_receipt_service, "generation_id_for", return_value="gen_test"),
            patch.object(project.provider_generation_receipt_service, "get_execution_intent", return_value=None),
            patch.object(project.provider_generation_receipt_service, "get_receipt", return_value={"generation_id": "gen_test"}),
            patch.object(project.candidate_semantic_validation_store_service, "latest_intent_for_generation", return_value=None),
            patch.object(project.candidate_semantic_validation_store_service, "receipts_for_generation", return_value=[]),
        ):
            result = project.get_project_provider_generation_progress("test-project", request)

        self.assertEqual(result["status"], "running")
        self.assertLess(result["overall_percent"], 100)
        self.assertEqual(result["progress"]["phase"], "validation_handoff")

    def test_completed_local_receipt_allows_one_hundred_percent(self) -> None:
        request = SimpleNamespace(headers={"Idempotency-Key": "browser-test"})
        with (
            patch.object(project.provider_generation_receipt_service, "generation_id_for", return_value="gen_test"),
            patch.object(project.provider_generation_receipt_service, "get_execution_intent", return_value=None),
            patch.object(project.provider_generation_receipt_service, "get_receipt", return_value={"generation_id": "gen_test"}),
            patch.object(project.candidate_semantic_validation_store_service, "latest_intent_for_generation", return_value=None),
            patch.object(project.candidate_semantic_validation_store_service, "receipts_for_generation", return_value=[{"status": "completed"}]),
        ):
            result = project.get_project_provider_generation_progress("test-project", request)

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["overall_percent"], 100)


if __name__ == "__main__":
    unittest.main()
