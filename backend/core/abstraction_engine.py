from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np


@dataclass
class Abstraction:
    id: str
    label: str
    embedding: np.ndarray
    members: List[str]
    common_features: List[str]
    depth: int
    confidence: float
    created_at: float
    last_updated: float
    parent_id: Optional[str] = None
    child_ids: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "label": self.label,
            "members": self.members[:8],
            "common_features": self.common_features[:6],
            "depth": self.depth,
            "confidence": round(self.confidence, 3),
            "parent": self.parent_id,
            "children": self.child_ids[:5],
            "age": round(time.time() - self.created_at, 1),
        }


class AbstractionEngine:
    def __init__(self, similarity_threshold: float = 0.55) -> None:
        self.abstractions: Dict[str, Abstraction] = {}
        self.similarity_threshold = similarity_threshold
        self._total_abstractions: int = 0

    def abstract(self, member_ids: List[str],
                 member_embeddings: List[np.ndarray],
                 member_features: List[List[str]],
                 label: str = "",
                 parent_id: Optional[str] = None) -> Abstraction:
        if not member_embeddings:
            raise ValueError("Cannot abstract from empty embeddings")

        avg_emb = np.mean(member_embeddings, axis=0)
        norm = np.linalg.norm(avg_emb)
        if norm > 0:
            avg_emb = avg_emb / norm

        common = self._find_common_features(member_features)
        depth = 0
        if parent_id and parent_id in self.abstractions:
            depth = self.abstractions[parent_id].depth + 1

        if not label:
            label = self._generate_label(common, avg_emb)

        aid = str(uuid.uuid4())[:8]
        abstraction = Abstraction(
            id=aid,
            label=label,
            embedding=avg_emb,
            members=member_ids,
            common_features=common,
            depth=depth,
            confidence=min(1.0, len(member_ids) * 0.15),
            created_at=time.time(),
            last_updated=time.time(),
            parent_id=parent_id,
        )
        self.abstractions[aid] = abstraction
        self._total_abstractions += 1

        if parent_id and parent_id in self.abstractions:
            if aid not in self.abstractions[parent_id].child_ids:
                self.abstractions[parent_id].child_ids.append(aid)

        return abstraction

    def _find_common_features(self, feature_lists: List[List[str]]) -> List[str]:
        if not feature_lists:
            return []
        sets = [set(f) for f in feature_lists]
        common = sets[0]
        for s in sets[1:]:
            common = common & s
        return list(common)

    def _generate_label(self, features: List[str],
                        embedding: np.ndarray) -> str:
        if features:
            return "_".join(features[:3])
        return f"abstract_{uuid.uuid4().hex[:6]}"

    def specialize(self, abstraction_id: str,
                   sub_member_ids: List[str],
                   sub_embeddings: List[np.ndarray],
                   sub_features: List[List[str]],
                   label: str = "") -> Optional[Abstraction]:
        parent = self.abstractions.get(abstraction_id)
        if not parent:
            return None
        child = self.abstract(
            member_ids=sub_member_ids,
            member_embeddings=sub_embeddings,
            member_features=sub_features,
            label=label or f"sub_{parent.label}",
            parent_id=abstraction_id,
        )
        return child

    def merge(self, aid1: str, aid2: str,
              label: str = "") -> Optional[Abstraction]:
        a1 = self.abstractions.get(aid1)
        a2 = self.abstractions.get(aid2)
        if not a1 or not a2:
            return None
        merged_members = list(set(a1.members + a2.members))
        merged_emb = (a1.embedding + a2.embedding) / 2
        norm = np.linalg.norm(merged_emb)
        if norm > 0:
            merged_emb = merged_emb / norm
        merged_features = list(set(a1.common_features + a2.common_features))
        new_label = label or f"{a1.label}_{a2.label}"
        return self.abstract(
            member_ids=merged_members,
            member_embeddings=[a1.embedding, a2.embedding],
            member_features=[a1.common_features, a2.common_features],
            label=new_label,
        )

    def find_abstraction(self, label: str) -> Optional[Abstraction]:
        for a in self.abstractions.values():
            if a.label.lower() == label.lower():
                return a
        return None

    def get_hierarchy(self, root_id: Optional[str] = None) -> List[Dict]:
        roots = []
        if root_id:
            a = self.abstractions.get(root_id)
            if a:
                roots = [a]
        else:
            roots = [a for a in self.abstractions.values() if a.parent_id is None]

        def _build(node: Abstraction) -> Dict:
            children = []
            for cid in node.child_ids:
                child = self.abstractions.get(cid)
                if child:
                    children.append(_build(child))
            return {**node.to_dict(), "children": children}

        return [_build(r) for r in roots]

    def get_state(self) -> Dict:
        depths = [a.depth for a in self.abstractions.values()]
        return {
            "total_abstractions": self._total_abstractions,
            "active_abstractions": len(self.abstractions),
            "max_depth": max(depths) if depths else 0,
            "hierarchy": self.get_hierarchy()[:20],
        }
