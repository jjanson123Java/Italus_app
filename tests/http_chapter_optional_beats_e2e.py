"""Isolated author-like HTTP test for suggesting and removing optional beats."""

from __future__ import annotations

from copy import deepcopy
import os
from pathlib import Path
import shutil
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
PROJECT_ID = "italus-saga"
REQUEST_FIELDS = (
    "chapter_title",
    "chapter_decorator",
    "selected_canon_refs",
    "assigned_event_refs",
    "event_placements",
    "generation_kickoff",
    "pov",
    "pov_type",
    "pov_omniscient_style",
    "chapter_objective",
    "restrictions",
    "story_control_refs",
    "advanced_sequence",
    "chapter_development",
    "chapter_direction",
    "optional_beats",
    "include_approved_beats",
)


def _payload(chapter: dict) -> dict:
    return {field: deepcopy(chapter.get(field)) for field in REQUEST_FIELDS}


def main() -> None:
    os.environ["ITALUS_CHAPTER_PLANNING_VNEXT"] = "on"
    with tempfile.TemporaryDirectory(prefix="italus-chapter-beats-e2e-") as raw_root:
        projects_root = Path(raw_root) / "projects"
        shutil.copytree(
            ROOT / "data" / "projects" / PROJECT_ID,
            projects_root / PROJECT_ID,
        )

        from app.projects import project_loader

        project_loader.PROJECTS_ROOT = projects_root.resolve()
        from app.api.main import app
        from fastapi.testclient import TestClient

        with TestClient(app) as client:
            url = f"/api/project/{PROJECT_ID}/chapter-plan/1/4"
            loaded = client.get(url)
            assert loaded.status_code == 200, loaded.text
            chapter = loaded.json()["chapter"]
            payload = _payload(chapter)
            payload["chapter_development"] = {
                **(payload.get("chapter_development") or {}),
                "selected_type": "continue",
                "author_confirmed": True,
            }
            payload["chapter_direction"] = {
                **(payload.get("chapter_direction") or {}),
                "development_type": "continue",
                "starting_state": {
                    "summary": "Luca continues from the established roadside encounter."
                },
                "progression_obligation": {
                    "summary": "Luca weighs the public news against his private obligation."
                },
                "ending_condition": {
                    "summary": "Luca chooses the next careful action without resolving the mystery."
                },
                "chapter_shape": "continuous_scene",
                "author_confirmed": True,
            }
            payload["optional_beats"] = []
            payload["include_approved_beats"] = False

            saved_direction = client.put(url, json=payload)
            assert saved_direction.status_code == 200, saved_direction.text
            suggested_response = client.get(url)
            assert suggested_response.status_code == 200, suggested_response.text
            suggested_chapter = suggested_response.json()["chapter"]
            suggestions = suggested_chapter["chapter_planning_vnext"]["suggested_beats"]
            assert len(suggestions) == 4, suggestions
            assert [beat["source_refs"][0] for beat in suggestions] == [
                "generation_kickoff",
                "chapter_objective",
                "chapter_direction.progression_obligation",
                "chapter_direction.ending_condition",
            ]
            assert all(beat["approved"] is False for beat in suggestions)

            payload = _payload(suggested_chapter)
            payload["optional_beats"] = suggestions
            payload["include_approved_beats"] = False
            saved_beats = client.put(url, json=payload)
            assert saved_beats.status_code == 200, saved_beats.text
            with_beats = client.get(url).json()["chapter"]
            assert len(with_beats["optional_beats"]) == 4

            payload = _payload(with_beats)
            payload["optional_beats"] = []
            payload["include_approved_beats"] = False
            removed = client.put(url, json=payload)
            assert removed.status_code == 200, removed.text
            after_removal = client.get(url).json()["chapter"]
            assert after_removal["optional_beats"] == []
            assert after_removal["include_approved_beats"] is False

    print("OPTIONAL BEAT HTTP WORKFLOW PASS")
    print("SUGGEST: 4 unapproved beats from kickoff, objective and confirmed direction")
    print("REMOVE: final beat removal leaves the master switch off")
    print("PROJECT DATA: isolated copy only")


if __name__ == "__main__":
    main()
