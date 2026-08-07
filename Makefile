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

# ── Install ──────────────────────────────────────────────────────────────────
install: install-backend install-frontend
	@echo "$(GREEN)✓ All dependencies installed$(RESET)"

install-backend:
	@echo "$(YELLOW)Installing backend dependencies...$(RESET)"
	cd backend && $(PYTHON) -m venv .venv
	cd backend && .venv/bin/$(PIP) install --upgrade pip setuptools wheel
	cd backend && .venv/bin/$(PIP) install -r requirements.txt
	cd backend && .venv/bin/$(PIP) install -e .
	@echo "$(GREEN)✓ Backend installed$(RESET)"

install-frontend:
	@echo "$(YELLOW)Installing frontend dependencies...$(RESET)"
	cd frontend && $(NPM) ci
	@echo "$(GREEN)✓ Frontend installed$(RESET)"

# ── Development ──────────────────────────────────────────────────────────────
dev: dev-backend dev-frontend

dev-backend:
	@echo "$(YELLOW)Starting backend on port 8000...$(RESET)"
	cd backend && .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --reload

dev-frontend:
	@echo "$(YELLOW)Starting frontend on port 3000...$(RESET)"
	cd frontend && $(NPM) run dev

# ── Build ────────────────────────────────────────────────────────────────────
build: build-backend build-frontend
	@echo "$(GREEN)✓ Build complete$(RESET)"

build-backend:
	@echo "$(YELLOW)Building backend...$(RESET)"
	cd backend && $(PYTHON) -m compileall .

build-frontend:
	@echo "$(YELLOW)Building frontend...$(RESET)"
	cd frontend && $(NPM) run build

# ── Production Start ─────────────────────────────────────────────────────────
start: start-backend start-frontend

start-backend:
	@echo "$(YELLOW)Starting backend (production)...$(RESET)"
	cd backend && .venv/bin/uvicorn main:app --host 0.0.0.0 --port $(AEON_PORT) --workers 4 --proxy-headers

start-frontend:
	@echo "$(YELLOW)Starting frontend (production)...$(RESET)"
	cd frontend && $(NPM) run start -- --port $(FRONTEND_PORT)

# ── Test ─────────────────────────────────────────────────────────────────────
test: test-backend test-frontend
	@echo "$(GREEN)✓ All tests passed$(RESET)"

test-backend:
	@echo "$(YELLOW)Running backend tests...$(RESET)"
	cd backend && .venv/bin/pytest tests/ -v

test-frontend:
	@echo "$(YELLOW)Running frontend tests...$(RESET)"
	cd frontend && $(NPM) test

# ── Lint ─────────────────────────────────────────────────────────────────────
lint: lint-backend lint-frontend
	@echo "$(GREEN)✓ Lint complete$(RESET)"

lint-backend:
	@echo "$(YELLOW)Linting backend...$(RESET)"
	cd backend && .venv/bin/ruff check .
	cd backend && .venv/bin/ruff format --check .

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
