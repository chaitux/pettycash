# Progress

## Phase R - Market research (2026-12-14)
- Done: three parallel research passes (frameworks, papers, practitioner pain + repos), prior-art
  searches on 16 candidate ideas, scoring and red-team. Output: `00-market-research.md`.
- Decided: attenuating delegation tokens (ADR 0001). Runner-ups recorded: failure attribution,
  cost-priced escalation.
- Next: requirements.

## Phase 0 - Requirements (2026-12-14)
- Done: `01-requirements.md` (personas, 10 user stories with acceptance criteria, 14 FRs, 11 NFR
  targets), ADR 0002 ($0 stack with licenses), `assumptions.md`.
- Decided: finance back-office domain, Valkey over Redis, heavy services in optional profiles.
- Next: Phase 1 system design (token format, model, vector store ADRs).

## Phase 1 - System design (2026-12-14)
- Done: `02-system-design.md` (architecture, topology, token flow, state, memory, tools, HITL, five
  sequences, ERD and tables, API, queues, capacity estimate, concurrency). ADRs 0003-0006.
- Decided: graph in Celery workers; Biscuit tokens (spike passed); pgvector; LangChain chat models with
  local fallback. Caveat values come only from trusted data.
- Next: Phase 2 security design.

## Phase 2 - Security (2026-12-14)
- Done: `03-security.md` (DFD, STRIDE, OWASP LLM Top 10 2025 mapping, RBAC matrix, tool least
  privilege, secrets and key rotation, redaction, audit hash chain, supply chain, data protection).
- Decided: separation of duties on approvals; LLM output treated as untrusted input.
- Next: Phase 3 scaffold.
