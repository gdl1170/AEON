# WRITE-PATH MAP — AEON Phase 1

Mappa di **tutti** i componenti che possono modificare lo stato cognitivo o gli artefatti
persistenti. Classificazione: **AUTHORIZED** / **DANGEROUS** / **LEGACY** / **UNKNOWN**.

---

## A. Scritture su `state.json` (stato cognitivo principale)

| # | Componente | File:funzione | Destinazione | Trigger | Atomicità | Lock | Validazione | Error handling |
|---|---|---|---|---|---|---|---|---|
| W1 | Persist loop asincrono | `main.py:72-78` `periodic_save_loop()` → `gs.persist()` | `state.json` (via `state.json.tmp` + `os.replace`) | ogni 3s | **ATOMICA** (tmp+fsync+replace) | `_save_lock` **process-locale** | nessuna pre-write | `except: pass` |
| W2 | Persist su shutdown | `main.py:99` lifespan `gs.persist()` | `state.json` | shutdown | atomica | process-locale | nessuna | wrapped in `try/except` nel caller |
| W3 | Persist manuale API | `api/routes/{advanced,ask,education,evolution,kacf,ontology,state,web_files}.py` + `api/routes.py` + `api/_routes_legacy.py` → `_sm.persist()` | `state.json` | endpoint POST/azioni | atomica | process-locale | nessuna | interno `_run_save` con `log.exception` |
| W4 | `_save_incremental` | `core/persistence.py:867-915` | scrive `state.json.tmp` (path fisso) poi `os.replace` | chiamata da `save_state` | atomica (ma path .tmp condiviso) | **solo process-locale** | `_extract_module_data` può restituire `None` | `log.exception("Incremental save failed")` |
| W5 | `recover_state` | `core/persistence.py:1300-1326` | **rinomina** `state.json`→`.bak.<ts>`; **copia** backup→`state.json` | load fallito | rename atomico; copy2 no | nessuno | `_validate_data` (3 chiavi) | log.error + restore silenzioso |
| W6 | `_find_latest_backup` | `core/persistence.py:1286-1297` | legge `.bak.*` (read-only) | da `recover_state` | read | nessuno | `json.loads` intero file + `_validate_data` | `continue` su errore (skip) |
| W7 | `reset()` | `core/state_manager.py:1180-1598` | re-inizializza **in memoria** tutti i componenti (engine, memory, KG, candidate, …) | endpoint `/reset?confirm=true` (`api/routes/state.py:521`) | n/a (memoria) | nessuno | nessuna | log.info |

### Writer che modificano il Knowledge Graph (in memoria)

| # | Componente | File:funzione | Destinazione | Classificazione |
|---|---|---|---|---|
| W8 | **KAE gateway** | `core/knowledge_acquisition_engine.py` `submit_candidate` / `validate_candidate` / `ingest_*` | `KnowledgeGraph` via `authorized_write()` | **AUTHORIZED** (gateway unico, write-guard reale) |
| W9 | **Write-guard KG** | `core/enhanced_knowledge_graph.py:204-225` `_check_write` | blocca scritture non autorizzate | **AUTHORIZED** (difensivo, da NON rimuovere) |
| W10 | KG authority router | `core/kg_authority_router.py` (gate `KG_AUTHORITY_ENABLED`) | abilita/disabilita scritture KG | **AUTHORIZED** (gate, default OFF) |
| W11 | EvolutionaryMemory → consolidated | `core/evolutionary_memory.py:242-288,523-547` | promuove ephemeral→consolidated con `verified=True` per soglia confidence | **DANGEROUS** (bypass Candidate→Validation se gate OFF) |
| W12 | Auto-train | `api/routes/evolution.py:287-295` | marca `verified=True` su item | **DANGEROUS** |
| W13 | User teach | `api/routes/state.py:883-907` | scrive memoria/richieste di knowledge | **DANGEROUS** (legacy bypass) |
| W14 | KACF engine | `core/kacf_engine.py:806-825` | `ingest_*` su KG (bypass Candidate→Validation parziale) | **DANGEROUS** |
| W15 | Web files upload legacy | `api/routes/web_files.py:126-143` | import file → candidate/memoria | **LEGACY** |
| W16 | Conversation learning | `core/conversation_learning.py:336-371` | scritture memoria→knowledge | **DANGEROUS** (gate OFF) |

---

## B. Altri artefatti di stato persistenti

| # | File | Writer | Atomicità | Lock | Classificazione |
|---|---|---|---|---|---|
| W17 | `data/users.json` | `core/auth.py:77-82,111-117` (mkstemp+fsync+replace) | **ATOMICA** | nessuno cross-process | AUTHORIZED |
| W18 | `data/acos_state.json` | `core/acos/acos.py:240` (`open(...,"w")` diretto) | **NON atomica** (truncate+write) | nessuno | **DANGEROUS** |
| W19 | `data/dcf_state.json` | `core/dcf/distributed_cognition_engine.py:495` (`open(...,"w")`) | NON atomica | nessuno | LEGACY |
| W20 | `data/knowledge_gaps.json` | `core/knowledge_gap_store.py:113` (`open(...,"w")`) | NON atomica | nessuno | AUTHORIZED (dati derivati, ricostruibili) |
| W21 | `data/telemetry_cache.json` | `core/error_handling.py:252` (`write_text`) | NON atomica | nessuno | AUTHORIZED (telemetria, ricostruibile) |
| W22 | `state_assets/vocab_*.json` | `core/persistence.py:82-100` `_asset_write` (mkstemp+fsync+replace) | ATOMICA | nessuno cross-process | AUTHORIZED (ma .tmp orfani trovati) |
| W23 | `rate_limit.db` | rate-limit store (SQLite) | sqlite ACID | sqlite | AUTHORIZED |
| W24 | `observatory.db` | `AEONObservatory` | non collegato (vuoto) | — | UNKNOWN (non wired) |
| W25 | `core/error_handling.py` PERSIST_PATH | telemetria | non atomica | nessuno | AUTHORIZED |

---

## Sintesi

- **AUTHORIZED**: W1-W4 (save con atomic write), W8-W10 (KAE+write-guard+gate), W17, W20-W23.
- **DANGEROUS**: W11-W14, W16 (bypass Candidate→Validation / memoria→knowledge attivi se gate
  OFF), W18 (write non atomica su `acos_state.json`).
- **LEGACY**: W15, W19 (canali legacy, non nel pipeline canonico).
- **UNKNOWN**: W24 (observatory.db non wired).

Il freewza (FREEZE, §4) ha **sospeso** (SIGSTOP, PID 89972) l'unico processo che scriveva
`state.json` a runtime; nessun writer è stato modificato nel codice (conforme §11: "Non
modificare ancora i writer salvo necessità assoluta per il freeze").