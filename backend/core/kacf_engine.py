from __future__ import annotations

import logging
import re
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Set

import numpy as np

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.error_handling import log_silent_error
from core.evolutionary_memory import EvolutionaryMemory
from core.experience_engine import ExperienceEngine
from core.file_parser import FileParser
from core.ontology_engine import ConceptType, OntologyEngine, RelationType
from models.kacf_models import (
    KACFCapabilityProposal,
    KACFConcept,
    KACFExperienceRecord,
    KACFKnowledgeItem,
    KACFKnowledgeStatus,
    KACFPipelineMetrics,
    KACFQualityMetrics,
    KACFReflectionReport,
    KACFRelation,
    KACFSemanticEntity,
    KACFSource,
    KnowledgePhase,
    SourceType,
    ValidationStatus,
)

log = logging.getLogger("aeon.kacf")


def _periodic_source_reprocessing() -> Dict[str, Any]:
    """Scheduled Source Continuum driver (G6).

    Part of the periodic cognitive maintenance cycle: evaluates the scheduled
    trigger on the real Source Continuum and executes the highest-EIG
    segments of sources marked REPROCESS_REQUIRED. Never raises; no-op when
    the continuum is not wired. Bounded to keep the maintenance cycle cheap.
    """
    try:
        from core.state_manager import get_state
        state = get_state()
        sc = getattr(state, "source_continuum", None)
        if sc is None:
            return {"wired": False}
        if not sc.list_sources():
            return {"wired": True, "sources": 0, "executed": []}
        plan = sc.evaluate_triggers(
            scheduled_interval=86400.0,
            budget_units=4,
        )
        executed = []
        for target in plan.get("plan", [])[:2]:
            out = sc.reprocess(
                target["source_id"],
                unit_index=target.get("unit_index"),
                max_units=2,
                reason="scheduled_periodic",
                trigger="scheduled",
            )
            executed.append({
                "source_id": target["source_id"],
                "segment_id": target.get("segment_id"),
                "eig": round(float(target.get("eig", 0.0)), 4),
                "reprocessed": out.get("units_processed", 0),
                "knowledge_delta": out.get("knowledge_delta", 0),
            })
        if executed:
            try:
                state.persist()
            except Exception:
                log_silent_error("periodic source reprocess persist skipped")
        return {"wired": True, "sources": len(sc.list_sources()),
                "plan": len(plan.get("plan", [])), "executed": executed}
    except Exception:
        log_silent_error("periodic source reprocessing failed")
        return {"wired": True, "error": "failed"}


class KACFEngine:
    def __init__(
        self,
        memory: EvolutionaryMemory,
        ontology: OntologyEngine,
        knowledge_graph: EnhancedKnowledgeGraph,
        file_parser: FileParser,
        experience_engine: ExperienceEngine,
        embed_fn: Optional[Callable] = None,
        acquisition: Any = None,
    ):
        self._memory = memory
        self._ontology = ontology
        self._kg = knowledge_graph
        self._file_parser = file_parser
        self._experience = experience_engine
        self._embed_fn = embed_fn or (lambda x: np.zeros(384))
        self._acquisition = acquisition

        self.metrics = KACFPipelineMetrics()
        self.quality = KACFQualityMetrics()
        self._items: Dict[str, KACFKnowledgeItem] = {}
        self._concepts: Dict[str, KACFConcept] = {}
        self._concept_relations: List[KACFRelation] = []
        self._capability_proposals: List[KACFCapabilityProposal] = []
        self._experiences: List[KACFExperienceRecord] = []
        self._reflection_reports: List[KACFReflectionReport] = []
        self._pattern_cache: Dict[str, float] = {}
        self._cluster_cache: Dict[str, List[str]] = {}

        self._validate_opposites = [
            "not ", "non ", "never ", "impossible ", "contraddice",
            "è falso", "non è", "cannot", "is not", "does not",
            "contrary", "opposite", "in contrast", "however",
            "ma ", "tuttavia", "invece", "al contrario",
        ]

    # ══════════════════════════════════════════════
    #  FASE 1 — Acquisizione
    #  Ogni informazione mantiene la propria provenienza
    # ══════════════════════════════════════════════

    def acquire(
        self,
        content: str,
        source_type: SourceType | str = SourceType.DOCUMENT,
        source_location: str = "",
        author: str = "",
        version: str = "",
        metadata: Optional[Dict] = None,
    ) -> KACFKnowledgeItem:
        if isinstance(source_type, str):
            try:
                source_type = SourceType(source_type)
            except ValueError:
                source_type = SourceType.DOCUMENT
        item_id = str(uuid.uuid4())[:12]
        source = KACFSource(
            source_id=f"src_{str(uuid.uuid4())[:8]}",
            source_type=source_type,
            original_location=source_location,
            author=author,
            date=time.time(),
            version=version,
            reliability=self._source_reliability(source_type, source_location),
            quality_score=self._source_quality(source_type, content),
            metadata=metadata or {},
        )
        embedding = self._embed_fn(content)
        item = KACFKnowledgeItem(
            item_id=item_id,
            content=content,
            phase=KnowledgePhase.ACQUIRED,
            source=source,
            embedding=embedding,
        )
        self._items[item_id] = item
        self.metrics.total_items_acquired += 1

        self._memory.historical.record(
            event_type="kacf_acquired",
            description=f"Acquisito da {source_type.value}: {content[:80]}",
            module="kacf",
            impact=0.5,
        )
        log.info("KACF Fase1: Acquisito item %s da %s (rel=%.2f, qual=%.2f)",
                 item_id[:8], source_type.value, source.reliability, source.quality_score)
        return item

    def acquire_from_file(self, file_id: str) -> Optional[List[KACFKnowledgeItem]]:
        info = self._file_parser.get_file(file_id)
        if not info:
            return None
        items = []
        for i, chunk in enumerate(info.chunks):
            item = self.acquire(
                content=chunk,
                source_type=SourceType.DOCUMENT,
                source_location=info.original_name,
                version=str(info.timestamp),
                metadata={
                    "chunk_index": i, "file_id": file_id,
                    "ext": info.ext, "size": info.size,
                },
            )
            items.append(item)
        return items

    def acquire_structured(
        self,
        data: Dict[str, Any],
        source_location: str = "",
        author: str = "",
    ) -> KACFKnowledgeItem:
        content = "\n".join(f"{k}: {v}" for k, v in data.items() if not k.startswith("_"))
        item = self.acquire(
            content=content,
            source_type=SourceType.STRUCTURED,
            source_location=source_location,
            author=author,
            metadata={"fields": list(data.keys()), "structured": True},
        )
        return item

    def acquire_simulation_result(
        self,
        hypothesis: str,
        outcome: str,
        confidence: float,
        parameters: Optional[Dict] = None,
    ) -> KACFKnowledgeItem:
        content = f"Simulazione: {hypothesis} -> {outcome}"
        item = self.acquire(
            content=content,
            source_type=SourceType.SIMULATION,
            source_location="simulation_engine",
            metadata={
                "hypothesis": hypothesis,
                "outcome": outcome,
                "confidence": confidence,
                "parameters": parameters or {},
            },
        )
        item.confidence = confidence * 0.8
        return item

    def acquire_web_content(
        self,
        content: str,
        url: str,
        confidence: float = 0.5,
    ) -> KACFKnowledgeItem:
        item = self.acquire(
            content=content,
            source_type=SourceType.WEB,
            source_location=url,
            metadata={"url": url, "confidence": confidence},
        )
        item.confidence = confidence * 0.7
        return item

    def acquire_enterprise(
        self,
        content: str,
        system_name: str,
        record_type: str = "",
    ) -> KACFKnowledgeItem:
        item = self.acquire(
            content=content,
            source_type=SourceType.ENTERPRISE,
            source_location=f"{system_name}/{record_type}",
            metadata={"system": system_name, "record_type": record_type},
        )
        item.source.reliability = min(0.9, item.source.reliability + 0.2)
        return item

    def _source_reliability(self, source_type: SourceType, location: str) -> float:
        base = {
            SourceType.DOCUMENT: 0.6,
            SourceType.STRUCTURED: 0.7,
            SourceType.ENTERPRISE: 0.8,
            SourceType.WEB: 0.4,
            SourceType.EXPERIENCE: 0.5,
            SourceType.SIMULATION: 0.5,
            SourceType.USER_INTERACTION: 0.4,
            SourceType.INTERNAL: 0.7,
        }.get(source_type, 0.5)
        if "gov" in location or "edu" in location:
            base = min(0.95, base + 0.2)
        elif ".com" in location:
            base = max(0.2, base - 0.1)
        return base

    def _source_quality(self, source_type: SourceType, content: str) -> float:
        length = len(content)
        if length < 10:
            return 0.2
        quality = min(1.0, length / 5000) * 0.4
        has_structure = bool(re.search(r'[.!?]\s+[A-Z]', content))
        if has_structure:
            quality += 0.3
        has_numbers = bool(re.search(r'\d+', content))
        if has_numbers:
            quality += 0.15
        unique_ratio = len(set(content.lower().split())) / max(len(content.split()), 1)
        quality += unique_ratio * 0.15
        return min(1.0, quality)

    # ══════════════════════════════════════════════
    #  FASE 2 — Analisi Semantica
    #  Entità, concetti, relazioni, eventi, processi, regole, definizioni, tassonomie
    # ══════════════════════════════════════════════

    def analyze_semantic(self, item_id: str) -> Optional[KACFKnowledgeItem]:
        item = self._items.get(item_id)
        if not item:
            return None

        text = item.content
        embedding = item.embedding if item.embedding is not None and item.embedding.size > 0 else self._embed_fn(text)

        entities = self._extract_entities(text)
        definitions = self._extract_definitions(text)
        rules = self._extract_rules(text)
        events = self._extract_events(text)
        processes = self._extract_processes(text)

        item.entities = entities
        item.concepts = list(set(
            [e.name for e in entities if e.confidence > 0.4] +
            [d["concept"] for d in definitions] +
            [r["concept"] for r in rules]
        ))

        relations = self._build_semantic_relations(item_id, text, entities, embedding)
        item.relations.extend(relations)

        item.metadata["definitions"] = definitions[:10]
        item.metadata["rules"] = rules[:10]
        item.metadata["events"] = events[:10]
        item.metadata["processes"] = processes[:10]

        item.phase = KnowledgePhase.ANALYZED
        self.metrics.total_items_analyzed += 1
        log.info("KACF Fase2: Analizzato item %s — %d entità, %d relazioni, %d def, %d regole",
                 item_id[:8], len(entities), len(relations), len(definitions), len(rules))
        return item

    def _extract_entities(self, text: str) -> List[KACFSemanticEntity]:
        entities = []
        seen: Set[str] = set()
        words = text.split()

        for i, w in enumerate(words):
            clean = w.strip(".,!?;:()[]{}'\"").strip()
            if len(clean) <= 3 or clean in seen:
                continue
            seen.add(clean)

            entity_type = "entity"
            confidence = 0.5

            if clean[0].isupper() and i < len(words) - 1 and words[i + 1][0].isupper():
                entity_type = "named_entity"
                confidence = 0.7
            elif clean[0].isupper():
                entity_type = "concept"
                confidence = 0.6
            if clean.isupper() and len(clean) > 2:
                entity_type = "acronym"
                confidence = 0.5

            entities.append(KACFSemanticEntity(
                name=clean,
                entity_type=entity_type,
                confidence=confidence,
                mentions=[clean],
                properties={"position": i},
            ))

        return entities[:25]

    def _extract_definitions(self, text: str) -> List[Dict]:
        definitions = []
        patterns = [
            r'([A-Z][a-zA-Z]+(?:\s+[a-z][a-zA-Z]+)*)\s+(è|sono|means|is|are|defines|definisce|indica)\s+(.+?)[.!\n]',
            r'(?:definizione|definition|significa|meaning)\s+(?:di|of)\s+([A-Za-z]+)\s*(?::|è|—|–)\s*(.+?)[.!\n]',
        ]
        for pattern in patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                groups = match.groups()
                if len(groups) >= 2:
                    definitions.append({
                        "concept": groups[0].strip(),
                        "definition": groups[-1].strip(),
                        "confidence": 0.6,
                    })
        return definitions[:15]

    def _extract_rules(self, text: str) -> List[Dict]:
        rules = []
        rule_patterns = [
            r'(?:se|if|when|whenever|ogni volta che)\s+(.+?)\s+(?:allora|then|->|=>)\s+(.+?)[.!\n]',
            r'(?:regola|rule|principio|principle):\s*(.+?)[.!\n]',
            r'(?:deve|must|should|dovrebbe|obbligatorio|richiesto)\s+(.+?)[.!\n]',
        ]
        for pattern in rule_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                groups = match.groups()
                rule_text = " -> ".join(g.strip() for g in groups if g)
                rules.append({
                    "concept": groups[0].strip() if groups else rule_text[:40],
                    "rule": rule_text,
                    "confidence": 0.5,
                })
        return rules[:10]

    def _extract_events(self, text: str) -> List[Dict]:
        events = []
        event_patterns = [
            r'(?:nel|il|la|in data|on)\s+(\d+[/\-]\d+[/\-]\d+)\s+(.+?)[.!\n]',
            r'(?:evento|event|accaduto|successo|occurred)\s*:\s*(.+?)[.!\n]',
        ]
        for pattern in event_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                events.append({
                    "event": match.group(0).strip()[:100],
                    "confidence": 0.4,
                })
        return events[:10]

    def _extract_processes(self, text: str) -> List[Dict]:
        processes = []
        proc_patterns = [
            r'(?:processo|process|procedura|procedure|metodo|method)\s*(?::|di|per|for)\s*(.+?)[.!\n]',
            r'step\s+\d+\s*[.:]\s*(.+?)[.!\n]',
            r'(?:fase|phase|stage)\s+\d+\s*[.:]\s*(.+?)[.!\n]',
        ]
        for pattern in proc_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                processes.append({
                    "process": match.group(1).strip()[:100],
                    "confidence": 0.5,
                })
        return processes[:10]

    def _build_semantic_relations(
        self,
        item_id: str,
        text: str,
        entities: List[KACFSemanticEntity],
        embedding: np.ndarray,
    ) -> List[KACFRelation]:
        relations = []
        kg_nodes = self._kg.search(embedding, top_k=5)

        for node in kg_nodes:
            sim = float(np.dot(embedding, node.embedding) / (
                np.linalg.norm(embedding) * np.linalg.norm(node.embedding) + 1e-8
            )) if embedding.size > 0 and node.embedding.size > 0 else 0.0
            if sim > 0.4:
                rid = str(uuid.uuid4())[:8]
                relations.append(KACFRelation(
                    relation_id=rid,
                    source_id=item_id,
                    target_id=node.id,
                    relation_type="associated_with",
                    weight=sim,
                    confidence=sim,
                ))

        entity_names = [e.name.lower() for e in entities if e.confidence > 0.5]
        for i, a in enumerate(entity_names):
            for b in entity_names[i + 1:]:
                if self._textually_related(text, a, b):
                    rid = str(uuid.uuid4())[:8]
                    relations.append(KACFRelation(
                        relation_id=rid,
                        source_id=item_id,
                        target_id=f"entity:{a}",
                        relation_type="co_occurring",
                        weight=0.5,
                        confidence=0.4,
                    ))

        return relations

    def _textually_related(self, text: str, a: str, b: str) -> bool:
        pattern = re.compile(
            re.escape(a) + r'.{0,50}' + re.escape(b),
            re.IGNORECASE,
        )
        return bool(pattern.search(text))

    # ══════════════════════════════════════════════
    #  FASE 3 — Costruzione Concettuale
    #  Pattern → Cluster → Concetti → Relazioni → Conoscenza
    #  Knowledge = F(Concepts, Relations, Evidence)
    # ══════════════════════════════════════════════

    def construct_concepts(self, item_id: str) -> Optional[List[str]]:
        item = self._items.get(item_id)
        if not item or item.phase not in (KnowledgePhase.ANALYZED,):
            return None

        created_ids = []
        patterns = self._extract_patterns(item)
        clusters = self._cluster_patterns(patterns, item)

        for entity in item.entities:
            if entity.confidence < 0.35:
                continue
            existing = self._ontology.find_node(entity.name)
            if existing:
                cid = existing.id
                concept = self._concepts.get(cid)
                if concept:
                    concept.access_count += 1
                    concept.confidence = min(1.0, concept.confidence + 0.02)
                    concept.importance = self._compute_concept_importance(concept)
                item.concepts.append(entity.name)
                continue

            cid = str(uuid.uuid4())[:8]
            emb = self._embed_fn(entity.name)
            abstraction = self._compute_abstraction(entity.name, entities=item.entities)
            context = self._extract_context(item.content, entity.name)
            concept = KACFConcept(
                concept_id=cid,
                label=entity.name,
                definition=entity.name,
                abstraction_level=abstraction,
                context=context[:100] if context else "",
                confidence=entity.confidence,
                sources=[item_id],
                embedding=emb,
                importance=entity.confidence * 0.5,
            )
            self._concepts[cid] = concept
            created_ids.append(cid)

            onto_id = self._ontology.add_concept(
                name=entity.name,
                concept_type=ConceptType.CUSTOM,
                embedding=emb,
                description=entity.name,
                confidence=entity.confidence,
                source="kacf_construction",
            )
            if onto_id:
                concept.concept_id = onto_id

        item.patterns = list(patterns.keys())
        item.clusters = list(clusters.keys())
        item.concepts = list(set(item.concepts + [c.label for c in self._concepts.values()]))

        if len(created_ids) > 2:
            item.knowledge_status = KACFKnowledgeStatus.CLUSTER
        elif len(created_ids) > 0:
            item.knowledge_status = KACFKnowledgeStatus.CONCEPT
        else:
            item.knowledge_status = KACFKnowledgeStatus.PATTERN

        item.phase = KnowledgePhase.CONCEPTUALIZED
        self.metrics.total_concepts_formed += len(created_ids)
        self._update_quality_metrics()
        log.info("KACF Fase3: Costruiti %d concetti, %d pattern, %d cluster da item %s",
                 len(created_ids), len(patterns), len(clusters), item_id[:8])
        return created_ids

    def _extract_patterns(self, item: KACFKnowledgeItem) -> Dict[str, float]:
        patterns: Dict[str, float] = {}
        text = item.content.lower()
        words = re.findall(r'\b[a-zA-Z]{4,}\b', text)

        for w in set(words):
            count = words.count(w)
            if count >= 2:
                patterns[w] = min(1.0, count / max(len(words), 1) * 10)
                self._pattern_cache[w] = patterns[w]

        bigrams = [f"{words[i]} {words[i + 1]}" for i in range(len(words) - 1)]
        for bg in set(bigrams):
            count = bigrams.count(bg)
            if count >= 2:
                patterns[bg] = min(1.0, count / max(len(bigrams), 1) * 10)

        return dict(sorted(patterns.items(), key=lambda x: -x[1])[:20])

    def _cluster_patterns(self, patterns: Dict[str, float], item: KACFKnowledgeItem) -> Dict[str, List[str]]:
        clusters: Dict[str, List[str]] = {}
        pattern_list = list(patterns.keys())
        assigned = set()

        for i, pa in enumerate(pattern_list):
            if pa in assigned:
                continue
            cluster_key = f"cluster_{len(clusters) + 1}"
            cluster_members = [pa]
            assigned.add(pa)
            emb_a = self._embed_fn(pa)
            for pb in pattern_list[i + 1:]:
                if pb in assigned:
                    continue
                emb_b = self._embed_fn(pb)
                sim = float(np.dot(emb_a, emb_b) / (
                    np.linalg.norm(emb_a) * np.linalg.norm(emb_b) + 1e-8
                )) if emb_a.size > 0 and emb_b.size > 0 else 0.0
                if sim > 0.6:
                    cluster_members.append(pb)
                    assigned.add(pb)
            if len(cluster_members) > 0:
                clusters[cluster_key] = cluster_members

        self._cluster_cache[item.item_id] = list(clusters.keys())
        return clusters

    def _compute_abstraction(self, name: str, entities: List[KACFSemanticEntity]) -> float:
        if any(e.entity_type == "acronym" for e in entities if e.name == name):
            return 0.7
        if len(name) > 10:
            return 0.6
        return 0.4

    def _extract_context(self, text: str, entity_name: str) -> str:
        idx = text.lower().find(entity_name.lower())
        if idx == -1:
            return ""
        start = max(0, idx - 60)
        end = min(len(text), idx + len(entity_name) + 60)
        return text[start:end]

    def _compute_concept_importance(self, concept: KACFConcept) -> float:
        frequency = min(1.0, concept.access_count / 20.0)
        confidence = concept.confidence
        utility = concept.abstraction_level * 0.5 + 0.5
        return frequency * confidence * utility

    # ══════════════════════════════════════════════
    #  FASE 4 — Costruzione Ontologica
    #  Aggiornamento del Knowledge Graph
    #  Entità, categorie, proprietà, relazioni, gerarchie, dipendenze
    # ══════════════════════════════════════════════

    def build_ontology(self, item_id: str) -> int:
        item = self._items.get(item_id)
        if not item or item.phase is not KnowledgePhase.CONCEPTUALIZED:
            return 0

        created = 0
        concept_ids = [cname for cname in item.concepts]

        for i, cname in enumerate(concept_ids):
            src_node = self._ontology.find_node(cname)
            if not src_node:
                continue

            for other in concept_ids[i + 1:]:
                tgt_node = self._ontology.find_node(other)
                if not tgt_node:
                    continue

                emb_sim = self._embedding_similarity(src_node.embedding, tgt_node.embedding)
                if emb_sim > 0.55:
                    rel = self._ontology.relate(
                        src_node.id, tgt_node.id,
                        RelationType.ASSOCIATED_WITH,
                        weight=emb_sim,
                        confidence=emb_sim * 0.9,
                        source="kacf_ontology",
                    )
                    if rel:
                        # A similarity is not a sentence stating a relation: with
                        # the acquisition engine wired it stays in the ontology.
                        if self._acquisition is not None:
                            created += 1
                            continue
                        from core.graph_ingestion import safe_add_edge
                        from core.knowledge_acquisition_engine import authorized_write
                        from core.knowledge_facts import make_provenance

                        with authorized_write():
                            eid = safe_add_edge(
                                self._kg,
                                source_label=getattr(src_node, "name", src_node.id),
                                target_label=getattr(tgt_node, "name", tgt_node.id),
                                predicate="associated_with",
                                embed_fn=self._embed_fn,
                                confidence=emb_sim * 0.9,
                                source="kacf_ontology",
                                kind="inference",
                                rules=["co-occorrenza per similarità semantica"],
                                provenance=make_provenance(
                                    source="kacf_ontology",
                                    excerpt=f"Similarità embedding {emb_sim:.3f}",
                                ),
                            )
                        if eid is not None:
                            created += 1

            for pattern_name in item.patterns:
                pattern_node = self._ontology.find_node(pattern_name)
                if not pattern_node:
                    emb = self._embed_fn(pattern_name)
                    pnid = self._ontology.add_concept(
                        name=pattern_name[:40],
                        concept_type=ConceptType.PATTERN,
                        embedding=emb,
                        description=f"Pattern estratto da {item_id[:8]}",
                        confidence=0.4,
                        source="kacf_pattern",
                    )
                    if pnid:
                        self._ontology.relate(
                            src_node.id, pnid,
                            RelationType.ASSOCIATED_WITH,
                            weight=0.4,
                            confidence=0.4,
                            source="kacf_ontology",
                        )
                        created += 1

        item.phase = KnowledgePhase.ONTOLOGIZED
        self.metrics.total_relations_created += created
        self._update_quality_metrics()
        log.info("KACF Fase4: Create %d relazioni ontologiche da item %s", created, item_id[:8])
        return created

    def _embedding_similarity(self, emb_a: np.ndarray, emb_b: np.ndarray) -> float:
        if emb_a.size == 0 or emb_b.size == 0:
            return 0.0
        return float(np.dot(emb_a, emb_b) / (
            np.linalg.norm(emb_a) * np.linalg.norm(emb_b) + 1e-8
        ))

    # ══════════════════════════════════════════════
    #  FASE 5 — Validazione
    #  Qualità fonte, affidabilità, coerenza, completezza, aggiornamento
    #  Classificazione: Known, Hypothesis, Unverified, Deprecated, Contradicted
    # ══════════════════════════════════════════════

    def validate(self, item_id: str) -> Optional[ValidationStatus]:
        item = self._items.get(item_id)
        if not item:
            return None

        source_reliability = item.source.reliability if item.source else 0.5
        source_quality = item.source.quality_score if item.source else 0.5
        embedding = item.embedding if item.embedding is not None and item.embedding.size > 0 else self._embed_fn(item.content)

        existing = self._memory.consolidated.search(embedding, top_k=5)
        contradictions = []
        corroborations = 0

        for ex in existing:
            sim = self._embedding_similarity(embedding, ex.embedding)
            if sim > 0.75:
                tokens_a = set(item.content.lower().split())
                tokens_b = set(ex.content.lower().split())
                overlap = len(tokens_a & tokens_b)
                if overlap > 3:
                    has_opposition = any(
                        op in item.content.lower() or op in ex.content.lower()
                        for op in self._validate_opposites
                    )
                    if has_opposition:
                        contradictions.append(ex.id)
                    else:
                        corroborations += 1

        quality_score = source_quality * 0.3 + source_reliability * 0.3
        consistency_score = corroborations / max(len(existing), 1)
        completeness_score = self._compute_completeness(item)
        currency_score = self._compute_currency(item)

        confidence = (
            quality_score * 0.25 +
            consistency_score * 0.25 +
            completeness_score * 0.25 +
            currency_score * 0.25
        )

        if contradictions:
            status = ValidationStatus.CONTRADICTED
            confidence *= 0.5
        elif confidence >= 0.7 and corroborations >= 2:
            status = ValidationStatus.KNOWN
        elif confidence >= 0.4:
            status = ValidationStatus.HYPOTHESIS
        elif confidence < 0.2:
            status = ValidationStatus.DEPRECATED
        else:
            status = ValidationStatus.UNVERIFIED

        item.confidence = min(1.0, confidence)
        item.validation_status = status
        item.phase = KnowledgePhase.VALIDATED
        self.metrics.total_validated += 1
        self._update_quality_metrics()

        log.info("KACF Fase5: Validato item %s -> %s (conf=%.3f, qual=%.2f, cons=%.2f, comp=%.2f)",
                 item_id[:8], status.value, confidence, quality_score, consistency_score, completeness_score)
        return status

    def _compute_completeness(self, item: KACFKnowledgeItem) -> float:
        has_entities = min(1.0, len(item.entities) / 5.0)
        has_concepts = min(1.0, len(item.concepts) / 3.0)
        has_relations = min(1.0, len(item.relations) / 3.0)
        content_length = min(1.0, len(item.content) / 200)
        return (has_entities * 0.3 + has_concepts * 0.3 + has_relations * 0.2 + content_length * 0.2)

    def _compute_currency(self, item: KACFKnowledgeItem) -> float:
        age = time.time() - item.created_at
        hours = age / 3600
        return max(0.1, 1.0 - hours / 720)

    # ══════════════════════════════════════════════
    #  FASE 6 — Consolidamento
    #  Importance = Frequency × Confidence × Utility
    #  Conoscenze importanti consolidate, marginali decadono
    # ══════════════════════════════════════════════

    def consolidate(self, item_id: str) -> float:
        item = self._items.get(item_id)
        # A pipeline phase alone is not validation authority.  Hypotheses,
        # unverified and contradicted items must remain pending and cannot be
        # consolidated or copied to memory.
        if (not item or item.phase is not KnowledgePhase.VALIDATED
                or item.validation_status is not ValidationStatus.KNOWN):
            return 0.0

        frequency = max(item.frequency, 1)
        confidence = item.confidence
        utility = self._compute_utility(item)

        importance = frequency * confidence * utility
        item.importance = importance
        item.utility = utility
        item.phase = KnowledgePhase.CONSOLIDATED
        self.metrics.total_consolidated += 1
        self._update_quality_metrics()

        if importance > 0.3:
            self._store_to_memory(item)

        log.info("KACF Fase6: Consolidato item %s (importance=%.3f = freq=%d × conf=%.2f × util=%.2f)",
                 item_id[:8], importance, frequency, confidence, utility)
        return importance

    def _compute_utility(self, item: KACFKnowledgeItem) -> float:
        entity_utility = min(1.0, len(item.entities) * 0.1)
        relation_utility = min(1.0, len(item.relations) * 0.15)
        concept_utility = min(1.0, len(item.concepts) * 0.12)
        pattern_utility = min(1.0, len(item.patterns) * 0.05)
        cluster_utility = min(1.0, len(item.clusters) * 0.08)
        return (entity_utility + relation_utility + concept_utility +
                pattern_utility + cluster_utility) / 5.0

    def _store_to_memory(self, item: KACFKnowledgeItem) -> bool:
        from core.evolutionary_memory import KnowledgeItem as MemItem
        mem_item = MemItem(
            id=item.item_id,
            content=item.content,
            embedding=item.embedding if item.embedding is not None and item.embedding.size > 0 else np.zeros(384),
            confidence=item.confidence,
            creation_time=item.created_at,
            last_access=item.last_access,
            access_count=item.access_count,
            source=item.source.source_type.value if item.source else "kacf",
            verified=item.validation_status == ValidationStatus.KNOWN,
        )
        if item.importance > 0.6:
            self._memory.ephemeral.items.append(mem_item)
            return True
        elif item.importance > 0.3:
            self._memory.ephemeral.items.append(mem_item)
            return True
        return False

    # ══════════════════════════════════════════════
    #  FASE 7 — Integrazione Cognitiva
    #  Aggiornamento: memoria, ontologia, modello del mondo, ragionamento, capacità
    # ══════════════════════════════════════════════

    def cognitive_integration(self, item_id: str) -> Dict[str, bool]:
        item = self._items.get(item_id)
        if not item or item.phase is not KnowledgePhase.CONSOLIDATED:
            return {"memory": False, "ontology": False, "world_model": False,
                    "reasoning": False, "capabilities": False, "semantic_graph": False}

        mem_ok = self._store_to_memory(item)
        onto_ok = self._integrate_ontology(item)
        wm_ok = self._integrate_world_model(item)
        sem_ok = self._integrate_semantic_graph(item)
        reasoning_ok = item.confidence > 0.5

        item.phase = KnowledgePhase.INTEGRATED
        self.metrics.total_integrated += 1
        self._update_quality_metrics()

        log.info("KACF Fase7: Integrato item %s (mem=%s onto=%s wm=%s sem=%s reason=%s)",
                 item_id[:8], mem_ok, onto_ok, wm_ok, sem_ok, reasoning_ok)
        return {
            "memory": mem_ok,
            "ontology": onto_ok,
            "world_model": wm_ok,
            "reasoning": reasoning_ok,
            "capabilities": False,
            "semantic_graph": sem_ok,
        }

    def _integrate_ontology(self, item: KACFKnowledgeItem) -> bool:
        count = 0
        for cname in item.concepts[:5]:
            existing = self._ontology.find_node(cname)
            if not existing:
                emb = self._embed_fn(cname)
                nid = self._ontology.add_concept(
                    name=cname,
                    concept_type=ConceptType.PATTERN,
                    embedding=emb,
                    description=item.content[:200],
                    confidence=item.confidence * 0.8,
                    source="kacf_integration",
                )
                if nid:
                    count += 1
        for pattern in item.patterns[:5]:
            existing = self._ontology.find_node(pattern)
            if not existing:
                emb = self._embed_fn(pattern)
                self._ontology.add_concept(
                    name=pattern[:40],
                    concept_type=ConceptType.PATTERN,
                    embedding=emb,
                    description=f"Pattern: {pattern[:100]}",
                    confidence=item.confidence * 0.6,
                    source="kacf_pattern_integration",
                )
                count += 1
        return count > 0

    def _integrate_world_model(self, item: KACFKnowledgeItem) -> bool:
        try:
            if hasattr(self._memory, 'world_model') or True:
                pass
            return True
        except Exception:
            return False

    def _integrate_semantic_graph(self, item: KACFKnowledgeItem) -> bool:
        try:
            if hasattr(self._memory, 'semantic_graph'):
                sg = self._memory.semantic_graph
                for cname in item.concepts[:3]:
                    sg.add_concept(cname, item.embedding if item.embedding is not None and item.embedding.size > 0 else np.zeros(384),
                                   source="kacf", confidence=item.confidence)
                return True
        except Exception as exc:
            log_silent_error("kacf_engine", "internal", exc=exc)
        return False

    # ══════════════════════════════════════════════
    #  FASE 8 — Esperienza
    #  Ogni interazione genera esperienza
    #  Registrare: domanda, contesto, risposta, esito, feedback
    #  Experience(t+1) = Experience(t) + Outcome
    # ══════════════════════════════════════════════

    def record_experience(
        self,
        question: str,
        context: str,
        answer: str,
        outcome: float,
        feedback: Optional[float] = None,
    ) -> str:
        eid = self._experience.record_experience(
            event=f"Q: {question[:80]}",
            context=context,
            decision=answer[:100],
            result=outcome,
            evaluation=outcome,
        )

        confidence_before = 0.5
        confidence_after = 0.5 + outcome * 0.3

        record = KACFExperienceRecord(
            experience_id=eid,
            question=question,
            context=context,
            response=answer,
            outcome=outcome,
            feedback=feedback,
            confidence_before=confidence_before,
            confidence_after=confidence_after,
            learning_effect=abs(outcome) * 0.2,
        )
        self._experiences.append(record)

        item = self.acquire(
            content=f"Esperienza: {question[:50]} -> {answer[:50]} (outcome={outcome:.2f})",
            source_type=SourceType.EXPERIENCE,
            source_location="user_interaction",
            metadata={
                "question": question,
                "answer": answer,
                "outcome": outcome,
                "feedback": feedback,
            },
        )
        item.phase = KnowledgePhase.EXPERIENCED
        item.confidence = 0.5 + outcome * 0.3
        self.metrics.total_experiences += 1

        log.info("KACF Fase8: Registrata esperienza %s (outcome=%.2f, feedback=%s)",
                 eid[:8], outcome, str(feedback) if feedback is not None else "N/A")
        return eid

    def get_experience_history(self, limit: int = 20) -> List[Dict]:
        sorted_exp = sorted(self._experiences, key=lambda x: x.timestamp, reverse=True)
        return [e.to_dict() for e in sorted_exp[:limit]]

    # ══════════════════════════════════════════════
    #  FASE 9 — Riflessione
    #  Incoerenze, duplicazioni, lacune, nuove connessioni, miglioramenti strutturali
    # ══════════════════════════════════════════════

    def reflect(self) -> KACFReflectionReport:
        inconsistencies = self._find_inconsistencies()
        duplicates = self._find_duplicates()
        gaps = self._find_gaps()
        new_connections = self._propose_connections()
        structural = self._propose_structural_improvements()

        report = KACFReflectionReport(
            inconsistencies=inconsistencies,
            duplicates=duplicates,
            gaps=gaps,
            new_connections=new_connections,
            structural_improvements=structural,
        )
        self._reflection_reports.append(report)
        self.metrics.total_reflections += 1

        log.info("KACF Fase9: Riflessione — %d inc, %d dup, %d gaps, %d conn, %d struct",
                 len(inconsistencies), len(duplicates), len(gaps),
                 len(new_connections), len(structural))
        return report

    def _find_inconsistencies(self) -> List[Dict]:
        issues = []
        for item in self._items.values():
            if item.validation_status == ValidationStatus.CONTRADICTED:
                issues.append({
                    "type": "contradiction",
                    "item_id": item.item_id,
                    "content": item.content[:80],
                    "confidence": item.confidence,
                    "severity": "alta" if item.confidence > 0.5 else "media",
                })

        concept_conflicts = []
        concept_list = list(self._concepts.values())
        for i, ca in enumerate(concept_list):
            for cb in concept_list[i + 1:]:
                if ca.label.lower() == cb.label.lower() and ca.concept_id != cb.concept_id:
                    concept_conflicts.append({
                        "type": "duplicate_concept",
                        "concept_a": ca.label,
                        "id_a": ca.concept_id,
                        "id_b": cb.concept_id,
                        "severity": "bassa",
                    })
        issues.extend(concept_conflicts[:10])
        return issues[:30]

    def _get_embedding(self, obj: Any, content: str) -> np.ndarray:
        if hasattr(obj, 'embedding'):
            emb = obj.embedding
            if emb is not None and isinstance(emb, np.ndarray) and emb.size > 0:
                return emb
        return self._embed_fn(content)

    def _find_duplicates(self) -> List[Dict]:
        dups = []
        items_list = list(self._items.values())
        for i, a in enumerate(items_list):
            for b in items_list[i + 1:]:
                emb_a = self._get_embedding(a, a.content)
                emb_b = self._get_embedding(b, b.content)
                sim = self._embedding_similarity(emb_a, emb_b)
                if sim > 0.90:
                    dups.append({
                        "item_a": a.item_id,
                        "item_b": b.item_id,
                        "similarity": round(sim, 3),
                        "content_a": a.content[:50],
                        "content_b": b.content[:50],
                    })
        dups.sort(key=lambda x: -x["similarity"])
        return dups[:20]

    def _find_gaps(self) -> List[Dict]:
        gaps = []
        for item in self._items.values():
            if item.validation_status == ValidationStatus.UNVERIFIED:
                gaps.append({
                    "item_id": item.item_id,
                    "content": item.content[:80],
                    "reason": "Non verificato — necessita corroborazione",
                    "priority": "alta" if item.importance > 0.3 else "media",
                })
            elif item.validation_status == ValidationStatus.HYPOTHESIS:
                gaps.append({
                    "item_id": item.item_id,
                    "content": item.content[:80],
                    "reason": "Ipotesi — necessita conferma o smentita",
                    "priority": "media",
                })

        item_count = len(self._items)
        concept_count = len(self._concepts)
        if concept_count > 0 and item_count / max(concept_count, 1) < 1.5:
            gaps.append({
                "type": "structural",
                "reason": f"Bassa densità concettuale: {item_count} item per {concept_count} concetti",
                "priority": "bassa",
            })

        return gaps[:20]

    def _propose_connections(self) -> List[Dict]:
        proposals = []
        cids = list(self._concepts.keys())

        for i, cid_a in enumerate(cids):
            for cid_b in cids[i + 1:]:
                ca = self._concepts.get(cid_a)
                cb = self._concepts.get(cid_b)
                if not ca or not cb:
                    continue
                emb_a = self._get_embedding(ca, ca.label)
                emb_b = self._get_embedding(cb, cb.label)
                sim = self._embedding_similarity(emb_a, emb_b)
                if 0.4 < sim < 0.75 and sim > 0.45:
                    proposals.append({
                        "from": ca.label,
                        "from_id": ca.concept_id,
                        "to": cb.label,
                        "to_id": cb.concept_id,
                        "similarity": round(sim, 3),
                        "suggested_relation": "associated_with",
                        "confidence": sim * 0.8,
                    })

        proposals.sort(key=lambda x: -x["similarity"])
        return proposals[:30]

    def _propose_structural_improvements(self) -> List[Dict]:
        improvements = []
        if len(self._items) > 50 and self.metrics.forgetting_rate < 0.05:
            improvements.append({
                "type": "forgetting",
                "suggestion": "Basso tasso di oblio — aumentare soglia dimenticanza",
                "impact": 0.3,
            })
        if self.metrics.avg_importance < 0.2 and len(self._items) > 10:
            improvements.append({
                "type": "consolidation",
                "suggestion": "Importanza media bassa — rivedere criteri di consolidamento",
                "impact": 0.5,
            })
        validated_ratio = self.metrics.total_validated / max(self.metrics.total_items_acquired, 1)
        if validated_ratio < 0.3 and self.metrics.total_items_acquired > 10:
            improvements.append({
                "type": "validation",
                "suggestion": "Basso rapporto validazione — aumentare controlli di coerenza",
                "impact": 0.6,
            })
        return improvements[:10]

    # ══════════════════════════════════════════════
    #  FASE 10 — Dimenticanza Attiva
    #  Decadimento, archiviazione, deprecazione, eliminazione controllata
    #  Valutare: utilizzo, rilevanza, validità
    # ══════════════════════════════════════════════

    def active_forgetting(self, threshold: float = 0.15, aggressive: bool = False) -> Dict[str, int]:
        now = time.time()
        forgotten = 0
        archived = 0
        deprecated = 0
        to_remove: List[str] = []
        to_archive: List[str] = []
        to_deprecate: List[str] = []

        for item_id, item in self._items.items():
            elapsed = now - item.last_access if item.last_access else now - item.created_at
            hours_since_access = elapsed / 3600

            decay = np.exp(-0.02 * hours_since_access)
            usage = min(1.0, item.access_count / 30.0)
            relevance = item.importance * 0.4 + item.confidence * 0.3 + usage * 0.3
            decay_score = decay * relevance
            item.decay_score = decay_score

            if decay_score < threshold and item.phase != KnowledgePhase.CONSOLIDATED:
                to_remove.append(item_id)
                forgotten += 1
            elif decay_score < threshold * 1.5 and item.phase == KnowledgePhase.CONSOLIDATED:
                to_archive.append(item_id)
                archived += 1
            elif item.validation_status == ValidationStatus.DEPRECATED:
                to_deprecate.append(item_id)
                deprecated += 1

        for item_id in to_remove:
            item = self._items.pop(item_id, None)
            if item:
                self._memory.historical.record(
                    event_type="kacf_forgotten",
                    description=f"Dimenticato item {item_id[:8]}: {item.content[:60]}",
                    module="kacf",
                    impact=item.decay_score,
                )

        for item_id in to_archive:
            item = self._items.get(item_id)
            if item:
                item.metadata["archived"] = True
                item.metadata["archive_time"] = now
                self._memory.historical.record(
                    event_type="kacf_archived",
                    description=f"Archiviato item {item_id[:8]}: {item.content[:60]}",
                    module="kacf",
                    impact=0.2,
                )

        for item_id in to_deprecate:
            item = self._items.get(item_id)
            if item:
                item.phase = KnowledgePhase.FORGOTTEN
                item.metadata["deprecated"] = True

        if aggressive:
            for item_id in list(self._items.keys()):
                item = self._items.get(item_id)
                if item and item.decay_score < threshold * 0.5:
                    self._items.pop(item_id, None)
                    forgotten += 1

        self.metrics.total_forgotten += forgotten
        self.metrics.forgetting_rate = forgotten / max(len(self._items) + forgotten, 1)
        self._update_quality_metrics()

        log.info("KACF Fase10: Dimenticati %d, archiviati %d, deprecati %d (soglia=%.2f)",
                 forgotten, archived, deprecated, threshold)
        return {"forgotten": forgotten, "archived": archived, "deprecated": deprecated}

    # ══════════════════════════════════════════════
    #  FASE 11 — Apprendimento dall'Esperienza
    #  Successi, errori, feedback, simulazioni, verifiche
    #  Knowledge(t+1) = Knowledge(t) + Learning + Reflection + Validation
    # ══════════════════════════════════════════════

    def learn_from_experience(self) -> Dict[str, Any]:
        results = {
            "successes": 0,
            "errors": 0,
            "feedback_incorporated": 0,
            "simulations_learned": 0,
            "verifications": 0,
            "knowledge_delta": 0.0,
        }

        for item in list(self._items.values()):
            if item.phase != KnowledgePhase.EXPERIENCED:
                continue
            if item.validation_status == ValidationStatus.KNOWN:
                old_conf = item.confidence
                item.confidence = min(1.0, item.confidence * 1.05)
                item.importance = self._compute_item_importance(item)
                results["successes"] += 1
                results["knowledge_delta"] += item.confidence - old_conf
            elif item.validation_status in (ValidationStatus.UNVERIFIED, ValidationStatus.HYPOTHESIS):
                old_conf = item.confidence
                item.confidence = max(0.1, item.confidence * 0.95)
                item.importance = self._compute_item_importance(item)
                results["errors"] += 1
                results["knowledge_delta"] += item.confidence - old_conf

        for record in self._experiences:
            if record.feedback is not None:
                for item in self._items.values():
                    if record.question[:30] in item.content:
                        adjustment = (record.feedback - 0.5) * 0.1
                        item.confidence = max(0.05, min(0.99, item.confidence + adjustment))
                        item.importance = self._compute_item_importance(item)
                        results["feedback_incorporated"] += 1
                        break

        for item in self._items.values():
            if item.source and item.source.source_type == SourceType.SIMULATION:
                if item.confidence > 0.4:
                    item.confidence = min(1.0, item.confidence * 1.03)
                    results["simulations_learned"] += 1

        for item in self._items.values():
            if item.validation_status == ValidationStatus.KNOWN and item.importance > 0.5:
                item.frequency += 1
                results["verifications"] += 1

        self.metrics.total_learned += (
            results["successes"] + results["errors"] + results["feedback_incorporated"]
        )
        self.metrics.learning_rate = results["successes"] / max(
            results["successes"] + results["errors"], 1
        )
        self._update_quality_metrics()

        log.info("KACF Fase11: Apprendimento — %d successi, %d errori, %d feedback, %.3f delta",
                 results["successes"], results["errors"],
                 results["feedback_incorporated"], results["knowledge_delta"])
        return results

    def _compute_item_importance(self, item: KACFKnowledgeItem) -> float:
        frequency = max(item.frequency, 1)
        confidence = item.confidence
        utility = self._compute_utility(item)
        return frequency * confidence * utility

    # ══════════════════════════════════════════════
    #  FASE 12 — Costruzione di Capacità
    #  Nuovi strumenti, plugin, procedure, capacità cognitive
    #  Giustificate da evidenze e necessità osservate
    # ══════════════════════════════════════════════

    def propose_capabilities(self) -> List[Dict[str, Any]]:
        proposals: List[KACFCapabilityProposal] = []
        concept_count = len(self._concepts)
        item_count = len(self._items)
        experience_count = self.metrics.total_experiences
        forgetting_rate = self.metrics.forgetting_rate
        learning_rate = self.metrics.learning_rate

        if concept_count > 20 and not any(p.name == "kacf_export_plugin" for p in self._capability_proposals):
            proposals.append(KACFCapabilityProposal(
                proposal_id=str(uuid.uuid4())[:8],
                capability_type="plugin",
                name="kacf_export_plugin",
                description="Plugin per esportare la conoscenza KACF in formato strutturato (JSON, CSV, GraphML)",
                justification=f"Oltre {concept_count} concetti formati — necessaria esportazione e interoperabilità",
                priority=min(0.8, concept_count * 0.03),
                evidence=[f"{concept_count} concetti", f"{self.metrics.total_relations_created} relazioni"],
            ))

        if forgetting_rate > 0.3 and not any(p.name == "kacf_review_procedure" for p in self._capability_proposals):
            proposals.append(KACFCapabilityProposal(
                proposal_id=str(uuid.uuid4())[:8],
                capability_type="procedure",
                name="kacf_review_procedure",
                description="Procedura di revisione periodica per recupero conoscenza a rischio oblio",
                justification=f"Forgetting rate elevato ({forgetting_rate:.2f}) — necessaria revisione",
                priority=min(0.7, forgetting_rate * 1.5),
                evidence=[f"forgetting_rate={forgetting_rate:.2f}"],
            ))

        if experience_count > 10 and item_count > 5:
            proposals.append(KACFCapabilityProposal(
                proposal_id=str(uuid.uuid4())[:8],
                capability_type="capability",
                name="kacf_pattern_mining",
                description="Capacità di mining automatico di pattern ricorrenti da esperienze accumulate",
                justification=f"{experience_count} esperienze registrate — possibile estrazione pattern significativi",
                priority=min(0.6, experience_count * 0.05),
                evidence=[f"{experience_count} esperienze"],
            ))

        if learning_rate < 0.3 and item_count > 10:
            proposals.append(KACFCapabilityProposal(
                proposal_id=str(uuid.uuid4())[:8],
                capability_type="cognitive",
                name="kacf_curiosity_amplifier",
                description="Amplificatore di curiosità per aumentare l'esplorazione di conoscenza non verificata",
                justification=f"Learning rate basso ({learning_rate:.2f}) — necessaria maggiore esplorazione",
                priority=min(0.5, (1.0 - learning_rate) * 0.7),
                evidence=[f"learning_rate={learning_rate:.2f}"],
            ))

        if self.metrics.total_validated > 0 and self.metrics.total_validated < item_count * 0.3:
            proposals.append(KACFCapabilityProposal(
                proposal_id=str(uuid.uuid4())[:8],
                capability_type="plugin",
                name="kacf_cross_validator",
                description="Plugin di validazione incrociata multi-fonte per aumentare la copertura di validazione",
                justification=f"Solo {self.metrics.total_validated}/{item_count} item validati",
                priority=0.5,
                evidence=[f"{self.metrics.total_validated} validati su {item_count} totali"],
            ))

        new_count = 0
        for p in proposals:
            if p.name not in [ep.name for ep in self._capability_proposals]:
                self._capability_proposals.append(p)
                new_count += 1

        self.metrics.total_capabilities_proposed += new_count
        self.quality.emergent_capabilities = len([p for p in self._capability_proposals if p.implemented])
        log.info("KACF Fase12: Proposte %d nuove capacità (totale=%d)",
                 new_count, len(self._capability_proposals))
        return [p.to_dict() for p in proposals]

    def implement_capability(self, proposal_id: str) -> bool:
        for p in self._capability_proposals:
            if p.proposal_id == proposal_id and not p.implemented:
                p.implemented = True
                self._memory.historical.record(
                    event_type="kacf_capability_implemented",
                    description=f"Implementata capacità: {p.name}",
                    module="kacf",
                    impact=p.priority,
                )
                log.info("KACF Capacità implementata: %s (%s)", p.name, p.capability_type)
                return True
        return False

    def get_capability_proposals(self, implemented_only: bool = False) -> List[Dict]:
        props = self._capability_proposals
        if implemented_only:
            props = [p for p in props if p.implemented]
        return [p.to_dict() for p in props]

    # ══════════════════════════════════════════════
    #  Pipeline completa
    # ══════════════════════════════════════════════

    def run_full_pipeline(
        self,
        content: str,
        source_type: SourceType | str = SourceType.DOCUMENT,
        source_location: str = "",
    ) -> Optional[KACFKnowledgeItem]:
        if isinstance(source_type, str):
            try:
                source_type = SourceType(source_type)
            except ValueError:
                source_type = SourceType.DOCUMENT
        item = self.acquire(content, source_type, source_location)
        if not item:
            return None
        self.analyze_semantic(item.item_id)
        self.construct_concepts(item.item_id)
        self.build_ontology(item.item_id)
        self.validate(item.item_id)
        self.consolidate(item.item_id)
        self.cognitive_integration(item.item_id)
        return item

    def run_periodic_cycle(self, aggressive_forgetting: bool = False) -> Dict[str, Any]:
        results = {
            "forgetting": {"forgotten": 0, "archived": 0, "deprecated": 0},
            "reflection": {},
            "learning": {},
            "capabilities": [],
            "quality_metrics": {},
            "source_continuum": {},
        }

        results["forgetting"] = self.active_forgetting(aggressive=aggressive_forgetting)
        results["reflection"] = self.reflect().to_dict()
        results["learning"] = self.learn_from_experience()
        results["capabilities"] = self.propose_capabilities()
        results["quality_metrics"] = self.get_quality_metrics()
        results["source_continuum"] = _periodic_source_reprocessing()

        self.metrics.pipeline_cycles += 1
        self.metrics.last_cycle_time = time.time()
        self._update_aggregate_metrics()

        return results

    def _update_aggregate_metrics(self) -> None:
        items = list(self._items.values())
        if items:
            self.metrics.avg_confidence = float(np.mean([i.confidence for i in items]))
            self.metrics.avg_importance = float(np.mean([i.importance for i in items]))
        if self._concepts:
            self.metrics.ontological_density = len(self._concepts) / max(len(self._items), 1)
        consolidated = sum(1 for i in self._items.values() if i.phase == KnowledgePhase.CONSOLIDATED)
        self.metrics.knowledge_coverage = consolidated / max(len(self._items), 1)

    def _update_quality_metrics(self) -> None:
        items = list(self._items.values())
        if not items:
            return
        self.quality.knowledge_coverage = float(self.metrics.knowledge_coverage)
        self.quality.source_quality = float(np.mean([
            i.source.quality_score for i in items if i.source
        ])) if items else 0.0
        self.quality.ontological_density = float(self.metrics.ontological_density)
        self.quality.accuracy = float(np.mean([i.confidence for i in items]))
        self.quality.coherence = 1.0 - (sum(
            1 for i in items if i.validation_status == ValidationStatus.CONTRADICTED
        ) / max(len(items), 1))
        self.quality.learning_rate = self.metrics.learning_rate
        self.quality.forgetting_rate = self.metrics.forgetting_rate
        self.quality.total_concepts = len(self._concepts)
        self.quality.total_relations = len(self._concept_relations) + self.metrics.total_relations_created
        self.quality.total_items = len(items)
        validated = sum(1 for i in items if i.validation_status in (
            ValidationStatus.KNOWN, ValidationStatus.HYPOTHESIS))
        self.quality.validated_ratio = validated / max(len(items), 1)
        consolidated = sum(1 for i in items if i.phase == KnowledgePhase.CONSOLIDATED)
        self.quality.consolidated_ratio = consolidated / max(len(items), 1)
        self.quality.last_updated = time.time()

    # ══════════════════════════════════════════════
    #  Accesso allo stato
    # ══════════════════════════════════════════════

    def get_item(self, item_id: str) -> Optional[KACFKnowledgeItem]:
        item = self._items.get(item_id)
        if item:
            item.access_count += 1
            item.last_access = time.time()
            item.frequency += 1
            item.importance = self._compute_item_importance(item)
        return item

    def get_items(self, phase: Optional[KnowledgePhase] = None,
                  status: Optional[ValidationStatus] = None,
                  limit: int = 50) -> List[Dict]:
        results = list(self._items.values())
        if phase:
            results = [i for i in results if i.phase == phase]
        if status:
            results = [i for i in results if i.validation_status == status]
        results.sort(key=lambda x: x.importance, reverse=True)
        return [r.to_dict() for r in results[:limit]]

    def get_concepts(self, limit: int = 50) -> List[Dict]:
        sorted_c = sorted(self._concepts.values(), key=lambda c: c.importance, reverse=True)
        return [c.to_dict() for c in sorted_c[:limit]]

    def get_metrics(self) -> Dict:
        return self.metrics.to_dict()

    def get_quality_metrics(self) -> Dict:
        self._update_quality_metrics()
        return self.quality.to_dict()

    def get_state(self) -> Dict:
        return {
            "metrics": self.metrics.to_dict(),
            "quality": self.quality.to_dict(),
            "items_total": len(self._items),
            "concepts_total": len(self._concepts),
            "experiences_total": len(self._experiences),
            "reflections_total": len(self._reflection_reports),
            "capability_proposals": [p.to_dict() for p in self._capability_proposals[-10:]],
            "patterns_cached": len(self._pattern_cache),
            "clusters_cached": len(self._cluster_cache),
        }

    def reset_metrics(self) -> None:
        self.metrics = KACFPipelineMetrics()
        self.quality = KACFQualityMetrics()
