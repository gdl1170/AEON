# AEON — State integrity fix report (2026-12-11)

Scope: the persistence branch of the architecture review — the only copy of the
brain (`backend/state.json`) plus its sidecars. All changes are in
`core/persistence.py`, `core/persistence_safety.py`, `core/state_manager.py`
and the four new test files listed at the bottom.

Every claim below is either **static** (read from the code), **measured**
(reproduced or timed on this machine), or **test** (asserted by a named test).

---

## 1. Defects and evidence

### D1 — a prepared vocabulary sidecar was retired before the commit (data loss)

`_extract_cognitive_engine` wrote a new `state_assets/vocab_<sig>.json` and then
called `_prune_sidecars("vocab_", keep=sig)` **during the prepare phase**.
`state.json` still referenced the *previous* signature at that moment.

Reproduced in a temp dir (measured): prepare writes `vocab_new.json`, deletes
`vocab_old.json`, commit fails → the on-disk `state.json` still says
`asset:vocab:old` while `vocab_old.json` is gone. Loader then did
`_asset_read(..., {})` and silently rebuilt the language layer with an **empty**
vocabulary.

Reality check on the live artifacts (measured): one 20.7 MB sidecar
(`vocab_896c00213454d5ef.json`), `state_version=86202`, so the failure window
existed on every vocab-signature change.

### D2 — rename not durable (missing directory fsync)

`atomic_write` fsynced the temp payload, then `os.replace`. Without an fsync of
the parent directory the rename can be lost on power failure while the payload
inode survives. Static: no `os.open(dir)` + `os.fsync` anywhere in the write
path.

### D3 — a rejected/failed write left no previous-good artifact

Backups existed only as `state.json.bak.<ts>` produced by
`recovery_transaction` on *corrupt* state. Measured: the only backups on disk
were from 12 August; a successful-but-wrong write had nothing to fall back to.

### D4 — application sidecars committed independently of the canonical state

`AEONState.persist()` called `self_correction.save()` and
`cognitive_continuity.save()` from the request thread right after *spawning*
the save thread, so a sidecar could be written when `state.json` was not (cache
pass or failed commit). No rule said which epoch was authoritative.

### D5 — no cross-section invariants

The validator checked schema, KG ids/edges and candidate id presence. It could
not see a consolidated item filed under a foreign key, a duplicated ephemeral
id, or duplicate candidate fingerprints.

---

## 2. Changes

| # | File | Change |
|---|------|--------|
| 1 | `core/persistence.py:341-352` | prepare **writes** the new sidecar and queues the retirement in `_pending_sidecar_prunes`; `_flush_pending_sidecar_prunes()` (`:286`) runs only after `atomic_write` + `record_write` in `_commit_snapshot` succeed. A failed commit leaves every artifact and the queue intact. |
| 1b | `core/persistence.py:304` | `_restore_vocabulary` extracted from `load_state`; a missing `asset:` sidecar logs `VOCAB_ASSET_MISSING` at ERROR instead of silently substituting `{}`. |
| 3 | `core/persistence_safety.py:731` | `fsync_directory()` called right after `os.replace`. Best-effort by contract: a filesystem that refuses a directory fsync cannot turn a validated write into a failed save. |
| 3b | `core/persistence.py:_asset_write` | same directory fsync for sidecars. |
| 2 | `core/persistence_safety.py:704` | `atomic_write(..., backup_before_replace=True)`: hardlink of the outgoing file to `<path>.bak.<time_ns>` inside the lock, `shutil.copy2` fallback, never aborts a validated write. Enabled only by `_commit_snapshot`; the existing `_MAX_BACKUPS=5` rotation now has real input. |
| 6 | `core/persistence.py:1369`, `core/state_manager.py:1986,2019` | `_commit_snapshot`/`_save_incremental` return whether a full document reached disk; the save thread calls `_save_auxiliary_stores()` only when it did. Sidecars can no longer lead `state.json`. |
| 4 | `core/persistence_safety.py:validate_semantics` | **hard** invariants: consolidated key must equal the item id; ephemeral ids unique. Both historical survivors satisfy them (live 895/895 + 50/50, aug-12 backup 817/817 + 50/50). |
| 5 | `core/persistence_safety.py:integrity_warnings` + `core/persistence.py:1322` | **soft** invariant: duplicate candidate fingerprints are reported (`STATE_INTEGRITY` warning) and never block a write or a recovery. |

### Why the fingerprint check is not hard

Measured on the real incident artifact `state.json.bak.1786541308`: 2000
candidates, 976 distinct fingerprints → **1024 duplicates**. The live state is
clean (2000/2000). Making uniqueness a hard error would have classified the
recoverable production state as corrupt and let an emptier backup win recovery
— the exact failure `_backup_score` was written to prevent. The validator
therefore fails closed only on the classes that history never produced, and
surfaces the rest.

---

## 3. Tests (written red first, then green)

| File | Tests | What it pins |
|------|-------|--------------|
| `tests/test_persistence_sidecar_safety.py` | 6 | prepare keeps the referenced sidecar; success prunes; failed commit keeps both; a pending retirement survives a failed attempt; missing asset logs `VOCAB_ASSET_MISSING`; present asset loads and is padded |
| `tests/test_persistence_durability.py` | 4 | directory fsync happens; a commit keeps the previous state as `.bak`; a rejected payload creates no backup; rotation stays ≤ `_MAX_BACKUPS` |
| `tests/test_persist_sidecar_ordering.py` | 2 | no sidecar save without a canonical commit; with a commit the order is `state → self_correction → cognitive_continuity` |
| `tests/test_persistence_invariants.py` | 6 | key/id mismatch and duplicate ephemeral ids are rejected; duplicate fingerprints are a warning; the commit path logs `STATE_INTEGRITY` and still writes; the aug-12 artifact is accepted and reported as `1024 of 2000` |

RED evidence (measured): the three original sidecar tests failed with
`assert (assets / "vocab_old.json").exists()` false; the fsync test failed
because no directory fd was ever opened; the ordering test failed because the
sidecar advanced on `committed=False`; the invariant tests failed on the three
missing checks.

GREEN (measured): **290 passed, 1 skipped** across the 24 files of the
persistence + ask/pipeline + governance battery. Sweep
`-k "persist or recovery or journal or atomic or sidecar or canonical_write or
durability or invariant"`: **424 passed, 2 skipped, 3 failed, 1 error**. The
four non-green are pre-existing and environmental: `test_m7_recovery`,
`test_m7_cold_start`, `test_p1_processing_path_source` spawn subprocesses that
`import aeon_core`, which is not importable in that cwd (`ModuleNotFoundError`)
— reproduced on the unmodified files.

---

## 4. Measured cost (48.1 MB payload, 3 runs)

| Operation | Median |
|-----------|--------|
| `atomic_write` + validator, no backup | 0.118 s |
| `atomic_write` + validator, with pre-write backup | 0.115 s |
| `validate_state_dict` on the live state | 0.5 ms |
| `_backup_existing` (hardlink) | 0.31 ms |

The backup is a hardlink, so it adds no measurable time; the rotation keeps at
most `_MAX_BACKUPS=5` files (~240 MB worst case, hardlinked inodes are distinct
after rotation).

Live-state validation (measured): `validate_state_dict` → ok, 0 issues;
`inspect_state` → `VALID`; both parseable backups → ok. The third
(`.1786541308`) is a partial prefix with trailing bytes — pre-existing, and
deliberately still accepted by recovery.

---

## 5. Residual risks (not fixed here)

1. **The snapshot is not instantaneous.** `_prepare_snapshot` serialises live
   objects while request threads may mutate them; a section pair can be
   inconsistent (e.g. an edge whose node was removed after the node list was
   serialised). The hard invariants then reject the write and the dirty set is
   retried — a wedged save, not corruption. Fixing it needs an epoch/snapshot
   design, not a patch.
2. **15 `.state.*.tmp` leftovers from August** remain in `backend/`
   (interrupted writes: `atomic_write` unlinks temps only on handled failures).
3. **Sidecar cadence** is now bounded by the canonical commit (30 s at most,
   `_FORCE_SAVE_INTERVAL`), not by every attempt.
4. **Retired sidecar on a crash between prune and next commit**: impossible
   now, because the prune runs after the state document is durable — but the
   in-memory `_pending_sidecar_prunes` is lost on process death, leaving at
   most one extra sidecar on disk until the next commit. Leak, not loss.
5. **`state_manager.py` and `persistence_safety.py` are not in
   `PROTECTED_FILES_BASELINE`**; `persistence.py` was re-certified in
   `core/fase518.py` (`65a0bc8b80d1fd41`, 128 518 byte, source==module==disk in
   a clean subprocess).

---

## 6. Files touched

- `backend/core/persistence.py` (+~110 lines)
- `backend/core/persistence_safety.py` (+~95 lines)
- `backend/core/state_manager.py` (+15/−6)
- `backend/core/fase518.py` (re-certification only)
- `backend/tests/test_persistence_sidecar_safety.py` (new, 6)
- `backend/tests/test_persistence_durability.py` (new, 4)
- `backend/tests/test_persist_sidecar_ordering.py` (new, 2)
- `backend/tests/test_persistence_invariants.py` (new, 6)
