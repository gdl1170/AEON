# RC-10 FASE 1.1 — BATCH 4 (producer: q022 normalizzazione + frame `pompa`/`morì`)

Goal: chiudere le cause produttore misurate in FASE B/C e portare la capacità a una
nuova misura ufficiale **senza toccare soglie, file protetti o benchmark congelato**.

## Baseline (frozen, FASE D `f5e5bd36…`, manifest `0e165bb2…`)

| metrica | valore |
|---|---|
| M1 overall / dev / hidden | 0.566474 / 0.610656 / 0.522727 |
| P overall | 0.889381 (201/226) |
| answer overall / dev / hidden | 0.886792 / 0.942857 / 0.777778 |
| abstain | 9/11 |
| archi / nodi | 226 / 335 |

## Pre-registrato GATE batch 4 (tutti da verificare, mai reinterpretati)

- G1: M1 overall ≥ 0.566474; dev ≥ 0.610656; hidden ≥ 0.522727 (nessun calo).
- G2: P overall ≥ 0.889381.
- G3: nessuna nuova regressione abstain (abstain ≥ 9/11; DEV abstain = invariata
  question-per-question).
- G4: contratto evidenza intatto (100% archi con marker KAE `validated:<id>` +
  classe `extracted`; 0 generated, 0 absent; un solo censimento).
- G5: R4 lato estrazione (hidden gain ≥ 0.5 × dev gain) — se M1 non cambia, non
  applicabile, dichiararlo invece di calibrarlo.
- G6: hold-rule DEV (precision nuove emissioni ≥ 0.75; precision globale non in calo)
  valutata PRIMA della run ufficiale; max 3 tentativi come da protocollo RC-10,
  primo tentativo misurato.
- G7: una sola valutazione hidden ufficiale (budget restante 3/4 → 2/4).
- G8: GATE1 — `state.json` `1105ec3d…` e `users.json` `2235e1e9…` byte-identici
  (hash e mtime) prima/dopo ogni run e probe; nessun file protetto toccato.

## Task 1 — RED: test contratto batch 4

File (nuovo): `backend/tests/test_rc10_batch4_producer.py`

- T1.1 `L'ossigeno` → soggetto `ossigeno` al momento dell'emissione; la frase di
  provenance conserva `L'ossigeno` verbatim (evidenza ≠ normalizzazione).
- T1.2 `Cos'è l'ossigeno?` → il nodo indicizzato è `ossigeno` (iniziale minuscola,
  senza articolo eliso) — verifica pattern-level, non KG-level.
- T1.3 frame `pompa`: `Il cuore pompa il sangue.` → relazione `cuore pumps sangue`
  (o predicato dichiarato equivalente); `pompano` plurale ammesso.
- T1.4 frame morte: `Galileo morì ad Arcetri nel 1642.` → `Galileo located_in
  Arcetri` (dal/nel/di forme ammesse); modificatore temporale rimosso da ambo le
  label.
- T1.5 negazioni/non-assertivi NON emettono nulla (row family guard): `non pompa`,
  `se morisse`, `è morto?`, discorso riportato.
- T1.6 guardia anti-regressione: le superfici batch L/2/3 (location 60, creation 64,
  meronymy 57, action 77) restano identiche — eseguire i moduli esistenti, non
  duplicare le asserzioni.

Sequenza: i test RED greenfield → implementazione minima → GREEN ×6
PYTHONHASHSEED (0/1/42/7/123/987654, digest 1).

## Task 2 — T4: normalizzazione articolo eliso (q022)

File: `backend/core/knowledge_extraction.py` (non protetto)
- Sistema di normalizzazione del soggetto: applicare il pattern del ramo
  `_ACTION_LEAD_FUSED` / strip di apposizione nella direzione SUBJECT-side:
  se il soggetto iniziale à `'` + lowercase (es. `l'`, prima di una vocale), rimuovere
  l'articolo per la **label del nodo**; prose/stamp ammissione invariati.
- Scope ristretto: non la forma analitica (`il`, `lo`, `la`) non è in perimetro
  (nessuna misura la legittima); non multipartite alias.
- Canary (abstractable, restore byte-identico): neutralizzare il normalizzatore →
  test T1.1/T1.2 RED.

Meccanismo di misura: la coppia esistente in KG (`ossigeno is_a elemento chimico`
sotto FASE C) deve rimanere raggiungibile da `q022` dopo la run ufficiale.
**Nessuna migrazione**: il benchmark boot da nodo isolate fresco.

## Task 3 — T5: frame `pompa` + `morì`

File: `backend/core/knowledge_extraction.py`
- T5.1 `_ACTION_VERB_FAMILIES` + una famiglia: forma `pompa/pompano/pompare` →
  nuovo predicato dichiarato `pumps` (aggiunto a `RELATION_TAXONOMY` in
  `core/enhanced_knowledge_graph.py`, 57 → 58). M3 → UNKNOWN sul benchmark (congelato),
  nessun impatto su M1/GATE.
- T5.2 `_FACT_FRAMES` (o la stessa tabella location): aggiungere un'morte con forma
  `morì/morto/mort(o|a) a/in/di nel <luogo>` → `located_in`; uso del pattern
  `locality_name` preesistente; guard XSS per non-assertivo applicato al
  preludio condiviso.
- I due frame **non** toccano `_FACT_FRAMES` preesistenti: due voci nuove View,
  `sentence_hits` mark `specific=True` (come batch L/2/3).
- Canary: mappatura rimossa (pompa) → T1.3 RED; mappatura rimossa (morì) → T1.4 RED;
  rimozione guard negazione → T1.5 RED.

## Task 4 — Hold rule DEV + run ufficiale

- Hold-rule DEV (esattamente FASE C/D): `dev_error_analysis.py` prima/dopo, stesso
  errore di analisi; target: G6. Come per FASE C, `--dev-only` anche qui.
- Se G6 fallisce: massimo altri 2 tentativi con set di fix chiuso, o STOP e record
  stabilize in ledger senza run hidden.
- Run ufficiale: `run_node.py` (NODO isolate, fresh), una sola, run auto-repro:
  `run_detalle` auto-riproducibile; confrontare tutto il set G1-G5; conteggio errori
  della pipeline = 0, `canonical_untouched true`.

## Task 5 — Regressione + canary + registro

- A/B per modulo su tutta la superficie producer (batch L/2/3 + RC-7/RC-8 +
  classificatore + routing): paio di moduli eseguiti,#importante che l'unica
  discrepanza sia provata pre-esistente.
- Benedizione determinismo: digest identico su 6 seed per l'estrazione e per la run.
- `quality_matrix.json`: record batch4, resolved_fixes+, red/green registrati;
  report `AEON_RC10_FASE1_1_BATCH4_REPORT.md`; AGENTS.md sezione.
- Commit GOs: minima unità di deliverable (producer + test + bench runner se serve),
  poi governance alone. Mai push.
