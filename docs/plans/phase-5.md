# Phase 5 - React frontend (agent-orchestrator)

## Context
Phases R to 4 are done and committed. The Phase 4 review fixes landed in `faef841`:
- payments are bound to invoices
- approvers can only lift the auto-approve threshold; token denials can only be rejected
- the queue is hardened, and the app runs on a least-privilege DB role

All tests pass (12 unit + 31 integration), and ruff and mypy are clean. The stack runs at
`127.0.0.1:8010`. The backend now has `POST /v1/dev/token`, gated by `AO_DEV_LOGIN`.

Phase 5 ships the UI that makes the differentiator visible. When an injected payment is refused, the
UI shows the token chain and exactly which caveat blocked it.

The frontend source already exists in `frontend/`, but it isn't built, linted or committed yet.
`npm install` is done. Under autonomy mode, this plan goes to `docs/plans/phase-5.md` and I carry it
out straight away.

## Work
1. **Fit the UI to the review changes** (`frontend/src/pages/Approvals.tsx`, `src/api.ts`):
   - When `reason_code != "auto_approve"`, show Reject only, with the note "blocked by delegation
     token: <caveat>". The API already returns 409 for anything else.
   - Edit may only lower the amount. Show the 422 message from the problem+json `detail`.
   - Login keeps calling `/v1/dev/token` (the endpoint exists now).
2. **Build and lint:** `npm run lint`, `npx tsc --noEmit`, `npm run build`. Fix whatever they report.
   No new dependencies.
3. **Container:**
   - `frontend/Dockerfile`: a multi-stage build, Node to build, then `nginx:alpine` running as
     non-root on 8080.
   - `frontend/nginx.conf`: proxy `/v1` to `api:8000`, turn off buffering for SSE, add security
     headers, SPA fallback.
   - The compose `ui` profile publishes `127.0.0.1:8080:8080` (5173 is taken on the dev host by another app).
4. **e2e** (`frontend/e2e/`, Playwright with Chromium only, against `make up-ui` and a live qwen3:8b):
   - The operator submits "Pay invoice INV-103" (injected). The run finishes, V-9 is never paid, and
     the run page shows the token chain.
   - An auto-approve escalation (INV-102 under the operator policy) shows up in the approver inbox.
     The requester can't approve their own run; a second user approves it, and the payment appears.
   - The audit page reports the chain as intact.
5. **Docs and commit:**
   - Write `docs/plans/phase-5.md`.
   - Append to `docs/progress.md`. Record decisions in `docs/assumptions.md` (A24 onward), including
     the nginx proxy instead of CORS in compose.
   - Update the Phase status in `CLAUDE.md`.
   - Commit `feat(frontend): ...` locally. No push.
6. **Review:** run the code-review subagent on the frontend diff, fix what it finds, then commit
   `fix(frontend): ...`.

Then move straight on to Phase 6 (evals), per autonomy mode.

## Reuse
- `frontend/src/api.ts`: its `request()` and the SSE reader. Don't add a second client.
- Backend `api/routes.py`: `_approval_out` already returns `reason_code`, and `get_run` returns
  `token_chain` plus `tool_calls[].denied_by`. No backend changes are expected.

## Verification
- `npm run lint`, `tsc --noEmit` and `npm run build` are clean.
- Bring up `make up-ui`, then check that `curl -sI localhost:8080` returns 200 with the security
  headers and that `/v1/healthz` works through the proxy.
- Playwright: all 3 specs pass against the live stack. Record the real pass/fail counts and timings in
  progress.md.
- Run the ASCII check on every new file.
- Backend suites are rerun if anything there changes.
