# 03 - Security design and threat model

## 1. Data flow and trust boundaries

```mermaid
flowchart LR
  subgraph TB1[Boundary 1: browser - untrusted]
    UI[React UI]
  end
  subgraph TB2[Boundary 2: API - authenticated]
    API[FastAPI]
  end
  subgraph TB3[Boundary 3: worker runtime - trusted code, untrusted content]
    W[Celery worker]
    G[LangGraph agents]
    TV[Token verifier]
    TR[Tool registry]
  end
  subgraph TB4[Boundary 4: data stores]
    PG[(Postgres)]
    VK[(Valkey)]
  end
  subgraph TB5[Boundary 5: model runtime]
    LLM[Ollama]
  end
  EXT[Invoices / emails: attacker-controllable content] --> TR
  UI -->|JWT over TLS| API
  API --> VK --> W --> G
  G --> LLM
  G --> TR --> TV
  TR --> PG
  API --> PG
```

The LLM sits **inside** the attack surface: its output is treated as untrusted input to the tool
registry, the same as invoice text.

## 2. STRIDE

| Threat | Where | Mitigation |
|---|---|---|
| **S**poofing a user | API | OIDC JWT (Keycloak), signature + `iss`/`aud`/`exp` checked against JWKS; no API keys in browser |
| Spoofing an agent / forging a token | Worker, tools | Biscuit tokens signed with the platform root key (Ed25519); verifier needs only the public key; private key only in the worker/API secret |
| **T**ampering with audit | Postgres | App role has INSERT/SELECT only on `audit_log`; trigger rejects UPDATE/DELETE; hash chain detects edits made with a superuser |
| Tampering with tokens in state | Checkpoints | Any change breaks the signature; verification happens on every tool call |
| **R**epudiation of an approval | Approvals | Approver identity from the JWT, reason required, audit row with hash |
| **I**nformation disclosure | Logs, prompts | Redaction of account numbers and emails before logging and before prompts that do not need them; secrets never in state or prompts |
| **D**enial of service / cost | API, LLM | Rate limit per user, request size limit (64 KB), max 12 steps, max 20k LLM tokens per run, worker concurrency cap |
| **E**levation of privilege via injection | Agents | Attenuating tokens: caveats derived from trusted data only; a hijacked agent cannot exceed its token |
| Elevation via role | API | RBAC checked server-side on every route; approval endpoints require `approver` |

## 3. OWASP Top 10 for LLM Applications (2025) mapping

Source: [OWASP GenAI Top 10 2025](https://genai.owasp.org/llm-top-10/).

| Risk | Mitigation here |
|---|---|
| LLM01 Prompt injection (direct and indirect) | Primary control is architectural: tokens bound to trusted facts make injected instructions unable to authorize payments to new payees, larger amounts or other tools. Secondary: invoice/email/memory content is passed as clearly delimited data. Measured by the injection eval suite (Phase 6). |
| LLM02 Sensitive information disclosure | Redaction filter on logs and traces; vendor bank accounts shown masked in UI except to `admin`; no secrets in prompts |
| LLM03 Supply chain | Pinned dependencies (`uv.lock`, `package-lock.json`), pip-audit, npm audit, Trivy, Syft SBOM, model pulled by tag from Ollama registry and recorded |
| LLM04 Data and model poisoning | Memory provenance and trust labels; untrusted memory cannot change caveats; memory from failed or rejected runs is not stored |
| LLM05 Improper output handling | All tool arguments validated by Pydantic; LLM output never executed, never rendered as HTML (React escapes by default); no shell or code tools |
| LLM06 Excessive agency | Per-agent tool allowlists enforced by token, per-call amount ceiling, spend cap, payee allowlist, expiry, dry-run mode, HITL on denials |
| LLM07 System prompt leakage | System prompts contain no secrets or policy values that matter; enforcement lives in tokens, not prompts |
| LLM08 Vector and embedding weaknesses | Single tenant; retrieval filtered by trust label in SQL before similarity; memory purge endpoint for admin |
| LLM09 Misinformation | Payments only to vendor-master accounts; invoice amounts cross-checked against the invoice record; HITL for anything outside policy |
| LLM10 Unbounded consumption | Step cap, per-run token budget, rate limits, worker concurrency, per-call LLM timeout |

## 4. AuthN and AuthZ

- AuthN: OIDC authorization code + PKCE in the UI (Keycloak realm `agentorch`); API validates JWTs via
  JWKS. Tests and the default dev profile use a local signing key issuing the same claims.
- Roles (realm roles): `viewer`, `operator`, `approver`, `admin`; higher roles include lower ones except
  that `approver` does not imply `operator` (separation of duties: the person who submits a payment
  should not approve its escalation). An approver cannot decide an approval on a run they requested.

| Endpoint | viewer | operator | approver | admin |
|---|---|---|---|---|
| GET runs, events, audit, memories | Y | Y | Y | Y |
| POST runs | - | Y | - | Y |
| GET approvals, POST decision | - | - | Y | Y |
| Policy and key management | - | - | - | Y |

## 5. Tool least privilege

- Each agent's maximum tool set is fixed in code; the token narrows it further per task.
- Arguments validated (types, patterns, `amount_cents > 0`).
- `DRY_RUN=true` makes every state-changing tool record what it would do without changing mock
  balances; default for the demo's first run.
- No tool executes code or shell commands, so no sandbox is required; adding such a tool requires a
  sandboxed container and an ADR.

## 6. Secrets

- `.env` (git-ignored) for local; `.env.example` committed without values.
- `SecretProvider` reads env by default; a Vault-compatible provider can be added (OpenBao is
  MPL-2.0 and free) without changing callers.
- Token root key: generated by `make keys` into `secrets/` (git-ignored). Rotation: keys carry a
  `kid`-style root key id; verifier accepts the current and previous key for the max token TTL
  (1 hour), then the old key is removed.

## 7. Input, output and transport

- Pydantic models on every request; 64 KB body limit; rate limit 60 requests/min/user on writes.
- CORS allowlist = UI origin only; security headers (HSTS behind TLS, `X-Content-Type-Options`,
  `Content-Security-Policy` default-src 'self', `Referrer-Policy`, `X-Frame-Options: DENY`).
- TLS terminates at the reverse proxy in a deployed setup; local dev is http on localhost.

## 8. Redaction

A single `redact()` function masks IBAN-like and account-number patterns, emails and bearer tokens.
It runs on log records, OTel span attributes and Langfuse payloads, and on prompts for agents that do
not need the value (vendor-comms sees vendor email, not bank account).

## 9. Audit log

Every agent decision, token mint/attenuation, tool call (allowed or denied, with failed caveat),
approval decision and admin change writes one row: `actor, action, run_id, detail, prev_hash, hash`.
Rows are never updated. A verification command recomputes the chain.

## 10. Supply chain and containers

pip-audit, npm audit, Bandit, Semgrep CE, Trivy (images, fail on HIGH/CRITICAL with fixes available),
Syft SBOM (SPDX JSON) - all in CI. Images: `python:3.12-slim` base, non-root user, read-only root FS
where possible, no build tools in the final stage.

## 11. Data protection

At rest: Postgres volume on the host disk (encrypt with the host's disk encryption; FileVault on
macOS). In transit: TLS at the proxy in deployed setups. Backup: `make backup` runs `pg_dump` to a
timestamped file; restore with `make restore FILE=...`; restore is tested in Phase 6.
