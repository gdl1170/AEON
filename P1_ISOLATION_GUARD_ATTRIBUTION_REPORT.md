# P1 Isolation Guard Attribution — Livello 1

Epic: `p1-isolation-guard-attribution`
Perimetro: solo harness di test. Nessuna modifica di produzione.
Stato: **implementato e verificato — in attesa di GO per il commit.**

---

## 1. Difetto

`_canonical_persistence_immutable` (`backend/tests/conftest.py`) confrontava
snapshot hash di `backend/state.json` e `backend/data/*.json|.json.gz` prima e
dopo la sessione, e su differenza emetteva:

```
P1 isolation guard FAILED: canonical persistence was written during the suite
(touched=[...], created=[...]). A test wrote to backend/data/ or state.json;
fix test isolation.
```

Il messaggio **asseriva una causalità che il dato non supportava**. Una
differenza di hash dimostra *che* qualcosa è cambiato, non *chi* l'ha cambiato.

### RCA (misurata, non ipotizzata)

Il writer ambientale è il runtime live, non la suite:

- `core/cognitive_runtime.py:756-765` — `_evolution_cycle()` → `sleep(60)` →
  `_run_evolution_sync()` → `self._acos_ref.run_diagnostics()`
- `core/acos/acos.py:269-272` — `run_diagnostics()` → `save_state()`
- `save_state()` scrive `acos_state.json` via `state_artifact_path()` /
  `write_state_artifact()`, cioè **attraverso** il gate (≠ bypass)

Server live al momento della RCA: PID `87215`,
`AEON_PERSISTENCE_POLICY=read_only`, `maintenance_mode=False`, nessun
`AEON_DATA_DIR` né `ACOS_STATE_PATH` → risolve sui path canonici.

Campionamento **read-only**, a zero attività:

| t | sha256 (16) |
|---|---|
| t+0   | `b177c5796ef6` |
| t+60  | `0271bd47906e` |
| t+121 | `45c8476c179d` |

Cadenza: **60 s esatti**, cioè esattamente un tick di `_evolution_cycle`.

Conseguenza: qualsiasi suite più lunga di un tick falliva il gate **pur senza
aver scritto nulla**, e il messaggio accusava la suite. Questo è il residuo
ambientale noto `p1-isolation-guard-attribution`, distinto dal guard P1
isolation su `acos_state.json` (famiglia g39, writer periodico del server).

---

## 2. Cosa è cambiato

Solo `backend/tests/conftest.py` (+ un nuovo modulo di test). Il verdetto è
ora attribuito da **prove**, non inferito dalla differenza di hash.

| aspetto | prima | dopo |
|---|---|---|
| decisione | hash diverso ⇒ "un test ha scritto" | hash diverso ⇒ verdetto attribuito |
| cause | nessuna | `IN_PROCESS_TEST_WRITE` / `EXTERNAL_WRITER` |
| prove | nessuna | path, seq, modo, PID, tid, traceback |
| finestra | start/end della sessione | finestra di osservazione esplicita |
| PID writer | implicito ("un test") | `None` se non determinabile |
| fail-closed | sì | **sì, invariato** |
| watch list | 18 artifact + `state.json` | **invariata** |
| precondition | 9 redirect + `SAVE_PATH` | **invariata** |

### Meccanismo di osservazione

Il gate canonico espone già un trace esplicito
(`core/state_artifacts.set_tracing` / `write_trace`,
`core/state_artifacts.py:375-407`), ma **non è sufficiente** per due motivi
misurati:

1. registra `sidecar_id/name/cls/writer/operation/timestamp/mode/test_override`
   ma **non** il path risolto né il traceback;
2. scatta **solo** per le scritture che passano dal gate, quindi un leak con
   `open()`/`os.open()` grezzi ne risulta invisibile e verrebbe CLASSIFICATO
   come writer esterno.

La soluzione adottata osserva la scrittura **al filesystem** con
`sys.addaudithook` (un osservatore, non un monkeypatch) e usa il trace del gate
come corroborazione (`WriteEvent.gate_trace`). L'hook:

- è installato **una volta** (`install()` idempotente) e resta inerte;
- è attivo **solo** dentro una finestra aperta;
- filtra per **path esatto** sulla watch list, prima di ogni altra operazione.

Limite dichiarato: `sys.addaudithook` **non è rimovibile**. Il comportamento
è quindi ripristinabile solo per comportamento (flag + finestra), non
rimuovendo l'hook. Un audit hook copre inoltre il processo corrente: una
scrittura di un altro processo non è osservabile dall'interno, ed è esattamente
ciò che rende `EXTERNAL_WRITER` onesto invece che presuntivo.

`core/state_artifacts.py` **non è stato modificato**.

---

## 3. Contratto e distinzioni

La distinzione è **una sola domanda**: *esiste una scrittura in-process
registrata per questo path esatto dentro la finestra?*

- sì → `IN_PROCESS_TEST_WRITE`, con traceback actionable;
- no → `EXTERNAL_WRITER`, con `writer_pid=None` esplicito.

Non esiste un terzo stato "non so". Il PID di un writer esterno **non è
determinabile da un osservatore in-process** e resta `None`: inventarlo
sarebbe esattamente l'attribuzione falsa che questa modifica rimuove.

Regole secondarie, ciascuna coperta da un test:

- **finestra**: una scrittura di una finestra precedente non è prova per la
  successiva;
- **path esatto**: una scrittura su `acos_state.json` non viene addebitata a
  `knowledge_gaps.json`;
- **ordine**: più scritture sullo stesso path sono ordinate per `seq`;
- **creazione**: un artifact nuovo è riportato come `CREATED` e fallisce
  esattamente come una modifica.

### Invarianti preservate

- **fail-closed**: `enforce_persistence_guard` solleva per **qualsiasi**
  cambio, qualunque sia la causa. Un writer esterno non è un PASS.
- **decisione in funzione pura**: la decisione del guard è stata estratta in
  `enforce_persistence_guard()` perché il test precedente verificava solo il
  *messaggio*, e non poteva distinguere "il guard fallisce" da "il guard sa
  descrivere un fallimento" (canary C3 sotto: era vacuo).
- precondition, watch list, redirect, `RUNTIME_ARTIFACT`, policy di
  maintenance/launch: **invariate**.
- nessuna scrittura su KG, `state.json`, `users.json`, `_p0_state`, M8.

---

## 4. Difetti reali trovati **durante** l'implementazione

Non sono ipotesi: sono stati osservati e corretti in questa sessione.

### 4.1 `evidence` mai passata al finding

`attribute_persistence_changes` calcolava la causa corretta ma costruiva
`PersistenceFinding` **senza** `evidence=`. Risultato: causa giusta, prove
vuote. Letti da `test_in_process_write_is_attributed_with_traceback` e
`test_multiple_writes_...`.

### 4.2 Helper con semantica invertita — **il più grave**

`_write_event_outside_window_is_not_evidence()` restituiva gli eventi
**scartati**, e il fixture li passava come **prove**:

```
raw_events=1  ->  after filter=0  ->  verdetto EXTERNAL_WRITER
```

Il guard classificava come **esterno** il proprio write in-process. I test
unitari non lo vedevano perché passavano gli eventi a `attribute_persistence_
changes` **saltando il filtro**: la pipeline reale del fixture non era coperta.
Correzione: helper rinominato `_in_window_write_evidence()`, che **restituisce
gli eventi da usare**, così un chiamante non può più reintrodurre gli scartati.
Aggiunti `test_in_window_write_survives_the_fixture_pipeline` e il canary C5.

Questo difetto è stato trovato dalla probe che pilota il **teardown reale** del
fixture, non dai test: senza quella probe la modifica sarebbe stata dichiarata
verde mentre invertiva la semantica centrale dell'epic.

### 4.3 Import di `conftest` che lo ri-esegue

`from tests.conftest import ...` nel modulo di test **ri-eseguiva**
`conftest.py` sotto una seconda identità di modulo: con il dual-`PYTHONPATH` di
verifica pytest lo importa come `backend.tests.conftest`, quindi l'import
creava un secondo `_TMP` e ribindava `AEON_DATA_DIR`. Il precondition del
guard falliva allora su **tutti e 10** gli store.

Correzione: il test risolve il modulo **già caricato** da `sys.modules`
selezionando per `__file__`, senza re-esecuzione.

### 4.4 Gate di fail-closed vacuo (scoperto dai canary)

Canary C3 (indebolire il fail-closed per tollerare `EXTERNAL_WRITER`) →
**10 passed, nessun fallimento**. Il gate non era in grado di fallire.
Corretto come da §3.

---

## 5. Verifica misurata

### 5.1 RED → GREEN

| fase | esito |
|---|---|
| RED iniziale | `ImportError: cannot import name 'CAUSE_EXTERNAL_WRITER'` — la capacità non esiste |
| GREEN | **14 passed** |

### 5.2 Canary di re-iniezione — capacità di fallire provata

| canary | mutazione | esito |
|---|---|---|
| C1 | messaggio tornato ad accusare la suite | **2 failed** |
| C2 | attribuzione sempre `IN_PROCESS` | **4 failed** |
| C3 | fail-closed indebolito (era vacuo) | **2 failed** |
| C4 | artefatti creati tollerati | **1 failed** |
| C5 | prove scartate (difetto 4.2) | **2 failed** |

File **byte-identico** dopo ogni canaria (`diff` residuo 0).

### 5.3 Determinismo

6 `PYTHONHASHSEED` (0/1/42/7/123/987654) × 3 run = 18 run.
Digest della struttura del verdetto (cause, nomi, `created`, seq, presenza
traceback, label del messaggio): **1 solo valore**.

```
6d4c71d9b1b6eacd28afd117b20a53834de544ec6fff15f67962dfbfa668374f   ×18
```

Esclusi dal digest i path temporanei, i PID e i timestamp: sono variabili per
natura e non determinano il verdetto.

### 5.4 A/B deterministico sul **teardown reale** del fixture

Pilotando il fixture vero (non una ricostruzione) su una copia isolata della
watch list, con un writer **esterno** (processo separato):

| gamba | verdetto | messaggio |
|---|---|---|
| baseline `feeb9816` | **FAIL** | "…A test wrote to backend/data/… fix test isolation" ← **causalità falsa** |
| current | **FAIL** | `[EXTERNAL_WRITER] … pid not determined by an in-process observer` |

Stesso trigger, stesso esito del gate (FAIL), **causalità corretta**. Questo
prova che il fallimento **pre-esiste** e che la modifica non ha cambiato il
comportamento del gate, solo la sua onestà diagnostica.

Ramo in-process sul fixture reale: `[IN_PROCESS_TEST_WRITE] … recorded
in-process write(s): 1` con traceback → **IN_PROCESS_TEST_WRITE**, FAIL.

### 5.5 A/B per-modulo (metodo certificato: un processo pytest per modulo)

Baseline = worktree staccato a `feeb9816`, `PYTHONPATH` separati per gamba
(il tentativo con path assoluti comuni è contaminato e va evitato).

9 moduli di governance/authority:

```
baseline failures: 0    current failures: 0
current-only (regressioni): 0
baseline-only:              0
```

### 5.6 Suite di compatibilità

| suite | esito |
|---|---|
| governance / maintenance / isolation (7 moduli, incluso il guard) | **139 passed** |
| R12 `tests/answer` (16 moduli) | **144 passed** |
| authority `fase516` + `fase517` + `fase518` | **315 passed**, 1 error |

L'unico error dei tre moduli authority insieme è **il guard stesso** che
rileva `EXTERNAL_WRITER` su `backend/data/acos_state.json` al teardown — il
writer ambientale live di §1, che ricade nella finestra dei 60 s in ~1 run su 2.
Non è una regressione: è lo stesso fallimento che la baseline produce, come
dimostrato in §5.4. Time-dipendente per costruzione.

### 5.7 GATE1 e authority

| artefatto | sha256 | esito |
|---|---|---|
| `backend/state.json` | `b32c9a2ded1df85b934eef5079a2b0d5d25b916becdb6db1ad694fce2e49961e` | invariato |
| `backend/data/users.json` | `148e76bf79b63c8f0d6363bd8d9b1ee0a129182593042a5242a35fba400f66fd` | invariato |

Authority allineata: M8 `CERTIFIED_STATE` = `_p0_state` = path-map =
`527ea30967fefc0b5094e9ee40fdfde3ba063231e8eaee10fa6276fbca3cb02c`.

### 5.8 Perimetro

```
M  backend/tests/conftest.py                          (+337 / -8)
?? backend/tests/test_p1_isolation_guard_attribution.py   (nuovo)
M  P1_ISOLATION_GUARD_ATTRIBUTION_REPORT.md           (nuovo)
```

`git status --porcelain backend/core/` → **0 file modificati**. Nessun file di
produizione toccato. `py_compile` OK. Nessun residuo di debug nel diff.

---

## 6. Dichiarato, non nascosto

- **Il gate continua a fallire sul writer esterno.** Non è stato "risolto"
  rendendolo verde: è stato reso **onesto**. Il fallimento ambientale resta e
  resta da chiudere con `sidecar runtime role governance` (Livello 2, OPEN).
- **Il PID del writer esterno resta `None`.` EXTERNAL_WRITER` non è una prova
  di colpevolezza: è la dichiarazione che l'osservatore in-process non ha visto
  la scrittura. Un writer esterno su un path che la suite non tocca non è
  distinguibile da un leak di un altro processo senza uno strumento esterno.
- **Time-dipendenza**: il guard fallisce su run che includono il tick da 60 s.
  A/B e suite per-modolo non lo intercettano quasi mai (run brevi).
- **Copertura del teardown**: fino a §4.2 la pipeline reale del fixture non era
  coperta dai test. Ora lo è (`test_in_window_write_survives_the_fixture_pipeline`
  + canary C5), ma la lezione resta: un test che chiama un helper non sta
  verificando il codice che chiama quell'helper.
- **Livello 2 non toccato**: nessuna modifica a `core/launch_policy.py`,
  `core/maintenance.py`, `core/state_artifacts.py` né alla policy dei sidecar.
- **Test non tracciati in `backend/tests/`**: il nuovo modulo è `??`, quindi un
  commit non lo preserverebbe. È il gap noto e va deciso esplicitamente, insieme
  agli altri ~66.
- `tests/quality_matrix.json` **non è stato modificato**:
  `p1-isolation-guard-attribution` resta `OPEN` lì, perché chiuderlo è una
  decisione di governance separata.

---

## 7. Stato del finding

Il difetto di **attribuzione** è corretto: il guard non afferma più una
causalità che non può supportare, e la distinzione
`IN_PROCESS_TEST_WRITE` / `EXTERNAL_WRITER` è dimostrata da test, canari,
A/B e prova sul teardown reale.

Il **fallimento ambientale** che lo rendeva visibile non è risolto ed è
delegato al Livello 2.