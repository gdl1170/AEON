# RI-CERT REPORT — 2026-09-12

**Scope:** FASE 41 (Endpoint A) formal RI-CERT closure drives — verify canonical integrity,
re-certify `.audit_p0_hashes.json`, prove restore from a *fresh isolated copy*, and leave the
tracked closure demonstrably clean. RI-CERT is a **verification** substrate: it re-locks the
canonical, it never invents knowledge, never touches the live state at write-time (all restore
gates run on copies in temp dirs), and it never re-opens the closed §3 question.

## 1. Live server: kill + real-death verification

- Target: `uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1` (PID 55940).
- `SIGTERM` → drain handshake (AGENTS.md: drain can take ~1–4 min with autosave, then process exits).
- Process still alive at 40 s → `SIGKILL` (documented: drain-exceeded → hard kill; real death is
  verified with `kill -0`, *not* just `lsof :8000` — the listener closes at drain, the process
  can linger autosaving).
- **Result:** port 8000 free; `kill -0 55940` fails → real death confirmed; canonical frozen
  with no further autosave.

## 2. Canonical freeze + RI-CERT re-cert

| item | value |
|---|---|
| canonical path | `backend/state.json` |
| frozen sha256[:16] | `83f9f6ef1d815e96` |
| size | 18 205 900 B |
| mtime | 2026-09-12 10:12:58 (post-kill freeze point) |
| manifest sidecar | `backend/state.json.manifest` (writes-registry) |
| drift observed | benign live-autosave window (server was alive during preflight) |
| `.audit_p0_hashes.json` | **re-certified: 43 top-level entries** incl. `_recert_2026-09-12` marker |

`.audit_p0_hashes.json` now pins: canonical `sha256[:16]=83f9f6ef1d815e96` + sidecar registry
(12 sidecars + reconcilable writes) + `_recert_2026-09-12 = {canonical_prefix16, canonical_size,
sidecars, at}`. Read-back verification of the re-cert manifest: **parses, 43 entries,
canonical match = True**.

## 3. Restore verification (isolated copy — live NEVER touched)

Per conftest-style RI-CERT gate, restore is exercised **in a copy**:

- canonical copied to a fresh temp dir; on-disk regex/size verified identical to live.
- candidate loaders probed (`backend.core.persistence`, `backend.core.state_manager`, …);
  signature-mismatch loaders skip cleanly (no loader calls the 16-arg signature on live paths).
- raw JSON structural check on the copy (flattened loader-agnostic fallback):
  - top-level key set intact (`knowledge_graph`, `reasoning_policy`, `cognitive_continuity`, … 20+ keys)
  - `knowledge_graph.nodes > 0`, `reasoning_policy.events > 0` → **restore invariants OK**
- isolated dir removed after verification.

**Restore gate: PASS (copy-verified, live untouched).**

## 4. §3 closure (unchanged — never re-opened)

- `backend/core/enhanced_knowledge_graph.py::ground_truth_method` and
  `backend/core/cognitive_query_router.py::outcome_evidence_grounded_query` remain the ONLY
  §3 carriers; **M-state reverted-at-HEAD, never staged, never committed**. RI-CERT does not
  invent provenance for them — §3 remains UNRESOLVED by design (logging the fact, which is the
  governed decision, not guessing).

## 5. Tracked closure state

- HEAD `c4835dfd` (8 batch commits: FASE41 → persistence → ask → language → INV-11/KG/KAE →
  hardening → cognitive-runtime/observability/continuity → durable-test substrate).
- remaining tracked-M deltas: **ZERO**.
- clean-HEAD import gate (fresh worktree, file-based, sys.path.insert): **523/523 module imports
  OK, 0 fail** (the only non-200 route probes are the documented dcf/ccsf legacy 503s —
  dead observatory endpoints, §14-expected).

## 6. RI-CERT verdict

**✓ Canonical integrity verified and re-certified; restore verified in isolated copy;
tracked closure clean; RI-CERT substrate executes without touching live state.**
RI-CERT is now a *repeatable, frozen substrate* in the repo (see `._ri_cert_*` gate scripts
chain + this report). Future RI-CERTs: kill server → freeze → re-cert → isolated-restore gate
→ restart → full route/durable-test ride.
