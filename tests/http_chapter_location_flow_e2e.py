"""Isolated author-style HTTP matrix for Chapter events and Location Flow."""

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
FIELDS = (
    "chapter_title", "chapter_decorator", "selected_canon_refs",
    "assigned_event_refs", "event_placements", "generation_kickoff", "pov",
    "pov_type", "pov_omniscient_style", "chapter_objective", "restrictions",
    "story_control_refs", "advanced_sequence", "chapter_development",
    "chapter_direction", "location_flow", "optional_beats", "include_approved_beats",
)


def payload(chapter: dict) -> dict:
    return {field: deepcopy(chapter.get(field)) for field in FIELDS}


def main() -> None:
    os.environ["ITALUS_CHAPTER_PLANNING_VNEXT"] = "on"
    results: list[str] = []
    with tempfile.TemporaryDirectory(prefix="italus-location-flow-http-") as raw_root:
        projects_root = Path(raw_root) / "projects"
        shutil.copytree(ROOT / "data" / "projects" / PROJECT_ID, projects_root / PROJECT_ID)

        from app.projects import project_loader

        project_loader.PROJECTS_ROOT = projects_root.resolve()
        from app.api.main import app
        from fastapi.testclient import TestClient

        with TestClient(app) as client:
            url = f"/api/project/{PROJECT_ID}/chapter-plan/1/4"
            chapter = client.get(url).json()["chapter"]
            scope = client.get(
                f"/api/project/{PROJECT_ID}/book-scope/1/chapter-snapshot?chapter_number=4"
            ).json()["book"]
            selections = list(scope.get("selections") or [])

            def selected(record_id: str) -> dict:
                return deepcopy(next(item for item in selections if item.get("record_id") == record_id))

            luca = selected("char_07e57a82d71c4027a501b25ca4514c8d")
            farovald = selected("char_719cd0333a9840efa32e1870e223b939")
            pollino = selected("loc_0ad9ceb86ffc43eba673b5eed17fa55f")
            road = selected("loc_ab596cbfd3a446229f4f15c4e3751684")
            event_a = selected("evt_79812835de3348a08fd2a80ccbba111a")
            event_b = selected("evt_ce7b3f7b09834d2caef92ebde361cbe4")

            base = payload(chapter)
            base["selected_canon_refs"] = [luca, farovald, pollino, road]
            base["location_flow"] = {
                "mode": "ordered_travel",
                "author_confirmed": True,
                "paths": [{
                    "path_id": "main",
                    "traveler_refs": [luca["record_id"]],
                    "stages": [
                        {"location_ref": pollino["record_id"], "role": "depart_from"},
                        {"chapter_local_label": "Roadside village", "parent_location_ref": road["record_id"], "role": "stop_here"},
                        {"location_ref": road["record_id"], "role": "end_here"},
                    ],
                    "destination": {"location_ref": "", "status": ""},
                }],
                "reference_location_ids": [],
            }

            # Empty events are valid and do not become travel evidence.
            base["assigned_event_refs"] = []
            base["event_placements"] = []
            response = client.put(url, json=base)
            assert response.status_code == 200, response.text
            saved = client.get(url).json()["chapter"]
            assert saved["chapter_planning_vnext"]["plan_consistency"]["status"] == "PASS"
            results.append("no-event continuation + explicit travel: PASS")

            # Event add and order are preserved independently of the travel path.
            two_events = payload(saved)
            two_events["assigned_event_refs"] = [event_b, event_a]
            two_events["event_placements"] = [
                {"event_ref": event_b, "position": "opening", "chapter_role": "historical_anchor", "relationship_to_anchor": "", "anchor_event_ref": None, "objective": "Open with the public report."},
                {"event_ref": event_a, "position": "late", "chapter_role": "consequence", "relationship_to_anchor": "consequence_of", "anchor_event_ref": event_b, "objective": "Show its consequence."},
            ]
            response = client.put(url, json=two_events)
            assert response.status_code == 200, response.text
            saved = client.get(url).json()["chapter"]
            assert {item["record_id"] for item in saved["assigned_event_refs"]} == {event_b["record_id"], event_a["record_id"]}
            assert [item["event_ref"]["record_id"] for item in saved["event_placements"]] == [event_b["record_id"], event_a["record_id"]]
            results.append("two-event add/order/placement: PASS")

            # Reorder both arrays as the browser does.
            reordered = payload(saved)
            reordered["assigned_event_refs"] = [event_a, event_b]
            reordered["event_placements"] = list(reversed(reordered["event_placements"]))
            response = client.put(url, json=reordered)
            assert response.status_code == 200, response.text
            saved = client.get(url).json()["chapter"]
            assert saved["event_placements"][0]["event_ref"]["record_id"] == event_a["record_id"]
            results.append("event Earlier/Later reorder: PASS")

            # Remove events without altering Location Flow.
            removed = payload(saved)
            removed["assigned_event_refs"] = []
            removed["event_placements"] = []
            response = client.put(url, json=removed)
            assert response.status_code == 200, response.text
            saved = client.get(url).json()["chapter"]
            assert saved["assigned_event_refs"] == [] and saved["event_placements"] == []
            assert saved["location_flow"]["mode"] == "ordered_travel"
            results.append("event removal preserves Location Flow: PASS")

            # Separate scenes are explicit and do not manufacture travel.
            separate = payload(saved)
            separate["location_flow"] = {
                "mode": "separate_scenes", "author_confirmed": True,
                "scene_locations": [pollino["record_id"], road["record_id"]],
                "reference_location_ids": [],
            }
            response = client.put(url, json=separate)
            assert response.status_code == 200, response.text
            saved = client.get(url).json()["chapter"]
            assert saved["chapter_planning_vnext"]["location_flow"]["policy_mode"] == "multiple_parent_presence_without_inferred_order"
            results.append("separate scenes without inferred travel: PASS")

            # Unconfirmed structured authority must not be persisted.
            unconfirmed = payload(saved)
            unconfirmed["location_flow"] = {**unconfirmed["location_flow"], "author_confirmed": False}
            response = client.put(url, json=unconfirmed)
            assert response.status_code == 422, response.text
            results.append("unconfirmed Location Flow rejected: PASS")

            # Parallel paths survive the same normal author save/reload endpoint.
            parallel = payload(saved)
            parallel["location_flow"] = {
                "mode": "ordered_travel", "author_confirmed": True,
                "paths": [
                    {"path_id": "luca", "traveler_refs": [luca["record_id"]], "stages": [{"location_ref": road["record_id"], "role": "end_here"}]},
                    {"path_id": "farovald", "traveler_refs": [farovald["record_id"]], "stages": [{"location_ref": pollino["record_id"], "role": "end_here"}]},
                ],
            }
            response = client.put(url, json=parallel)
            assert response.status_code == 200, response.text
            saved = client.get(url).json()["chapter"]
            assert [item["path_id"] for item in saved["location_flow"]["paths"]] == ["luca", "farovald"]
            results.append("parallel traveller paths: PASS")

            # The explicit second step compiles the saved plan; save alone never does this.
            status = client.get(f"/api/project/{PROJECT_ID}/chapter-knowledge-pack/1/4/status")
            assert status.status_code == 200, status.text
            assert status.json()["compiler_ready"] is True, status.text
            compiled = client.post(
                f"/api/project/{PROJECT_ID}/chapter-knowledge-pack/1/4/generate",
                json={"prior_ending_context": ""},
            )
            assert compiled.status_code == 200, compiled.text
            after_compile = client.get(
                f"/api/project/{PROJECT_ID}/chapter-knowledge-pack/1/4/status"
            ).json()
            assert after_compile["pack"]["current"] is True, after_compile
            results.append("Save Plan then explicit Update Chapter Knowledge: PASS")

    print("CHAPTER EVENT AND LOCATION FLOW HTTP MATRIX PASS")
    for result in results:
        print("- " + result)
    print("PROJECT DATA: isolated copy only")


if __name__ == "__main__":
    main()
