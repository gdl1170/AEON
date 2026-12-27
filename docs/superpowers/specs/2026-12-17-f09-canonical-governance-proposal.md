# F-09 — Proposta di governance del canonical e delle gate pinned (2026-12-17)

Stato: **Opzione 2 implementata il 2026-12-17** (su indicazione owner
"continua"; nessuna scrittura canonica, nessun file protetto toccato).
**D3 (ri-certificazione del blob) eseguita il 2026-12-17** su GO esplicito
owner "go" a stack fermo: canonical `99b2f6a9…` → `6d73bc9c…` (31a ri-cert),
pin e registry aggiornati, pre-image in quarantena.

## Misura del 2026-12-17

- Server vivo: uvicorn PID 87022, cwd `backend/`, env
  `AEON_PERSISTENCE_POLICY=authorised` (verificato con `ps eww`).
- `backend/state.json` riscritto ~ogni 30 s: `state_version` 101565 → 101567 in
  un minuto, `content_hash` diverso a ogni scrittura, dimensione 63.090.838 →
  63.108.540 byte in 35 s. `state.json.manifest` resta `11de6092…`; cambia solo
  il journal `state.json.manifest.json`.
- `CERTIFIED_STATE` in `tests/test_m8_artifact_isolation.py` è
  `99b2f6a9…` (30a ri-cert, 2026-11-07): `test_f_baseline_immutable` fallisce
  sempre mentre il writer è vivo.
- `test_evidence_census.py` (`test_census_never_writes_the_canonical`) è
  fallito una volta e poi passato nello stesso minuto: legge il canonical due
  volte e il writer esterno può scrivere tra le due letture.
- `make dev-backend` / `make start-backend` hanno `AEON_ROLE` default
  `authorised` (senza `READ_ONLY=1`); `run.sh` e il Dockerfile hanno default
  `read_only`; `launch_policy` ha default fail-closed `read_only`. Il test
  `test_every_backend_launcher_declares_its_role` verifica che il Makefile passi
  da `AEON_ROLE`, non che il default sia read-only.

## Le tre politiche oggi in conflitto

| Gate | Comportamento sul drift del canonical |
|---|---|
| `test_m8_artifact_isolation.py::test_f_baseline_immutable` | **fallisce sempre** (hash pinnato storico 30a) |
| `test_evidence_census.py`, `test_rc8_*` (`PINNED_CANONICAL_SHA256`) | **skip** con messaggio "re-measure the pin" |
| `tests/conftest.py::_canonical_persistence_immutable` | **fallisce** se un file canonico cambia durante la sessione, con attribuzione `IN_PROCESS_TEST_WRITE` / `EXTERNAL_WRITER` |

Il guard di sessione è corretto e va mantenuto fail-closed per le scritture
in-process: è l'unica prova che la suite non tocca i dati reali. Il problema è
che le altre due famiglie leggono il file vivo come se fosse un fixture
deterministico. Ri-certificarlo a ogni scrittura non regge: il boot stesso
cambia il canonical (filtro ontologia 730 → 340) e il writer lo cambia ogni
30 s.

## Opzioni

### Opzione 1 — solo operativa (nessuna modifica di codice)

- Fermare il writer (PID 87022) e riavviare il backend con `./run.sh`
  (default read-only) oppure `AEON_MAINTENANCE_MODE=1` / `READ_ONLY=1`.
- Con il canonical congelato la suite torna deterministica; `test_f_baseline_immutable`
  resta rosso finché `CERTIFIED_STATE` non viene ri-certificato.
- Costo: disciplina dell'operatore; non elimina l'incoerenza fail/skip tra le
  gate; il prossimo avvio authorise riapre il problema.

### Opzione 2 — separare isolamento test da certificazione del canonical (raccomandata)

- La suite di default verifica solo codice contro copie isolate:
  - il guard di sessione resta fail-closed e attribuito (`IN_PROCESS_TEST_WRITE`
    fallisce sempre; `EXTERNAL_WRITER` continua a fallire se la sessione legge il
    canonical vivo);
  - tutti i test che leggono `backend/state.json` reale sono marcati
    `live_canonical` e esclusi dal run di default (o attivati solo con
    `AEON_VERIFY_LIVE_CANONICAL=1` a stack fermo). `test_f_baseline_immutable`
    diventa verifica di manifest + coerenza del registry, non di un hash vivo.
- Nasce uno script di governance del canonical (es. `scripts/canonical_status.py`)
  con: `status` (hash corrente vs ultima certificazione in
  `.audit_p0_hashes.json`, drift visibile e non silenzioso), `verify` (sortie
  non-zero se il canonical non è quello certificato, da usare in pre-release),
  `freeze` (procedura di quarantena/certificazione a stack fermo).
- Le pin di contenuto (`test_evidence_census`, `test_rc8_*`) restano skip sul
  drift ma vengono elencate dallo `status` come "da ri-misurare" quando il blob
  cambia.
- Decisione accessoria: allineare il default del Makefile a `read_only`
  (writer solo con richiesta esplicita `AEON_PERSISTENCE_POLICY=authorised` o
  `READ_ONLY=0`), così il server dev non invalida la certificazione per
  distrazione. Il test di launcher va aggiornato di conseguenza.

Criteri di accettazione se GO: suite di default verde con o senza server dev
vivo; canary di scrittura in-process ancora rosso; drift del canonical
mostrato da `status` e dal test opt-in, mai silenzioso; nessuna modifica ai
dati canonici.

### Opzione 3 — ri-certificare il blob corrente

- Fermare il writer, drain, congelare, copiare in quarantena, aggiornare
  `CERTIFIED_STATE`, i `PINNED_CANONICAL_SHA256`, `.audit_p0_hashes.json` e i
  documenti.
- Costo: ~63 MB da ristudiare, pin di contenuto (census/rc8) da ri-misurare sul
  blob nuovo, e il problema torna al primo boot authorise. Ha senso solo a un
  freeze di release, non come routine di sviluppo.

## Raccomandazione

1. **Subito (operativo):** riavvio del backend in read-only o maintenance mode
   per verificare dal vivo il fix CEI (`/api/v1/observatory/cei` ≠ 0,
   `/api/v1/observatory/health`).
2. **Se GO all'Opzione 2:** implementare la separazione `live_canonical` +
   `scripts/canonical_status.py` + default Makefile read-only, con test
   dedicati (guard in-process ancora fail-closed, canary rosso, `status` che
   segnala il drift).
3. **Opzione 3 solo a release candidate:** ri-certificazione del canonical a
   stack fermo con GO esplicito.

## Implementazione Opzione 2 (2026-12-17)

- `backend/tests/conftest.py`: marker `live_canonical`; i test marcati sono
  saltati di default e girano solo con `AEON_VERIFY_LIVE_CANONICAL=1`. Il
  guard di sessione ha `select_blocking_findings`: `IN_PROCESS_TEST_WRITE`
  blocca sempre; `EXTERNAL_WRITER` blocca solo in modalità verify, altrimenti
  è riportato come warning non bloccante.
- Marker `live_canonical` registrato in `backend/pyproject.toml` e applicato (17 test + 1 modulo) a
  `test_m8_artifact_isolation.py::test_f_baseline_immutable`,
  `test_evidence_census.py` (5 test canonici), `test_rc8_linkage_and_duplicates.py`,
  `test_rc8_producer_reconciliation.py`, `test_rc8_source_verification.py`,
  `test_multi_source_pipeline_contract.py`, `test_rc7_upload_path_contract.py`,
  `test_rc8_f_answer_path_battery.py`, `test_definition_proof.py`,
  `test_rc10_benchmark_gate0.py` (intero modulo).
- `test_m8_artifact_isolation.py::test_f_certification_registry_is_consistent`:
  verifica manifest + coerenza registry senza leggere l'hash vivo.
- `backend/scripts/canonical_status.py`: `status` (hash corrente vs
  `.audit_p0_hashes.json`, stato manifest, pin di test stale) e `verify`
  (exit 1 su drift/manifest mismatch). Sola lettura.
- `Makefile`: `AEON_ROLE` default `read_only` per `dev-backend` e
  `start-backend`; writer solo con `PERSIST=1` o
  `AEON_PERSISTENCE_POLICY=authorised` (`READ_ONLY=1` vince).
- `backend/tests/test_f09_canonical_governance.py`: 8 test (status/verify/
  JSON CLI, skip opt-in, policy guard, default Makefile), tutti verdi.
- Verifica: batch mirato (F-09 + M8 + evidence census + rc8 + definition proof +
  launch governance + restore index + observatory contract + retrieval metrics)
  124 passed, 7 skipped; `AEON_VERIFY_LIVE_CANONICAL=1` fa fallire
  `test_f_baseline_immutable` sul blob vivo (drift atteso); `verify` exit 1.

## Decisioni richieste all'owner

- D1: Opzione 2 — implementata su "continua"; confermare o revertire.
- D2: default Makefile read-only — applicato; confermare o revertire.
- D3: Opzione 3 — **eseguita il 2026-12-17** su GO owner "go": stack
  `run.sh --persist` (PID 92838/92844) + frontend (PID 92952) fermato,
  canonical congelato stabile 3/3 (`6d73bc9cc235f27a8faf8a95c8bd3b39c22c0d20291c3db8afd8f78e80f67f8c`,
  63.072.139 B), pre-image + `MANIFEST.sha256` in
  `~/AEON_quarantine/state_6d73bc9c_recert_20261217_183131/`; manifest
  `11de6092…` invariato. Aggiornati `.audit_p0_hashes.json`
  (`_p0_state`, `backend/state.json`, `_p0_state_superseded_2026-12-17_f09_recert`,
  `_recert_2026-12-17_f09_recert`), `CERTIFIED_STATE` in
  `test_m8_artifact_isolation.py`, i 4 `PINNED_CANONICAL_SHA256` e le
  aspettative di contenuto ri-misurate sul nuovo blob (evidence census, rc8
  linkage/duplicates/producer/source verification); ri-freezato anche
  `FROZEN_RUN_DIGEST` RC-10 (`a5e558aa…` → `b25e42bf…`, sei seed concordi).
  `canonical_status.py verify` exit 0, pin stale 0; live_canonical suite
  116 passed + rc10 11 passed; batch mirato 287 passed, 13 skipped; ruff clean.
  Resta noto F-08 (battery rc8_f B6, pre-esistente) documentato.
