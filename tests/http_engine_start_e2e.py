"""Exercise the author-facing local-engine start endpoint on an isolated server."""

from __future__ import annotations

import argparse
import json

from http_chapter2_author_workflow_e2e import request_json, require


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8011")
    parser.add_argument("--generation", required=True)  # runner compatibility
    args = parser.parse_args()
    require(args.base_url.rstrip("/") != "http://127.0.0.1:8010", "Refusing live port 8010")

    status_code, before = request_json(args.base_url.rstrip("/") + "/api/engine/local-semantic/status")
    require(status_code == 200, f"Engine status failed: {status_code}: {before}")
    status_code, started = request_json(
        args.base_url.rstrip("/") + "/api/engine/local-semantic/start",
        body={},
    )
    require(status_code == 200, f"Engine start failed: {status_code}: {started}")
    require(started.get("ready") is True, f"Engine did not become ready: {started}")
    require(started.get("model") == "gemma3:4b", f"Unexpected local model: {started}")
    print(json.dumps({"status": "PASS", "before": before, "after": started}, indent=2))


if __name__ == "__main__":
    main()
