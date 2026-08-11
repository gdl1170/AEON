#!/usr/bin/env bash
# =============================================================================
# AEON — Setup Script (Linux / macOS)
# =============================================================================
# Usage: bash setup.sh
#   --dev       Install development dependencies
#   --prod      Build for production
#   --docker    Use Docker instead of local installation
#   --help      Show this help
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

echo -e "${CYAN}${BOLD}"
echo "  ╔═══════════════════════════════════════════╗"
echo "  ║        AEON — Setup                       ║"
echo "  ║  Adaptive Evolutionary Ontological Network ║"
echo "  ╚═══════════════════════════════════════════╝"
echo -e "${NC}"

# ── Check prerequisites ──────────────────────────────────────────────────────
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

echo -e "${YELLOW}Checking prerequisites...${NC}"

if [ "$MODE" == "--docker" ]; then
    check_command "docker" "docker"
    check_command "docker" "docker-compose"
else
    check_command "python3" "python3"
    check_command "node" "node"
    check_command "npm" "npm"
fi

# ── Copy .env if not exists ──────────────────────────────────────────────────
if [ ! -f "$SCRIPT_DIR/.env" ]; then
    echo -e "${YELLOW}Creating .env from .env.example...${NC}"
    cp "$SCRIPT_DIR/.env.example" "$SCRIPT_DIR/.env"
    echo -e "${GREEN}✓ .env created — edit it to customize settings${NC}"
else
    echo -e "${GREEN}✓ .env already exists${NC}"
fi

# ── Docker mode ──────────────────────────────────────────────────────────────
if [ "$MODE" == "--docker" ]; then
    echo -e "${YELLOW}Setting up with Docker...${NC}"
    cd "$SCRIPT_DIR"
    docker compose build
    echo ""
    echo -e "${GREEN}${BOLD}✓ Docker images built successfully${NC}"
    echo ""
    echo "  Start with:    docker compose up -d"
    echo "  Stop with:     docker compose down"
    echo "  View logs:     docker compose logs -f"
    echo ""
    echo -e "  ${BOLD}Frontend:${NC} http://localhost:3000"
    echo -e "  ${BOLD}Backend:${NC}  http://localhost:8000"
    echo -e "  ${BOLD}API Docs:${NC}  http://localhost:8000/docs"
    exit 0
fi

# ── Production mode ──────────────────────────────────────────────────────────
if [ "$MODE" == "--prod" ]; then
    echo -e "${YELLOW}Setting up for production...${NC}"
fi

# ── Backend setup ────────────────────────────────────────────────────────────
echo -e "\n${YELLOW}Setting up backend...${NC}"

cd "$SCRIPT_DIR/backend"

# Create virtual environment
if [ ! -d ".venv" ]; then
    python3 -m venv .venv
    echo -e "${GREEN}✓ Virtual environment created${NC}"
fi

# Activate and install
source .venv/bin/activate
pip install --quiet --upgrade pip setuptools wheel
pip install --quiet -r requirements.txt
pip install --quiet -e "$SCRIPT_DIR"

# Download sentence-transformers model (first run warmup)
echo -e "${YELLOW}Warming up ML model (first run)...${NC}"
python3 -c "
try:
    from sentence_transformers import SentenceTransformer
    SentenceTransformer('all-MiniLM-L6-v2')
    print('✓ ML model loaded')
except ImportError:
    print('  sentence-transformers not available — using fallback embedding')
" 2>/dev/null || true

deactivate
echo -e "${GREEN}✓ Backend ready${NC}"

# ── Frontend setup ───────────────────────────────────────────────────────────
echo -e "\n${YELLOW}Setting up frontend...${NC}"

cd "$SCRIPT_DIR/frontend"

if [ "$MODE" == "--prod" ]; then
    npm ci
    npm run build
    echo -e "${GREEN}✓ Frontend built for production${NC}"
else
    npm install
    echo -e "${GREEN}✓ Frontend dependencies installed${NC}"
fi

# ── Done ─────────────────────────────────────────────────────────────────────
echo ""
echo -e "${GREEN}${BOLD}╔═══════════════════════════════════════════╗${NC}"
echo -e "${GREEN}${BOLD}║       AEON setup complete!                ║${NC}"
echo -e "${GREEN}${BOLD}╚═══════════════════════════════════════════╝${NC}"
echo ""

if [ "$MODE" == "--prod" ]; then
    echo "  Start production servers:"
    echo "    make start"
    echo ""
    echo "  Or manually (single worker — AEON persistence/rate-limit state is in-process):"
    echo "    cd backend && .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1"
    echo "    cd frontend && npm run start"
else
    echo "  Start development servers:"
    echo "    make dev"
    echo ""
    echo "  Or manually (two terminals):"
    echo "    Terminal 1: cd backend && .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --reload"
    echo "    Terminal 2: cd frontend && npm run dev"
fi

echo ""
echo -e "  ${BOLD}Frontend:${NC} http://localhost:3000"
echo -e "  ${BOLD}Backend:${NC}  http://localhost:8000"
echo -e "  ${BOLD}API Docs:${NC}  http://localhost:8000/docs"
echo ""
