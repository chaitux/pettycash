# Phase 1 plan - System design

## Context
Requirements are fixed (`01-requirements.md`). Phase 1 decides how the system is built, with the token
service as a core component.

## Steps
1. Spike the token library before designing around it: biscuit-python 0.4.0 has py3.12 wheels for macOS
   arm64 and Linux; a spike confirmed that an appended block restricts tool and amount, and that
   authorization fails outside the caveats.
2. Write ADRs: 0003 runtime architecture (3 alternatives), 0004 token format, 0005 pgvector vs
   ChromaDB, 0006 LLM provider layer.
3. Write `02-system-design.md`: component diagram, agent topology, state schema, token flow, memory,
   tool layer, HITL, sequence diagrams (happy, escalation, tool failure, provider outage, token denial),
   ERD and schema, API, queue design, capacity estimate, consistency and idempotency.
4. Record assumptions, update progress and CLAUDE.md, commit.

## Verification
Every Mermaid block parses (checked visually in Phase 9 on GitHub); ASCII check; every FR from
01 maps to a component in 02.
