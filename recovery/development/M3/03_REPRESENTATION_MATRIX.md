# M3 — 03_REPRESENTATION_MATRIX.md

## MATRICE DELLE RAPPRESENTAZIONI (STEP 2 del ciclo M3)

> Mappa delle strutture che rappresentano provenance/lineage con giudizio
> semantico: canoniche / duplicate / viste derivate / dead / mancanti.

---

## 1. Strutture che rappresentano "provenance di una conoscenza"

| Struttura | File | Campi | Giudizio |
|---|---|---|---|
| `Provenance` | `core/knowledge_facts.py:25-63` | source, url, author, date, excerpt, document_version, learned_at | **canonica** (fonte atomica) |
| `GraphEdge.sources: List[Dict]` | `enhanced_knowledge_graph.py:122-151` | dict da `Provenance.to_dict()` | **canonica** (provenance consolidata) |
| `CandidateKnowledge.provenance: List[Provenance]` | `candidate_knowledge.py:89` | lista fonti del candidate | **canonica** (pre-consolidamento) |
| `DocumentProvenanceRegistry` | `document_provenance.py:31-52` | concept, source_type, source, location, state, validation | **DEAD** (0 record, mai chiamato) |
| `KnowledgeObject.source_documents` | `knowledge_object.py:17-146` | {title, source, acquired_at} | vista aggregata (0 oggetti) |

## 2. Strutture che rappresentano "lineage di una conoscenza"

| Struttura | File | Giudizio |
|---|---|---|
| `edge.metadata["lineage"]` | `enhanced_knowledge_graph.py:519-556` | **canonica** per edge (obsoleted/supersedes) |
| `StateTransitionLedger` | `core/evolution_history.py:176` | **canonica** per transizioni F4 |
| `GraphNode` (nessun campo lineage) | `enhanced_knowledge_graph.py:59-119` | **MANCA** lineage per nodo |
| `kg.edge_lineage(edge_id)` | `enhanced_knowledge_graph.py:552-556` | **canonica** (query read-only) |

## 3. Strutture che rappresentano "lineage dell'entità AEON"

| Struttura | File | Giudizio |
|---|---|---|
| `SnapshotLineageEngine` | `core/cognitive_lineage.py:39` | **canonica** (snapshot/nodi) |
| `LineageNode` | `models/cognitive_lineage.py:124` | **canonica** (nodo genealogico) |
| `EnhancedCognitiveSnapshot` | `models/cognitive_lineage.py:154` | **canonica** (snapshot) |
| `lineage_id / birth_type / active_snapshot_id` | `cognitive_lineage.py:40-48` | **canonica** (identità evolutiva) |

## 4. Strutture di validazione/evoluzione (provenance della catena)

| Struttura | File | Giudizio |
|---|---|---|
| `edge.rules = ["validated:<cid>"]` | KAE:763 | **canonica** (link edge↔candidate) |
| `ledger.transitions[].provenance_refs` | KAE:236-240 | **AMBIGUOUS** (repr Python, non risolvibile) |
| `ledger.transitions[].lineage_refs` | KAE:249-251 | **AMBIGUOUS** (str di dict) |
| `candidate.validation_history` | candidate_knowledge.py:111-115 | **in-memory** (non persistita) |
| `KnowledgeRetrievalTrace` | knowledge_retrieval_trace.py:19-153 | **in-memory** (non persistita) |

## 5. Legacy / dead / mancanti

| Struttura | Giudizio |
|---|---|
| `DocumentProvenanceRegistry.record()` | **DEAD** (mai chiamato) |
| edge `to_dict()` (pubblico) | **TROnCATO** (omette sources/evidence/rules/metadata) |
| `_lineage_to_dict` (persistence.py:1333) | **RIDONDANTE** vs `get_state()` (inutilizzato) |
| reverse lookup edge→candidate→storia | **MANCANTE** |
| `observatory_v2/knowledge/{id}` | **STUB** |
| `GraphNode.lineage` | **MANCANTE** |

## 6. Conclusione

- La provenance atomica è ben rappresentata (`Provenance` → `sources`).
- Il COLLEGAMENTO tra i livelli è il gap: candidate→edge è un tag stringa;
  edge→ledger non ha reverse query; snapshot lineage è disconnesso dal KG;
  il registry documentale è morto.
- Nessuna eliminazione in M3; i fix agganciano i punti esistenti.