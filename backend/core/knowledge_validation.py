from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
from models.state import KnowledgeStatus, KnowledgeNode, TruthValue


class KnowledgeValidationEngine:
    def __init__(self, memory: EvolutionaryMemory) -> None:
        self.memory = memory
        self.knowledge_nodes: Dict[str, KnowledgeNode] = {}
        self.contradictions: List[Dict[str, Any]] = []
        self.validation_history: List[Dict[str, Any]] = []

    def register_knowledge(self, item_id: str, content: str,
                            source: str, confidence: float,
                            embedding: np.ndarray) -> str:
        node = KnowledgeNode(
            id=item_id,
            content=content,
            status=KnowledgeStatus.OBSERVATION,
            truth=TruthValue(probability=confidence, last_updated=time.time()),
            sources=[source],
        )
        self.knowledge_nodes[item_id] = node

        # Check for contradictions with existing nodes
        for nid, existing in self.knowledge_nodes.items():
            if nid == item_id:
                continue
            if self._detect_contradiction(content, existing.content, embedding):
                self._register_contradiction(item_id, nid, content, existing.content)
                node.status = KnowledgeStatus.CONTRADICTION
                existing.status = KnowledgeStatus.CONTRADICTION

        self.validation_history.append({
            "timestamp": time.time(),
            "item_id": item_id,
            "action": "registered",
            "status": node.status.value,
        })
        return item_id

    def _detect_contradiction(self, content_a: str, content_b: str,
                               embedding: np.ndarray) -> bool:
        opposites = ["not ", "non ", "never ", "impossible ", "always ",
                     "è falso", "non è", "cannot", "contraddice"]
        sim_threshold = 0.85
        for item in self.memory.retrieve(embedding, top_k=3):
            sim = float(np.dot(embedding, item.embedding) / (
                np.linalg.norm(embedding) * np.linalg.norm(item.embedding) + 1e-8
            ))
            if sim > sim_threshold:
                tokens_a = set(content_a.lower().split())
                tokens_b = set(content_b.lower().split())
                overlap = tokens_a & tokens_b
                if len(overlap) > 3:
                    for op in opposites:
                        if op in content_a.lower() or op in content_b.lower():
                            return True
        return False

    def _register_contradiction(self, id_a: str, id_b: str,
                                 content_a: str, content_b: str) -> None:
        contradiction = {
            "id_a": id_a,
            "id_b": id_b,
            "content_a": content_a[:100],
            "content_b": content_b[:100],
            "detected_at": time.time(),
            "resolved": False,
        }
        self.contradictions.append(contradiction)
        if len(self.contradictions) > 100:
            self.contradictions = self.contradictions[-50:]
        self.memory.consolidated.record_contradiction(
            KnowledgeItem(id=id_a, content=content_a, embedding=np.zeros(64),
                          confidence=0.5, creation_time=time.time(),
                          last_access=time.time(), access_count=0, source=""),
            KnowledgeItem(id=id_b, content=content_b, embedding=np.zeros(64),
                          confidence=0.5, creation_time=time.time(),
                          last_access=time.time(), access_count=0, source=""),
            f"Contradiction detected: {content_a[:60]} vs {content_b[:60]}",
        )

    def validate(self, item_id: str, new_evidence: str,
                  supports: bool, source_confidence: float) -> KnowledgeStatus:
        node = self.knowledge_nodes.get(item_id)
        if not node:
            return KnowledgeStatus.OBSERVATION

        node.truth.update(new_evidence, supports)
        new_prob = node.truth.probability

        old_status = node.status
        if new_prob > 0.7 and node.truth.confirmations >= 3:
            node.status = KnowledgeStatus.CONSOLIDATED
        elif new_prob < 0.2:
            node.status = KnowledgeStatus.OBSOLETE
        elif node.status not in (KnowledgeStatus.CONTRADICTION,):
            node.status = KnowledgeStatus.HYPOTHESIS

        if old_status != node.status:
            self.validation_history.append({
                "timestamp": time.time(),
                "item_id": item_id,
                "action": "status_change",
                "from": old_status.value,
                "to": node.status.value,
                "probability": new_prob,
            })
        return node.status

    def get_competing_hypotheses(self, topic: str) -> List[Dict[str, Any]]:
        competing = []
        for node in self.knowledge_nodes.values():
            if topic.lower() in node.content.lower() and \
               node.status in (KnowledgeStatus.HYPOTHESIS, KnowledgeStatus.CONTRADICTION):
                competing.append({
                    "id": node.id,
                    "content": node.content[:100],
                    "status": node.status.value,
                    "probability": round(node.truth.probability, 3),
                    "confirmations": node.truth.confirmations,
                    "refutations": node.truth.refutations,
                })
        return competing

    def resolve_contradiction(self, contradiction_idx: int,
                               resolution: str) -> bool:
        if contradiction_idx >= len(self.contradictions):
            return False
        c = self.contradictions[contradiction_idx]
        if c["resolved"]:
            return False
        c["resolved"] = True
        c["resolution"] = resolution
        c["resolved_at"] = time.time()
        for nid in (c["id_a"], c["id_b"]):
            node = self.knowledge_nodes.get(nid)
            if node:
                node.status = KnowledgeStatus.HYPOTHESIS if \
                    resolution == "merge" else KnowledgeStatus.CONSOLIDATED
        return True

    def get_state(self) -> Dict[str, Any]:
        statuses = {s.value: 0 for s in KnowledgeStatus}
        for node in self.knowledge_nodes.values():
            st = node.status.value
            statuses[st] = statuses.get(st, 0) + 1
        return {
            "total_nodes": len(self.knowledge_nodes),
            "status_distribution": statuses,
            "contradictions_total": len(self.contradictions),
            "contradictions_unresolved": sum(1 for c in self.contradictions if not c["resolved"]),
            "validations_performed": len(self.validation_history),
            "recent_validations": self.validation_history[-10:],
        }
