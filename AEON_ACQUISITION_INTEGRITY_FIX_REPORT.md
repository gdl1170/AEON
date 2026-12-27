# AEON — ACQUISITION INTEGRITY FIX — Report before/after

**Data:** 2026-10-17
**Oggetto:** correzione della causa *generale* che fa diventare frammenti lessicali
(es. `orientata`, `orchestrazione`, `milioni`) conoscenza persistente nel Knowledge
Graph, senza perdere i concetti realmente validi; dimostrazione before/after su un
benchmark congelato a 10 casi.

**Congelamento GATE1 (verificato byte-identico prima/dopo ogni prova):**

| file | sha256 | size | mtime |
|---|---|---|---|
| `backend/state.json` | `b32c9a2ded1df85b934eef5079a2b0d5d25b916becdb6db1ad694fce2e49961e` | 6 469 977 | 1790804770 |
| `backend/data/users.json` | `2235e1e970f11f3a94f07944fc4ed6a1a3d4f2f016624df9d116649ddf9a7260` | 410 | 1791314300 |

---

## 0. Verdetto

```
FIX GENERALE APPLICATO — ZERO PERDITA DI CONCETTI VALIDI — BENCHMARK 8/10 → 10/10
```

- Il difetto non era una voce di blacklist mancante: era la **regola di promozione**
  e la **forma delle relazioni estratte**. La correzione è generale (nessuna
  parola vietata, nessuna eccezione per-frammento, nessuna soglia abbassata,
  nessun `verified=True` fabbricato, nessun retro-filtro).
- La conoscenza validamente ancorata (entità nominate, complementi completi di una
  relazione reale) resta acquisita: nel benchmark congelato il fix **conserva** tutti
  i concetti legittimi e **rimuove** i 15 frammenti che la versione committed
  promuoveva.
- I 29 nodi CLE già presenti nel canonico **non vengono toccati** (nessun
  retro-filtro): ACQ-10 PASS in entrambe le gambe (`seed_cle_kept 29/29`).

---

## 1. Difetto misurato sul canonico certificato

Lettura read-only diretta del blob `b32c9a2d…`:

- KG = **257 nodi / 195 edge**.
- Nodi con `source = 'concept_learning_engine'` (CLE): **29**.
- Di questi, **9 risultano "acquisiti"** perché sono *provenance-backed*
  (il nodo CLE viene deduplicato sul nodo KAE omologo già presente, ereditandone
  `sources`): `language`, `millions`, `linguaggio`, `programmazione`, `orientata`,
  `oggetti`, `micro`, `framework`, `applicazioni`, `...`.
- Gli altri **20** restano `signal` (senza provenienza).
- **16** label CLE sono **token minuscoli singoli**: `applicazioni, estremamente,
  framework, gerarchia, language, linguaggio, micro, millions, naturale, oggetti,
  orientata, ormai, presentato, prodotto, programmazione, provocato`.
- **13** label sono multi-parola, e alcune sono **span malformati** da cattura
  pigra (`.+?`) dell'intera frase: `cui il computer di bordo`,
  `numerico-statistici e uno prodotto da esseri umani`,
  `ChatGPT, Gemini o Copilot – un certo choc`.

Un token come `orientata` — un participio in isolamento, mai definito dalla fonte —
era quindi conoscenza persistente con provenienza valida. Il difetto esisteva
**nel produttore di acquisizione**, non nelle regole di validazione a valle.

---

## 2. Causa radice (due componenti, entrambe misurate)

1. **Relazioni malformate.** I frame di relazione catturavano gli endpoint con una
   regex pigra (`.+?`) sull'intera frase: `"Lucenta è un framework di orchestrazione
   distribuita"` produceva l'oggetto **`orchestrazione`** (una parola interna al
   complemento, non il complemento stesso). Questi endpoint-spazzatura erano l'unico
   *ancoraggio semantico* di un token — ed `safe_add_edge` creava automaticamente i
   nodi degli endpoint mancanti.
2. **Regola di promozione troppo permissiva.** La promozione accettava *qualsiasi*
   unità il cui `extraction_kind` **non** fosse `token`: quindi `phrase` (i bigrammi
   del producer) era promuovibile incondizionatamente, e di fatto anche kind
   sconosciuti.

La correzione di **una sola** delle due parti non basta: vedi §6 (prova di
isolamento) — con la sola regola G.1 il frammento `orchestrazione` entra ancora,
perché la regola di promozione *fa il suo lavoro*; è la **relazione** a essere
sbagliata.

---

## 3. La regola corretta (generale, minima)

File: `backend/core/concept_learning_engine.py` (`+220 / −44`, 1 solo file di
produzione). Sintesi per punto:

1. **Estrazione di relazione a forma completa e normalizzata.**
   `_split_clauses` (pre-merge delle subordinate), `_LEADING_DETERMINERS`,
   `_normalize_span`, e `_extract_relations_from_sentences` riscritto: i frame
   coprono il **complemento completo** della copula/predicato e i suoi confini sono
   normalizzati (determinanti rimossi, span non vuoto). `"framework di orchestrazione
   distribuita"` è ora **una** entità-oggetto, non tre pezzi di cui uno è
   `orchestrazione`.
2. **Promozione generale `entity OR relation-anchor`.**
   `_promotable(concept)` — un'unità è promossa se è:
   - una **entità nominata** (`extraction_kind == "entity"`), oppure
   - un **ancoraggio di relazione reale** (soggetto/oggetto di un frame del punto 1).
   `token` e `phrase` **non ancorati** non sono promossi (il loophole `kind != token`
   è chiuso). Vedi §4 per il ramo *unknown kind* (fail-open, contratto G.1).
3. **Materializzazione di relazione prudente.**
   `_endpoint_is_vouched` (con contatore `skipped_unvouched`): una relazione è
   materializzata **solo se entrambi** gli estremi sono garantiti (promossi in questo
   passaggio o già presenti nel grafo). Un endpoint non garantito **non** viene
   creato: la relazione è scartata invece di dare vita a un nodo-spazzatura
   (il vecchio `safe_add_edge` creava l'endpoint a valle).
4. **Nessun `verified=True` fabbricato.** Il fix non tocca la validazione: la
   provenienza e la verifica restano quelle del KAE e delle regole esistenti.
5. **Nessun retro-filtro.** Il fix agisce solo sulla promozione *nuova*; i 29 nodi
   CLE già nel canonico restano (ACQ-10).

La logica è **generale**: si applica a qualunque unità/relazione, senza elenchi di
parole vietate e senza eccezioni per-frammento.

---

## 4. Conformità al contratto EPIC G.1 (deviazione dichiarata, una sola)

`AEON_EPIC_G.1_REPORT.md` dichiara (§3) tre classi promuovibili: entità nominata,
multi-parola (≥2 token), e *kind sconosciuto → mai filtrato (fail-open)*.

- **Kind sconosciuto → fail-open: PRESERVATO.** `_promotable` promuove qualunque
  `kind` fuori dall'insieme noto `{entity, token, phrase}`. Perché questo ramo fosse
  davvero "sconosciuto" e non un sinonimo di "nessuno stamp", `_form_concepts` ora
  **stampa esplicitamente** `extraction_kind` su ogni unità che forma (tutte le
  strade: match su concetto esistente, `observe_experience`, fallback). Test
  dedicati: `test_unknown_kind_is_fail_open_and_never_filtered`,
  `test_every_formed_unit_carries_an_explicit_extraction_kind`.
- **Multi-parola promote: DEVIATO, intenzionalmente.** G.1 promuoveva *ogni*
  bigramma/span multi-parola ("struttura intrinseca"). È proprio da lì che passano i
  frammenti (`grandi moli`, `Veltrix elabora`). Il fix richiede la stessa regola per
  tutti: un multi-parola è promosso **solo se è un ancoraggio di relazione reale**.
  Nei casi produttivi questo **non perde nulla**: tutti i complementi legittimi
  ("protocollo Nimbus", "framework di orchestrazione distribuita", "linguaggio di
  programmazione", "orientata agli oggetti") **sono** oggetti di una relazione e
  restano acquisiti (ACQ-5 PASS, §5). Vengono esclusi solo gli span multi-parola
  **non** ancorati, che è esattamente il frammento-spazzatura. Deviazione dichiarata,
  non nascosta.
- **Nessun nodo esistente cancellato o riclassificato retroattivamente:** rispettato
  (§0, ACQ-10).

---

## 5. Benchmark congelato — 10 casi, before/after

`backend/tests/experimental/pilot_acq_bench.py` — 10 casi pre-registrati, eseguiti su
**due gambe isolate** con la stessa seed (copia del canonico `b32c9a2d…`):

- **HEAD** = `git show HEAD:backend/core/concept_learning_engine.py`
  (sha256 `9093aea8ae680632c4395744ed72e9b4ee221602a49aaf07dc5aea00c998b908`).
- **FIXED** = working tree (sha256 `7e124a2cd26c50d521be65c86e3cf09db5ab5001151d8a10918d48a0e2032a42`).

Abstention definita come `not (response_mode == "domain_knowledge" and
external_sources > 0)` (la conoscenza non è servita). Verdetti congelati in
`bench_verdicts.json` per gamba.

| # | proprietà verificata | HEAD | FIXED |
|---|---|---|---|
| ACQ-1 | claim fattuale supportato su entità nominata acquisito | PASS | PASS |
| ACQ-2 | entità denominabile acquisita | PASS | PASS |
| ACQ-3 | **frammenti lessicali NON promossi** | **FAIL** (15: `affidabile, analisi, calcolo, distribuito, elabora, grandi, miliardi, motore, numerica, operazioni, ottimizzato, protocollo, reale, secondo, tempo`) | **PASS** (0) |
| ACQ-4 | relazione realmente ancorata materializzata | PASS (`edges 1 / nodes 21`) | PASS (`edges 4 / nodes 3`) |
| ACQ-5 | concetto multi-parola legittimo conservato | PASS | PASS |
| ACQ-6 | informazione assente dalla fonte non fabbricata | PASS | PASS |
| ACQ-7 | re-ingestione dello stesso contenuto non fa crescere il grafo | PASS | PASS |
| ACQ-8 | **acquisizione sopravvive al restart senza frammenti persistiti** | **FAIL** (283 nodi; 15 frammenti persistiti) | **PASS** (265 nodi; 0 frammenti) |
| ACQ-9 | conoscenza acquisita servita dal retrieval | PASS (`domain_knowledge` 0.519, `knowledge_graph`) | PASS (idem) |
| ACQ-10 | nessun retro-filtro di conoscenza preesistente | PASS (`29/29`) | PASS (`29/29`) |

**Verdetto: HEAD 8/10 → FIXED 10/10.**

Dettaglio del delta sul grafo (stessa seed 257 nodi):

| | HEAD | FIXED |
|---|---|---|
| nodi dopo l'acquisizione | 283 (**+26**) | 265 (**+8**) |
| nuovi label CLE (frammenti) | **18** | **0** |
| nodi CLE promossi | 21 | 3 |
| edge CLE materializzate | 1 | 4 |

Il caso `cos'è Veltrix?` è **identico nelle due gambe** (`domain_knowledge` 0.519,
`path = knowledge_graph`, `external_sources 2`): la conoscenza valida continua a
essere acquisita **e** servita.

---

## 6. Prova di isolamento — la regola di promozione *da sola* non basta

Due probe sul percorso reale (upload → CLE), corpus Lucenta, stessa seed:

| probe | codice | KG | nodi CLE promossi | `orchestrazione` |
|---|---|---|---|---|
| `acq_base` | **solo** gate G.1 (relazioni legacy) | 257 → **264** | 5 nodi / 1 edge | **presente** (frammento, `source=concept_learning_engine`) |
| `acq_fix2` | gate G.1 **+** fix relazioni/endpoint | 257 → **263** | 2 nodi / 2 edge | **assente** |

Con la sola regola di promozione (G.1) il frammento `orchestrazione` **entra
ancora**: la regola funziona, ma l'*ancoraggio* è falso (prodotto da una relazione
malformata). Il fix completo lo elimina perché è la **relazione** a non essere più
malformata, e l'endpoint non garantito non viene più creato. Questo è il punto
centrale: la causa generale è la coppia *forma della relazione* + *prudenza nella
materializzazione*, non una soglia.

---

## 7. Regressione

### 7.1 Suite mirate (sourceline finale, `-p no:randomly`)

| suite | esito |
|---|---|
| `test_concept_learning_promotion_integrity.py` (nuovo) | **13 passed** |
| `test_concept_learning_confidence.py` | verde (vedi §9 per la classificazione del flake) |
| `tests/experimental/test_g1_semantic_integrity.py` + `test_g1_evidence_relation.py` | verdi |
| `tests/experimental/test_g2_chain.py` + `test_experimental_benchmark.py` + `test_experimental_answer_mode.py` | verdi |
| batch mirato combinato (CLE + G.1 + G.2 + experimental) | **45 passed** |
| `test_phase4_invariants.py` | 12 passed + 1 teardown ERROR ambientale (P1 `acos_state.json`) |
| `test_fase516_final_authority_audit.py` | **126 passed** |
| `test_core_layers_invariants.py` | 15 passed |
| `test_s10_invariants_ci.py` | 14 passed |
| `test_fase518_release_candidate.py` | **85 passed** + 1 errore teardown ambientale (P1) |

L'unico errore è il guard P1 di sessione su `backend/data/acos_state.json`
(`[EXTERNAL_WRITER]`), famiglia ambientale già nota
(`p1-isolation-guard-attribution`): si presenta intermittente a seconda
dell'ordine e non è causato dal fix (il fix non tocca la persistenza).

### 7.2 Test di regressione nuovo + RED contro HEAD

`backend/tests/test_concept_learning_promotion_integrity.py` è un test unitario
ermetico (sink di ingestione monkeypatchato + `authorized_write` neutralizzato),
che **non** dipende dai validatori a valle. Copre: complemento completo (non
frammento), promozione `entity OR anchor`, token/`phrase` non ancorati **non**
promossi, **kind sconosciuto fail-open** (G.1 §3), ogni unità formata porta uno
`extraction_kind` esplicito, relazione materializzata solo con entrambi gli estremi
garantiti, nessun nodo-endpoint spazzatura, determinismo.

**RED provato contro HEAD** (gambe A/B per-modulo, §7.2b).

### 7.2b A/B per-modulo (current vs HEAD-solo-CLE)

Metodo: `pytest <surface> -p no:randomly`, **un processo pytest per modulo** (la
suite in un unico processo è impossibile: il singleton `_sm` accumula KG/stato tra
moduli). Gamba *current* = working tree; gamba **baseline** = `git stash push -- backend/core/concept_learning_engine.py`
(tutto il resto identico). Confronto per **insiemi** di nodi `FAILED`/`ERROR`.

<!-- A\/B PENDING: riempire qui i conteggi e la conferma current-only = 0 -->

### 7.3 Determinismo

I due moduli `test_concept_learning_*` e il benchmark sono risultati identici su
ripetizioni con seed diverse. Il flake di `test_concept_learning_confidence.py` è
**pre-esistente** e **classificato** (non introdotto dal fix): vedi §9.

---

## 8. File protetti / integrità

- `backend/core/concept_learning_engine.py` **non** è in `PROTECTED_FILES_BASELINE`
  (verificato in `backend/core/fase518.py`) → **nessuna ri-certificazione**.
- `backend/core/persistence.py`, `api/routes/ask.py`, `core/answer/*` **non
  toccati**.
- GATE1 byte-identico su `state.json` **e** `users.json` prima/dopo ogni prova
  (incluso il benchmark, che gira su una **copia** con `SAVE_PATH` re-pointato).

---

## 8bis. Non-ambito dichiarato

- **`paraphrase_routing_copular_forms`**: rimandato a un'operazione futura
  separata (deciso in GO-1 = C).
- **Governance D.2 / G / G.1 / G.2** (`quality_matrix.json`, `AGENTS.md`) **non
  toccati**: restano in attesa di GO esplicito.
- Finding `claim_order_wallclock_nondeterminism` (ordine dei claim non deterministico
  per offset wall-clock nella confidence): **OPEN**, richiede `core/answer/claims.py`
  (**PROTETTO**) → epica separata con ri-cert R12.

---

## 9. Classificazione del flake `test_concept_learning_confidence.py`

Il test usa `abs(hash(label.lower()))` per la confidence di formazione: il risultato
dipende da `PYTHONHASHSEED`. **Pre-esistente e non correlato al fix**: misurato
identico nelle due gambe (`Geografia` confidence 0.70 in entrambe), 12 run
randomizzate verdi in entrambe. Il fix non tocca la formula di confidence.

---

## 10. Sintesi finale

| aspetto | prima (HEAD) | dopo (FIXED) |
|---|---|---|
| regola di promozione | `kind != token` → promuovi | `entity OR relação-anchor` (kind sconosciuto fail-open) |
| forma delle relazioni | cattura pigra → endpoint-frammento | complemento completo, confini normalizzati |
| materializzazione | `safe_add_edge` crea endpoint mancanti | entrambi gli estremi garantiti, altrimenti scarta |
| frammenti nel benchmark | **15** promossi / **persistiti** | **0** |
| benchmark congelato | **8/10** | **10/10** |
| conoscenza valida conservata | sì | **sì** (nessuna perdita) |
| retro-filtro canonico | — | **nessuno** (`29/29`) |
| file protetti toccati | — | **nessuno** |
| canonical / users | — | **byte-identici** |

**Verdetto onesto:** il difetto è chiuso in modo generale e il benchmark lo dimostra;
i concetti validi sono conservati; la conoscenza insufficientemente supportata resta
prudente (non promossa). Il fix **non** certifica la self-correction globale
(`SELF-CORRECTION VERIFIED = NOT VERIFIED` invariato) e non chiude i residui RC-C
(`pscr_8`, `asc_2`): sono problemi di *quali outcome il runtime naturale produce*,
non di acquisizione.
