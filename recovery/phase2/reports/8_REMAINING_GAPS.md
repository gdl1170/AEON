# REMAINING GAPS — AEON PHASE 2

Stato dei gap noti: FIXED / PARTIALLY FIXED / NOT YET FIXED / OUT OF SCOPE.

## PHASE 2 (persistence)

| Gap | Stato | Note |
|---|---|---|
| Recovery failure ≠ empty state | **FIXED** | fail-closed via `recovery_transaction` + `NoValidBackup`; testato |
| Backup 12-08 protetto dalla rotazione | **FIXED** | registrato come artifact (hash), copie canoniche fuori rotator |
| Scrittura parziale che sostituisce stato valido | **FIXED** | atomic write: unico temp + fsync + reopen+validate + replace |
| Corruzione da temp condiviso | **FIXED** | temp file unici (`mkstemp`) + `fcntl.flock` cross-process |
| Validazione pre/post save | **FIXED** | `validate_state_dict` in `atomic_write` + `_validate_data` |
| Recovery fallito → HALT | **FIXED** | `RecoveryRequired`/`NoValidBackup` propagati dal boot |
| Crash safety | **FIXED** | test kill durante serializzazione / dopo replace |
| Osservabilità | **FIXED** | journal `state.json.manifest.json` + log `EMPTY_STATE`/`RECOVERY_REQUIRED` + artifact manifest |
| `_cleanup_old_backups` distruttivo | **FIXED** | `safe_cleanup_backups()` |
| Versioning + content hash | **FIXED** | `_meta` (schema_version, state_version, written_at) + sha256 |

## PHASE 1 — gap architetturali (fonte: audit + PHASE 1)

| Gap | Stato | Note |
|---|---|---|
| 6 estrattori language/concept rimossi nel worktree | **PARTIALLY FIXED (preservati, non redesignati)** | versioni HEAD preservate in `recovery/phase2/preserved/head_language_concept_extractors.py`; loader `language_acquisition` è ancora `pass` (persistence.py:1824); ripristino design in PHASE successiva (§28) |
| 3 moduli cognitive non serializzati | **NOT YET FIXED** | `cognitive_lineage/bootstrap/capability` hanno `load_state` ma **nessun estrattore** → mai persistiti; gap report §29 (vedi sotto) |
| CognitiveObject assente | OUT OF SCOPE | §27 |
| Information entity assente | OUT OF SCOPE | §27 |
| KnowledgeState builder read-only | OUT OF SCOPE | §27 |
| Rappresentazioni parallele del knowledge node | OUT OF SCOPE | §27 |
| `aeon_core` non eliminato | OUT OF SCOPE | §27 |
| Auto-train / evolutionary promotion / user teach / KACF bypass | OUT OF SCOPE (gate KG già presente) | write-guard `enhanced_knowledge_graph.py:204` attivo (§26) |

## Preesistenti nel worktree (non PHASE 2)

| Gap | Stato | Note |
|---|---|---|
| `except Exception: pass` silenziosi | **NOT YET FIXED** | in `persistence.py:1951`, `state_manager.py:823` e altri file non toccati; test `test_no_silent_except_pass_remain` è rosso (file untracked, preesistente) |
| `/health` non espone `crypto` | **NOT YET FIXED** | feature mai implementata; test `test_health_checks` rosso (file untracked) |
| `acos_state.json` / `dcf_state.json` write non atomica | **NOT YET FIXED** | fuori dal percorso critico; documentato nel write-path report |
| `.tmp` orfani in `state_assets/` | **NOT YET FIXED** | storici (08-12, 08-13); non causati da PHASE 2 (ora i temp sono unici e puliti) |

## Gap report §29 — 3 moduli cognitive (dettaglio)

| Modulo | registered | initialized | mutated | serialized | persisted | restored |
|---|---|---|---|---|---|---|
| `cognitive_lineage` | ✓ | ✓ (`SnapshotLineageEngine`) | ✓ (snapshots, learning events) | ✗ | ✗ | ✗ (loader legge ma mai salvato → sempre vuoto) |
| `cognitive_bootstrap` | ✓ | ✓ (`CognitiveBootstrapEngine`) | ✓ (genome, domain packs) | ✗ | ✗ | ✗ |
| `cognitive_capability` | ✓ | ✓ (`CognitiveCapabilityEngine`) | ✓ | ✗ | ✗ | ✗ |

Nessun redesign implementato in PHASE 2 (§29): solo documentazione. La storia
evolutiva di AEON non è persistita da nessuna versione — irrecuperabile
retroattivamente, va risolta in PHASE 3+.