from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

import numpy as np


@dataclass
class EmergentCluster:
    id: str
    centroid: np.ndarray
    members: List[str]
    stability: float
    first_seen: float
    last_updated: float
    label: str = ""
    abstraction_level: int = 0


@dataclass
class CategoryHierarchy:
    parent_id: str
    child_id: str
    relation_strength: float


class ConceptEmergenceEngine:
    def __init__(self, embed_fn: Callable, similarity_threshold: float = 0.65):
        self.embed_fn = embed_fn
        self.similarity_threshold = similarity_threshold

        self.clusters: Dict[str, EmergentCluster] = {}
        self.category_hierarchies: List[CategoryHierarchy] = []
        self.experience_log: List[Dict[str, Any]] = []
        self.pattern_cache: Dict[str, int] = {}

        self.total_patterns_detected: int = 0
        self.total_clusters_formed: int = 0
        self.total_categories: int = 0
        self.last_emergence_time: float = time.time()

    def observe(self, embedding: np.ndarray, source: str = "",
                context: str = "") -> Optional[str]:
        if embedding.size == 0:
            return None

        self.total_patterns_detected += 1
        self.experience_log.append({
            "time": time.time(),
            "source": source,
            "context": context[:100],
        })
        if len(self.experience_log) > 500:
            self.experience_log = self.experience_log[-300:]

        matched = self._find_best_cluster(embedding)
        if matched is not None:
            self._absorb_into_cluster(matched, embedding, source)
            return matched

        if self._should_form_cluster():
            return self._form_cluster(embedding, source)

        return None

    def _find_best_cluster(self, embedding: np.ndarray) -> Optional[str]:
        best_id = None
        best_sim = self.similarity_threshold
        for cid, cluster in self.clusters.items():
            sim = self._cosine_sim(embedding, cluster.centroid)
            if sim > best_sim:
                best_sim = sim
                best_id = cid
        return best_id

    def _absorb_into_cluster(self, cluster_id: str, embedding: np.ndarray,
                             source: str) -> None:
        cluster = self.clusters.get(cluster_id)
        if cluster is None:
            return
        lr = 0.15
        cluster.centroid = cluster.centroid * (1 - lr) + embedding * lr
        cluster.centroid = cluster.centroid / (np.linalg.norm(cluster.centroid) + 1e-8)
        cluster.stability = min(1.0, cluster.stability + 0.05)
        cluster.last_updated = time.time()
        if source and source not in cluster.members:
            cluster.members.append(source[:40])

    def _should_form_cluster(self) -> bool:
        recent = len(self.experience_log)
        return len(self.clusters) < max(5, recent // 20)

    def _form_cluster(self, embedding: np.ndarray, source: str) -> str:
        cid = str(uuid.uuid4())[:8]
        self.clusters[cid] = EmergentCluster(
            id=cid,
            centroid=embedding.copy(),
            members=[source[:40]] if source else [],
            stability=0.3,
            first_seen=time.time(),
            last_updated=time.time(),
        )
        self.total_clusters_formed += 1
        self._try_build_hierarchy(cid)
        return cid

    def _try_build_hierarchy(self, child_id: str) -> None:
        child = self.clusters.get(child_id)
        if child is None:
            return
        for pid, parent in self.clusters.items():
            if pid == child_id:
                continue
            if parent.abstraction_level < child.abstraction_level:
                continue
            sim = self._cosine_sim(child.centroid, parent.centroid)
            if sim > self.similarity_threshold + 0.1:
                if not any(h.parent_id == pid and h.child_id == child_id
                           for h in self.category_hierarchies):
                    self.category_hierarchies.append(
                        CategoryHierarchy(parent_id=pid, child_id=child_id,
                                          relation_strength=sim)
                    )
                    self.total_categories += 1
                    break

    def promote_to_concept(self, cluster_id: str,
                           concept_formation: Any) -> Optional[str]:
        cluster = self.clusters.get(cluster_id)
        if cluster is None or cluster.stability < 0.5:
            return None
        label = cluster.label or f"emergent_{cluster_id}"
        emb = cluster.centroid
        cid = concept_formation.observe_experience(
            embedding=emb, features=[],
            source_id=f"emergence:{cluster_id}",
            context=f"Autonomous emergence from {len(cluster.members)} observations",
        )
        if cid:
            concept_formation.assign_language_label(
                cid, name=label,
                description=f"Emergent concept from cluster {cluster_id}",
            )
            cluster.label = label
            cluster.abstraction_level += 1
        return cid

    def run_emergence_cycle(self, concept_formation: Any) -> int:
        promoted = 0
        for cid in list(self.clusters.keys()):
            cluster = self.clusters[cid]
            age = time.time() - cluster.first_seen
            if cluster.stability > 0.5 and age > 30 and cluster.label == "":
                result = self.promote_to_concept(cid, concept_formation)
                if result is not None:
                    promoted += 1
            if age > 300 and cluster.stability < 0.2:
                del self.clusters[cid]

        self.last_emergence_time = time.time()
        return promoted

    def get_state(self) -> Dict[str, Any]:
        return {
            "clusters_count": len(self.clusters),
            "total_patterns_detected": self.total_patterns_detected,
            "total_clusters_formed": self.total_clusters_formed,
            "total_categories": self.total_categories,
            "hierarchies_count": len(self.category_hierarchies),
            "stable_clusters": sum(1 for c in self.clusters.values()
                                   if c.stability > 0.5),
            "avg_stability": float(np.mean([c.stability for c in self.clusters.values()]))
            if self.clusters else 0.0,
            "experience_log_size": len(self.experience_log),
            "last_emergence": self.last_emergence_time,
        }

    def get_cluster_graph(self) -> Dict[str, Any]:
        nodes = [
            {
                "id": cid,
                "label": c.label or cid[:6],
                "stability": round(c.stability, 3),
                "members": len(c.members),
                "abstraction": c.abstraction_level,
                "age": round(time.time() - c.first_seen, 1),
            }
            for cid, c in self.clusters.items()
        ]
        links = [
            {
                "source": h.parent_id,
                "target": h.child_id,
                "strength": round(h.relation_strength, 3),
            }
            for h in self.category_hierarchies
        ]
        return {"nodes": nodes, "links": links, "count": len(nodes)}

    @staticmethod
    def _cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8))
