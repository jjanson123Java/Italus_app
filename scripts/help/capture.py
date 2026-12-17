"""Generate the manual figures from an isolated studio. Run with the project's Python."""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

def main():
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=here.parents[1])
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    dest = (args.out or root / "frontend/assets/manual").resolve()
    dest.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="italus-manual-") as temp:
        demo = Path(temp)
        for name in ("app", "frontend"):
            shutil.copytree(root/name, demo/name, ignore=shutil.ignore_patterns("__pycache__", "manual"))
        shutil.copyfile(here/"demo.py", demo/"demo.py")
        env = {k:v for k,v in os.environ.items() if not k.startswith("ITALUS_")}
        server = subprocess.Popen([sys.executable, "-B", "demo.py"], cwd=demo, env=env)
        try:
            for _ in range(300):
                if server.poll() is not None: raise RuntimeError("Demo server exited")
                if (demo/"port").exists(): break
                time.sleep(.1)
            port = int((demo/"port").read_text())
            subprocess.run(["node",str(here/"figures.cjs"),str(port),str(dest)],check=True)
        finally:
            server.terminate()
            server.wait(timeout=15)

if __name__ == "__main__":
    main()

