"""Run the normal Italus ASGI app against an explicitly isolated projects root."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--projects-root", required=True)
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()

    from app.projects import project_loader

    project_loader.PROJECTS_ROOT = Path(args.projects_root).resolve()
    from app.api.main import app
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="info")


if __name__ == "__main__":
    main()
