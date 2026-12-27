# COSA HO APPRESO — SEMANTIC AUDIT

**Epic:** `cosa-ho-apreso-semantic-contract`
**Date:** 2026-10-01
**Base:** `HEAD = 14c213307affb3c6ecf8ef317ff29e9db47ca509` (tracked tree clean)
**Mode:** read-only RCA. **Zero code modified. Zero commit.**
**Canonical:** `b32c9a2d…` byte-identical before/after every probe (GATE1 VERIFIED, hash + mtime).

---

## 1. Executive finding

I campi della sezione **`## Limiti attuali`** e quelli di **`## Evoluzione cognitiva`** non
sono misure della conoscenza appresa. Sono un mix di:

- **costanti strutturalmente a zero** (nessun writer di produzione popola la loro
  popolazione) presentate come se fossero misurate;
- **una metrica con un'altra etichetta** nella stessa sezione
  (`Informazioni duplicate: 0` vs `Duplicati: 51` — due popolazioni diverse);
- **un campo morto** (`Scartati: 0`, nessun producer autorevole);
- **un testo di pensiero, non un numero**, presentato come "error rate".

Due difetti aggiuntivi, non presenti nella checklist, sono stati scoperti e **provati**:
`Categorie sviluppate` è un censimento statico dei `node_type` del KG (non un delta), e
`Livello consolidamento` può rendere **500%**.

Verdetto: **3 SEMANTICAMENTE ERRATI, 1 CONTRACT GAP aperto, 2 difetti reali extra.**
Nessuno di questi invalida la sezione `Assi di acquisizione`, che è autorevole e corretta.

---

## 2. Producer matrix

### 2.1 `## Assi di acquisizione` — percorso AUTOREVOLE (corretto)

Producer: `KnowledgeQueryService.aggregate()` — `backend/core/knowledge_query_service.py:261-360`.
Renderer: `KnowledgeSummaryBuilder.build_cognitive` — `backend/core/cognitive/knowledge_summarizer.py:688-701`.

| UI field | Formula (riga) | Popolazione | Note |
|---|---|---|---|
| `Segnali: 245` | nodi KG: `not verified and not has_provenance` (`:347`) | KG nodes | bucket mutuamente esclusivo |
| `Candidati: 251` | `+= 1` per ogni candidate (`:297`) | CandidateStore **totale** | `validated ≤ candidate` per costruzione |
| `In attesa: 6` | `state == "pending"` (`:311`) | CandidateStore | |
| `Rifiutati: 31` | `state == "rejected"` (`:313`) | CandidateStore | |
| `In conflitto: 11` | `state == "conflicting"` (`:315`) | CandidateStore | |
| `Validati: 203` | `state == "validated"` (`:307`) | CandidateStore | |
| `Acquisiti: 9` | `not verified and has_provenance` (`:343`) | KG nodes | `has_provenance = sources or access_count>0` |
| `Consolidati: 3` | `verified` (`:339`) | KG nodes | **soppresso dalla guardia** `:353` |
| `Duplicati: 51` | `source_hits > 1` (`:304`) | CandidateStore | contatore **ortogonale**, non uno stato |
| `Scartati: 0` | **nessun incremento** (`:276`) | — | **dead axis** |

Filtro: `_noise_label()` esclude le label rumorose **dai label**, mai dai count.
Dedup: nessuno (i bucket KG sono disgiunti per costruzione).
Fallback: `state_axes is None` → `summary.acquisition_axes()` (`:316-352`), **semantica diversa**.

### 2.2 `## Evoluzione cognitiva` / `## Limiti attuali` — percorso NON autorevole

Producer: `KnowledgeSummaryBuilder._evolution()` — `knowledge_summarizer.py:1637-1672`.
`concepts` = `summary.new_concepts` = `_extract_concepts(episodic items)`.
`items` = `_collect_experiences()` (`:860-884`) = `memory.ephemeral.items` + `memory.consolidated.items`.

| UI field | Formula (riga) | Popolazione reale | Stato misurato |
|---|---|---|---|
| `Concetti aggiunti: 0` | `len(concepts)` (`:1662`) | extractor su memoria episodica | **0 (vuoto)** |
| `Relazioni create: 0` | `sources <= 1` (`:1664`) | `new_relations` | **0 (vuoto)** |
| `Categorie sviluppate: 1` | `len(summary.categories)` (`:707`) | **top-4 istogramma `node_type` su TUTTO il KG** (`:1561-1577`) | **1 = 257 nodi tutti `concept`** |
| `Livello consolidamento: 33%` | `state_axes["consolidation_level"]` (`:709`) | `aggregate()` = `consolidated/max(1,acquired)` (`:356`) | 3/9 = 0.333 |
| `Concetti non ancora consolidati: 0` | `confidence<0.5 or is_emergent` (`:1669`) | `new_concepts` (extractor) | **0 per costruzione** |
| `Ipotesi aperte: N` | `thoughts` non risolti (`:1655`) | `InternalThoughtEngine.thoughts` | **runtime-only, non persistito** |
| `Informazioni duplicate: 0` | `_duplicates_count(items)` (`:1671,1675-1687`) | chiave `content[:80].lower()` su **memoria episodica** | **0 per costruzione** |
| `• Ipotesi: Error rate at 0.34 …` | `hypotheses[:2]` (`:722-724`) | `thoughts[-6:]` non risolti, **i 2 più vecchi** | **testo, non metrica** |

---

## 3. RCA — `Concetti non ancora consolidati: 0`

**Classificazione: `SEMANTICAMENTE ERRATO` (etichetta), non un bug aritmetico.**

Catena: `_evolution()` `knowledge_summarizer.py:1669-1670` →
`sum(1 for c in concepts if c.get("confidence",0) < 0.5 or c.get("is_emergent"))`
dove `concepts = summary.new_concepts`.

`new_concepts` proviene da `_extract_concepts()`, che opera su `items` = memoria episodica.
**Misurato sul blob certificato:** `ephemeral_items = 0`, `consolidated_items = 0`,
`new_concepts = 0`. Quindi `incomplete_concepts = 0` **per costruzione su lista vuota**,
non per misura.

Nessun writer di produzione popola `EvolutionaryMemory.ephemeral.items` /
`consolidated.items` in questo deployment: il campo è **strutturalmente incapace** di
essere non-zero, eppure è etichettato come una misura di incompletezza.

Il dato reale che l'utente cerca esiste ed è mostrato 12 righe sopra:
`In attesa di validazione: 6` (candidate in stato `pending`).

**Prova che non è un semplice difetto di finestra:** con `window=None` la finestra è
inattiva (`cutoff = 0.0`, `if not cutoff or …`), quindi il risultato non dipende da alcun
orizzonte temporale. Il vuoto è strutturale.

---

## 4. RCA — `Informazioni duplicate: 0` vs `Duplicati: 51`

**Classificazione: `CONTRACT GAP` (contratto mancante) + `SEMANTICAMENTE ERRATO` (etichetta).**

Due metriche con lo stesso nome intuitivo, **popolazioni diverse**, nella stessa risposta:

| UI | Producer | Formula | Popolazione | Misurato |
|---|---|---|---|---|
| `Duplicati: 51` | `aggregate()` `knowledge_query_service.py:304` | `source_hits > 1` | CandidateStore | **51** |
| `Informazioni duplicate: 0` | `_duplicates_count()` `knowledge_summarizer.py:1675-1687` | chiave `content[:80].lower()` | **memoria episodica** | **0** |

`0` è corretto per la sua definizione (nessun item episodico da confrontare, e il
troncamento a 80 caratteri non è mai applicato). `51` è corretto per la sua. **Il
report è sbagliato**, perché mette due numeri non confrontabili nella stessa sezione
senza dirlo. Un lettore razionale deve concludere che 51 duplicati esistono e che il
riepilogo li abbia persi.

---

## 5. RCA — `Scartati: 0`

**Classificazione: `CONTRACT GAP` — finding `dead-acquisition-axis-discarded`, resta OPEN.**

- Autorevole: `aggregate()` inizializza `out["discarded"] = 0` a `knowledge_query_service.py:276`
  e **non lo incrementa mai** (0 incrementi in 285-360).
- Fallback: `acquisition_axes()` `knowledge_summarizer.py:351` → `int(self.documents_discarded or 0)`.
  Misurato sul blob certificato: `documents_discarded = 0`.
- Renderer: `knowledge_summarizer.py:700` legge `acquisition_axes['discarded']` con `[]`, **non** `.get` —
  la chiave è un contratto hard (la sua assenza sarebbe `KeyError`).

I due read path **discorrono sul significato**: fallback = artefatti scartati come rumore;
autorevole = sempre 0. Il tripwire che deve fallire quando il producer verrà implementato
esiste già (`tests/test_cosa_ho_appreso_semantics.py:470`) ed è correttamente lasciato
fallire. **Non corretto in questo audit**: il contract definitivo di `discarded` non esiste
e non può essere inventato.

---

## 6. RCA — `Ipotesi: Error rate at 0.34`

**Classificazione: `SEMANTICAMENTE ERRATO` (non è una metrica) + difetto di accumulo + non determinismo tra boot.**

### 6.1 Non è un campo: è il `content` di un pensiero

`knowledge_summarizer.py:724` renderizza `f"• Ipotesi: {h['content']}"` su una lista di
`InternalThought`. Non esiste alcun campo "error rate" nel renderer. Il testo
`Error rate at 0.34 — reviewing recent strategies` è la *stringa* prodotta da
`internal_thought_engine.py:84`.

### 6.2 Catena completa (misurata)

```
error_evaluator.py:30   error = 1.0 - _check_internal_consistency(question_emb, answer, confidence)
error_evaluator.py:34   error_history.append(error)          # 1 campione per evaluate()
error_evaluator.py:36-38 ring buffer: >100 -> last 50
cognitive_runtime.py:668 real_error = mean(error_history[-5:])
internal_thought_engine.py:81  if error_rate > 0.3:  -> emette Thought
internal_thought_engine.py:84  content = f"Error rate at {error_rate:.2f} — reviewing recent strategies"
```

`_check_internal_consistency` (`error_evaluator.py:88-104`):

```
consistency = clip(0.4 + min(1, word_count/40)*0.3 + confidence*0.3, 0.1, 0.95)
             (0.15 + confidence*0.2 se lanswer contiene una fallback phrase)
```

**Il parametro `embedding` non è mai usato.** Non è consistenza semantica: è
`lunghezza + confidenza dichiarata`.

### 6.3 Riproduzione numerica esatta

`error_history` **è** persistito (`persistence.py:1905`). Ripristinato dal blob certificato:

```
len(error_history) = 11
last5 = [0.34919999, 0.36749999, 0.36749999, 0.36749999, 0.24]
mean(last5) = 0.33834
f"{0.33834:.2f}" = "0.34"        <- ESATTO
0.33834 > 0.3  ->  thought emesso  TRUE
```

Invertendo l'euristica a `confidence = 0.411`:

| error | consistency | word count implicito |
|---|---|---|
| 0.3492 | 0.6508 | 17.0 |
| 0.3675 | 0.6325 | 14.6 |
| 0.3675 | 0.6325 | 14.6 |
| 0.3675 | 0.6325 | 14.6 |
| 0.24 | 0.7600 | 31.6 |

**Conclusione:** "error rate 0.34" significa *"il complemento di una euristica
lunghezza+confidenza sugli ultimi 5 risposte era 0.34"*. Non significa "il 34% delle
risposte era sbagliato". La parola *error* e la categoria `self_evaluation`
rappresentano fuorviantemente il segnale.

### 6.4 Difetto di accumulo — PROVATO con output live

L'_add_thought_ deduplica per **stringa esatta** del content
(`internal_thought_engine.py:50-52`). Il content incorpora `:.2f` di una media
mobile. Quindi **ogni valore diverso della media crea un pensiero nuovo**, e i
vecchi non vengono mai risolti.

Output live corrente del server `read_only` (stessa domanda, stesso blob certificato):

```
• Ipotesi aperte: 2
• Ipotesi: Error rate at 0.34 — reviewing recent strategies
• Ipotesi: Error rate at 0.31 — reviewing recent strategies
```

**Conferma diretta del meccanismo predetto.** `hypotheses_open` cresce monotonicamente
accumulando **snapshot stalI** di una media mobile. Al momento dell'osservazione
iniziale dell'utente era `1`; ora è `2`. Stessa query, stesso blob, risposta diversa.

### 6.5 Doppio reporting

Lo stesso identico pensiero è contato in `Ipotesi aperte: N` (`:720`) **e** stampato
come `• Ipotesi: …` (`:724`). **Due etichette, un dato.**

### 6.6 Ordine di rendering: i 2 più vecchi, non i più recenti

`_hypotheses()` (`:1607`) itera `thoughts[-6:]` **in ordine** e `:1633` ritorna `out[:3]`;
il renderer stampa `hypotheses[:2]` (`:723`). Quindi il report mostra **i 2 più vecchi
degli ultimi 6**, cioè i valori **più stalI**. Il valore corrente è quello soppresso.

### 6.7 Non determinismo tra boot

`thoughts` **non è persistito**: 0 occorrenze di `thoughts` in `persistence.py`.
Misurato su **due boot indipendenti** dal blob certificato:
`thoughts_total = 0`, `hypotheses_open = 0` — contro `2` sul server live.

**Conseguenza:** l'output dell'utente **non è riproducibile dal canonical certificato**.
Questa sezione non è una funzione dello stato persistito.

---

## 7. Difetti extra scoperti (non nella checklist)

### 7.1 `Categorie sviluppate: 1` — `SEMANTICAMENTE ERRATO`

`_categories()` (`knowledge_summarizer.py:1561-1577`) conta `node_type` su **tutti** i
nodi del KG e prende il top-4. È un **censimento statico**, indipendente da
`new_concepts`. Con 257 nodi tutti di tipo `concept` dà esattamente `1`.

Renderizzato subito sotto `Concetti aggiunti: 0` e `Relazioni create: 0`, il lettore
conclude "1 categoria sviluppata". **Non è un delta: è la distribuzione dei tipi.**

### 7.2 `Livello consolidamento` può rendere 500% — `SEMANTICAMENTE ERRATO`, raggiungibile

`consolidation_level = consolidated / max(1, acquired)` (`knowledge_query_service.py:356`),
dove `consolidated` e `acquired` sono **bucket KG mutuamente esclusivi** (`:335-349`).
Il rapporto è fra **insiemi disgiunti**: non è un tasso di penetrazione.

**PROVATO** (5 nodi verified + 1 acquired + 1 candidate validated):

```
signal/acquired/consolidated = 0/1/5
consolidation_level = 5.0   -> "Livello consolidamento: 500%"
```

Sul blob certificato è 33% **per caso** (`consolidated=3 < acquired=9`), non per
costruzione. Il valore esposto non è limitato a 100% da nulla.

### 7.3 La guardia di coerenza rompe la partizione del KG — `SEMANTICAMENTE ERRATO`

`knowledge_query_service.py:353`: `if validated == 0 or acquired == 0: consolidated = 0`.

**PROVATO** (2 nodi verified, 1 signal, nessun candidate):

```
kg_nodes = 3
segnali/acquisiti/consolidati = 1/0/0     <- 2 nodi verified riportati come 0
somma = 1  !=  3                            <- partizione KG VIOLATA
```

`consolidated` non è un censimento del KG: è un sottoinsieme filtrato per coerenza.
La partizione `signal+acquired+consolidated == node_count` **non è un invariante globale**.

---

## 8. Inter-metric invariants

| Relazione | Classificazione | Prova |
|---|---|---|
| `candidate == pending+rejected+conflicting+validated` | **GLOBAL INVARIANT** | misurata 251 = 6+31+11+203; sintetica 7 = 7 |
| `labels[X] ⊆ counts[X]` | **GLOBAL INVARIANT** | misurata 237≤251, 245≤245, 203≤203, 9≤9, 3≤3 |
| `signal+acquired+consolidated == node_count` | **LOCAL INVARIANT (condizionale)** | 245+9+3=257 ✓ sul certificato; **1≠3** con guardia attiva |
| `consolidated ≤ acquired` | **NO INVARIANT** | bucket disgiunti; 5 > 1 raggiunto |
| `consolidation_level ≤ 1.0` | **NO INVARIANT** | 5.0 misurato → 500% |
| `Scartati == Duplicati` | **NO INVARIANT** | dead axis vs `source_hits` |
| `Ipotesi aperte == numero righe "• Ipotesi"` | **NO INVARIANT** | contatore = tutti gli aperti; render = `[:2]` |
| `Informazioni duplicate == Duplicati` | **NO INVARIANT** | popolazioni diverse |
| `acquired ⊇ consolidated` | **NO INVARIANT (path-dipendente)** | `aggregate()`: disgiunti · `acquisition_axes()`: `acquired = len(graph)+len(verified)`, `consolidated = len(verified)` → **superiore** |

**Difetto di contratto aggiuntivo:** `acquired` e `consolidated` hanno **nomi identici e
relazione di insiemi invertita** fra i due percorsi. Misurato sul fallback sintetico:
`acquired=2, consolidated=1` (superiore) vs `aggregate()` disgiunti. Una correzione a un
percorso romperebbe l'altro.

---

## 9. Determinism

**Render: `VERIFIED`.** 6 subprocess × 6 `PYTHONHASHSEED` (0/1/42/7/123/987654),
36 run, **1 solo hash** `08d1770a6b661de9` sull'output completo di `build_cognitive`
con `state_axes` e `evolution` fissati. Nessun timestamp, dict/set o random nell'output.

**Input: `NON RIPRODUCIBILE`.** Il render è deterministico *dato* il输入, ma due input
non sono ripristinabili dal canonical:

| Input | Persistito? | Conseguenza |
|---|---|---|
| `state_axes` (KG + CandidateStore) | sì | deterministico |
| `error_history` | sì (`persistence.py:1905`) | deterministico |
| `evolution.new_concepts` / `duplicates_removed` | derivato da memoria episodica (0/0/0) | deterministicamente 0 |
| `thoughts` / `hypotheses_open` | **NO** (0 occorrenze in `persistence.py`) | **runtime-only** |

**Conseguenza dichiarata:** la determinizzazione del render **non** rende la risposta
riproducibile. Serve prima una decisione di contract su `thoughts`.

---

## 10. A/B baseline vs current

**NON ESEGUITO.** Le quattro priorità sono difetti di **read path / etichettatura** già
presenti nel baseline: nessuna delle quattro stringhe renderizzate è stata introdotta
dalle modifiche di questa sessione (nessuna modifica al codice è stata fatta).

La misura A/B è **posticipata** a dopo la decisione di contract, perché il baseline e il
current divergerebbero solo in funzione della correzione scelta, e produrrebbe un report
A/B privo di significato. ** Dichiarata, non aggirata.

---

## 11. RED / GREEN su disco

**NON ESEGUITO** — nessuna correzione applicata, quindi nessun GREEN da produrre.

Capacità di fallire già dimostrata e disponibile per la fase di correzione:
- guardia `:353` con nodi verified → `consolidated` crolla a 0 (**misurato**);
- 5 verified / 1 acquired → `consolidation_level = 5.0` (**misurato**);
- `0.33834` → `f"{:.2f}"` = `"0.34"` (**misurato**, riproduce l'output reale).

---

## 12. Copertura test esistente (misurata)

| Chiave | File di test |
|---|---|
| `incomplete_concepts` | 1 |
| `duplicates_removed` | 7 |
| `documents_discarded` | 5 |
| `Error rate at` | 2 |
| **`hypotheses_open`** | **0** |
| `Limiti attuali` | 2 |

`tests/test_cosa_ho_appreso_state_axes.py` usa assi **sintetici**: non misura nessuno dei
quattro campi prioritari su stato reale.

---

## 13. Stato docs / quality matrix

**NON MODIFICATI** (richiedono GO). Da applicare solo dopo la decisione di contract:
- `backend/tests/quality_matrix.json`: 2 cluster nuovi
  (`limiti-attuali-dead-metrics`, `thought-accumulation-and-non-restorability`).
- `AGENTS.md`: sezione di audit semantico.
- `PROTECTED_FILES_BASELINE` / M8 / `.audit_p0_hashes.json`: **non toccati**.

---

## Definition of done

| Requisito | Stato |
|---|---|
| Matrice producer completa | ✅ |
| RCA A (`Concetti non ancora consolidati`) | ✅ `SEMANTICAMENTE ERRATO` |
| RCA B (`Informazioni duplicate`) | ✅ `CONTRACT GAP` + etichetta errata |
| RCA C (`Scartati`) | ✅ `CONTRACT GAP`, resta OPEN |
| RCA D (`Error rate 0.34`) | ✅ `SEMANTICAMENTE ERRATO` + riproduzione numerica esatta |
| Inter-metric invariants | ✅ 9 relazioni classificate |
| Determinism render 6×6 | ✅ 1 hash / 36 run |
| Determinism input | ✅ **NON riproducibile** (thoughts non persistiti) |
| RED/GREEN su disco | ⬜ nessuna correzione applicata |
| A/B baseline vs current | ⬜ **non eseguito**, dichiarato |
| Test deterministici | ⬜ da scrivere post-contract |
| Docs / quality matrix | ⬜ non modificati, attesa GO |
| GATE1 canonical | ✅ hash **e** mtime invariati |
| Codice di produzione modificato | ✅ **zero** |

---

## STATUS: PARTIAL

**CHANGES**
- Nessun file di codice, test, config o stato runtime modificato.
- Creato **solo** questo report di audit, **untracked**, non in staging.
- 3 probe isolate su copia (mai `main()` con `SAVE_PATH` sul file live) + 36 run determinismo.
- Trovati **6 difetti**: 4 della checklist (3 `SEMANTICAMENTE ERRATO`, 1 `CONTRACT GAP` aperto)
  + 2 extra (`Categorie sviluppate` statico, `Livello consolidamento` >100%),
  più la rottura della partizione KG dimostrata dalla guardia.

**TESTS**
- GATE1 `VERIFIED`: `state.json` `b32c9a2d…` / 6469977 B / mtime 1790804770 invariati;
  `users.json` `148e76bf…` invariato.
- Stack incumbent intatto: `run.sh 87208`, `uvicorn 87215`, `persistence_policy=read_only`.
- INV-11 rispettato: la costruzione diretta di un KG di prova è stata **bloccata** da
  `PermissionError` (corretto); i probe sintetici usano fakes, come i test esistenti.
- Determinismo render: 1 hash su 36 run.
- Riproduzione `0.34`: esatta (`mean(last5)=0.33834`).

**RISKS**
- Un server `read_only` **senza** `AEON_MAINTENANCE_MODE` (`maintenance_mode=false`) resta
  esposto al writer periodico ACOS: classe ambientale g39 già documentata, non introdotta qui.
- `thoughts` non persistiti ⇒ la sezione `Limiti attuali` **non è una funzione dello stato
  certificato**. Qualunque certificazione di questa risposta è valida solo su `Assi di acquisizione`.
- 2 difetti extra **non erano nella checklist**: se il perimetro di questa epic fosse
  ristretto ai 4 campi, Servono comunque una decisione (li ho scoperti, non li ho creati).

**NEXT HIGHEST-VALUE TASK**
Decisione di contract, in quest'ordine:
1. **`thoughts`**: persistare o declassare la sezione `Limiti attuali` a runtime-only dichiarato.
   È l'unico blocco che rende la risposta non riproducibile.
2. **`consolidation_level`**: denominatore corretto o clamp esplicito (oggi può rendere 500%).
3. **`:353`**: la guardia di coerenza deve sopprimere il *render*, non il *censimento* KG.
4. **Etichette**: `Categorie sviluppate` → censimento; `Informazioni duplicate` → chiarire
   la popolazione o rimuovere la riga; `Ipotesi aperte` + `• Ipotesi` → una sola rappresentazione.

**Attendere GO esplicito prima di qualsiasi modifica. Il commit richiede un GO separato.**
