# M2 — 06_DESIGN.md

## DESIGN M2 — SEMANTICA COGNITIVA

> STEP 6 del Master Prompt. Solo le modifiche NECESSARIE per rendere
> la semantica esplicita e durevole, senza nuove authority, senza toccare
> F1–F5, senza bypass.

---

## 0. Decisione architetturale

- **Nessuna nuova classe** per i concetti già rappresentati.
- Il Semantic Model (02) è ancorato alle strutture esistenti; la semantica
  è resa **verificabile** da `test_m2_cognitive_semantics.py`.
- Un **unico fix di codice** è necessario (G1): rendere durevole il ledger
  F4 (`evolution_history`), perché la semantica "EvolutionState durevole"
  è parte del modello. Tutto il resto è documentazione + test.

---

## 1. Fix G1 — persistenza `evolution_history` (CRITICAL)

### 1.1 Posizione

`core/evolution_history.py`, metodo `StateTransitionLedger.record()`
(linea 225, dopo `self._seen.add(tid)`).

### 1.2 Implementazione

```python
# dentro record(), dopo l'append:
_mark_dirty("evolution_history")
```

con un helper locale (pattern identico a KAE:59 / CMC:1091):

```python
def _mark_dirty(module_key: str) -> None:
    try:
        from core.persistence import mark_dirty
        mark_dirty(module_key)
    except Exception:
        log_silent_error("evolution_history._mark_dirty", "ledger", exc=exc)
```

### 1.3 Perché qui e non nel KAE

- `record()` è l'unico punto di mutazione del ledger (oltre a `restore()`
  che carica da disco e non deve marcare dirty).
- Centralizza la garanzia per TUTTI i futuri caller del ledger.
- Idempotenza conservata: il return early (riga 204-209) NON marca dirty
  (transizione già vista) — coerente con "nessuna scrittura ridondante".

### 1.4 Impatto su persistence

- `evolution_history` è già in `_ALL_MODULE_KEYS` (persistence.py:264) e
  ha l'extractor (`persistence.py:901-902`) e il restore (`:2298-2303`).
- Con il fix, ogni transizione è scritta al save incrementale successivo,
  non solo al full-save 30s.
- `state_version` invariata per transizioni singole (le scritture
  incrementali non incrementano state_version; solo il full-save lo fa).

### 1.5 Compatibilità invarianti

- Non introduce nuove authority di scrittura (il ledger scrive la propria
  chiave, come CMC/KG/KAE fanno per le proprie).
- Non tocca la guardia KAE (`authorized_write`).
- Non modifica F1–F5.

---

## 2. Test M2 — `backend/tests/test_m2_cognitive_semantics.py`

### 2.1 Scopo

Verificare la semantica esplicita del modello: distinzioni tra concetti,
catena di autorità, durevolezza, assenza di bypass. Nessuna modifica agli
invarianti esistenti.

### 2.2 Casi di test

| ID | Verifica |
|---|---|
| T1 | `StateTransitionLedger.record()` marca `evolution_history` dirty |
| T2 | persistenza end-to-end: in-memory ledger → `save_state(full)` → `load` → transizione presente |
| T3 | idempotenza: record duplicato NON marca dirty (return early) |
| T4 | KnowledgeStateBuilder read-only: nessun attributo/metodo di scrittura; usage non muta stato |
| T5 | catena autorità: candidate VALIDATED → KAE consolida → KG edge con `kind="fact"` e `rules=[validated:id]` |
| T6 | memory reactivation → CANDIDATE, mai KNOWLEDGE (assert struttura memory≠kg) |
| T7 | distinzione evidence vs confidence in `ConfidenceVector`/`TruthValue` |
| T8 | anti-bypass statico: memoria/embedding/context non scrivono KG; nessun `verified=True` da memoria |
| T9 | `CognitiveArtifactType` (core/cognitive/typing.py): OBSERVATION→CANDIDATE→KNOWLEDGE con PROMOTION_ORDER; NON_PROMOTABLE (RESPONSE, RETRIEVAL_CONTEXT, EPISODIC_MEMORY, CACHE) non promuovibili |
| T10 | G2: pipeline backend usa strutture canoniche (grep statico su KAE→KG) |

### 2.3 Verifica anti-bypass statico

Ricerca nel codice di pattern vietati (M2):

- `memory` → KG: nessun modulo scrive `knowledge_graph` fuori da
  `knowledge_acquisition_engine`, `kg_authority_router`,
  `semantic_learning_layer` (pattern `mark_dirty("knowledge_graph")`).
- `verified=True` impostato solo da test / item in-memory, mai da memoria.
- `KnowledgeState` mutato: nessun caller.

---

## 3. Documentazione

### 3.1 Aggiornamenti

- `docs/AEON_ARCHITECTURE_CONSTITUTION.md`: aggiungere § "M2 COGNITIVE
  SEMANTICS" (rimando al modello semantico + fix G1 + matrice authority).
- `docs/architettura-aeon.md`: sezione Semantic Model (concetti → strutture).
- `README.md`: riferimento a M2.
- `recovery/development/M2/FINAL_REPORT.md` (STEP 20).

### 3.2 File

- `backend/core/evolution_history.py` — MODIFICATO (fix G1).
- `backend/tests/test_m2_cognitive_semantics.py` — NUOVO.
- `recovery/development/M2/{01..06}*.md` — creati.
- `docs/AEON_ARCHITECTURE_CONSTITUTION.md`, `docs/architettura-aeon.md`,
  `README.md` — aggiornati.

---

## 4. Fuori scope M2 (futuro work, registrato)

- Eliminazione/consolidamento duplicati CognitiveObject (G2).
- Persistenza `validation_history` (G3).
- Persistenza `evidence_graph` (G5).
- Rinomina `KnowledgeState`/`CognitiveKnowledgeState` e `evolution_history`
  (G6/G7).

---

## 5. Exit criteria M2

- [ ] Fix G1 implementato + testato (T1-T3).
- [ ] Test M2 verde (T1-T10).
- [ ] Full suite + ruff + fase516 + fase518 + invarianti verdi.
- [ ] Runtime E2E completato (frontend → SSE → backend graceful shutdown).
- [ ] Snapshot → restore baseline → post-restore audit OK.
- [ ] Documentazione aggiornata.
- [ ] FINAL_REPORT con VERDICT.