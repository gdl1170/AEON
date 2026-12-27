# Feature Flags

Le feature flag introdotte nelle FASE 5.10–5.17 proteggono ogni migrazione
della Knowledge Pipeline. Il default è sempre **OFF**: il comportamento
legacy è conservato finché una flag non viene attivata in modo esplicito.

## Riepilogo

| Flag | Default | Router | Scopo |
|------|---------|--------|-------|
| `KNOWLEDGE_PIPELINE_UPLOAD_ENABLED` | OFF | `file_knowledge_router` | File upload → pipeline Knowledge |
| `KNOWLEDGE_PIPELINE_MEMORY_ENABLED` | OFF | `cognitive_memory_router` | Scritture memoria via pipeline |
| `KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED` | OFF | `conversation_knowledge_router` | Apprendimento conversazionale via pipeline |
| `KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED` | OFF | `kg_authority_router` | Knowledge Graph authority |
| `KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED` | OFF | `memory_promotion_router` | Promozione a memoria consolidata |

## Dettaglio per flag

### `KNOWLEDGE_PIPELINE_UPLOAD_ENABLED`
- **Default**: `false`
- **Scopo**: instrada i documenti caricati attraverso CandidateStore →
  ValidationPipeline → KAE invece del percorso legacy.
- **Effetti**: con `true`, i documenti entrano nella Knowledge Pipeline; con
  `false` il comportamento di upload legacy è invariato.
- **Rollback**: impostare a `false` (o `0`).

### `KNOWLEDGE_PIPELINE_MEMORY_ENABLED`
- **Default**: `false`
- **Scopo**: abilita le scritture in memoria tramite il cognitive memory
  router.
- **Effetti**: nessuna scrittura diretta fuori Knowledge Authority quando è
  `false`.
- **Rollback**: impostare a `false`.

### `KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED`
- **Default**: `false`
- **Scopo**: instrada l'apprendimento da conversazione attraverso la pipeline.
- **Rollback**: impostare a `false`.

### `KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED`
- **Default**: `false`
- **Scopo**: attiva l'autorità del Knowledge Graph (kg_authority_router).
- **Effetti**: ogni scrittura KG passa dall'autorità; con `false` il percorso
  legacy resta attivo.
- **Rollback**: impostare a `false`.

### `KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED`
- **Default**: `false`
- **Scopo**: attiva la promozione a memoria consolidata tramite
  memory_promotion_router, sempre sotto KnowledgeState.
- **Rollback**: impostare a `false`.

## Regole operative

1. **Default OFF**: nessuna flag è attiva all'avvio.
2. **Mai rollout automatico**: il rollout controller (FASE 5.17) non avanza
   da solo; ogni cambio modalità è un'azione esplicita dell'operatore.
3. **Mai ROLLOUT_100 di default**: il rollout globale non viene mai attivato
   automaticamente.
4. **Rollback = cambio modalità**: disattivare la flag ripristina il
   comportamento legacy senza perdita di dati.

## Gate ambientali di runtime (accanto alle pipeline flags)

Stesso principio delle pipeline flags (default OFF, opt-in esplicito, mai
silenzioso). Documentati in `AGENTS.md`:

| Env var | Default | Scopo |
|---|---|---|
| `AEON_MAINTENANCE_MODE` | OFF | congela `backend/state.json` (ogni `persist()` non forzato è no-op al choke point `AEONState.persist`) |
| `AEON_BOOTSTRAP_ACQUIRE` | OFF | acquisizione fondazione KAE a boot (SourceContinuum → KG, INV-11) |
| `AEON_ALLOW_DEV_BYPASS` | OFF | `auth_dev_parity` loopback/flag (gate security, FASE-1 Fix-3) |
| `AEON_ANSWER_INTELLIGENCE` | OFF | hook R12 in `/ask` (Answer Intelligence Engine deterministico; OFF ⇒ risposta legacy invariata, campo `answer_intelligence=None`) |
| `AEON_CAREFUL_ANSWERS` | OFF | una frase viene citata solo se dà ciò che è chiesto; più modi di porre la domanda; equazioni di secondo grado, proporzioni e aree (OFF ⇒ risposte invariate) |
| `AEON_KNOWLEDGE_QUALITY` | OFF nel codice, ON con `run.sh` | una relazione che non supera i controlli sul significato resta in attesa di una persona; solo un altro documento, con parole sue, conta come conferma; "cosa hai appreso?" conta solo ciò che regge ai controlli (OFF ⇒ comportamento precedente; pannello e API restano leggibili) |
| `AEON_LINGUISTIC_ENGINE` | OFF nel codice, ON con `run.sh` | una relazione entra nel grafo solo se la grammatica della sua frase la dice, intera e come un fatto; ciò che l'estrattore non vede viene proposto; risposte e controlli rileggono la frase allo stesso modo (OFF ⇒ risposte e grafo invariati; pannello e API restano disponibili) |
| `AEON_ANSWER_GATE` | OFF nel codice, ON con `run.sh` | ogni risposta è divisa in affermazioni e confrontata con le sue fonti; ciò che nessuna frase sostiene viene tolto e dichiarato; il ragionamento parte solo da frasi intere sull'argomento (OFF ⇒ risposte identiche) |

> **R12**: con `AEON_ANSWER_INTELLIGENCE` attiva, `/ask` include il dict
> `answer_intelligence` (status/intent/confidence/abstention/provenance)
> calcolato da `core.answer.orchestrator` SENZA mai modificare la risposta
> legacy né toccare il KG (read-only).

## KACF

`KACF` (Knowledge Acquisition & Concept Formation) è **legacy/pre-Costituzione**
documentato in `PLATFORM_ANALYSIS.md` come riferimento storico: gli endpoint
`/api/v1/kacf/*` NON sono l'autorità di acquisizione (l'unico percorso sanzionato
è CandidateStore → ValidationPipeline → KAE → KG, INV-11 involucro). La pipeline
R12 e le fasi 516/41 sono il riferimento attuale; `KACF` non è implementato come
percorso autoritativo e non va presentato come verified knowledge.

## Verifica

```
KNOWLEDGE_PIPELINE_UPLOAD_ENABLED=0
KNOWLEDGE_PIPELINE_MEMORY_ENABLED=0
KNOWLEDGE_PIPELINE_CONVERSATION_ENABLED=0
KNOWLEDGE_PIPELINE_KG_AUTHORITY_ENABLED=0
KNOWLEDGE_PIPELINE_MEMORY_AUTHORITY_ENABLED=0
```

- `feature_flags_under_control()` (FASE 5.17) ritorna `True` solo quando tutte
  le flag sono OFF.
- `rollback_proven()` (FASE 5.16) verifica che il rollback sia possibile.
