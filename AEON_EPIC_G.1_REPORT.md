# AEON — EPIC G.1 — FINAL EVIDENCE REPORT & CONTROLLED CLOSURE

HEAD: `fd113a89`. Data: 2026-10-16.
Perimetro: chiusura controllata di EPIC G.1. Nessun commit, nessuno staging,
nessuna modifica a `quality_matrix.json` / `AGENTS.md` / baseline protette.

---

## 1. OBBIETTIVO E MODIFICA IMPLEMENTATA

Tre cambi misurabili, tutti nel perimetro dell'experimental mode (default OFF)
e dell'engine di apprendimento (punto reale di promozione), mai nel percorso
certificato `/ask`:

- **G3 (disallineamento relazione)**: il caso "Ultimate Raspberry è basato su
  Linux?" falliva perché il grafo conserva la relazione come `is_a` (arco
  consolidato `Ultimate Raspberry --is_a--> basato su Linux`, evidenza: "Il
  sistema operativo di Ultimate Raspberry è basato su Linux."). La modalità
  evidence-grounded ora **deriva**, in sola lettura, la relazione reale
  (`based_on`) dalla frase di evidenza usando `RELATION_ALIASES` di R12
  (certificato), iniettando un arco di vista `_DerivedViewEdge` marcato
  `evidence_derived:<base_id>`. Il grafo canonico **non** viene mai riscritto;
  `is_a` e `based_on` non vengono mai tradotti automaticamente l'uno
  nell'altro.
- **§4 (integrità semantica)**: promozione a nodo KG di frammenti lessicali
  non ancorati. La causa (non sintomo) è corretta nel punto reale di promozione
  (`concept_learning_engine._feed_to_infrastructure`): un token singolo non
  ancorato (nessuna entità nominata / frase / anchor nelle relazioni estratte)
  non viene promosso a nodo KG. Entità e multi-parola restano promossi; kind
  sconosciuto non viene mai filtrato; nessuna blacklist; nessun nodo esistente
  cancellato o riclassificato retroattivamente.
- **Correzione difetto runtime**: `core/source_continuum.py::_extract_unit`
  usava `candidate_ids` quando il submit era condizionale → `UnboundLocalError`
  sul ramo senza acquisizione. Guard minimo aggiunto (default `[]`, nessun
  cambio di semantica sul ramo normale).

## 2. FILE CREATI E MODIFICATI

Nuovi (untracked):
- `backend/tests/experimental/test_g1_evidence_relation.py`
- `backend/tests/experimental/test_g1_semantic_integrity.py`

Modificati (uncommitted, preservati da D.2/EPIC G):
- `backend/core/concept_learning_engine.py` (gate §4 + propagazione
  `extraction_kind`)
- `backend/core/experimental_answer.py` (RELATION_ALIASES, `_DerivedViewEdge`,
  `build_validated_view`, `answer_grounded` con `eligibility`/`grounding`)
- `backend/core/source_continuum.py` (guard `candidate_ids`)

Intatti: `backend/api/routes/ask.py`, `backend/core/answer/**`,
`backend/state.json`, `backend/data/users.json`, M8 pin,
`PROTECTED_FILES_BASELINE`. I quattro file D.2 e tutti gli artefatti
preesistenti (`AEON_EPIC_E_DOSSIER.md`, `AEON_EPIC_G_REPORT.md`, tutti gli
untracked) sono conservati.

## 3. POLICY DI AMMISSIBILITÀ (§4)

- nodo eleggibile al promotion: `entity`, o multi-parola (≥2 token, struttura
  intrinseca), o single-token **ancorato** (compare come soggetto/oggetto di
  una relazione estratta);
- single-token non ancorato: non promosso (resta nel candidato/worker state
  già previsto);
- kind sconoscioto: mai filtrato (fail-open conservativo);
- relazione: deve essere una proposizione supportata dalla frase di evidenza;
- nessuna modifica ontologica, nessuna retro-classificazione.

## 4. G3 — RELAZIONI DERIVATE DALLE EVIDENZE

Implementazione: `experimental_answer._evidence_sentence_relations` scansiona
la frase di evidenza con `RELATION_ALIASES` (R12, word-boundary); per ogni
match crea un arco di vista read-only con `rules` che includono
`evidence_derived:<base_id>`, senza duplicare archi reali già presenti.
Output arricchito con `eligible_relations`, `evidence_derived_edges`,
`derived_relation_types`, `abstention_reason`.

Misura sul canonical (257 nodi / 195 archi): `nodes_eligible=3`,
`edges_evidence_derived=1`, `derived_relation_types=['based_on']`.

## 5. TEST ESEGUITI

```
cd backend && AEON_PERSISTENCE_POLICY=read_only ./.venv/bin/python3 \
  -m pytest tests/experimental/ -q -p no:randomly
→ 17 passed
```
Comprende i due nuovi test (evidence-relation strutturale; integrità
semantica: 4 token grezzi non ancorati → nodi KG invariati `end == start`).
Test negativo G4 mantenuto (frammenti lessicali → 0 claim, astensione).

## 6. BENCHMARK — CONFRONTO PRIMA/DOPO

Benchmark congelato (`tests/experimental/benchmark_g.py`, G1–G6, isolato,
read-only). Riproduzione finale identica alla run baseline.

| Caso | Domanda | EPIC G (prima) | EPIC G.1 (dopo) |
|---|---|---|---|
| G1 | cos'è il Python? | VERIFIED, 1 claim | VERIFIED, 1 claim, conf 0.707 |
| G2 | cos'è Ultimate Raspberry? | VERIFIED | VERIFIED, 4 claim, conf 0.790 |
| G3 | è basato su Linux? | **UNKNOWN / astensione** | **VERIFIED, 1 claim** (`based_on`, evid `e45518ea`), conf 0.707 |
| G4 | supporta la programmazione OO? | UNKNOWN (negativo) | UNKNOWN, 0 claim, astensione (negativo preservato) |
| G5 | nonsense | UNKNOWN | UNKNOWN, astensione |
| G6 | capitale di Xylos | UNKNOWN | UNKNOWN, astensione |

Risolte: 2 → **3** su 6. In ogni caso risolto: claim supportati = totali,
claim non supportati = **0**. I casi G4–G6 restano **intenzionalmente** non
risolti (astensione onesta, INV-53).

## 7. CONTROLLO NEGATIVO G4

La modalità evidence-grounded risponde `UNKNOWN` (0 claim) a G4, dove solo
frammenti (`orientata`, `oggetti`, `programmazione`) esistono come nodi non
consolidati. Il confronto R12-unfiltered emetterebbe 3 claim `VERIFIED` su
quei frammenti: la vista filtrata non lo fa. Comportamento prudente
confermato su entrambe le run.

## 8. DETERMINISMO, GATE1, PROTECTED

- Determinismo: 6 subprocess × 6 `PYTHONHASHSEED` (0/1/42/7/123/987654) →
  **un solo digest `b743a8efeb05e209`**.
- GATE1: prima e dopo le verifiche finali, `backend/state.json`
  `b32c9a2ded1df85b934eef5079a2b0d5d25b916becdb6db1ad694fce2e49961e` e
  `backend/data/users.json` `2235e1e970f11f3a94f07944fc4ed6a1a3d4f2f016624df9d116649ddf9a7260`
  byte-identici; il benchmark interno stampa `GATE1 … OK`.
- File protetti: verificati invariati (§2).
- Percorso canonico: invariato (modalità OFF di default, 404 se flag assente;
  comportamento `/ask` non toccato).

## 9. LIMITAZIONI RESIDUE

- G4–G6 non risolti per **design**: G4 non ha conoscenza consolidata valida
  (i frammenti non sono relazioni supportate); G5/G6 non hanno entità nel grafo.
- Policy §4 è conservativa: può sottostimare token singoli legittimi non
  ancorati (trade-off deliberato, meglio astenersi che affermare).
- La vista derived-edges dipende dalla qualità delle frasi di evidenza; se una
  evidenza manca o è ambigua, la relazione non viene derivata.
- `SELF-CORRECTION VERIFIED = NOT VERIFIED`, `pscr_8 = OPEN`, `asc_2 = OPEN`,
  `negative_outcome = NOT SATISFIED`, `ADAPTATION_NOT_VALIDATABLE_WITH_CURRENT_DATA_MODEL`
  invariati. La chiusura è **solo** della modalità sperimentale, non
  dell'evoluzione cognitiva globale.

## 10. VERDETTO

**PASS** (perimetro: modalità sperimentale EPIC G.1). Benchmark, test,
determinismo e GATE1 riproducibili; miglioramento 2→3 casi con zero claim non
supportati; G4 preservato. Non esteso ad alcuna certificazione globale.

## 11. PROSSIMO INTERVENTO RACCOMANDATO

Un solo obiettivo tecnico, non due. Da decidere quale limiti maggiormente le
risposte, misurandolo prima: **qualità dell'acquisizione** (es. perché candidate
come "Python is_a linguaggio di programmazione" restano `pending`/`rejected`
sotto KAE) oppure **copertura del retrieval**. Poi GO separato per eventuali
modifiche di governance (`quality_matrix.json`, `AGENTS.md`) o commit.
