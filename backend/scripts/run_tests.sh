#!/usr/bin/env bash
# The whole suite, one pytest process per module: modules share a global state,
# and a single process runs out of memory halfway.
#   JOBS=4 PYTHON=.venv/bin/python3 scripts/run_tests.sh
set -uo pipefail
cd "$(dirname "$0")/.."
export OUT="${OUT:-$(mktemp -d)}" PYTHON="${PYTHON:-python}"
mkdir -p "$OUT" && : > "$OUT/failed"

run() {
  local log="$OUT/${1//\//_}.log" code
  "$PYTHON" -m pytest "$1" -p no:randomly -q > "$log" 2>&1
  code=$?
  # 5 = every test of the module was skipped or deselected
  [ $code -eq 0 ] || [ $code -eq 5 ] || echo "$1" >> "$OUT/failed"
  echo "$code $1 $(tail -1 "$log")"
}
export -f run

find tests -name 'test_*.py' | sort | xargs -P "${JOBS:-4}" -I{} bash -c 'run "$1"' _ {}

[ -s "$OUT/failed" ] || { echo "All modules passed"; exit 0; }
echo; echo "FAILED MODULES"
while read -r m; do echo "== $m"; grep -E '^(FAILED|ERROR|E  )' "$OUT/${m//\//_}.log" | head -20; done < "$OUT/failed"
exit 1
