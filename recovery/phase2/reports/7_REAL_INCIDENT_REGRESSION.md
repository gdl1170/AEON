# REAL INCIDENT REGRESSION — AEON PHASE 2

Dimostrazione che il caso del 12-08 viene recuperato correttamente (§23, §24,
§7). Baseline PHASE 1: 1352 nodi / 1306 edge / 2000 candidate / 817 memoria
consolidata / 50 ephemeral, 0 duplicati, 0 riferimenti pendenti.

## Scenario riprodotto (root cause PHASE 1)

```text
state.json corrotto (garbage)
   + backup 12-08 (.bak.1786541308) = JSON valido [0,24,750,564) + 434KB garbage
   + backup 07-10 vuoto (.bak.1783715491) = JSON valido ma 0 conoscenza
```

Nel codice **pre-PHASE 2**: `_find_latest_backup()` usava `json.loads(f.read())`
sull'intero file → il backup 12-08 falliva (garbage) → veniva scartato →
selezionava il 07-10 vuoto → **perdita silenziosa della conoscenza**.

## Verifica PHASE 2

### 1. Prefisso recuperato (test `test_aug12_backup_recovers`)

```
inspect_state(state.json.bak.1786541308) →
  parse: prefisso completo, FULL=False (garbage dopo)
  stats: nodes=1352 edges=1306 candidates=2000 consolidated=817 ephemeral=50
  schema_ok=True
```

### 2. Transazione di recovery completa (test `test_aug12_full_recovery_transaction`)

```
corrupted current + backup 12-08 presente →
  recovery_transaction() →
    outcome=RECOVERED, activated=True
    post-state stats = 1352/1306/2000/817/50
    validate_state_dict(post) = ok (0 issues)
```

### 3. Il backup vuoto NON vince (test `test_aug12_beats_empty_backup`)

```
select_recovery_candidate([backup 07-10 vuoto, backup 12-08 ricco]) →
  → vince il 12-08 (score basato su quantità dati, non mtime)
```

### 4. Ripristino end-to-end in memoria (verifica manuale isolata)

```
state.json = "garbage" ; unico backup = 12-08 originale
s.restore() → True
state.json outcome = VALID
knowledge_graph.nodes = 1352 ; knowledge_graph.edges = 1306
candidate_store.candidates = 2000
```

La conoscenza del 12-08 è recuperata **e caricata nel runtime**, non solo
copiata.

## Baseline §24 — tutte verificate

| Metrica | Baseline | Verificato |
|---|---|---|
| 1352 nodes | ✓ | ✓ (parse + in-memory) |
| 1306 edges | ✓ | ✓ |
| 2000 candidates | ✓ | ✓ |
| 817 consolidated | ✓ | ✓ |
| 50 ephemeral | ✓ | ✓ |
| 0 dangling refs | ✓ | ✓ (validate_semantics) |
| 0 duplicati | ✓ | ✓ (validate_semantics) |
| embeddings integri | ✓ | ✓ (validate_state_dict su prefisso reale) |

## Conclusione

Il nuovo recovery seleziona **latest valid backup** (con quantità di dati come
criterio dominante), recupera il prefisso recuperabile, non elimina il backup,
non lo tratta come empty, e carica lo stato nel runtime. L'incidente del 12-08
non si ripete.