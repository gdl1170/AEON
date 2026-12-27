# AEON MASTER CLOSURE EPIC — FINAL CLOSURE AUDIT (Domain G)

- **Data**: 2026-10-07
- **Scope**: chiusura dei finding GAP-1 dell'epic master di chiusura, dominio per
  dominio (A–F), con commit **isolato per dominio** e verifica per-dominio.
- **Metodo**: RIPRODUCI → RCA → FIX → RED → GREEN → REGRESSION → AUDIT →
  COMMIT ISOLATO → POST-COMMIT → CLOSURE. Nessuna soglia abbassata, nessun
  writer KG nuovo, nessun reset globale, nessun test indebolito.
- **Canonical**: `b32c9a2ded1df85b934eef5079a2b0d5d25b916becdb6db1ad694fce2e49961e`
  (6 469 977 B), 26ª ri-certificazione (Dominio F). Authority registry = M8
  `CERTIFIED_STATE` = path-map = lo stesso blob. Pin coerente.
- **Stack**: **fermo** al termine (run.sh/uvicorn SIGTERM, morte reale
  verificata, porte 8000/3000 libere).

## Tabella di chiusura

| Dominio | Finding | Status | Fix commit | Verifica |
|---|---|---|---|---|
| A | KG writer authorization: `authorized_write(responsible_module=...)` scriveva l'owner dalla **stringa** fornita dal chiamante; marker forgiabile → qualsiasi modulo poteva scrivere il KG | **CLOSED** | `58d62e94` | `tests/test_kg_writer_authorization_structural.py` (17): claim forgiato per ogni voce whitelist → `PermissionError`, 0 nodi; private-state forgery → DENIED; RED/GREEN 3 failed→17 passed; determinismo 6×6 seed |
| B | Maintenance **auditability**: `_TRACE` registrava solo l'**emissione** di una capability, mai l'**uso** (accettata/rifiutata) | **CLOSED** | `5712c6ca` | `tests/test_maintenance_audit_trail.py` (9): ring buffer `_WRITE_AUDIT` append-only; canary 8 failed/1 passed; determinismo 6 seed; `/health` espone count+last |
| C | test-lane/quality-matrix truth: docstring conftest stale, marker `core` inutilizzato, claim `stress` falso, gate coverage ambientale contraddittorio, 15 `lane` divergenti da `cat` | **CLOSED** | `f7fe7bc6` | `tests/test_lane_a_fail_closed.py` verde; JSON valido, 0 divergenze `lane`/`cat` |
| D | S10 invariants contract: `_kg_writer_gate()` **vacuo** (copia privata, non consultava l'autorità reale); `_canonical_state_integrity()` path cwd-relativo + hash hardcoded stale; CI non eseguiva S10 | **CLOSED** | `c66603ff` | `tests/test_s10_invariants_ci.py` (14): 100% line coverage, `--cov-fail-under=100`; RED/GREEN baseline vacuo |
| E | Semantica "COSA HO APRESO": 8 difetti (label/popolazioni errate, `coherence_guard` accidentale, `consolidation_level`>1, `error_rate` come Thought, `internal_consistency` senza producer, census come delta, `Scartati: 0` inventato) + contratto `discarded` | **CLOSED** | `9a223783` + `feeb9816` | 98 passed (semantic contract/audit/determinism/state_axes/report/summarizer/query service); `quality_matrix` `finding_status: CLOSED` |
| F | Canonical in drift mai ricertificato (`527ea309` authority vs `b32c9a2d` live) + `users.json` fingerprint stale | **CLOSED** | `5e588123` | `test_m8_artifact_isolation.py` + `test_s10_invariants_ci.py` + `test_audit_registry_contract.py` (36); restore isolato: conf 0.411, `knowledge_graph`, KG 257/195, GATE1 canonical intatto |

### Chiusure di supporto (precedenti, già committate)
| Finding | Status | Commit |
|---|---|---|
| Lane A fail-open (classificazione mancante) | CLOSED | `7fc24ae4` (+ hook `5f410fdb`) |
| ACV5 intrinsic flakiness registration | CLOSED | `c46e08a7` (+ RCA `c035329a`, fix determinismo `ee8e483a`) |
| g39 sidecar write governance (18 artifact, unico choke-point) | CLOSED | (epic sidecar, vedi AGENTS) |
| registry path-map stale | CLOSED | (vedi AGENTS) |
| canonical/launch write governance (`force=True` gated, capability) | CLOSED | (vedi AGENTS) |

## Conteggi espliciti

- **Batch di verifica governance consolidato** (A+B+C+D+F + canonical/launch/maintenance):
  **180 passed, 0 failed** (stack fermo).
- **Dominio E surface**: 98 passed.
- `tests/quality_matrix.json`: `total` **50**, `summary` **{ENVIRONMENTAL: 13, OPEN: 37}**;
  **0 voci non classificate**; `lane` == `cat` su tutte le voci.
- **Cluster aperti dichiarati (non nascosti)**:
  - `_sm/context_evidence` — OPEN (12 test): gap di isolamento del singleton `_sm`,
    non violazione del choke-point.
  - `r6r7/conflict_detection` — OPEN (1 test): `test_c3_conflicting`, 0 candidati
    conflicting dove ne attende ≥1 (fallisce anche in isolamento).
  - `silent-except-graph-ingestion` — OPEN (1 test): `backend/core/graph_ingestion.py`.
  - `p1-isolation-guard-attribution` — OPEN: il guard non distingue il writer
    periodico ACOS del server live da un leak di test.
- **Failure pre-esistenti non correlate** (A/B-verificate su baseline via stash):
  `test_registration_declares_flaky_not_fixed`, `test_i_asc_2` (RC-C, decisione di
  design aperta), `test_production_middleware_matrix`/`test_e_subprocess_isolation_gate`
  (ambientali: `aeon_core` non nel PYTHONPATH del subprocess).

## Verdetto

**GO — epic chiusa.** Tutti i domini A–F sono chiusi con fix committato e
verifica misurata; i cluster residui sono dichiarati OPEN con root cause
classificata e non sono stati né indeboliti né riclassificati per farli passare.
Nessun invariante di governo violato:
- INV-11 (KG writer whitelist) invariata e ora **verificata strutturalmente** (A);
- choke-point canonical/sidecar unico, `force=True` gated (B);
- S10 invariants reali, gate 100% in CI (D);
- canonical `b32c9a2d` ricertificato, authority/pin/M8 coerenti (F);
- `PROTECTED_FILES_BASELINE`: nessun drift silenzioso.

### Residui operativi (fuori dal verdetto)
- `KNOWN_UNMIGRATED_SIDECARS = ()` (già chiuso dall'epic sidecar); il gate è
  l'unico choke-point dichiarato per gli artifact persistenti.
- I 3 cluster OPEN sopra richiedono una RCA di isolamento dedicata (fuori dal
  perimetro di questa epic).
- Stack lasciato fermo; riavvio su richiesta (default read-only, o
  `AEON_PERSISTENCE_POLICY=authorised` per scritture).

---

# SESSIONE 2026-10-07 — PRIMARY-ONLY ATTRIBUTION (chiusura del cluster KNOWLEDGE→MEMORY)

- **Finding**: contract-drift nel loop di strategie. `_run_reasoning`
  **terminava** il loop appena il `ReasoningEngine` produceva un trace con
  `inference_available=True`, quindi `MEMORY_DEDUCTION` non eseguiva mai nel
  percorso reale e non era mai osservabile/accreditabile (contraddizione
  strutturale: `kmb_8`/`kmb_19`/`psc_1`/`pscr_3` richiedono il fallback
  osservabile; RING-1 `r2` richiedeva il fallback **assente**).
- **Decisione (utente)**: **primary-only attribution** — ogni strategia
  eseguibile viene tentata e **tracciata** nel percorso reale, ma è accreditata
  (PRIMARY) solo la **prima** che produce una conclusione semantica
  (`strategy_primary:`). `r2` aggiornato al nuovo contratto e documentato nel
  file (fallback può eseguire come *attempt* ma non sovrascrive mai RE genuino).
- **Fix**: `core/cognitive_router.py::_run_reasoning` (run-all + marker
  primary; `MEMORY_DEDUCTION`-first continua a sopprimere il motore → EPC-2/T4
  intatti); `core/behavioral_adaptation.py::_derive_reasoning_strategy` legge
  il marker primary per primo; `tests/test_reasoning_fallback_semantics.py::r2`
  allineato. Fix collaterali: `graph_ingestion` silent-except, aritmetica IT in
  `cognitive_query_router`, lowercase del context in `behavioral_adaptation` (+
  `test_epc_6`).

## Full regression (per-modulo, un processo per modulo, `-p no:randomly`)

**311 moduli** eseguiti su HEAD **e** sul codice corrente, confronto **per
insiemi di nodi**:

| | passed | failed (distinct) |
|---|---|---|
| HEAD baseline | 4617 | **40** |
| Corrente (primary-only) | 4617 → vedi sotto | **30** |

| esito | conteggio | nodi |
|---|---|---|
| **FIXED** | **10** | `test_arithmetic_computational`, `test_epc_6`, `test_i_kmb_8`, `test_i_kmb_19`, `test_i_beh_11`, `test_no_silent_except_pass_remain`, `test_i_psc_1`, `test_i_pscr_3`, `test_i_rte_10_negative_learning_persisted`, `test_i_sc_9_reuse_adaptation_chain` |
| **REGRESSIONI** | **0** | — |

- Canonical `b32c9a2d…` (6 469 977 B, mtime 1790804770) **byte-identico**;
  stack fermo; nessun file protetto toccato.
- `quality_matrix.json`: `total` **45**, `summary` **{ENVIRONMENTAL: 14, OPEN: 31}**;
  nuove voci in `resolved_fixes` (`primary_only_attribution_md_observability`);
  cluster `rc-c-selected-vs-engaged` registrato (10 test).

### Residui (pre-esistenti, A/B-verificati, NON nascosti)
- **RC-C `SELECTED != ENGAGED` (10 test)** — `domain_knowledge`/`composition`
  sono mappati (deliberatamente, RC-A) su `DOMAIN_COMPOSITION`, che attraversa
  il gate di reorder ma **non è eseguito** da `_run_reasoning` → il reorder è un
  no-op comportamentale. Richiede una **decisione di design** (quali outcome
  sono attribuibili a una strategia riordinabile). Cluster `rc-c-selected-vs-engaged`.
- **ENVIRONMENTAL (3)** — `pscr_2` (il KG ora risolve sempre un'inferenza:
  nessun trace-only `reasoning_engine: None`), `psc_7`/`pscr_11`
  (`no_fabrication_baseline_preserved`, dipendenti dallo stato del KG).

**Verdetto sessione: GO** — 10 test chiusi, 0 regressioni su 311 moduli, canonical
intatto, invarianti INV-11 / choke-point / S10 rispettati; i residui sono
classificati e richiedono una decisione di design (RC-C), non un fix di test.