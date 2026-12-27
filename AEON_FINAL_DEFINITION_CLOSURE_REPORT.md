# AEON — FINAL ARCHITECTURE DEFINITION CLOSURE

Report di chiusura dell'epic **"AEON — FINAL ARCHITECTURE DEFINITION CLOSURE"**.
Perimetro: rendere la definizione architetturale (Adaptive Evolutionary
Ontological Network — persistente, auto-organizzante, deterministico, non-LLM)
**dimostrabile in codice** con contratti versionati e verificati, non solo
dichiarata in prosa. Delimitato a G1, G2, G3, G4 e alla verifica G6.

- HEAD iniziale: `cc0a3b5334c8d6f411ef9a60f22f007df79936bf`
- Canonical `backend/state.json`: `b32c9a2ded1df85b934eef5079a2b0d5d25b916becdb6db1ad694fce2e49961e`
- `backend/data/users.json`: `2235e1e970f11f3a94f07944fc4ed6a1a3d4f2f016624df9d116649ddf9a7260`

---

## 1. Proprietà dimostrate (G1–G4)

### G1 — Asse `signal` come categoria strutturale, non giudizio cognitivo
Difetto: il report rendeva 245 sotto **"Segnali semantici"** — una lettura
cognitiva di un bucket **strutturale** del KG.

Fonte di verità (`core/knowledge_query_service.py::aggregate`, partizione
`:395-406`): un nodo è
- `consolidated` se `verified`;
- `acquired` se ha **evidenza di acquisizione** (`_node_has_provenance`: una tra
  `sources`, `access_count>0`, `evidence_ids`, source a livello di fact);
- `signal` altrimenti.

Lo **stamp di origine** (`GraphNode.source = "file:…"`) è metadato di
**ammissione al KG**, NON evidenza di acquisizione.

Fix (render-only, `core/cognitive/knowledge_summarizer.py`):
heading/bullet → **"Nodi KG senza evidenza di acquisizione: 245"**. La chiave
interna `signal` resta invariata per compatibilità ed è documentata come bucket
strutturale.

### G2 — Contratto di partizione, dimostrato con ID reali
`backend/tests/test_definition_axes_partition.py` (6 test) dimostra su nodi
con costruttore reale (`id/label/verified/source/sources/access_count/evidence_ids`):
- `S ∩ A = ∅`, `S ∩ C = ∅`, `A ∩ C = ∅` (disgiunzione);
- `S ∪ A ∪ C = K` (completezza);
- classificazione dal contratto (`verified → C`, `_node_has_provenance → A`,
  else → S);
- `r = |C| / (|A| + |C|) = 3 / (9 + 3) = 0.25` e denominatore nullo → `0.0`
  (mai una percentuale inventata);
- lo stamp di origine non è scambiato per evidenza di acquisizione;
- la label mostrata corrisponde alla popolazione contata.

Controllo canonical **separato**, `backend/tests/canonical_partition_check.py`
(standalone, **non** collezionato da pytest, così la suite ordinaria non dipende
da `state.json`), eseguito read-only:
```
{nodes_total: 257, signal: 245, acquired: 9, consolidated: 3,
 sum: 257, disjoint: true, complete: true, consolidation_level: 0.25, ok: true}
```

### G3 — Punteggio euristico, non coerenza semantica dimostrata
Difetto: il report nominava **"Coerenza interna"** un valore derivabile dalla
sola **lunghezza + confidenza** delle risposte (`core/error_evaluator.py`).

Fix (render-only, label): **"Punteggio euristico della risposta (basato su
lunghezza e confidenza; ultime 5 risposte valutate): X%"**. Formula e producer
invariati.

`backend/tests/test_definition_score_formula.py` (11 test): finestra `5`,
score di lunghezza lineare e capped @40 parole, termine di confidenza lineare,
clip a `0.95`, fallback `0.15 + confidence*0.06`, input vuoto → `0.1`,
report `1 − mean(ultime 5)`, finestra `<5`, nessuna storia → `None` (mai `0`),
estremi `0.0/1.0`, determinismo.

### G4 — Deduzione reale + rete ontologica tipizzata, in sequenza evolutiva
Due prove complementari, con componenti **reali** (nessun monkeypatch che forzi
l'esito):

1. `backend/tests/test_definition_deduction_proof.py` (7 test) — primitiva
   **MEMORY_DEDUCTION** via `ReasoningModule.deduce` /
   `EvolutionaryMemory` / `CognitiveRouter._reasoning_conclusion_text`:
   positivo con evidenza, match solo dell'item rilevante, **negativo** (non
   inventa nulla), soglia `confidence ≤ 0.5` rispettata, item irrilevante
   scartato, ripetizione deterministica, sopravvivenza della struttura con un
   modulo fresco sulla stessa memoria.

2. `backend/tests/test_definition_proof.py` esteso (12 passed / 1 skipped) —
   capture **G4** (edge tipizzati con estremi validi, census dei tipi di nodo,
   nessun nodo duplicato, nodi non tipizzati) e **G4_longitudinal** (ledger
   `initial → new_experience → repetition → variation → restart`), più 3 gate:
   - `test_G4_ontology_uses_typed_concepts_and_relations`;
   - `test_G4_variation_does_not_duplicate_concepts`;
   - `test_G4_longitudinal_sequence_is_ordered_and_attributed`
     (attribuzione reale dal payload `/process`: `source_id`, `validated ≥ 1`,
     `knowledge_delta ≥ 1`; la ripetizione produce `knowledge_delta == 0`).

**Scope onesto**: la **primitiva** di deduzione è provata; la sua
**raggiungibilità** dalla pipeline pubblica `/ask` resta **OPEN**
(`rc-c-attribution-residue`). Non è dichiarata chiusa senza prova.

---

## 2. Metriche euristiche (dichiarate, non promosse)

- **245** = nodi KG **senza evidenza di acquisizione** (categoria strutturale),
  non necessariamente "segnale semantico".
- **25%** = `|C| / (|A| + |C|)` valido **perché** i tre bucket sono disgiunti e
  completi **by-construction** (`if/elif/else` sulla partizione).
- **66%** = punteggio **euristico** (lunghezza + confidenza, ultime 5 risposte),
  **non** una coerenza semantica validata.

---

## 3. Verifica a stack fermo (G6)

Procedura documentata: individuato l'unico owner di `:8000`
(`run.sh 40360 → uvicorn main:app 40366`), `SIGTERM` a `run.sh` (trap cleanup),
morte **REALE** verificata (`pgrep` 0, porte `8000`/`3000` libere, nessun
respawn).

| gate | esito |
|---|---|
| suite definizione + COSA (stack fermo) | **121 passed, 1 skipped, 0 error** |
| `test_commit_gate` + `test_lane_a_fail_closed` + `test_fase518_release_candidate` | **195 passed, 0 failed** |
| `test_m8_artifact_isolation` + `test_audit_registry_contract` + `test_s10_invariants_ci` | **36 passed** |
| residui RC-C (8 moduli, `-p no:randomly`) | **6 failed / 85 passed** (= baseline documentata) |
| determinismo esteso (6 subprocess × 6 seed) | digest unico `9c60e6067a061c99` |

**L'errore P1 ambientale** (guard `_canonical_persistence_immutable` su
`backend/data/acos_state.json` scritto dal server live) **non si presenta a
stack fermo**: era la firma del writer periodico del server, non un leak dei
test.

---

## 4. Invarianti (GATE1)

`backend/state.json` e `backend/data/users.json` **byte-identici**
(`b32c9a2d…` / `2235e1e9…`) prima e dopo ogni run. Nessuna scrittura sul
canonical, nessuna ri-certificazione, nessuna modifica a M8/`_p0_state`/
baseline protette.

---

## 5. Limiti ancora aperti

- `rc-c-attribution-residue` (**OPEN**): nessun outcome reale raggiunge
  `MEMORY_DEDUCTION` sul percorso di dominio; da chiudere producendo outcome MD
  genuini via `/ask` pubblico, **non** a livello di test. Nodi:
  `psc_2`, `psc_4`, `psc_7`, `pscr_2` (ENVIRONMENTAL), `pscr_8`, `asc_2`.
- `p1-isolation-guard-attribution` (**OPEN**): il guard P1 non distingue il
  writer periodico ACOS del server da un leak di test. A stack fermo non
  scatta.

Nessuno di questi è stato indebolito, riclassificato per farlo passare, o
dichiarato chiuso.

---

## 6. Verdetto

G1 ∧ G2 ∧ G3 ∧ G4 ∧ G6 soddisfatti; canonical/users invariati; nessuna nuova
failure rispetto alla baseline; i nuovi contratti sono versionati come test
dedicati. Le proprietà sono **dimostrate in codice** (G1–G4) e **verificate a
stack fermo** (G6). I residui di attribuzione restano **OPEN** e dichiarati.

Se il commit isolato viene autorizzato, il criterio di chiusura è soddisfatto.
