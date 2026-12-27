# AEON Core: verifica architetturale reale

**Data audit:** 2026-08-12  
**Fonte di verità:** codice presente in `backend/core`, `backend/api`, `backend/tests`.  
**Decisione:** `BLOCKED`, non `READY_FOR_CUTOVER`.

## A. Modello architetturale

Il modello desiderato è evolutivo e non è una pipeline RAG:

```text
SOURCE
  -> INGESTION / ROUTING
  -> PARSING / EXTRACTION
  -> COGNITIVE OBJECT
  -> CANDIDATE STORE
  -> VALIDATION PIPELINE
  -> KAE AUTHORITY
  -> PROVENANCE + VERIFIED KG
  -> KNOWLEDGE STATE
  -> MEMORY PROMOTION
  -> REASONING / METACOGNITION / EVOLUTION
  -> nuovi segnali
```

Nel codice attuale questa catena esiste come insieme di componenti e gate, ma non tutti i flussi applicativi convergono sempre sul percorso completo. Il punto più evidente è il fallback legacy di `backend/core/web_ingestion.py`: quando il KAE non è disponibile, il percorso può usare una scrittura in memoria basata sulla confidence. Questo è compatibile solo come fallback legacy esplicitamente isolato, non come implementazione della conoscenza verificata.

## B. Layer effettivamente presenti

| Layer | Moduli reali | Stato verificato |
|---|---|---|
| Input | `backend/api/routes`, `web_scanner.py`, upload/file routes, conversazioni | Implementato |
| Routing | `api/routes/__init__.py`, `file_knowledge_router.py`, `cognitive_memory_router.py`, `conversation_knowledge_router.py` | Implementato, con compatibilità legacy |
| Parsing/extraction | `knowledge_extraction.py`, `web_scanner.py`, moduli `core/cognitive` | Implementato |
| Candidate | `candidate_knowledge.py`, CandidateStore e persistence | Implementato |
| Validation | `validation_pipeline.py` | Implementato e testato, ma la convergenza dipende dal chiamante |
| Acquisition authority | `knowledge_acquisition_engine.py` | Implementato |
| KG authority | `kg_authority_router.py`, `graph_ingestion.py`, `enhanced_knowledge_graph.py` | Implementato e sottoposto ad audit |
| Provenance | campi e guard nei candidati/KG/report | Parziale, va verificata per ogni consumer |
| KnowledgeState | `knowledge_state.py`, `KnowledgeQueryService` | Autorità prevista e usata per i contatori |
| Memory | `evolutionary_memory.py`, `cognitive_memory_controller.py`, `memory_promotion_router.py` | Router di promotion presente; fallback legacy ancora esiste |
| Reasoning | `core/cognitive`, runtime e router cognitivi | Implementato come sottosistema separato |
| Metacognition | metriche, audit, contradiction/inference components | Parziale, non equivalente a KnowledgeState |
| Evolution | `evolutionary_memory.py`, learning controllers | Implementato, ma non ogni esperienza è conoscenza |
| Safety/rollout | `fase515.py`, `fase516.py`, `fase517.py`, `fase518.py` | Gate attivi, release ancora bloccata |

## C. Cognitive Object

Un oggetto cognitivo è il contratto concettuale tra estrazione e autorità. Nel codice non esiste un unico tipo universale con tutti i campi richiesti dal modello. I dati sono distribuiti tra articoli web, risultati di extraction, `CandidateKnowledge`, validation result, provenance KG e memoria. Pertanto `RAW INFORMATION`, `EXTRACTED OBJECT`, `CANDIDATE`, `VALIDATED` e `CONSOLIDATED` sono distinguibili operativamente, ma non sempre rappresentati da una singola struttura uniforme.

## D. Catena di autorità

La catena verificata è:

```text
CandidateKnowledge
 -> ValidationPipeline
 -> VALIDATED
 -> KnowledgeAcquisitionEngine
 -> authorized KG write
 -> provenance + verified node/edge
 -> KnowledgeState update
 -> MemoryPromotionRouter
 -> consolidated memory
```

La promozione tramite confidence o `verified=True` isolato è vietata dal router nel percorso knowledge quando il flag di authority è attivo. Il comportamento legacy resta disponibile quando il flag è OFF. L'audit FASE 5.16 restituisce, nell'ultimo controllo disponibile, `unsafe_paths=0`, `unknown_paths=0`, `coverage_percent=100.0`, `knowledge_chain_complete=True`, `memory_chain_complete=True`, `kg_chain_complete=True`.

Questi risultati attestano l'inventario statico e i gate del perimetro auditato, non dimostrano da soli la correttezza di ogni consumer runtime.

## E. Flussi reali

### Web
`web_scanner.py` acquisisce e normalizza pagine, genera acquisition history e deduplica URL+contenuto. `web_ingestion.py` estrae e inoltra al percorso candidate/KAE quando disponibile. Le prove web precedenti hanno prodotto 47 passaggi su web/file/API. Restano da chiudere report per-acquisition, anomalie di extraction e regressione completa.

### File
Le route file usano `file_knowledge_router.py` e il percorso di ingestion. Il percorso moderno deve terminare in candidate, validation, KAE, KG e KnowledgeState; i percorsi legacy sono mantenuti e devono essere trattati come modalità compatibile, non come autorità knowledge.

### Conversazione e cognitive learning
`conversation_learning.py`, `semantic_learning_layer.py`, `cognitive_learning_controller.py` e `cognitive_memory_controller.py` gestiscono esperienza, contesto e apprendimento. Questi output non sono automaticamente conoscenza verificata: necessitano del percorso candidate/validation/KAE quando devono aggiornare il Knowledge Graph o lo stato consolidato.

### API
`backend/api/routes/__init__.py` è il router attivo importato da `main.py`. `backend/api/routes.py` è un artefatto monolitico shadowed/dead escluso dall'audit runtime. Non deve essere usato come prova di un flusso attivo.

## F. Tre memorie

1. **Memoria dinamica:** working/episodic/ephemeral, candidati ed evidenze intermedie.
2. **Stato cognitivo:** KG, KnowledgeState e rappresentazioni usate dai moduli cognitivi.
3. **Storage secondario:** persistence, snapshot, audit, candidate e dati sorgente.

La separazione è architetturalmente presente, ma la presenza del fallback confidence-based in `web_ingestion.py` è una discrepanza residua rispetto al modello desiderato. Deve rimanere esplicitamente legacy o essere eliminata solo con test di compatibilità e rollback.

## G. Deduplicazione e provenance web

`web_scanner.py` usa URL canonico e hash del contenuto normalizzato. Lo stesso URL/contenuto non viene emesso due volte; contenuto modificato genera nuova evidenza; fragment e whitespace non generano duplicati artificiali. `acquisition_id` è esposto insieme al precedente `id` nei risultati history/status. La provenance deve attraversare scanner, extraction, candidate, validation, KAE, KG e KnowledgeState senza perdita.

## H. Evoluzione t -> t+1

La formulazione corretta è:

```text
AEON(t+1) = AEON(t) + evidence + validated transitions + audited decisions
```

Il codice supporta eventi, memoria evolutiva e audit, ma non ogni aggiornamento cognitivo è necessariamente un aggiornamento di KnowledgeState. Questa distinzione è obbligatoria per evitare che esperienza o memoria vengano interpretate come verità.

## I. Discrepanze e rischi ancora aperti

| Rischio | Evidenza | Stato |
|---|---|---|
| Fallback confidence-based | `backend/core/web_ingestion.py` | Da classificare/documentare come legacy o migrare |
| Baseline integrity stale | FASE 5.18 `RepositoryIntegrityAudit` | Bloccante |
| Release decision falsa rispetto ai gate | FASE 5.18 attende READY ma riceve BLOCKED | Bloccante, il test deve riflettere il gate reale o il gate deve essere risolto |
| Ruff | `evolutionary_memory.py`, `web_scanner.py` | Da correggere o separare tra nuovi e preesistenti |
| Full regression | Non ancora verde dopo gli ultimi fix | Bloccante |
| Uniform Cognitive Object | Nessun tipo unico nel repository | Gap architetturale, non correggere cosmeticamente |

## J. Evidenza di test disponibile

- `pytest --collect-only`: funzionante.
- FASE 5.15: `108 passed`.
- FASE 5.16: `126 passed`.
- Authority audit: 100% nel perimetro auditato, unsafe/unknown zero.
- `rollback_proven()`: `True` nel controllo isolato disponibile.
- Web/file/API: precedente controllo `47 passed`.
- FASE 5.17 + 5.18: `186 passed, 3 failed`. I tre failure sono nella FASE 5.18: baseline hash stale e due aspettative di release READY incompatibili con lo stato BLOCKED.
- Build frontend precedente: Next.js build completata.

Questa evidenza è rappresentativa ma non equivale a una regressione completa verde.

## K. Contratto AEON Core

1. Informazione ricevuta non equivale a conoscenza.
2. Candidate non equivale a validazione.
3. Confidence non sostituisce ValidationPipeline.
4. KG verified richiede authority, validation e provenance.
5. KnowledgeState è l'autorità del consolidation state.
6. Memory promotion richiede la catena completa nel percorso knowledge.
7. Legacy, shadow, pilot e block devono restare distinguibili.
8. Ogni rollout deve essere reversibile e auditabile.
9. Un URL o una relazione vuota non è conoscenza.
10. La memoria storica è contesto per dedup/disambiguazione, non sorgente implicita di nuova acquisizione.

## L. Decisione

**BLOCKED.** Non perché l'architettura concettuale sia priva di componenti, ma perché il percorso di pubblicazione non ha ancora una regressione completa verde. Prima del cutover occorre risolvere i tre failure FASE 5.18 senza indebolire l'integrity baseline, verificare il fallback web, completare il report web per acquisition e ripetere full regression e lint sui file modificati.

## M. Correzioni già applicate nel perimetro recovery

- Promotion router collegato ai percorsi `EvolutionaryMemory`/`ConsolidatedMemory`.
- Dedup web basata su URL canonico e contenuto normalizzato.
- `acquisition_id` mantenuto compatibile nell'output web.
- Inventario authority escluso per il file monolitico shadowed non runtime.
- Test FASE 5.15/5.16 aggiornati per riflettere l'authority evidence attuale, senza reintrodurre bypass.

## N. Prossime azioni necessarie

1. Analizzare e correggere il protocollo FASE 5.18 per baseline e decisione, non abbassare soglie.
2. Separare lint preesistente da regressioni introdotte e correggere gli errori nuovi.
3. Aggiungere/verificare test web report, anomalie e memoria storica come contesto.
4. Eseguire full regression foreground e coverage richiesta.
5. Aggiornare questo documento con output osservati e una nuova decisione solo dopo evidenza.
