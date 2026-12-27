# AEON — EPIC G.2 — ACQUISITION-QUALITY CHAIN — FINAL EVIDENCE REPORT

HEAD: `fd113a89`. Data: 2026-10-16.
Perimetro: chiusura controllata di EPIC G.2 (qualità dell'acquisizione).
Nessun commit, nessuno staging. Nessuna modifica a `quality_matrix.json` /
`AGENTS.md` / baseline protette in questo atto (governance = GO separato).

Verdetto sintetico: **PASS misurato** — la catena
`fonte → estrazione → candidato → validazione → acquisizione isolata →
conoscenza verificabile → recupero → risposta corretta con evidenza` è
dimostrata end-to-end su runtime isolato, con **causa dimostrata** (A/B fix
on/off) e **≥1 nuova acquisizione valida usata in una risposta successiva**.
Un **finding nuovo e onesto** (non introdotto da questo fix) è emerso sul
determinismo dell'ORDINE dei claim: vedi §10.

---

## 1. OBBIETTIVO

Dimostrare una catena completa di acquisizione **correggendo una causa
dimostrata**, non un esempio. Obiettivo scelto: **qualità dell'acquisizione**
(il patrimonio verificato era minimo: 3 nodi verificati / 2 relazioni
eleggibili nella vista consolidata). Requisiti di perimetro:

- nessuna fabbricazione di conoscenza; nessuna soglia abbassata; nessun reset
  globale; nessun nuovo writer KG;
- preservare le modifiche preesistenti (EPIC G, test sperimentali, remediation
  D.2, dossier untracked);
- provare la **causalità** del fix, non solo la correlazione;
- distinguere *fonte / estrazione / candidato / validazione / acquisizione /
  consolidamento / recupero / risposta* come 8 comportamenti verificabili;
- determinismo, GATE1, 0 nuove regressioni.

## 2. ROOT CAUSE DIMOSTRATA

Il producer canonico (`core/knowledge_extraction.py`) etichetta la sorgente
come `"<classe>:<origine>"`. `SourceContinuum` emette il **default
`document:<origin>`**; i pipeline file/web emettono `file:<name>` /
`web:<url>`. Il modello di affidabilità (`core/candidate_knowledge.py::
source_reliability`) chiavа sulla **classe**:

```python
def source_reliability(source):
    s = (source or "default").lower()
    if s.startswith(("file:", "web:")) or s in SOURCE_RELIABILITY:
        return SOURCE_RELIABILITY.get(s, SOURCE_RELIABILITY["document"])  # 0.9
    return SOURCE_RELIABILITY["default"]                                  # 0.5
```

Conseguenza **matematica**:

- `file:…` / `web:…` → il ramo `startswith` → `document` = **0.9**;
- `document:…` → nessun ramo → **0.5** (default). **Questo è il difetto.**

La confidenza dinamica (`core/confidence_model.py::dynamic_confidence`) usa
`r_s` (affidabilità) come fattore moltiplicativo della base:

```
base = r_s · e · n_f · cons · c_p
conf = 0.85·base + 0.15·recency(age)
```

Con `e≈0.87`, `n_f=0.65` (1 sorgente indipendente), `cons=c_p=1`:

| classe risolta | `r_s` | `conf` misurata | soglia `VALIDATION_THRESHOLD=0.55` | esito |
|---|---|---|---|---|
| `document:…` (bug) | 0.5 | **0.3848** | 0.3848 < 0.55 | **REJECTED** |
| `document:…` (corretto) | 0.9 | **0.5727** | 0.5727 > 0.55 | **VALIDATED** |

Il difetto **non** è "una soglia sbagliata": è che la sorgente più comune
(`document`, il default di SourceContinuum) veniva declassata a `default` e il
candidato moriva **matematicamente sotto soglia**, prima di qualunque
decisione di merito. Il test `test_definition_proof.py` non lo esercitava
perché usa `source_type="file"` (che ricadeva già sul ramo `0.9`).

## 3. MODIFICA IMPLEMENTATA

Un solo punto di produzione, **minimo** (`+32` righe, nessuna rimossa):

`core/knowledge_extraction.py::_apply_source_class(candidate, source)` risolve
l'etichetta per il suo **token di classe** e **non declassa mai**:

```python
label = source or getattr(candidate, "source", "") or "default"
rel = source_reliability(label)
if ":" in label:
    rel = max(rel, source_reliability(label.split(":", 1)[0]))
if rel > float(getattr(candidate, "source_reliability", 0.0) or 0.0):
    candidate.source_reliability = rel
```

- invocata **prima della validazione** (non è un no-op) in **2 call site**:
  `submit_extracted_knowledge` (~1896) e `_submit_unlinked_node_candidate`
  (~1832);
- il candidato **conserva l'etichetta completa** come `source` → provenienza,
  `_kg_edges_for` e `safe_add_edge` invariati;
- `>` (mai `>=`) → un'etichetta già risolta non viene mai abbassata; un token
  di classe sconosciuto conserva la risoluzione originale;
- `except` tramite `log_silent_error` (convenzione S7), non silenzioso.

Non modificati: soglie (`0.55`), ranking, selezione, formule di confidenza,
`candidate_knowledge.py`, `validation_pipeline.py`, `core/answer/**`,
`api/routes/ask.py`.

## 4. FILE CREATI E MODIFICATI

Nuovi (untracked):
- `backend/tests/experimental/test_g2_chain.py` — 8 comportamenti + 1 controllo.
- `backend/tests/experimental/pilot_g2.py` — pilot isolato (register/process).
- `backend/tests/experimental/pilot_g2_cases.py` — **PA1–PA5 congelati prima
  del pilot** + corpus/origine/relazioni/concetto.
- `backend/tests/experimental/pilot_g2_nofix.py` — A/B non distruttivo.
- `backend/tests/experimental/pilot_g2_determinism.py` — probe determinismo.
- probe temporanee fuori dal repo (neutralizzate, non lasciate nel tree).

Modificati (uncommitted, preservati da D.2 / EPIC G — **non** di questo atto):
- `backend/core/knowledge_extraction.py` (il fix di EPIC G.2).

Intatti: `backend/api/routes/ask.py`, `backend/core/answer/**`,
`candidate_knowledge.py`, `validation_pipeline.py`,
`knowledge_acquisition_engine.py`, `backend/state.json`,
`backend/data/users.json`, M8, `PROTECTED_FILES_BASELINE` (nessun file
protetto toccato → **nessuna ri-certificazione**).

## 5. POLICY / PERIMETRO

- Il pilot usa il **percorso pubblico reale** (`/api/v1/source-continuum/
  register` + `/process`), cioè l'unico percorso KAE sanzionato (INV-11).
  Nessuna iniezione interna, nessun nodo KG scritto a mano.
- Epoch **isolato per costruzione**: copia del canonical → re-point
  `persistence.SAVE_PATH` / `_ASSET_DIR` sulla copia → boot di `main`
  ripristinato sulla copia. Mai `main()` con `SAVE_PATH` live; subprocess con
  `AEON_PERSISTENCE_POLICY=read_only`.
- **PA1–PA5 congelati in `pilot_g2_cases.py` PRIMA** di eseguire il pilot.
  Il corpus evita lo spazio dei frammenti del controllo negativo G4
  (`programmazione` / `orientata` / `oggetti`) → corpus **Vantora** (3
  relazioni, zero overlap G4, zero collisione col canonical).
- Il benchmark congelato `tests/experimental/cases.py` (G1–G6) **non è stato
  modificato**.

## 6. PILOT — CATENA COMPLETA (PA1–PA5)

`pilot_g2.py` (misura corrente, runtime isolato):

```
source   : 'Vantora technical manual 2026' type=document (default)
process  : validated=3 rejected=0 conflicting=0 nodes_delta=4 knowledge_delta=3
kg       : {'nodes': 257, 'edges': 195} -> {'nodes': 261, 'edges': 198}
concept  : Vantora verified=True node_type=concept sources=True
verified : 3 -> 7  (['Python','Ultimate Raspberry','Vantora','basato su Linux',
                     'framework di orchestrazione distribuita',
                     'l isolamento dei processi','protocollo Raft'])
```

| caso | ruolo | `/ask` prima → dopo | experimental prima → dopo |
|---|---|---|---|
| **PA1** | acquisizione nuova | `no_knowledge` → `domain_knowledge` / `knowledge_graph` | `UNKNOWN` → **`VERIFIED`, 3 claim** |
| **PA2** | relazione nuova | `low_confidence` → `medium_confidence` | `UNKNOWN` → **`VERIFIED`, 1 claim** |
| **PA3** | controllo consolidato | `domain_knowledge` invariato | `VERIFIED` invariato (4 claim) |
| **PA4** | controllo negativo G4 | `low_confidence` | **`UNKNOWN`** (astiene) |
| **PA5** | controllo negativo (mai acquisito) | `no_knowledge`/`low_confidence` | **`UNKNOWN`** (astiene) |

Catena dimostrata: **fonte reale → estrazione (3 relazioni) → candidato
(classe corretta) → validazione (3/3) → acquisizione isolata (KG +4 nodi,
+3 edge) → consolidamento (nodo `Vantora` `verified=True`) → recupero
(`/ask` → `knowledge_graph`) → risposta con evidenza (3 claim VERIFIED,
provenienza `claim → evidence → KG`)**. Il nodo/edge è **riusato in una
risposta successiva** (PA2), e nessuna conoscenza è fabbricata (PA4/PA5
astengono).

## 7. A/B CAUSALITÀ (fix on/off) + RED/GREEN

**A/B non distruttivo** (`pilot_g2_nofix.py`): neutralizza `_apply_source_class`
a call-time (module global), **mai** modificando il working tree.

| condizione | affidabilità | process | KG | PA1 dopo |
|---|---|---|---|---|
| **fix ON** | 0.9 | `validated=3`, `nodes_delta=4`, `knowledge_delta=3` | 257/195 → **261/198** | `domain_knowledge` / `VERIFIED` |
| **fix OFF** | 0.5 | **`validated=0`, `rejected=3`**, `nodes_delta=0` | **257/195** (invariata) | resta `no_knowledge` / `UNKNOWN` |

→ il fix è **causale**: senza di esso il candidato non viene validato,
acquisito, né recuperato.

**RED/GREEN** sui 9 test (`pytest -p g2_nofix_plugin`): con fix neutralizzato
**6 FAILED** (`G2_3, G2_4, G2_5, G2_6, G2_7, G2_8`) e **3 PASSED**
(`G2_1` fonte reale, `G2_2` estrazione, controllo PA3) — esattamente i
comportamenti dipendenti dal fix. Con il fix: **9/9 PASSED**.

## 8. TEST — 8 COMPORTAMENTI + CONTROLLO

`backend/tests/experimental/test_g2_chain.py` — 9 test, tutti verdi con fix:

| # | comportamento | test |
|---|---|---|
| 1 | fonte reale registrata | `test_g2_1_source_real_and_registered` |
| 2 | estrazione di relazioni tipizzate | `test_g2_2_extraction_produces_relations` |
| 3 | candidato con **classe di sorgente corretta** | `test_g2_3_candidate_has_correct_source_class` |
| 4 | validazione (3/3, nessun rejecting spurio) | `test_g2_4_candidates_are_validated` |
| 5 | acquisizione isolata (KG +nodi/+edge) | `test_g2_5_isolated_acquisition_grows_kg` |
| 6 | conoscenza consolidata verificabile | `test_g2_6_node_is_verified_and_consolidated` |
| 7 | recupero via `/ask` (`knowledge_graph`) | `test_g2_7_ask_retrieves_from_kg` |
| 8 | risposta corretta **con evidenza** (claim→evidence→KG) | `test_g2_8_answer_is_grounded_in_evidence` |
| — | controllo: consolidato invariato (PA3) | `test_g2_control_consolidated_unchanged` |

Suite `tests/experimental/` completa: **26 passed** (controllo RG-G.2 incluso).
Benchmark congelato G1–G6 invariato (G1 0.7067, G2 0.7898, G3 0.7067,
G4/G5/G6 astengono).

## 9. REGRESSIONE (per-modulo A/B)

Metodo documentato: **un processo per modulo** (`-p no:randomly`), confronto
fix-on vs fix-off con lo stesso comando.

Surface toccata (13 moduli): `test_knowledge_extraction`,
`test_semantic_learning_layer`, `test_candidate_flow`,
`test_acquisition_pipeline`, `test_aeon_acqu_closed`,
`test_alfabit_knowledge_cycle`, `test_source_assimilation_ultimate_raspberry`,
`test_acquisition_relations_reconciliation`, `test_semantic_and_trust_registry`,
`test_definition_proof`, `test_acquisition_pipeline_contract`,
`test_candidate_revalidation_safe`, `test_learning_bridge_rejected_attempt`.

Esito: **conteggi pass/fail identici** in ogni modulo tra fix-on e fix-off
(le uniche differenze sono i tempi di parete). → **0 nuove regressioni**.

- `test_source_assimilation_ultimate_raspberry`: `1 failed, 6 passed` **in
  entrambe le gambe**. Il failure `test_i_ur_7` (`TypeError` in
  `knowledge_reuse.py:758`) è **pre-esistente** (documentato in `AGENTS.md`
  insieme a `test_i_beh_11` / `test_i_src_7`) e non correlato (il modulo usa
  `source_type="file"` → `max(0.9,0.9)=0.9`, il fix non ne cambia l'esito).
- 1 ERROR intermittente di teardown = **guard P1 ambientale**
  (`p1-isolation-guard-attribution`): il server dev live riscrive
  `backend/data/acos_state.json` sul tick di ~60 s. Non riproducibile a
  comando; verificato più volte (stack live `run.sh → uvicorn`, `/health`
  `maintenance_mode=false`).

## 10. DETERMINISMO — FINDING NUOVO + GATE1 + PROTECTED

### 10.1 Semantic determinism = PASS
Probe `pilot_g2_determinism.py` sullo **stesso** pilot congelato, proiezione
semantica (claim, tipi, verifiche, confidenze alla risoluzione **certificata
`round(…,4)`**, insiemi di evidenza, mode/status/path, delta KG) **indipendente
dall'ordine**:

**6 `PYTHONHASHSEED` × 3 ripetizioni = 18/18 digest identico**
`semantic_sha256 = 3b49c1de6cc4aec9…`. Il *contenuto* della risposta è
byte-deterministico a parità di stato.

### 10.2 Finding NUOVO (pre-esistente, non introdotto dal fix): ordine dei claim
Il digest **order-sensitive** è **instabile run-to-run**: 15 run →
14×`81065d4b151cc481…`, 1×`25e8d103f9ea4175…`. Differenza osservata: **solo
l'ordine** di due claim adiacenti (`Vantora uses protocollo Raft` ↔ `Vantora
supports l isolamento dei processi`); gli insiemi sono identici.

**Root cause (misurata, non ipotizzata)**: l'ordinamento dei claim
(`core/answer/claims.py:147`) usa `(-confidence, statement, type, id)` su
`confidence` **non arrotondata**. Ma `dynamic_confidence`
(`core/confidence_model.py:137`) include `0.15 · recency_factor(age_seconds)`
con `age_seconds = time.time() - created_at`
(`validation_pipeline.py:339`) → **input wall-clock**. Ogni edge acquisita
porta quindi un offset dipendente dall'orologio dell'ordine di ~1e-12:

```
is_a     0.57266249995983587   supports 0.57266249998124941   uses 0.57266249998200824   (run 1)
is_a     0.57266249996688634   supports 0.57266249997985585   uses 0.57266249998170471   (run 2)
is_a     0.57266249996459595   supports 0.57266249997980068   uses 0.5726624999821186    (run 3)
```

`supports` e `uses` distano ~1.5e-12, **la stessa scala del jitter** → quando
si scambiano, l'ordine flippa. Alla **risoluzione certificata `round(…,4)`**
le tre confidenze sono tutte `0.5727` (già deterministiche): è il **sort-key**
che scende sotto la granularità certificata.

**Prova che è pre-esistente (indipendente dal fix)**: con `_apply_source_class`
**neutralizzato** (`NOFIX=1`) e `source_type="file"` (ramo che *già* risolveva
0.9 prima del fix), l'acquisizione **valida comunque 3** e le confidenze degli
edge **jitterano comunque** ~1e-12 run-to-run. → il difetto vive nel modello di
confidenza, non nel producer G.2.

**Classificazione**: **OPEN — NUOVO** (`claim_order_wallclock_nondeterminism`),
esposto da qualunque acquisizione con ≥2 claim a confidenza quasi-equal. Non
corretto qui: la correzione minima (ordinare sulla confidenza arrotondata, o
rimuovere l'input wall-clock dalla confidenza) tocca `core/answer/claims.py`
(**PROTETTO**, R12) e/o cambia la semantica globale della confidenza — fuori
dal perimetro di EPIC G.2. **Nessuna asserzione indebolita**: il pilot è
riportato con entrambe le misure (semantica stabile; ordine instabile).

### 10.3 GATE1
`backend/state.json` =
`b32c9a2ded1df85b934eef5079a2b0d5d25b916becdb6db1ad694fce2e49961e`
(6 469 977 B, mtime 1790804770) e `backend/data/users.json` =
`2235e1e970f11f3a94f07944fc4ed6a1a3d4f2f016624df9d116649ddf9a7260` (410 B)
**byte-identici** prima/dopo tutte le run. Nessun file in
`PROTECTED_FILES_BASELINE` toccato.

## 11. VERDETTO + PROSSIMO INTERVENTO

**VERDETTO: PASS misurato.**

- Catena completa dimostrata end-to-end su runtime isolato via il percorso
  pubblico reale (KAE): fonte → estrazione → candidato → validazione →
  acquisizione → consolidamento → recupero → risposta con evidenza.
- **Causa dimostrata** in matematica (`document:` declassato a `default` 0.5 →
  `0.3848 < 0.55`) e **causalmente** provata (A/B fix on/off: fix ON valida e
  acquisisce; fix OFF rigetta 3/3 e il KG resta invariato).
- ≥1 nuova acquisizione valida (nodo `Vantora`, `verified=True`) **usata in
  una risposta successiva** (PA1 e PA2), nessuna fabbricazione (PA4/PA5
  astengono), controllo consolidato PA3 invariato.
- 0 nuove regressioni (A/B per-modulo); canonical e baseline protette intatti.

Finding dichiarato (non nascosto): `claim_order_wallclock_nondeterminism`
(§10.2) — pre-esistente, esposto da questo tipo di acquisizione, **non**
introdotto dal fix, **non** corretto in questo perimetro.

## 11.bis PROSSIMO INTERVENTO RACCOMANDATO

1. **GO per la governance** di G.1/G.2 (`quality_matrix.json`: nuovo cluster
   `claim_order_wallclock_nondeterminism`, `resolved_fixes` per il fix G.2;
   `AGENTS.md`: sezione EPIC G.2) e per il **commit** (isolato) — restano in
   attesa anche i 4 file di D.2.
2. **Epica separata** per il determinismo d'ordine: decidere se
   (a) ordinare i claim sulla confidenza **arrotondata** (coerente col
   contratto certificato `round(4)`) — tocca `core/answer/claims.py` PROTETTO
   → ri-cert R12; oppure (b) rimuovere/quantizzare l'input wall-clock
   `age_seconds` in `dynamic_confidence` — cambia la semantica di confidenza
   (blast radius ampio) → richiede A/B esteso. Con A/B e ri-cert se si
   toccherà un file protetto.

---
---

# PARTE II — CATENA ACROSS-RESTART + BREAK TROVATO (routing delle parafrasi)

HEAD: `fd113a89` (invariato). Data: 2026-10-16. Nessun commit, nessuno staging.
Perimetro: dimostrare la catena **attraverso un riavvio di processo** e correggere
il **primo break realmente osservato** su quel percorso, in modo minimo e
generale. Nessuna modifica a `quality_matrix.json` / `AGENTS.md` (governance = GO
separato, non eseguito qui).

Verdetto sintetico: **PASS misurato, con un break reale trovato e corretto**.
La catena `info affidabile → acquisizione reale → conoscenza persistente con
provenienza → ricostruzione su riavvio → recupero della STESSA conoscenza →
risposta meglio supportata` è dimostrata su **processi distinti**. Il break era
nel **routing dell'intento** (non nel recupero né nello storage): la stessa
domanda in forme parafrastiche comuni **non entrava mai** nel ramo
domain-knowledge, pur essendo la conoscenza presente. Corretto con una regola
**morfologica generale**, non con una blacklist.

## A. OBBIETTIVO E PERIMETRO

1. Provare la catena **end-to-end su runtime reale** — non un simulatore: le due
   fasi usano il **percorso pubblico reale** `POST /api/v1/source-continuum/
   register` + `/process` (unico percorso KAE sanzionato, INV-11) e `POST
   /api/v1/ask`. Nessuna iniezione interna, nessun nodo scritto a mano.
2. Provarla **attraverso un riavvio**: acquisizione in un processo, recupero in
   un **processo nuovo** che ricostruisce lo stato solo dal file su disco.
3. Correggere il break trovato con una regola **generale** (nessuna blacklist di
   query, nessuna euristica per-test, nessuna fixture fabbricata).
4. Tenere **distinte** le popolazioni: candidato / validato / acquisito / nodo-con-
   provenienza / consolidato / eleggibile-al-recupero / evidenza-usata — con i
   contatori **reali**, mai alterati.
5. Determinismo, GATE1 (canonical + `users.json` byte-identici), nessun file
   protetto toccato, regressione provata.

Isolamento: l'epoch è una **copia** del canonical; `persistence.SAVE_PATH` e
`_ASSET_DIR` sono re-puntati sulla copia **prima** del boot; la fase di recupero
gira con `AEON_PERSISTENCE_POLICY=read_only` (fail-closed). Il canonical live non
viene mai toccato (verificato byte a byte in GATE1).

## B. CATENA DIMOSTRATA (trace su due processi)

`backend/tests/experimental/pilot_g2_restart.py` — due invocazioni **separate** dello
stesso script, che condividono **solo** la directory dell'epoch.

| fase | processo | azione | esito |
|---|---|---|---|
| **acquire** | A (nuovo) | `register`+`process` del corpus pilot sull'epoch-copia, poi `mark_dirty("*")` + `persist(force=True)` + attesa del thread di save | `validated=3, rejected=0, conflicting=0, nodes_delta=4, knowledge_delta=3` |
| — | A termina | — | epoch `state.json` su disco: `0048d22a60943bc6…` |
| **reuse** | B (nuovo) | `read_only`; ricostruisce lo stato dal **file su disco** dell'epoch | KG `257/195 → 261/198` riletti da disco; nodo `Vantora` presente |

Dettagli dell'acquisizione (dal JSON reale):

```
register : source_id=src_327e70ac656a  origin="Vantora technical manual 2026"
process  : validated=3  rejected=0  conflicting=0  nodes_delta=4  knowledge_delta=3
kg_before: signal=245 acquired=9 consolidated=3 nodes=257 edges=195
kg_after : signal=245 acquired=9 consolidated=7 nodes=261 edges=198
candidate: validated 203->206  (pending 6, rejected 31, conflicting 11 invariati)
```

3 relazioni **validate** con provenienza reale (scritte come edge KG con regola
`validated:<id>`):

| subj | predicato | oggetto | stato | source | conf | id |
|---|---|---|---|---|---|---|
| Vantora | is_a | framework di orchestrazione distribuita | validated | `document:Vantora technical manual 2026` | 0.5727 | `d3ec5ab10141` |
| Vantora | supports | l isolamento dei processi | validated | `document:Vantora technical manual 2026` | 0.5727 | `0d05ee9005dd` |
| Vantora | uses | protocollo Raft | validated | `document:Vantora technical manual 2026` | 0.5727 | `a893739a3011` |

Dopo il **riavvio** (processo B, solo dal disco):

```
KG:       261 nodi / 198 archi      (signal 245 / acquired 9 / consolidated 7)
Vantora:  id=9ae1f845  verified=True  sources=['document:Vantora technical manual 2026']
archi:    3 con regola validated:<id>, conf ~0.5727
```

## B.1 LA PROVA A LIVELLO DI RISPOSTA (tre gambe)

| gamba | descrizione | primaria `cos'è Vantora?` | `che cosa è Vantora` | `Vantora, cos'è?` |
|---|---|---|---|---|
| **LEG-1** | epoch pristine (copia canonical **senza** acquisizione), codice corrente | `no_knowledge` / `file+memory` / ext 0 / 0.1301 | `no_knowledge` / `file+memory` / ext 0 / 0.1424 | `no_knowledge` / `file+memory` / ext 0 / 0.1383 |
| **LEG-2** | epoch acquisita, codice **pre-fix** (HEAD) | `domain_knowledge` / `knowledge_graph` / ext 1 / 0.519 | `medium_confidence` / **`memory_only`** / ext 0 / 0.45 | `medium_confidence` / **`memory_only`** / ext 0 / 0.45 |
| **LEG-3** | epoch acquisita, codice **corrente** (post-fix) | `domain_knowledge` / `knowledge_graph` / ext 1 / 0.519 | `domain_knowledge` / `knowledge_graph` / ext 1 / 0.519 | `domain_knowledge` / `knowledge_graph` / ext 1 / 0.519 |

Risposta in LEG-1 (astensione onesta, nessuna fabbricazione):

```
Stato della conoscenza su Vantora: Segnale semantico.
Non possiedo ancora conoscenza acquisita: riconosco solo un segnale semantico.
Evidenze: Candidati: 0 | Fatti validati: 0 | Informazioni recuperate: 0
```

Risposta in LEG-3 (tutte e tre le parafrasi, byte per byte identiche — la KG
alimenta la risposta con le 3 relazioni):

```
# Conoscenza su vantora

Ti spiego vantora: Concetto: Vantora. Inoltre vantora è in relazione con
framework di orchestrazione distribuita, e è in relazione con l isolamento dei
processi, e è in relazione con protocollo Raft.
```

**Perche' \"meglio supportata" e' onesto.** In LEG-2 la variante `Vantora, cos'è?`
conteneva **già** il contenuto corretto ma era **etichettata** `memory_only` /
`ext=0` (nessuna provenienza KG). La variante `che cosa è Vantora` produceva una
risposta **degradata** — deduzione (`memory_only`) da **una sola** relazione, con
la stessa evidenza ripetuta tre volte. Il guadagno misurato è su **due
dimensioni**: contenuto (deduzione mono-relazione -> risposta KG completa) e
**tracciabilità** (`memory_only`/0 -> `knowledge_graph`/1). LEG-1 -> LEG-3 mostra
che la conoscenza acquisita e persistita è effettivamente quella che cambia la
risposta.

## C. BREAK TROVATO — ROOT CAUSE (routing dell'intento)

Mappa della catena di routing (da codice): `cognitive_router._check_domain_knowledge`
(:1665) -> `intent = self._knowledge_intent_classifier.classify(query)`;
se `intent.confidence < 0.3` **oppure** `not intent.domain` -> ritorna
`(False, None)` e la query **non entra mai** nel ramo domain-knowledge; segue il
percorso di default (`file+memory`), da cui `processing_path=memory_only` e
`external_sources=0`. `classify` ha **un solo chiamante** in tutto il backend
(`:1673`) -> il raggio d'azione di una modifica al classificatore è confinato al
routing del dominio.

**Difetto:** `_EXPLANATION_QUERY_PATTERNS` riconosceva solo la forma **elisa**
`cos'<e'>` **seguita da spazio** (`r"cos'[èe]\s+"`, `r"che\s+cos'[èe]\s+"`):

- la **forma analitica** `cosa è` / `che cosa è` non era presente affatto ->
  `confidence=0.15` (default), `domain=None`;
- la forma **fronted** `Vantora, cos'è?` falliva perché `\s+` richiede uno spazio
  **dopo** `cos'è`, ma lì segue `?` -> `confidence=0.15`, `domain=None`.

Misura del classificatore, HEAD vs corrente:

| query | HEAD (pre-fix) | corrente (post-fix) |
|---|---|---|
| `cos'è Vantora?` | `EXPLANATION`, dom=`vantora`, 0.61 | `EXPLANATION`, dom=`vantora`, 0.80 |
| `che cos'è Vantora?` | `EXPLANATION`, dom=`vantora`, 0.61 | `EXPLANATION`, dom=`vantora`, 0.80 |
| `che cosa è Vantora` | `EXPLANATION`, dom=**None**, **0.15** | `EXPLANATION`, dom=`vantora`, 0.80 |
| `cosa è Vantora?` | `EXPLANATION`, dom=**None**, **0.15** | `EXPLANATION`, dom=`vantora`, 0.80 |
| `Vantora, cos'è?` | `EXPLANATION`, dom=**None**, **0.15** | `EXPLANATION`, dom=`vantora`, 0.80 |

Il break è nel **classificatore dell'intento**, non nel recupero (la conoscenza
era presente e recuperabile: la risposta di `Vantora, cos'è?` già conteneva le
relazioni) né nello storage (LEG-2/3 ricostruiscono KG identica).

## D. FIX APPLICATO (minimo + generale)

Un solo file di produzione, **non protetto**: `backend/core/knowledge_intent_classifier.py`
(**+32 / -4** righe). Nessuna soglia, nessun writer KG, nessun file protetto.

1. **Marker unico, condiviso.**
   ```python
   _COSA_ELIDED   = r"cos['’]\s*[èe]"
   _COSA_ANALYTIC = r"cosa\s+(?:è|sono)"
   _COSA_MARKER   = r"(?:" + _COSA_ELIDED + r"|" + _COSA_ANALYTIC + r")"
   _COSA_MARKER_PATTERN = r"(?:che\s+)?" + _COSA_MARKER + r"\b"
   ```
   (sostituisce `r"cos'[èe]\s+"` e `r"che\s+cos'[èe]\s+"`; il `\b` non esige più
   uno spazio finale -> copre `Vantora, cos'è?`).
2. **Estrazione di dominio più ricca.** `_DOMAIN_AFTER_COSA` usa il marker
   condiviso e accetta anche gli articoli plurali (`i`/`gli`/`le`). Nuovo
   `_DOMAIN_BEFORE_COSA` per la forma **fronted** (`^…X[,;:]?\s+(che\s+)?MARKER`),
   ancorato all'inizio.
3. **Guardia grammaticale (non blacklist).** La copula analitica **governata da
   una preposizione** (`a cosa è collegato X`, `di cosa è fatto X`) è
   l'**oggetto** interrogativo, non la copula d'identità:
   ```python
   _ANALYTIC_COPULA = (r"(?<!a )(?<!ad )(?<!di )(?<!da )(?<!con )"
                       r"(?<!su )(?<!per )(?<!in )(?<!tra )(?<!fra )" + _COSA_ANALYTIC)
   _COSA_MARKER_GUARDED = r"(?:" + _COSA_ELIDED + r"|" + _ANALYTIC_COPULA + r")"
   ```
   È una regola **di funzione** (parole grammaticali), non un elenco di entità.

Le due regex di estrazione usano `_COSA_MARKER_GUARDED`. La *rilevazione* del
pattern resta con `_COSA_MARKER` (non protetta), così `a cosa è collegato Alan
Turing?` resta `EXPLANATION` (conf 0.80) ed è l'estrattore di relazione a
prendere `alan turing` — nessuna regressione.

## E. CAUSALITÀ E RED/GREEN

**RED/GREEN unitario** (carico del modulo HEAD con `git show HEAD:...` in un file
temporaneo, **senza** toccare il working tree):

```
HEAD    reachable: 2/5   (3 query irraggiungibili: dom=None & conf<0.3)   -> RED
current reachable: 5/5   (0 irraggiungibili)                              -> GREEN
```

**A/B di runtime** sulla **stessa** epoch acquisita: LEG-2 (pre-fix: parafrasi
`memory_only`/ext 0) vs LEG-3 (post-fix: tutte `knowledge_graph`/ext 1). Stesso
disco, stesso KG, stessa domanda — cambia **solo** la classificazione dell'intento.

**Interazione colta e corretta.** La prima versione del fix estendeva la copula
analitica senza la guardia: `a cosa è collegato Alan Turing?` — che appartiene
all'estrattore di relazione — veniva dirottata su `_DOMAIN_AFTER_COSA`
(dominio errato `collegato alan turing`). Individuato dal **test esistente**
`backend/tests/test_fase2_knowledge_routing_extended.py`. Dopo la guardia della forma
analitica: **19 passed** (9/9 forme di relazione intatte, incluse
`a cosa/da cosa/di cosa`).

Test aggiunti: `backend/tests/test_knowledge_intent_classifier.py::TestExplanationInterrogativeForms`
(9 casi: elisa, analitica, fronted, plurali, `cosa e dove` negativa, guardia
preposizionale).

## F. POPOLAZIONI DISTINTE (contatori reali, mai alterati)

Acquisizione misurata, prima -> dopo (tutti contatori **read-only**; nessun
contatore riscritto):

| popolazione | significato (producer) | prima | dopo | Delta |
|---|---|---|---|---|
| candidati (dichiarazioni) | `CandidateStore` totale | 251 | 254 | +3 |
| di cui `validated` | `state==validated` | 203 | 206 | +3 |
| KG nodi | grafo | 257 | 261 | +4 |
| KG archi | grafo | 195 | 198 | +3 |
| `signal` | nodi KG **senza** provenienza né verified | 245 | 245 | 0 |
| `acquired` | nodi KG con provenienza, non verified | 9 | 9 | 0 |
| `consolidated` | nodi KG `verified` | 3 | **7** | **+4** |
| nodi con provenienza (`sources`) | nodo `Vantora` | — | 1 | +1 |
| evidenza usata (claim) | vista esperimental VERIFIED | 0 (UNKNOWN) | **3 claim** | +3 |

Nota onesta: i **4 nuovi nodi** sono tutti `verified=True`, quindi **non**
ingrossano `acquired` (resta 9): finiscono in `consolidated` (3->7). Coerente con
la partizione `signal + acquired + consolidated = nodi KG` (`245+9+3=257` ->
`245+9+7=261`). Sono popolazioni **diverse** e restano dichiarate come tali.

## G. REGRESSIONE, DETERMINISMO, GATE1, PROTECTED

**Superficie di routing/dominio** — un processo per modulo, `-p no:randomly`,
`AEON_PERSISTENCE_POLICY=read_only`:

| modulo | esito |
|---|---|
| `test_knowledge_intent_classifier.py` | **27 passed** (18 originali + 9 nuovi) |
| `test_p1_5_knowledge_routing.py` | 9 passed |
| `test_fase2_knowledge_routing_extended.py` | **19 passed** (era 18+1 regressione del mio fix -> corretta) |
| `test_cognitive_pipeline.py` | 10 passed |
| `test_self_queries.py` | 20 passed |
| `test_argumentation_e2e.py` / `test_argumentation_api_e2e.py` | 15 / 4 passed |
| `test_alfabit_knowledge_cycle.py` | 2 passed |
| `test_aeon_acqu_closed.py` | 6 passed |
| `test_autonomous_continuity_verification.py` | 21 passed |
| `test_self_knowledge_state_ranking.py` | 3 passed |
| `test_knowledge_query_service.py` | 15 passed |
| `test_knowledge_summarizer.py` | 20 passed |
| `backend/tests/experimental/test_*.py` | 26 passed (batch G.2) |
| `test_longitudinal_strategy_adaptation.py` | 1 failed, 20 passed |

Unico failure: `test_lsa_02_strategy_evidence_accumulates_naturally` — **pre-
esistente** e **non implicabile**: il test usa query **inglesi** (`What is
Athens?`), mentre il fix tocca solo le forme copulari **italiane**.

1 **ERROR** intermittente di teardown osservato in un batch **non riprodotto in 3
run isolate** = guard P1 ambientale (`[EXTERNAL_WRITER]` su
`backend/data/acos_state.json`, famiglia `p1-isolation-guard-attribution`), non
causato dal fix.

**Determinismo** — classificazione del campione x 6 `PYTHONHASHSEED`
(0/1/42/7/123/999): **1 solo digest `ca4ca29c8d1f92e6`**.

**GATE1** — `backend/state.json`
`b32c9a2ded1df85b934eef5079a2b0d5d25b916becdb6db1ad694fce2e49961e`
(6 469 977 B, mtime 1790804770) e `backend/data/users.json`
`2235e1e970f11f3a94f07944fc4ed6a1a3d4f2f016624df9d116649ddf9a7260` (410 B)
**byte-identici** prima/dopo ogni run. L'epoch-copia e l'epoch pristine restano
anch'essi byte-identici durante la fase `read_only`.

**Protected** — né `core/knowledge_intent_classifier.py` né
`backend/tests/test_knowledge_intent_classifier.py` sono in `PROTECTED_FILES_BASELINE`
-> **nessuna ri-certificazione**. `api/routes/ask.py`, `core/answer/**` intatti.

## H. VERDETTO, LIMITI, PROSSIMO INTERVENTO

**Verdetto: PASS misurato.**

- Catena provata **attraverso un riavvio reale** (processi distinti) sul
  **percorso pubblico reale**: acquisizione (3 candidati validati, KG +4 nodi
  /+3 archi) -> persistenza con provenienza (`sources`) -> ricostruzione dal disco
  (`261/198`, nodo e archi identici) -> recupero della **stessa** conoscenza ->
  risposta dalla KG con provenienza (`knowledge_graph`, `ext=1`).
- **Break reale trovato e corretto**: il routing dell'intento non riconosceva le
  forme parafrastiche della **stessa** domanda -> `memory_only`/`ext=0`, a volte
  risposta degradata. Fix **morfologico generale** (`+32/-4`, un file non
  protetto), con guardia grammaticale; RED/GREEN unitario (2/5 -> 5/5) e A/B di
  runtime sulla stessa epoch.
- **Onestà**: la variante `Vantora, cos'è?` aveva già il contenuto corretto
  pre-fix (solo etichetta/provenienza sbagliate); la variante `che cosa è
  Vantora` era degradata. Entrambe ora sono equivalenti alla primaria.

**Limiti dichiarati (non nascosti).**
- Il finding `claim_order_wallclock_nondeterminism` (§10.2) resta **OPEN** e
  **non** tocca questa catena.
- La contraddizione di strumentazione di `g2_prov.py` (probe temporanea:
  `kg_provenance=null` + `memory_only` per una query la cui HTTP riportava
  `knowledge_graph`) resta **non spiegata**; non necessaria al fix scelto (la
  misura di verità è la risposta HTTP reale). Classificata come probe-da-rifare,
  non come finding di prodotto.
- Il fix non estende la copertura oltre le forme copulari italiane (`cos'è`, `che
  cos'è`, `cosa è`, `che cosa è`, `cosa sono`, forma fronted). Altri idiomi
  («che vuol dire», «definizione di») restano fuori.

**Governance / prossimo intervento (attende GO).**
1. Aggiungere a `quality_matrix.json` la voce del break+fix
   (`paraphrase_routing_copular_forms`, `resolved_fixes`) e la sezione in
   `AGENTS.md`; **non eseguito qui** (vietato da perimetro).
2. Il commit del set pendente (G / G.1 / G.2 / D.2) resta in attesa di GO; in
   questo atto si aggiungono al set `core/knowledge_intent_classifier.py` e
   `backend/tests/test_knowledge_intent_classifier.py`.

## H.bis MATRICE DEI CRITERI DI ACCETTAZIONE (1–10)

| # | criterio | esito | evidenza |
|---|---|---|---|
| 1 | info nuova acquisita via **pipeline reale** (non simulatore) | **SÌ** | `register`/`process` pubblici; `validated=3` |
| 2 | conoscenza **persistente** con **provenienza** | **SÌ** | epoch `state.json` `0048d22a…`; nodo `sources=['document:…']`, archi `validated:<id>` |
| 3 | **ricostruzione dopo riavvio** (processo nuovo) | **SÌ** | fase `reuse`, processo B, KG `261/198` dal disco |
| 4 | recupero della **stessa** conoscenza | **SÌ** | nodo `9ae1f845`, 3 archi, 3 relazioni identiche |
| 5 | risposta **meglio supportata** | **SÌ** | LEG-1 astiene -> LEG-3 risponde dalla KG + provenienza; `UNKNOWN->VERIFIED` 3 claim |
| 6 | fix di un break **dimostrato**, **minimo + generale** | **SÌ** | root cause §C; `+32/-4`, un file non protetto; regola morfologica |
| 7 | nessuna fabbricazione / nessuna soglia abbassata / contatori non alterati | **SÌ** | pristine + negativi astengono; soglie intatte; contatori read-only |
| 8 | popolazioni **distinte** con contatori reali | **SÌ** | tabella §F |
| 9 | determinismo + **GATE1** + nessun protetto toccato | **SÌ** | digest `ca4ca29c…` x 6 seed; canonical/users byte-identici; non in `PROTECTED_FILES_BASELINE` |
| 10 | regressione: **0 nuove** + pre-esistenti provate | **SÌ** | superficie routing verde; `test_lsa_02` pre-esistente (query inglesi) |

**Nessun criterio è PARTIAL.** Un unico evento **ERROR** di teardown è
intermittente e ambientale (non riprodotto in 3 run isolate); è dichiarato come
tale, non dichiarato PASS.
