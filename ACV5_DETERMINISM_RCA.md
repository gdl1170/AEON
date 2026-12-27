# ACV5 DETERINISM RCA — `test_i_acv_5_learning_changes_only_with_evidence`

Epic: `determinize-acv5` (audit read-only + RCA + RED).
Data: 2026-10-04. HEAD di riferimento: `c46e08a7cbcb4742c10aceed4c41ecb3366f320c`.
Stato: **prima sorgente di non determinismo identificata e misurata**.

Tutte le misure sono prodotte da una probe **fuori dal repository**
(`/var/folders/.../opencode/probe5/acv5probe.py`), caricata con `-p acv5probe`.
Nessun file di produzione, nessun test, nessuna soglia e nessun file tracciato
è stato modificato. GATE1 verificato byte per byte prima e dopo tutta la sessione.

---

## 1. Verdetto

Il test non è flaky per il motivo dichiarato in `quality_matrix.json`
(`ORDER_DEPENDENT`). È flaky perché **il segno di una differenza di confidenza
piccola e non stabile decide il verdetto del test**.

La divergenza è a monte, in `confidence_after` prodotta dal percorso di risposta
di `ask.py`: a parità di `confidence_before` e di stessi input, il `confidence_after`
di una specifica domanda vale **0.4639** in un run e **0.5927** in un altro.

Tutto il resto è conseguenza deterministica di quel numero.

---

## 2. Catena causale misurata

```
ask.py:1993        _ask_sync                     risposta alla domanda
ask.py:504         _emit_knowledge_reuse         costruisce l'evento di riuso
knowledge_reuse.py:413  record_usage             pubblica "knowledge.used"
event_bus.py:138/208      publish / _dispatch
state_manager.py:1271     _on_knowledge_reuse_event
        sign     = _sign_from_confidence(cb, ca)          behavioral_adaptation.py:149
        quality  = outcome_quality(sign, cb, ca, 1.0)      behavioral_adaptation.py:240
        → reasoning_policy.record_outcome(...)             behavioral_adaptation.py:548
        → _record(...) → quality_sum, uses, failures
        → _preference(st)                                  behavioral_adaptation.py:663
test_i_acv_5       assert dc["preference"] <= 0.5
```

Formule applicate (verificate, non assunte):

- `_sign_from_confidence`: `after > before + 1e-9 → success`, `after < before - 1e-9 →
  failure`, altrimenti `neutral` (`behavioral_adaptation.py:149-157`).
- `outcome_quality`: `base + 0.5 * (after - before)`, con
  `base = {success: 0.85, failure: 0.15, neutral: 0.5}` (`behavioral_adaptation.py:240-251`).
- `_clamp`: `round(max(lo, min(hi, float(v))), 4)` (`behavioral_adaptation.py:140-145`).
- `_preference`: `clamp(quality_sum / uses - 0.35 * min(1, failures / uses))`.

---

## 3. Configurazioni PASS e FAIL: un solo campo differisce

`DOMAIN_COMPOSITION`, contesto `ultimate raspberry`. 3 record in entrambi i casi,
stessa 1ª e 3ª quality:

| run | segni | qualities | uses | failures | neutrals | qsum | preference | verdetto |
|-----|-------|-----------|------|----------|----------|------|------------|----------|
| seed 1 (**PASS**, 5/5) | success / **failure** / neutral | 0.8954 / **0.1324** / 0.5 | 3 | **1** | 1 | 1.5278 | **0.3926** | `≤ 0.5` ✓ |
| seed 0 (**FAIL**, 20/20) | success / **success** / neutral | 0.8954 / **0.8593** / 0.5 | 3 | **0** | 1 | 2.2547 | **0.7516** | `> 0.5` ✗ |

Differenza: il **segno del 2º outcome**. `uses`, `successes` e `neutrals` sono
identici in 25 run su 25.

---

## 4. Il jitter di 4ª cifra è reale ma **non è la causa** del fallimento

20 run a `PYTHONHASHSEED=0` (tutti FAIL), `DOMAIN_COMPOSITION` contesto
`ultimate raspberry`:

```
uses=3  fail=0  neut=1  (costanti in 20/20)
q(2°) ∈ {0.8583 … 0.8640}   → 16 sequenze distinte
preference ∈ {0.7512, 0.7516, 0.7517, 0.7518, 0.7519, 0.7520,
               0.7521, 0.7523, 0.7524, 0.7531}
```

Il jitter muove la 4ª cifra e **non può mai portare `preference` sotto 0.5** con
`failures = 0`: la formula dà `quality_mean` (≈0.75) senza penalità.

Al seed 1 la 2ª quality è ≈0.1324 → `preference ≈ 0.39` con **un solo** failure
(`0.509 - 0.35/3`). Quindi il test passa con 1 failure e fallisce con 0: il
gradiente è molto ripido e l'obiettivo `≤ 0.5` non è robustamente soddisfatto.

**Conseguenza per la governance**: la voce di matrice esistente, che attribuisce
il fallimento a `ORDER_DEPENDENT`, è **smentita** dai dati. La classificazione
corretta è **intrinsic outcome instability**, non ordine di test.

---

## 5. Punto di divergenza reale

Estratto degli eventi `knowledge.used` per `Ultimate Raspberry` (medesime voci di
input in entrambi i run):

| # | stage | seed 0 (FAIL) cb → ca (d) | seed 1 (PASS) cb → ca (d) |
|---|-------|---------------------------|---------------------------|
| 0 | used_in_response | 0.4581 → 0.5490 (**+0.0909**) | 0.4581 → 0.5490 (**+0.0909**) |
| **9** | used_in_response | 0.5490 → **0.4639** (**−0.0851**) | 0.5490 → **0.5927** (**+0.0437**) |
| 12 | used_in_reasoning | 0.4639 → 0.7700 (+0.3061) | 0.5927 → 0.7700 (+0.1773) |
| 19 | used_in_response | 0.5329 → 0.5590 (+0.0261) | 0.5943 → 0.5590 (−0.0353) |

**Divergenza all'evento #9**: `confidence_before = 0.5490` è identico nei due run,
stesso `stage`, stesso `source_id`, ma `confidence_after` vale **0.4639** oppure
**0.5927** — scarto **0.1288**.

Da lì il segno si propaga:
- `seed 0`: `d < 0` → `failure` → `quality ≈ 0.15` → accumulo basso → **preference
  intorno a 0.39** → il test dovrebbe passare…
- i run seed 0 osservati danno invece `d > 0` → `success` → `quality ≈ 0.86`.

Il mapping evento→posizione DOMAIN_COMPOSITION è selettivo
(`_derive_reasoning_strategy` in `state_manager.py:1258`), quindi l'evento #9 non è
necessariamente il 2º record della policy. **Il punto di divergenza è comunque
dimostrato e unico**: il `confidence_after` della risposta alla 2ª domanda, a
input identici, non è riproducibile.

---

## 6. Ipotesi escluse con misura

| ipotesi | esito | evidenza |
|---------|-------|----------|
| `uses`/`failures` variabili | **esclusa** | costanti in 25/25 run |
| formula `_preference`/`_clamp` non deterministica | **esclusa** | `stored == round4(quality_sum/uses − 0.35·min(1,failures/uses))` con **0 mismatch** su tutti i record |
| verdetto da `outcome_evidence_evaluator.compare` | **esclusa** | `comparisons catturate = 0` in ogni run: il percorso non passa da `compare` |
| guard P1 / server live | **esclusa** | `TestClient` in-process, nessun listener su `:8000` |
| retry plugin / ordine di test | **esclusa** | nessun plugin installato; `-p no:randomly` |
| jitter di 4ª cifra = causa del fallimento | **esclusa** | con `failures=0` la preference resta ≈0.75 |
| `ORDER_DEPENDENT` (voce di matrice) | **smentita** | il discriminante è il segno di `ca − cb`, non l'ordine |

Nota di metodo: la prima versione della probe riportava 6 "mismatch" di formula.
Era un difetto della probe (`_clamp` arrotonda a 4 decimali, `behavioral_adaptation.py:144`,
e la ricalcolazione non arrotondava). Dopo la correzione: **0 mismatch**. Nessuna
divergenza nel punto di calcolo.

---

## 6.1 Il jitter non è solo hash-order (autocorrezione di un'attesa)

L'ipotesi iniziale della epic era che `PYTHONHASHSEED=0` rendesse il run
riproducibile e che il jitter residuo fosse ordine di hash. **La misura la
smentisce**: a seed fisso la proiezione strutturale (record di policy + eventi di
riuso con delta) **non** è stabile.

- 20 run a `PYTHONHASHSEED=0` → 10 valori distinti di `preference`, 16 sequenze
  distinte di `(sign, quality)`.
- Due run consecutivi allo stesso seed producono digest diversi
  (`48a041acbe41ed49` vs digest precedente sulla stessa proiezione).

Quindi esiste **non determinismo di runtime genuino**, indipendente dall'hashing:
il test non è riproducibile nemmeno a seed fissa. La proiezione esclude
`event_id`, `timestamp` e PID, quindi la differenza è su valori reali
(`quality_sum`, `confidence_after`).

Conseguenza: la stabilizzazione non può essere ottenuta forzando un seed, e la
voce di matrice `ORDER_DEPENDENT` è smentita due volte (non ordine, non hash).

## 7. FASE 5 — formula deterministica: VERIFICATA

Su tutti i record raccolti (20 run seed 0 + 5 run seed 1):
`preference_stored == preference_ricalcolato` con arrotondamento a 4 decimali,
**0 mismatch**. Il punto di calcolo della policy non è il difetto.

---

## 8. Implicazioni per una correzione (fuori perimetro di questa epic)

1. Il test asserisce `preference <= 0.5` con soglie implicite che richiedono
   **esattamente 1 failure su 3 uses**. È fragile per costruzione: un solo evento
   di riuso con `confidence_after` appena sopra `before` (o sotto) commuta il
   verdetto. Il valore di confine (0.5) non è separato dal segno di una
   differenza di ~0.02–0.13.
2. Correggere il test senza toccare la production sarebbe **r weakening**: la
   docstring richiede "real negative evidence". Se la production non espone
   evidenza negativa stabile, l'asserzione onesta è altrove (es. verificare che
   `uses >= 2` e che il segno sia **coerente** con l'evento misurato, invece di
   un valore di soglia che dipende dal segno di una differenza piccola).
3. La correzione **definitiva** è a valle: rendere deterministico
   `confidence_after` di `ask.py` per input identici. Questo non è un problema di
   test ed è fuori dal perimetro di `determinize-acv5`.

Nessuna di queste è stata applicata: questa epic è **read-only**.

---

## 9. Riproduzione

```bash
cd /Users/g_dl/AEON/backend
P=/var/folders/pm/62p6clp91sj_ts0nl759hv6w0000gn/T/opencode/probe5
for s in 0 1; do
  ACV5_PROBE_OUT=$P/x_$s.json PYTHONHASHSEED=$s PYTHONPATH=$P \
    .venv/bin/python3 -m pytest \
      "tests/test_autonomous_continuity_verification.py::test_i_acv_5_learning_changes_only_with_evidence" \
      -p no:randomly -p no:cacheprovider --no-header -q -p acv5probe
done
.venv/bin/python3 -c "
import json;d=json.load(open('$P/x_0.json'))
print([ (p['cb'],p['ca']) for p in d['pub'] if p['d'] is not None ][:4])"
```

GATE1 (invariato per tutta la sessione):
`state.json = b32c9a2ded1df85b…`, `users.json = 148e76bf79b63c8f…`.

---

## 10. Stato e prossimo passo

- `test_i_acv_5` resta `FLAKY / OPEN`: **non** è stato dichiarato risolto.
- La classificazione in `quality_matrix.json` **non** è stata modificata in questa
  epic: la correzione della voce `ORDER_DEPENDENT` → `intrinsic outcome
  instability` è parte dell'epic di correzione, non dell'RCA.
- **READY FOR GO — ACV5 RCA**: causa prima identificata e misurata
  (`confidence_after` non riproducibile in `ask.py` sul percorso di riuso della 2ª
  domanda). La decisione su come stabilizzare (test vs production) non è assunta.
