#!/usr/bin/env bash
# =============================================================================
# AEON — Install Script (infrastructure only, no data)
# =============================================================================
# Installer for the whole AEON web platform (backend + frontend).
#
# This script installs ONLY the infrastructure: code, dependencies and
# configuration templates. It never creates, imports or seeds any data
# (no state.json, users, knowledge graph or learning artifacts).
#
# Usage:
#   bash install.sh            # Development install (default)
#   bash install.sh --dev      # Development install (same as default)
#   bash install.sh --prod     # Production install (deps + build)
#   bash install.sh --docker   # Build Docker images (no local toolchain)
#   bash install.sh --help     # Show this help
#
# After installing, configure the environment:
#   cp .env.example .env       # (created automatically if missing)
#   $EDITOR .env               # set AEON_API_KEY, origins, etc.
# =============================================================================

set -euo pipefail

BOLD='\033[1m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
RED='\033[0;31m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MODE="${1:---dev}"

show_help() {
    echo "AEON — Install Script (infrastructure only)"
    echo ""
    echo "Usage: bash install.sh [OPTION]"
    echo ""
    echo "Options:"
    echo "  --dev       Development install (default): venv + npm deps"
    echo "  --prod      Production install: deps + frontend production build"
    echo "  --docker    Build Docker images via docker compose"
    echo "  --help      Show this help"
    echo ""
    echo "What it does:"
    echo "  - Checks required tools are installed"
    echo "  - Creates .env from .env.example (infrastructure template only)"
    echo "  - Backend:  Python venv + pip requirements + aeon_core (editable)"
    echo "  - Frontend: npm ci (dev) / npm ci + next build (prod)"
    echo "  - Docker:   docker compose build"
    echo ""
    echo "It does NOT create or seed any runtime data."
}

# ── Prerequisites ──────────────────────────────────────────────────────────────
check_command() {
    if ! command -v "$1" &> /dev/null; then
        echo -e "${RED}✗ $1 is not installed.${NC}"
        echo "  Install it and re-run this script."
        echo "  macOS: brew install $2"
        echo "  Linux: apt install $2  (or your package manager)"
        exit 1
    fi
    echo -e "${GREEN}✓ $1 found${NC}"
}

check_version() {
    local name="$1" min="$2" current="$3"
    if [[ "$(printf '%s\n%s\n' "$min" "$current" | sort -V | head -1)" != "$min" ]]; then
        echo -e "${RED}✗ $name >= $min required (found $current).${NC}"
        exit 1
    fi
    echo -e "${GREEN}✓ $name $current${NC}"
}

case "$MODE" in
    --help|-h)
        show_help
        exit 0
        ;;
    --docker)
        echo -e "${YELLOW}Checking prerequisites...${NC}"
        check_command "docker" "docker"
        ;;
    --dev|--prod)
        echo -e "${YELLOW}Checking prerequisites...${NC}"
        check_command "python3" "python3"
        check_command "node" "node"
        check_command "npm" "npm"

        PYVER="$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
        check_version "Python" "3.11" "$PYVER"
        NODEVER="$(node --version 2>/dev/null | tr -d 'v' | cut -d. -f1)"
        check_version "Node.js" "20" "$NODEVER"
        NPMVER="$(npm --version 2>/dev/null | cut -d. -f1)"
        check_version "npm" "10" "$NPMVER"
        ;;
    *)
        echo -e "${RED}Unknown option: $MODE${NC}"
        show_help
        exit 1
        ;;
esac

# ── Banner ────────────────────────────────────────────────────────────────────
echo ""
echo -e "${CYAN}${BOLD}"
echo "  ╔═══════════════════════════════════════════╗"
echo "  ║        AEON — Installer                   ║"
echo "  ║  Adaptive Evolutionary Ontological Network ║"
echo "  ╚═══════════════════════════════════════════╝"
echo -e "${NC}"

# ── Environment template (infrastructure only) ───────────────────────────────
if [ ! -f "$SCRIPT_DIR/.env" ]; then
    if [ ! -f "$SCRIPT_DIR/.env.example" ]; then
        echo -e "${RED}✗ .env.example not found — repository incomplete.${NC}"
        exit 1
    fi
    echo -e "${YELLOW}Creating .env from .env.example (template only)...${NC}"
    cp "$SCRIPT_DIR/.env.example" "$SCRIPT_DIR/.env"
    echo -e "${GREEN}✓ .env created — edit it to customize infrastructure settings${NC}"
else
    echo -e "${GREEN}✓ .env already exists (left untouched)${NC}"
fi

# ── Docker mode ───────────────────────────────────────────────────────────────
if [ "$MODE" == "--docker" ]; then
    echo -e "${YELLOW}Building Docker images (backend + frontend)...${NC}"
    cd "$SCRIPT_DIR"
    docker compose build
    echo ""
    echo -e "${GREEN}${BOLD}✓ Docker images built successfully${NC}"
    echo ""
    echo "  Start with:    docker compose up -d"
    echo "  Stop with:     docker compose down"
    echo "  View logs:     docker compose logs -f"
    echo "  Production:    docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d"
    echo ""
    echo -e "  ${BOLD}Frontend:${NC} http://localhost:3000"
    echo -e "  ${BOLD}Backend:${NC}  http://localhost:8000"
    echo -e "  ${BOLD}API Docs:${NC}  http://localhost:8000/docs"
    echo ""
    exit 0
fi

# ── Backend (Python) ──────────────────────────────────────────────────────────
echo -e "\n${YELLOW}[1/2] Installing backend...${NC}"

cd "$SCRIPT_DIR/backend"

if [ ! -f "requirements.txt" ]; then
    echo -e "${RED}✗ backend/requirements.txt not found.${NC}"
    exit 1
fi

if [ ! -d ".venv" ]; then
    echo -e "${YELLOW}Creating Python virtual environment...${NC}"
    python3 -m venv .venv
fi

source .venv/bin/activate
pip install --quiet --upgrade pip setuptools wheel
pip install --quiet -r requirements.txt
pip install --quiet -e "$SCRIPT_DIR"     # aeon_core (editable)
deactivate

echo -e "${GREEN}✓ Backend installed${NC}"

# ── Frontend (Next.js) ────────────────────────────────────────────────────────
echo -e "\n${YELLOW}[2/2] Installing frontend...${NC}"

cd "$SCRIPT_DIR/frontend"

if [ ! -f "package.json" ]; then
    echo -e "${RED}✗ frontend/package.json not found.${NC}"
    exit 1
fi

if [ "$MODE" == "--prod" ]; then
    npm ci
    echo -e "${YELLOW}Building frontend for production...${NC}"
    npm run build
    echo -e "${GREEN}✓ Frontend installed and built${NC}"
else
    npm install
    echo -e "${GREEN}✓ Frontend installed${NC}"
fi

# ── Summary ───────────────────────────────────────────────────────────────────
echo ""
echo -e "${GREEN}${BOLD}╔═══════════════════════════════════════════╗${NC}"
echo -e "${GREEN}${BOLD}║       AEON install complete!              ║${NC}"
echo -e "${GREEN}${BOLD}╚═══════════════════════════════════════════╝${NC}"
echo ""
echo "  Next steps:"
echo "    - Edit .env to set AEON_API_KEY and AEON_ALLOWED_ORIGINS"
echo "    - Start development:   bash run.sh        (or: make dev)"
echo "    - Start production:    make start"
echo ""
echo -e "  ${BOLD}Frontend:${NC} http://localhost:3000"
echo -e "  ${BOLD}Backend:${NC}  http://localhost:8000"
echo -e "  ${BOLD}API Docs:${NC}  http://localhost:8000/docs"
echo ""
