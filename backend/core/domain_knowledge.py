from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.error_handling import log_silent_error

log = logging.getLogger("aeon")

# Internal artifacts that must never surface in domain answers:
# learning_engine stores "New pattern from: ..." strings and internal
# concept ids like concept_12345678.
_INTERNAL_ARTIFACT_MARKERS = (
    "new pattern from:",
    "nuovo pattern da:",
)
_INTERNAL_CONCEPT_ID = re.compile(r"\bconcept_[a-z0-9]{6,}\b")


def _anchored_snippet(text: str, domain_l: str, max_len: int = 160) -> str:
    """Excerpt of ``text`` that shows the match, never an unrelated prefix.

    A whole memory item is a 2000-character document chunk; showing its first
    ``max_len`` characters produced fragments like
    ``document.getElementsByTagName("input")…`` under a "Cosa so di python"
    panel, where the word "python" never appeared. The excerpt is centred on
    the first occurrence of the domain (or of one of its words) and cut at
    word boundaries; "…" declares each cut. Short items are returned whole.
    """
    normalized = " ".join((text or "").split())
    if not normalized or len(normalized) <= max_len:
        return normalized
    low = normalized.lower()
    idx = low.find(domain_l)
    if idx < 0:
        for word in re.findall(r"[a-zà-ÿ]{4,}", domain_l):
            match = re.search(rf"\b{re.escape(word)}\b", low)
            if match:
                idx = match.start()
                break
    if idx < 0:
        idx = 0
    start = max(0, idx - max_len // 2)
    end = min(len(normalized), start + max_len)
    start = max(0, end - max_len)
    if start > 0:
        space = normalized.find(" ", start, idx)
        if space != -1:
            start = space + 1
    if end < len(normalized):
        space = normalized.rfind(" ", idx + 1, end)
        if space != -1:
            end = space
    snippet = normalized[start:end].strip()
    if start > 0:
        snippet = "… " + snippet
    if end < len(normalized):
        snippet = snippet + " …"
    return snippet


# ── Levels of knowledge: MEMORY → KNOWLEDGE → CAPABILITY ──
KNOWLEDGE_LEVEL_MEMORY = "memoria"
KNOWLEDGE_LEVEL_KNOWLEDGE = "conoscenza"
KNOWLEDGE_LEVEL_CAPABILITY = "capacita"

#: Suffix rendered next to a connected concept whose connection is NOT backed
#: by an extracted evidence phrase (RC-8 / FASE F). We declare the connection
#: instead of dropping it: the list stays useful, but a relation resting on
#: generated prose is never implied to be verified.
RELATION_UNBACKED_NOTE = "collegamento senza una frase estratta a supporto"


@dataclass
class KnowledgeProfile:
    """Structured profile of what AEON knows about a domain."""

    name: str
    definition: str = ""
    category: str = ""
    related_concepts: List[str] = field(default_factory=list)
    #: Subset of ``related_concepts`` whose connection is backed by at least one
    #: EXTRACTED evidence phrase (RC-8 / FASE F). The class is read from the
    #: SINGLE census classifier; a label absent here is a connection that rests
    #: on generated/absent/rule-less evidence and must not be implied verified.
    related_extracted: List[str] = field(default_factory=list)
    examples: List[str] = field(default_factory=list)
    sources: List[Dict[str, Any]] = field(default_factory=list)
    confidence: float = 0.0
    evolution: Dict[str, Any] = field(default_factory=dict)
    last_update: float = 0.0
    level: str = KNOWLEDGE_LEVEL_MEMORY
    limits: List[str] = field(default_factory=list)
    consolidation: float = 0.0
    state: str = "emergente"
    counts: Dict[str, int] = field(default_factory=dict)
    relations: List[Dict[str, str]] = field(default_factory=list)
    source_documents: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "definition": self.definition,
            "category": self.category,
            "related_concepts": list(self.related_concepts),
            "related_extracted": list(self.related_extracted),
            "examples": list(self.examples),
            "sources": list(self.sources),
            "confidence": round(float(self.confidence), 4),
            "evolution": self.evolution,
            "last_update": self.last_update,
            "level": self.level,
            "limits": list(self.limits),
            "consolidation": self.consolidation,
            "state": self.state,
            "counts": dict(self.counts),
            "relations": list(self.relations),
            "source_documents": list(self.source_documents),
        }


class DomainKnowledgeService:
    """Searches AEON's real knowledge stores for a given domain.

    Sources queried (only what actually exists, never invented):
        - concept_formation (concept graph)
        - knowledge_graph (enhanced knowledge graph nodes/edges)
        - semantic memory (consolidated + ephemeral KnowledgeItems)
        - procedural memory (procedures = CAPABILITY level)
        - experience memory (recent episodes)

    Produces a KnowledgeProfile with provenance and confidence.
    """

    def __init__(self, concept_formation=None, knowledge_graph=None,
                 memory=None, procedural_memory=None, embed_fn=None):
        self._concepts = concept_formation
        self._kg = knowledge_graph
        self._memory = memory
        self._procedural = procedural_memory
        self._embed_fn = embed_fn or (lambda x: None)

    # ── Public API ──

    def search_domain(self, domain: str) -> KnowledgeProfile:
        """Build a KnowledgeProfile for a domain from real stored knowledge."""
        domain_l = domain.strip().lower()
        profile = KnowledgeProfile(name=domain)

        memories = self._search_memory(domain_l)
        graph_nodes = self._search_knowledge_graph(domain_l)
        concept_items = self._search_concepts(domain_l)
        procedures = self._search_procedures(domain_l)

        profile.sources = []
        for item in memories:
            content = (getattr(item, "content", "") or "").strip()
            if self._is_internal_artifact(content):
                continue
            profile.sources.append({
                "type": "memoria",
                "content": _anchored_snippet(content, domain_l),
                "confidence": float(item.confidence),
                "source": getattr(item, "source", "memory"),
            })
        for node in graph_nodes:
            profile.sources.append({
                "type": "grafo",
                "content": node.label[:160],
                "confidence": float(node.confidence),
                "source": getattr(node, "source", "graph"),
            })
        for concept in concept_items:
            profile.sources.append({
                "type": "concetto",
                "content": (concept.get("linguistic_name") or concept.get("label", ""))[:160],
                "confidence": float(concept.get("confidence", 0.5)),
                "source": "concept_formation",
            })
        for proc in procedures:
            profile.sources.append({
                "type": "procedura",
                "content": proc.get("name", "")[:160],
                "confidence": float(proc.get("confidence", 0.5)),
                "source": "procedural_memory",
            })

        self._fill_profile(profile, domain_l, memories, graph_nodes,
                           concept_items, procedures)
        profile.level = self._determine_level(memories, graph_nodes,
                                              concept_items, procedures)
        self._fill_cognitive_metrics(profile, domain_l, memories, graph_nodes,
                                     concept_items, procedures)
        profile.last_update = time.time()
        return profile

    def build_knowledge_object(self, domain: str, store=None,
                               profile: Optional["KnowledgeProfile"] = None):
        """Build a KnowledgeObject for a domain and store it (spec v6.0 s.2)."""
        from core.knowledge_levels import level_from_domain_level
        from core.knowledge_object import KnowledgeObject

        profile = profile or self.search_domain(domain)
        obj = KnowledgeObject(
            id=f"ko_{int(time.time())}",
            title=domain,
            category=profile.category,
            domain=domain,
            concepts=list(profile.related_concepts),
            vocabulary=[],
            relations=list(profile.relations),
            summary=f"Conoscenza su {domain} derivata da {len(profile.sources)} fonti.",
            explanation=profile.definition,
            examples=list(profile.examples),
            confidence=profile.confidence,
            consolidation=profile.consolidation,
            state=profile.state,
            level=level_from_domain_level(profile.level),
            origin="dominio",
            source_documents=list(profile.source_documents),
        )
        if store is not None:
            return store.add_or_integrate(obj)
        return obj

    def domain_report(self, domain: str, profile: Optional[KnowledgeProfile] = None) -> str:
        """Human-readable report: what AEON knows, where from, limits."""
        profile = profile or self.search_domain(domain)
        lines = [f"# Conoscenza su {profile.name}", ""]

        if not profile.sources:
            lines.append(
                "Non ho conoscenza registrata su questo argomento. "
                "Non invento: posso solo dire ciò che ho davvero memorizzato."
            )
            return "\n".join(lines)

        lines.append(f"## Cosa so di {profile.name}")
        known = [s for s in profile.sources if s.get("confidence", 0) >= 0.4]
        if known:
            for s in known[:10]:
                lines.append(f"- {s['content']} (fonte: {s['source']}, confidenza {s.get('confidence', 0):.2f})")
        else:
            lines.append(f"- Conoscenza limitata su {profile.name}")

        if profile.related_concepts:
            lines.append("")
            lines.append(f"## Concetti collegati a {profile.name}")
            backed = set(profile.related_extracted)
            for rel in profile.related_concepts[:10]:
                if rel in backed:
                    lines.append(f"- {rel}")
                else:
                    lines.append(f"- {rel} ({RELATION_UNBACKED_NOTE})")

        if profile.definition:
            lines.append("")
            lines.append("## Definizione (derivata dalla conoscenza memorizzata)")
            lines.append(profile.definition)

        if profile.examples:
            lines.append("")
            lines.append("## Esempi concreti")
            for ex in profile.examples[:5]:
                lines.append(f"- {ex}")

        lines.append("")
        lines.append("## Da dove deriva questa conoscenza")
        source_types = {}
        for s in profile.sources:
            st = s.get("type", "altro")
            source_types[st] = source_types.get(st, 0) + 1
        lines.append(f"- Fonti: {sum(source_types.values())} elementi "
                     f"({', '.join(f'{k}: {v}' for k, v in source_types.items())})")
        lines.append(f"- Livello: {profile.level}")
        lines.append(f"- Confidenza complessiva: {profile.confidence * 100:.1f}%")

        if profile.limits:
            lines.append("")
            lines.append("## Cosa non so ancora")
            for lim in profile.limits[:5]:
                lines.append(f"- {lim}")
        else:
            lines.append("")
            lines.append("## Limiti")
            lines.append(f"- La conoscenza su {profile.name} è limitata a ciò che ho "
                         f"realmente memorizzato ({sum(source_types.values())} elementi).")

        return "\n".join(lines)

    def evolution_link(self, domain: str, observatory=None) -> Dict[str, Any]:
        """Evolution Lens integration: how this domain evolved in memory."""
        if observatory is None or not hasattr(observatory, "concept_evolution"):
            return {}
        try:
            evolution = observatory.concept_evolution(domain)
            if not evolution:
                return {}
            return {
                "domain": domain,
                "evolution": evolution,
                "report": (
                    f"Evoluzione di {domain} nella mia memoria: "
                    f"{evolution.get('current_level', 'sconosciuto')}"
                ),
            }
        except Exception as e:
            log.warning(f"evolution_link failed for {domain}: {e}")
            return {}

    # ── Store searches (each returns real data only) ──

    def _search_memory(self, domain_l: str) -> List[Any]:
        results = []
        if self._memory is None:
            return results
        stores = []
        if hasattr(self._memory, "consolidated") and self._memory.consolidated is not None:
            try:
                stores.extend(self._memory.consolidated.get_all())
            except Exception as exc:
                log_silent_error("domain_knowledge", "internal", exc=exc)
        if hasattr(self._memory, "ephemeral") and self._memory.ephemeral is not None:
            try:
                stores.extend(self._memory.ephemeral.get_all())
            except Exception as exc:
                log_silent_error("domain_knowledge", "internal", exc=exc)
        for item in stores:
            content = (getattr(item, "content", "") or "").lower()
            if domain_l in content or self._similar_tokens(domain_l, content):
                results.append(item)
        return results

    def _search_knowledge_graph(self, domain_l: str) -> List[Any]:
        results = []
        if self._kg is None:
            return results
        nodes = None
        if hasattr(self._kg, "nodes"):
            nodes = list(getattr(self._kg, "nodes", {}).values())
        if nodes is None and hasattr(self._kg, "get_nodes"):
            try:
                nodes = self._kg.get_nodes()
            except Exception:
                nodes = []
        for node in nodes or []:
            label = (getattr(node, "label", "") or "")
            desc = (getattr(node, "description", "") or "")
            if domain_l in label.lower() or domain_l in desc.lower() or \
                    self._similar_tokens(domain_l, label.lower()):
                results.append(node)
        return results

    def _search_concepts(self, domain_l: str) -> List[Dict[str, Any]]:
        results = []
        if self._concepts is None:
            return results
        try:
            concepts = self._concepts.concepts
            for c in concepts.values():
                label = (c.linguistic_name or c.label or "").lower()
                props = " ".join(str(v) for v in (c.properties or {}).values()).lower()
                if domain_l in label or domain_l in props or self._similar_tokens(domain_l, label):
                    results.append(c.to_dict())
        except Exception as exc:
            log_silent_error("domain_knowledge", "internal", exc=exc)
        return results

    def _search_procedures(self, domain_l: str) -> List[Dict[str, Any]]:
        results = []
        if self._procedural is None:
            return results
        try:
            procedures = []
            if hasattr(self._procedural, "procedures"):
                procedures = list(self._procedural.procedures.values())
            for p in procedures:
                name = (getattr(p, "name", "") or "").lower()
                desc = (getattr(p, "description", "") or "").lower()
                category = (getattr(p, "category", "") or "").lower()
                tags = " ".join(getattr(p, "tags", []) or []).lower()
                if (domain_l in name or domain_l in desc or
                        domain_l in category or domain_l in tags):
                    results.append({
                        "name": getattr(p, "name", ""),
                        "description": getattr(p, "description", "")[:160],
                        "category": getattr(p, "category", ""),
                        "confidence": getattr(p, "confidence", 0.5),
                    })
        except Exception as exc:
            log_silent_error("domain_knowledge", "internal", exc=exc)
        return results

    # ── Profile assembly ──

    def _fill_profile(self, profile: KnowledgeProfile, domain_l: str,
                      memories: List[Any], graph_nodes: List[Any],
                      concept_items: List[Dict], procedures: List[Dict]) -> None:
        all_sources = profile.sources
        if not all_sources:
            profile.confidence = 0.0
            profile.limits = [f"Nessun dato memorizzato relativo a {profile.name}"]
            return

        profile.confidence = sum(s.get("confidence", 0) for s in all_sources) / len(all_sources)
        profile.confidence = min(1.0, profile.confidence)

        related = set()
        # The evidence class of a graph connection is read from the SINGLE
        # census classifier (RC-8 / FASE F): a neighbour reached only through
        # generated/absent/rule-less evidence is listed, but it is NOT marked
        # as extracted-backed, so the report never implies it is verified.
        try:
            from core import evidence_census as _evidence  # lazy: no import cycle
        except Exception:  # pragma: no cover - census is an internal module
            _evidence = None
        related_extracted = set()
        for node in graph_nodes:
            try:
                for e in self._kg.get_edges(node.id):
                    neighbor_id = e.target_id if e.source_id == node.id else e.source_id
                    neighbor = self._kg.nodes.get(neighbor_id)
                    if neighbor and neighbor.label.lower() not in (domain_l,):
                        related.add(neighbor.label[:60])
                        if (_evidence is not None
                                and _evidence.edge_evidence_class(e)[0]
                                == _evidence.EXTRACTED):
                            related_extracted.add(neighbor.label[:60])
            except Exception as exc:
                log_silent_error("domain_knowledge", "internal", exc=exc)
        for c in concept_items:
            for r in c.get("relations", [])[:5]:
                target = r.get("target") or r.get("label", "")
                if isinstance(target, str) and target.lower() not in (domain_l,):
                    related.add(target[:60])
        profile.related_concepts = sorted(related)[:15]
        profile.related_extracted = sorted(related_extracted)[:15]

        for node in graph_nodes:
            desc = getattr(node, "description", "") or ""
            if len(desc) > len(profile.definition):
                profile.definition = desc[:200]

        examples = []
        for item in memories:
            content = (getattr(item, "content", "") or "").strip()
            if self._is_internal_artifact(content):
                continue
            if len(content) > 3 and domain_l in content.lower():
                examples.append(content[:140])
        for node in graph_nodes:
            label = getattr(node, "label", "") or ""
            if label and label.lower() != domain_l:
                examples.append(label[:140])
        profile.examples = examples[:5]

        category_names = []
        for c in concept_items:
            cat = c.get("category_id") or ""
            if cat:
                category_names.append(str(cat)[:40])
        if not category_names and procedures:
            cats = {p.get("category", "") for p in procedures if p.get("category")}
            category_names = list(cats)
        profile.category = ", ".join(sorted(set(category_names))[:5])

        limits = []
        if not procedures:
            limits.append(f"Non conosco ancora procedure operative su {profile.name}")
        if not graph_nodes:
            limits.append(f"Nessun nodo nel knowledge graph collegato a {profile.name}")
        if not examples:
            limits.append(f"Nessun esempio concreto memorizzato su {profile.name}")
        profile.limits = limits

    @staticmethod
    def _determine_level(memories, graph_nodes, concept_items, procedures) -> str:
        if procedures:
            return KNOWLEDGE_LEVEL_CAPABILITY
        if graph_nodes or concept_items:
            return KNOWLEDGE_LEVEL_KNOWLEDGE
        if memories:
            return KNOWLEDGE_LEVEL_MEMORY
        return KNOWLEDGE_LEVEL_MEMORY

    def _fill_cognitive_metrics(self, profile: KnowledgeProfile, domain_l: str,
                                memories: List[Any], graph_nodes: List[Any],
                                concept_items: List[Dict],
                                procedures: List[Dict]) -> None:
        """Consolidation %, state, per-level counts, relations, documents."""
        from core.knowledge_levels import (
            consolidation_pct,
            consolidation_state,
        )

        counts = {
            "documenti": 0,
            "vocabolario": 0,
            "concetti": len(concept_items) + len(graph_nodes),
            "relazioni": 0,
            "conoscenze": 1 if profile.sources else 0,
            "competenze": len(procedures),
        }

        relations: List[Dict[str, str]] = []
        if self._kg is not None:
            try:
                for node in graph_nodes:
                    for e in self._kg.get_edges(node.id):
                        other_id = e.target_id if e.source_id == node.id else e.source_id
                        other = self._kg.nodes.get(other_id)
                        if other is None:
                            continue
                        rel = {
                            "source": node.label[:60],
                            "relation": getattr(e, "relation_type", "related"),
                            "target": other.label[:60],
                        }
                        if rel not in relations:
                            relations.append(rel)
            except Exception as exc:
                log_silent_error("domain_knowledge", "internal", exc=exc)
        for c in concept_items:
            for r in c.get("relations", [])[:5]:
                target = r.get("target") or r.get("label", "")
                if isinstance(target, str):
                    rel = {"source": domain_l, "relation": r.get("type", "related"),
                           "target": target[:60]}
                    if rel not in relations:
                        relations.append(rel)
        profile.relations = relations[:30]

        source_documents: List[Dict[str, Any]] = []
        seen_docs = set()
        for s in profile.sources:
            src = s.get("source", "memoria")
            content = s.get("content", "")[:80]
            doc_key = f"{src}:{content}"
            if doc_key not in seen_docs:
                seen_docs.add(doc_key)
                source_documents.append({
                    "title": content,
                    "source": src,
                    "acquired_at": time.time(),
                })
        profile.source_documents = source_documents[:30]
        counts["documenti"] = len(source_documents)

        memory_tokens = 0
        for item in memories:
            content = (getattr(item, "content", "") or "").lower()
            memory_tokens += len(re.findall(r"[a-zà-ÿ]{4,}", content))
        counts["vocabolario"] = max(1, memory_tokens)

        counts["relazioni"] = len(relations)
        profile.counts = counts

        verified = profile.confidence >= 0.6 and bool(profile.counts.get("competenze"))
        profile.consolidation = consolidation_pct(
            profile.confidence,
            access_count=len(profile.sources),
            verified=verified,
        )
        profile.state = consolidation_state(
            profile.confidence,
            access_count=len(profile.sources),
            verified=verified,
        )

    @staticmethod
    def _is_internal_artifact(content: str) -> bool:
        """True if content is an internal pattern/artifact, never user knowledge."""
        lowered = content.lower()
        for marker in _INTERNAL_ARTIFACT_MARKERS:
            if marker in lowered:
                return True
        if _INTERNAL_CONCEPT_ID.search(content):
            return True
        return False

    @staticmethod
    def _similar_tokens(domain_l: str, content_l: str) -> bool:
        if not content_l or len(domain_l) < 3:
            return False
        tokens = re.findall(r"[a-zà-ÿ]{4,}", content_l)
        domain_words = re.findall(r"[a-zà-ÿ]{4,}", domain_l)
        if not domain_words:
            return False
        return any(w in tokens for w in domain_words)
