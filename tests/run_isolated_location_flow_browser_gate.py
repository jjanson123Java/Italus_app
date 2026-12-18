"""Start an isolated Italus server, run the real Chromium Location Flow gate, stop it."""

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
    parser.add_argument("--chrome", required=True)
    parser.add_argument("--port", type=int, default=8031)
    parser.add_argument("--debug-port", type=int, default=9234)
    args = parser.parse_args()
    if args.port == 8010:
        raise SystemExit("Refusing to use the live author port 8010")

    root = Path(__file__).resolve().parents[1]
    environment = dict(os.environ)
    environment.update({
        "ITALUS_TEST_PROJECTS_ROOT": str(Path(args.projects_root).resolve()),
        "ITALUS_CHAPTER_PLANNING_VNEXT": "on",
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
                "tests/http_chapter_location_flow_browser_e2e.py",
                "--base-url", f"http://127.0.0.1:{args.port}",
                "--chrome", args.chrome,
                "--debug-port", str(args.debug_port),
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
