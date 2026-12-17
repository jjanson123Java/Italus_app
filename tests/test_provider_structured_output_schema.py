from __future__ import annotations

import io
import inspect
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from app.services import candidate_semantic_validation_execution_service as semantic_execution
from app.services import candidate_semantic_validation_store_service as semantic_store
from app.services import provider_direct_generation_service as direct


class _Response(io.BytesIO):
    status = 200
    headers = {"x-request-id": "req_test_schema"}

    def close(self) -> None:  # keep BytesIO readable through the call
        pass


class ProviderStructuredOutputSchemaTests(unittest.TestCase):
    def test_provider_timeout_is_ambiguous_and_requires_reconciliation(self) -> None:
        def opener(request, *, timeout):
            raise TimeoutError("simulated provider timeout")

        with self.assertRaises(direct.ProviderDirectGenerationError) as raised:
            direct._anthropic_generate(
                model_id="claude-sonnet-5",
                system_text="system",
                prompt_text="prompt",
                max_output_tokens=100,
                api_key="test-key",
                timeout_seconds=1,
                opener=opener,
            )
        self.assertEqual(raised.exception.code, "PROVIDER_NETWORK_AMBIGUOUS")
        self.assertTrue(raised.exception.reconciliation_required)

    def test_failed_partial_and_completed_intents_survive_restart_without_duplicate_replay(self) -> None:
        with TemporaryDirectory() as temporary_directory:
            original_root = semantic_store._root
            semantic_store._root = lambda project_id: Path(temporary_directory) / "usage"
            try:
                identity = {
                    "project_id": "test-project",
                    "generation_id": "generation-1",
                    "content_sha256": "a" * 64,
                    "validator_contract_sha256": "b" * 64,
                    "provider_id": "anthropic",
                    "model_id": "claude-sonnet-5",
                }
                failed_id = "semval_" + "1" * 32
                semantic_store.begin_intent("test-project", failed_id, identity)
                semantic_store.mark_intent_failed(
                    "test-project",
                    failed_id,
                    code="SEMANTIC_PROVIDER_OUTPUT_TRUNCATED",
                    message="batch 2 reached max tokens",
                    reconciliation_required=True,
                    details={"completed_segment_count": 1, "provider_request_id": "msg_partial"},
                )
                failed = semantic_store.get_intent("test-project", failed_id)
                self.assertEqual(failed["status"], "reconciliation_required")
                self.assertEqual(failed["failure"]["details"]["completed_segment_count"], 1)
                self.assertEqual(
                    semantic_store.begin_intent("test-project", failed_id, identity)["status"],
                    "in_progress",
                )

                retry_id = "semval_" + "2" * 32
                semantic_store.begin_intent("test-project", retry_id, identity)
                completed = semantic_store.complete(
                    "test-project",
                    retry_id,
                    {
                        **identity,
                        "verdicts": [],
                        "provider_status": "completed",
                        "usage_events": [{"usage_event_id": "usage_retry"}],
                    },
                )
                self.assertTrue(completed["receipt_sha256"])
                restarted = semantic_store.begin_intent("test-project", retry_id, identity)
                self.assertEqual(restarted["status"], "completed")
                self.assertEqual(restarted["receipt"]["receipt_sha256"], completed["receipt_sha256"])
            finally:
                semantic_store._root = original_root

    def test_provider_rejection_preserves_failed_intent_instead_of_deleting_it(self) -> None:
        source = inspect.getsource(semantic_execution.execute_semantic_validation)
        rejection_branch = source.split(
            "except provider_direct_generation_service.ProviderDirectGenerationError as exc:", 1
        )[1].split("usage = provider_result.get", 1)[0]
        self.assertIn("mark_intent_failed", rejection_branch)
        self.assertNotIn("release_intent", rejection_branch)

    def test_anthropic_projection_removes_unsupported_array_cardinality_keywords(self) -> None:
        captured: dict = {}

        def opener(request, *, timeout):
            captured.update(json.loads(request.data.decode("utf-8")))
            payload = {
                "id": "msg_test_schema",
                "model": "claude-sonnet-5",
                "stop_reason": "end_turn",
                "content": [{"type": "text", "text": '{"verdicts":[]}'}],
                "usage": {"input_tokens": 10, "output_tokens": 4},
            }
            return _Response(json.dumps(payload).encode("utf-8"))

        schema = {
            "type": "object",
            "properties": {
                "verdicts": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 3,
                    "uniqueItems": True,
                    "items": {
                        "type": "object",
                        "properties": {
                            "evidence_ids": {
                                "type": "array",
                                "maxItems": 5,
                                "uniqueItems": True,
                                "items": {"type": "string"},
                            }
                        },
                    },
                }
            },
        }

        direct._anthropic_generate(
            model_id="claude-sonnet-5",
            system_text="system",
            prompt_text="prompt",
            max_output_tokens=100,
            api_key="test-key",
            timeout_seconds=5,
            opener=opener,
            response_schema=schema,
        )

        projected = captured["output_config"]["format"]["schema"]
        serialized = json.dumps(projected, sort_keys=True)
        self.assertNotIn("maxItems", serialized)
        self.assertNotIn("minItems", serialized)
        self.assertNotIn("uniqueItems", serialized)
        self.assertEqual(projected["properties"]["verdicts"]["type"], "array")


if __name__ == "__main__":
    unittest.main()
