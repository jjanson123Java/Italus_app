"""Run the billable two-pass author workflow against a copied project."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys
import time


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--projects-root", required=True)
    parser.add_argument("--project", default="italus-saga")
    parser.add_argument("--book", type=int, required=True)
    parser.add_argument("--chapter", type=int, required=True)
    parser.add_argument("--scenario", required=True)
    parser.add_argument("--max-cost-usd", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--port", type=int, default=8037)
    args = parser.parse_args()
    if args.port == 8010:
        raise SystemExit("Refusing to use the live author port 8010")

    root = Path(__file__).resolve().parents[1]
    environment = dict(os.environ)
    environment.update({
        "ITALUS_TEST_PROJECTS_ROOT": str(Path(args.projects_root).resolve()),
        "ITALUS_CHAPTER_PLANNING_VNEXT": "on",
        "ITALUS_SEMANTIC_VALIDATION_MODEL": "gemma3:4b",
        "ITALUS_SEMANTIC_EMBEDDING_MODEL": "nomic-embed-text",
    })
    server = subprocess.Popen(
        [sys.executable, "-m", "tests.http_isolated_server", "--port", str(args.port)],
        cwd=root,
        env=environment,
    )
    try:
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            if server.poll() is not None:
                raise SystemExit(f"Isolated server exited with {server.returncode}")
            try:
                with socket.create_connection(("127.0.0.1", args.port), timeout=1):
                    break
            except OSError:
                time.sleep(0.25)
        else:
            raise SystemExit("Isolated server did not open its port")

        completed = subprocess.run(
            [
                sys.executable,
                "tests/http_chapter_planning_vnext_live_e2e.py",
                "--base-url", f"http://127.0.0.1:{args.port}",
                "--projects-root", str(Path(args.projects_root).resolve()),
                "--project", args.project,
                "--book", str(args.book),
                "--chapter", str(args.chapter),
                "--scenario", args.scenario,
                "--max-cost-usd", args.max_cost_usd,
                "--output", args.output,
                "--execute",
            ],
            cwd=root,
            env=environment,
            check=False,
        )
        raise SystemExit(completed.returncode)
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
