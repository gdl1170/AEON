# M2 — 04_AUTHORITY_MATRIX.md

## MATRICE DI AUTORITA' E DELLE TRANSIZIONI (STEP 4 del Master Prompt)

> Per ogni transizione: `FROM → TO | AUTHORIZED | CONDITION`.
> Verificata contro il codice reale. Il KAE è l'unica authority di
> scrittura cognitiva; il sistema Persistence/Recovery l'unica authority
> di persistenza/ripristino.

---

## 0. Principi

- (INV-11) ogni scrittura KG passa per `Candidate → Validation → KAE`.
- (INV-13) `KnowledgeStateBuilder` è read-only; non è una nuova authority.
- (INV-12) nessuna conoscenza nasce direttamente da: memoria, embedding,
  retrieved context, pattern (senza candidato).
- (INV-16) nessun nuovo file `_write`/`_update`/`_create` in una milestone
  senza consultazione della matrice.

---

## 1. Transizioni INFORMATION

| FROM | TO | AUTHORIZED | CONDITION |
|---|---|---|---|
| INFORMATION | CANDIDATE | KAE `submit_extracted_knowledge` / `submit_statement` | extraction/statement valida; non è knowledge |
| INFORMATION | COGNITIVE OBJECT | pipeline di estrazione | nessuna scrittura KG |
| INFORMATION | MEMORY | episodi/esperienze | record episodico, non knowledge |

## 2. Transizioni CANDIDATE

| FROM | TO | AUTHORIZED | CONDITION |
|---|---|---|---|
| CANDIDATE | CANDIDATE (update/merge) | `CandidateKnowledgeStore` | merge/dedup idempotente (F2) |
| CANDIDATE | VALIDATED | KAE `validate_candidate` | `ValidationResult.validated` |
| CANDIDATE | REJECTED | KAE `validate_candidate` | conflitti/quality gate |
| CANDIDATE | CONFLICTING | KAE F1 | contraddizione rilevata |
| CANDIDATE | OBSOLETE | KAE / `mark_obsolete` | `validated_at` + superseded |
| CANDIDATE | KNOWLEDGE | **KAE SOLO** (`_consolidate`) | validated + quality gate + `consolidation_write_allowed()` |

## 3. Transizioni VALIDATION

| FROM | TO | AUTHORIZED | CONDITION |
|---|---|---|---|
| CANDIDATE | VALIDATION RESULT | `ValidationPipeline.run()` | validatori read-only; nessuna mutazione del candidato |
| VALIDATION | CANDIDATE STATE | KAE `validate_candidate` | mappatura result→state |
| VALIDATION | KNOWLEDGE | **NESSUNO direttamente** | la validazione autorizza via KAE, non scrive |

## 4. Transizioni KNOWLEDGE

| FROM | TO | AUTHORIZED | CONDITION |
|---|---|---|---|
| KNOWLEDGE | KG node/edge | KAE `_consolidate` | `authorized_write`, kind="fact", `rules=[validated:id]`, provenance[0] |
| KNOWLEDGE | verified=True | **NESSUNO in produzione** | solo test; item in-memory |
| KNOWLEDGE | OBSOLETE/archived | KAE (`_consolidate` su edge) | superseded/provenance preserved (I-08) |
| KNOWLEDGE | MEMORY | **NESSUNO** | memory separata (F5) |
| KNOWLEDGE | KNOWLEDGE STATE | `KnowledgeStateBuilder` (read) | derivazione, mai scrittura |

## 5. Transizioni MEMORY

| FROM | TO | AUTHORIZED | CONDITION |
|---|---|---|---|
| MEMORY | MEMORY (decay/strengthen) | `decay_step` F5 | 4 stati + osservazionali |
| MEMORY | CANDIDATE | `reactivate` | **mai → Knowledge** |
| MEMORY | KNOWLEDGE | **NESSUNO** (F5) | bloccato; router flag OFF |
| MEMORY | consolidated | `memory_consolidation_router` / maturazione | flag consapevole; NON knowledge |

## 6. Transizioni STATO

| FROM | TO | AUTHORIZED | CONDITION |
|---|---|---|---|
| `state_version` | `state_version+1` | Persistence | solo su scrittura persistita |
| cognitive content | `cognitive_version` | `StateTransitionLedger.cognitive_version()` | SHA256 deterministico |
| any | ledger record | `StateTransitionLedger.record()` | append-only, wired in state_manager |
| any | `system_state` | runtime/self-state | metriche operative, non knowledge |

## 7. Transizioni PERSISTENZA / RIPRISTINO

| FROM | TO | AUTHORIZED | CONDITION |
|---|---|---|---|
| in-memory | state.json | `persistence._save_incremental/_save_full` | `mark_dirty` o full-save 30s |
| state.json | backup | `persistence_safety.recovery_transaction` | pre-scrittura; max 10 |
| stato | restore | `persistence_safety.restore` | fingerprint + conteggi + schema validi |
| corrupted | fallback | `select_recovery_candidate` | fail-closed (NoValidBackup) |

## 8. Transizioni VIETATE (nessuna eccezione)

| Transizione | Perché vietata |
|---|---|
| MEMORY → KNOWLEDGE (diretto) | viola F5 + INV-12 |
| CANDIDATE → KG senza validazione | viola INV-11 + invarianti F1/F2 |
| validation pipeline → KG | la validazione autorizza, non scrive |
| any `_write` fuori dalla matrice | viola INV-16 |
| memory → `verified=True` | F5 |
| embedding → knowledge | INV-12 |
| retrieval context → evidence | context ≠ evidence |
| response → knowledge | response temporanea |

## 9. Riepilogo authority di scrittura

| Soggetto | Può scrivere |
|---|---|
| **KAE** | candidate, validazione→stato, KG (unico), evolution |
| **CandidateKnowledgeStore** | candidate (add/merge/update_state) |
| **Persistence** | state.json, backup, restore |
| **StateTransitionLedger** | ledger (append-only) |
| **Runtime/self-state** | `system_state`, metriche |
| **Acquisizione (web/file/perception/conversation)** | INFORMATION, episodi, document_provenance |
| **Memory systems** | memorie (mai knowledge, mai KG) |
| **KnowledgeStateBuilder** | **NULLA** (read-only) |
| **ValidationPipeline** | **NULLA** (read-only) |

Tutte le scritture KG: `authorized_write` (KAE) SOLO.
