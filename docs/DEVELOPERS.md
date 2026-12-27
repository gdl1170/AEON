# AEON: guida per sviluppatori

Verificata sul codice il 24 dicembre 2026 (commit `e0c848e2`). In caso di dubbio valgono il codice e i test.

AEON estrae relazioni dai documenti, le valida, le scrive in un grafo di conoscenza e risponde citando le fonti. Non usa modelli generativi. L'unico modello neurale preaddestrato è un encoder di frasi a 384 dimensioni (`all-MiniLM-L6-v2`), usato per la somiglianza.

**Tre regole da conoscere prima di toccare il codice:**

1. Una relazione entra nel grafo solo tramite `submit_candidate` e `validate_candidate`. Nessuna scorciatoia.
2. Una relazione ha come prova la frase estratta dalla fonte. Un testo generato o una somiglianza non sono prove.
3. Senza prove si risponde "Non lo so". Meglio astenersi che affermare qualcosa di non sostenuto.

## 1. Avvio rapido

Servono Python 3.14, Node.js 20 o successivo e npm 10 o successivo. Dalla radice del repository:

```bash
make install
```

```bash
./run.sh
```

`make install` crea `backend/.venv`, installa le dipendenze e aggiunge `aeon_core` dalla radice: senza quel pacchetto il backend non parte. Al primo avvio viene scaricato l'encoder.

| Comando | Effetto |
|---|---|
| `./run.sh` | Sola lettura: `state.json` non viene mai scritto |
| `./run.sh --persist` | Scrive `backend/state.json` durante l'attività e alla chiusura |
| `./run.sh --check` | Mostra il ruolo e se la porta è libera, senza avviare nulla |
| `AEON_PORT=8001 ./run.sh` | Backend su un'altra porta |

- Backend: `http://localhost:8000`, documentazione interattiva su `/docs`
- Interfaccia: `http://localhost:3000`, che inoltra `/api/v1/*` al backend

Su uno stesso stato può scrivere un solo processo, grazie a un lock. Un secondo avvio sulla stessa porta si ferma e indica chi la occupa.

## 2. Mappa del repository

| Percorso | Contenuto |
|---|---|
| `backend/main.py` | App FastAPI, ciclo di vita, middleware, lettura in sottofondo |
| `backend/api/routes/` | Un modulo per area, registrato nella lista `routers` di `__init__.py` |
| `backend/core/state_manager.py` | `AEONState`: crea e collega i componenti |
| `backend/core/` | La logica: conoscenza, risposta, memorie, ciclo di vita |
| `backend/tests/` | Test, benchmark in `rc10_benchmark/`, registro `quality_matrix.json` |
| `aeon_core/` | Etica, protocollo formale e motore di importazione, usati dal backend |
| `frontend/` | Next.js 14: `components/`, `stores/`, `config/navigation.ts`, `locales/` |
| `AGENTS.md` | Regole del progetto e storia delle decisioni |

I file da leggere per primi, tutti in `backend/core/`: `knowledge_extraction.py`, `knowledge_acquisition_engine.py`, `cognitive_router.py` e `source_definitions.py`.

## 3. Il percorso della conoscenza

```text
file, web, API
   │
SourceContinuum            divide in unità e le conserva
   │
extract_knowledge          frase → (soggetto, predicato, oggetto) + frase originale
   │                       ALIE rilegge la stessa frase, completa e propone (AEON_LINGUISTIC_ENGINE)
   │
submit_candidate           stato "pending" in CandidateKnowledgeStore
   │
ValidationPipeline         nove validatori, soglia finale 0,55
   │                       la lettura grammaticale (AEON_LINGUISTIC_ENGINE)
   │                       e il controllo del significato (AEON_KNOWLEDGE_QUALITY)
   │
   ├─ pending              dubbia: aspetta una persona nel pannello Qualità
   ├─ rejected             non entra nel grafo
   ├─ conflicting          non entra nel grafo, viene dichiarato
   └─ validated            arco nel grafo con regola "validated:<candidate_id>"
```

Dopo la validazione, gli hook del motore di acquisizione (KAE) aggiornano memoria evolutiva, memoria semantica e neuroni.

| Modulo | Responsabilità |
|---|---|
| `source_continuum.py` | Fonti, unità di testo, riletture |
| `knowledge_extraction.py` | Regole di estrazione in italiano e inglese |
| `relation_validator.py`, `concept_validation_layer.py` | Predicati ammessi e qualità delle etichette |
| `validation_pipeline.py` | I nove validatori, che non modificano il candidato |
| `conflict_semantics.py` | Distingue un conflitto da due fatti compatibili |
| `knowledge_acquisition_engine.py` | Porta di scrittura della conoscenza |
| `enhanced_knowledge_graph.py` | Grafo, alias, `RELATION_TAXONOMY` con 60 predicati |
| `evidence_census.py` | Unico classificatore delle prove: estratta, generata, assente |
| `linguistic/` | ALIE: lingua, grammatica, significato delle parole, chi fa che cosa. Interpreta e propone, non decide che cosa è vero. Non scrive mai nel grafo |
| `integrity/` | L'ultimo controllo di una risposta: affermazioni, prove, rumore, contesto, dieci verifiche. Legge soltanto. Vedi `docs/AEON_RAGIONAMENTO_E_PROVE_2026-12-27.md` |
| `quality/` | Quanto vale la conoscenza: controlli sulle relazioni, tipi, evidenze, stati, conflitti, metriche. Non scrive mai nel grafo |

### Esempio eseguibile

Lavora solo in memoria e non tocca lo stato. Salvalo fuori dal repository come `esempio.py` e lancialo da `backend/`, sostituendo il percorso:

```bash
PYTHONPATH=.:.. .venv/bin/python3 /percorso/esempio.py
```

```python
import hashlib

import numpy as np

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_extraction import extract_knowledge, submit_extracted_knowledge


def embed(text):  # deterministico: sostituisce l'encoder per il grafo
    seed = int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)
    return np.random.default_rng(seed).normal(size=384)


kg = EnhancedKnowledgeGraph()
kae = KnowledgeAcquisitionEngine(knowledge_graph=kg, embed_fn=embed)

text = "Il Quorbit è un linguaggio di programmazione. Il Quorbit usa Python."
result = extract_knowledge(text, source="file:demo.txt")
summary = submit_extracted_knowledge(
    kae, result, source="file:demo.txt", context=text, confidence_bonus=0.2)

for candidate_id in summary["candidate_ids"]:
    print(kae.validate_candidate(candidate_id))
for edge in kg.edges:
    print(kg.nodes[edge.source_id].label, edge.relation_type, kg.nodes[edge.target_id].label)
```

Risultato:

```text
validated
validated
Quorbit is_a linguaggio di programmazione
Quorbit uses Python
```

`confidence_bonus=0.2` è il valore usato dai percorsi di lettura dei documenti. Senza, queste due relazioni si fermano a 0,473 e vengono respinte. Anche `source` conta: la classe prima dei due punti (`file:`, `web:`, `document:`) determina l'affidabilità.

## 4. Il percorso della risposta

`POST /api/v1/ask` riceve `{"question": "..."}`.

```text
api/routes/ask.py                cache, comandi, calcoli
   │
CognitiveQueryRouter             calcolo, premesse, azione, trasformazione, conoscenza…
   │
AskApplicationService.run        coordina le fasi
   │
CognitiveRouter.process          etica, ricerca, ragionamento, composizione
   │
risposta con fonti, confidenza e traccia
```

| Modulo | Quando interviene |
|---|---|
| `cognitive_query_router.py`, `math_functions.py` | Calcoli: solo se l'espressione è tutta la richiesta |
| `premise_reasoning.py` | Premesse scritte nella domanda: non legge il grafo |
| `relation_verbalizer.py` | Relazione → frase italiana, domande sì/no |
| `source_definitions.py` | Citazioni testuali dai documenti |
| `quote_fit.py`, `question_wordings.py` | Solo con `AEON_CAREFUL_ANSWERS`: la frase deve dare ciò che è chiesto; altri modi di porre la domanda |
| `causal_chain.py`, `what_if.py` | "Perché…" e "Cosa succederebbe se…" |
| `cognitive/abstention.py`, `knowledge_explanation.py` | "Non lo so" e la sua motivazione |

Contratti da mantenere:

- Una citazione è una frase intera della fonte, mai ricomposta.
- Solo gli archi con prova `extracted` possono essere affermati. Gli altri si dichiarano.
- Una relazione assente non è un "No". Serve un'esclusione dichiarata (`disjoint_with`).
- Quando `CognitiveRouter` si astiene, la confidenza resta al massimo 0,39. "Non lo so calcolare" nasce invece prima, in `ask.py`, e oggi mostra 100%: è un difetto noto.
- I moduli di risposta non scrivono nel grafo.

Le sei fasi (`comprensione`, `retrieval`, `multihop`, `verifica`, `confidenza`, `composizione`) sono pubblicate come eventi `answer.stage` su `/api/v1/stream/cognitive`.

## 5. Stato e persistenza

Lo stato è `backend/state.json`, con file collegati in `backend/state_assets/`. Non è tracciato da git.

- La scrittura è atomica, con copie `state.json.bak.*` e un manifest di controllo.
- Senza il ruolo `authorised` lo stato non viene scritto, nemmeno con `force=True`.
- Uno stato caricato solo in parte non viene mai sovrascritto.
- Gli altri file persistenti del backend passano da `core/state_artifacts.py`.

**Non provare modifiche sullo stato reale.** `AEON_DATA_DIR` sposta i file di supporto, non `state.json`, che si trova sempre accanto alla cartella `core/`. Per una prova completa copia `backend/` e `aeon_core/` in un'altra cartella, senza `uploads/`, e avvia la copia su un'altra porta.

## 6. Variabili d'ambiente principali

| Variabile | Predefinito | Uso |
|---|---|---|
| `AEON_PERSISTENCE_POLICY` | sola lettura | `authorised` abilita la scrittura |
| `AEON_MAINTENANCE_MODE` | spenta | `1` congela lo stato |
| `AEON_ENV` | `development` | `production` attiva le regole più severe |
| `AEON_BIND_HOST` | `127.0.0.1` | Indirizzo di ascolto usato da `run.sh` |
| `AEON_BACKGROUND_READING` | attiva | `0` ferma la lettura in sottofondo |
| `AEON_CAREFUL_ANSWERS` | spenta | `1` attiva i controlli sulle frasi citate e i calcoli scolastici |
| `AEON_KNOWLEDGE_QUALITY` | attiva con `run.sh` | Le relazioni dubbie aspettano una persona; il report conta solo ciò che regge ai controlli. `0` per tornare indietro |
| `AEON_LINGUISTIC_ENGINE` | attiva con `run.sh` | Una relazione entra nel grafo solo se la grammatica della sua frase la dice; ALIE propone ciò che l'estrattore non vede. `0` per tornare indietro |
| `AEON_ANSWER_GATE` | attiva con `run.sh` | Ogni risposta viene divisa in affermazioni e confrontata con le fonti; ciò che nessuna frase sostiene viene tolto. `0` per tornare a prima |
| `AEON_COMPACT_STATE` | attiva con `run.sh` | Formato compatto. Prima di tornare a codice vecchio: `0` e un salvataggio |
| `AEON_API_KEY`, `AEON_JWT_SECRET` | vuote | Autenticazione |
| `AEON_ALLOWED_ORIGINS` | interfaccia locale | Origini ammesse dal browser |

In sviluppo, senza chiave API, le richieste locali hanno accesso completo. Non esporre AEON in rete con le impostazioni di sviluppo.

## 7. Modifiche comuni

### Aggiungere una forma di frase all'estrattore

1. Scrivi un test con la frase reale e la relazione attesa. Aggiungi casi negativi: negazione, ipotesi, domanda.
2. Modifica `core/knowledge_extraction.py`. Se il predicato è nuovo, aggiungilo a `RELATION_TAXONOMY` e a `relation_verbalizer.py`.
3. Con ALIE acceso la relazione entra solo se la legge anche la grammatica: prova la frase in `POST /api/v1/linguistic/analyze` o nel pannello.
4. Esegui il benchmark: la precisione non deve calare.

Non abbassare le soglie per far passare un caso.

### Aggiungere un endpoint

1. Crea o estendi un modulo in `api/routes/` e registralo nella lista `routers`.
2. Le scritture sotto `/api/v1/` richiedono il ruolo `poweruser`, salvo i prefissi in `USER_WRITE_ALLOWLIST` (`core/security.py`).
3. Dichiara i percorsi fissi prima di quelli con parametro. `test_route_shadowing.py` lo controlla.

### Aggiungere un pannello all'interfaccia

1. Aggiungi la voce in `config/navigation.ts` e il componente in `components/app/TabContent.tsx`.
2. Inserisci i testi in `locales/it.ts` e `locales/en.ts`.
3. Mostra solo valori misurati: se un dato manca scrivi "non misurato", non zero.
4. Per gli aggiornamenti usa `lib/polling.ts` o `lib/liveStream.ts`.

Logo e scritta AEON non si modificano.

## 8. Test

La suite conta circa 530 file e 8.700 test. **Esegui un processo per modulo**: i moduli condividono uno stato globale e possono influenzarsi.

I comandi seguenti si lanciano da `backend/`. Un modulo:

```bash
.venv/bin/python3 -m pytest tests/test_math_requests.py -p no:randomly -o addopts='' -q
```

Tutta la suite, cinque moduli alla volta:

```bash
JOBS=5 PYTHON=.venv/bin/python3 scripts/run_tests.sh
```

È lo stesso comando dei controlli di GitHub. Lì lo stato salvato di AEON non c'è, quindi i test elencati in `tests/saved_state.py` vengono saltati.

Benchmark, su un nodo isolato:

```bash
.venv/bin/python3 tests/rc10_benchmark/run_node.py --discard-node --out /tmp/aeon_bench
```

Stile e interfaccia:

```bash
.venv/bin/ruff check .
```

```bash
(cd ../frontend && npx tsc --noEmit && npm test)
```

**Fallimenti già noti: 5.** Dipendono dallo stato reale, che è cresciuto. Si trovano in `experimental/test_experimental_answer_mode.py`, `experimental/test_experimental_benchmark.py` (2), `experimental/test_g2_chain.py` e `test_p1_processing_path_source.py`. Con uno stato diverso il risultato può cambiare.

Un errore di chiusura che cita `[EXTERNAL_WRITER]` di solito indica che un AEON acceso ha scritto un file durante il test. Ripeti il modulo ad AEON spento.

Se una modifica voluta cambia le risposte del benchmark, aggiorna `FROZEN_RUN_DIGEST` in `test_rc10_benchmark_gate0.py`, conserva il valore precedente e spiega il motivo.

## 9. File protetti

`PROTECTED_FILES_BASELINE` in `core/fase518.py` contiene l'impronta di alcuni file, tra cui `ask.py`, `persistence.py`, `knowledge_acquisition_engine.py`, `validation_pipeline.py` e quelli di `core/answer/`. Se ne modifichi uno, i controlli di integrità falliscono.

1. Ottieni prima l'autorizzazione del responsabile del progetto.
2. Modifica, prova e verifica che sorgente, modulo caricato e file su disco coincidano.
3. Registra la nuova impronta conservando la precedente e il motivo.

Prima di chiedere l'autorizzazione, verifica se la correzione può stare in un file non protetto.

## 10. Prima di proporre una modifica

- [ ] Il test nuovo falliva prima della correzione
- [ ] I moduli vicini e la suite completa non hanno nuovi fallimenti
- [ ] Il benchmark è invariato, oppure la differenza è spiegata
- [ ] `ruff` e `tsc` sono puliti
- [ ] Nessuna soglia, scrittura nel grafo o file protetto è cambiato senza accordo
- [ ] `state.json`, `users.json` e chiavi non sono inclusi
- [ ] `AGENTS.md` e `quality_matrix.json` riportano il cambiamento

## 11. Debiti noti

- `cognitive_router.py` supera le 5.400 righe e concentra troppe responsabilità.
- L'estrazione dai libri reali è debole: circa una relazione su cinque è giusta e completa; tra quelle che superano i controlli, una su due (50 lette a mano).
- `candidate_knowledge.merge` (protetto) conta ancora come conferma una frase ripetuta: la correggono i controlli in `quality/`, che ricalcolano le conferme.
- Il grafo è frammentato: il 90% dei concetti ha un solo collegamento.
- `semantic_learning_layer.py` contiene ancora `learn()` e `import_profile()`, che scrivono senza validazione. Il programma non li usa e un test avvisa se un altro modulo in `core/` chiama direttamente quelle scritture.
- `GET /api/v1/language/concepts` e `GET /api/v1/source-continuum/sources` restituiscono circa 29 e 15 MB.
- Next.js 14 va aggiornato alla versione 16 prima di esporre l'interfaccia in rete.
- I pannelli Realtà, Validazione, DCF e AEML non ricevono dati.

## 12. Altri documenti

| Documento | Nota |
|---|---|
| [AEON_REPORT_2026-12-24.md](AEON_REPORT_2026-12-24.md) | Misure e limiti attuali |
| [AEON_QUALITA_COGNITIVA_2026-12-25.md](AEON_QUALITA_COGNITIVA_2026-12-25.md) | Controlli sulla qualità della conoscenza: architettura, misure, limiti |
| [feature_flags.md](feature_flags.md) | Interruttori della pipeline, settembre 2026 |
| [../API.md](../API.md) | Settembre 2026: fa fede `/docs` |
| [../ARCHITECTURE.md](../ARCHITECTURE.md), [../CONTRIBUTING.md](../CONTRIBUTING.md) | Di luglio 2026, in parte superati |
| [architecture.md](architecture.md), [testing.md](testing.md) | Di agosto 2026, in parte superati |
