# M3 — 06_DESIGN.md

## DESIGN M3 — PROVENANCE & LINEAGE

> STEP 6 del ciclo M3. Solo le modifiche NECESSARIE per rendere la
> tracciabilità epistemica completa, senza nuove authority, senza aprire
> F1–F5, senza bypass.

---

## 0. Decisione architetturale

- **Nessuna nuova classe di dominio**: la provenance è già ben
  rappresentata (`Provenance`, `GraphEdge.sources`). I fix rendono la
  catena **completa e risolvibile a ritroso**.
- I fix agganciano i punti di scrittura ESISTENTI (KAE, GraphIngestion,
  DocumentProvenanceRegistry, ledger F4) — nessun nuovo modulo di scrittura.
- Il formato snapshot lineage NON viene ridefinito (breaking).
- Tutti i fix sono read-only da lato query e limitati agli scrittori
  autorizzati da lato mutazione.

---

## 1. Fix F1 — Multi-provenance sull'edge (G1)

### 1.1 Posizione

`core/knowledge_acquisition_engine.py` `_consolidate` (:751-765).

### 1.2 Implementazione

```python
# oggi:
provenance=candidate.provenance[0] if candidate.provenance else None,
# M3:
provenance=list(candidate.provenance) if candidate.provenance else None,
```

e in `graph_ingestion.safe_add_edge` (:176) propagare l'intera lista:

```python
sources=[p.to_dict() for p in provenance] if provenance else None
```

### 1.3 Impatto

- Edge `sources` contiene tutte le fonti (non solo la prima).
- Compatibile con `_kg_to_dict` (persistence.py:1190-1203) — già serializza
  `sources` come lista.
- Nessun test F1-F5 esistente viene rotto (verifica con suite).

## 2. Fix F2 — Provenance in `submit_statement` (G2)

### 2.1 Posizione

`core/knowledge_acquisition_engine.py` `submit_statement` (:423).

### 2.2 Implementazione

Aggiungere parametri opzionali `evidence: Optional[List[str]]` e
`author: str = ""`; costruire una `Provenance` minimale quando assente:

```python
if not provenance and source:
    from core.knowledge_facts import Provenance
    provenance = [Provenance(source=source, author=author,
                             date=time.time(), excerpt=(evidence[0] if evidence else ""))]
```

### 2.3 Impatto

- `/user/teach` e web-statement producono edge con `sources` non nulli.
- Chiamate esistenti senza argomenti extra: comportamento invariato.

## 3. Fix F3 — Wire `DocumentProvenanceRegistry` (G3)

### 3.1 Posizione

Punto di acquisizione documentale: `core/knowledge_extraction.py`
`submit_extracted_knowledge` (:1428) e/o `file_knowledge_pipeline.py`.

### 3.2 Implementazione

Dopo la creazione dei candidati, registrare nel registry:

```python
from core.document_provenance import document_provenance_registry  # o get_state()
registry.record(concept=..., source_type=..., source=..., location=...)
```

Nel modo più innocuo: un helper idempotente chiamato al caricamento doc,
protetto da try/except (mai rompe l'acquisizione).

### 3.3 Impatto

- `document_provenance` popolata; `knowledge_explanation` trova i record.
- Nessuna modifica al flusso di acquisizione.

## 4. Fix F4 — Author popolato (G4)

### 4.1 Posizione

`core/knowledge_extraction.py` `build_provenance` (:1344) e KAE.

### 4.2 Implementazione

```python
def build_provenance(source, url="", excerpt="", author=""):
    return Provenance(source=..., url=..., author=author or "unknown", ...)
```

E nei punti che conoscono l'utente (`/user/teach` in api/routes/state.py:887)
passare `author=user_id`.

### 4.3 Impatto

- `author` mai vuoto ("unknown" di default, user_id quando disponibile).
- "CHI l'ha originata" risolvibile.

## 5. Fix F5 — KAE → lineage learning events (G5)

### 5.1 Posizione

`core/knowledge_acquisition_engine.py` dopo `_consolidate` / `guided_obsolete`.

### 5.2 Implementazione

Helper idempotente che registra un learning event knowledge-scoped:

```python
def _notify_lineage(self, event: str, candidate, kg_counts):
    try:
        from core.state_manager import get_state
        lineage = get_state().lineage
        lineage.record_learning_event(
            f"knowledge:{event} {candidate.subject}->{candidate.object} "
            f"kg_nodes={kg_counts[0]} kg_edges={kg_counts[1]}"
        )
    except Exception:
        pass
```

Chiamato SOLO dopo mutazioni riuscite (non su rejection). Mai rompe la
pipeline (try/except).

### 5.3 Impatto

- `major_learning_events` cresce a ogni consolidamento/obsolescenza.
- Snapshot futuri ereditano gli eventi (già `[-10:]` nel motore).
- Il conteggio KG reale è registrato (parziale G10).

## 6. Fix F6 — `provenance_refs`/`lineage_refs` JSON (G6)

### 6.1 Posizione

`core/knowledge_acquisition_engine.py` `_record_evolution` (:236-240, :249-251).

### 6.2 Implementazione

```python
provenance = [
    p.to_dict() for p in list(getattr(candidate, "provenance", None) or [])[:8]
] + [{"evidence": e} for e in ...]

lineage_refs = [{"event": x, "edge_id": eid} for ...]
```

### 6.3 Impatto

- `provenance_refs` JSON risolvibili (source, url, author, excerpt).
- Ledger resta JSON-serializable (verifica con `json.dumps`).
- Backward-compat: nessun consumer dipende dal formato stringa.

## 7. Fix F7 — API `/knowledge/lineage` espone campi (G7)

### 7.1 Posizione

`api/routes/knowledge.py` `knowledge_lineage` (:528).

### 7.2 Implementazione

Estendere l'entry per edge con:

```python
"sources": [s.to_dict() if hasattr(s, "to_dict") else s for s in (e.sources or [])],
"evidence": list(e.evidence or [])[:30],
"rules": list(e.rules or []),
"candidate_id": <estratta da rules tag validated:>
```

`candidate_id` estratta con regex `validated:(?P<id>[0-9a-f]+)`.

### 7.3 Impatto

- API espone provenance completa (read-only).
- Test aggiornato.

## 8. Fix F8 — Reverse lookup edge→storia (G8)

### 8.1 Posizione

`core/evolution_history.py` nuovo metodo read-only:

```python
def transitions_for_edge(self, edge_id) -> List[Dict]:
    return [t for t in self._transitions
            if edge_id in (t["affected_edge_ids"] + t["obsoleted_edge_ids"])]
```

ed estensione di `/knowledge/lineage` (o nuovo campo `history`) che per ogni
edge aggiunge le transizioni F4 che lo citano.

### 8.2 Impatto

- "STORIA EVOLUTIVA di una singola conoscenza" via API.
- Query in-memory sul ledger (cap 5000) — ok.

## 9. Fix F9 — Obsolescenza strutturata (G9)

### 9.1 Posizione

`core/graph_ingestion.py` `safe_mark_edge_obsolete` e KAE supersede (:1439).

### 9.2 Implementazione

Su mark obsolete/supersede, arricchire `metadata`:

```python
meta = dict(edge.metadata or {})
meta["obsoleted_at"] = time.time()
meta["superseded_by"] = <edge_id nuovo o None>
edge.metadata = meta
```

### 9.3 Impatto

- `QUANDO obsoleta / da cosa` strutturato.
- Compatibile con serializzazione esistente.

## 10. Fix F10 — Vista lineage senza toccare `to_dict()` (G12)

### 10.1 Posizione

`api/routes/knowledge.py` (dentro fix F7) — lettura diretta dei campi edge;
nessuna modifica a `GraphEdge.to_dict()`.

---

## 11. Test M3 — `backend/tests/test_m3_provenance_lineage.py`

| ID | Verifica |
|---|---|
| T1 | multi-provenance: candidate con 2 fonti → edge.sources len 2 |
| T2 | submit_statement con source → edge.sources non nulli |
| T3 | registry: caricamento doc → document_provenance popolata + persistita |
| T4 | author: build_provenance con author → author set; senza → "unknown" |
| T5 | KAE → learning event dopo consolidamento |
| T6 | provenance_refs JSON risolvibili (source/url/author) |
| T7 | API /knowledge/lineage espone sources/rules/evidence/candidate_id |
| T8 | reverse: ledger.transitions_for_edge(edge_id) restituisce transizioni |
| T9 | obsolescenza: metadata.obsoleted_at/superseded_by |
| T10 | anti-bypass: nessun nuovo scrittore fuori autorità (statique) |

## 12. File

- `core/knowledge_acquisition_engine.py` — MODIFICATO (F1,F2,F4,F5,F6)
- `core/knowledge_extraction.py` — MODIFICATO (F3,F4)
- `core/graph_ingestion.py` — MODIFICATO (F1,F9)
- `core/document_provenance.py` — (nessun cambio; solo caller)
- `core/evolution_history.py` — MODIFICATO (F8)
- `api/routes/knowledge.py` — MODIFICATO (F7,F8,F10) + provenance in `POST /candidates`
- `core/fase518.py` — MODIFICATO (PROTECTED_FILES_BASELINE: KAE hash; il KAE è un
  protected file, procedura consolidata F4)
- `backend/tests/test_m3_provenance_lineage.py` — NUOVO
- `recovery/development/M3/{01..06}*.md` — creati
- `docs/AEON_ARCHITECTURE_CONSTITUTION.md` §18 — aggiornato

## 13. Fuori scope M3 (futuro work, registrato)

- Ripristino completo `load_snapshot` (G11).
- Persistenza retrieval trace (G13).
- Facts con provenance su nodo (G14).
- Eviction storia (G15).
- Troncamenti (G16).
- Rinomina snapshot lineage (G10 formato).

## 14. Exit criteria M3

- [x] 9 fix implementati e testati (T1-T10).
- [x] Full suite + ruff + fase516 + fase518 + invarianti verdi.
- [x] Runtime E2E: ciclo submit→validate→consolidate→obsolete → provenance
      multi-fonte + lineage event + ledger refs JSON persistiti.
- [x] Snapshot → restore baseline → post-restore audit OK.
- [x] Documentazione aggiornata.
- [x] FINAL_REPORT con VERDICT (PASS).