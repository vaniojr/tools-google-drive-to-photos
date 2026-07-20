.PHONY: up dev down logs ps test test-backend test-frontend lint format typecheck check \
	migrate migration shell-backend shell-frontend shell-worker

up:
	docker compose up --build

dev:
	docker compose -f compose.yaml -f compose.dev.yaml up --build

down:
	docker compose down

logs:
	docker compose logs -f

ps:
	docker compose ps

test: test-backend test-frontend

test-backend:
	docker compose exec backend pytest

test-frontend:
	docker compose exec frontend npm test

lint:
	docker compose exec backend ruff check .
	docker compose exec backend ruff format --check .
	docker compose exec frontend npm run lint
	docker compose exec frontend npm run format:check

format:
	docker compose exec backend ruff format .
	docker compose exec frontend npm run format

typecheck:
	docker compose exec backend mypy app
	docker compose exec frontend npm run typecheck

check: lint typecheck test

migrate:
	docker compose exec backend alembic upgrade head

migration:
	docker compose exec backend alembic revision --autogenerate

shell-backend:
	docker compose exec backend sh

shell-frontend:
	docker compose exec frontend sh

shell-worker:
	docker compose exec worker sh
