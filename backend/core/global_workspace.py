from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set

import numpy as np


@dataclass
class WorkspaceContent:
    id: str
    content_type: str
    content: str
    embedding: Optional[np.ndarray] = None
    salience: float = 0.0
    source: str = ""
    timestamp: float = field(default_factory=time.time)
    duration: float = 0.0
    metadata: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8], "type": self.content_type,
            "content": self.content[:80],
            "salience": round(self.salience, 3),
            "source": self.source[:30],
            "duration": round(self.duration, 1),
        }


@dataclass
class GlobalBroadcast:
    id: str
    content_id: str
    content_summary: str
    broadcast_time: float
    recipients: List[str] = field(default_factory=list)
    impact: Optional[float] = None

    def to_dict(self) -> Dict:
        return {
            "id": self.id[:8], "content": self.content_summary[:60],
            "recipients": len(self.recipients),
            "impact": round(self.impact, 3) if self.impact is not None else None,
        }


class GlobalWorkspace:
    def __init__(self, embed_fn: Callable = None):
        self.embed_fn = embed_fn or (lambda x: np.zeros(384))
        self.contents: List[WorkspaceContent] = []
        self.broadcasts: List[GlobalBroadcast] = []
        self._capacity: int = 15
        self._integration_threshold: float = 0.5

    def access(self, content: str, content_type: str = "thought",
               salience: float = 0.3, source: str = "internal",
               embedding: Optional[np.ndarray] = None,
               metadata: Dict = None) -> Optional[str]:
        if embedding is None:
            embedding = self.embed_fn(content)
        existing = self._find_similar(embedding)
        if existing:
            existing.salience = min(1.0, existing.salience + salience * 0.2)
            existing.duration = time.time() - existing.timestamp
            return existing.id
        if len(self.contents) >= self._capacity:
            self._prune()
        cid = str(uuid.uuid4())[:8]
        wc = WorkspaceContent(
            id=cid, content_type=content_type, content=content,
            embedding=embedding, salience=salience, source=source,
            metadata=metadata or {},
        )
        self.contents.append(wc)
        return cid

    def _find_similar(self, embedding: np.ndarray,
                       threshold: float = 0.9) -> Optional[WorkspaceContent]:
        emb_norm = np.linalg.norm(embedding)
        if emb_norm < 1e-8:
            return None
        for wc in self.contents:
            wc_norm = np.linalg.norm(wc.embedding) if wc.embedding is not None else 0
            if wc_norm > 1e-8:
                sim = float(np.dot(embedding, wc.embedding) / (emb_norm * wc_norm))
                if sim > threshold:
                    return wc
        return None

    def broadcast(self, content_id: str, recipients: List[str] = None) -> Optional[GlobalBroadcast]:
        wc = next((c for c in self.contents if c.id == content_id), None)
        if not wc:
            return None
        bid = str(uuid.uuid4())[:8]
        broadcast = GlobalBroadcast(
            id=bid, content_id=content_id,
            content_summary=wc.content[:60],
            broadcast_time=time.time(),
            recipients=recipients or [],
            impact=wc.salience,
        )
        self.broadcasts.append(broadcast)
        if len(self.broadcasts) > 200:
            self.broadcasts = self.broadcasts[-100:]
        return broadcast

    def get_current(self, min_salience: float = 0.0) -> List[WorkspaceContent]:
        active = [c for c in self.contents if c.salience >= min_salience]
        return sorted(active, key=lambda c: c.salience, reverse=True)

    def _prune(self) -> None:
        self.contents.sort(key=lambda c: c.salience)
        self.contents = self.contents[-(self._capacity - 2):]

    def get_integration_level(self) -> float:
        if len(self.contents) < 2:
            return 0.0
        embeddings = [c.embedding for c in self.contents if c.embedding is not None]
        if len(embeddings) < 2:
            return 0.0
        similarities = []
        for i in range(len(embeddings)):
            for j in range(i + 1, len(embeddings)):
                ni = np.linalg.norm(embeddings[i])
                nj = np.linalg.norm(embeddings[j])
                if ni > 1e-8 and nj > 1e-8:
                    sim = float(np.dot(embeddings[i], embeddings[j]) / (ni * nj))
                    similarities.append(sim)
        return float(np.mean(similarities)) if similarities else 0.0

    def get_statistics(self) -> Dict:
        return {
            "active_contents": len(self.contents),
            "capacity": self._capacity,
            "total_broadcasts": len(self.broadcasts),
            "integration_level": round(self.get_integration_level(), 3),
            "content_types": {c.content_type: len([x for x in self.contents if x.content_type == c.content_type]) for c in self.contents},
            "avg_salience": round(float(np.mean([c.salience for c in self.contents])), 3) if self.contents else 0,
            "current": [c.to_dict() for c in self.get_current(0.1)][:10],
            "recent_broadcasts": [b.to_dict() for b in self.broadcasts[-10:]],
        }

    def get_state(self) -> Dict:
        return self.get_statistics()
