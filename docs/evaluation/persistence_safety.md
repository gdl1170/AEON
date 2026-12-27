# AEON — Persistence Safety

Only mechanisms read in this pass are stated as facts. Anything not exercised is
marked **NON VERIFICATA**.

## Verified by reading the code

- **Atomic write.** `core/persistence.py:218-229`: `tempfile.mkstemp` in the
  target directory, write, `f.flush`, `os.fsync`, `os.replace(tmp, path)`, then
  `fsync_directory`. A partial file cannot replace the canonical.
- **Single writer.** `core/launch_policy.py`: an authorised process takes a
  **non-blocking, process-lifetime `flock`** on `<canonical>.writer.lock`.
  The lock is a distinct sidecar on purpose: `os.replace` changes the canonical's
  inode on every save, so a lock on the canonical would not survive. Released by
  the kernel on death, so a crash leaves no stale lock.
- **In-process serialisation.** `core/state_manager.py:180` `_save_lock`
  (threading) guards the save critical section; a second concurrent save is
  skipped rather than interleaved (`:1961` non-blocking acquire).
- **Maintenance mode.** `AEON_MAINTENANCE_MODE=1` makes every non-forced
  `persist()` a no-op at the single choke point; `force=True` (clean shutdown,
  administrative save) always writes. Exposed on `/health` as
  `maintenance_mode` and `maintenance_active_for`.
- **Dirty tracking + cadence.** `_SAVE_INTERVAL = 10 s`,
  `_FORCE_SAVE_INTERVAL = 30 s`; module-scoped dirty marking via
  `mark_dirty("*")`.
- **Backups.** Every committed state leaves the outgoing document as
  `state.json.bak.<ns>` (hardlink, copy fallback); vocabulary sidecars are
  retired only after the state that references them is committed.
- **Test isolation contract.** `backend/tests/m8_isolation.py` redirects the
  save path and data dir, but it **does not copy** the state: a faithful harness
  must copy `state.json` + `state_assets/` first, then call `isolate(tmp)`.

## Operational hazard (observed, not theoretical)

The always-on dev uvicorn rewrites `backend/state.json` and `backend/data/*`
every ~30 s when started without `AEON_MAINTENANCE_MODE=1`. This invalidated the
certified blob nine times before the maintenance gate was introduced
(`AGENTS.md`). Consequence for any evaluation harness: a run without isolation
measures a moving target, and a run with a live server mutates the canonical.

## NON VERIFICATA in this pass

- Crash injection during `os.replace` / during the sidecar write.
- Two authorised processes racing for the writer lock (only the singleton path
  read, not exercised).
- Shutdown during an in-flight save (the code has a drain path; behaviour under
  SIGKILL mid-write not measured here).
- Restore from a truncated/corrupt canonical (`state.json.recovery_artifacts.json`
  exists; M7 tests exist but were not run in this pass).
- Concurrency under N simultaneous `/ask` requests with module stores enabled.

These are the first tests to add in the persistence increment; until then the
claim is "atomic writes and a single-writer lock are implemented", not "the
system is crash-safe".
