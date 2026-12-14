---
name: phase-close
description: Checklist to run before ending a phase in this repo.
---
1. `make lint` and `make test` pass (and `make test-int` if the phase touched DB or queue code).
2. Run the security-reviewer and code-reviewer subagents on the phase diff; fix or log findings in
   `docs/progress.md`.
3. ASCII check: `perl -CSD -ne 'print "$ARGV:$.: $_" if /[^\x00-\x7F]/' $(git diff --name-only)`.
4. Docs: `docs/progress.md` summary, CLAUDE.md phase status, any new ADR or assumption.
5. Commit with a Conventional Commit message.
