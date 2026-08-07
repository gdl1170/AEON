# Migration

Storia completa della migrazione della Knowledge Pipeline (FASE 5.2 → 5.18) e
motivazioni architetturali.

## Perché una migrazione

Il sistema legacy scriveva conoscenza e memoria attraverso percorsi diretti e
distribuiti su più componenti. Questo rendeva:

- impossibile una verifica di autorità (chi scrive cosa e perché)
- difficile il rollback (nessuna flag, nessuna modalità)
- opaco il consolidamento (nessuna autorità unica)

La migrazione ha introdotto, **senza modificare il comportamento legacy**:

1. un percorso Knowledge esplicito (candidate → validation → KAE → KG →
   KnowledgeState)
2. feature flag a default OFF per ogni nuovo percorso
3. modalità controllate: LEGACY, SHADOW, PILOT, ROLLOUT_5…ROLLOUT_100
4. un rollout controller che non avanza mai da solo
5. un audit append-only e hash-only

## Storia delle fasi

```
5.2   Adapters — adattatori della pipeline
5.3   Consolidation chain / provenance / revalidation idempotente
5.4   Consolidation gate + rollout leggero
5.5   Obbligatorietà (mandatory paths)
5.6   Pilot — primi domini in allowlist
5.7   Evaluation — metriche e valutazione
5.8   Shadow evidence — raccolta evidenze senza side effect
5.9   Pilot execution — esecuzione pilota
5.10  Cutover preparation — preparazione al taglio
5.11  Web files migration — upload via pipeline
5.12  Cognitive memory migration — memoria via pipeline
5.13  Conversation learning migration
5.14  KG authority — autorità del Knowledge Graph
5.15  Memory authority — autorità della promozione memoria
5.16  Final authority verification — 0 unsafe, 0 unknown, coverage 100%
5.17  Controlled rollout controller — modalità esplicite, mai automatiche
5.18  Release candidate validation — certificazione finale
```

## Motivazioni architetturali

### 5.10 – Cutover preparation
Documenta il baseline di regressione: 44 failure pre-esistenti rimaste
identiche durante tutta la migrazione.

### 5.11 – Web files migration
I file caricati possono seguire la pipeline Knowledge senza cambiare l'API.

### 5.12/5.13 – Memory & conversation
Tutte le scritture in memoria e l'apprendimento conversazionale sono filtrati
dai router, mantenendo il percorso legacy con flag OFF.

### 5.14/5.15 – Authority
Il Knowledge Graph e la promozione a memoria consolidata hanno un'unica
autorità: `kg_authority_router` e `memory_promotion_router`, entrambi flag-gated.

### 5.16 – Verification
Audit finale: ogni scrittura osservata è classificata (AUTHORIZED / LEGACY /
FALSE_POSITIVE). Zero UNSAFE, zero UNKNOWN, coverage 100%.

### 5.17 – Controlled rollout
Introduce le modalità LEGACY/SHADOW/PILOT/ROLLOUT_5…100 con decisioni
CONTINUE/HOLD/ROLLBACK/READY_NEXT_STAGE/BLOCKED. **Il controller non avanza da
solo**: ogni transizione è un'azione dell'operatore.

### 5.18 – Release candidate
Certificazione read-only: repository, build, checklist e decisione finale
(READY_FOR_PUBLICATION / NEEDS_REVIEW / BLOCKED).

## Compatibilità

- Nessuna modifica a schema, persistence, API o modelli.
- Rollback sempre possibile: disattivare le flag riporta il comportamento
  legacy byte-per-byte.
- Regressione invariata: lo stesso numero di failure dal baseline 5.10.

## Documenti collegati

- `docs/rollback_guide.md` — guida operativa al rollback
- `docs/feature_flags.md` — tutte le flag
- `docs/pilot.md` — modalità pilota
- `docs/shadow_mode.md` — modalità shadow
