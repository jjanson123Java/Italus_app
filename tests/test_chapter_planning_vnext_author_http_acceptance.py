from __future__ import annotations

import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from app.services import candidate_semantic_validation_store_service as store
from app.services import chapter_direction_service
from app.services import chapter_plan_service


class WindowsSemanticStoreContentionTests(unittest.TestCase):
    def test_atomic_write_retries_a_transient_windows_permission_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "intent.json"
            real_replace = store.os.replace
            attempts = 0

            def transient_replace(source: Path, destination: Path) -> None:
                nonlocal attempts
                attempts += 1
                if attempts == 1:
                    raise PermissionError("simulated Windows scanner lock")
                real_replace(source, destination)

            with patch.object(store.os, "replace", side_effect=transient_replace):
                store._write_json_atomic(path, {"status": "completed", "sequence": 1})

            self.assertEqual(attempts, 2)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["sequence"], 1)
            self.assertEqual(list(path.parent.glob("*.tmp")), [])

    def test_chapter_plan_atomic_write_retries_transient_windows_permission_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "chapter_plan.json"
            real_replace = chapter_plan_service.os.replace
            attempts = 0

            def transient_replace(source: Path, destination: Path) -> None:
                nonlocal attempts
                attempts += 1
                if attempts == 1:
                    raise PermissionError(5, "simulated Windows scanner lock")
                real_replace(source, destination)

            with patch.object(chapter_plan_service.os, "replace", side_effect=transient_replace):
                chapter_plan_service._write_json_atomic(path, {"revision": 7})

            self.assertEqual(attempts, 2)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["revision"], 7)
            self.assertEqual(list(path.parent.glob("*.tmp")), [])

    def test_two_tab_style_concurrent_writes_leave_one_valid_document(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "intent.json"
            failures: list[BaseException] = []

            def writer(sequence: int) -> None:
                try:
                    store._write_json_atomic(
                        path,
                        {"status": "provider_call_pending", "sequence": sequence},
                    )
                except BaseException as exc:  # pragma: no cover - asserted below
                    failures.append(exc)

            threads = [threading.Thread(target=writer, args=(index,)) for index in range(24)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=10)

            self.assertFalse(failures)
            payload = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn(payload["sequence"], range(24))
            self.assertEqual(list(path.parent.glob("*.tmp")), [])


class FeatureDisabledCompatibilityTests(unittest.TestCase):
    def test_enhanced_plan_data_is_provider_inert_when_feature_is_off(self) -> None:
        with patch.dict(
            "os.environ",
            {chapter_direction_service.ENV_FEATURE_MODE: "off"},
            clear=False,
        ):
            state = chapter_direction_service.chapter_planning_vnext_state()

        self.assertEqual(state["mode"], "off")
        self.assertFalse(state["enabled"])
        self.assertFalse(state["provider_projection_enabled"])


if __name__ == "__main__":
    unittest.main()
