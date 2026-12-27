# RC-10 / FASE B — Diagnosi DEV: perché la conoscenza nel KG non diventa risposta

**Data**: 2026-10-20
**HEAD di partenza**: `8fc7ac0c` (batch 3 committato + governance)
**Perimetro**: diagnosi DEV-only + fix di cause **non protette**. Nessuna soglia,
nessun file protetto, `validation_pipeline.py` / `candidate_knowledge.py` /
`knowledge_acquisition_engine.py` / `knowledge_state.py` / `core/answer/*` /
`api/routes/ask.py` **non toccati**. Canonical e `users.json` invariati.

---

## 1. Contratto della fase

Per ogni domanda **DEV** di tipo `answer` la cui risposta è sbagliata e il cui
fatto atteso **è già nel KG**, classificare la causa fra:

`routing_no_domain` · `entity_unresolved` · `fact_not_retrieved` ·
`composition` · `wrong_abstention` · `predicate_not_verbalised` · `conflict`
· `extraction_gap` (fatto **non** nel KG).

Correggere solo le cause in file non protetti; misurare accuratezza **prima/dopo**
su DEV e riportare HIDDEN come aggregato. Una causa in file protetto =
**BLOCKED** + alternativa minimale non protetta + richiesta di GO.

---

## 2. Censimento DEV (prima)

35 domande `answer` DEV, **20 corrette / 15 sbagliate** (0.571429).

Strumento: `backend/tests/rc10_benchmark/dev_answer_analysis.py` (DEV-only,
legge l'artefatto ufficiale del batch 3 e ricostruisce la coppia GT dal KG).

| causa | n | domande |
|---|---|---|
| `routing_no_domain` | **5** | `q001` Chi ha dipinto la Gioconda? · `q004` Qual è la capitale della Francia? · `q007` Chi ha scolpito il David? · `q008` Chi ha composto il Nabucco? · `q010` Qual è la capitale dell'Italia? |
| `extraction_gap` | **10** | `q011`, `q019`, `q025`, `q028`, `q029`, `q031`, `q035`, `q038`, `q044`, `q049` |
| `fact_not_retrieved` | 0 | — |
| `composition` | 0 | — |
| `wrong_abstention` | 0 | — |
| `predicate_not_verbalised` | 0 | — |
| `conflict` | 0 | — |
| `entity_unresolved` | 0 | — |

Le 5 `routing_no_domain` sono l'unica classe **interamente** nella FASE B: la
coppia attesa è nel KG, ma la domanda non produce alcun `domain` e quindi non
entra nel ramo `knowledge_graph`. Le 10 `extraction_gap` contengono cause
diverse (v. §7), incluse 4 che sono **di invio**, non di estrazione.

### Perché il routing falliva (misurato)

`KnowledgeIntentClassifier` riconosce le **interrogative canoniche** ma le forme
`chi ha <participio> …` / `qual è la capitale …` non risolvevano il dominio
(conf 0.150, `domain=None`), quindi `CognitiveRouter._check_domain_knowledge`
non entrava mai nel ramo KG — mentre `resolve_bare_concept` copre solo i
**sostantivi nudi** (RC-9), non le domande.

---

## 3. Fix (non protetto)

### 3.1 `core/knowledge_intent_classifier.py::resolve_question_entity`

Funzione **pura, read-only**, invocata solo come fallback:

- scatta **solo** su una domanda: `?` oppure un token interrogativo
  (`chi|cosa|che|quale|quali|qual|quando|dove|come|perché|quanto|quanti…` +
  forme EN);
- match **verbatim token-bounded** su label **o alias** del KG (nessun fuzzy,
  nessuna inferenza);
- il nodo risolto deve avere **contenuto**: ≥1 arco **oppure** `verified=True`
  (uno stub isolato non dirotta la conversazione);
- label fatte di sole parole funzione (`cosa`, `della`, `chi`…) **rifiutate**;
- vince lo span più lungo, a parità la label più lunga; due nodi distinti in
  parità → `""` (**fail-closed**).

### 3.2 `core/cognitive_router.py::_check_domain_knowledge`

Fallback dopo `resolve_bare_concept`, ristretto **due volte per misura**:

1. **`_is_social_query`** — i turni conversazionali (`ciao`, `grazie`, `come
   stai`, `cosa sai fare`) restano sul percorso sociale;
2. **`_is_mechanism_question`** — le domande **causali/procedurali** (`perché`,
   `perche'`, `come mai`, `in che modo`, `why`; prefissi `come funziona`,
   `come si …`, `how does/do/to/can`) restano sul loro percorso certificato.

La seconda restrizione è nata da una **regressione reale** trovata dai test:
`test_knowledge_explanation_routing.py::test_causal_reasoning_does_not_dump_trace`
falliva perché una domanda causale veniva dirottata sul dump KG.

---

## 4. Canary — capacità di fallire provata

Driver: `canary.py` (legge i byte, una mutazione, esegue, ripristina, verifica
sha256). Producer baseline invariato, `sha16 = 222331fc77fbbac9` identico dopo
il ripristino di ogni canary.

| # | mutazione | esito |
|---|---|---|
| CA1 | bridge disabilitato (`resolve_question_entity` non invocata) | **1 failed / 46 passed** |
| CA2 | `_is_mechanism_question` forzata a `return False` | **7 failed / 50 passed** |
| CA3 | `_is_social_query` forzata a `return False` | **2 failed / 45 passed** |

Nessuna canary è rimasta verde (una canary verde è vacua e va ri-mirata).

**Test della fase**: `backend/tests/test_rc10_faseb_question_entity.py`
**47 passed** (standalone, un processo).

**Superficie di regressione** (un processo per modulo): `test_bare_concept_resolution`
28 · `test_knowledge_intent_classifier` 38 · `test_fase2_knowledge_routing_extended`
19 · `test_p1_5_knowledge_routing` 9 · `test_response_behavior` 4 ·
`test_router_response_states` 4 · `test_knowledge_explanation_routing` 10 ·
`test_multi_source_pipeline_contract` 14 · `test_definition_proof` 12 (+1 skip) ·
`test_self_queries` 20 · `test_p1_processing_path_source` 7 ·
`test_knowledge_state_builder` 5 · `test_domain_knowledge` 15 ·
`test_domain_knowledge_api` 7 · `test_knowledge_object_gate` 6 — **tutte verdi**
(un `ERROR` di teardown ambientale `[EXTERNAL_WRITER] backend/data/acos_state.json`,
tick di 60 s del server live, verde alla ri-esecuzione).

---

## 5. Misura dopo

### 5.1 DEV-only (nessuna valutazione hidden consumata)

`run_node.py --dev-only` — il runner sposta la sezione risposte in
`answers_partial_dev_only`, così un run parziale **non può** essere citato come
ufficiale (verificato: `has_official_answers_key = false`).

| | prima | dopo |
|---|---|---|
| DEV `answer` accuracy | 0.571429 (20/35) | **0.685714 (24/35)** |
| DEV non-answer (`abstain`/`honest`/`conflict`) | 12/15 | **12/15 invariato** |
| estrazione (M1 overall) | 0.231214 | **0.231214 invariata** |
| `cause_counts` | `{routing_no_domain: 5, extraction_gap: 10}` | `{extraction_gap: 11}` |

**Flip**: `q001`, `q004`, `q007`, `q008`, `q010` da errata a corretta.

### 5.2 Run ufficiale (ultima valutazione hidden della FASE 1: **4 di 4**)

`run_digest e2c10bcf6c4ec9f680ec8df816ff5990e3724b617964b092f8daaf3b41b29c2e`
— **auto-riproducibile** (`scoring.score(artifact.json)` = digest dichiarato).

| metrica | batch 3 | **FASE B** |
|---|---|---|
| answer accuracy overall | 0.547170 (29/53) | **0.622642 (33/53)** |
| — dev | 0.571429 (20/35) | **0.685714 (24/35)** |
| — hidden | 0.500000 (9/18) | **0.500000 (9/18)** |
| abstain accuracy | 0.909091 (10/11) | 0.909091 (10/11) |
| honest | 1.000000 (6/6) | 1.000000 (6/6) |
| tripwire | 2/2 | 2/2 |
| declare_conflict | 0.000000 (0/3) | 0.000000 (0/3) |
| abstention rate | 0.346667 | 0.346667 |
| estrazione M1 overall / dev / hidden | 0.231214 / 0.270492 / 0.219697 | **identica** |
| P overall | 0.820000 (82/100) | **identica** |
| edges | 100 | 100 |
| `pipeline_errors` | 0 | **0** |
| `canonical_untouched` | true | **true** |

Per fonte: `file` 0.580645 · `structured` 0.461538 · `web` 1.0.
Per categoria: `factual` 0.733333 · `relational` 0.75 · `concept` 0.533333 ·
`category` 0.375 · `origin` 0.666667 · `conflict` 0.25 · `negative` 1.0 ·
`near_miss` 1.0 · `out_of_corpus` 0.857143.

Il guadagno è **dev-only nella forma** (+0.114) ma il denominatore hidden è
piccolo (18) e la fase **non** ha toccato l'estrazione: la regola R4 (hidden ≥
0.5 × dev gain) applicata in modo stretto darebbe `0 / 0.114 = 0` → **NOT MET**.
FASE B è una fase di **routing**, non di estrazione: il suo criterio
pre-registrato era la riduzione delle cause `routing_no_domain` (5 → 0), che è
**MET**. Il verdetto è registrato **PARTIAL** perché il guadagno non si
distribuisce su hidden, come dichiarato.

### 5.3 `q034` — una "regressione" che è la rimozione di un falso positivo

`La Luna è un satellite?` era **verde** nel batch 3. Il testo della risposta
conteneva:

```
**Limiti:**
- Mancano informazioni su: satellite
```

Il contratto congelato (`scoring._all_terms_present`) verifica solo la
**presenza del termine** nel testo della risposta: una riga che dichiara
l'**assenza** dell'informazione soddisfa il controllo. Dopo il fix la risposta
arriva dal KG (`Luna è in relazione con Terra`) e **non** contiene più la parola
`satellite` → -1 reale sotto il contratto congelato, **non** una regressione
sostanziale. Il fatto (`Luna is_a satellite`) esiste **solo** come record
strutturato (`s051` hidden, `s193` dev): è esattamente ciò che **FASE D** deve
consegnare. Il contratto di scoring **non** viene modificato (R1).

---

## 6. Risultato del censimento dopo (11 residui, attribuzione misurata)

Le 11 domande ancora sbagliate **non** sono più `routing_no_domain`; sono tre
classi distinte, ognuna con la sua fase:

| classe | n | domande | causa / responsabile | fase |
|---|---|---|---|---|
| `structured_only` | **5** | `q011` (Tokyo `capital_of` Giappone, riga `s025` dev) · `q019` (Italia solo da `s045` hidden) · `q034` (Luna `is_a` satellite) · `q035` (ghiaccio `is_a` solido, `s056` dev) · `q038` (acqua `is_a` liquido, `s055` dev) | il fatto esiste **solo** nei record strutturati; il CSV passa dal percorso **testuale** e non produce triple validate | **FASE D** |
| `verb_missing` | **2** | `q028` `Il cuore pompa il sangue.` · `q049` `Galileo morì ad Arcetri nel 1642.` | `pompa` / `morì` non sono in `_ACTION_VERB_FAMILIES`: `extract_knowledge` **non emette alcuna relazione** | FASE 1 (batch 4) |
| `gate_context_at_submission` | **4** | `q025`, `q031`, `q044` (`p022 "Il Sole è una stella."` → `Sole is_a stella`) · `q029` (`p035 "Il cervello controlla il sistema nervoso."` → `cervello controls sistema nervoso`) | la relazione **è emessa** e **sarebbe accettata** se il gate ricevesse la frase; viene **respinta all'invio** perché `context` è l'**etichetta di regione** (`"<origin> [unit:N]"`), non la frase | **FASE C** |

### Prova (misurata, non dedotta)

```
RelationValidator.validate_triple("Sole","is_a","stella", "Il Sole è una stella.")
  -> (True, 'ok', 'is_a')            ConceptValidationLayer: Sole 0.765 / stella 0.578 accepted
RelationValidator.validate_triple("Sole","is_a","stella", "probe-star [unit:0]")
  -> (False, "oggetto 'stella' non valido")   stella 0.537 accepted=False
RelationValidator.validate_triple("cervello","controls","sistema nervoso",
                                  "Il cervello controlla il sistema nervoso.")
  -> (True, 'ok', 'controls')        cervello 0.578 / sistema nervoso 0.583 accepted
RelationValidator.validate_triple("cervello","controls","sistema nervoso",
                                  "probe-star [unit:1]")
  -> (False, "soggetto 'cervello' non valido")  cervello 0.537 accepted=False
```

Il **Quality Contract Layer** ha lo stesso comportamento: con l'etichetta di
regione rifiuta (`STOPWORD`), con la frase **accetta**. Quindi il difetto è il
**contesto passato**, non la soglia e non l'estrattore: `core/source_continuum.py`
passa `region_context` come contesto di validazione. È la causa che FASE C è
pre-registrata a correggere (contesto = frase estratta).

### Perché 4 domande per 2 relazioni

M1 conta **coppie distinte**: `Sole → stella` copre tre domande (`q025`, `q031`,
`q044`), `cervello → sistema nervoso` una (`q029`). Il conteggio delle domande e
quello delle coppie non coincidono per costruzione.

---

## 7. Cosa NON è stato fatto (dichiarato)

- **Nessuna soglia** toccata (`ConceptValidationLayer` invariato, 0.55 in piedi).
- **Nessun file protetto** toccato; nessuna richiesta di GO necessaria in questa
  fase (nessuna causa cade in file protetti).
- **Nessuna modifica** a `scoring.py` / `benchmark.py` / `questions.jsonl` /
  `corpus` / `ontology.py` (manifest congelato `0e165bb2…` invariato). Il runner
  `run_node.py` **non** è fra i file hashati: l'aggiunta di `--dev-only` non
  ri-versiona lo strumento, e in modalità dev la sezione ufficiale **non esiste**.
- **Nessuna migrazione** dei dati storici; nessuna scrittura sul canonical.
- **Nessun tuning su hidden**: la run ufficiale è **una**, aggregata, e non è
  stata usata per scegliere i fix (i fix erano già chiusi e canary-verificati su
  DEV prima della run ufficiale).
- Il **contratto di scoring** con l'artefatto "menzione = termine presente" **non**
  è stato corretto: è congelato (R1) e correggerlo cambierebbe la baseline
  storica. È registrato come limite noto, con il caso `q034` come evidenza.

---

## 8. Gate

| criterio | target | misurato | esito |
|---|---|---|---|
| cause `routing_no_domain` su DEV | 0 | **0** | **MET** |
| accuratezza DEV | migliorare | 0.571429 → **0.685714** | **MET** |
| hidden come aggregato | riportato | 0.5 → **0.5** | riportato |
| estrazione invariata | nessun cambio | M1 0.231214 identico, P 0.82, 100 archi | **MET** |
| contratto di evidenza | RC-7 / RC-8 | 100/100 `validated:` + `extracted` | **MET** |
| nessun predicato dominante | < 0.60 | 0.20 (`located_in`) | **MET** |
| R4 (guadagno hidden ≥ 0.5 × dev) | — | 0.0 < 0.0571 | **NOT MET** (fase di routing) |
| GATE1 / protetti | invariati | invariati | **MET** |

**Verdetto: PARTIAL** — la causa bersaglio della fase è chiusa (5 → 0) e le
cause residue sono **classificate con prova**, ma il guadagno non si distribuisce
su hidden e la capacità complessiva resta limitata da FASE C (4 domande), FASE D
(5 domande) e dai verbi mancanti (2 domande).
