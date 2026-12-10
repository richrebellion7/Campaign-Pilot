.PHONY: setup up down migrate seed dev test lint eval rebuild-index

PROVIDER ?= groq
REPEATS ?= 1

setup:
	cd backend && uv sync
	cd frontend && npm install

up:
	docker compose up -d postgres backend frontend

down:
	docker compose down

migrate:
	cd backend && uv run alembic upgrade head

seed:
	cd backend && uv run python scripts/generate_synthetic_data.py

dev:
	cd backend && uv run uvicorn app.main:app --reload --port 8000

test:
	cd backend && uv run pytest -m "not llm" --cov=app --cov-report=term-missing

lint:
	cd backend && uv run ruff check app tests ../evals scripts
	cd backend && uv run ruff format --check app tests ../evals scripts
	cd backend && uv run mypy app
	cd frontend && npm run lint

eval:
	cd backend && uv run python ../evals/run_evals.py --provider $(PROVIDER) --repeats $(REPEATS)

rebuild-index:
	cd backend && uv run python scripts/rebuild_faiss_index.py
