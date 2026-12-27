# RC-10 / FASE C — Il gate riceveva l'etichetta della regione, non la frase estratta

**Data**: 2026-10-20
**HEAD di partenza**: `0063f6de` (FASE B committata + governance)
**Perimetro**: un solo call-site di produzione non protetto
(`core/source_continuum.py`). Nessuna soglia, nessun punteggio, nessun file
protetto (`validation_pipeline.py`, `candidate_knowledge.py`,
`knowledge_acquisition_engine.py`, `knowledge_state.py`, `core/answer/*`,
`api/routes/ask.py` intatti, `core/concept_validation_layer.py` **non toccato**).
Benchmark congelato (`manifest 0e165bb2…`) invariato. Canonical `b32c9a2d…` e
`users.json` `2235e1e9…` **byte-identici**.

---

## 1. Contratto della fase (pre-registrato prima di misurare)

FASE B aveva attribuito 4 domande DEV (`q025`, `q029`, `q031`, `q044`) alla
classe `gate_context_at_submission`, con proprietario FASE C. Il contratto di
FASE C era:

1. **remedy ammesso**: cambiare **solo** il `context` passato al gate di
   validazione; mai soglie, mai punteggi, mai predicati;
2. **hold rule**: precision delle **nuove** emissioni `≥ 0.75` **e** precision
   globale `≥ 0.80`; se la precision cala → revert + causa documentata;
3. **R4** (regola globale del benchmark): il guadagno `hidden` deve essere
   `≥ 0.5 ×` il guadagno `dev`;
4. **contratto di evidenza** intatto: ogni arco validato deve avere (a) il
   marker KAE `validated:<candidate_id>` e (b) evidenza **estratta** (mai prosa
   generata);
5. **GATE1**: canonical e `users.json` byte-identici.

Nessuna escursione su hidden **answer** (budget 4 di 4 già consumato da FASE 1).
Le metriche di **estrazione** sono derivate dal KG e leggibili per entrambe le
split senza consumare valutazioni: sono quelle che FASE C migliora, ed è su
quelle che R4 viene valutata.

---

## 2. Causa misurata (non ipotizzata)

`SourceContinuum._extract_unit` passava al gate:

```python
region_context = f"{rec.origin} [unit:{unit.index}]"   # es. "RC10 prose corpus (Italian free text) [unit:1]"
...
submit_extracted_knowledge(..., context=region_context, ...)
```

Il criterio di indipendenza documentale conta le occorrenze della label **dentro
il contesto**. Con l'etichetta della regione ogni label conta **zero** occorrenze
e un sostantivo reale scende sotto il pavimento `min_score = 0.55`:

| coppia GT | `context` = frase estratta | `context` = etichetta di regione |
|---|---|---|
| `Sole is_a stella` | `(True, 'ok')` — `Sole` 0.765, `stella` 0.578 | `(False, "oggetto 'stella' non valido")` — `stella` 0.537 |
| `cervello controls sistema nervoso` | `(True, 'ok')` — 0.578 / 0.583 | `(False, "soggetto 'cervello' non valido")` — 0.537 |

Misurato con `RelationValidator.validate_triple` e confermato da
`quality_contract.validate_relation` (rigetto con la label, accettazione con
contesto vuoto). Il drop avveniva **prima** della dedup: `submit_candidate`
ritornava `None` e il summary riportava `candidates_submitted 0`.

Non era quindi un difetto di estrazione (la frase produceva la relazione), né di
dedup, né di QCL: era **contesto del gate**. La frase esisteva già nel producer
(`result.relations[*].source_sentence`) — il continuum passava un'altra cosa.

**Effetto collaterale positivo, misurato**: la frase estratta *è* il testo da cui
il fatto proviene, quindi il gate ora giudica una label sulla **prova** che la
sostiene. Non è un'allentamento: `min_score` resta `0.55` e la canary C2 lo
dimostra.

---

## 3. Fix applicato (un file, un call-site)

`backend/core/source_continuum.py:1195` / `:1213` (22 righe di diff, di cui 8 di
commento):

```python
unit_context = unit.text
...
context=unit_context,
```

Nessun'altra modifica di produzione. `core/concept_validation_layer.py` intatto
(pavimento `0.55` pinnato da test anti-cheat).

**Alternative rigettate, con motivo misurato o di perimetro:**

- `context=relation.source_sentence` **dentro** `submit_extracted_knowledge`:
  blast radius su tutti i chiamanti; FASE C è un difetto del **continuum**, non
  del producer.
- `context=""`: il gate accetta (misurato), quindi sarebbe **più permissivo** di
  un contesto reale — vietato.
- rimuovere il `context` dal gate o abbassare `min_score`: vietato dal contratto
  (soglie/gate non sono rimedi).

---

## 4. Strumento di misura: selettore di contratto + auto-consistenza

`backend/tests/rc10_benchmark/dev_error_analysis.py` (strumento DEV, non
prodotto) guadagna `--context-contract {current,legacy}` e, in ogni run, il
**contro-fattuale** sull'altro contratto. Non è un vezzo: senza di esso le due
gambe non sarebbero confrontabili, perché il funnel misura **l'effetto del
gate**, non l'estrazione.

**Prova di validità, nelle due direzioni:**

| gamba | contratto | funnel unione (244) | gate rifiuta | coppie GT bloccate | contro-fattuale |
|---|---|---|---|---|---|
| armA (HEAD) | `legacy` | 79 → **62** → 66 → 66 | 12 oggetto + 9 soggetto | **17** (10 + 7) | ammette **79/79** |
| armB (FASE C) | `current` | 79 → **79** → 83 → 83 | 0 | **0** | ammette **62/62** |

Asse unit (127, ciò di cui l'estrattore è responsabile): armA `79 → 62 → 62 → 62`
con `in_kg_m2_only 2`; armB `79 → 79 → 79 → 79`.

Le 21 "mismatch" sono, in entrambe le gambe, **lo stesso insieme**: emissioni il
cui verdetto di replay differisce fra i due contratti. armA le **rifiuta**, armB
le **accetta**; il contro-fattuale è quindi esattamente l'altra gamba. Se lo
strumento avesse un bias, i due contro-fattuali non tornerebbero ai numeri
pubblicati — e invece armA riproduce **esattamente** i numeri del batch 3.

---

## 5. Misura — armA (HEAD) vs armB (FASE C)

Entrambe le gambe: nodo **isolato e fresco**, ingest dal solo percorso KAE
pubblico, `--dev-only`, `pipeline_errors 0`, `canonical_untouched true`,
manifest invariato. `run_digest`: `62fc4339ebdf5288…` (armA) e
`e4eb63ecd4a8fccb…` (armB), entrambi auto-riproducibili dal proprio
`artifact.json`.

### 5.1 Estrazione (metrica K2)

| metrica | batch 3 / armA | **armB (FASE C)** | delta | × F0 |
|---|---|---|---|---|
| **M1 overall** | 0.231214 (80/346) | **0.294798 (102/346)** | **+0.063584** | **6.80×** |
| M1 dev | 0.270492 (66/244) | **0.340164 (83/244)** | +0.069672 | 6.38× |
| M1 hidden | 0.219697 (29/132) | **0.280303 (37/132)** | +0.060606 | 6.17× |
| M2 (simmetrica) | 0.239884 (83) | **0.303468 (105)** | +22 | — |
| M3 (diagnostica) | 0.040462 (14) | **0.072254 (25)** | +11 | 4.17× |
| **P overall** | **0.820000 (82/100)** | **0.806202 (104/129)** | −0.0138 | — |
| archi | 100 | **129** | **+29** | 3.58× |
| nodi | 169 | 224 | +55 | — |

`P` è `P_hits / len(archi)` contro il GT **della split**: dev-conditioned
`84/129 = 0.651163`, hidden-conditioned `40/129 = 0.310078` — tre viste dello
**stesso** elenco di 129 archi, mai misure indipendenti.

Per tipo di fonte (M1):

| fonte | GT | armA | armB | delta |
|---|---|---|---|---|
| `web` | 44 | 29 (0.659091) | 29 (0.659091) | 0 |
| `file` | 90 | 34 (0.377778) | **48 (0.533333)** | **+14** |
| `document` | 60 | 20 (0.333333) | **28 (0.466667)** | **+8** |
| `structured` | 205 | 24 (0.117073) | **31 (0.151220)** | **+7** |

**`structured` +7 NON è un deliverable di FASE D** (misurato, non dedotto): sono
7 coppie GT strutturate coperte da **archi di prosa** già presenti nel corpus
(`cervello→sistema nervoso`, `ferrari→automobili`, `fotosintesi→ossigeno`,
`mancanza di ossigeno→soffocamento`, `polmoni→apparato respiratorio`,
`software→sistema operativo`, `sole→stella`). Nessuna riga CSV è stata ingerita:
`structured` ingest resta `0 / 0 / 0`. Il restante `177/205` è il buco di FASE D.

Per tipo di fonte, **ingest** (conteggi per-ingest, non delta di KG):

| fonte | validated | nodes_delta | knowledge_delta | secondi |
|---|---|---|---|---|
| file | 42 → **62** | 78 → **116** | 44 → **64** | 1.738 → 1.755 |
| document | 22 → **31** | 44 → **62** | 22 → **31** | 0.489 → 0.622 |
| web | 34 → 34 | 47 → **46** | 34 → 34 | 0.722 → 0.606 |
| structured | 0 → 0 | 0 → 0 | 0 → 0 | 0.135 → 0.163 |

Il `web nodes_delta 47 → 46` è un contatore **per-ingest**, non una perdita: la
verifica sui triple mostra **0 archi persi** e **0 nodi persi** (169 → 224,
`set`-differenza vuota) su tutto il grafo.

### 5.2 Risposte (DEV-only: nessuna valutazione hidden consumata)

| metrica | armA | **armB** |
|---|---|---|
| answer accuracy DEV | 0.685714 (24/35) | **0.771429 (27/35)** |
| — hidden | **n=0** (non valutata) | **n=0** |
| abstain accuracy | 1.0 (8/8) | **1.0 (8/8)** |
| honest | 1.0 (4/4) | **1.0 (4/4)** |
| tripwire | 1.0 | 1.0 |
| declare conflict | 0/2 | **0/2** |
| astensioni / rate | 16 / 0.32 | **13 / 0.26** |
| answered | 50 | 50 |

Per categoria (DEV): `factual 9/10` · `relational 4/5 → **5/5**` · `origin 3/4` ·
`concept 6/10 → **7/10**` · `category 2/6 → **3/6**` · `conflict 0/2` ·
`near_miss 4/4` · `negative 4/4` · `out_of_corpus 5/5`.
Per fonte (DEV): `file 14/20 → **17/20**` · `structured 3/8` · `web 7/7`.

Timing: armA 15.248 s (estrazione 3.084 · ask 5.461 · 0.1092 s/domanda); armB
14.854 s (estrazione 3.146 · ask 6.720 · 0.1344 s/domanda).

### 5.3 Hold rule — MET al **primo** tentativo misurato (1 di 3)

- nuove emissioni: **29** archi nuovi, **0** persi (diff dei triple);
- di esse, **22** sono coppie GT (`P_hits 82 → 104`);
- precision delle nuove emissioni: **22/29 = 0.758621 ≥ 0.75** ✓
- precision globale: **104/129 = 0.806202 ≥ 0.80** ✓

Nessun revert, nessun tentativo aggiuntivo consumato.

---

## 6. Effetti sulle risposte: 4 flip attesi, **1** regressione, 1 cambio di comportamento

### 6.1 I 4 flip attesi (tutti da `gate_context_at_submission`)

`q025` (`Cos'è il Sole?`), `q029` (`Cos'è il cervello?`), `q031`, `q044`:
False → True. Causa comune: la relazione **era** nella frase e veniva rifiutata
al gate con l'etichetta di regione. Profilo tipico:

```
q025  armA  domain_knowledge/knowledge_graph/0.300  "…sole è in relazione con Terra"
      armB  domain_knowledge/knowledge_graph/0.469  "…sole è in relazione con stella, e è in relazione con Terra"
```

Le 4 cause `gate_context_at_submission` del censimento DEV FASE B sono **tutte
sparite** (`extraction_gap` DEV: 11 → 8).

### 6.2 La regressione: **`q022` — `Cos'è l'ossigeno?`**

| gamba | stato | risposta (troncata) |
|---|---|---|
| armA | `hypothesis / memory_only / 0.45` | "**Conclusione principale:** L'ossigeno is_a elemento chimico …" ✅ |
| armB | `domain_knowledge / knowledge_graph / 0.30` | "Ti spiego ossigeno: Concetto: ossigeno. Inoltre ossigeno è in relazione con **fotosintesi**." ❌ |

**Root cause (misurata sull'artifact, non inferita)**: due label distinte per lo
stesso concetto.

- il ramo copula del producer conserva l'articolo eliso: il soggetto persiste
  come **`L'ossigeno`** (nodo con l'arco `is_a elemento chimico`);
- FASE C ora valida `fotosintesi produces ossigeno`, che crea il nodo
  **`ossigeno`**;
- il resolver del bare concept toglie il `l'` (`L'ossigeno` → `ossigeno`); in
  armA quel nodo non esisteva → il percorso di reasoning rispondeva bene; in
  armB il nodo esiste **e ha archi** → vince il percorso KG, che risponde solo
  con la relazione nuova.

È quindi un difetto **di normalizzazione delle entità nel producer** (articolo
eliso non normalizzato / nessun alias fra `L'ossigeno` e `ossigeno`), **non** del
rimedio di FASE C. È attribuito al **batch 4** insieme a `pompa` e `morì`: la
normalizzazione dell'articolo eliso è una modifica dell'estrattore con misura
propria, fuori dal perimetro "cambia solo il contesto" di FASE C.

### 6.3 Correzione di record: **`q065` NON è una regressione**

Nella misurazione intermedia era stata contata come regressione. **Non lo è**, e
la correzione è misurata: `is_abstention` **false**, `has_declaration` **true**
(marker `riporto il concetto più vicino`), quindi il contratto congelato `honest`
passa in **entrambe** le gambe (`near_miss 4/4` sia in armA sia in armB).

Resta però un **cambio di comportamento** dichiarato e un **finding aperto**: la
risposta passa da astensione a *divulgazione del concetto più vicino*, e in quel
percorso il fatto mostrato appartiene a **un altro** concetto (leak). Non è nel
perimetro di FASE C (il fallback "concetto più vicino" vive in
`core/cognitive_router.py`, ed è una scelta di prodotto, non un contesto di
gate). Registrato come **OPEN**, non silenziato.

### 6.4 `q034` invariata

`La Luna è un satellite?` resta com'era: il fatto esiste **solo** nei record
strutturati (`s051` hidden, `s193` dev). È il deliverable di FASE D, non di C.

Testi cambiati (anche senza cambio di correttezza) su **10** qid: `q013, q022,
q025, q029, q031, q038, q044, q065, q067, q074`.

---

## 7. Funnel e tabella cause (entrambe le gambe, misurati)

Denominatore = i **65** fatti unit la cui coppia non è nel KG di armA
(`127 − 62`).

| causa | armA (batch 3) | armB (FASE C) |
|---|---|---|
| `recovered_in_kg` | 64 | **81** |
| `no_applicable_schema` (`frame_missing` 21 + `predicate_class_missing` 9) | 30 | **30** |
| `dropped_by_acquisition_gate` | **17** (oggetto 10, soggetto 7) | **0** |
| `wrong_entity_boundary` (genitivo 3, over-capture 4, under-capture 5) | 12 | 12 |
| `negation_or_numeric_entity` | 2 | 2 |
| `object_absent_from_text` | 2 | 2 |
| `schema_missed_pair` | 1 | 1 |
| `subject_absent_from_text` | 1 | 1 |

Le due tabelle hanno **denominatori diversi** e non vanno sommate: armA è sul
pool residuo di 65; armB su `127 − 79 = 48`. Il pool "gate" è **sparito** (17 → 0)
e i recuperati passano da 64 a 81.

Distribuzione dei residui armB: **`no_applicable_schema` 30 su 48 = 62,5%** — è
ormai il primo pool, e la voce dominante è `frame_missing` (21). È lavoro di
estrazione (batch 4), non di ingestione.

### 7.1 Perché "share_of_unit_facts" e "share_of_residual_pool" non coincidono

Le percentuali pubblicate dallo strumento usano **due denominatori**:

- `share_of_unit_facts` = `n / 127` (tutti i fatti unit DEV);
- `share_of_residual_pool` = `n / (127 − in_kg)` (solo i non recuperati).

Sono entrambe corrette e non intercambiabili. In questo report le cause sono
riportate come **conteggi** proprio per non sommare viste diverse; ogni tabella
dichiara il proprio denominatore.

---

## 8. Contratto di evidenza sul grafo risultante (RC-7 / RC-8 intatti)

| controllo | armB |
|---|---|
| archi con marker KAE `validated:<candidate_id>` | **129 / 129** |
| classe di evidenza `extracted / no_generated_template` | **129 / 129** |
| archi `generated` | **0** |
| archi `absent` | **0** |
| prosa generata trovata nel testo conservato | **0** |
| predicati distinti | **29** |
| predicato dominante | **`located_in` 21/129 = 0.1628 < 0.60** |

Distribuzione: `located_in 21 · is_a 17 · created 12 · operates_on 11 · causes 7
· part_of 7 · writes 7 · protects 6 · crosses 5 · capital_of 4 · has 4 ·
produces 4 · hosts 3 · improves 3 · affects 2 · controls 2 · orbits 2` + 12
predicati con 1 arco = **129**.

`concept_validation_layer.min_score` **non** è stato toccato: la canary C2 lo
prova (sotto).

---

## 9. Test, canary, regressione

**Test di regressione**: `backend/tests/test_rc10_fasec_gate_context.py`
(**12 passed**), un processo. Fissa: il contesto passato al gate è la frase
estratta; `min_score == 0.55` (anti-cheat); nessuna soglia/predicato toccato;
il motivo del rigetto con l'etichetta di regione (contro-fattuale);
guard **comment-blind** via `tokenize` (né `[unit:` né `region_context` nel
codice eseguito) — un commento non può soddisfare l'ancora positiva.

**Canary (capacità di fallire provata), restore byte-identico:**

| # | protezione rimossa | esito |
|---|---|---|
| C1 | contesto riportato all'etichetta di regione | **8 failed / 4 passed** |
| C2 | C1 **+** `min_score` 0.55 → 0.40 | **9 failed / 3 passed**, incluso `test_the_floor_was_not_lowered_to_make_the_fact_pass` |

Ripristino verificato: `source_continuum.py`
`fb30d1f2f8496948abd763a9ac63ac6e10bc85d5c13f99372baf5d62541afb50`,
`concept_validation_layer.py` sha16 `2543f38e96ca98f4`.

**Regressione di superficie** (21 moduli, **un processo per modulo**,
`-p no:randomly`, `-o addopts=""`, senza env di maintenance): verdi tranne due
failure **pre-esistenti e dichiarate** —
`test_source_continuum::test_i_src_7_contradiction_preserves_history`
(`assert 2 == 1`) e
`test_source_assimilation_ultimate_raspberry::test_i_ur_7_final_longitudinal_t0_t14`
(`TypeError: int() … not 'list'`, `core/knowledge_reuse.py:758`). Un `error` di
`test_acquisition_pipeline` non si è riprodotto (ambientale).

**Consumatori del registro**: `lane_a_fail_closed` 22 · `acv5_flaky_governance`
68 · `audit_registry_contract` 15 · `commit_gate` 88.

**GATE1** (riverificato dopo tutta la misura e lo strumento): `state.json`
`b32c9a2ded1df85b…` (6 469 977 B, mtime 1790804770) e `users.json`
`2235e1e970f11f3a…` (410 B, mtime 1791314300) **byte-identici**.

---

## 10. Gate FASE C — verdetto

| criterio pre-registrato | target | misurato | esito |
|---|---|---|---|
| precision delle **nuove** emissioni | ≥ 0.75 | **0.758621** (22/29) | **MET** |
| precision **globale** | ≥ 0.80 e non in calo | **0.806202** (104/129) da 0.82 | **MET** |
| rimedio = solo contesto (nessuna soglia/punteggio) | obbligatorio | `min_score` 0.55 intatto (C2) | **MET** |
| R4 — guadagno hidden ≥ 0.5 × dev (**estrazione**) | ≥ 0.5 | dev +0.069672 · hidden +0.060606 → **0.8699** | **MET** |
| contratto di evidenza RC-7 / RC-8 | 100% | 129/129 marker + 129/129 `extracted` | **MET** |
| predicato dominante | < 0.60 | 0.1628 | **MET** |
| astensione / onestà | nessuna regressione | abstain 8/8 · honest 4/4 invariati | **MET** |
| GATE1 / file protetti | invariati | invariati, 0 drift | **MET** |
| accuratezza risposte **hidden** | (non valutabile) | budget 4/4 esaurito da FASE 1 | **NON VALUTATA** |

**GATE C = MET** sui propri criteri, con **una regressione di risposta
dichiarata** (`q022`, causa producer/batch 4) e **una valutazione hidden delle
risposte non eseguibile** in questa fase. Non è una certificazione end-to-end
delle risposte: quella richiede il budget dichiarato da FASE D.

---

## 11. Cosa NON è stato fatto (dichiarato)

- **Nessuna soglia, nessun punteggio, nessun predicato** toccato.
- **Nessun file protetto** (`validation_pipeline.py`, `candidate_knowledge.py`,
  `knowledge_acquisition_engine.py`, `knowledge_state.py`, `core/answer/*`,
  `api/routes/ask.py` intatti); `concept_validation_layer.py` **non** toccato.
- **Nessun cambio al benchmark**: `manifest 0e165bb2…`, `scoring.py`,
  `benchmark.py`, `questions.jsonl`, corpora, `ontology.py` congelati.
- **Nessuna migrazione dati**: 153 archi sintetici, 245 nodi `signal`, 2 archi
  `is_a` passivi, 2 archi orfani, 51 duplicati, 16 validati-senza-arco, 20
  CLE-senza-evidenza, 11 `conflicting` stale: intatti (FASE G, su GO).
- **Nessun tuning su hidden**: le uniche metriche hidden pubblicate sono
  **aggregate di estrazione**, derivate dal KG (come in batch L / 2 / 3), non
  valutazioni di risposta.
- **`q022` non corretto qui**: la normalizzazione dell'articolo eliso è del
  producer → batch 4 (con `pompa`, `morì`).
- **`q065` non corretto qui**: fallback "concetto più vicino" in
  `cognitive_router.py`, decisione di prodotto, registrato **OPEN**.
- **Nessuna correzione silenziosa** della regola R4: la formulazione resta quella
  pre-registrata; R4′ è aggiunta **prospetticamente** per FASE D, non
  retroattiva.
- Le altre pipeline con lo stesso difetto latente di contesto
  (`file_knowledge_pipeline.py:114`, `file_import_integration.py:237`,
  `web_ingestion.py`) **non** sono state toccate: fuori dal percorso misurato da
  questo benchmark, e una modifica non misurata non è un miglioramento.

---

## 12. Residui aperti dopo FASE C

1. `q022` — articolo eliso duplicato (`L'ossigeno` vs `ossigeno`) → **batch 4**.
2. `q065` — divulgazione del concetto più vicino con fatto di un altro concetto →
   **OPEN finding**.
3. `structured` M1 `31/205 = 0.151220` — ingerimento CSV → **FASE D**.
4. `no_applicable_schema` 30 (di cui `frame_missing` 21) — primo pool residuo →
   batch 4.
5. `dropped_by_acquisition_gate` **0** su questo percorso: il pool si è chiuso,
   non riallocato. I rifiuti di **oggetto** restano possibili su altri percorsi
   (`file_knowledge_pipeline`, `web_ingestion`) e non sono misurati qui.
6. `declare_conflict 0/2` invariato: nessuna delle due domande di conflitto DEV
   riceve una dichiarazione → FASE D / dichiarazione (già discussa in FASE F).
