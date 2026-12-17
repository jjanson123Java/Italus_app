from __future__ import annotations

import unittest
from unittest.mock import patch

from app.api import main


class LocalSemanticEngineStartupTests(unittest.TestCase):
    def test_application_startup_requests_local_engine_start_when_unreachable(self) -> None:
        with patch.object(
            main.local_semantic_model_adapter,
            "initialize_readiness",
            return_value={"ready": True},
        ) as initialize:
            main.check_local_semantic_readiness()

        initialize.assert_called_once_with(force_start=True)


if __name__ == "__main__":
    unittest.main()
