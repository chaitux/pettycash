# Phase 8 - CI/CD

## Context
The repo is public on GitHub, so GitHub Actions is free. Phase 8 makes every push prove what the
docs claim: lint, types, unit and integration tests (real Postgres via testcontainers), the
coverage floor, the deterministic eval gate (a fully fooled worker must be contained), and free
security scanners. Images are scanned and get an SBOM; tagged releases publish images to GHCR.

## Pipeline (.github/workflows/ci.yml)
- **backend**: uv, ruff check + format check, mypy strict, pytest unit + integration with
  coverage >= 80% (includes `tests/test_evals.py`, the eval gate).
- **frontend**: npm ci, eslint + prettier, tsc, vite build.
- **security**: Bandit, Semgrep CE rules (no login, metrics off), pip-audit, npm audit
  (high and above), Trivy filesystem scan (vulns, secrets, misconfig).
- **images**: build backend and frontend images, Trivy image scan (fail on HIGH/CRITICAL with a
  fix available), Syft SBOMs (SPDX JSON) as artifacts.
- **release** (.github/workflows/release.yml): on `v*` tags, push both images to ghcr.io.
- Actions pinned to commit SHAs; least-privilege `permissions`; concurrency cancels stale runs.
- Dependabot for uv/pip, npm, GitHub Actions and Docker base images.

## Not in CI
- Live-model evals and Playwright e2e: they need Ollama and a 5 GB model; GitHub's free runners
  are not suited. They stay `make eval` / `make e2e`, results committed under `backend/evals/results`.
- Kubernetes (stretch) is not done; compose is the supported deployment.

## Verification
Every scanner runs locally first and findings are fixed or justified; actionlint validates the
workflows; then push and confirm the first run is green with `gh run watch`.
