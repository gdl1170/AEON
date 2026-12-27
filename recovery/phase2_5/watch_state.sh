#!/bin/bash
# AEON PHASE 2.5 — filesystem watcher
# Monitors state files for changes during resume test.
# Usage: watch_state.sh <state_dir> <logfile>
DIR="$1"
LOGF="$2"
declare -A BASELINE
declare -A MTIME

snapshot() {
  for f in "$DIR"/state.json "$DIR"/state.json.manifest.json "$DIR"/state.json.recovery_artifacts.json "$DIR"/state.json.bak.* "$DIR"/state.json.lock; do
    [ -e "$f" ] || continue
    local h
    h=$(shasum -a 256 "$f" | cut -d' ' -f1)
    BASELINE["$f"]="$h"
    MTIME["$f"]=$(stat -f%m "$f")
  done
}

snapshot

echo "[watcher] started $(date '+%F %T') baseline hashes captured" >> "$LOGF"

# Monitor for up to N seconds (arg3)
END=$(( $(date +%s) + ${3:-120} ))
while [ "$(date +%s)" -lt "$END" ]; do
  for f in "$DIR"/state.json "$DIR"/state.json.manifest.json "$DIR"/state.json.recovery_artifacts.json "$DIR"/state.json.bak.* "$DIR"/state.json.lock "$DIR"/.state.*.tmp; do
    [ -e "$f" ] || continue
    local h m
    h=$(shasum -a 256 "$f" 2>/dev/null | cut -d' ' -f1)
    m=$(stat -f%m "$f" 2>/dev/null)
    if [ "$h" != "${BASELINE["$f"]}" ]; then
      echo "[watcher] $(date '+%F %T') CHANGE $f" >> "$LOGF"
      echo "[watcher]   old_hash=${BASELINE["$f"]} new_hash=$h old_mtime=${MTIME["$f"]} new_mtime=$m" >> "$LOGF"
      BASELINE["$f"]="$h"; MTIME["$f"]="$m"
    fi
  done
  sleep 1
done
echo "[watcher] $(date '+%F %T') monitoring window ended" >> "$LOGF"