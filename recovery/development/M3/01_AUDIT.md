# M3 — 01_AUDIT.md

## AUDIT DEL CODICE REALE — PROVENANCE & LINEAGE

> STEP 1-2 del ciclo M3. Solo lettura; nessun file modificato.
> Baseline verificata: state `28a4dc2eadffd6f0`, manifest `11de6092fdaa89e7`,
> schema_version=2, state_version=10, server STOPPED.

---

## A. Obiettivo di tracciabilità epistemica

Per ogni conoscenza consolidata, M3 deve rendere possibile rispondere:

```text
CHI l'ha originata?
DA QUALE informazione?
DA QUALE candidata?
CON QUALE evidenza?
CON QUALE validazione?
QUANDO è stata consolidata?
QUANDO è cambiata?
QUANDO è diventata obsoleta?
QUAL è la sua storia evolutiva?
```

Questo audit mappa lo stato reale della catena
`SOURCE → INFORMATION → COGNITIVE OBJECT → CANDIDATE → EVIDENCE →
VALIDATION → KAE → KNOWLEDGE → KG → KNOWLEDGE STATE → EVOLUTION`
e classifica i gap.

---

## B. Matrice PROVENANCE STAGE → struttura reale

| # | Stage | Struttura | File:line | Campi chiave | Persistenza |
|---|---|---|---|---|---|
| 1 | SOURCE (doc) | `DocumentProvenanceRegistry` | `core/document_provenance.py:31-52,59-159` | concept, source_type, source, location, state, validation, timestamp; `max_records=5000` | chiave `document_provenance` (persistence.py:895-896). **0 record** |
| 2 | SOURCE (fact) | `Provenance` | `core/knowledge_facts.py:25-63` | source, url, author, date, excerpt, document_version, learned_at | via candidate/edge |
| 3 | INFO (fact) | `KnowledgeFact` | `knowledge_facts.py:66-124` | content, kind, confidence, sources, premises, rules, id, created_at, updated_at | node.facts (persistence.py:1179-1181) |
| 4 | COGNITIVE OBJECT | `KnowledgeObject` | `core/knowledge_object.py:17-146` | source_documents, evolution, version, state, origin | chiave `knowledge_object_store` (persistence.py:891-893). **0 oggetti** |
| 5 | CANDIDATE | `CandidateKnowledge` | `core/candidate_knowledge.py:79-202` | subject, predicate, object, source, evidence:List[str], provenance:List[Provenance], state, confidence, validated_at, fingerprint, contradictions | chiave `candidate_knowledge`. 44 candidati (10 validated, 34 rejected) |
| 6 | EVIDENCE | `evidence:List[str]` | `candidate_knowledge.py:89,152,186` | excerpt stringhe | candidate + edge |
| 7 | VALIDATION | rules tag `validated:<candidate_id>` | `knowledge_acquisition_engine.py:763` | tag su edge.rules | edge.rules (persistence.py:1199) |
| 8 | KAE→KG | `GraphEdge` | `enhanced_knowledge_graph.py:122-151` | source, evidence, metadata, kind, premises, rules, sources:List[Dict], obsolete | `_kg_to_dict` (persistence.py:1190-1203) |
| 9 | KG | `GraphNode` | `enhanced_knowledge_graph.py:59-119` | source, sources, facts | `_kg_to_dict` |
| 10 | KNOWLEDGE STATE | `KnowledgeState` (builder) | `core/knowledge_state.py:42-104` | dims acquisizione/validazione/consolidamento | derivato, non persistito |
| 11 | EVOLUTION | `StateTransitionLedger` | `core/evolution_history.py:199-362` | transition_id, event_type, trigger, previous/resulting_version, affected/obsoleted_edge_ids, candidate_id, provenance_refs, lineage_refs, action, timestamp | chiave `evolution_history` (persistence.py:901-903). **0 transizioni** |
| 12 | LINEAGE | `SnapshotLineageEngine` + `LineageNode` + `EnhancedCognitiveSnapshot` | `core/cognitive_lineage.py:39-742`; `models/cognitive_lineage.py:124-223` | lineage_id, birth_type, active/root_snapshot_id, snapshots, nodes, major_learning_events, identity_change_log | chiave `cognitive_lineage` (persistence.py:882, restore :2211). 1 snapshot/1 node |
| 13 | RETRIEVAL TRACE | `KnowledgeRetrievalTrace` | `core/knowledge_retrieval_trace.py:19-153` | query, retrieval_steps, started_at | **in-memory SOLO** (cognitive_router.py:135) |

---

## C. Percorso reale del dato provenance (verificato)

```
SOURCE (file/web/doc)
  file_knowledge_pipeline.py:110 / web_ingestion.py:121 / fase5x
  → submit_extracted_knowledge (knowledge_extraction.py:1428-1521)
      └─ build_provenance(source, url, excerpt) [knowledge_extraction.py:1344-1359]
      └─ submit_candidate(..., provenance=[p], evidence=[sentence]) [:1472-1481]
  ↓
CANDIDATE  knowledge_acquisition_engine.py:310-421
  └─ candidate.provenance = list(provenance)  [:407]
  ↓
VALIDATION  validate_candidate [:544-610] → ValidationPipeline → VALIDATED
  ↓
CONSOLIDATION  _consolidate [:738-789]
  └─ safe_add_edge(evidence, premises=evidence[:5],
                   rules=[validated:<id>], provenance=provenance[0]) [:751-765]
  └─ graph_ingestion.safe_add_edge → sources=[p.to_dict()] [graph_ingestion.py:176]
  ↓
KG EDGE  sources=[1 dict], evidence, premises, rules, metadata{lineage}  (confermato in state.json)
```

**PUNTI DI ROTTURA (perdita di informazione):**

| # | Punto | Evidenza | Impatto sulle 9 domande |
|---|---|---|---|
| P1 | `provenance[0]` SOLO il primo | KAE:764 | DA QUALE informazione / CON QUALE evidenza (fonti multiple perse nel KG) |
| P2 | `submit_statement` senza provenance | KAE:423-482 | CHI / DA QUALE per `/user/teach` e web-statement |
| P3 | `DocumentProvenanceRegistry.record()` MAI chiamato | nessun caller (grep) | DA QUALE informazione per file upload |
| P4 | `author` sempre vuoto | `build_provenance` non setta author | CHI l'ha originata |
| P5 | `provenance_refs` = `str(p)` (repr Python) | KAE:236-240 | CON QUALE validazione (ref non risolvibili) |
| P6 | `evidence` troncata a `premises[:5]` | KAE:762; edge cap 30 | CON QUALE evidenza |
| P7 | edge `to_dict()` omette sources/evidence/rules/metadata | enhanced_knowledge_graph.py:142-151 | API non vedono provenance |
| P8 | `author` non popolato; `submit_statement` minimal | — | CHI |
| P9 | eviction 2000 stale edges | enhanced_knowledge_graph.py:296-300 | storia distrutta |
| P10 | `validation_history` NON persistito | candidate_knowledge.py:111-115 | CON QUALE validazione (storico) |
| P11 | KnowledgeObject non collegato a edge/candidati | domain_knowledge.py:471-475 | storia oggetto |
| P12 | `provenance_refs[:8]`, `premises[:5]`, excerpt[:300] | KAE:262-263, :762; extraction:1356 | troncamenti |

---

## D. Lineage — stato reale

### D1. `SnapshotLineageEngine` (`core/cognitive_lineage.py:39`)

- stato: lineage_id, snapshots:Dict, nodes:Dict, active/root_snapshot_id, birth_type, major_learning_events[], identity_change_log[].
- `create_birth_snapshot(:50)`, `create_snapshot(:154, snap_type sempre PERSONAL)`,
  `load_snapshot(:238, SOLO set active_snapshot_id)`, `branch(:257)`, `compare(:300)`,
  `merge(:338)`, `export/import(:425/:432)`, `get_lineage_tree(:501)`, `get_timeline(:531)`,
  `record_learning_event(:650, tronca 50)`, `record_identity_change(:655)`,
  `load_state(:660)`, `get_state(:730)`.

### D2. `LineageNode` (`models/cognitive_lineage.py:124`)

snapshot_id, parent, children, creation_reason, major_learning_events[],
identity_changes[], knowledge_growth, understanding_growth, experience_count,
avg_understanding, timestamp. `to_dict()` tronca a 20 eventi.

### D3. `EnhancedCognitiveSnapshot` (`models/cognitive_lineage.py:154`)

snapshot_id, lineage_id, name, snap_type, version, creation_date, parent_snapshot,
birth_reason, genome{}, knowledge_state{}, belief_state{}, understanding_state{},
identity_state{}, world_model{}, causal_models{}, memory_index{}, goals[],
values[], ethics{}, cognitive_fitness{}, prediction/simulation_accuracy, manifest,
metadata{}. `to_dict()` descrizione troncata 200 char.

### D4. Scoperte critiche lineage

1. **knowledge_state dello snapshot NON riflette il KG reale**:
   `_foundation_to_knowledge_state` (`cognitive_lineage.py:560-571`) produce solo
   `{domains, total_domains, total_concepts}` dal bootstrap foundation —
   non nodi/edge/relazioni. `belief_state/causal_models/memory_index/
   identity_state` mai popolati (confermato in state.json: tutti `{}`/`[]`).
2. **KAE → lineage disconnesso**: `knowledge_acquisition_engine.py` NON chiama
   mai `record_learning_event`. Le knowledge-add non generano eventi di lineage.
   Lo snapshot viene creato solo via API esplicite (`/lineage/birth`, `/snapshots/create`).
3. **`lineage_refs` del ledger = `str(x)`** di dict lineage (KAE:249-251) —
   struttura persa, non risolvibile.
4. **`load_snapshot` non ripristina nulla**: cambia solo `active_snapshot_id`.
5. **`create_snapshot` non riceve il KG** → impossibile confrontare snapshot a livello fatti.
6. **`merge` non propaga provenance/lineage_refs né transizione F4**.

---

## E. API — stato vs 9 domande

Esistono:
- `GET /api/v1/knowledge/lineage` (knowledge.py:528-562): edge attivi/obsoleti con
  lineage metadata + provenance_count. **NON espone** sources/rules/evidence/candidate_id.
- `GET /api/v1/knowledge/objects/{id}` (knowledge.py:175): KnowledgeObject.
- `GET /api/v1/knowledge/domain/{domain}/timeline` (knowledge.py:135): observatory concept_traces.
- `GET /api/v1/knowledge/evolution/{state,history,continuity,replay}` (knowledge.py:574-628): ledger F4.
- `GET /api/v1/knowledge/candidates/{id}/semantics` (knowledge.py:387): provenance del candidate.
- `GET /api/v1/knowledge/candidates/{id}/consolidation-decision` (knowledge.py:496).
- `GET /api/v1/observatory/v2/knowledge` (observatory_v2.py:70-107): nodi KG senza provenance;
  `/{object_id}` = **STUB** (observatory_v2.py:110-112).
- `GET /api/v1/lineage/*` (lineage.py:22-345): snapshot/cognitive lineage.

Copertura delle 9 domande:

| Domanda | Stato | Gap |
|---|---|---|
| CHI ha originato | **MANCA** | author mai popolato; nessun endpoint |
| DA QUALE informazione | PARZIALE | provenance su edge ma /lineage espone solo count |
| DA QUALE candidata | PARZIALE | solo stringa `validated:<id>` in rules; nessun reverse endpoint |
| CON QUALE evidenza | **MANCA in API** | evidence persistita ma non esposta |
| CON QUALE validazione | PARZIALE | rules tag; validation_history non persistita |
| QUANDO consolidata | OK | edge.created_at, candidate.validated_at |
| QUANDO cambiata | PARZIALE | ledger F4, ma 0 transizioni in stato attuale |
| QUANDO obsoleta | PARZIALE | metadata lineage timestamp, non esposto |
| storia evolutiva | PARZIALE | evolution/history ledger + edge lineage; timeline lineage NON knowledge-scoped |

---

## F. Reverse-lookup esistenti

| Query | Esiste? | Dove |
|---|---|---|
| label → node | SÌ | `kg.find_node` / `_node_index` (enhanced_knowledge_graph.py:158,318) |
| candidate_id → edge_id | SÌ (read-only) | `GuidedConsolidation.find_edge_for_candidate` (consolidation_controller.py:285-298) via rules tag |
| candidate → edge in conflitto | SÌ | `find_conflicting_edge` (:301-331) |
| edge_id → eventi lineage | SÌ | `kg.edge_lineage` (:552-556) → metadata.lineage |
| edge_id → transizioni F4 | **NO** | ledger solo `history()` lineare; nessuna query "transizioni che toccano edge X" |
| edge_id → candidate_id | **NO** | tag esiste ma nessuna funzione lo estrae |
| edge_id → storia completa | **NO** | nessuna rotta né funzione |
| node_id KG → storia | **NO** | GraphNode senza campo lineage |

---

## G. Test esistenti (provenance/lineage)

Coperti:
- `test_fase53_provenance_chain.py`: catena candidate→validato→edge (source,
  provenance[0].source, tag validated, edge.sources); consolidazione 0 senza catena.
- `test_f4_evolution_state_transition.py` (25): transizioni, continuità, idempotenza,
  determinismo, persistenza/restart, replay, correzione preserva storia.
- `test_f3_consolidation_obsolescence.py`: lineage preserved (:312), provenance
  preserved (:336), restart lineage survives (:448).
- `test_f5_memory_maturation.py`: `MemoryMaturationLedger` persistenza/restore,
  archive keeps provenance/lineage (:280).
- `test_knowledge_retrieval_audit.py`: retrieval trace.
- `test_cognitive_evolution_observatory.py`: observatory traces, provenance in explain.
- `test_knowledge_object.py`: ciclo KnowledgeObject.

Non coperti:
- `test_document_provenance.py` NON ESISTE.
- Nessun unit test `SnapshotLineageEngine` (birth/branch/merge/import/export/timeline/tree/compare/record-*).
- Nessun test HTTP per `/lineage/*`, `/knowledge/lineage`, `/knowledge/evolution/*`.
- Multi-provenance sull'edge (perdita provenance[1:]).
- Gap provenance `submit_statement` / `/user/teach`.
- Collegamento KAE↔lineage.
- Obsolescenza: metadata lineage edge → replay.
- Trim candidate store che spezza link edge↔candidate.

---

## H. Sintesi gap (per Gap Analysis)

| ID | Classe | Descrizione |
|---|---|---|
| G1 | CRITICAL | Perdita multi-source alla consolidazione (`provenance[0]` only) |
| G2 | CRITICAL | `submit_statement` senza provenance → edge senza sources |
| G3 | CRITICAL | `DocumentProvenanceRegistry` morto (nessun caller `.record()`) |
| G4 | CRITICAL | `author` sempre vuoto → CHI irrisolvibile |
| G5 | CRITICAL | Lineage cognitiva non wired alla conoscenza (KAE→lineage assente) |
| G6 | CRITICAL | `provenance_refs` stringificati (repr Python, non risolvibili) |
| G7 | HIGH | `/knowledge/lineage` espone solo `provenance_count` |
| G8 | HIGH | Nessun reverse endpoint edge→candidate→storia completa |
| G9 | HIGH | Nessun campo `obsolete_at`/`superseded_by` strutturato |
| G10 | HIGH | knowledge_state dello snapshot NON riflette il KG reale |
| G11 | HIGH | `load_snapshot` non ripristina nulla |
| G12 | MEDIUM | edge `to_dict()` pubblico tronca provenance |
| G13 | MEDIUM | retrieval trace in-memory |
| G14 | MEDIUM | node facts non ereditano provenance del candidate |
| G15 | MEDIUM | eviction 2000 stale edges distrugge storia |
| G16 | LOW | troncamenti vari (premises[:5], provenance_refs[:8], excerpt[:300]) |