COMPOSE = docker compose --env-file .env -f infra/docker-compose.yml
BE = cd backend && uv run

.PHONY: up up-obs up-auth up-ui down test test-int e2e lint fmt migrate seed eval load keys backup restore models

up: .env  ## core stack: postgres, valkey, api, worker, beat
	$(COMPOSE) up -d --build
up-obs: .env  ## core + Prometheus :9090, Grafana :3000, Langfuse :3001, OTel collector
	AO_OTEL_ENDPOINT=http://otel-collector:4318 $(COMPOSE) --profile obs up -d --build
up-auth: .env
	$(COMPOSE) --profile auth up -d --build
up-ui: .env
	$(COMPOSE) --profile ui up -d --build
down:
	$(COMPOSE) --profile obs --profile auth --profile ui down

.env:
	cp .env.example .env
	$(MAKE) keys

keys:  ## write a fresh token root key and dev JWT secret into .env
	@$(BE) python -m agentorch.tokens.keys >> ../.env
	@$(BE) python -m agentorch.tokens.keys --obs >> ../.env

models:  ## pull local models (free)
	ollama pull qwen3:8b && ollama pull qwen3:4b && ollama pull nomic-embed-text

test:
	$(BE) pytest -q
test-int:
	$(BE) pytest -q -m integration
lint:
	$(BE) ruff check . && $(BE) ruff format --check . && $(BE) mypy src
fmt:
	$(BE) ruff format . && $(BE) ruff check --fix .

migrate:
	$(COMPOSE) run --rm migrate
seed:
	$(COMPOSE) run --rm api python -m agentorch.db.seed
eval:  ## injection + benign suites, tokens on vs off (live local model, ~30 min)
	$(BE) python -m evals.run
load:  ## NFR-7: 20 rps against non-LLM endpoints for 30 s (stack must be up)
	$(BE) python -m evals.load
e2e:  ## Playwright against the running UI stack; resets the demo ledger first
	$(COMPOSE) exec -T postgres psql -U agentorch -qc "DELETE FROM payments; UPDATE invoices SET status = 'open'"
	cd frontend && npx playwright test

backup:
	mkdir -p backups && $(COMPOSE) exec -T postgres pg_dump -U agentorch agentorch > backups/agentorch-$$(date +%Y%m%d%H%M%S).sql
restore:
	$(COMPOSE) exec -T postgres psql -U agentorch agentorch < $(FILE)
