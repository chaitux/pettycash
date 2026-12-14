"""PostToolUse: format and lint the file that was just written."""

import json
import subprocess
import sys
from pathlib import Path

path = Path(json.load(sys.stdin).get("tool_input", {}).get("file_path", ""))
root = Path(__file__).resolve().parents[2]
if path.suffix == ".py" and (root / "backend") in path.parents:
    cmd = f"uv run ruff format {path} && uv run ruff check --fix --quiet {path}"
    r = subprocess.run(cmd, shell=True, cwd=root / "backend", capture_output=True, text=True)
elif path.suffix in {".ts", ".tsx", ".css"} and (root / "frontend") in path.parents:
    cmd = f"npx --no-install prettier --write {path} && npx --no-install eslint {path}"
    r = subprocess.run(cmd, shell=True, cwd=root / "frontend", capture_output=True, text=True)
else:
    sys.exit(0)
if r.returncode:
    print((r.stdout + r.stderr)[-2000:], file=sys.stderr)
    sys.exit(2)  # feed lint errors back so they get fixed
