# Shadow Mode

La modalità **Shadow** (FASE 5.8) esegue la Knowledge Pipeline in parallelo
senza produrre alcun effetto collaterale: misura come si comporterebbe la
pipeline, ma non scrive nulla in memoria, nel Knowledge Graph o nello stato.

## Funzionamento

```
input
  │
  ├──────────► pipeline legacy  (percorso reale, invariato)
  │
  └──────────► shadow pipeline  (misurazione, nessuna scrittura)
```

- Il percorso legacy resta quello attivo.
- La shadow pipeline raccoglie metriche ed evidenze solo se **coerenti** con
  il percorso reale.
- Nessuna promozione, nessuna scrittura KnowledgeState, nessuna modifica di
  memoria.

## Assenza di side effect

La shadow pipeline è costruita per essere **priva di side effect**:

- non aggiorna CandidateStore
- non valida né consolida nulla
- non tocca persistence
- non modifica feature flag
- non avanza il rollout controller

Un comportamento è classificato come shadow solo se la modalità corrente è
`SHADOW`; qualunque scrittura osservata fuori da questa condizione viene
bloccata e registrata come violazione.

## Metriche raccolte

Le metriche shadow seguono gli stessi campi della produzione (FASE 5.17):

- documenti visti / processati / validati / rifiutati
- candidati e validati
- aggiornamenti KG / KnowledgeState / promozioni memoria
- latenza media
- rate di validazione e provenance

## Raccolta evidenze

Le evidenze shadow vengono raccolte in un log **append-only** e **solo hash**:
non viene mai memorizzato il contenuto di documenti o memoria. Questo permette
di dimostrare (FASE 5.16) che l'audit non conserva payload.

## Rollback

La modalità shadow è sempre reversibile:

- `rollback_to_legacy()` riporta il sistema a LEGACY.
- Nessuna evidenza shadow viene cancellata: il log resta come documento di
  verifica.
