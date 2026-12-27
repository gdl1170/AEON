#!/bin/bash
echo "Starting AEON - Adaptive Evolutionary Ontological Network"
echo ""

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# ── launch contract (AEON_PERSISTENCE_POLICY) ──────────────────────────────
# The backend's canonical (backend/state.json) is a *certified* artifact: once
# it is certified, any process that rewrites it invalidates that certification.
# So a plain `./run.sh` must NOT silently hand out a canonical writer — the
# operator has to say which of the two roles this runtime has.
#
#   (default)            READ-ONLY: serves and reasons, never writes the
#                        canonical. Autosave and the shutdown flush are refused
#                        by core.launch_policy, so the certified blob stays
#                        byte-stable. Nothing is written on disk.
#   --persist / env      AUTHORISED: this runtime writes the canonical (~10s of
#   AEON_PERSISTENCE_    activity, and once at exit) and therefore INVALIDATES
#   POLICY=authorised    any certification of it while it runs.
#
# This is fail-closed on the dangerous side: absent or misspelled means
# read-only, never writer. `curl -s localhost:8000/health` reports
# `persistence_policy` and `canonical_write_capability` live.
PORT="${AEON_PORT:-8000}"
case "$PORT" in
  *[!0-9]*) echo "ERROR: AEON_PORT must be a number, got '$PORT'." >&2; exit 2 ;;
esac
PERSIST_FLAG=""
PERSIST_FLAG_SET=0
PRINT_POLICY_ONLY=0
CHECK_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --persist|--authorised-persistence)
      PERSIST_FLAG="1"
      PERSIST_FLAG_SET=1
      ;;
    --read-only|--no-persist)
      PERSIST_FLAG=""
      PERSIST_FLAG_SET=1
      ;;
    --print-policy)
      # Resolve the contract and exit before touching anything. This is the
      # operator's (and the test suite's) way to ask "what would this stack be?"
      # without starting a server.
      PRINT_POLICY_ONLY=1
      ;;
    --check)
      # Report the resolved role and whether the port is free, then exit.
      CHECK_ONLY=1
      ;;
    --help|-h)
      echo "usage: ./run.sh [--persist|--read-only] [--print-policy|--check]"
      echo "  (no flag)  READ-ONLY backend: the canonical is never written"
      echo "  --persist  AUTHORISED backend: the canonical is written (~10s + exit)"
      echo "  --print-policy  print the resolved role and exit (starts nothing)"
      echo "  --check  report role + port availability, then exit"
      echo "  AEON_PORT=8001 ./run.sh  backend on another port (default 8000)"
      echo
      echo "An explicit flag wins over an inherited AEON_PERSISTENCE_POLICY, so"
      echo "./run.sh --read-only is read-only even if the environment says otherwise."
      exit 0
      ;;
    *)
      echo "unknown option: $arg" >&2
      echo "usage: ./run.sh [--persist|--read-only]" >&2
      exit 2
      ;;
  esac
done

# Precedence: explicit flag > inherited environment > fail-closed default. The
# flag must *win* in both directions: an operator who types --read-only on a
# shell that happens to export AEON_PERSISTENCE_POLICY=authorised asked for
# read-only, and silently serving as a writer is exactly the incident this
# epic removes.
if [ $PERSIST_FLAG_SET -eq 1 ]; then
  if [ -n "$PERSIST_FLAG" ]; then
    export AEON_PERSISTENCE_POLICY="authorised"
  else
    export AEON_PERSISTENCE_POLICY="read_only"
  fi
elif [ -z "${AEON_PERSISTENCE_POLICY:-}" ]; then
  export AEON_PERSISTENCE_POLICY="read_only"
fi

if [ $PRINT_POLICY_ONLY -eq 1 ]; then
  printf '%s\n' "$AEON_PERSISTENCE_POLICY"
  exit 0
fi

echo "Persistence policy : ${AEON_PERSISTENCE_POLICY}"
if [ "${AEON_PERSISTENCE_POLICY}" = "authorised" ]; then
  echo "  ↳ this backend WILL rewrite backend/state.json (~every 10s and on exit)."
  echo "  ↳ any certification of that blob is invalid while it runs. Re-run with"
  echo "    --read-only (or unset AEON_PERSISTENCE_POLICY) to keep it byte-stable."
else
  echo "  ↳ read-only: backend/state.json is NOT written (autosave + exit flush refused)."
fi
echo "  ↳ live state: curl -s localhost:$PORT/health | grep -E 'persistence_policy|canonical_write'"
echo ""

cleanup() {
  kill $BACKEND_PID $FRONTEND_PID 2>/dev/null
  wait $BACKEND_PID $FRONTEND_PID 2>/dev/null
}

# ── single stack: never kill an existing runtime ────────────────────────────
# The old loop waited 10s and then `kill -9` whoever held :8000. That is how a
# second stack gets destroyed without its owner knowing, and how an incumbent
# writer disappears mid-flight. A port in use is now reported, not resolved by
# violence: the canonical writer lock (core.launch_policy) already refuses the
# second writer, and this makes the operator see *which* process holds it.
# LISTEN only: a browser tab still connected to the port does not hold it.
HOLDERS="$(lsof -nP -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null)"
if [ -n "$HOLDERS" ]; then
  if [ $CHECK_ONLY -eq 1 ]; then
    printf 'port_free=no\n'
  fi
  echo "ERROR: port $PORT is already in use." >&2
  echo "  holders: $(echo $HOLDERS)" >&2
  for pid in $HOLDERS; do
    echo "  pid $pid: $(ps -o command= -p "$pid" 2>/dev/null | head -c 120)" >&2
  done
  echo >&2
  echo "Refusing to kill it: a second AEON backend on one canonical is the" >&2
  echo "incident this contract prevents. Stop the incumbent first, or run this" >&2
  echo "stack elsewhere with a different AEON_DATA_DIR/SAVE_PATH." >&2
  echo "If the holder is not AEON, use another port: AEON_PORT=8001 ./run.sh" >&2
  exit 3
fi
if [ $CHECK_ONLY -eq 1 ]; then
  printf 'port_free=yes\n'
  exit 0
fi

# Start backend
echo "Starting backend on port $PORT..."
cd "$SCRIPT_DIR/backend"
if [ ! -x ./.venv/bin/python3 ]; then
  echo "ERROR: backend/.venv/bin/python3 not found — run 'make install' first." >&2
  exit 4
fi
# Arrays saved as base64: same values, a third of the size, a quarter of the
# time every question waits for a save. The reader accepts both formats; set
# AEON_COMPACT_STATE=0 to go back.
export AEON_COMPACT_STATE="${AEON_COMPACT_STATE:-1}"
# A relation that fails a check on its meaning waits for a person instead of
# entering the graph; the learning report counts only what was checked. Set
# AEON_KNOWLEDGE_QUALITY=0 to go back.
export AEON_KNOWLEDGE_QUALITY="${AEON_KNOWLEDGE_QUALITY:-1}"
# A relation enters the graph only when the grammar of its sentence says it, and
# what the old reader misses is read too. AEON_LINGUISTIC_ENGINE=0 to go back.
export AEON_LINGUISTIC_ENGINE="${AEON_LINGUISTIC_ENGINE:-1}"
# Every answer is checked claim by claim against its sources before it is shown.
# AEON_ANSWER_GATE=0 to go back.
export AEON_ANSWER_GATE="${AEON_ANSWER_GATE:-1}"
# An open browser tab holds a live stream: without a limit the old backend kept
# running, and saving, after Ctrl+C.
./.venv/bin/python3 -m uvicorn main:app --host "${AEON_BIND_HOST:-127.0.0.1}" --port "$PORT" --workers 1 --timeout-graceful-shutdown 5 &
BACKEND_PID=$!

# Health check — wait until the backend is actually ready
echo "Waiting for backend..."
# A large graph takes about 30s to load; a shorter wait killed a healthy boot.
for i in $(seq 1 180); do
  if ! kill -0 $BACKEND_PID 2>/dev/null; then
    echo "Backend process died — check backend/state.json"
    cleanup
    exit 1
  fi
  if curl -s "http://localhost:$PORT/health" > /dev/null 2>&1; then
    echo "Backend is ready"
    break
  fi
  if [ $i -eq 180 ]; then
    echo "Backend failed to start after 180s"
    cleanup
    exit 1
  fi
  sleep 1
done

# Start frontend
echo "Starting frontend on port 3000..."
cd "$SCRIPT_DIR/frontend"
# loopback only: the backend grants dev auth to loopback clients, and this
# proxy forwards every request from 127.0.0.1, so a LAN bind would open the API
BACKEND_URL="http://localhost:$PORT" npx next dev --hostname "${AEON_BIND_HOST:-127.0.0.1}" --port 3000 &
FRONTEND_PID=$!

echo ""
echo "Backend: http://localhost:$PORT"
echo "Frontend: http://localhost:3000"
echo "API Docs: http://localhost:$PORT/docs"
echo ""
echo "Press Ctrl+C to stop both"

trap cleanup EXIT INT TERM
wait
