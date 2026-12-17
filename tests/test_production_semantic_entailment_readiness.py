from __future__ import annotations

import unittest
from pathlib import Path


class ProductionSemanticEntailmentReadinessTests(unittest.TestCase):
    def test_default_runtime_model_is_ready(self) -> None:
        from app.services import local_semantic_entailment_adapter as entailment

        status = entailment.get_status()

        self.assertTrue(status["configured"])
        self.assertTrue(status["ready"], status)
        self.assertEqual([], status["missing_files"])

    def test_health_reports_entailment_readiness(self) -> None:
        from app.api.routes.health import health

        payload = health()

        self.assertIn("local_semantic_entailment", payload)
        self.assertTrue(payload["local_semantic_entailment"]["ready"])

    def test_runtime_dependencies_are_declared(self) -> None:
        requirements = (Path(__file__).resolve().parents[1] / "requirements.txt").read_text(
            encoding="utf-8"
        ).casefold()

        self.assertIn("onnxruntime==", requirements)
        self.assertIn("tokenizers==", requirements)
        self.assertIn("numpy==", requirements)


if __name__ == "__main__":
    unittest.main()
