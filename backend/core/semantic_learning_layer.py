from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from core.concept_validation_layer import ConceptValidationLayer
from core.kg_authority_router import KGWriteRouter
from core.knowledge_consolidation import KnowledgeConsolidationSystem
from core.knowledge_facts import make_provenance

from core.error_handling import log_silent_error
log = logging.getLogger("aeon.semantic_learning")


@dataclass
class ExtractedConcept:
    label: str
    category: str = "concept"
    definition: str = ""
    properties: List[str] = field(default_factory=list)
    confidence: float = 0.6
    source: str = ""


@dataclass
class ExtractedRelation:
    source: str
    relation_type: str
    target: str
    confidence: float = 0.6


@dataclass
class SemanticExtraction:
    concepts: List[ExtractedConcept] = field(default_factory=list)
    relations: List[ExtractedRelation] = field(default_factory=list)
    entities: List[str] = field(default_factory=list)
    categories: List[str] = field(default_factory=list)
    properties: List[str] = field(default_factory=list)
    examples: List[str] = field(default_factory=list)
    code_snippets: List[str] = field(default_factory=list)
    definitions: List[str] = field(default_factory=list)
    procedures: List[Dict[str, Any]] = field(default_factory=list)
    reasonings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "concepts": [c.__dict__ for c in self.concepts],
            "relations": [r.__dict__ for r in self.relations],
            "entities": list(self.entities),
            "categories": list(self.categories),
            "properties": list(self.properties),
            "examples": list(self.examples),
            "code_snippets": list(self.code_snippets),
            "definitions": list(self.definitions),
            "procedures": list(self.procedures),
            "reasonings": list(self.reasonings),
        }


_TYPE_KEYWORDS = {
    "linguaggio": "language", "language": "language",
    "libreria": "library", "library": "library",
    "framework": "framework",
    "classe": "class", "class": "class",
    "funzione": "function", "function": "function",
    "modulo": "module", "module": "module",
    "protocollo": "protocol", "protocol": "protocol",
    "algoritmo": "algorithm", "algorithm": "algorithm",
    "strumento": "tool", "tool": "tool",
    "tecnologia": "technology", "technology": "technology",
    "standard": "standard",
    "paradigma": "paradigm", "paradigm": "paradigm",
    "tipo di dato": "data_structure", "data structure": "data_structure",
    "struttura dati": "data_structure",
    "tipo": "type", "type": "type",
    "oggetto": "object", "object": "object",
    "pacchetto": "package", "package": "package",
    "sistema": "system", "system": "system",
}

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")

_CODE_FENCE = re.compile(r"```[a-zA-Z]*\s*\n(.*?)```", re.S)
_CODE_LINE = re.compile(
    r"^\s*(?:def|class|import|from|function|const|let|var|print|return|if|for|while|async)\s",
    re.M,
)

_RELATION_PATTERNS = [
    # subject is_a (un/una) kind
    (r"^([A-ZÀ-Ý][\w.\-+']*(?:\s+[A-ZÀ-Ý][\w.\-+']*)?)\s+(?:è|sono|e')\s+(?:un|una|uno|il|la|lo|the|a|an)\s+(.+)$",
     "is_a"),
    # subject supports object
    (r"^([A-ZÀ-Ý][\w.\-+']*(?:\s+[A-ZÀ-Ý][\w.\-+']*)?)\s+(?:supporta|supportano|support|supports)\s+(?:la\s+|il\s+|lo\s+|un\s+|una\s+|uno\s+|le\s+|i\s+|the\s+|a\s+|an\s+)?(.+)$",
     "supports"),
    # subject has objects
    (r"^([A-ZÀ-Ý][\w.\-+']*(?:\s+[A-ZÀ-Ý][\w.\-+']*)?)\s+(?:ha|hanno|has|have)\s+(.+)$",
     "has"),
    # subject contains objects
    (r"^([A-ZÀ-Ý][\w.\-+']*(?:\s+[A-ZÀ-Ý][\w.\-+']*)?)\s+(?:contiene|contengono|contien|contains|include|includes|includono)\s+(.+)$",
     "contains"),
    # subject improves/enables ...
    (r"^([A-ZÀ-Ý][\w.\-+']*(?:\s+[A-ZÀ-Ý][\w.\-+']*)?)\s+(?:migliora|migliorano|migliorare|improves?|aumenta|riduce|riducono)\s+(.+)$",
     "improves"),
    (r"^([A-ZÀ-Ý][\w.\-+']*(?:\s+[A-ZÀ-Ý][\w.\-+']*)?)\s+(?:permette|permettono|consente|consentono|enables?|allows?|permit)\s+(?:di\s+)?(?:la\s+|il\s+|lo\s+)?(.+)$",
     "enables"),
]

_EXAMPLE_MARKERS = ["esempio", "ad esempio", "per esempio", "es.", "es:", "example", "e.g.", "for example"]
_CAUSAL_MARKERS = ["perché", "perche", "poiché", "poiche", "quindi", "dunque", "pertanto", "per questo", "di conseguenza", "because", "therefore", "thus", "hence"]
_PROCEDURE_MARKERS = ["per ", "come fare", "procedura", "passaggi", "steps", "how to", "istruzioni", "per realizzare", "per creare", "per installare", "per usare"]

_STOP_PHRASE = re.compile(
    r"\b(il|lo|la|i|gli|le|un|una|uno|the|a|an|di|da|in|con|su|per|tra|fra|e|ed|o|od|ma|se|che|dei|delle|degli|della|del|dello|of|and|or|with|from|to|in|on|at|by|for)\b",
    re.I,
)

# Italian function words that masquerade as proper nouns when capitalised but
# must never become standalone KG concepts.  Kept minimal: only words that
# actually appeared in the bypass-noise corpus (Alfabit 37 bare nodes).
_FUNCTION_LABELS_IT = frozenset({
    "altre", "altri", "altra", "altro",
    "numerose", "numerosi", "numerosa", "numeroso",
    "incuriosire",
})


def _is_function_label(label: str) -> bool:
    """True for Italian function words that must not become KG concepts."""
    return label.lower().strip() in _FUNCTION_LABELS_IT


class SemanticLearningLayer:
    """Transforms raw text into structured knowledge (spec section 1).

    Pipeline: text → sentences → entities/concepts/categories/properties/
    relations/examples/code/definitions/procedures/reasonings → Knowledge
    Graph nodes and edges. Every candidate concept passes the semantic
    validation filter before entering the graph.
    """

    def __init__(
        self,
        knowledge_graph: Any = None,
        ontology: Any = None,
        validator: Optional[ConceptValidationLayer] = None,
        consolidation: Optional[KnowledgeConsolidationSystem] = None,
        embed_fn: Optional[Callable[[str], np.ndarray]] = None,
        reasoning_memory: Any = None,
        kg_router: Any = None,
    ):
        self._kg = knowledge_graph
        self._ontology = ontology
        self.validator = validator or ConceptValidationLayer()
        self.consolidation = consolidation or KnowledgeConsolidationSystem()
        self.embed_fn = embed_fn
        self._reasoning_memory = reasoning_memory
        # Knowledge Acquisition Engine: when wired, every KG write of this
        # layer (document extraction) is routed through the single write
        # gateway (cognitive invariant).
        self._acquisition: Any = None
        # FASE 5.14: KG authority router for the unwired write path. When the
        # flag is OFF it reproduces the legacy direct-write behaviour
        # byte-for-byte; when ON every write requires the verified chain.
        self._kg_router = kg_router if kg_router is not None else KGWriteRouter()

    def set_acquisition(self, acquisition: Any) -> None:
        self._acquisition = acquisition

    def set_kg_authority_evidence(self, **evidence: Any) -> None:
        """FASE 5.14: inject the verified-chain evidence for KG writes."""
        self._kg_router.set_evidence(**evidence)

    def clear_kg_authority_evidence(self) -> None:
        self._kg_router.clear_evidence()

    # ── KAE-routed writes (fallback to direct ingestion when unwired) ──

    def _w_node(self, label: str, *, node_type: str = "concept",
                confidence: float = 0.5, source: str = "semantic_learning",
                description: str = "", context: Optional[str] = None) -> Optional[str]:
        if self._acquisition is not None and self._kg is not None:
            return self._acquisition.ingest_node(
                label, node_type=node_type, description=description,
                confidence=confidence, source=source, context=context,
            )
        if self._kg is None:
            return None
        from core.knowledge_acquisition_engine import authorized_write

        with authorized_write():
            return self._kg_router.write_node(
                kg=self._kg, label=label, embed_fn=self._embed, context=context,
                node_type=node_type, confidence=confidence, source=source,
                description=description,
            )["node_id"]

    def _w_edge(self, source_label: str, target_label: str, predicate: str, *,
                confidence: float = 0.5, source: str = "semantic_learning",
                evidence: Optional[List[str]] = None,
                provenance: Any = None,
                context: Optional[str] = None) -> Optional[str]:
        if self._acquisition is not None and self._kg is not None:
            return self._acquisition.ingest_edge(
                source_label, predicate, target_label,
                confidence=confidence, source=source, evidence=evidence,
                context=context, provenance=provenance,
            )
        if self._kg is None:
            return None
        from core.knowledge_acquisition_engine import authorized_write

        with authorized_write():
            return self._kg_router.write_edge(
                kg=self._kg, source_label=source_label, target_label=target_label,
                predicate=predicate, embed_fn=self._embed, context=context,
                confidence=confidence, source=source, evidence=evidence,
                provenance=provenance,
            )["edge_id"]

    def _w_fact(self, node_id: str, content: str, *, confidence: float = 0.5,
                sources: Optional[List[Any]] = None) -> bool:
        if self._acquisition is not None and self._kg is not None:
            return self._acquisition.ingest_fact(
                node_id, content, confidence=confidence, sources=sources,
            )
        if self._kg is None:
            return False
        from core.graph_ingestion import safe_add_fact
        from core.knowledge_acquisition_engine import authorized_write

        with authorized_write():
            return safe_add_fact(
                self._kg, node_id, content,
                confidence=confidence, sources=sources,
            )

    def _w_register_source(self, node_id: str, source: str) -> None:
        if self._acquisition is not None and self._kg is not None:
            self._acquisition.register_source(node_id, source)
        elif self._kg is not None:
            from core.knowledge_acquisition_engine import authorized_write

            with authorized_write():
                self._kg.register_source(node_id, source)

    def _w_add_example(self, node_id: str, example: str) -> None:
        if self._acquisition is not None and self._kg is not None:
            self._acquisition.add_example(node_id, example)
        elif self._kg is not None:
            from core.knowledge_acquisition_engine import authorized_write

            with authorized_write():
                self._kg.add_example(node_id, example)

    def _w_consolidate(self, node: Any, reasoning_count: int = 0) -> None:
        if self._acquisition is not None and self._kg is not None:
            self._acquisition.consolidate_node(node, reasoning_count=reasoning_count)
        else:
            self.consolidation.update_node(node, self._kg, reasoning_count=reasoning_count)

    # ── Candidate routing (PARTE 3) ──

    def submit_candidates(self, text: str, source: str = "") -> Dict[str, Any]:
        """Extract and submit as CandidateKnowledge through the KAE.

        Same contract as ``process_file_into_knowledge`` /
        ``submit_extracted_knowledge`` (web_files.py:211): concepts and
        relations become pending candidates validated by the KAE pipeline
        instead of being written directly to the Knowledge Graph.
        Grammar/entity filter applied: Italian function words (altre,
        numerose, incuriosire…) are excluded before submission.
        """
        report: Dict[str, Any] = {
            "source": source,
            "success": False,
            "candidates_submitted": 0,
            "candidates_duplicated": 0,
            "nodes_ingested": 0,
            "candidate_ids": [],
            "extracted_concepts": 0,
            "extracted_relations": 0,
            "extracted_entities": 0,
        }
        acquisition = self._acquisition
        if acquisition is None:
            report["error"] = "no_acquisition"
            return report
        if not text or not text.strip():
            return report

        try:
            from core.knowledge_extraction import (
                extract_knowledge,
                submit_extracted_knowledge,
            )

            # Same contract as process_file_into_knowledge (web_files.py:211):
            # extraction via the canonical extract_knowledge producer, bonus
            # 0.2 aligned with the file_upload channel, submission through
            # submit_extracted_knowledge. Grammar/entity filter applied here:
            # Italian function words never reach the candidate store.
            extraction = extract_knowledge(text, source=f"file:{source}")

            extraction.concepts = [
                c for c in extraction.concepts
                if not _is_function_label(c.label)
            ]
            extraction.entities = [
                e for e in extraction.entities
                if not _is_function_label(getattr(e, "name", None) or "")
            ]
            extraction.relations = [
                r for r in extraction.relations
                if not _is_function_label(r.subject)
                and not _is_function_label(r.object)
            ]

            report["extracted_concepts"] = len(extraction.concepts)
            report["extracted_relations"] = len(extraction.relations)
            report["extracted_entities"] = len(extraction.entities)

            summary = submit_extracted_knowledge(
                acquisition=acquisition,
                result=extraction,
                source=f"file:{source}",
                context=f"Documento caricato: {source}",
                confidence_bonus=0.2,
            )

            report["candidates_submitted"] = summary.get("candidates_submitted", 0)
            report["candidates_duplicated"] = summary.get("candidates_duplicated", 0)
            report["nodes_ingested"] = summary.get("nodes_ingested", 0)
            report["candidate_ids"] = summary.get("candidate_ids", [])

            # Same as process_file_into_knowledge: submitted candidates are
            # routed through the ValidationPipeline, never left pending.
            if report["candidates_submitted"] > 0 and hasattr(acquisition, "validate_candidate"):
                for cid in summary.get("candidate_ids", []):
                    if not cid:
                        continue
                    try:
                        state = acquisition.validate_candidate(cid)
                        log.info(
                            "Semantic channel: candidate %s → %s (doc %s)",
                            cid, state, source,
                        )
                        report.setdefault("candidates_validated", 0)
                        if state == "validated":
                            report["candidates_validated"] += 1
                    except Exception:
                        log.debug("validate_candidate(%s) failed for '%s'", cid, source,
                                  exc_info=True)
            report.setdefault("candidates_validated", 0)

            report["success"] = True

        except Exception as exc:
            log.exception("Semantic candidate submission failed for %s", source)
            report["error"] = str(exc)[:300]

        return report

    # ── Public API ──

    def extract(self, text: str, source: str = "") -> SemanticExtraction:
        """Extract structured knowledge from raw text (no side effects)."""
        extraction = SemanticExtraction()
        if not text or not text.strip():
            return extraction

        code = self._extract_code(text)
        extraction.code_snippets = code
        text = _CODE_FENCE.sub(" ", text)

        sentences = [s.strip() for s in _SENTENCE_SPLIT.split(text) if s.strip()]

        for sent in sentences:
            if not sent:
                continue
            self._classify_sentence(sent, extraction)

        # concept candidates from remaining capitalized terms
        candidates = self._concept_candidates(text)
        known_labels = {c.label.lower() for c in extraction.concepts}
        for cand in candidates:
            if cand.lower() in known_labels:
                continue
            valid = self.validator.validate(cand, text)
            if valid["accepted"]:
                extraction.concepts.append(ExtractedConcept(
                    label=cand, category="concept",
                    confidence=min(0.8, 0.5 + valid["score"] * 0.4),
                    source=source,
                ))
                known_labels.add(cand.lower())

        extraction.entities = [c.label for c in extraction.concepts]
        extraction.definitions = [
            f"{c.label}: {c.definition}" for c in extraction.concepts
            if c.definition
        ]
        return extraction

    def learn(self, text: str, source: str = "",
              node_type: str = "concept") -> Dict[str, Any]:
        """Extract, validate and persist into the Knowledge Graph."""
        extraction = self.extract(text, source)
        report = {
            "source": source,
            "created": [],
            "updated": [],
            "rejected": [],
            "relations": [],
            "examples": len(extraction.examples),
            "code_snippets": len(extraction.code_snippets),
            "procedures": len(extraction.procedures),
            "reasonings": len(extraction.reasonings),
        }

        if self._kg is None:
            return report

        self._store_reasonings(extraction, source)

        nodes: Dict[str, str] = {}
        for concept in extraction.concepts:
            nid = self._w_node(
                concept.label,
                context=text,
                node_type=concept.category if concept.category != "concept" else node_type,
                confidence=concept.confidence, source=source or "semantic_learning",
                description=concept.definition or f"Concetto: {concept.label}",
            )
            if nid is None:
                report["rejected"].append(concept.label)
                continue
            nodes[concept.label.lower()] = nid
            if source:
                self._w_register_source(nid, source)
            if concept.definition:
                self._w_fact(
                    nid, concept.definition, confidence=concept.confidence,
                    sources=[make_provenance(
                        source=source or "semantic_learning",
                        excerpt=text[:300],
                    )],
                )
        report["created"] = list(dict.fromkeys(
            c.label for c in extraction.concepts if c.label.lower() in nodes))
        report["rejected"] = list(dict.fromkeys(
            c.label for c in extraction.concepts if c.label.lower() not in nodes))

        for rel in extraction.relations:
            targets = self._resolve_targets(rel.target, text, source, nodes)
            for t_label, _t_id in targets:
                eid = self._w_edge(
                    rel.source, t_label, rel.relation_type,
                    context=text,
                    confidence=rel.confidence,
                    source=source or "semantic_learning",
                    evidence=[source] if source else None,
                    provenance=make_provenance(
                        source=source or "semantic_learning",
                        excerpt=text[:300],
                    ),
                )
                if eid is not None:
                    report["relations"].append({
                        "source": rel.source, "relation_type": rel.relation_type,
                        "target": t_label,
                    })

        for node in self._kg.nodes.values():
            if node.sources or node.examples:
                reasoning_count = 0
                if self._reasoning_memory is not None:
                    try:
                        reasoning_count = self._reasoning_memory.count_for(node.label)
                    except Exception:
                        reasoning_count = 0
                self._w_consolidate(node, reasoning_count=reasoning_count)

        try:
            from core.persistence import mark_dirty
            mark_dirty("knowledge_graph")
        except Exception as exc:
            log_silent_error("semantic_learning_layer", "internal", exc=exc)

        return report

    def import_profile(self, domain: str, profile: Any) -> Dict[str, Any]:
        """Promote an existing knowledge profile into graph nodes.

        No invention: only real, already-known data is structured.
        """
        report: Dict[str, Any] = {"domain": domain, "created": [], "relations": []}
        if self._kg is None or profile is None:
            return report
        try:
            node = self._kg.find_node(domain)
            if node is None:
                nid = self._w_node(
                    domain,
                    node_type=getattr(profile, "category", "") or "concept",
                    description=(getattr(profile, "definition", "") or "")[:400],
                    confidence=getattr(profile, "confidence", 0.5),
                    source="domain_profile",
                )
                if nid is None:
                    return report
                report["created"].append(domain)
            else:
                nid = node.id
            sources = getattr(profile, "sources", []) or []
            provenance_list = []
            for src in sources:
                s = src if isinstance(src, str) else src.get("source", "")
                if not s:
                    continue
                self._w_register_source(nid, s)
                provenance_list.append(make_provenance(
                    source=s,
                    url=src.get("url", "") if isinstance(src, dict) else "",
                    author=src.get("author", "") if isinstance(src, dict) else "",
                    date=float(src.get("date", 0.0) or 0.0) if isinstance(src, dict) else 0.0,
                    excerpt=src.get("excerpt", "") if isinstance(src, dict) else "",
                ))
            definition = (getattr(profile, "definition", "") or "").strip()
            if definition:
                self._w_fact(
                    nid, definition, confidence=getattr(profile, "confidence", 0.5),
                    sources=provenance_list or [make_provenance(source="domain_profile")],
                )
            for ex in (getattr(profile, "examples", []) or [])[:10]:
                self._w_add_example(nid, ex)
            related = getattr(profile, "related_concepts", []) or []
            for concept in related[:15]:
                eid = self._w_edge(
                    domain, concept, "related",
                    confidence=0.5,
                    source="domain_profile",
                    provenance=make_provenance(
                        source="domain_profile",
                        excerpt=f"Relazione correlata per {domain}",
                    ),
                )
                if eid is not None:
                    report["relations"].append(
                        {"source": domain, "relation_type": "related", "target": concept})
            for rel in (getattr(profile, "relations", []) or []):
                t = rel.get("target") or rel.get("to") or ""
                rt = rel.get("relation_type") or rel.get("type") or "related"
                if not t:
                    continue
                eid = self._w_edge(
                    domain, t, rt,
                    confidence=0.5,
                    source="domain_profile",
                    provenance=make_provenance(
                        source="domain_profile",
                        excerpt=f"{domain} {rt} {t}",
                    ),
                )
                if eid is not None:
                    report["relations"].append(
                        {"source": domain, "relation_type": rt, "target": t})
            self._w_consolidate(self._kg.get_node(nid))
            try:
                from core.persistence import mark_dirty
                mark_dirty("knowledge_graph")
            except Exception as exc:
                log_silent_error("semantic_learning_layer", "internal", exc=exc)
        except Exception:
            log.exception("import_profile failed for %s", domain)
        return report

    # ── Sentence classification ──

    def _classify_sentence(self, sent: str, extraction: SemanticExtraction) -> None:
        low = sent.lower()

        if self._extract_code(sent) and not _CODE_FENCE.search(sent):
            return

        if any(m in low for m in _EXAMPLE_MARKERS) and len(sent) > 25:
            extraction.examples.append(sent[:300])
            return

        if any(m in low for m in _CAUSAL_MARKERS) and len(sent) > 30:
            extraction.reasonings.append(sent[:400])
            return

        for pattern, rel_type in _RELATION_PATTERNS:
            m = re.match(pattern, sent)
            if not m:
                continue
            subject, target = m.group(1).strip(), m.group(2).strip()
            if len(subject) > 40 or len(target) > 80:
                continue
            v_sub = self.validator.validate(subject, sent)
            if not v_sub["accepted"]:
                continue
            category = "concept"
            if rel_type == "is_a":
                category = self._type_from_target(target)
                extraction.categories.append(category)
                definition = sent
            else:
                definition = ""
            extraction.concepts.append(ExtractedConcept(
                label=subject, category=category,
                definition=definition, confidence=0.7,
            ))
            extraction.relations.append(ExtractedRelation(
                source=subject, relation_type=rel_type,
                target=target.rstrip(".,;:!?"),
            ))
            return

        if _PROCEDURE_MARKERS and any(m in low for m in _PROCEDURE_MARKERS) \
                and len(sent) > 30:
            title = sent.split(":")[0][:120]
            extraction.procedures.append({"title": title, "steps": [sent]})
            return

        self._maybe_extract_definition(sent, extraction)

    def _maybe_extract_definition(self, sent: str, extraction: SemanticExtraction) -> None:
        m = re.match(
            r"^([A-ZÀ-Ý][\w.\-+']*(?:\s+[A-ZÀ-Ý][\w.\-+']*)?)\s+"
            r"(?:è|sono|e')\s+(.+)$", sent)
        if m and len(sent) < 300:
            label = m.group(1).strip()
            v = self.validator.validate(label, sent)
            if v["accepted"]:
                extraction.concepts.append(ExtractedConcept(
                    label=label, category="concept", definition=sent, confidence=0.65,
                ))

    # ── Helpers ──

    def _store_reasonings(self, extraction: SemanticExtraction,
                          source: str) -> None:
        """Persist extracted reasonings into the Reasoning Memory.

        Writes are routed through the Knowledge Acquisition Engine when
        wired (single learning gateway invariant).
        """
        if self._reasoning_memory is None and self._acquisition is None:
            return
        if not extraction.reasonings:
            return
        labels = [c.label for c in extraction.concepts]
        for reasoning in extraction.reasonings:
            q = reasoning.lower()
            concept = next((lb for lb in labels if lb.lower() in q), None)
            if concept is None and labels:
                concept = labels[0]
            if not concept:
                continue
            try:
                if self._acquisition is not None:
                    self._acquisition.record_reasoning(
                        concept=concept,
                        content=reasoning,
                        kind="inference",
                        confidence=0.5,
                        source=source or "semantic_learning",
                    )
                else:
                    self._reasoning_memory.record(
                        concept=concept,
                        content=reasoning,
                        kind="inference",
                        confidence=0.5,
                        source=source or "semantic_learning",
                    )
            except Exception:
                log.exception("Failed to store reasoning for %s", concept)

    def _extract_code(self, text: str) -> List[str]:
        out = [c.strip() for c in _CODE_FENCE.findall(text) if c.strip()]
        out += [line.strip() for line in _CODE_LINE.findall(text)]
        return list(dict.fromkeys(out))[:10]

    def _concept_candidates(self, text: str) -> List[str]:
        cands = re.findall(r"\b[A-ZÀ-Ý][a-zà-öø-ÿ]+(?:\s+[A-ZÀ-Ý][a-zà-öø-ÿ]+)?\b", text)
        cleaned = []
        for c in cands:
            c = c.strip()
            if len(c) < 3:
                continue
            if c.lower() in {"Il", "La", "Lo", "Un", "Una", "The", "A", "An", "Si", "Se"}:
                continue
            cleaned.append(c)
        return list(dict.fromkeys(cleaned))[:20]

    def _upsert_node(self, concept: ExtractedConcept, context: str,
                     source: str, default_type: str) -> Optional[str]:
        valid = self.validator.validate(concept.label, context)
        if not valid["accepted"]:
            return None
        existing = self._kg.find_node(concept.label)
        if existing is not None:
            if not existing.description and concept.definition:
                existing.description = concept.definition[:400]
            self._w_register_source(existing.id, source)
            if concept.definition and concept.definition not in existing.examples:
                self._w_add_example(existing.id, concept.definition[:300])
            self._w_consolidate(existing)
            return existing.id
        nid = self._w_node(
            concept.label,
            context=context,
            node_type=concept.category if concept.category != "concept" else default_type,
            description=concept.definition[:400],
            confidence=concept.confidence,
            source=source or "semantic_learning",
        )
        if nid is None:
            return None
        if source:
            self._w_register_source(nid, source)
        self._w_consolidate(self._kg.get_node(nid))
        return nid

    def _resolve_targets(self, target: str, context: str, source: str,
                         nodes: Dict[str, str]) -> List[tuple]:
        """Resolve a possibly compound target into one node per part."""
        target = target.strip().strip(".,;:!?")
        parts = re.split(r"\s+(?:e|ed|and|,\s*|o|or|come|like)\s+", target, flags=re.I)
        out: List[tuple] = []
        for part in parts:
            t = self._clean_target(self._singularize(part))
            if not t:
                continue
            if t.lower() in nodes:
                out.append((t, nodes[t.lower()]))
                continue
            existing = self._kg.find_node(t) if self._kg else None
            if existing is not None:
                out.append((t, existing.id))
                continue
            nid = self._w_node(
                t,
                context=context,
                node_type=self._type_from_target(t),
                confidence=0.55,
                source=source or "semantic_learning",
            )
            if nid is not None:
                out.append((t, nid))
        return out

    @staticmethod
    def _clean_target(target: str) -> str:
        # "X di Y" (e.g. "linguaggio di programmazione interpretato") keeps
        # only the head: "linguaggio di programmazione"
        head = re.match(r"^(.+?\s+di\s+\w+)", target, re.I)
        if head:
            target = head.group(1)
        target = _STOP_PHRASE.sub(" ", target)
        target = re.sub(r"\s+", " ", target).strip().strip(".,;:!?")
        target = re.sub(r"^(la\s+|il\s+|lo\s+|le\s+|i\s+|gli\s+|dei\s+|delle\s+|degli\s+)", "", target)
        return target

    _SINGULAR = {
        "funzioni": "funzione", "classi": "classe", "eccezioni": "eccezione",
        "variabili": "variabile", "librerie": "libreria", "moduli": "modulo",
        "decoratori": "decoratore", "metodi": "metodo", "procedure": "procedura",
        "proprietà": "proprieta", "proprieta": "proprieta", "oggetti": "oggetto",
        "liste": "lista", "dizionari": "dizionario", "tuple": "tupla",
        "insiemi": "insieme", "operazioni": "operazione", "espressioni": "espressione",
        "istruzioni": "istruzione", "collezioni": "collezione", "files": "file",
        "returns": "return", "functions": "function", "classes": "class",
        "exceptions": "exception", "variables": "variable", "objects": "object",
        "libraries": "library", "modules": "module", "decorators": "decorator",
        "methods": "method", "examples": "example", "properties": "property",
    }

    @classmethod
    def _singularize(cls, target: str) -> str:
        low = target.strip().lower()
        if low in cls._SINGULAR:
            return cls._SINGULAR[low]
        if len(target) > 5 and target.endswith("zioni"):
            return target[:-1] + "e"
        return target

    @staticmethod
    def _type_from_target(target: str) -> str:
        low = target.lower()
        for keyword, ntype in _TYPE_KEYWORDS.items():
            if keyword in low:
                return ntype
        return "concept"

    def _embed(self, text: str) -> np.ndarray:
        if self.embed_fn is not None:
            try:
                return np.asarray(self.embed_fn(text), dtype=float)
            except Exception as exc:
                log_silent_error("semantic_learning_layer", "internal", exc=exc)
        return np.zeros(384)