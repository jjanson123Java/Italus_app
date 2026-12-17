"""ASGI entry point for destructive HTTP workflow tests on a copied project."""

from __future__ import annotations

import os
from pathlib import Path

from app.projects import project_loader


isolated_root = os.environ.get("ITALUS_TEST_PROJECTS_ROOT", "").strip()
if not isolated_root:
    raise RuntimeError("ITALUS_TEST_PROJECTS_ROOT is required for the isolated HTTP app.")
project_loader.PROJECTS_ROOT = Path(isolated_root).resolve()

from app.api.main import app  # noqa: E402  (root must be rebound first)

