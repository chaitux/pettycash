# ADR 0005 - Vector memory: pgvector instead of ChromaDB

Status: accepted (2026-12-14)

## Context
Long-term memory holds vendor facts and past outcomes, each with provenance and a trust label
(FR-10). The baseline stack suggests ChromaDB.

## Options
- **ChromaDB** (Apache-2.0): purpose-built, simple API. Adds a container and a second store; memory
  rows and their provenance/audit live in different databases, so no single transaction covers both.
- **pgvector** (PostgreSQL License): an extension in the Postgres we already run. Memory, provenance,
  trust label and audit reference commit in one transaction; one backup; SQL filters on trust before
  similarity.

## Decision
pgvector. At this scale (thousands of memories) both are fast enough; one fewer service matters on a
16 GB machine, and transactional provenance matters for memory-poisoning defense.

## Consequences
- Postgres image is `pgvector/pgvector:pg17`.
- If memory grows past what an HNSW index on one node handles, revisit (not expected for this project).
