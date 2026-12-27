# M4 — PERSISTENCE / DIRTY CONSOLIDATION — DESIGN

> Milestone di **consolidamento architetturale** su AD-1 + AD-2 (+ AD-10 come regola
> operativa già normata in Costituzione §11.5). Nessuna modifica al codice in questo
> documento: solo il contratto formale e il piano di intervento.
>
> Fonte finding: `recovery/development/ARCHITECTURE_AUDIT/01_ARCHITECTURE_AUDIT_REPORT.md`
> (AD-1, AD-2); registrazione debito: `TECHNICAL_DEBT_REGISTER.md` (TD-002, TD-003).
> Baseline di partenza: `28a4dc2eadffd6f0` / manifest `11de6092fdaa89e7` — server STOPPED,
> verificata con la nuova regola AD-10 (§11.5) prima di redigere questo documento.

---

## 1. Contesto tecnico reale (verificato sul codice)

### 1.1 Catena di salvataggio

```
main.py:100-104 (periodic_save_loop, ogni 3s)  ─┐
main.py:132 (lifespan shutdown: gs.persist())   ├─► state_manager.persist()  (state_manager.py:1093)
api routes (_sm.mark_dirty())                   │       │ guarda solo self._dirty (counter)
core modules (persistence.mark_dirty(module))   │       │
                                                ▼       ▼
                                     _run_save (thread daemon, :1110)
                                                ▼
                                    persistence.save_state(...)
                                                ▼
                                    _save_incremental (persistence.py:916)
                                                │
                    ┌───────────────────────────┴───────────────────────────┐
                    ▼ is_full_save (30s / no dirty / no file)              ▼ else (incrementale)
         atomic_write + record_write (persistenza)              full_json -> _full_state_cache (MORT0: mai scritto)
```

### 1.2 Fatti confermati dinamicamente (audit M4-0)

- Journal manifest: 200 scritture, **delta 30.0s esatti** (184×30.0, 12×30.1, 2×29.9, 1×30.2).
  Nessuna scrittura a 3s o 10s. → la persistenza reale è **full-save batch a 30s**.
- `_full_state_cache` (persistence.py:269, :924, :977) è **assegnato ma mai letto**.
- `state_manager.persist()` guarda **solo** `self._dirty` (counter), mentre i core
  popolano `_dirty_modules` (set) via `persistence.mark_dirty` — canali non sincronizzati.
- `lifespan` shutdown chiama `gs.persist()` senza `flush()` → il thread daemon può essere
  interrotto dall'exit del processo a metà scrittura (race).
- AD-10 confermato live: un uvicorn vivo ha riscritto la baseline durante l'audit.

---

## 2. Il contratto formale di durevolezza (DEFINIZIONE)

### 2.1 Semantica di `dirty`

Una **unica sorgente di verità**: il modulo `persistence` mantiene il set `_dirty_modules`
(per-modulo). Lo `StateManager` NON possiede più un counter separato: `mark_dirty()` su
`state_manager` diventa **delega** a `persistence.mark_dirty("*")` (tutto lo stato),
oppure viene rimosso a favore di un solo percorso.

| Concetto | Definizione |
|---|---|
| **dirty** | un modulo è dirty se il suo stato in memoria è più recente dell'ultima scrittura fisica del suo sotto-oggetto su `state.json` |
| **sorgente di verità** | `persistence._dirty_modules` (set). Nessun altro contatore di dirty. |
| **registrazione** | `persistence.mark_dirty(module_key)` è l'UNICO punto in cui si dichiara "c'è qualcosa da salvare". `_sm.mark_dirty()` (route) DELEGA a `mark_dirty("*")`. |
| **consumo** | `state_manager.persist()` decide se salvare osservando `_dirty_modules` (e i timer), NON `self._dirty`. |

### 2.2 Obiettivo di durevolezza (RPO)

> **Recovery Point Objective dichiarato: ≤ 30 secondi.**
> Il sistema adotta il modello **full-save batch a 30s** (già reale), reso **esplicito**:

- Il batch a 30s è il contratto: una mutazione diventa durevole al massimo entro
  `_FORCE_SAVE_INTERVAL = 30.0s` dall'ultima full-save, oppure al `flush()` di shutdown.
- La dicitura "incrementale" è **rimossa** o ridefinita con significato vero:
  *preparazione in memoria* dei moduli dirty per il prossimo full-save (mai una scrittura
  parziale su disco).
- **Shutdown**: `lifespan` DEVE chiamare `gs.flush(timeout=…)` dopo `gs.persist()`,
  bloccando fino a completa scrittura, così che lo stato finale sia durevole a processo chiuso.

### 2.3 Crash during flush

- `atomic_write` (persistence_safety.py:429) scrive su file temporaneo unico, ri-legge,
  valida e fa atomic replace; un crash intermedio lascia lo `state.json` precedente intatto.
- Il journal `record_write` registra la scrittura **solo dopo** il replace riuscito.
- Un crash durante il flush NON produce uno stato corrotto: la finestra di perdita è
  coperta dall'RPO 30s + backup (`_cleanup_old_backups`).

### 2.4 Decisione esplicita del contratto

| Opzione scartata | Motivo |
|---|---|
| Persistenza incrementale vera a 3s (scrittura delta per modulo) | Frammenta il file, complica recovery/journal, costo/beneficio negativo rispetto a full-save 30s con RPO dichiarato |
| Write-through sincrono ad ogni mutazione | Strappo con runtime/LLM; degrado di performance inaccettabile |

---

## 3. Piano di intervento (ordine vincolante)

1. **Congelare la baseline** (fatto: `28a4dc2eadffd6f0`, verificata §11.5, server STOPPED).
2. **Registrare il debito** (fatto: TD-002, TD-003).
3. **Definire il contratto** (questo documento, §2).
4. **Unificare la sorgente di dirty** (solo `persistence._dirty_modules`):
   - `state_manager.mark_dirty()` → delega a `persistence.mark_dirty("*")` (o rimozione);
   - `persist()` decide su `_dirty_modules` e timer;
   - rimuovere `self._dirty`, `_save_done`, `_last_save_time` se non più usati.
5. **Correggere `_save_incremental`** (persistence.py:916-981):
   - il ramo `else` (non-full) NON deve dichiarare successo: produce solo la cache
     `_module_json_cache` per il full-save successivo;
   - il ramo full-save resta l'UNICO punto di `atomic_write` + `record_write`;
   - rinominare il flow per riflettere la semantica (es. `_prepare_modules` + `_write_full`).
6. **Eliminare `_full_state_cache`** se confermato mai letto (verificare con `rg` a inizio impl;
   il design prevede la rimozione, salvo riuso reale per la scrittura).
7. **`flush()` nello shutdown**: `main.py:132` → `gs.persist(); gs.flush(timeout=30)`.
8. **Test crash/flush** (non solo funzionali):
   - mutazione KAE (solo core, nessuna route) → `persist()` scrive entro <30s;
   - `_sm.mark_dirty()` (route) → stesso effetto del core (unica sorgente);
   - shutdown: `persist()`+`flush()` lascia su disco l'ultima mutazione (verifica byte/JSON);
   - crash simulato a metà flush: `state.json` precedente intatto + backup presente;
   - RPO: nessuna write fisica prima dei 30s se non richiesta; write fisica garantita entro 30s.
9. **Runtime E2E** (con `SAVE_PATH` TEMPORANEO — mai la baseline, §11.5/AD-10).
10. **Recovery check**: `recovery_transaction` su stato corrotto simulato; baseline intatta.
11. **Nuova baseline certificata** SOLO alla fine (snapshot + manifest + hash SHA-256).

---

## 4. Invarianti vincolanti

| ID | Invariante |
|---|---|
| I-P1 | Una sola sorgente di verità per dirty: `persistence._dirty_modules`. |
| I-P2 | La persistenza fisica avviene SOLO tramite `atomic_write` + `record_write` (full-save o shutdown flush). |
| I-P3 | RPO dichiarato ≤30s: ogni mutazione autorizzata è durevole entro 30s o al flush di shutdown. |
| I-P4 | Shutdown bloccante: `lifespan` termina solo dopo `flush()` confermato. |
| I-P5 | `_full_state_cache` non deve esistere se non letto (dead code zero in persistence). |
| I-P6 | Nessun runtime può avere la baseline come `SAVE_PATH` durante audit/verifiche (AD-10, Costituzione §11.5). |
| I-P7 | Il percorso `/ask` resta read-only sul KG; nessuna modifica al confine KAE/authority in M4. |

---

## 5. Confini e non-scopo

- **NON** si toccano: KAE/authority map, confine aeon_core⇄backend, API contract,
  legacy routes, frontend, rate-limit, snapshot lineage (AD-3/4/5/6/7/8/9 sono
  debito registrato per un audit breve post-M4).
- **NON** si modifica la baseline durante il lavoro: ogni E2E usa `SAVE_PATH` temporaneo.
- Il journal/versioning (`record_write`, `_state_version_counter`) resta invariato.

---

## 6. Rischi e mitigazioni

| Rischio | Mitigazione |
|---|---|
| Rimozione `self._dirty` rompe caller ignoti | `rg "\._dirty"` + `rg "mark_dirty"` completo a inizio impl; test di regressione |
| `flush()` aggiunge latenza allo shutdown | timeout parametrizzato; il flush attende solo write in corso (≤30s) |
| Doppio timer residuo (`_last_save_time` vs `_last_full_save`) | consolidare i timer in `persistence` (unico owner) |
| Nuova baseline "sporca" se un test scrive su path reale | TD-001 resta prerequisito; `SAVE_PATH` temporaneo in ogni test di M4 |

---

## 7. Definition of Done (M4)

- [x] Contratto di durevolezza (questo documento) approvato
- [x] Unica sorgente dirty attiva (`_dirty_modules`); `self._dirty` rimosso o delegato
- [x] `_save_incremental` corretto; `_full_state_cache` rimosso (o riusato solo se letto)
- [x] `flush()` in `lifespan` shutdown
- [x] Test crash/flush verdi (12 scenari) + regressione full suite (≥ baseline)
- [x] Runtime E2E con `SAVE_PATH` temporaneo (3 test)
- [x] Recovery check PASS
- [x] Nuova baseline certificata con manifest + hash SHA-256 (`recovery/development/M4/baseline/`)
- [x] Report M4 + aggiornamento Costituzione §19 (se serve)