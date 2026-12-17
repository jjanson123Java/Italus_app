from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.services import candidate_semantic_validation_store_service as store


class ExactSemanticIntentRetryTest(unittest.TestCase):
    def test_exact_failed_intent_is_addressable_when_newer_failure_exists(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            usage_root = Path(temporary_directory) / "usage"
            original_root = store._root
            store._root = lambda project_id: usage_root
            try:
                target_id = "semval_" + "1" * 32
                newer_id = "semval_" + "2" * 32
                common = {
                    "project_id": "test-project",
                    "generation_id": "generation-1",
                    "content_sha256": "a" * 64,
                    "validator_contract_sha256": "b" * 64,
                    "provider_id": "ollama_local",
                    "model_id": "gemma3:4b",
                    "billable": False,
                }

                store.begin_intent("test-project", target_id, {**common, "attempt": "target"})
                store.mark_intent_failed(
                    "test-project",
                    target_id,
                    code="WINDOWS_WRITE_FAILED",
                    message="first exact attempt failed",
                    reconciliation_required=False,
                )
                store.begin_intent("test-project", newer_id, {**common, "attempt": "newer"})
                store.mark_intent_failed(
                    "test-project",
                    newer_id,
                    code="DIAGNOSTIC_STOPPED",
                    message="newer different attempt failed",
                    reconciliation_required=False,
                )

                latest = store.latest_intent_for_generation(
                    "test-project",
                    "generation-1",
                    content_sha256="a" * 64,
                    validator_contract_sha256="b" * 64,
                )
                self.assertEqual(newer_id, latest["semantic_validation_id"])
                self.assertTrue(
                    hasattr(store, "get_intent"),
                    "The retry path needs an exact-ID intent lookup; latest-by-content is insufficient.",
                )
                exact = store.get_intent("test-project", target_id)
                self.assertEqual(target_id, exact["semantic_validation_id"])
                self.assertEqual("failed", exact["status"])
            finally:
                store._root = original_root


if __name__ == "__main__":
    unittest.main()
