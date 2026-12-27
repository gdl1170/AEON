# M3 — 02_SEMANTIC_MODEL.md

## MODELLO SEMANTICO DELLA TRACCIABILITÀ EPISTEMICA

> STEP 3 del ciclo M3. Definisce la semantica di PROVENANCE e LINEAGE
> verificata contro il codice reale (01_AUDIT.md), per rispondere alle
> 9 domande epistemologiche su ogni conoscenza.

---

## 0. Principio

> Ogni conoscenza consolidata è un **fatto osservabile** prodotto da una
> **catena verificabile** di trasformazioni, ciascuna con origine,
> evidenza, autorità e timestamp.

```
CHI → DA QUALE informazione → DA QUALE candidata → CON QUALE evidenza
→ CON QUALE validazione → QUANDO consolidata → QUANDO cambiata
→ QUANDO obsoleta → STORIA EVOLUTIVA
```

---

## 1. PROVENANCE

**Definizione**: insieme delle informazioni che identificano l'origine di
un'informazione e la sua trasformazione in conoscenza.

```
PROVENANCE = { source, author, url, date, excerpt, document_version }
             ∪ { candidate_id, evidence[], validation_id }
             ∪ { created_at, updated_at, obsoleted_at }
```

**Distinzioni** (semantiche, non campi nuovi):
- **source**: la fonte originaria (web, file, user_statement, …);
- **author**: chi ha prodotto l'informazione (utente/estrattore);
- **candidate provenance**: l'elenco `Provenance` del candidate;
- **edge provenance**: i `sources` dell'edge KG (sottinsieme consolidato);
- **validation provenance**: il tag `validated:<candidate_id>`;
- **evolution provenance**: `provenance_refs`/`lineage_refs` nel ledger F4.

**Regole**:
- la provenance NON può essere cancellata; l'obsolescenza la conserva (I-08);
- la provenance dell'edge deve essere **risolvibile a ritroso**
  (edge → candidate → fonte); attualmente i `provenance_refs` sono
  `str(p)` (repr Python) — non risolvibili;
- `author` deve essere popolato per rispondere a "CHI l'ha originata".

---

## 2. LINEAGE

**Definizione**: cronologia evolutiva di un'entità (conoscenza, snapshot,
nodo) che traccia nascita, trasformazioni, ramificazioni e obsolescenza.

```
LINEAGE = { lineage_id, birth_type, root/active_snapshot_id,
            snapshots[], nodes[], major_learning_events[],
            identity_change_log[] }
         ∪ { edge_lineage: metadata.lineage (supersedes/obsoleted) }
         ∪ { ledger: StateTransitionLedger (transizioni F4) }
```

**Due livelli semanticamente distinti**:
1. **Cognitive Lineage** (`SnapshotLineageEngine`): evoluzione dell'entità
   AEON nel suo complesso (snapshot/nodi genealogici).
2. **Knowledge Lineage** (per singola conoscenza): origine e trasformazioni
   di un edge/nodo KG (sources, rules, metadata.lineage, transizioni F4).

**Gap strutturale verificato**: il Cognitive Lineage (snapshot) NON è
collegato alla Knowledge Lineage (KG). `knowledge_state` dello snapshot
contiene solo domini del bootstrap foundation, non il KG reale. Il KAE non
genera snapshot né `record_learning_event`.

---

## 3. Catena di tracciabilità (per ogni conoscenza)

```text
SOURCE ──▶ INFORMATION ──▶ CANDIDATE ──▶ VALIDATION ──▶ KAE ──▶ KNOWLEDGE
 │            │                │             │           │         │
 source      build_prov      provenance    rules tag   provenance  sources
 author      excerpt         evidence      validated:  [0]         [dict]
 url         extractor       source         <cid>
```

**Domanda → risposta (stato attuale):**

| Domanda | Risposta oggi | Dove | Gap |
|---|---|---|---|
| CHI l'ha originata? | author sempre `""` | `Provenance.author` | G4 |
| DA QUALE informazione? | edge.sources[0].source/url/excerpt | edge | P1 (solo prima), P3 |
| DA QUALE candidata? | `rules=["validated:<id>"]` | edge.rules | G8 (nessun reverse) |
| CON QUALE evidenza? | edge.evidence/premises | edge | P6 (troncata), non in API |
| CON QUALE validazione? | tag validated + ledger provenance_refs | rules/ledger | G6 (repr), P10 (history non persistita) |
| QUANDO consolidata? | edge.created_at, candidate.validated_at | edge/candidate | OK |
| QUANDO cambiata? | ledger F4 transitions | ledger | 0 transizioni oggi; no query per edge |
| QUANDO obsoleta? | metadata.lineage (obsoleted) | edge | G9 (non strutturato, non esposto) |
| STORIA EVOLUTIVA? | edge_lineage + evolution/history | edge/ledger | G5, G8, G10 |

---

## 4. Authority per la tracciabilità

| Soggetto | Può scrivere provenance/lineage |
|---|---|
| **Acquisizione** (web/file/perception) | INFORMATION, `document_provenance` (via registry — oggi morto), Provenance candidate |
| **KAE** | candidate provenance, edge sources/rules, ledger transizioni |
| **GraphIngestion** | edge sources (da provenance[0]) |
| **KG** | metadata.lineage (obsoleted/supersedes), edge provenance |
| **SnapshotLineageEngine** | snapshot/nodi/lineage_id (via API) |
| **StateTransitionLedger** | transizioni F4 (append-only) |
| **Persistence** | chiavi `document_provenance`, `candidate_knowledge`, `knowledge_graph`, `evolution_history`, `cognitive_lineage` |

**Regola**: nessun nuovo modulo di scrittura; i fix M3 agganciano i
punti esistenti (KAE, registry, ledger, edge metadata).

---

## 5. Sinossi

| Concetto | Status | Rappresentazione canonica |
|---|---|---|
| PROVENANCE (fonte) | CANONICAL (parziale) | `Provenance` / `GraphEdge.sources` |
| PROVENANCE (documentale) | **DEAD** | `DocumentProvenanceRegistry` (mai chiamato) |
| AUTHOR | **MISSING** | `Provenance.author` (mai popolato) |
| KNOWLEDGE LINEAGE | PARTIAL | `edge.metadata.lineage` + ledger F4 |
| COGNITIVE LINEAGE | PARTIAL | `SnapshotLineageEngine` (non collegato al KG) |
| REVERSE LOOKUP edge→storia | **MISSING** | nessuna query/endpoint |
| VALIDATION TRACE | PARTIAL | rules tag; history non persistita |
| RETRIEVAL TRACE | PARTIAL | in-memory |