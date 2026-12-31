.PHONY: dev-backend dev-frontend test test-backend test-frontend migrate seed build docker-up

dev-backend:
	cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000

dev-frontend:
	cd frontend && npm run dev

migrate:
	cd backend && .venv/bin/alembic upgrade head

seed:
	cd backend && .venv/bin/python scripts/seed_demo.py

test-backend:
	cd backend && .venv/bin/ruff check app tests && .venv/bin/pytest -v

test-frontend:
	cd frontend && npm test && npm run build

test: test-backend test-frontend

docker-up:
	docker compose up --build -d
