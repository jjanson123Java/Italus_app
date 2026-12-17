"""Windows-safe entry point for the isolated Italus HTTP test server."""

from __future__ import annotations

import argparse
import asyncio

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    if args.port == 8010:
        raise SystemExit("Refusing to use the live author port 8010")
    # CPython's Proactor loop can hang while creating its internal socketpair
    # under the managed Windows test host.  The production server is not
    # changed; the isolated HTTP harness uses the supported selector policy.
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    uvicorn.run(
        "tests.http_isolated_app:app",
        host="127.0.0.1",
        port=args.port,
        log_level="info",
    )


if __name__ == "__main__":
    main()
