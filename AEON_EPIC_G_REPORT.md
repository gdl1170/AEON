# AEON — EPIC G — Experimental Evidence-Grounded Answer Mode

**Data:** 2026-10-15
**Stato:** implementato, testato, benchmarkato. **Non committato** (attende GO esplicito).
**Autore:** sessione agente (modalità revisore + applicatore controllato).

---

## 1. Che cosa è stato costruito (non un'analisi, un artefatto)

Una seconda modalità di risposta, **sperimentale e opt-in**, che risponde
**solo** da conoscenza KG *consolidata*, collega ogni claim alle sue evidenze e
**astiene onestamente** quando non basta. È invocabile via HTTP, ma resta
**default OFF**: il percorso certificato `/ask` è intatto.

### Perché una "vista" e non un altro parametro

R12 (Answer Intelligence Engine) ha già un parametro `trust`, ma — verificato
nel codice — `trust` cambia **solo la confidence**, non esclude evidenze. Non
esisteva quindi un modo, nel motore, di dire *"non usare nodi non consolidati"*.

La modalità sperimentale costruisce una **vista read-only** del KG (`ValidatedKGView`)
che espone esattamente la superficie di lettura già usata da R12
(`.nodes` / `.find_node` / `.get_edges`), ristretta a conoscenza consolidata:

| elemento | politica di eleggibilità | predicato |
|---|---|---|
| nodo | `node.verified is True` | flag di consolidamento scritto dalla pipeline di acquisizione |
| arco | regola KAE `validated:<id>` **E** entrambi gli estremi eleggibili | `VALIDATED_RULE_PREFIX` (predicato certificato della KAE) |

**Nessuna soglia nuova.** Sono riusati predicati già certificati. La policy è
**dichiarata nell'output** (`eligibility`) insieme ai conteggi osservati.

> Un nodo che *esiste* nel grafo ma non è mai stato consolidato **non** è
> trattato come verificato. Questo è esattamente il requisito "non trattare un
> nodo come verificato soltanto perché esiste nel grafo".

---

## 2. File creati / modificati

### Nuovi (non protetti)
| file | ruolo |
|---|---|
| `backend/core/experimental_answer.py` | servizio: `is_enabled`, `build_validated_view`, `answer_grounded` |
| `backend/api/routes/experimental.py` | `POST /api/v1/experimental/ask` (404 se flag OFF) |
| `backend/tests/experimental/cases.py` | set di domande **congelato** (condiviso bench + test) |
| `backend/tests/experimental/test_experimental_answer_mode.py` | 8 test di contratto |
| `backend/tests/experimental/test_experimental_benchmark.py` | 7 test comparativi |
| `backend/tests/experimental/benchmark_g.py` | benchmark standalone (non collezionato da pytest) |
| `backend/tests/experimental/determinism_probe.py` | probe determinismo cross-processo (non collezionato) |

### Modificato (tracciato, +2 righe)
| file | diff |
|---|---|
| `backend/api/routes/__init__.py` | `import experimental_router` + voce in `routers` |

### NON toccati (verificato)
`backend/api/routes/ask.py` (PROTETTO) · `backend/core/answer/*` (PROTETTO) ·
`core/fase518.py` · `backend/state.json` · `backend/data/users.json` ·
`PROTECTED_FILES_BASELINE` (44 voci, nessuna corrispondenza coi file nuovi).

---

## 3. Come si attiva (default OFF)

```bash
# endpoint disattivato (default) → 404
POST /api/v1/experimental/ask   {"question": "cos'è il Python?"}

# attivazione esplicita
AEON_EXPERIMENTAL_ANSWER=1      # propagata al processo del backend
```

Il flag è letto **a call time** (`_enabled()`), quindi attivabile/disattivabile
senza riavvio, ma il default è sicuro: assenza = disattivo.

Risposta (200) = payload R12 (`to_dict()`) + `mode_experimental` +
`eligibility` (policy + conteggi). Il flag OFF restituisce **404** esplicito,
non un comportamento silenziosamente diverso.

---

## 4. Benchmark congelato — current vs experimental vs R12 non filtrato

6 casi congelati su una **copia isolata** del canonical
(`SAVE_PATH`/`AEON_DATA_DIR` reindirizzati; canonical live mai scritto).
`r12_unfiltered` = R12 chiamato direttamente sull'intero grafo (read-only):
serve a mostrare **perché** il layer di validazione è necessario.

| # | domanda | atteso (dal dato) | current `/ask` | **experimental** | R12 non filtrato |
|---|---|---|---|---|---|
| G1 | cos'è il Python? | knowledge | `domain_knowledge` 0.411, path=kg, ext=1 | **VERIFIED** 0.707, 1 claim, 1 evid | VERIFIED 1 claim |
| G2 | cos'è Ultimate Raspberry? | knowledge | `domain_knowledge` 0.523 | **VERIFIED** 0.752, **3 claim**, 2 evid | UNKNOWN, 6 claim (di cui un **falso CONTRADICTION**) |
| G3 | è basato su Linux? | knowledge | `low_confidence`/hypothesis 0.361, path=file+memory | UNKNOWN (astiene) | UNKNOWN, 0 claim |
| G4 | programmazione orientata agli oggetti? | ambiguous | `low_confidence`/hypothesis 0.378 | UNKNOWN (astiene) | **VERIFIED, 3 claim su frammenti** |
| G5 | zqxv wumble … | insufficient | `no_knowledge` 0.123 | UNKNOWN (astiene) | UNKNOWN |
| G6 | capitale di Xylos? | insufficient | `no_knowledge` 0.140 | UNKNOWN (astiene) | UNKNOWN |

Latenza experimental: **1–6 ms** (vs 38–1072 ms del current, che include il
modello di embedding). **GATE1: OK** (canonical + users byte-identici).

### Che cosa mostra la tabella

1. **La modalità sperimentale non fabbrica mai.**
   - G4 è la prova concreta: R12 *non filtrato* dichiara **VERIFIED** su nodi
     frammento (`Concept: orientata/oggetti/programmazione`) che non sono mai
     stati consolidati; la modalità sperimentale **astiene** (0 claim).
   - G2: R12 non filtrato produce un **falso `CONTRADICTION`** (due `is_a`
     compatibili per R6/R7); la modalità filtrata produce 3 claim coerenti e
     verificati.
2. **Quando risponde, è ancorata.** Ogni claim cita evidence presenti
   nell'insieme assemblato (`claim -> evidence -> KG`); `provenance.coverage`
   è esplicito.
3. **Astensione onesta dove il consolidato non basta** (G3/G4/G5/G6).

### Il current path fa l'opposto

Il `/ask` certificato **risponde sempre**, anche a domande senza conoscenza:
G5/G6 (`no_knowledge`, conf 0.12–0.14) restituiscono comunque prosa
(`observation`), G3/G4 restituiscono `hypothesis` a bassa confidenza. Non
espone claim, evidenze o provenienza strutturata.

**Trade-off onesto:** il current *copre* di più (6/6 risposte) ma non
*distingue* conoscenza da ipotesi/prosa; l'experimental copre meno (2/6) ma
**non fabbrica** e rende ogni affermazione verificabile.

---

## 5. Test (isolation)

```
cd backend
AEON_PERSISTENCE_POLICY=read_only ./.venv/bin/python3 -m pytest \
  tests/experimental/test_experimental_answer_mode.py \
  tests/experimental/test_experimental_benchmark.py -p no:randomly -q
→ 15 passed
```

I test usano l'epoch per-modulo del conftest (nessuna scrittura su canonical,
sidecar o baseline protetta) e verificano proprietà, non prosa:

- disattivata di default (404); attivabile e strutturata;
- **policy di eleggibilità dichiarata**;
- ogni claim ha evidenze ⊆ insieme assemblato;
- **nessun claim su frammenti non consolidati** (il delta concreto);
- astensione su evidenza insufficiente;
- determinismo (stessa risposta su chiamate ripetute);
- GATE1: canonical/users invariati.

### Determinismo cross-processo
`determinism_probe.py` su 6 `PYTHONHASHSEED` distinti (0/1/42/7/123/987654)
→ **un solo digest** `901d9b9c23166a7e`. Il layer conserva l'ordine di
inserimento del KG (nessun set nell'ordine dei nodi della vista).

---

## 6. §6 — Dove sta il limite (capacità neurale o altro?)

**Verdetto: il collo di bottiglia NON è la capacità neurale.** L'evidenza:

- quando la conoscenza consolidata esiste, la modalità risponde con
  confidenza alta (0.71–0.75) e produce persino una **deduzione multi-hop**
  corretta (`DERIVED_FACT: Python is_a basato su Linux`).
- Tutte le astensioni dipendono da altro:
  - **scarsità di conoscenza**: su 257 nodi solo **3** sono consolidati
    (`verified`), su 195 archi solo **2** collegano due nodi consolidati;
  - **qualità della conoscenza**: i "9 acquisiti" sono frammenti lessicali
    del concept extractor (`sources=['concept_learning_engine']`,
    `verified=false`, 0 edge) — rumore, non conoscenza;
  - **retrieval/understanding**: G3 fallisce perché l'understanding mappa
    "è basato su Linux?" → relazione `based_on`, mentre l'arco memorizzato è
    `is_a`. È un disallineamento tassonomia↔intent, non un problema di capacità.
- Non c'è evidenza di **perdita di contesto** (la deduzione compone 2 hop
  correttamente) né di **calibrazione incerta** (l'abstention scatta a 0.01,
  la risposta a 0.71–0.75, con soglia netta).

**Conclusione:** aggiungere neuroni/layer/parametri **non** aumenterebbe le
risposte corrette. Servono, nell'ordine:
1. **più conoscenza consolidata** (oggi 3/257 nodi);
2. **qualità**: non trattare i frammenti lessicali come conoscenza;
3. **allineare** understanding↔tassonomia delle relazioni (`based_on` ↔ `is_a`).

Le prime due sono di *dato*, non di modello; la terza è di *codice*.

---

## 7. Residui e limiti dichiarati (non nascosti)

- **G3 astiene** benché la relazione consolidata esista: limite di R12
  (understanding/tassonomia), **non** del layer di validazione (anche R12 non
  filtrato astiene). Documentato, non aggirato con soglie.
- La vista usa `verified` sui nodi e il marker KAE sugli archi: come ogni
  politica, **sottostima** (arco consolidato il cui estremo non è `verified`
  viene escluso, es. `Ultimate Raspberry → 'piccolo computer a scheda singola'`).
  Scelta conservativa deliberata: meglio astenersi che affermare.
- Il modo non modifica né sostituisce il percorso certificato: è **parallelo**.
- Nessuna certificazione globale toccata:
  `SELF-CORRECTION VERIFIED = NOT VERIFIED`, `negative_outcome = NOT SATISFIED`,
  `pscr_8`/`asc_2` **OPEN**, `Option A / rc-c-attribution-residue` CLOSED (contratto).

---

## 8. Comandi riproducibili

```bash
# test (isolati)
cd backend && AEON_PERSISTENCE_POLICY=read_only ./.venv/bin/python3 -m pytest \
  tests/experimental/test_experimental_answer_mode.py \
  tests/experimental/test_experimental_benchmark.py -p no:randomly -q

# benchmark (scrive <tmp>/epic_g_benchmark.json; canonical mai toccato)
cd backend && ./.venv/bin/python3 tests/experimental/benchmark_g.py

# determinismo cross-processo
cd backend && for s in 0 1 42 7 123 987654; do \
  PYTHONHASHSEED=$s ./.venv/bin/python3 tests/experimental/determinism_probe.py; done
```

---

## 9. Prossimo cambiamento proposto

Epica separata, fuori dal perimetro EPIC G (nessun GO implicito):

1. **Qualità della conoscenza**: impedire che i frammenti lessicali
   (`concept_learning_engine`) entrino nel KG come nodi, o marcarli esplicitamente
   non-conoscenza. Ridurrebbe il rumore che oggi R12 non filtrato scambia per
   conoscenza.
2. **Allineamento relazione↔intent**: mappa `based_on` → `is_a` (o
   l'inverso nell'estrazione), così G3 diventa rispondibile.
3. **Promozione del layer**: se il contratto regge, valutare l'esposizione della
   vista come *modalità* del percorso certificato — richiede modifica a
   `ask.py` (PROTETTO) → **STOP e richiesta di autorizzazione**.

---

## 10. Governance

- `quality_matrix.json`: nuova chiave `epic_g_experimental_answer_mode` +
  `resolved_fixes` += `epic_g_experimental_evidence_grounded_mode`.
- `AGENTS.md`: sezione EPIC G (questo ciclo).
- **Nessun commit** eseguito: restano in attesa di GO anche i 4 file di D.2.
- `PROTECTED_FILES_BASELINE` invariata · canonical `b32c9a2d…` invariato ·
  users `2235e1e9…` invariato · 358 file untracked preservati.
