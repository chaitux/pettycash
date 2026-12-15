# Phase 9 - Documentation and portfolio

## Context
Phases R-8 are done; CI is green on GitHub and main is protected (PR only, owner merges).
Phase 9 makes the project readable in five minutes and demoable in three.

## Work
1. README: problem, differentiator, diagram, decisions table, one-command run, demo GIF,
   measured table (numbers from docs/05-evals.md only), license.
2. `docs/04-architecture-overview.md` for a five-minute read, with a real token chain.
3. `docs/demo-script.md`: normal run, escalation, differentiator, 3 minutes.
4. `docs/interview-talking-points.md`: the ten hardest trade-offs.
5. Resume bullets from measured metrics only - delivered outside the public repo.
6. Demo GIF recorded from the real UI against the live local model.
7. Fix doc drift: the design doc still described an approver override removed in Phase 4.

## Verification
Unit and integration suites,
ruff, mypy, ASCII check. CI green on the PR.
