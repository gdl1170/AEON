# Pilot

La modalità **Pilot** (FASE 5.6/5.9) esegue la Knowledge Pipeline su un
insieme limitato di **domini in allowlist**, con metriche complete e rollback
garantito. È il primo stadio di rollout dopo SHADOW.

## Funzionamento

```
input
  │
  ├── domini in allowlist  ──► pilot pipeline  (pipeline attiva, limitata)
  │
  └── domini fuori allowlist ──► pipeline legacy (invariata)
```

- Solo i domini presenti nella allowlist vengono processati dalla pipeline.
- Tutto il resto continua a usare il percorso legacy.
- La modalità corrente del rollout controller deve essere `PILOT`.

## Allowlist

- I domini pilota sono definiti nel `KnowledgeRolloutState.pilot_domains`.
- Un dominio non in allowlist non viene mai instradato alla pipeline.
- `no_pilot_active()` (FASE 5.18) verifica che senza domini pilota non esista
  alcun pilot attivo.

## Metriche

Il pilot usa le stesse `KnowledgeProductionMetrics` della produzione:

- documenti visti / processati / validati / rifiutati
- candidate / validated
- kg_updates / knowledge_state_updates / memory_promotions
- blocked / unsafe operations
- validation_rate / provenance_rate / average_latency

## Sicurezza

- Ogni scrittura è filtrata: un'operazione fuori allowlist viene bloccata
  (`blocked_operations`) e contata.
- `unsafe_operations > 0` forza la decisione **ROLLBACK** nel rollout
  controller.
- L'audit registra ogni decisione in modo append-only e hash-only.

## Rollback

Il pilot è sempre reversibile:

- `rollback_to_pilot` / `rollback_to_legacy` riportano il controller allo
  stadio precedente.
- Il rollback è un cambio di modalità: nessun dato, fatto KG o promozione
  memoria viene eliminato.

## Avanzamento

Il controller (FASE 5.17) **non avanza da solo**:

- READY_NEXT_STAGE richiede validazione stabile, unsafe=0, provenance=1,
  audit pulito.
- L'avanzamento a ROLLOUT_x è sempre una decisione esplicita dell'operatore.
