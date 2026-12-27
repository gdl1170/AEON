# ADR — Il doppio stack `aeon_core` / `backend/core` (P4, 2026-12-05)

**Stato:** opzione A approvata dall'owner il 2026-12-05; punti 1 e 3 applicati (vedi §7). Punto 2 aperto.
**Vincolo:** `ethics` e `import_engine` sono usati in produzione: non si rimuovono senza sostituto.

## 1. Contesto misurato

| quantità | valore |
|---|---|
| moduli / righe di `aeon_core` | 170 / 17.305 |
| moduli caricati da **qualsiasi** import di `aeon_core` | 168 (il `__init__.py` della radice importa quasi tutto) |
| tempo di import | 1,5 s (una volta per processo) |
| classi con lo stesso nome in `aeon_core` e `backend/core` | 40 su 288 / 916 |

### Uso reale dal backend (6 import in 3 file, tutti lazy)

| file backend | cosa usa | da quando | scrive il KG? |
|---|---|---|---|
| `core/state_manager.py:853` | `ethics.ethical_core.EthicalCore` → `EthicalRouter`, `EthicalNudgeEngine` | storico | no |
| `core/file_import_integration.py:25-34` | `import_engine` (`ImportPipeline`, `ExtractedConcept/Relation`, `CognitiveEvent`) | storico | solo via KAE (`submit_candidate` + `validate_candidate`), fail-closed |
| `core/formal_protocol.py:184,201` | `runtime.cognitive_runtime.CognitiveRuntime` + `models.experience.Experience`: protocollo P30..P1 e gate etico P3 a ogni domanda | 2026-11-06 | no |

Test che importano `aeon_core`: 8 moduli alla radice (`tests/`) e 2 in `backend/tests/`.

### Stato del runtime `aeon_core`

`formal_protocol` tiene **un solo** `CognitiveRuntime` per tutta la vita del processo. Il suo stato è
in memoria, non entra nel canonical e si azzera a ogni riavvio. Le sue strutture (`KnowledgeGraph`,
`WorldModel`, `GlobalWorkspace`, `SelfModel`, `EpisodicMemory`, …) sono **parallele** a quelle del
backend, che sono le uniche a produrre risposte e conoscenza persistita.

## 2. Problemi trovati

### 2.1 Il runtime rallenta a ogni domanda (difetto di prestazioni, non noto)

Misura isolata (stesso input, 600 domande, processo pulito):

| domande già processate | latenza p50 per domanda |
|---|---|
| 0–50 | 10,9 ms |
| 100–150 | 94,5 ms |
| 250–300 | 348,7 ms |
| 400–450 | 761,2 ms |
| 550–600 | 1.787,5 ms |

Il grafo del runtime cresce senza limite (875 oggetti dopo 600 domande) e due passaggi confrontano
**tutte le coppie** di oggetti con una similarità in Python puro (`cognitive_object.similarity`,
1,69 milioni di chiamate per 20 domande con circa 390 oggetti):

- `protocol/cognitive_protocol.py:_phase7_metacognitive` circa 64% del tempo. Calcola la similarità
  di ogni coppia **prima** di controllare che entrambi gli oggetti siano `FACT`, e il runtime non ne
  contiene nessuno (misurati 322 CONCEPT, 57 DEDUCTION, 11 EXPERIENCE). Tutto il lavoro è sprecato.
- `neural/abstraction_network.py:_cluster` circa 35% del tempo. Il clustering è O(n²) su tutti gli
  oggetti.

Sul server vivo, oggi (7 transizioni dal riavvio), la latenza è 7 ms. Il registro del 2026-11-06
riportava circa 36 ms. Il costo cresce con l'uptime: dopo qualche centinaio di domande `/ask`
aggiunge secondi.

### 2.2 La superficie dichiarata è ferma a prima del 2026-11-06

`core/aeon_compat.py` (guardia S8 contro la divergenza fra i due alberi) fissa solo `import_engine` ed
`ethics`. Non fissa `runtime.cognitive_runtime`, `models.experience` e il protocollo, usati a ogni
domanda dal 6 novembre. Una divergenza in quella parte non farebbe fallire nessun test di superficie.

### 2.3 Nomi duplicati

40 classi hanno lo stesso nome nei due alberi (`KnowledgeGraph`, `WorldModel`, `GlobalWorkspace`,
`SelfModel`, `ConceptExtractor`, `CognitiveRuntime`, `EpisodicMemory`, `KnowledgeState`, …). Non c'è
un conflitto a runtime (namespace diversi), ma è un rischio di lettura e di import sbagliati.

## 3. Opzioni

| | descrizione | costo | rischio | effetto su ethics/import_engine |
|---|---|---|---|---|
| **A** | Tenere il doppio stack. Correggere 2.1 e 2.2. | basso | basso | invariato |
| **B** | Ridurre `aeon_core` al sottoinsieme usato. | alto: il runtime da solo raggiunge 168 moduli, quindi ridurre significa togliere funzioni al protocollo P30..P1 | medio | invariato |
| **C** | Il backend usa direttamente le singole fasi del protocollo (etica P3 e le fasi richieste), senza `CognitiveRuntime` completo. | medio | medio: cambia cosa produce `GET /state/formal` | invariato |
| **D** | Spostare in `backend/core/formal/` le parti usate ed eliminare il pacchetto. | molto alto: 40 nomi in conflitto, 10 moduli di test, CI e Docker | alto | da migrare con sostituto |
| **E** | Togliere il runtime dal percorso `/ask` e tornare a prima del 2026-11-06. | basso | perde la dichiarazione della presentazione (protocollo P30..P1 per domanda) e il gate etico P3 | invariato |

## 4. Raccomandazione

**A adesso, poi si rivaluta C.**

1. **Phase 7: filtrare prima per tipo.** Calcolare la similarità solo sulle coppie `FACT`/`FACT`. Il
   risultato è identico per costruzione: un conflitto è registrato solo per coppie `FACT`. Nessun flag
   necessario, perché non cambia alcun output. Test: confronto dell'output di `process()` prima e dopo
   su una sequenza fissa, più la latenza.
2. **`_cluster` e crescita del grafo.** Limitare il clustering a una finestra recente oppure dare un
   limite al grafo del runtime. **Cambia l'output** delle fasi di astrazione, quindi va dietro un flag
   spento di default e richiede GO. Alternativa senza cambio di semantica: vettorializzare la
   similarità. L'ordine delle somme però cambia l'ultima cifra dei float e può spostare confronti con
   soglia, quindi va provata con un confronto byte per byte prima di dichiararla equivalente.
3. **Aggiornare `aeon_compat.py`** per fissare `runtime.cognitive_runtime.CognitiveRuntime`,
   `models.experience.Experience` e i metodi usati da `formal_protocol` (`process_experience`). Il
   test S8 esistente coprirà così la superficie reale.
4. Dopo 1–3, misurare di nuovo e decidere fra A definitiva e C.

## 5. Decisioni richieste all'owner

1. Approvare l'opzione A con i punti 1 e 3 (nessun cambio di output).
2. Per il punto 2: limite con flag spento di default, vettorializzazione, oppure niente.
3. Se, dopo la nuova misura, aprire l'analisi di C.

## 6. Fuori perimetro

Nessuna rimozione di moduli. Nessuna modifica a `ethics` o `import_engine`. Nessun cambio al
canonical: lo stato del runtime `aeon_core` non è persistito.

## Riproduzione delle misure

- Latenza e crescita: `CognitiveRuntime()` nuovo, 600 chiamate
  `process_experience(Experience(raw_input=f"Domanda numero {i}: cos'è il concetto {i%37}?"))`, finestre
  da 50.
- Profilo: `cProfile` sulle domande 250–270 dopo 250 di riscaldamento.
- Uso: `grep` degli import `aeon_core` in `backend/` (test esclusi), chiusura statica degli import via AST.

## 7. Applicato (2026-12-05)

- **Punto 1, fase 7.** Solo le coppie `FACT`/`FACT` vengono confrontate, in ordine di inserimento.
  Output identico: stesso digest (`ff3edb702dc87b26`) su 300 domande con il codice vecchio e con il
  nuovo, con il pacchetto vecchio verificato come caricato. Latenza p50 sulle domande 250–300:
  336,5 → 120,6 ms; dopo 600 domande: 1.787,5 → 395,3 ms. La crescita residua viene da `_cluster`
  (punto 2, non applicato). Test: `tests/test_aeon_core_phase7_fact_filter.py` (4).
- **Punto 3, superficie.** `core/aeon_compat.py` fissa anche `CognitiveRuntime.process_experience`,
  `Experience.raw_input`, `PhaseResults.phase1..phase30` e `Phase3Output.action/warnings`.
  Test: `backend/tests/test_aeon_compat_runtime_surface.py` (4).
