from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.services import workspace_service


class WorkspacePositionWindowsContentionTests(unittest.TestCase):
    def test_transient_windows_replace_lock_is_retried(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_dir:
            runtime_dir = Path(temporary_dir) / "runtime"
            manifest = SimpleNamespace(book_count=2, chapters_per_book=40)
            context = SimpleNamespace(runtime_data_dir=runtime_dir)
            real_replace = os.replace
            attempts = 0

            def transient_replace(source: Path, target: Path) -> None:
                nonlocal attempts
                attempts += 1
                if attempts == 1:
                    raise PermissionError(5, "simulated Windows file contention")
                real_replace(source, target)

            with (
                patch.object(workspace_service.project_loader, "load_manifest", return_value=manifest),
                patch.object(workspace_service, "build_project_context", return_value=context),
                patch.object(workspace_service.os, "replace", side_effect=transient_replace),
            ):
                result = workspace_service.save_workspace_position("test-project", 1, 4)

            self.assertEqual(result, {"book_number": 1, "chapter_number": 4})
            self.assertGreaterEqual(attempts, 2)
            payload = json.loads((runtime_dir / "session_state.json").read_text(encoding="utf-8"))
            self.assertEqual(payload["active_book_number"], 1)
            self.assertEqual(payload["active_chapter_number"], 4)


if __name__ == "__main__":
    unittest.main()
