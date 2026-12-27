# M3 — FINAL_REPORT.md

## FINAL REPORT — MILESTONE 3: PROVENANCE & LINEAGE

> Stato: **COMPLETATA** — Verdict: **PASS**
> Baseline: `backend/state.json` sha256 `28a4dc2eadffd6f0` (certificata)

---

## A. Obiettivo

Rendere completamente tracciabile, per ogni conoscenza, la catena
`SOURCE → INFORMATION → COGNITIVE OBJECT → CANDIDATE → EVIDENCE →
VALIDATION → KAE → KNOWLEDGE → KG → KNOWLEDGE STATE → EVOLUTION`,
rispondendo alle 9 domande epistemiche:

| # | Domanda | Risposta risolvibile |
|---|---------|----------------------|
| 1 | CHI l'ha originata? | `provenance.author` (mai vuoto) |
| 2 | DA QUALE informazione? | `provenance.source/url/excerpt` + `evidence` |
| 3 | DA QUALE candidata? | `rules` tag `validated:<candidate_id>` |
| 4 | CON QUALE evidenza? | `edge.evidence` + `premises` |
| 5 | CON QUALE validazione? | `rules` `validated:<id>` |
| 6 | QUANDO consolidata? | transizione F4 `affected_edge_ids` |
| 7 | QUANDO cambiata? | transizioni F4 successive |
| 8 | QUANDO obsoleta? | `metadata.obsoleted_at` / `superseded_by` |
| 9 | STORIA EVOLUTIVA? | `ledger.transitions_for_edge(edge_id)` |

---

## B. Fix implementati (design `06_DESIGN.md`, gap `05_GAP_ANALYSIS.md`)

| Fix | Codice | Verifica |
|-----|--------|----------|
| F1/G1 multi-provenance | `graph_ingestion.safe_add_edge` lista + `_consolidate` propaga tutte | T1, E2E |
| F2/G2 statement provenance | `submit_statement(evidence, author, provenance)` | T2-T3 |
| F3/G3 registry wired | `_register_document_provenance` in `submit_extracted_knowledge` | T4-T5 |
| F4/G4 author | `build_provenance(author=)`, default `"unknown"` | T6-T7 |
| F5/G5 KAE→lineage | `_notify_lineage` (learning event) | T8, E2E snapshot |
| F6/G6 refs JSON | `_provenance_ref` + `_record_evolution` dict | T9-T10 |
| F7/G7 API lineage campi | `_sources_dict`/`_candidate_id_from_rules` | T11-T14 |
| F8/G8 reverse history | `ledger.transitions_for_edge` | T11-T12, E2E |
| F9/G9 obsolescenza strutturata | `metadata.obsoleted_at`/`superseded_by` | T15, E2E |
| G12 no-bypass | `GraphEdge.to_dict()` invariato; vista dedicata | T16 |

Nessun nuovo modulo di scrittura. KAE resta l'unico gateway KG
(`authorized_write`/`is_write_authorized` — INV-10/INV-11 rispettate).

---

## C. Implementazione (file)

- `core/graph_ingestion.py` — `_provenance_sources()`, firma `safe_add_edge`
- `core/knowledge_acquisition_engine.py` — `_provenance_ref`, `_notify_lineage`,
  `submit_statement` provenance, `_consolidate` multi-provenance, `_record_evolution`
- `core/knowledge_extraction.py` — `build_provenance(author=)`,
  `_register_document_provenance`
- `core/evolution_history.py` — `transitions_for_edge()`, type-hint `Sequence[Any]`
- `core/enhanced_knowledge_graph.py` — `mark_edge_obsolete` metadata strutturati
- `api/routes/knowledge.py` — `/knowledge/lineage` esteso, `POST /candidates` provenance
- `core/fase518.py` — `PROTECTED_FILES_BASELINE` aggiornato (KAE hash, procedura F4)
- `tests/test_m3_provenance_lineage.py` — **NUOVO** (18 test)

---

## D. Evidenze di verifica

| Verifica | Esito |
|----------|-------|
| Test M3 (`test_m3_provenance_lineage.py`) | **18 passed** |
| Full suite | **2688 passed, 2 skipped, 2 xfailed** (baseline 2670) |
| Coverage | 67.62% ≥ 60% |
| fase518 (`test_fase518_release_candidate.py`) | **85 passed** |
| Ruff (file M3) | clean |
| Baseline post-suite | ripristinata byte-exact (`28a4dc2eadffd6f0`) |

---

## E. Runtime E2E (STEP 11-14)

Backend uvicorn :8000, baseline caricata. Ciclo canonico:

1. `POST /knowledge/candidates` con 2 provenance (`astronomia_t1.md` alice,
   `astronomia_t2.md` bob) + 2 evidence → candidate `cc902f377a2a` (pending)
2. `POST .../validate` → `validated`
3. `POST .../consolidate` → edge `ce75a0e6` (`already_consolidated`, idempotente)
4. `GET /knowledge/lineage` → edge con **sources: 2**, evidence 2,
   `candidate_id: cc902f377a2a`, `history`: transizione F4 con
   `provenance_refs` JSON risolvibili (2 fonti + 2 evidenze)
5. `POST .../obsolete` → transizione F4 `obsolete` con `obsoleted_edge_ids`,
   lineage edge `obsoleted` + `metadata.obsoleted_at`/`superseded_by`
6. Snapshot lineage: `recent_learning_events` contiene
   `knowledge:consolidated Mercurio->Pianeta kg_nodes=18 kg_edges=13 edge=ce75a0e6`

Persistenza dopo shutdown ordinato: `state_version 30`, KG 18/13, candidates 45,
edge Mercurio obsoleto con metadata strutturati.

**Snapshot**: `recovery/development/M3/live_snapshot/state.post_m3_e2e.json`
(hash `b877720f8b1572cd`) + `observatory.post_m3_e2e.db`.

---

## F. Restore & post-restore audit

- Baseline ripristinata: `backend/state.json` ← `state.json.baseline_live`
- Post-restore: sha256 `28a4dc2eadffd6f0` **byte-exact**
- Audit contenuti: state_version 10, KG 13/10, candidates 44, timeline 0,
  registry 0 — identici alla baseline certificata
- Server STOPPED, porte 8000/3000 libere
- Nota TD-001: l'ultima run della full suite (per le evidenze §D) ha
  ricontaminato `state.json` (`test_benchmark.py::test_persistence_roundtrip`
  scrive su SAVE_PATH reale); baseline re-ripristinata e re-verificata
  byte-exact (`28a4dc2eadffd6f0`). TD-001 resta registrato, non fixato
  (post-certification technical debt).

---

## G. Authority e sicurezza

- Nessun nuovo modulo di scrittura; tutti i fix dentro gli scrittori esistenti
  (KAE, GraphIngestion, DocumentProvenanceRegistry, ledger F4).
- `fase518.PROTECTED_FILES_BASELINE`: aggiornato l'hash del KAE
  (`33021aa791d1fb40` → `bc6619b0351db326`) perché M3 modifica legittimamente
  il KAE (procedura consolidata F4). Verificato con
  `test_fase518_release_candidate.py` → 85 passed, `integrity_pass: true`.
- KAE unico gateway KG: test T16 (scrittura fuori `authorized_write` rifiutata).

---

## H. Fuori scope (registrato, non implementato)

- G10 (ripristino snapshot completo): parziale via G5; formato snapshot non
  ridefinito (breaking).
- G11 (`load_snapshot` ripristino completo): futuro work.
- G13-G16 (retrieval trace, facts provenance nodo, eviction storia,
  troncamenti): futuro work.

---

## I. Documentazione

- `recovery/development/M3/01_AUDIT.md` .. `06_DESIGN.md`, `FINAL_REPORT.md`
- `docs/AEON_ARCHITECTURE_CONSTITUTION.md` §18 (M3 PROVENANCE & LINEAGE)
- `recovery/development/TECHNICAL_DEBT_REGISTER.md` TD-001 (invariato, non fixato)

---

## J. Verdict

**VERDICT: PASS**

M3 chiude la tracciabilità epistemica: ogni conoscenza è riconducibile a
fonte, informazione, candidata, evidenza, validazione, momento di
consolidamento/cambiamento/obsolescenza e storia evolutiva completa, senza
nuove authority e senza bypass. Baseline certificata ripristinata.

---

> Stato finale: baseline `28a4dc2eadffd6f0`, state_version 10, KG 13/10,
> candidates 44, server STOPPED. Pronto per la milestone successiva.