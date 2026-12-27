# M4 — FINAL_REPORT.md

## FINAL REPORT — MILESTONE 4: PERSISTENCE / DIRTY CONSOLIDATION

> Stato: **COMPLETATA** — Verdict: **PASS**
> Baseline pre-M4: `backend/state.json` sha256 `28a4dc2eadffd6f0` (certificata, immutabile)
> Nuova baseline M4: `recovery/development/M4/baseline/` (state `28a4dc2eadffd6f0`, manifest `11de6092fdaa89e7`)

---

## A. Obiettivo

Rendere la persistenza del sistema conforme al contratto dichiarato,
eliminando le due cause root individuate nell'Architecture Audit:

- **AD-1** (contract mismatch): il sistema dichiarava persistenza incrementale
  a 3s, ma di fatto eseguiva un full-save a 30s (RPO reale 30s, non documentato).
- **AD-2** (double dirty source): `persistence.mark_dirty(set)` e il counter
  `state_manager._dirty` non erano sincronizzati → decisioni di persistenza
  basate su due sorgenti di verità divergenti.
- **AD-10** (baseline immutabile): nessuna runtime/verifica poteva usare la
  baseline certificata come SAVE_PATH.

Risultato: una **singola sorgente di verità** per lo sporco
(`persistence._dirty_modules`), RPO **dichiarato ≤30s**, shutdown bloccante,
baseline certificata immutabile per l'intera suite.

---

## B. Fix implementati

| ID | Fix | File |
|----|-----|------|
| M4.1 | Unica authority dirty: `_dirty_modules`; `mark_dirty("*")`; `persist(force)`; `self._dirty` rimosso | `persistence.py`, `state_manager.py` |
| M4.2 | `_save_incremental(kwargs, force_full)`: full-save esplicito, clear dirty SOLO dopo write riuscita | `persistence.py` |
| M4.3 | `_full_state_cache` rimosso (dead code) | `persistence.py` |
| M4.4 | Lifespan shutdown: `persist(force=True)` + `flush(timeout=30)` bloccante | `main.py` |
| M4.5 | 12 test crash/flush del contratto | `test_m4_persistence_consolidation.py` |
| M4.6 | 3 test E2E runtime + recovery | `test_m4_runtime_e2e.py` |
| TD-001 | Conftest module-level SAVE_PATH redirect → baseline immutabile | `tests/conftest.py`, `test_benchmark.py` |

---

## C. Contratto di durevolezza (approvato)

- RPO ≤ 30 secondi (full-save batch a 30s esplicito; nessuna write a 3s).
- Persistenza fisica SOLO via `atomic_write` + `record_write` (mai parziale).
- `_dirty_modules` unica authority; clear solo dopo successo; dirty retain su failure.
- Shutdown: `lifespan` termina solo dopo `flush()` confermato (I-P4).

---

## D. Verifica

| Check | Result |
|-------|--------|
| M4 test suite (12 crash/flush) | 12/12 PASS |
| M4 E2E + recovery (3 test) | 3/3 PASS |
| Regressione full suite | **2700 passed**, 2 skipped, 2 xfailed |
| Coverage | 67.50% ≥ 60% (gate) |
| Baseline post-suite | byte-exact `28a4dc2eadffd6f0` (TD-001 risolto) |
| Audit delta stato | **zero delta** (byte-identical, solo codice) |
| Recovery fail-closed (corrupt state) | PASS (`RecoveryRequired`) |
| Single dirty authority grep | PASS (nessun residuo `self._dirty`/`_full_state_cache` in persistence path) |

---

## E. Debito residuo registrato (fuori scope M4)

AD-3..AD-9 restano REGISTERED in `recovery/development/TECHNICAL_DEBT_REGISTER.md`
(TD-002: AD-1, TD-003: AD-2 risolti; AD-3..AD-9 per audit breve post-M4).

---

## F. Conclusione

M4 completa. La persistenza ora ha un'unica authority dirty, un RPO dichiarato
e coerente, uno shutdown bloccante verificabile e una baseline certificata
immutabile durante qualsiasi audit. Nessuna conoscenza persa; nessuna
regressione; nuova baseline M4 certificata senza sostituire il riferimento
pre-M4. Server STOPPED.