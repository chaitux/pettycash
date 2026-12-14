# ADR 0001 - Differentiator: attenuating delegation tokens

Status: accepted (2026-12-14)

## Context
Phase R (`docs/00-market-research.md`) found that supervisor delegation, checkpointing, HITL pause,
tracing and pluggable memory are commodity. It shortlisted five survivors of a prior-art search.

## Options
1. Attenuating delegation tokens (score: novelty 4, pain 4, depth 5, feasibility 4, demo 4, measurable 5)
2. Counterfactual failure attribution (4, 5, 5, 2, 5, 4)
3. Cost-priced escalation (3, 4, 4, 4, 3, 4)

## Decision
Option 1. Highest combined feasibility and measurability under the $0 constraint: enforcement is in
code, so results do not depend on model quality, and attack success is a deterministic metric.

## Consequences
- Token minting and verification are core components, not middleware.
- Runner-ups 2 and 3 stay documented in the research doc; switching later means replacing the token
  service with an attribution service (2) or the escalation policy (3), with the rest of the platform
  unchanged.
