# FASE OPERATIVA — ROADMAP FUNZIONALE (STEP 41-42)

Date: 2026-08-14
Baseline: `recovery/phase4/FINAL_REPORT.md` (congelata)
Contratto: INV-01 … INV-18

## Verifiche preliminari eseguite

| Check | Esito |
|-------|-------|
| git status | WORKTREE conforme (solo modifiche PHASE 4 non committate, nessun file corrotto) |
| baseline stato | state.json = `28a4dc2eadffd6f0` (13 nodi, state_version 10, manifest 108 write) |
| INV-01…INV-18 | 25/25 PASSED |
| mappa capacità | completata (explorer + verifica manuale su punti chiave) |

## Correzione a una assunzione della mappa

La mappa iniziale dichiarava `KnowledgeState` "non consumato". Verifica reale:
- `core/cognitive_router.py:1167,1185` — `_build_knowledge_state` via `KnowledgeStateBuilder`
- `core/knowledge_query_service.py:150,159` — builder + KnowledgeState
- `core/cognitive/self_knowledge.py:1152,1157` — `_knowledge_state_of`

KnowledgeState È integrato nei consumer principali. NON è un gap.

## Capacità già implementate (verificate)

- Acquisizione: extraction → CandidateKnowledgeStore → ValidationPipeline → KAE → authorized_write → KG (canonica, test `test_acquisition_pipeline.py`, `test_candidate_flow.py`)
- Gestione conflitti a livello candidate: `validate_candidate` marca `conflicting` e rifiuta (KAE:505-511)
- KnowledgeState integrato nei router (vedi sopra)
- Lineage/snapshot/branch/merge: `SnapshotLineageEngine` (INV-14)
- Query: `/knowledge/*`, `/ask`, `KnowledgeQueryService`
- Osservabilità: `/health`, `/metrics`, observatory
- Retrieval: `knowledge_query_service`, `evidence_graph`, `grounding`
- Contraddizione rilevata in KAE (`_consistency_check`) → candidato respinto

## Gap reali identificati (prioritizzati P0-P2)

### P0 — F1: Contraddizione come stato cognitivo
**Gap**: la KAE rifiuta il candidato in conflitto, ma non esiste:
- nessuna registrazione/esposizione del conflitto come evento cognitivo;
- `mark_obsolete` (candidate_knowledge.py:368) mai chiamato da nessun consumer;
- nessuna politica CONFIRM/UPDATE/CONTRADICT/EXTEND/CORRECT/OBSOLETE (prompt §16);
- `conflicting`/`obsolete` non esposti via API.

**Obiettivo**: riconoscere un conflitto informazione-vs-conoscenza, classificarlo
(§16), registrarlo con provenance, e decidere l'azione senza sovrascrittura
automatica — rispettando INV-01..18 (nessun bypass KG, nessuna promozione
memoria→conoscenza).

### P1 — F2: Qualità relazioni e confidence semantics
**Gap**: il confidence gate esiste (`confidence_model.py`), ma la semantica di
confidence (cosa significa 0.7 per una relazione) e il relation quality sono
usati solo come soglia in `safe_add_edge`. Nessuna contabilità esposta.

### P1 — F3: Consolidamento/obsolescenza guidato da KnowledgeState
**Gap**: `mark_obsolete` inutilizzato; nessun percorso attivo di CORRECT/OBSOLETE
su conoscenza consolidata (solo a livello candidate). KnowledgeState integrato ma
non guida transizioni.

### P2 — F4: Working memory esplicita
**Gap**: nessun tier "working memory" a livello core (ephemeral max 100 items
è il più vicino). Il prompt §15 richiede Dynamic Memory separata.

### P2 — F5: Unificazione osservabilità
**Gap**: 3 osservatori paralleli (observatory.py, cognitive_evolution_observatory.py,
observatory_v2) senza aggregatore unico.

## Roadmap ordinata (una feature alla volta — §35)

| Ordine | Feature | Area | Priorità | Tipologia |
|--------|---------|------|----------|-----------|
| F1 | Contraddizione come stato cognitivo | P0 Core Cognitive | alta | nuove capacità, estende KAE + candidate store + API (nessun nuovo path) |
| F2 | Confidence semantics esposta | P1 Knowledge Quality | media | osservabilità, nessuna mutazione |
| F3 | Consolidamento/obsolescenza guidato | P2 Cognitive Evolution | media | estende candidate lifecycle + KnowledgeState |
| F4 | Working memory esplicita | P3 Memory | bassa | nuovo modulo memoria (separato, non promuove a conoscenza) |
| F5 | Aggregatore osservabilità | P5 Optimization | bassa | osservabilità, nessuna mutazione |

## Proposta di partenza: F1

La F1 rispetta il contratto: riutilizza `_consistency_check` esistente, il
lifecycle candidate (`conflicting`, `obsolete` già definiti) e la KAE come
gateway. Nessun nuovo percorso parallelo: la decisione di consolidare resta
solo in `authorized_write`. Da sviluppare con:

```
DISCOVER → DESIGN → IMPLEMENT → UNIT TEST → INVARIANT TEST → INTEGRATION → PERSISTENCE → RESTART → DOCUMENTATION
```