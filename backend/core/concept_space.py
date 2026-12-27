from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from core.error_handling import log_silent_error
from models.language_models import ConceptNode


def _mark_dirty(module_key: str) -> None:
    try:
        from core.persistence import mark_dirty
        mark_dirty(module_key)
    except Exception as exc:  # pragma: no cover - defensive
        log_silent_error("concept_space", "internal", exc=exc)


@dataclass
class ConceptSpaceState:
    total_concepts: int = 0
    total_relations: int = 0
    avg_abstraction: float = 0.0
    avg_confidence: float = 0.0
    internal_symbols_count: int = 0
    last_evolution: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "total_concepts": self.total_concepts,
            "total_relations": self.total_relations,
            "avg_abstraction": round(self.avg_abstraction, 3),
            "avg_confidence": round(self.avg_confidence, 3),
            "internal_symbols": self.internal_symbols_count,
        }


class ConceptSpace:
    """
    Spazio concettuale interno K = (C, R)
    C = concetti con posizione vettoriale, R = relazioni tra concetti
    """

    def __init__(self, embed_fn: Callable = lambda x: np.zeros(64)):
        self.embed_fn = embed_fn
        self.concepts: Dict[str, ConceptNode] = {}
        self.relations: List[Dict[str, Any]] = []
        self.state = ConceptSpaceState()

    def create_concept(self, label: str, vector: Optional[np.ndarray] = None,
                       source: str = "experience",
                       language: str = "it",
                       symbol: Optional[str] = None) -> str:
        for cid, c in self.concepts.items():
            if c.label.lower() == label.lower():
                c.last_updated = time.time()
                c.confidence = min(1.0, c.confidence + 0.05)
                if symbol:
                    c.language_symbols[language] = symbol
                _mark_dirty("concept_space")
                return cid

        cid = str(uuid.uuid4())[:8]
        if vector is None:
            vector = self.embed_fn(label)
        concept = ConceptNode(
            id=cid,
            label=label,
            vector=vector.tolist() if hasattr(vector, 'tolist') else list(vector),
            abstraction_level=0.0,
            confidence=0.4,
            language_symbols={language: symbol or label},
            relations=[],
        )
        self.concepts[cid] = concept
        self.state.total_concepts = len(self.concepts)
        self.state.avg_confidence = float(np.mean([c.confidence for c in self.concepts.values()]))
        self.state.avg_abstraction = float(np.mean([c.abstraction_level for c in self.concepts.values()]))
        _mark_dirty("concept_space")
        return cid

    def relate(self, source_id: str, target_id: str,
               relation_type: str = "related", weight: float = 0.5,
               reason: str = "") -> None:
        if source_id not in self.concepts or target_id not in self.concepts:
            return
        rel = {
            "source": source_id,
            "target": target_id,
            "type": relation_type,
            "weight": weight,
            "reason": reason,
            "created_at": time.time(),
        }
        self.relations.append(rel)
        self.concepts[source_id].relations.append(rel)
        self.concepts[target_id].relations.append({**rel, "source": target_id, "target": source_id})
        self.state.total_relations = len(self.relations)
        _mark_dirty("concept_space")

    def find_concept(self, label_or_symbol: str, language: Optional[str] = None) -> Optional[ConceptNode]:
        for c in self.concepts.values():
            if c.label.lower() == label_or_symbol.lower():
                return c
            if language and c.language_symbols.get(language, "").lower() == label_or_symbol.lower():
                return c
            if c.internal_symbol == label_or_symbol:
                return c
        return None

    def search(self, vector: np.ndarray, top_k: int = 5) -> List[Tuple[ConceptNode, float]]:
        scored = []
        for c in self.concepts.values():
            cv = np.array(c.vector)
            sim = float(np.dot(vector, cv) / (np.linalg.norm(vector) * np.linalg.norm(cv) + 1e-8))
            scored.append((sim * c.confidence, c))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [(c, s) for s, c in scored[:top_k]]

    def cluster_experiences(self, embeddings: List[np.ndarray],
                            labels: List[str],
                            threshold: float = 0.65) -> List[str]:
        new_ids = []
        for emb, label in zip(embeddings, labels):
            found = False
            for c in self.concepts.values():
                cv = np.array(c.vector)
                sim = float(np.dot(emb, cv) / (np.linalg.norm(emb) * np.linalg.norm(cv) + 1e-8))
                if sim > threshold:
                    c.confidence = min(1.0, c.confidence + 0.05)
                    c.last_updated = time.time()
                    found = True
                    break
            if not found:
                cid = self.create_concept(label, vector=emb, source="cluster")
                new_ids.append(cid)
        _mark_dirty("concept_space")
        return new_ids

    def create_internal_symbol(self, concept_id: str) -> Optional[str]:
        if concept_id not in self.concepts:
            return None
        c = self.concepts[concept_id]
        if c.internal_symbol:
            return c.internal_symbol
        idx = len([x for x in self.concepts.values() if x.internal_symbol]) + 1
        c.internal_symbol = f"AEON:{idx}"
        self.state.internal_symbols_count = len([x for x in self.concepts.values() if x.internal_symbol])
        _mark_dirty("concept_space")
        return c.internal_symbol

    def get_graph(self) -> Dict:
        nodes = []
        for cid, c in self.concepts.items():
            nodes.append({
                "id": cid,
                "label": c.label,
                "confidence": round(c.confidence, 3),
                "abstraction": round(c.abstraction_level, 3),
                "symbols": c.language_symbols,
                "internal": c.internal_symbol,
                "relations_count": len(c.relations),
                "experience_count": len(c.experience_ids),
            })
        edges = []
        for r in self.relations[-500:]:
            edges.append({
                "source": r["source"],
                "target": r["target"],
                "type": r["type"],
                "weight": round(r["weight"], 3),
            })
        return {"nodes": nodes, "edges": edges, "state": self.state.to_dict()}

    def get_state(self) -> Dict:
        return self.state.to_dict()

    # ── Serializzazione / ripristino ──────────────────────────────

    def serialize(self) -> Dict:
        return {
            "concepts": {
                cid: {
                    "id": c.id,
                    "label": c.label,
                    "vector": list(c.vector),
                    "abstraction_level": c.abstraction_level,
                    "confidence": c.confidence,
                    "language_symbols": dict(c.language_symbols),
                    "internal_symbol": c.internal_symbol,
                    "experience_ids": list(c.experience_ids[-50:]),
                    "created_at": c.created_at,
                    "last_updated": c.last_updated,
                }
                for cid, c in self.concepts.items()
            },
            "relations": [
                {
                    "source": r["source"],
                    "target": r["target"],
                    "type": r["type"],
                    "weight": r["weight"],
                    "reason": r.get("reason", ""),
                    "created_at": r.get("created_at", 0.0),
                }
                for r in self.relations[-500:]
            ],
            "state": {
                "total_concepts": self.state.total_concepts,
                "total_relations": self.state.total_relations,
                "avg_abstraction": self.state.avg_abstraction,
                "avg_confidence": self.state.avg_confidence,
                "internal_symbols_count": self.state.internal_symbols_count,
                "last_evolution": self.state.last_evolution,
            },
        }

    def restore(self, data: Dict) -> None:
        from models.language_models import ConceptNode

        self.concepts.clear()
        self.relations.clear()
        for cid, cd in (data.get("concepts") or {}).items():
            self.concepts[cid] = ConceptNode(
                id=cd.get("id", cid),
                label=cd["label"],
                vector=list(cd.get("vector", [])),
                abstraction_level=cd.get("abstraction_level", 0.0),
                confidence=cd.get("confidence", 0.4),
                language_symbols=dict(cd.get("language_symbols", {})),
                internal_symbol=cd.get("internal_symbol"),
                experience_ids=list(cd.get("experience_ids", [])),
                created_at=cd.get("created_at", time.time()),
                last_updated=cd.get("last_updated", time.time()),
            )

        for rd in (data.get("relations") or []):
            rel = {
                "source": rd["source"],
                "target": rd["target"],
                "type": rd.get("type", "related"),
                "weight": rd.get("weight", 0.5),
                "reason": rd.get("reason", ""),
                "created_at": rd.get("created_at", time.time()),
            }
            self.relations.append(rel)
            if rd["source"] in self.concepts:
                self.concepts[rd["source"]].relations.append(rel)
            if rd["target"] in self.concepts:
                self.concepts[rd["target"]].relations.append(
                    {**rel, "source": rd["target"], "target": rd["source"]}
                )

        st = data.get("state") or {}
        self.state.total_concepts = st.get("total_concepts", len(self.concepts))
        self.state.total_relations = st.get("total_relations", len(self.relations))
        self.state.avg_abstraction = st.get("avg_abstraction", self.state.avg_abstraction)
        self.state.avg_confidence = st.get("avg_confidence", self.state.avg_confidence)
        self.state.internal_symbols_count = st.get(
            "internal_symbols_count",
            len([x for x in self.concepts.values() if x.internal_symbol]),
        )
        self.state.last_evolution = st.get("last_evolution", self.state.last_evolution)
