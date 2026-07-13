# Meridian Expense POC — local orchestration
# Requires: Python 3.12 and Node.js 22

SHELL := /bin/bash
.DEFAULT_GOAL := help

ROOT        := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
BACKEND     := $(ROOT)/backend
FRONTEND    := $(ROOT)/frontend
VENV        := $(BACKEND)/.venv
VENV_BIN    := $(VENV)/bin
PYTHON_MIN  := 3.12
NODE_MIN    := 22

# Prefer explicit versioned binaries; fall back to python3/node and validate.
PYTHON ?= $(shell command -v python3.12 2>/dev/null || command -v python3 2>/dev/null)
NODE   ?= $(shell command -v node 2>/dev/null)
NPM    ?= $(shell command -v npm 2>/dev/null)
DOCKER ?= $(shell command -v docker 2>/dev/null)

BACKEND_ENV_REQUIRED := APP_NAME APP_ENV API_V1_PREFIX DATABASE_URL CORS_ORIGINS \
	CORS_ALLOW_CREDENTIALS LOG_LEVEL UPLOAD_DIR MAX_UPLOAD_BYTES RECEIPT_RETENTION_DAYS \
	OCR_PROVIDER OCR_TIMEOUT_SECONDS OCR_MAX_ATTEMPTS \
	NETSUITE_PROVIDER NETSUITE_TIMEOUT_SECONDS NETSUITE_MAX_ATTEMPTS
FRONTEND_ENV_REQUIRED := VITE_API_BASE_URL VITE_DEMO_EMPLOYEE_NUMBER

.PHONY: help check-tools setup-tools doctor \
	venv install install-backend install-frontend env env-check \
	migrate backend frontend up down build logs ps restart \
	lint test test-backend test-frontend build-frontend \
	clean clean-deps

help: ## Show available targets
	@awk 'BEGIN {FS = ":.*##"; printf "\nMeridian Expense POC\n\nUsage: make <target>\n\n"} \
		/^[a-zA-Z0-9_-]+:.*##/ { printf "  %-18s %s\n", $$1, $$2 }' $(MAKEFILE_LIST)
	@printf "\nPinned runtimes: Python $(PYTHON_MIN).x, Node.js $(NODE_MIN).x\n\n"

# ---------------------------------------------------------------------------
# Tooling
# ---------------------------------------------------------------------------

check-tools: ## Verify Python 3.12 and Node.js 22 are available
	@if [ -z "$(PYTHON)" ]; then \
		echo "error: Python $(PYTHON_MIN) not found. Run: make setup-tools"; exit 1; \
	fi
	@ver=$$($(PYTHON) -c 'import sys; print("%d.%d" % sys.version_info[:2])'); \
	if [ "$$ver" != "$(PYTHON_MIN)" ]; then \
		echo "error: need Python $(PYTHON_MIN), found $$ver ($$($(PYTHON) --version 2>&1))"; \
		echo "hint: make setup-tools   # or install python@$(PYTHON_MIN)"; exit 1; \
	fi
	@if [ -z "$(NODE)" ] || [ -z "$(NPM)" ]; then \
		echo "error: Node.js $(NODE_MIN) / npm not found. Run: make setup-tools"; exit 1; \
	fi
	@major=$$($(NODE) -p 'process.versions.node.split(".")[0]'); \
	if [ "$$major" != "$(NODE_MIN)" ]; then \
		echo "error: need Node.js $(NODE_MIN).x, found $$($(NODE) --version)"; \
		echo "hint: make setup-tools   # or install node@$(NODE_MIN)"; exit 1; \
	fi
	@echo "OK  $$($(PYTHON) --version)  ($$($(PYTHON) -c 'import sys; print(sys.executable)'))"
	@echo "OK  Node $$($(NODE) --version) / npm $$($(NPM) --version)"

setup-tools: ## Install Python 3.12 and Node.js 22 via Homebrew (macOS)
	@command -v brew >/dev/null || { echo "error: Homebrew not found (https://brew.sh)"; exit 1; }
	brew install python@$(PYTHON_MIN) node@$(NODE_MIN)
	@echo ""
	@echo "Add these to your shell PATH if needed:"
	@echo "  export PATH=\"$$(brew --prefix python@$(PYTHON_MIN))/bin:\$$PATH\""
	@echo "  export PATH=\"$$(brew --prefix node@$(NODE_MIN))/bin:\$$PATH\""
	@echo ""
	@echo "Then re-run: make check-tools && make install"
	@if [ -x "/Applications/Python $(PYTHON_MIN)/Install Certificates.command" ]; then \
		echo "Fixing Python SSL certificates..."; \
		"/Applications/Python $(PYTHON_MIN)/Install Certificates.command" || true; \
	fi

doctor: ## Report toolchain, env files, and project status
	@$(MAKE) check-tools || true
	@$(MAKE) env-check || true
	@echo "Docker: $$(if [ -n "$(DOCKER)" ]; then $(DOCKER) --version; else echo missing; fi)"
	@if [ -n "$(DOCKER)" ]; then \
		if $(DOCKER) info >/dev/null 2>&1; then echo "Docker daemon: running"; \
		else echo "Docker daemon: not running (start Docker Desktop)"; fi; \
	fi
	@echo "Backend venv: $$(if [ -x "$(VENV_BIN)/python" ]; then echo present; else echo missing — run make install; fi)"
	@echo "Frontend modules: $$(if [ -d "$(FRONTEND)/node_modules" ]; then echo present; else echo missing — run make install; fi)"

# ---------------------------------------------------------------------------
# Dependencies
# ---------------------------------------------------------------------------

venv: check-tools ## Create backend virtualenv with Python 3.12
	@if [ ! -x "$(VENV_BIN)/python" ]; then \
		$(PYTHON) -m venv "$(VENV)"; \
		echo "Created $(VENV)"; \
	else \
		echo "Using existing $(VENV)"; \
	fi
	@venv_ver=$$("$(VENV_BIN)/python" -c 'import sys; print("%d.%d" % sys.version_info[:2])'); \
	if [ "$$venv_ver" != "$(PYTHON_MIN)" ]; then \
		echo "error: venv Python is $$venv_ver, expected $(PYTHON_MIN). Remove backend/.venv and re-run."; exit 1; \
	fi

env: ## Create local .env files from examples when missing
	@if [ ! -f "$(BACKEND)/.env.example" ] || [ ! -f "$(FRONTEND)/.env.example" ]; then \
		echo "error: missing .env.example templates"; exit 1; \
	fi
	@if [ ! -f "$(BACKEND)/.env" ]; then \
		cp "$(BACKEND)/.env.example" "$(BACKEND)/.env"; \
		echo "Created backend/.env"; \
	else \
		echo "OK  backend/.env"; \
	fi
	@if [ ! -f "$(FRONTEND)/.env" ]; then \
		cp "$(FRONTEND)/.env.example" "$(FRONTEND)/.env"; \
		echo "Created frontend/.env"; \
	else \
		echo "OK  frontend/.env"; \
	fi
	@$(MAKE) env-check

env-check: ## Verify required keys exist in backend/.env and frontend/.env
	@missing=0; \
	if [ ! -f "$(BACKEND)/.env" ]; then echo "error: backend/.env missing — run make env"; exit 1; fi; \
	if [ ! -f "$(FRONTEND)/.env" ]; then echo "error: frontend/.env missing — run make env"; exit 1; fi; \
	for key in $(BACKEND_ENV_REQUIRED); do \
		if ! grep -E "^$${key}=" "$(BACKEND)/.env" >/dev/null; then \
			echo "error: backend/.env missing $${key}"; missing=1; \
		fi; \
	done; \
	for key in $(FRONTEND_ENV_REQUIRED); do \
		if ! grep -E "^$${key}=" "$(FRONTEND)/.env" >/dev/null; then \
			echo "error: frontend/.env missing $${key}"; missing=1; \
		fi; \
	done; \
	if [ "$$missing" -ne 0 ]; then \
		echo "hint: compare with *.env.example or run: rm backend/.env frontend/.env && make env"; \
		exit 1; \
	fi; \
	echo "OK  backend/.env keys"; \
	echo "OK  frontend/.env keys"

install-backend: venv env ## Install backend Python dependencies into .venv
	"$(VENV_BIN)/python" -m pip install --upgrade pip
	"$(VENV_BIN)/python" -m pip install -r "$(BACKEND)/requirements.txt"
	@echo "Backend dependencies installed."

install-frontend: check-tools env ## Install frontend npm dependencies (Node 22)
	cd "$(FRONTEND)" && $(NPM) ci
	@echo "Frontend dependencies installed."

install: install-backend install-frontend ## Install backend + frontend dependencies
	@echo "All dependencies ready. Try: make up   or   make backend / make frontend"

# ---------------------------------------------------------------------------
# Local development (without Docker)
# ---------------------------------------------------------------------------

migrate: venv env ## Apply Alembic migrations (local SQLite)
	cd "$(BACKEND)" && "$(VENV_BIN)/alembic" upgrade head

backend: migrate ## Start FastAPI on :8000 (local)
	cd "$(BACKEND)" && "$(VENV_BIN)/uvicorn" app.main:app --host 0.0.0.0 --port 8000 --reload

frontend: check-tools env ## Start Vite on :5173 (local)
	cd "$(FRONTEND)" && $(NPM) run dev

# ---------------------------------------------------------------------------
# Docker Compose
# ---------------------------------------------------------------------------

_docker-ready:
	@if [ -z "$(DOCKER)" ]; then echo "error: docker not found"; exit 1; fi
	@if ! $(DOCKER) info >/dev/null 2>&1; then \
		echo "error: Docker daemon is not running. Start Docker Desktop, then retry."; exit 1; \
	fi

build: _docker-ready ## Build Compose images
	cd "$(ROOT)" && $(DOCKER) compose build

up: _docker-ready env ## Build (if needed) and start the full stack
	cd "$(ROOT)" && $(DOCKER) compose up -d --build
	@echo ""
	@echo "Frontend:  http://localhost:5173"
	@echo "API docs:  http://localhost:8000/docs"
	@echo "Ready:     http://localhost:8000/api/v1/health/ready"
	@echo ""
	@echo "Logs: make logs   Status: make ps   Stop: make down"

down: _docker-ready ## Stop Compose stack
	cd "$(ROOT)" && $(DOCKER) compose down

restart: _docker-ready ## Restart Compose stack
	cd "$(ROOT)" && $(DOCKER) compose restart

logs: _docker-ready ## Tail Compose logs
	cd "$(ROOT)" && $(DOCKER) compose logs -f --no-color

ps: _docker-ready ## Show Compose service status
	cd "$(ROOT)" && $(DOCKER) compose ps

# ---------------------------------------------------------------------------
# Quality gates
# ---------------------------------------------------------------------------

lint: check-tools ## Lint backend (ruff/mypy) and frontend (eslint)
	cd "$(BACKEND)" && "$(VENV_BIN)/ruff" check app tests alembic
	cd "$(BACKEND)" && "$(VENV_BIN)/mypy" app
	cd "$(FRONTEND)" && $(NPM) run lint

test-backend: venv ## Run backend pytest suite
	cd "$(BACKEND)" && "$(VENV_BIN)/pytest"

test-frontend: check-tools ## Run frontend vitest suite
	cd "$(FRONTEND)" && $(NPM) test

test: test-backend test-frontend ## Run all tests

build-frontend: check-tools ## Production frontend build (tsc + vite)
	cd "$(FRONTEND)" && $(NPM) run build

# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------

clean: ## Remove caches, coverage, and build artifacts (keeps deps)
	rm -rf "$(BACKEND)/.pytest_cache" "$(BACKEND)/.mypy_cache" "$(BACKEND)/.ruff_cache" \
		"$(BACKEND)/.coverage" "$(BACKEND)/htmlcov" "$(FRONTEND)/dist" \
		"$(ROOT)/.mypy_cache"
	find "$(BACKEND)" -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true

clean-deps: clean ## Also remove backend/.venv and frontend/node_modules
	rm -rf "$(VENV)" "$(FRONTEND)/node_modules"
