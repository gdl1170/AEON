# /ask — latenza delle risposte deboli: misure e modifiche

Data: 11 dicembre 2026 — commit base `86ca8157`, working tree con le modifiche sotto.

## 1. Sintomo

Una `/ask` che produce una risposta debole (`no_knowledge` / `knowledge_gap`) costa
**10,06 s** (catalyst) e **10,10 s** (telescope) di mediana su 3 richieste a caldo,
mentre una risposta con conoscenza costa 53–96 ms. Il costo non è nella pipeline
cognitiva: `phase_durations_ms` ne registra ~20 ms (0,2%).

Profilo (`cProfile`, richiesta singola):

```
_maybe_question_driven_reprocess   5,0 s   api/routes/ask.py:599
  evaluate_triggers                5,0 s   core/source_continuum.py:1876
    expected_information_gain       ~s     core/source_continuum.py:1713   ×57
      _unit_eig_components                 core/source_continuum.py:1679   ×9.815
        match_document            10,2 s tot core/knowledge_gap_store.py:176 ×9.843
```

Causa: `evaluate_triggers` scandiva **tutte** le unità del Source Continuum
(4.911 su 29 sorgenti) contro **tutti** i gap in attesa (678 su 731), e pagava lo
stesso lavoro due volte (scan di curiosità, poi EIG per il piano).

## 2. Modifiche

| File | Modifica | Motivo |
|---|---|---|
| `core/knowledge_gap_store.py` | `_prepare_topic` / `_topic_of`: normalizzazione e token calcolati **una volta per gap** e memorizzati per `gap_id`, invalidati dal confronto con il topic grezzo | 878 token ricalcolati a ogni documento |
| `core/knowledge_gap_store.py` | `_matches`: regola riscritta in forma equivalente — `whole_match ⇒ token_match`, quindi la ricerca del topic intero serve solo quando `len(tokens) < min_tokens` | elimina 678 ricerche di stringa lunga per documento |
| `core/knowledge_gap_store.py` | token ordinati dal più lungo | `all()` corto-circuita sul token più selettivo |
| `core/source_continuum.py` | `expected_information_gain(..., gap_match=None, eig_cache=None)` e `_unit_eig_components(..., gap_match=None)` | seam per la cache, default invariato |
| `core/source_continuum.py` | `evaluate_triggers`: `eig_cache` e `gap_memo` **locali alla chiamata** | una sola EIG per unità, un solo match per testo; nessuna cache persistente |

Nessuna cache globale o persistente: entrambe le strutture vivono quanto la
singola `evaluate_triggers`.

## 3. Equivalenza

- `tests/test_knowledge_gap_index.py` (13 test): confronto call-for-call con
  l'algoritmo originale su una tabella di input scomodi (stati, topic di una
  parola, punteggiatura, maiuscole, unicode, `min_tokens` 1/2/3, `related_to`,
  cap a 10, ordine di inserimento) + equivalenza randomizzata con seme fisso +
  la cache (una preparazione per gap, invalidazione al cambio di topic, nessuna
  preparazione se non ci sono gap in attesa).
- `tests/test_source_continuum_eig_reuse.py` (4 test): al più una EIG per unità
  per valutazione, al più un match per testo distinto, la cache non sopravvive
  alla chiamata, forma di `triggers_fired`/`plan` invariata.
- **Suite live**: tutte le **4.911** unità reali di `state.json` confrontate con
  l'algoritmo originale → **0 differenze**, 46.174 hit totali.
- Regressione: 77 passed (knowledge gap, source evolution, knowledge retrieval,
  cognitive pipeline, m7 ask e2e, request metrics). `ruff` pulito.

## 4. Misure (stesso harness, TestClient, 3 richieste a caldo, mediana)

| Query | prima | dopo | Δ |
|---|---|---|---|
| "What is a catalyst?" | 10.059 ms | **3.768 ms** | −6,3 s (2,7×) |
| "What is a telescope?" | 10.103 ms | **3.832 ms** | −6,3 s (2,6×) |
| con conoscenza (elefante/proteina) | 53–96 ms | 53–96 ms | invariato |
| cache hit | <1 ms | <1 ms | invariato |

Conteggi per richiesta debole: EIG **9.815 → 4.911** (una per unità), match
**9.843 → 4.654** (tutti testi distinti).

## 5. Perché non si scende sotto ~3,8 s (misurato, non stimato)

Il residuo è `4.654 documenti × 0,82 ms`. Il documento medio è **1.947 byte** e i
token distinti sono **565**: la presenza per sottostringa costa da sola ~0,52 ms
per documento. Alternative provate e **scartate con misura**:

| Idea | Misura | Esito |
|---|---|---|
| Prefiltro a 3-grammi rari | 0,9× (grammi troppo comuni nel testo inglese) | scartato |
| Memo dei token distinti per documento | 1,3× → nessun guadagno nella richiesta | scartato |
| Indice invertito token→gap (prototipo) | 1,4× sul match, molta più complessità | non implementato |
| Alternanza `re` su 565 token | 439 ms vs 157 ms del ciclo `in` (0,4×) | scartato |
| `regex` con `overlapped` | modulo disponibile, ma stessa classe di costo | scartato |

Pavimento teorico restando esatti: ~1,5 s. Per andare sotto serve una decisione
architetturale, non un'ottimizzazione.

## 6. Due opzioni che richiedono una decisione (non implementate)

**A. Eseguire l'hook dopo la risposta** (coda/background).
Toglie ~3,8 s dalla coda. Cambia il payload: oggi
`structured_answer.question_driven_reprocessing` contiene topics, `triggers_fired`
ed `executed` con i segmenti riprocessati; diventerebbe vuoto o ottimistico.

**B. Limitare il trigger di curiosità ai `demand_topics` sul percorso question-driven.**
Evidenza che oggi il piano non dipende dalla domanda: due domande non correlate
("Warmup about nothing" e "What is a telescope?") selezionano **lo stesso**
segmento (`src_f8b5593e192a` / `seg_49`, EIG 0,7725), perché `evaluate_triggers`
marca per curiosità *qualsiasi* sorgente con almeno un gap match, ignorando i
topic della domanda. Cambia quali sorgenti vengono riprocessate (e riduce il
costo a poche unità, perché lo scan diventerebbe per-topic).

## 7. Rischi residui

- L'hook resta **fuori** dal ledger delle fasi: `phase_durations_ms` continua a
  coprire il 24–68% di una richiesta con conoscenza e ~0,2% di una debole. Se
  l'hook resta sincrono, va registrato come voce propria.
- `evaluate_triggers` marca sorgenti anche in un runtime read-only: il
  riprocessamento non persiste (warning `sidecar write refused`), quindi il
  lavoro viene speso e perso a ogni richiesta debole.
- `state.json` verificato intatto dopo tutte le misure: 48.065.111 byte,
  sha256 `78cc9c942115…`, mtime 5 dicembre 2026.
