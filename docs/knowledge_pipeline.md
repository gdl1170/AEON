# Knowledge Pipeline

Documentazione della Knowledge Pipeline costruita nelle FASE 5.2–5.18.
Tutta la pipeline è **opzionale** e protetta da feature flag (default OFF):
il comportamento legacy è conservato byte-per-byte finché una flag non viene
attivata in modo esplicito e controllato.

## Flusso completo

```
document
    │
    ▼
extract  ────────────────► CandidateStore
    │
    ▼
ValidationPipeline  (provenance, thresholds, idempotenza)
    │
    ▼
KnowledgeAcquisitionEngine (KAE)
    │
    ▼
Knowledge Graph  (enhanced_knowledge_graph)
    │
    ▼
KnowledgeState  (unica autorità del consolidamento)
    │
    ▼
Memory Promotion  (flag-gated, default OFF)
```

## Componenti

### CandidateStore
`backend/core/candidate_knowledge.py`
- Raccolta candidati estratti dai documenti prima di ogni validazione.
- Ogni candidato è indipendente e non entra in memoria finché non viene
  validato.
- Responsabilità: contenere i dati **candidati**; nessuna scrittura diretta
  in memoria.

### ValidationPipeline
`backend/core/validation_pipeline.py`
- Valida i candidati prima dell'acquisizione.
- Controlla provenance, soglie di confidenza e idempotenza (un documento già
  validato non viene riprocessato).
- Un candidato **validato** è l'unico che può proseguire verso KAE.

### KnowledgeAcquisitionEngine (KAE)
`backend/core/knowledge_acquisition_engine.py`
- Trasforma candidati validati in fatti di conoscenza nel Knowledge Graph.
- Nessun accesso diretto alla memoria: ogni promozione passa dal memory
  promotion router (flag-gated).

### KnowledgeState
`backend/core/knowledge_state.py`
- Stato centrale della conoscenza consolidata.
- **Unica autorità del consolidamento**: la differenza tra "consolidated" e
  "high confidence" è definita qui, mai altrove.

### Feature Flags
Ogni migrazione è protetta da una flag il cui default è **OFF**. Attivare una
flag senza passare dal rollout controller è sempre possibile ma documentato
come operazione manuale di rollback.

### Shadow
Esecuzione parallela senza effetti collaterali (vedi `docs/shadow_mode.md`).

### Pilot
Esecuzione limitata a domini in allowlist con metriche e rollback
(vedi `docs/pilot.md`).

### Rollback
Rollback = cambio di modalità, mai perdita di dati (vedi `docs/migration.md`
e `docs/rollback_guide.md`).

## Provenance

- Ogni candidato e ogni fatto porta una provenance.
- La ValidationPipeline rifiuta elementi senza provenance.
- Il tasso di provenance (provenance_rate) è monitorato nel rollout
  controller e deve restare pari a 1 per avanzare di stadio.

## Consolidation

- Il consolidamento è deciso esclusivamente da KnowledgeState.
- "Consolidated" ≠ "high confidence": un fatto ad alta confidenza non è
  consolidato finché KnowledgeState non lo consolida.
- Rollback non elimina fatti consolidati: cambia solo la modalità operativa.

## Compatibilità

- Nessuna modifica a schema, persistence, API o modelli in FASE 5.2–5.18.
- Le FASE 5.10–5.18 hanno verificato che la regressione completa resta
  invariata (stesso numero di failure).
- La 5.16 ha certificato: 0 unsafe, 0 unknown, coverage 100%.
