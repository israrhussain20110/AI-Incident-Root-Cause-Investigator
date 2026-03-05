# Makefile for AI Incident Root Cause Investigator
# Usage: make <target>

.PHONY: help install dev test lint bench docker-up docker-down clean

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# ── Setup ────────────────────────────────────────────────────────────────

install: ## Install backend + frontend dependencies
	cd backend && pip install -r requirements.txt
	cd frontend && npm install

dev: ## Start development servers (backend + frontend)
	@echo "Starting backend..."
	cd backend && uvicorn main:app --host 0.0.0.0 --port 8000 --reload &
	@echo "Starting frontend..."
	cd frontend && npm run dev &
	@echo "Backend: http://localhost:8000  |  Frontend: http://localhost:5173"

# ── Testing ──────────────────────────────────────────────────────────────

test: ## Run test suite
	cd backend && python -m pytest ../tests/ -v --tb=short -q

test-cov: ## Run tests with coverage report
	cd backend && python -m pytest ../tests/ -v --tb=short --cov=. --cov-report=term-missing

test-watch: ## Run tests in watch mode
	cd backend && python -m pytest ../tests/ -v --tb=short -f

# ── Quality ──────────────────────────────────────────────────────────────

lint: ## Run linting checks
	cd backend && python -m ruff check . --fix
	cd frontend && npx eslint src/ --fix 2>/dev/null || true

format: ## Auto-format code
	cd backend && python -m ruff format .

typecheck: ## Run type checking
	cd backend && python -m mypy . --ignore-missing-imports || true

# ── Benchmarks ───────────────────────────────────────────────────────────

bench: ## Run evaluation benchmarks
	cd backend && python -m eval.runner

# ── Docker ───────────────────────────────────────────────────────────────

docker-up: ## Start all services via Docker Compose
	docker compose up -d --build

docker-down: ## Stop all services
	docker compose down

docker-logs: ## Tail backend logs
	docker logs -f irca-backend

docker-restart: ## Restart backend (picks up code changes)
	docker compose restart backend

# ── Utilities ────────────────────────────────────────────────────────────

seed: ## Seed a test incident via mock_test.py
	cd backend && python mock_test.py

clean: ## Remove build artifacts and caches
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	rm -rf frontend/dist backend/data/*.db
