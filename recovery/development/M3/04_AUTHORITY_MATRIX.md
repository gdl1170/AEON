# M3 — 04_AUTHORITY_MATRIX.md

## MATRICE DI AUTORITÀ E DELLE TRANSIZIONI (STEP 4 del ciclo M3)

> Per ogni transizione: `FROM → TO | AUTHORIZED | CONDITION`.
> Verificata contro il codice reale. Nessuna nuova authority di scrittura;
> i fix M3 agganciano i punti esistenti (KAE, registry, ledger, edge).

---

## 0. Principi

- (I-08) la provenance sopravvive alla conoscenza; l'obsolescenza conserva.
- (I-09) il lineage sopravvive al restart.
- Nessun nuovo file di scrittura fuori dalla matrice (INV-16).

---

## 1. Transizioni PROVENANCE

| FROM | TO | AUTHORIZED | CONDITION |
|---|---|---|---|
| SOURCE (file/web) | document_provenance | Acquisizione (registry) | **oggi DEAD** — fix M3 aggancia il registry |
| SOURCE | INFORMATION (Provenance candidate) | `build_provenance` | source/url/excerpt; **author da popolare (G4)** |
| CANDIDATE provenance | EDGE sources | KAE `_consolidate` via `safe_add_edge` | **oggi solo provenance[0] (G1)** |
| EDGE sources | metadata lineage | KG (obsoleted/supersedes) | su obsolescenza/correzione |
| candidate provenance | ledger provenance_refs | KAE `_record_evolution` | **oggi str(p) (G6)** |

## 2. Transizioni LINEAGE (knowledge-level)

| FROM | TO | AUTHORIZED | CONDITION |
|---|---|---|---|
| EDGE creato | metadata.lineage (creazione) | KAE/GraphIngestion | **oggi assente (G5, G14)** |
| EDGE corretto | metadata.lineage (supersedes) | KAE guided_consolidation | presente |
| EDGE obsoleto | metadata.lineage (obsoleted) | KAE guided_obsolete | presente |
| EDGE | transizioni F4 | KAE `_record_evolution` | affected/obsoleted_edge_ids |

## 3. Transizioni LINEAGE (entity-level)

| FROM | TO | AUTHORIZED | CONDITION |
|---|---|---|---|
| AEON | birth snapshot | `create_birth_snapshot` (via API) | idempotente; root/active set |
| AEON | snapshot | `create_snapshot` (via API) | richiede active_snapshot_id |
| snapshot | active | `load_snapshot` | **oggi SOLO set id (G11)** |
| snapshot | branch/merge/import | API lineage | branch: nuovo lineage_id |
| knowledge-add | learning event | KAE → `record_learning_event` | **oggi ASSENTE (G5)** |

## 4. Transizioni vietate (nessuna eccezione)

| Transizione | Perché vietata |
|---|---|
| cancellare provenance su obsolescenza | I-08 |
| scrivere lineage senza passare da KAE/ledger | INV-11/INV-16 |
| mutare lo snapshot senza atto esplicito | snapshot append-only/immutabili |
| registrare eventi di lineage non knowledge-scoped come "storia di conoscenza" | scoping |

## 5. Riepilogo authority di scrittura (tracciabilità)

| Soggetto | Può scrivere |
|---|---|
| Acquisizione (web/file/perception) | document_provenance (fix G3), Provenance candidate (fix G4) |
| KAE | candidate provenance, edge sources/rules (fix G1/G2), ledger (fix G6) |
| GraphIngestion | edge sources, metadata.lineage creazione (fix G14) |
| KG | metadata.lineage obsoleted/supersedes |
| SnapshotLineageEngine | snapshot/nodi/learning events (via API; fix G5 wiring) |
| StateTransitionLedger | transizioni F4 (append-only) |
| Persistence | chiavi provenance/lineage/ledger |

## 6. Fix M3 e loro posizione nella matrice

| Fix | Transizione interessata | Authority |
|---|---|---|
| F1 — multi-provenance sull'edge | CANDIDATE provenance → EDGE sources (tutti, non [0]) | KAE |
| F2 — provenance in submit_statement | SOURCE → CANDIDATE (con provenance) | KAE |
| F3 — wire DocumentProvenanceRegistry | SOURCE → document_provenance | Acquisizione |
| F4 — author popolato | SOURCE → INFORMATION | Acquisizione |
| F5 — KAE → lineage learning events | KNOWLEDGE → LINEAGE entity | KAE |
| F6 — provenance_refs JSON | CANDIDATE → LEDGER (risolvibile) | KAE |

Tutti i fix restano dentro l'autorità esistente; nessun nuovo scrittore.