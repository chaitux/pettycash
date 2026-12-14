---
name: add-tool
description: Scaffold a new tool (Pydantic args, token facts, timeout, idempotency, dry-run, audit, tests).
---
1. Define a Pydantic args model and a function in `backend/src/agentorch/tools/finance.py`; register
   it with `@tool_def(name=..., money=..., timeout_s=...)`.
2. Return `CallFacts` fields from the args (amount, payee, recipient) in the registration so the token
   check sees them. Never derive facts from free text.
3. State-changing tools must honor `dry_run` and use the registry's idempotency key.
4. Add it to the right agents in `AGENT_TOOLS` and to the role policies migration if roles need it.
5. Tests: allowed call, denied call (each caveat it reports), idempotent repeat, dry-run.
