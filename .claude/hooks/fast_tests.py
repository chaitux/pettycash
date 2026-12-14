"""Stop: run the fast unit suite; report failures back once (no loop)."""

import json
import subprocess
import sys
from pathlib import Path

if json.load(sys.stdin).get("stop_hook_active"):
    sys.exit(0)
backend = Path(__file__).resolve().parents[2] / "backend"
r = subprocess.run("uv run pytest -q -x", shell=True, cwd=backend, capture_output=True, text=True)
if r.returncode:
    print("Fast tests failed:\n" + r.stdout[-3000:], file=sys.stderr)
    sys.exit(2)
