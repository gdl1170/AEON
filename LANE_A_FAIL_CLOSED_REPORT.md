# LANE A FAIL-CLOSED — REPORT

**Epic:** `lane-a-fail-closed`
**Data:** 2026-10-03
**Perimetro:** `backend/conftest.py` + `backend/tests/test_lane_a_fail_closed.py`
**Stato:** completo, **non committato** (commit richiede GO separato)

---

## 1. Difetto corretto

Lane A è `-m "not integration and not environmental"`: **non è una selezione
positiva**, seleziona *per assenza* del marker di classificazione. Se il
meccanismo di classificazione non è applicato, l'esclusione evapora e la run
riporta verde su una popolazione più ampia di quella dichiarata.

Misurato sul runtime reale, prima del fix:

| scenario | prima | dopo |
|---|---|---|
| Lane A, classificazione presente | 4666/4715, 49 deselected, **rc=0** | 4692/4741, 49 deselected, **rc=0** |
| Lane A, classificazione **assente** | 4719 raccolti, 0 deselected, **rc=0** | **rc=4**, messaggio esplicito |
| Lane A, classificazione **parziale** | **rc=0** (silenzioso) | **rc=4**, `7 of 49` |

Il caso parziale era il più insidioso: senza il guard un `add_marker` che
fallisce lascia la run verde.

---

## 2. Design

Tre condizioni tenute **volutamente distinte** (`_guard_lane_a`):

1. **niente raccolto** → nessun errore. pytest dice già "no tests ran"; non è
   evidenza di classificazione mancante e non viene usata come tale (E9).
2. **registry a 0 voci** → fallimento. Nulla è verificabile, quindi Lane A non
   può essere dichiarata verde.
3. **risolti ma senza marker** → fallimento. La classificazione è incompleta.

Un registry le cui voci semplicemente non intersecano la popolazione raccolta è
una **run di sottoinsieme legittima**, non un difetto (E8: la voce
`tests/conftest.py::_canonical_persistence_immutable` non è raccoglibile e non
provocha errore).

**Riconoscimento di Lane A**: `config.getoption("markexpr")` — l'opzione di
pytest, non `sys.argv` — normalizzata su spazi e confrontata *strutturalmente*
(entrambi i marker di lane negati, nessuna disgiunzione). Copre quindi quoting,
spaziature, ordine invertito e parentesizzazione senza dipendere da una stringa
singola.

**Il guard verifica, non dichiara**: legge i marker dagli item con
`get_closest_marker` dopo l'applicazione, invece di contare le proprie intenzioni.
Per questo un `add_marker` che fallisce è rilevato.

---

## 3. RED → GREEN

| fase | esito |
|---|---|
| RED (codice precedente) | **16 failed** |
| GREEN (implementazione) | **16 passed** |
| end-to-end (comando reale) | **6 passed** |
| clean checkout (worktree HEAD) | **22 passed** |

Nessuna asserzione indebolita. Le aspettative sono **derivate dal matrix**, mai
hardcoded: `49` non compare in nessun test.

---

## 4. Evidenze end-to-end (comando reale)

```
Lane A, classificazione presente   4692/4741 tests collected (49 deselected)   rc=0
Lane A, classificazione assente    ERROR: Lane A fail-closed guard: the
                                   classification produced 0 entries, so the
                                   collected population cannot be verified...
                                                                        rc=4
Lane A, classificazione parziale   ERROR: Lane A fail-closed guard:
                                   classification incomplete: 7 of 49
                                   classified items carry no lane marker...   rc=4
Lane B, classificazione assente    no tests collected (4741 deselected)       rc=5  (invariato)
Lane C, classificazione assente    rc=5  (invariato)
Lane D (-m stress)                 15/4741 collected                            rc=0  (invariato)
```

Lane B/C restano fall-closed *per selezione positiva* (rc=5): il guard non le
toca, perché lì l'assenza di marker non amplia nulla.

---

## 5. Determinismo

6 subprocess × 6 `PYTHONHASHSEED` (0/1/42/7/123/987654) × 3 modalità di fault
(presente / assente / parziale): **un solo set di output** — `49 deselected`,
rc=0; `rc=4` + messaggio `0 entries`; `rc=4` + `7 of 49`.

---

## 6. Governance

| gate | esito |
|---|---|
| `test_commit_gate.py`, `test_p1_isolation_guard_attribution.py`, fase516/517/518 | **417 passed** |
| R12 (`tests/answer`, 16 moduli) | **144 passed** |
| `test_no_silent_except` | 1 failed — offender `core/graph_ingestion.py`, **fuori diff**, cluster OPEN pre-esistente (il gate scandisce solo `core/`, quindi `conftest.py` non è nemmeno esaminato) |
| authority `_p0_state` ≡ M8 `CERTIFIED_STATE` ≡ path-map | **allineati** `527ea309…` |
| GATE1 `state.json` | `b32c9a2d…` invariato, mtime Sep 30 23:46:10 |
| GATE1 `users.json` | `148e76bf…` invariato |

---

## 7. A/B — 307 moduli, un processo pytest per modulo

| gamba | righe failure/error |
|---|---|
| baseline (HEAD `d8c1241b…`) | 58 |
| current (`cc39f72e…`) | 61 |

Il delta grezzo **non** è leggibile come regressione. Separato per classe:

- **28 differenze `ERROR`** (15 current-only + 13 baseline-only) → tutte teardown
  di sessione del **guard P1** su `backend/data/acos_state.json`, scritto dal
  server live `run.sh 87208 → uvicorn 87215`. Rumore ambientale intermittente,
  già documentato; il guard resta **fail-closed**, non silenziato.
- **1 differenza `FAILED`** → `test_i_acv_5_learning_changes_only_with_evidence`.

`test_i_acv_5` è stata quindi investigata, non archiviata:

- **in isolamento fallisce in ENTRAMBE le gambe** → failure deterministica pre-esistente;
- **modulo intero, 5 run per gamba**: current 3 pass / 2 fail, baseline 2 pass /
  3 fail → **flaky in entrambe**, tasso non distinguibile.

**`current-only` regressioni = 0.**

---

## 8. Clean checkout

Worktree detatched su HEAD `5f410fdb`, patch applicata:

- `backend/conftest.py` **è versionato in HEAD** (`git ls-files` ✓);
- Lane A con classificazione presente → `4688/4737 (49 deselected)` rc=0;
- classificazione assente → rc=4 esplicito;
- classificazione parziale → rc=4, `7 of 49`;
- Lane B invariata → rc=5;
- suite nuova completa → **22 passed**.

---

## 9. Interpretazione dichiarata (richiesta dal brief)

Il brief chiedeva che il clean checkout **"senza implementation"** fallisse
esplicitamente. Un guard che vive in `backend/conftest.py` **non può eseguire
se il file è fisicamente assente**: l'assenza del file non è osservabile da
sé stessa. La prova è quindi eseguita nella copia di misura con **l'hook
presente e la classificazione non applicabile** (registry irraggiungibile,
oppure `add_marker` bloccato su un sottoinsieme) — che è la forma in cui il
difetto si manifesta. Dichiarato, non aggirato.

---

## 10. Finding aperti (fuori perimetro, non risolti)

1. **`test_i_acv_5` è flaky e non dichiarato.** Flaky dimostrato in entrambe le
   gambe, ma **assente da `tests/quality_matrix.json`**. Il matrix è file
   escluso: la registrazione richiede una task separata.
2. **`test_no_silent_except`** resta rosso per `core/graph_ingestion.py`
   (cluster `silent-except-graph-ingestion`, OPEN).
3. **Attribuzione del guard P1**: non distingue lo scrittore periodico del
   server live da un leak di test (finding `p1-isolation-guard-attribution`).
4. **`core` lane**: dichiarata in `pyproject.toml` ma mai applicata →
   `-m core` → rc=5. Stale, invariato (fuori perimetro).
5. **CI**: nessun gate lane in `.github/workflows/ci.yml`. Fuori perimetro.

---

## 11. Perimetro finale

Tracciati modificati: **`backend/conftest.py`** (1).
Nuovi: **`backend/tests/test_lane_a_fail_closed.py`** (1).
Invariati e verificati: `pyproject.toml`, `ci.yml`, `AGENTS.md`,
`quality_matrix.json`, `tests/conftest.py`, `core/commit_gate.py`,
`.audit_p0_hashes.json`, `state.json`, `users.json`.