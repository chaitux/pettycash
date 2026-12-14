# Phase 2 plan - Security design

## Context
The differentiator is a security control, so the threat model has to show exactly which threats the
tokens remove and which still need other controls.

## Steps
1. DFD with trust boundaries; treat LLM output as untrusted.
2. STRIDE table per boundary.
3. OWASP LLM Top 10 (2025) mapping, one mitigation each.
4. AuthN/AuthZ matrix with separation of duties for approvals.
5. Tool least privilege, secrets and key rotation, input/output rules, redaction, audit, supply chain,
   data protection.
6. Progress, CLAUDE.md, commit.

## Verification
Every mitigation names a component from 02 or a check that Phase 6 tests.
