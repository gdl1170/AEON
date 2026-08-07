# CognitiveResponseBuilder -- Architecture Design

## 1. Critical Analysis of Current Response Builder

### Current State

The `/ask` pipeline produces rich metadata (confidence breakdown, consensus, fused knowledge, explanation) but the **answer text** is generated in `_build_answer()` (Phase 14 of CognitiveRouter) using simple template dispatch:

| Intent | Current Logic | Limitation |
|--------|--------------|------------|
| KNOWLEDGE_EXPLANATION | reasoning conclusion OR mem_items[0].content[:500] | Single-source, no synthesis |
| KNOWLEDGE_LIST | Comma-join unique contents | No grouping, no hierarchy |
| KNOWLEDGE_COUNT | Regex extraction OR KG count | No confidence-aware phrasing |
| FACT_LOOKUP | Single memory item content | No cross-validation |
| GENERAL | Same as FACT_LOOKUP | No reasoning integration |

### Root Cause

```
Phase 14: _build_answer()  ──> answer text (FINAL)
    |
    v (too late)
Phase 15: Consensus → Fusion → Confidence → Explainability
    ──> rich metadata (UNUSED for answer text)
```

The answer is generated **before** the cognitive framework runs. The framework only produces metadata.

### What's Available but Wasted

| Data | Source | Potential |
|------|--------|-----------|
| `fused_knowledge.evidence` (20 items) | KnowledgeFusion | Multi-source synthesis |
| `fused_knowledge.fused_answer_fragments` | KnowledgeFusion | Pre-composed answer pieces |
| `consensus.votes` (6 neurons) | ConsensusLayer | Agreement-weighted conclusions |
| `confidence_breakdown` (8 factors) | ConfidenceEngine | Certainty-aware phrasing |
| `response_mode` characteristics | ResponseModeSelector | Verbosity/caveat control |
| `causal_reasoning.causal_chain` | CausalReasoning | Cause-effect narratives |
| `reasoning_output` | ReasoningEngine | Logical conclusions |
| `kg_result.edges` | KnowledgeGraph | Relationship context |
| `entities` + `concepts` | IntentClassifier | Semantic anchoring |
| `language_analysis` | LanguageCognition | Language-aware output |

---

## 2. New Architecture

### Pipeline Position

```
                    ┌─────────────────────────────────────┐
                    │      CognitiveRouter.process()      │
                    │                                     │
  Phase 1-12        │  Intent → Memory → Grounding →     │
  (unchanged)       │  Relevance → KG → Reasoning        │
                    └──────────────┬──────────────────────┘
                                   │
                    ┌──────────────▼──────────────────────┐
                    │  Phase 14: _build_raw_answer()      │  ← renamed, produces "raw"
                    │  (intent-based template dispatch)   │
                    └──────────────┬──────────────────────┘
                                   │
                    ┌──────────────▼──────────────────────┐
                    │  Phase 15: Cognitive Framework       │
                    │  Consensus → Fusion → Confidence →  │
                    │  ResponseMode → Explainability       │
                    └──────────────┬──────────────────────┘
                                   │
              ┌────────────────────▼────────────────────────┐
              │  Phase 16: CognitiveResponseBuilder.build() │  ← NEW
              │                                            │
              │  1. EvidenceGraph construction              │
              │  2. InferenceEngine reasoning               │
              │  3. ConflictResolver detection              │
              │  4. UncertaintyClassifier labeling           │
              │  5. EvidenceSynthesizer grouping/ranking    │
              │  6. NarrativeBuilder text generation        │
              │                                            │
              │  Input: ALL accumulated pipeline data       │
              │  Output: CognitiveSynthesis                 │
              └────────────────────┬────────────────────────┘
                                   │
                    ┌──────────────▼──────────────────────┐
                    │  Final Response Assembly             │
                    │  answer = synthesis.narrative        │
                    │  metadata = full framework output    │
                    └─────────────────────────────────────┘
```

### Module Responsibilities

```
CognitiveResponseBuilder (orchestrator)
    ├── EvidenceGraph           -- structured evidence representation
    ├── InferenceEngine         -- logic: combine, deduce, conflict-detect
    ├── ConflictResolver        -- identify and weigh contradictory evidence
    ├── UncertaintyClassifier   -- label each claim's certainty level
    ├── EvidenceSynthesizer     -- group, deduplicate, rank evidence
    └── NarrativeBuilder        -- deterministic text generation from templates
```

### Data Flow

```
CognitiveRouter accumulated state
    │
    ├─ mem_items (filtered)          ─┐
    ├─ fused_knowledge.evidence      ─┤
    ├─ fused_knowledge.fragments     ─┤
    ├─ consensus.votes               ─┤
    ├─ confidence_breakdown          ─┤  ALL fed into
    ├─ response_mode                 ─┤  EvidenceGraph.build()
    ├─ reasoning_output              ─┤
    ├─ causal_reasoning              ─┤
    ├─ kg_result                     ─┤
    ├─ entities + concepts           ─┤
    ├─ language_analysis             ─┤
    ├─ raw_answer                    ─┤
    ├─ sufficiency                   ─┘
    │
    ▼
EvidenceGraph
    │
    ├──> InferenceEngine.propagate()
    │        │
    │        ├──> Conclusions (with strength)
    │        ├──> Conflicts (with resolution)
    │        └──> Inferences (deduced facts)
    │
    ├──> UncertaintyClassifier.classify()
    │        │
    │        └──> CertaintyLabels per claim
    │
    ├──> EvidenceSynthesizer.synthesize()
    │        │
    │        └──> Grouped, ranked, deduplicated evidence
    │
    └──> NarrativeBuilder.build()
             │
             └──> CognitiveSynthesis {
                    narrative: str,
                    reasoning_trace: List[str],
                    certainty_summary: str,
                    confidence: float,
                    ...
                  }
```

---

## 3. Evidence Graph

### Structure

```python
@dataclass
class EvidenceNode:
    id: str                          # unique ID
    content: str                     # the claim/fact text
    source_type: str                 # "memory"|"knowledge_graph"|"reasoning"|"causal"|"fused"
    source_origin: str               # "experience"|"web"|"file"|"neural"|"inference"
    confidence: float                # 0.0 - 1.0
    relevance: float                 # 0.0 - 1.0 (similarity to query)
    weight: float                    # importance (composite score)
    timestamp: float                 # when created
    certainty_label: CertaintyLevel  # CONFIRMED/PROBABLE/POSSIBLE/UNCERTAIN/UNKNOWN
    neuron_ids: List[str]            # neurons that contributed
    concepts: List[str]              # associated concepts
    embedding: Optional[np.ndarray]  # for similarity computation
    metadata: Dict[str, Any]         # flexible additional data

@dataclass
class EvidenceEdge:
    source_id: str                   # EvidenceNode.id
    target_id: str                   # EvidenceNode.id
    relation: str                    # "supports"|"contradicts"|"extends"|"refines"|"contextualizes"
    strength: float                  # 0.0 - 1.0
    reason: str                      # human-readable explanation

@dataclass
class EvidenceGraph:
    nodes: List[EvidenceNode]
    edges: List[EvidenceEdge]
    query_concepts: List[str]
    query_embedding: Optional[np.ndarray]
```

### Construction Algorithm

```python
def build(self, router_state: Dict) -> EvidenceGraph:
    graph = EvidenceGraph()

    # Step 1: Add memory evidence nodes
    for item in router_state["memory_items"]:
        node = EvidenceNode(
            id=f"mem_{item.id}",
            content=item.content,
            source_type="memory",
            source_origin=item.source,
            confidence=item.confidence,
            relevance=cosine_sim(item.embedding, query_embedding),
            weight=item.confidence * relevance,
            timestamp=item.creation_time,
            neuron_ids=[],  # filled later
            concepts=extract_concepts(item.content),
            embedding=item.embedding,
        )
        graph.nodes.append(node)

    # Step 2: Add fused evidence nodes (may overlap with memory)
    for fe in router_state["fused_knowledge"].evidence:
        if not is_duplicate(fe.content, graph.nodes):
            node = EvidenceNode(
                id=f"fused_{hash(fe.content[:80])}",
                content=fe.content,
                source_type=fe.source_type,
                source_origin=fe.origin,
                confidence=fe.confidence,
                relevance=fe.relevance,
                weight=fe.confidence * fe.relevance,
                timestamp=fe.timestamp,
                neuron_ids=[],
                concepts=fe.metadata.get("concepts", []),
            )
            graph.nodes.append(node)

    # Step 3: Add reasoning conclusions
    if reasoning_output:
        node = EvidenceNode(
            id="reasoning_main",
            content=reasoning_output.conclusion,
            source_type="reasoning",
            source_origin="deductive_engine",
            confidence=reasoning_output.confidence,
            relevance=compute_relevance(reasoning_output.conclusion, query),
            weight=reasoning_output.confidence * 0.9,
            ...
        )
        graph.nodes.append(node)

    # Step 4: Add KG relationships as context
    for edge in kg_edges:
        # edges become context for existing nodes, not new nodes
        attach_kg_context(graph, edge)

    # Step 5: Build edges (supports/contradicts)
    for i, n1 in enumerate(graph.nodes):
        for j, n2 in enumerate(graph.nodes[i+1:], i+1):
            sim = cosine_sim(n1.embedding, n2.embedding) if both_have_embeddings else text_similarity(n1.content, n2.content)
            if sim > 0.7:
                graph.edges.append(EvidenceEdge(n1.id, n2.id, "supports", sim, "high semantic similarity"))
            elif sim < -0.3 or contradictory(n1.content, n2.content):
                graph.edges.append(EvidenceEdge(n1.id, n2.id, "contradicts", abs(sim), "conflicting claims"))

    # Step 6: Map neurons to nodes
    for node in graph.nodes:
        node.neuron_ids = find_contributing_neurons(node, activated_neuron_ids, engine)

    return graph
```

---

## 4. Inference Engine

### Algorithms

#### 4a. Activation Propagation

Nodes receive initial activation from their confidence and relevance. Activation propagates through edges:

```python
def propagate(self, graph: EvidenceGraph, max_rounds: int = 3) -> None:
    for node in graph.nodes:
        node._activation = node.confidence * 0.5 + node.relevance * 0.5

    for round in range(max_rounds):
        deltas = []
        for node in graph.nodes:
            incoming = [
                edge.strength * source._activation
                for edge in graph.incoming_edges(node.id)
                for source in [graph.get_node(edge.source_id)]
                if source
            ]
            if incoming:
                new_act = 0.6 * node._activation + 0.4 * mean(incoming)
                deltas.append(abs(new_act - node._activation))
                node._activation = clip(new_act, 0.01, 0.99)
        if max(deltas) < 0.01:
            break  # convergence
```

#### 4b. Inference by Combination

```python
def infer(self, graph: EvidenceGraph) -> List[Inference]:
    inferences = []

    # Rule 1: Convergent Evidence → Strong Conclusion
    # If N >= 2 nodes support the same concept with high activation,
    # produce a combined conclusion
    concept_groups = group_by_concept(graph.nodes)
    for concept, nodes in concept_groups.items():
        if len(nodes) >= 2 and all(n._activation > 0.4 for n in nodes):
            combined_conf = geometric_mean([n._activation for n in nodes])
            inferences.append(Inference(
                type="convergent_evidence",
                conclusion=compose_from_nodes(nodes, concept),
                confidence=combined_conf,
                basis=[n.id for n in nodes],
                strength=len(nodes),
            ))

    # Rule 2: Reasoning + Evidence → Enhanced Conclusion
    reasoning_nodes = [n for n in graph.nodes if n.source_type == "reasoning"]
    evidence_nodes = [n for n in graph.nodes if n.source_type in ("memory", "fused")]
    for rnode in reasoning_nodes:
        supporting = [e for e in evidence_nodes if cosine_sim(rnode.embedding, e.embedding) > 0.5]
        if supporting:
            enhanced_conf = rnode._activation * 0.6 + mean([e._activation for e in supporting]) * 0.4
            inferences.append(Inference(
                type="reasoning_backed",
                conclusion=rnode.content,
                confidence=enhanced_conf,
                basis=[rnode.id] + [e.id for e in supporting],
                strength=len(supporting) + 1,
            ))

    # Rule 3: KG Chain → Extended Knowledge
    # If KG has A→B→C and we know A, infer C
    chains = find_knowledge_chains(graph)
    for chain in chains:
        chain_conf = product([link.strength for link in chain.links])
        inferences.append(Inference(
            type="chain_inference",
            conclusion=chain.conclusion,
            confidence=chain_conf,
            basis=chain.node_ids,
            strength=len(chain.links),
        ))

    # Rule 4: Absence → Knowledge Gap
    query_concepts = graph.query_concepts
    covered = set()
    for node in graph.nodes:
        covered.update(node.concepts)
    gaps = set(query_concepts) - covered
    if gaps:
        inferences.append(Inference(
            type="knowledge_gap",
            conclusion=f"Missing knowledge about: {', '.join(gaps)}",
            confidence=0.0,
            basis=[],
            strength=0,
        ))

    return sorted(inferences, key=lambda i: i.confidence * i.strength, reverse=True)
```

#### 4c. Conflict Detection and Resolution

```python
def detect_conflicts(self, graph: EvidenceGraph) -> List[Conflict]:
    conflicts = []
    for edge in graph.edges:
        if edge.relation == "contradicts":
            n1 = graph.get_node(edge.source_id)
            n2 = graph.get_node(edge.target_id)
            if n1 and n2:
                # Weighted resolution: higher confidence + more sources wins
                weight1 = n1._activation * (1 + len(n1.neuron_ids) * 0.1)
                weight2 = n2._activation * (1 + len(n2.neuron_ids) * 0.1)
                winner = n1 if weight1 >= weight2 else n2
                loser = n2 if weight1 >= weight2 else n1
                confidence_gap = abs(weight1 - weight2)

                resolution = "strong_precedence" if confidence_gap > 0.3 else "weak_precedence" if confidence_gap > 0.1 else "unresolved"

                conflicts.append(Conflict(
                    claim_a=n1.content,
                    claim_b=n2.content,
                    source_a=n1.source_origin,
                    source_b=n2.source_origin,
                    confidence_a=n1._activation,
                    confidence_b=n2._activation,
                    resolution=resolution,
                    winner=winner.content if resolution != "unresolved" else None,
                    loser=loser.content if resolution != "unresolved" else None,
                    explanation=f"Source '{winner.source_origin}' ({winner._activation:.0%}) "
                                f"over source '{loser.source_origin}' ({loser._activation:.0%})"
                                if resolution != "unresolved"
                                else f"Insufficient evidence to resolve ({n1._activation:.0%} vs {n2._activation:.0%})",
                ))

    return conflicts
```

---

## 5. Uncertainty Classifier

### Levels

```python
class CertaintyLevel(Enum):
    CONFIRMED = "confirmed"      # >= 0.8 confidence, 2+ sources, no conflicts
    PROBABLE = "probable"        # >= 0.6 confidence, 1+ sources
    POSSIBLE = "possible"        # >= 0.35 confidence, reasoning-backed or single source
    UNCERTAIN = "uncertain"      # >= 0.15 confidence
    UNKNOWN = "unknown"          # < 0.15 or no evidence
```

### Classification Algorithm

```python
def classify_node(self, node: EvidenceNode, graph: EvidenceGraph) -> CertaintyLevel:
    # Count supporting nodes (excluding self)
    supporters = [
        e for e in graph.edges
        if e.relation == "supports" and (e.target_id == node.id or e.source_id == node.id)
    ]
    source_count = len(set(n.source_origin for n in graph.nodes if n.id in
                           [e.source_id if e.target_id == node.id else e.target_id for e in supporters]))

    has_conflict = any(
        e.relation == "contradicts" and (e.target_id == node.id or e.source_id == node.id)
        for e in graph.edges
    )

    conf = node._activation

    if conf >= 0.8 and source_count >= 2 and not has_conflict:
        return CertaintyLevel.CONFIRMED
    elif conf >= 0.6 and source_count >= 1:
        return CertaintyLevel.PROBABLE
    elif conf >= 0.35 and (node.source_type == "reasoning" or source_count >= 1):
        return CertaintyLevel.POSSIBLE
    elif conf >= 0.15:
        return CertaintyLevel.UNCERTAIN
    else:
        return CertaintyLevel.UNKNOWN
```

---

## 6. Evidence Synthesizer

### Algorithm

```python
def synthesize(self, graph: EvidenceGraph, inferences: List[Inference],
               conflicts: List[Conflict]) -> SynthesizedEvidence:

    # Step 1: Group by concept/topic
    groups = defaultdict(list)
    for node in graph.nodes:
        for concept in node.concepts:
            groups[concept].append(node)
    ungrouped = [n for n in graph.nodes if not n.concepts]
    if ungrouped:
        groups["general"] = ungrouped

    # Step 2: Within each group, deduplicate
    for concept, nodes in groups.items():
        groups[concept] = self._deduplicate_group(nodes)

    # Step 3: Rank groups by total weight
    ranked_groups = sorted(
        groups.items(),
        key=lambda kv: sum(n.weight for n in kv[1]),
        reverse=True
    )

    # Step 4: Extract primary claim from each group
    primary_claims = []
    for concept, nodes in ranked_groups:
        best = max(nodes, key=lambda n: n.weight)
        primary_claims.append(PrimaryClaim(
            concept=concept,
            content=best.content,
            confidence=best._activation,
            certainty=best.certainty_label,
            supporting_count=len(nodes),
            sources=list(set(n.source_origin for n in nodes)),
        ))

    # Step 5: Attach inferences as derived claims
    derived_claims = [
        DerivedClaim(
            conclusion=inf.conclusion,
            confidence=inf.confidence,
            basis_count=inf.strength,
            inference_type=inf.type,
        )
        for inf in inferences
        if inf.type != "knowledge_gap"
    ]

    return SynthesizedEvidence(
        primary_claims=primary_claims,
        derived_claims=derived_claims,
        conflicts=conflicts,
        total_evidence=len(graph.nodes),
        total_inferences=len(inferences),
    )
```

---

## 7. Narrative Builder

### Template System

```python
TEMPLATES = {
    # certainty levels → opening phrases
    "opening": {
        CertaintyLevel.CONFIRMED: [
            "Le informazioni disponibili confermano che {claim}.",
            "Esistono {n} fonti concordanti che indicano che {claim}.",
        ],
        CertaintyLevel.PROBABLE: [
            "Le evidenze suggeriscono che {claim}.",
            "Sulla base delle informazioni disponibili, {claim}.",
        ],
        CertaintyLevel.POSSIBLE: [
            "E possibile che {claim}.",
            "Alcune indicazioni puntano a {claim}.",
        ],
        CertaintyLevel.UNCERTAIN: [
            "Vi sono segnali deboli che indicano {claim}, ma con incertezza.",
            "Non e possibile confermare con certezza, ma esistono indizi su {claim}.",
        ],
        CertaintyLevel.UNKNOWN: [
            "Non sono disponibili informazioni sufficienti per {topic}.",
        ],
    },

    # conflict phrases
    "conflict": {
        "strong_precedence": [
            "Esiste una discrepanza tra le fonti. {winner_source} indica che {winner}, "
            "mentre {loser_source} suggerisce che {loser}. "
            "La prima risulta piu affidabile ({winner_conf:.0%} vs {loser_conf:.0%}).",
        ],
        "unresolved": [
            "Le fonti presentano informazioni contraddittorie: "
            "{source_a} indica {claim_a} ({conf_a:.0%}), "
            "mentre {source_b} indica {claim_b} ({conf_b:.0%}). "
            "Non e possibile determinare quale sia corretta.",
        ],
    },

    # evidence summary
    "evidence_summary": {
        "single_source": "La fonte e {source} (confidenza: {conf:.0%}).",
        "multi_source": "Sono disponibili {n} fonti da {sources} (confidenza media: {conf:.0%}).",
    },

    # knowledge gaps
    "gap": [
        "Mancano informazioni su: {gaps}.",
        "Non ho conoscenza riguardo a: {gaps}.",
    ],

    # inference derivation
    "inference": {
        "convergent_evidence": "Dall'analisi combinata di {n} evidenze, {conclusion}.",
        "reasoning_backed": "Il ragionamento logico, supportato da {n} evidenze, indica che {conclusion}.",
        "chain_inference": "Per inferenza dalla catena di conoscenze: {conclusion}.",
    },
}
```

### Text Generation Algorithm

```python
def build(self, synthesis: SynthesizedEvidence, response_mode: ResponseMode,
          confidence: float, doubt: float, query: str) -> NarrativeResult:

    parts = []

    # Section 1: Opening based on primary claim certainty
    if synthesis.primary_claims:
        primary = synthesis.primary_claims[0]  # highest weighted
        template = self._pick_template("opening", primary.certainty, primary.supporting_count)
        parts.append(template.format(
            claim=self._compose_claim_text(primary),
            topic=self._extract_topic(query),
            n=primary.supporting_count,
        ))

    # Section 2: Additional primary claims (if multiple)
    for claim in synthesis.primary_claims[1:3]:  # max 3
        if claim.confidence > 0.3:
            connector = self._pick_connector(claim.certainty)
            parts.append(f"{connector} {self._compose_claim_text(claim)}.")

    # Section 3: Derived inferences
    for inference in synthesis.derived_claims[:2]:  # max 2
        template = self._pick_template("inference", inference.inference_type)
        parts.append(template.format(
            n=inference.basis_count,
            conclusion=inference.conclusion,
        ))

    # Section 4: Conflicts (if any)
    for conflict in synthesis.conflicts[:2]:
        template = self._pick_template("conflict", conflict.resolution)
        parts.append(template.format(**conflict.__dict__))

    # Section 5: Evidence quality summary
    parts.append(self._evidence_summary(synthesis))

    # Section 6: Uncertainty caveats (if low confidence)
    if confidence < 0.5:
        parts.append(self._uncertainty_caveat(confidence, doubt))

    # Section 7: Knowledge gaps (if response mode is low/exploratory)
    if response_mode in (ResponseMode.LOW_CONFIDENCE, ResponseMode.EXPLORATORY):
        gaps = synthesis.knowledge_gaps
        if gaps:
            parts.append(self._gap_statement(gaps))

    narrative = "\n\n".join(p for p in parts if p)

    # Post-processing: language consistency, grammar, length control
    narrative = self._post_process(narrative, response_mode)

    return NarrativeResult(
        narrative=narrative,
        sections=len(parts),
        certainty_distribution=self._certainty_distribution(synthesis),
        has_conflicts=len(synthesis.conflicts) > 0,
        evidence_count=synthesis.total_evidence,
    )
```

### Language Consistency

All templates are in Italian (matching the project's primary language). English templates can be added later via a language parameter.

```python
def _post_process(self, text: str, mode: ResponseMode) -> str:
    # Trim to appropriate length based on response mode
    max_length = {
        ResponseMode.HIGH_CONFIDENCE: 800,
        ResponseMode.MEDIUM_CONFIDENCE: 600,
        ResponseMode.LOW_CONFIDENCE: 400,
        ResponseMode.EXPLORATORY: 300,
        ResponseMode.NO_KNOWLEDGE: 200,
    }.get(mode, 600)

    if len(text) > max_length:
        text = text[:max_length].rsplit(".", 1)[0] + "."

    return text
```

---

## 8. Uncertainty Management

Each claim carries a `CertaintyLevel` which controls how it's expressed:

| Level | Confidence Range | Expression Style | Caveat |
|-------|-----------------|-----------------|--------|
| CONFIRMED | >= 0.80, 2+ sources | "Le informazioni confermano..." | None |
| PROBABLE | >= 0.60 | "Le evidenze suggeriscono..." | None |
| POSSIBLE | >= 0.35 | "E possibile che..." | Subtle qualification |
| UNCERTAIN | >= 0.15 | "Vi sono segnali deboli..." | Strong caveat |
| UNKNOWN | < 0.15 | "Non sono disponibili..." | Full disclaimer |

The overall narrative certainty is derived from the distribution:
- If >60% of evidence is CONFIRMED/PROBABLE: confident tone
- If >40% is POSSIBLE: qualified tone
- If any UNCERTAIN/UNKNOWN: caveat appended

---

## 9. Conflict Management

### Detection
Edge-based: `contradicts` edges in EvidenceGraph.

### Resolution Hierarchy
1. **Source authority**: verified > consolidated > ephemeral > web > unknown
2. **Neuron agreement**: more neurons agreeing → higher weight
3. **Confidence**: higher activation wins
4. **Recency**: newer evidence wins in tie
5. **Unresolved**: if gap < 10%, both claims presented

### Presentation
- If resolved: winner stated, loser mentioned as "alternative view"
- If unresolved: both presented with uncertainty marker

---

## 10. Evidence Synthesis (Grouping/Dedup/Rank)

### Grouping
By concept overlap (Jaccard similarity of concept sets > 0.3).

### Deduplication
Within each group: if `text_similarity(a, b) > 0.8`, keep the higher-weight one.

### Ranking
Score = `weight * 0.4 + confidence * 0.3 + source_diversity * 0.2 + recency * 0.1`

### Top-N Selection
- Primary claims: top 3 groups
- Derived claims: top 2 inferences
- Conflicts: max 2 most severe

---

## 11. Explainable AI Output

```python
@dataclass
class CognitiveSynthesis:
    # Answer
    narrative: str                          # final human-readable answer

    # Confidence
    confidence: float                       # overall confidence (0.0-1.0)
    certainty_distribution: Dict[str, int]  # {"confirmed": 3, "probable": 2, ...}

    # Evidence
    evidence_count: int                     # total evidence nodes
    evidence_sources: List[str]             # unique source types used
    primary_evidence: str                   # dominant source type

    # Inference
    inference_count: int                    # total inferences made
    inference_depth: int                    # max chain length
    inference_types: List[str]              # ["convergent_evidence", "reasoning_backed"]

    # Consensus
    neuron_agreement: float                 # from ConsensusLayer
    neuron_count: int                       # activated neurons
    majority_specialization: str            # dominant neuron type

    # Conflicts
    conflicts_detected: int
    conflicts_resolved: int
    conflict_details: List[Dict]

    # Uncertainty
    knowledge_gaps: List[str]
    missing_information: List[str]
    uncertainty_level: str                  # "low"|"moderate"|"high"

    # Pipeline trace
    reasoning_steps: List[str]              # step-by-step reasoning trace
    confidence_breakdown: Dict[str, float]  # 8-factor breakdown
    pipeline_summary: List[str]             # which modules contributed
```

---

## 12. Pseudocode: Complete Pipeline Integration

```python
# In CognitiveRouter.process(), AFTER Phase 15 (all framework modules)

def _build_cognitive_response(self, query, embedding, mem_items, raw_answer,
                               reasoning_output, kg_result, entities, concepts,
                               intent_result, sufficiency, language_analysis,
                               consensus_result, fused_knowledge, confidence_breakdown,
                               response_mode_result, causal_reasoning):

    # 1. Build Evidence Graph
    evidence_graph = self.evidence_graph_builder.build(
        query=query,
        embedding=embedding,
        memory_items=mem_items,
        fused_knowledge=fused_knowledge,
        reasoning_output=reasoning_output,
        kg_result=kg_result,
        entities=entities,
        concepts=concepts,
        consensus=consensus_result,
    )

    # 2. Run Inference Engine
    inferences = self.inference_engine.propagate_and_infer(evidence_graph)
    conflicts = self.inference_engine.detect_conflicts(evidence_graph)

    # 3. Classify uncertainty
    for node in evidence_graph.nodes:
        node.certainty_label = self.uncertainty_classifier.classify_node(node, evidence_graph)

    # 4. Resolve conflicts
    resolved_conflicts = self.conflict_resolver.resolve(conflicts)

    # 5. Synthesize evidence
    synthesized = self.evidence_synthesizer.synthesize(evidence_graph, inferences, resolved_conflicts)

    # 6. Build narrative
    narrative_result = self.narrative_builder.build(
        synthesis=synthesized,
        response_mode=response_mode_result.mode,
        confidence=confidence_breakdown.overall,
        doubt=1.0 - confidence_breakdown.overall,
        query=query,
    )

    # 7. Build explainable output
    synthesis = CognitiveSynthesis(
        narrative=narrative_result.narrative,
        confidence=confidence_breakdown.overall,
        certainty_distribution=narrative_result.certainty_distribution,
        evidence_count=len(evidence_graph.nodes),
        evidence_sources=list(set(n.source_type for n in evidence_graph.nodes)),
        primary_evidence=max(
            set(n.source_type for n in evidence_graph.nodes),
            key=lambda s: sum(1 for n in evidence_graph.nodes if n.source_type == s),
            default="none"
        ),
        inference_count=len(inferences),
        inference_depth=max((i.strength for i in inferences), default=0),
        inference_types=list(set(i.type for i in inferences)),
        neuron_agreement=consensus_result.agreement_score,
        neuron_count=consensus_result.total_neurons,
        majority_specialization=consensus_result.majority_specialization,
        conflicts_detected=len(conflicts),
        conflicts_resolved=sum(1 for c in resolved_conflicts if c.resolution != "unresolved"),
        conflict_details=[asdict(c) for c in resolved_conflicts],
        knowledge_gaps=sufficiency.get("missing_information", []),
        missing_information=sufficiency.get("missing_information", []),
        uncertainty_level=self._compute_uncertainty_level(confidence_breakdown.overall, len(conflicts)),
        reasoning_steps=self._compose_reasoning_steps(evidence_graph, inferences),
        confidence_breakdown=confidence_breakdown.to_dict(),
        pipeline_summary=self._compose_pipeline_summary(evidence_graph, inferences, conflicts),
    )

    return synthesis
```

---

## 13. Example Input/Output

### Example 1: Knowledge Explanation

**Input:** "Cosa sai dell'intelligenza artificiale?"

**Current output:**
```
Ecco cosa conosco:
Domini: AI, intelligenza artificiale
Fonti: experience
```

**New output:**
```
Le informazioni disponibili indicano che l'intelligenza artificiale rappresenta
un campo di studi focalizzato sulla creazione di sistemi capaci di simulare
processi cognitivi.

Sono disponibili 3 fonti da experience, web (confidenza media: 72%).

Il ragionamento logico, supportato da 2 evidenze, indica che i sistemi cognitivi
basati su reti neurali rappresentano un approccio promettente.

Confidenza: 72%
Fonti principali: experience, web
Incertezza: moderata (alcune informazioni non verificate)
```

### Example 2: Contradictory Information

**Input:** "L'acqua bolle a 100 gradi?"

**New output:**
```
Esistono indicazioni che confermano che l'acqua pura bolle a 100 gradi
a pressione atmosferica standard.

Esiste una discrepanza tra le fonti. Una fonte indica 100 gradi
(confidenza: 95%), mentre un'altra indica 98 gradi (confidenza: 60%).
La prima risulta piu affidabile (95% vs 60%).

Le informazioni confermano che la temperatura di ebollizione varia
in base alla pressione atmosferica.
```

### Example 3: No Knowledge

**Input:** "Qual e il significato della vita?"

**New output:**
```
Non sono disponibili informazioni sufficienti su questo argomento.

Le evidenze disponibili riguardano principalmente aspetti filosofici
e scientifici, ma non consentono una risposta definitiva.
```

---

## 14. Implementation Plan (Incremental)

### Phase 1: Core Data Structures
- `EvidenceGraph`, `EvidenceNode`, `EvidenceEdge`
- `Inference`, `Conflict`, `CertaintyLevel`
- `SynthesizedEvidence`, `PrimaryClaim`, `DerivedClaim`
- `CognitiveSynthesis`, `NarrativeResult`

### Phase 2: EvidenceGraph Builder
- Build from router accumulated state
- Concept extraction and mapping
- Edge construction (supports/contradicts)

### Phase 3: Inference Engine
- Activation propagation
- Convergent evidence detection
- Reasoning+evidence combination
- KG chain inference
- Conflict detection

### Phase 4: Uncertainty Classifier
- Per-node classification
- Source-count and conflict modifiers

### Phase 5: Conflict Resolver
- Source authority ranking
- Confidence-based resolution
- Tie-breaking

### Phase 6: Evidence Synthesizer
- Concept grouping
- Deduplication
- Ranking and top-N selection

### Phase 7: Narrative Builder
- Template system
- Section composition
- Post-processing
- Language consistency

### Phase 8: Integration
- Modify CognitiveRouter to call CognitiveResponseBuilder
- Replace raw_answer with synthesis.narrative
- Pass synthesis to HTTP response

### Phase 9: Frontend Integration
- Display narrative in chat
- Display explainable metadata in detail panel

---

## 15. Computational Complexity

| Module | Time Complexity | Space Complexity | Notes |
|--------|----------------|-----------------|-------|
| EvidenceGraph.build() | O(N²) | O(N) | N = evidence nodes, typically 20-50 |
| Propagation | O(N² × R) | O(N) | R = rounds, typically 3 |
| Inference | O(N² + C) | O(I) | C = concept count, I = inferences |
| Conflict Detection | O(E) | O(K) | E = edges, K = conflicts |
| Synthesis | O(N log N) | O(N) | Sorting-dominated |
| Narrative | O(T) | O(T) | T = template count, constant |
| **Total** | **O(N²)** | **O(N)** | **With N ≤ 50, ~0.1ms** |

---

## 16. Future Optimizations

1. **Embedding-based dedup**: Use merged embedding from KnowledgeFusion for semantic dedup
2. **Causal chain narratives**: Integrate causal_reasoning.causal_chain into explicit cause-effect text
3. **Multi-language**: Template registry per language
4. **Interactive refinement**: Allow user to ask follow-ups about specific evidence
5. **Learning from feedback**: Track which narrative patterns correlate with high confidence
6. **Temporal reasoning**: Weight recent evidence higher for time-sensitive queries
7. **Cross-query memory**: Carry forward inferences from previous questions in conversation
