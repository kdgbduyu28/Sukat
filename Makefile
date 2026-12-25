# Sukat: common commands. Run `make help` to list them.
.PHONY: help db-init db-up db-down psql migrate seed seed-demo seed-small summaries bench api web test test-api test-web test-e2e lint

help:
	@grep -E '^[a-z0-9-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "  %-12s %s\n", $$1, $$2}'

db-init: ## Create and start the local Postgres cluster (port 5434)
	./scripts/pg.sh init

db-up: ## Start Postgres
	./scripts/pg.sh up

db-down: ## Stop Postgres
	./scripts/pg.sh down

psql: ## Open a SQL shell on the sukat database
	./scripts/pg.sh psql

migrate: ## Apply Django migrations
	cd backend && uv run python manage.py migrate

seed: migrate ## Generate the full dataset (1M respondents, ~10M ratings) + summaries
	cd backend && uv run python manage.py seed_survey --respondents 1000000

seed-demo: migrate ## The live demo's size (100k respondents, fits Neon's free 0.5 GB)
	cd backend && uv run python manage.py seed_survey --respondents 100000

seed-small: migrate ## Generate a small dataset (20k respondents) for quick checks
	cd backend && uv run python manage.py seed_survey --respondents 20000

summaries: ## Rebuild the summary tables from the raw data
	cd backend && uv run python manage.py build_summaries

bench: ## Time every metric on raw vs summary tables
	cd backend && uv run python manage.py bench_metrics

api: ## Run the Django API on :8000
	cd backend && uv run python manage.py runserver 8000

web: ## Run the React dashboard on :5173
	cd frontend && npm run dev

test: test-api test-web ## Run the backend and frontend tests

test-api:
	cd backend && uv run pytest

test-web:
	cd frontend && npm test

test-e2e: ## Browser and accessibility tests (own database, sukat_e2e)
	./scripts/pg.sh psql -tAc "SELECT 1 FROM pg_database WHERE datname = 'sukat_e2e'" | grep -q 1 \
		|| ./scripts/pg.sh psql -c "CREATE DATABASE sukat_e2e"
	cd frontend && npm run e2e

lint: ## Lint backend and typecheck frontend
	cd backend && uv run ruff check .
	cd frontend && npx tsc --noEmit
