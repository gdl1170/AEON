# WRITE-PATH REPORT — AEON PHASE 2

Inventario aggiornato dei writer dello stato con livello di sicurezza dopo la
PHASE 2 (§25). Baseline = report PHASE 1 `4_WRITE_PATH_MAP.md`.

## Stato primario `state.json`

| Writer | File:funzione | Destinazione | Lock | Temp file | Atomicità | Validazione | Backup | Classificazione |
|---|---|---|---|---|---|---|---|---|
| Persist loop | `main.py` `periodic_save_loop` → `gs.persist()` → `_sm.persist()` | `state.json` | `_save_lock` (thread) + `fcntl.flock` | **unico** `mkstemp` | atomica (fsync+replace) | **pre+post** (`validate_state_dict`) | rotazione safe | **SAFE** |
| Shutdown persist | `main.py` lifespan `gs.persist()` | `state.json` | idem | unico | atomica | pre+post | rotazione safe | **SAFE** |
| Save incrementale | `core/persistence.py` `_save_incremental` | `state.json` | idem | unico | atomica | pre+post | rotazione safe | **SAFE** |
| Recovery | `core/persistence_safety.py` `recovery_transaction` | `state.json` (+`.bak`) | `fcntl.flock` | unico | atomica (replace) | schema+semantics | preserva original | **SAFE** |
| Reset endpoint | `api/routes/state.py:521` `/reset?confirm=true` → `_sm.reset()` | in memoria + save | — | — | — | post-save via persist | — | **DANGEROUS** (esplicito, richiede conferma) |

## Artefatti secondari

| Writer | File | Temp | Atomicità | Lock | Classificazione |
|---|---|---|---|---|---|
| `auth.py` | `data/users.json` | mkstemp+fsync+replace | atomica | — | **SAFE** |
| `acos.py:240` | `data/acos_state.json` | `open(...,"w")` | **NON atomica** | — | **UNSAFE** |
| `dcf/persistence.py:495` | `data/dcf_state.json` | `open(...,"w")` | NON atomica | — | **LEGACY** |
| `knowledge_gap_store.py:113` | `data/knowledge_gaps.json` | `open(...,"w")` | NON atomica | — | **SAFE** (derivato, ricostruibile) |
| `error_handling.py:252` | `data/telemetry_cache.json` | `write_text` | NON atomica | — | **SAFE** (telemetria) |
| `persistence.py` `_asset_write` | `state_assets/*.json` | mkstemp+fsync+replace | atomica | — | **SAFE** (ma .tmp orfani storici) |
| rate-limit store | `rate_limit.db` | sqlite ACID | — | — | **SAFE** |
| `AEONObservatory` | `observatory.db` | non collegato | — | — | **UNKNOWN** (non wired) |

## Knowledge Graph (in memoria, persistito via state.json)

| Writer | File | Classificazione |
|---|---|---|
| KAE gateway (`authorized_write`) | `core/knowledge_acquisition_engine.py` | **SAFE** (gateway unico) |
| Write-guard | `core/enhanced_knowledge_graph.py:204` | **SAFE** (attivo, invariante) |
| KAE authority router | `core/kg_authority_router.py` (gate) | **SAFE** |
| EvolutionaryMemory→consolidated | `core/evolutionary_memory.py:242-288` | **DANGEROUS** (gate OFF) |
| Auto-train | `api/routes/evolution.py:287-295` | **DANGEROUS** |
| User teach | `api/routes/state.py:883-907` | **DANGEROUS** (legacy) |
| KACF ingest | `core/kacf_engine.py:806-825` | **DANGEROUS** |
| Web files legacy | `api/routes/web_files.py:126-143` | **LEGACY** |
| Conversation learning | `core/conversation_learning.py:336-371` | **DANGEROUS** (gate OFF) |

## Conclusione

- Il percorso **critico** (`state.json`) è ora SAFE: atomic, cross-process locked,
  validato pre/post, fail-closed.
- Gap **non ancora risolti** (fuori scope PHASE 2): `acos_state.json` e
  `dcf_state.json` non atomici; bypass cognitivi (auto-train, user teach, KACF)
  dipendono dal gate KG (già trattati nel audit architetturale, PHASE 3+).