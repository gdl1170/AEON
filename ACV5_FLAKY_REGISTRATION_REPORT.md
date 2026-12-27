# ACV5 FLAKY REGISTRATION — REPORT

**Epic:** `register-acv5-flaky`
**Data:** 2026-10-03
**Baseline:** `HEAD = 7fc24ae431c9d80cdfc0755b5fb65033fd51ab48`
**File modificati:** `backend/tests/quality_matrix.json` (1 chiave top-level aggiunta)
**File nuovo:** `backend/tests/test_acv5_flaky_governance.py` (prova RED/GREEN)
**Stato:** **non committato** — staging 0, commit richiede GO separato

---

## 1. Punto di partenza: il gap reale non era quello dichiarato

Il task partiva da "`test_i_acv_5` è flaky ma non è dichiarato nella matrix".
L'inventario ha smentito la premessa:

```
test_i_acv_5 → occurrences in failures[]                 : 0
              → occurrences in sequence_dependent_green_
                isolation.nodes                          : 1
                'tests/test_autonomous_continuity_verification.py
                 ::test_i_acv_5_learning_changes_only_with_evidence'
```

Il nodo **era già registrato**, nella zona che il file stesso definisce come
*"38 voci precedentemente registrate come FAILURE sono VERDI in isolamento"*.

Il gap è più sottile e più grave di una voce mancante: **la caratterizzazione
registrata è falsificata dalla misura**. Quel namespace lo dichiara *verde in
isolazione*; il nodo in isolamento è **2 pass / 3 fail**. La governance non era
semplicemente incompleta: era **assertiva su un'affermazione non vera**.

Una seconda smentita, questa volta su una misura mia. Nell'epic precedente avevo
scritto che il test "in isolamento fallisce in modo deterministico". La rimisura
qui lo smentisce: è flaky **anche** in isolamento. È la terza volta in questo
progetto che un'affermazione di misura non riportata con conteggio si rivela
sbagliata al primo conteggio; la regola applicata è rimasta quella: *un
"passa/fallisce in isolamento" senza il conteggio è sospetto per default*.

---

## 2. Evidenza di flakiness

Comando invariato: `pytest <nodeid> -p no:randomly -p no:cacheprovider`.

| misura | esito |
|---|---|
| isolato × 5 (prima della modifica matrix) | **3 pass / 2 fail** |
| modulo intero × 5 (prima) | **2 pass / 3 fail** |
| isolato × 5 (dopo la modifica matrix) | **2 pass / 3 fail** |
| modulo intero × 5 (dopo) | **2 pass / 3 fail** |
| `PYTHONHASHSEED=0` × 6 | **6 fail / 6** |
| `PYTHONHASHSEED` ∈ {1, 42, 7, 123, 987654} | **5 pass / 5** |
| gamba A/B baseline (HEAD) | 2 pass / 3 fail |
| gamba A/B current | 3 pass / 2 fail |

Classificazione: **flaky**, non stable failure, non environmental, non
current-only, non ordine-dipendente. Le due gambe A/B hanno tasso di fallimento
non distinguibile (3/5 vs 2/5): **nessuna gamba è deterministica**.

Prima e dopo la modifica matrix il comportamento è identico ⇒ la modifica è
**inerte** rispetto al test, come doveva essere.

---

## 3. RCA (minima, non corretta)

**Errore osservato**

```
tests/test_autonomous_continuity_verification.py:393
AssertionError: assert 0.7488 <= 0.5
```

**Meccanismo.** `behavioral_adaptation._preference`:

```python
quality_mean = quality_sum / uses
penalty      = 0.35 * min(1.0, failures / max(1, uses))
return _clamp(quality_mean - penalty)
```

Il test asserisce `preference <= 0.5`. `preference` è un aggregato sulla
distribuzione degli **outcome reali** attribuiti a `DOMAIN_COMPOSITION`
(`behavioral_adaptation.py:91-93`, `domain_knowledge → DOMAIN_COMPOSITION`).
Nei run osservati l'esperimento produce un mix di `domain_knowledge`,
`validated`, `self_knowledge`, `hypothesis`: in proporzioni diverse da run a
run. Quindi l'aggregato **oscilla attorno alla soglia** invece di stare da una
parte sola.

**Due sorgenti indipendenti di non determinismo**

1. **ordine di hash** — `PYTHONHASHSEED=0` fallisce 6/6, gli altri seed 5/5
   passano. L'ordine di iterazione influenza il percorso di retrieval, e quindi
   quali outcome si realizzano.
2. **jitter a seed fisso** — a `PYTHONHASHSEED=0` `preference` assume
   `0.7514, 0.7519, 0.7524, 0.7528, 0.7514…`: seed identico, valori diversi.
   Seconda sorgente, non di hash.

**Cause escluse (con misura, non per assunzione)**

| causa candidata | esito | evidenza |
|---|---|---|
| guard P1 | **non coinvolto** | l'asserzione riguarda `behavioral_adaptation.preference`; nessun marker di lane, nessun guard nel percorso |
| server live `:8000` | **non coinvolto** | l'esperimento gira su `TestClient` in-process; nessun contatto con lo stack |
| ordine dei test / `_sm` | **non è la causa primaria** | fallisce anche in isolamento (3/5) |
| retry che maschera | **impossibile** | `addopts` assente, nessun `pytest-rerunfailures`/`flaky` installato |

**La causa resta `OPEN`.** Non corretta in questa epic: il compito è
classification/provenance, non bug fixing.

---

## 4. Contratto della quality matrix

Il file ha **17 chiavi top-level** e un solo ledger di failure. Semantica misurata:

- `cat` ∈ {`ENVIRONMENTAL`, `OPEN`} — e sono **lane marker**, non stati di salute
  (`conftest._marker_name:61` mappa `ENVIRONMENTAL → environmental`, tutto il
  resto `→ integration`).
- **Non esiste** alcun valore `FLAKY`/`QUARANTINED`/`INTERMITTENT`, né un campo
  `status`, né un flag `flaky`/`quarantined` nelle entry.
- `summary` è **calcolato da `failures[]`**, mai scritto a mano (`summary_note`),
  e `total == len(failures)` era `50 == 50` coerente.
- I finding di governance sono **namespace top-level nominati**, non categorie:
  `registry_path_map_stale`, `p1_isolation_guard_attribution`,
  `capability_trace_global_test_isolation`, …

**Le due case esistenti sono entrambe inaccettabili**, e non per preferenza:

| candidate home | perché non |
|---|---|
| `failures[]` con `cat: OPEN` | `OPEN` non significa "flaky senza causa nota"; inoltre **cambierebbe la lane** (il nodo uscirebbe da Lane A verso `integration`) e i conteggi `50→51`, `OPEN 37→38` |
| riscrivere `sequence_dependent_green_in_isolation.finding` | il testo descrive **tutti i 38 nodi**; modificarlo cambia la rappresentazione dei 37 altri |
| `known_open_clusters` | è scoped per cluster, non per nodo: dichiarerebbe un cluster inesistente |

**Scelta: namespace top-level `acv5_flaky_registration`**, seguendo il precedente
`registry_path_map_stale`. **Nuova tassonomia: `false`** — nessun nuovo valore di
`cat`, nessun nuovo lane marker, nessuna modifica al contratto di selezione.

---

## 5. Entry prima

```json
// nessuna entry in failures[]
// unica menzione, in sequence_dependent_green_in_isolation.nodes[?]:
"tests/test_autonomous_continuity_verification.py::test_i_acv_5_learning_changes_only_with_evidence"
```

con la dichiarazione, **falsificata**:

> "38 voci precedentemente registrate come FAILURE sono VERDI in isolamento."

`summary` = `{ENVIRONMENTAL: 13, OPEN: 37}`, `total` = 50.

## 6. Entry dopo

Chiave top-level `acv5_flaky_registration` con: `node`, `status: OPEN`,
`classification: FLAKY_INTRINSIC`, `cause_fixed: false`, `error`, `mechanism`,
`measurement` (5 misure), `excluded_causes` (4 negative findings),
`prior_registration_falsified` (dove/claim/misurata/azione/count),
`contract_decision` (scelta, precedente, 3 case rifiutate, `new_taxonomy_introduced`,
`consumer_impact`, `lane_impact`, `no_threshold_lowered`), `detail`.

`summary` = `{ENVIRONMENTAL: 13, OPEN: 37}`, `total` = 50 — **invariati**.

---

## 7. Consumer

Un solo consumer di produzione: `conftest._registry` (`backend/conftest.py:38`),
che legge **esclusivamente** `failures[]` e usa i campi `node` e `cat`.
Anche `tests/test_lane_a_fail_closed.py` legge solo `failures[]`.

Prova diretta che il namespace è inerte:

```
registry HEAD : 50 voci          registry current: 50 voci
registry identico: True          chiavi diverse: nessuna
marker  HEAD: {environmental: 13, integration: 37}
marker  ora : {environmental: 13, integration: 37}
acv_5 in registry: False (prima e dopo) -> resta senza marker -> resta in Lane A
```

Il lane behaviour **non** è modificato: nessuna membership `integration` /
`environmental` cambia, Lane A/B/C/D invariata. Non è stata introdotta una
seconda decisione contrattuale.

---

## 8. RED

`tests/test_acv5_flaky_governance.py` — 19 test: 6 gate sul contenuto della
registrazione, 5 invarianti che devono valere **prima e dopo**, 8 di forma.

```
7 failed, 11 passed      (stato precedente, matrix non modificata)
```

I 7 falliti sono i gate che dimostrano il gap di governance (nessuna
registrazione; e di conseguenza i gate su evidenza/causes/claim falsificata).
Gli 11 verdi sono gli invarianti: non sono tautologici, perché continuano a
valere dopo la modifica e vincolano la scelta (es. "acv_5 non entra in
`failures[]`").

**Il RED dimostra il gap di governance, non il bug del test**: il test
`test_i_acv_5` non è stato toccato, eseguito, né usato come evidenza del RED.

## 9. GREEN

```
19 passed
```

Verifiche sulla scrittura (programmatiche, non a occhio):

- JSON valido, indentazione 2 spazi, chiavi top-level `16 → 17`.
- **Tutte le 16 chiavi preesistenti deep-equal** (`new[k] == old[k]` per tutte).
- Prefisso del file **byte-identico**.
- `git diff --numstat` = **47 inserimenti, 0 rimozioni** → nessuna modifica
  collaterale, nessun riordino.
- L'artefatto di indentazione preesistente (un `]` a 8 spazi dentro
  `cosa_ho_appreso_semantics`, diverso dal round-trip di `json.dumps`) è stato
  **preservato**: il file non è stato riscritto con `json.dumps` perché il
  round-trip non è byte-identico (5 byte di differenza) e avrebbe alterato
  contenuto non pertinente.
- Entry unica: `failures[]` 0 occorrenze, `sequence_dependent_green_in_isolation.nodes`
  1 (preesistente, **non** duplicata in `failures[]`).

## 10. Determinismo

6 subprocess × 6 `PYTHONHASHSEED` (0/1/42/7/123/987654) su
`{nuovo namespace, chiavi registry, marker derivati, summary, total, ordine
top-level}` → **un solo digest** `38b729fc7c752135473112dbe2c5e476`.

## 11. A/B

Worktree staccato su `7fc24ae4` (baseline), stesso set di moduli consumer
(senza il file nuovo, che in baseline non esiste):

| gamba | esito |
|---|---|
| baseline (HEAD) | **439 passed**, 1 failed |
| current | **439 passed**, 1 failed, 1 error |

- `passed` **identico**: nessuna regressione.
- L'unico `FAILED` è lo stesso in entrambe: `test_no_silent_except`, offender
  `backend/core/graph_ingestion.py`, **fuori diff** (il gate scandisce solo
  `core/`; `conftest.py` e `quality_matrix.json` non sono nemmeno esaminati).
- L'unico Δ è 1 `ERROR` = teardown del guard P1 di sessione:
  `[EXTERNAL_WRITER] MODIFIED backend/data/acos_state.json — … this is not an
  attribution to the suite`. Rumore ambientale noto.

**`current-only production regression = 0`.**

## 12. Conteggi

| | prima | dopo |
|---|---|---|
| `ENVIRONMENTAL` | 13 | **13** |
| `OPEN` | 37 | **37** |
| `total` | 50 | **50** |
| `len(failures[])` | 50 | **50** |
| `sequence_dependent_green_in_isolation.count` | 38 | **38** |
| chiavi top-level | 16 | **17** |

Nessun conteggio globale è cambiato, e **non per scelta**: `acv_5` è fuori da
`failures[]` prima e dopo, quindi non contribuisce a `total`/`summary`. Il
contratto è rispettato per costruzione, non per convenzione.

Dimostrazione del punto di FASE 5: non esiste una transizione `OPEN → FLAKY`,
perché `acv_5` non è un elemento di `failures[]`. `status: OPEN` nella nuova
registrazione è lo stato **del problema tecnico**, non una categoria del ledger.

---

## 13. Residuale — la causa resta OPEN

- **`test_i_acv_5` resta flaky.** Registrare non è risolvere. Nessuna soglia è
  stata abbassata, nessun test modificato, nessun lane marker spostato.
- **Correzione tecnica = epic separata.** Il caso interessante è il jitter a
  seed fisso: due sorgenti di non determinismo, non una.
- **La registrazione preesistente resta falsificata e dichiarata tale.**
  `acv_5` è ancora dentro `sequence_dependent_green_in_isolation.nodes`, la cui
  semantica non soddisfa. **Rimuoverlo è `DEFERRED`**: eliminare un nodo da una
  lista auditabile cambia la rappresentazione dei 37 altri nodi ed è una
  decisione contrattuale che eccede questa epic. Il gap è dichiarato nella
  registrazione, non silenziato.
- **Gli altri 37 nodi** di quel namespace non sono stati rimisurati: la
  caratterizzazione "verde in isolamento" è verificata solo per `acv_5`. Non
  generalizzo una misura a 37 nodi che non ho misurato.
- **`test_no_silent_except`** resta rosso per `core/graph_ingestion.py` (cluster
  OPEN pre-esistente).
- **`p1-isolation-guard-attribution`** resta OPEN: il guard non distingue lo
  scrittore periodico del server da un leak di test.

## 14. GATE1 / authority

```
state.json   b32c9a2ded1df85b934eef50   invariato
users.json   148e76bf79b63c8f0d6363bd   invariato
_p0_state    527ea30967fefc0b5094e9ee   invariato
path-map     527ea30967fefc0b5094e9ee   invariato
M8           527ea30967fefc0b5094e9ee   allineati
```

Nessuna nuova certificazione. `staged: 0`, `HEAD` invariato.

## 15. File toccati

| file | natura |
|---|---|
| `backend/tests/quality_matrix.json` | **1 chiave top-level aggiunta**, 47+/0− |
| `backend/tests/test_acv5_flaky_governance.py` | nuovo, prova di governance RED/GREEN |
| `ACV5_FLAKY_REGISTRATION_REPORT.md` | questo report |

Non toccati: `test_i_acv_5`, `backend/conftest.py`, `pyproject.toml`, `ci.yml`,
`AGENTS.md`, le altre 16 chiavi della matrix, `state.json`, `users.json`,
`.audit_p0_hashes.json`.