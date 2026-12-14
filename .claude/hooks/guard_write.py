"""PreToolUse: block writes to .env files and content that looks like a secret."""

import json
import re
import sys
from pathlib import Path

SECRET = re.compile(
    r"(sk-[A-Za-z0-9_-]{20,}|sk-ant-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|AO_TOKEN_PRIVATE_KEY=[0-9a-f]{64}"
    r"|AO_DEV_JWT_SECRET=[0-9a-f]{32,})"
)

event = json.load(sys.stdin)
args = event.get("tool_input", {})
path = Path(args.get("file_path", ""))
if path.name.startswith(".env") and path.name != ".env.example":
    print(f"Blocked: {path.name} holds secrets; edit .env.example instead.", file=sys.stderr)
    sys.exit(2)
text = args.get("content") or args.get("new_string") or ""
if SECRET.search(text):
    print("Blocked: content looks like a secret or API key.", file=sys.stderr)
    sys.exit(2)
