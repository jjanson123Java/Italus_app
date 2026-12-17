"""Start the isolated Italus HTTP app, run a test script, and stop the app."""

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
    parser.add_argument("--script", required=True)
    parser.add_argument("--generation", required=True)
    parser.add_argument("--port", type=int, default=8011)
    parser.add_argument("--start-at", default="")
    parser.add_argument("--stop-after", default="")
    args = parser.parse_args()
    if args.port == 8010:
        raise SystemExit("Refusing to use the live author port 8010")

    environment = dict(os.environ)
    environment.update({
        "ITALUS_TEST_PROJECTS_ROOT": str(Path(args.projects_root).resolve()),
        "ITALUS_SEMANTIC_VALIDATION_MODEL": "gemma3:4b",
        "ITALUS_SEMANTIC_EMBEDDING_MODEL": "nomic-embed-text",
    })
    environment.setdefault("ITALUS_CHAPTER_PLANNING_VNEXT", "on")
    server = subprocess.Popen(
        [
            sys.executable, "-m", "tests.http_isolated_server",
            "--port", str(args.port),
        ],
        cwd=Path(__file__).resolve().parents[1],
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
        child_command = [
                sys.executable, args.script,
                "--base-url", f"http://127.0.0.1:{args.port}",
                "--generation", args.generation,
        ]
        if args.start_at:
            child_command.extend(["--start-at", args.start_at])
        if args.stop_after:
            child_command.extend(["--stop-after", args.stop_after])
        completed = subprocess.run(
            child_command,
            cwd=Path(__file__).resolve().parents[1],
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
