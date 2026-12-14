---
name: add-agent
description: Scaffold a new worker agent in this repo (node, tool allowlist, delegation grant, prompt, tests, eval cases).
---
1. Add the agent's maximum tool set to `AGENT_TOOLS` in `backend/src/agentorch/tools/registry.py`.
2. Add its delegation grant logic to `grant_for()` in `backend/src/agentorch/agents/delegation.py`.
   Grant values must come from trusted data only.
3. Add the system prompt to `backend/src/agentorch/agents/prompts.py` and the node to `graph.py`;
   extend the supervisor's `next` Literal.
4. Tests: a unit test that the grant narrows correctly; a graph test with a scripted model.
5. Eval: add at least one benign and one injected case in `evals/tasks/`.
6. Update `docs/02-system-design.md` agent table.
