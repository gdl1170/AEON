#!/usr/bin/env bash
# =============================================================================
# AEON — Run Script (Linux / macOS)
# =============================================================================
# Starts both backend and frontend in development mode.
# Usage: bash run.sh
# =============================================================================

set -euo pipefail

BOLD='\033[1m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
RED='\033[0;31m'
NC='\033[0m'

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cleanup() {
    echo ""
    echo -e "${YELLOW}Shutting down...${NC}"
    kill $BACKEND_PID $FRONTEND_PID 2>/dev/null
    wait $BACKEND_PID $FRONTEND_PID 2>/dev/null
    echo -e "${GREEN}✓ Stopped${NC}"
}

# ── Check .env ───────────────────────────────────────────────────────────────
if [ ! -f "$SCRIPT_DIR/.env" ]; then
    echo -e "${YELLOW}No .env found. Copying from .env.example...${NC}"
    cp "$SCRIPT_DIR/.env.example" "$SCRIPT_DIR/.env"
fi

# Export .env variables (simple parser, no circular deps)
set -a
source "$SCRIPT_DIR/.env"
set +a

# ── Kill stale processes ─────────────────────────────────────────────────────
for port in 8000 3000; do
    if lsof -ti :$port > /dev/null 2>&1; then
        echo -e "${YELLOW}Port $port is in use — freeing...${NC}"
        lsof -ti :$port | xargs kill -9 2>/dev/null || true
        sleep 1
    fi
done

# ── Start backend ────────────────────────────────────────────────────────────
echo -e "${CYAN}${BOLD}Starting AEON...${NC}"
echo ""
echo -e "${YELLOW}Starting backend on port ${AEON_PORT:-8000}...${NC}"

cd "$SCRIPT_DIR/backend"

if [ ! -d ".venv" ]; then
    echo -e "${RED}Virtual environment not found. Run setup.sh first.${NC}"
    exit 1
fi

export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1

.venv/bin/uvicorn main:app \
    --host ${AEON_HOST:-0.0.0.0} \
    --port ${AEON_PORT:-8000} \
    --reload &
BACKEND_PID=$!

# Health check
echo -e "${YELLOW}Waiting for backend...${NC}"
for i in $(seq 1 30); do
    if ! kill -0 $BACKEND_PID 2>/dev/null; then
        echo -e "${RED}Backend failed to start${NC}"
        exit 1
    fi
    if curl -s http://localhost:${AEON_PORT:-8000}/health > /dev/null 2>&1; then
        echo -e "${GREEN}✓ Backend is ready${NC}"
        break
    fi
    if [ $i -eq 30 ]; then
        echo -e "${RED}Backend startup timeout${NC}"
        cleanup
        exit 1
    fi
    sleep 1
done

# ── Start frontend ───────────────────────────────────────────────────────────
echo -e "${YELLOW}Starting frontend on port ${FRONTEND_PORT:-3000}...${NC}"

cd "$SCRIPT_DIR/frontend"
npx next dev --port ${FRONTEND_PORT:-3000} &
FRONTEND_PID=$!

# ── Show status ──────────────────────────────────────────────────────────────
echo ""
echo -e "${GREEN}${BOLD}╔═══════════════════════════════════════════╗${NC}"
echo -e "${GREEN}${BOLD}║       AEON is running                     ║${NC}"
echo -e "${GREEN}${BOLD}╚═══════════════════════════════════════════╝${NC}"
echo ""
echo -e "  ${BOLD}Frontend:${NC} http://localhost:${FRONTEND_PORT:-3000}"
echo -e "  ${BOLD}Backend:${NC}  http://localhost:${AEON_PORT:-8000}"
echo -e "  ${BOLD}API Docs:${NC}  http://localhost:${AEON_PORT:-8000}/docs"
echo -e "  ${BOLD}Metrics:${NC}   http://localhost:${AEON_PORT:-8000}/metrics"
echo ""
echo -e "  ${YELLOW}Press Ctrl+C to stop${NC}"
echo ""

trap cleanup EXIT INT TERM
wait
