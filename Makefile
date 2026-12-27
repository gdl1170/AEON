# =============================================================================
# AEON — Makefile
# =============================================================================
# Cross-platform task runner. Works on Linux, macOS, and Windows (WSL).
#
# Usage:
#   make install      — Install all dependencies
#   make dev          — Start development servers (backend + frontend)
#   make build        — Build everything for production
#   make start        — Start production servers
#   make test         — Run all tests
#   make lint         — Run linters
#   make clean        — Clean build artifacts
#   make docker-up    — Start Docker Compose
#   make docker-down  — Stop Docker Compose
#   make help         — Show this help
# =============================================================================

.PHONY: install dev build start test lint clean docker-up docker-down help

# ── Detect OS ────────────────────────────────────────────────────────────────
UNAME := $(shell uname -s)
PYTHON := python3
PIP := pip3
NPM := npm
NODE := node

ifeq ($(UNAME), Linux)
  OS := linux
  SED := sed -i
endif
ifeq ($(UNAME), Darwin)
  OS := macos
  SED := sed -i ''
endif
ifneq ($(findstring MINGW,$(UNAME)),)
  OS := windows
  PYTHON := python
  PIP := pip
  SED := sed -i
endif
ifneq ($(findstring MSYS,$(UNAME)),)
  OS := windows
  PYTHON := python
  PIP := pip
endif

# ── Colors ───────────────────────────────────────────────────────────────────
BOLD := \033[1m
GREEN := \033[32m
YELLOW := \033[33m
CYAN := \033[36m
RESET := \033[0m

# ── Canonical writer role (F-09) ─────────────────────────────────────────────
# Default is READ-ONLY, matching ./run.sh and core.launch_policy (absent is
# not consent): starting a dev/prod server must not silently invalidate the
# canonical certification. A writer is an explicit request:
#   make dev-backend AEON_PERSISTENCE_POLICY=authorised
#   make dev-backend PERSIST=1
# READ_ONLY=1 forces read-only and wins over PERSIST. An explicit
# AEON_PERSISTENCE_POLICY in the environment wins over PERSIST too, and the
# runtime itself still fails closed on an unrecognised value.
AEON_ROLE := $(strip $(if $(READ_ONLY),read_only,$(if $(AEON_PERSISTENCE_POLICY),$(AEON_PERSISTENCE_POLICY),$(if $(PERSIST),authorised,read_only))))

# The backend listen port was interpolated without a default, so `make
# start-backend` passed an empty --port and fell back to uvicorn's own 8000.
# Made explicit: same effective port, no longer accidental.
AEON_PORT ?= 8000

# ── Default ──────────────────────────────────────────────────────────────────
help:
	@echo "$(BOLD)AEON — Makefile$(RESET)"
	@echo ""
	@echo "  $(GREEN)install$(RESET)       Install all dependencies (backend + frontend)"
	@echo "  $(GREEN)dev$(RESET)           Start development servers"
	@echo "  $(GREEN)build$(RESET)         Build everything for production"
	@echo "  $(GREEN)start$(RESET)         Start production servers"
	@echo "  $(GREEN)test$(RESET)          Run all tests"
	@echo "  $(GREEN)lint$(RESET)          Run linters"
	@echo "  $(GREEN)clean$(RESET)         Clean build artifacts"
	@echo ""
	@echo "  Docker:"
	@echo "  $(CYAN}docker-up$(RESET)      Start Docker Compose"
	@echo "  $(CYAN}docker-down$(RESET)    Stop Docker Compose"
	@echo "  $(CYAN}docker-build$(RESET)   Build Docker images"
	@echo ""
	@echo "  Canonical writer (backend/state.json):"
	@echo "    run.sh                        READ-ONLY  — certified blob untouched"
	@echo "    run.sh --persist              AUTHORISED — written ~10s and at exit"
	@echo "    run.sh --print-policy         print the resolved role, start nothing"
	@echo "    make dev-backend              READ-ONLY (default, F-09)"
	@echo "    make dev-backend PERSIST=1    AUTHORISED — writes backend/state.json"
	@echo "    make dev-backend READ_ONLY=1  READ-ONLY (wins over PERSIST)"
	@echo "    any launcher: AEON_PERSISTENCE_POLICY=read_only|authorised"
	@echo ""

# ── Install ──────────────────────────────────────────────────────────────────
install: install-backend install-frontend
	@echo "$(GREEN)✓ All dependencies installed$(RESET)"

install-backend:
	@echo "$(YELLOW)Installing backend dependencies...$(RESET)"
	cd backend && $(PYTHON) -m venv .venv
	cd backend && .venv/bin/python3 -m pip install --upgrade pip setuptools wheel
	cd backend && .venv/bin/python3 -m pip install -r requirements.txt
	# aeon_core lives at the repository root (pyproject.toml there), not in backend/
	cd backend && .venv/bin/python3 -m pip install -e ..
	@echo "$(GREEN)✓ Backend installed$(RESET)"

install-frontend:
	@echo "$(YELLOW)Installing frontend dependencies...$(RESET)"
	cd frontend && $(NPM) ci
	@echo "$(GREEN)✓ Frontend installed$(RESET)"

# ── Development ──────────────────────────────────────────────────────────────
dev: dev-backend dev-frontend

# dev-backend is READ-ONLY by default (F-09 governance). Asking for a writer is
# explicit and reviewable: PERSIST=1 or AEON_PERSISTENCE_POLICY=authorised.
# --reload re-spawns the process per change, which also re-acquires the
# canonical writer lock, so the single-stack guarantee holds.
dev-backend:
	@echo "$(YELLOW)Starting backend on port 8000 (AEON_PERSISTENCE_POLICY=$(AEON_ROLE))...$(RESET)"
	cd backend && AEON_PERSISTENCE_POLICY=$(AEON_ROLE) .venv/bin/python3 -m uvicorn main:app --host $(or $(AEON_BIND_HOST),127.0.0.1) --port 8000 --reload

dev-frontend:
	@echo "$(YELLOW)Starting frontend on port 3000...$(RESET)"
	cd frontend && $(NPM) run dev

# ── Build ────────────────────────────────────────────────────────────────────
build: build-backend build-frontend
	@echo "$(GREEN)✓ Build complete$(RESET)"

build-backend:
	@echo "$(YELLOW)Building backend...$(RESET)"
	cd backend && .venv/bin/python3 -m compileall .

build-frontend:
	@echo "$(YELLOW)Building frontend...$(RESET)"
	cd frontend && $(NPM) run build

# ── Production Start ─────────────────────────────────────────────────────────
start: start-backend start-frontend

# start-backend follows the same role resolution as dev-backend: READ-ONLY by
# default, explicit writer via PERSIST=1 or AEON_PERSISTENCE_POLICY=authorised.
start-backend:
	@echo "$(YELLOW)Starting backend (production, AEON_PERSISTENCE_POLICY=$(AEON_ROLE))...$(RESET)"
	cd backend && AEON_PERSISTENCE_POLICY=$(AEON_ROLE) .venv/bin/python3 -m uvicorn main:app --host 0.0.0.0 --port $(AEON_PORT) --workers 1 --proxy-headers

start-frontend:
	@echo "$(YELLOW)Starting frontend (production)...$(RESET)"
	cd frontend && $(NPM) run start -- --port $(FRONTEND_PORT)

# ── Test ─────────────────────────────────────────────────────────────────────
test: test-backend test-frontend
	@echo "$(GREEN)✓ All tests passed$(RESET)"

test-backend:
	@echo "$(YELLOW)Running backend tests...$(RESET)"
	cd backend && .venv/bin/python3 -m pytest tests/ -v

test-frontend:
	@echo "$(YELLOW)Running frontend tests...$(RESET)"
	cd frontend && $(NPM) test

# ── Lint ─────────────────────────────────────────────────────────────────────
lint: lint-backend lint-frontend
	@echo "$(GREEN)✓ Lint complete$(RESET)"

lint-backend:
	@echo "$(YELLOW)Linting backend...$(RESET)"
	cd backend && .venv/bin/python3 -m ruff check .
	cd backend && .venv/bin/python3 -m ruff format --check .

# Informational guard: reports blind-except (BLE001) hotspots. The BLOCKING
# regression guard for silent swallows is tests/test_no_silent_except.py
# (runs in `make test`), which rejects `except Exception:` + `pass` including
# inline-comment variants. BLE001 here is advisory only (many legitimate
# handlers log from the except body).
lint-blind:
	@echo "$(YELLOW)Blind-except (BLE001) report...$(RESET)"
	cd backend && .venv/bin/python3 -m ruff check core --select BLE001 --statistics || true

lint-frontend:
	@echo "$(YELLOW)Linting frontend...$(RESET)"
	cd frontend && npx tsc --noEmit

# ── Clean ────────────────────────────────────────────────────────────────────
clean:
	@echo "$(YELLOW)Cleaning...$(RESET)"
	rm -rf backend/.venv backend/build backend/dist backend/*.egg-info
	rm -rf frontend/.next frontend/node_modules frontend/out
	rm -rf __pycache__ .pytest_cache .ruff_cache .mypy_cache
	rm -rf htmlcov coverage .coverage
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	@echo "$(GREEN)✓ Cleaned$(RESET)"

# ── Docker ───────────────────────────────────────────────────────────────────
docker-up:
	@echo "$(YELLOW)Starting Docker Compose...$(RESET)"
	docker compose up -d
	@echo "$(GREEN)✓ AEON is running at http://localhost:3000$(RESET)"

docker-down:
	@echo "$(YELLOW)Stopping Docker Compose...$(RESET)"
	docker compose down
	@echo "$(GREEN)✓ Stopped$(RESET)"

docker-build:
	@echo "$(YELLOW)Building Docker images...$(RESET)"
	docker compose build
	@echo "$(GREEN)✓ Docker images built$(RESET)"

docker-logs:
	docker compose logs -f

docker-ps:
	docker compose ps
