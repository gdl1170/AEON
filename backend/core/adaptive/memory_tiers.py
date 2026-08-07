"""Memory Tier System.

Organizes consolidated memory into tiers so AEON can run within a strict
memory budget:

- ``active``    : kept in RAM, part of normal retrieval (consolidated)
- ``compressed``: kept in RAM but content trimmed (saves persistence size)
- ``archived``  : moved to a compressed on-disk archive, excluded from the
                  hot index; can be searched and restored on demand
"""

from __future__ import annotations

import gzip
import json
import logging
import os
import time
from typing import Dict, List, Optional

import numpy as np

log = logging.getLogger(__name__)


def _default_data_dir() -> str:
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(here), "data")


def _item_to_dict(item) -> dict:
    emb = getattr(item, "embedding", None)
    return {
        "id": item.id,
        "content": item.content,
        "embedding": [float(v) for v in emb.tolist()] if emb is not None else [],
        "confidence": float(getattr(item, "confidence", 0.0)),
        "creation_time": float(getattr(item, "creation_time", 0.0)),
        "last_access": float(getattr(item, "last_access", 0.0)),
        "access_count": int(getattr(item, "access_count", 0)),
        "source": getattr(item, "source", "unknown"),
        "verified": bool(getattr(item, "verified", False)),
        "related_ids": list(getattr(item, "related_ids", [])),
    }


def _item_from_dict(d: dict):
    from core.evolutionary_memory import KnowledgeItem

    return KnowledgeItem(
        id=d["id"],
        content=d["content"],
        embedding=np.array(d.get("embedding", []), dtype=np.float64),
        confidence=d.get("confidence", 0.0),
        creation_time=d.get("creation_time", 0.0),
        last_access=d.get("last_access", 0.0),
        access_count=d.get("access_count", 0),
        source=d.get("source", "unknown"),
        verified=d.get("verified", False),
        related_ids=d.get("related_ids", []),
    )


class MemoryTierManager:
    """Assigns tiers to consolidated items and persists the archive tier."""

    def __init__(self, memory, profile=None, archive_path: Optional[str] = None):
        self.memory = memory
        self.profile = profile
        self.archive_path = archive_path or os.path.join(
            _default_data_dir(), "aeon_memory_archive.json.gz"
        )
        self.tier: Dict[str, str] = {}
        self._stats = {"active": 0, "compressed": 0, "archived": 0}

    def _memory_mode(self) -> str:
        if self.profile is not None:
            return getattr(self.profile, "memory_mode", "full")
        return "full"

    def run_initial_tiering(self) -> int:
        """Called once after state restore. Returns number of archived items."""
        mode = self._memory_mode()
        if mode == "full":
            return 0
        consolidated = getattr(self.memory, "consolidated", None)
        if consolidated is None:
            return 0
        items = list(consolidated.items.values())
        max_keep = getattr(self.profile, "consolidated_max", 1000)
        threshold = getattr(self.profile, "tier_threshold", 0.6)
        archive_min = getattr(self.profile, "archive_min_items", 100)

        cold = []
        for item in items:
            if self.tier.get(item.id) == "archived":
                continue
            usage = float(item.confidence) * (0.5 + float(item.access_count))
            if usage < threshold and len(items) > max_keep:
                cold.append(item)
            elif usage < threshold * 0.5 and len(items) > archive_min:
                cold.append(item)

        moved = 0
        for item in cold:
            if self.archive_item(item.id):
                moved += 1
        if mode == "compressed":
            self._compress_cold(len(items) - moved)
        self._persist_archive()
        return moved

    def _compress_cold(self, total: int) -> int:
        consolidated = getattr(self.memory, "consolidated", None)
        if consolidated is None:
            return 0
        max_keep = getattr(self.profile, "consolidated_max", 1000)
        if total <= max_keep:
            return 0
        trimmed = 0
        to_trim = total - max_keep
        for item in sorted(
            consolidated.items.values(),
            key=lambda it: float(it.confidence) * (0.5 + float(it.access_count)),
        )[:to_trim]:
            if len(item.content) > 300:
                item.content = item.content[:300] + "..."
                self.tier[item.id] = "compressed"
                trimmed += 1
        return trimmed

    def tier_item(self, item) -> str:
        usage = float(item.confidence) * (0.5 + float(item.access_count))
        if usage < getattr(self.profile, "tier_threshold", 0.6) * 0.5:
            tier = "archived"
        elif usage < getattr(self.profile, "tier_threshold", 0.6):
            tier = "compressed"
        else:
            tier = "active"
        self.tier[item.id] = tier
        return tier

    def archive_item(self, item_id: str) -> bool:
        consolidated = getattr(self.memory, "consolidated", None)
        if consolidated is None:
            return False
        item = consolidated.items.get(item_id)
        if item is None:
            return False
        records = self._load_archive()
        records[item_id] = _item_to_dict(item)
        self._write_archive(records)
        self.tier[item_id] = "archived"
        consolidated.items.pop(item_id, None)
        consolidated.stable_knowledge.pop(item_id, None)
        self._stats["archived"] += 1
        return True

    def restore_item(self, item_id: str) -> Optional[object]:
        consolidated = getattr(self.memory, "consolidated", None)
        if consolidated is None:
            return None
        records = self._load_archive()
        record = records.pop(item_id, None)
        if record is None:
            return None
        item = _item_from_dict(record)
        consolidated.items[item_id] = item
        if getattr(item, "verified", False):
            consolidated.stable_knowledge[item_id] = item
        self._write_archive(records)
        self.tier[item_id] = "active"
        return item

    def search_archive(self, query_embedding: np.ndarray, top_k: int = 5) -> List[object]:
        records = self._load_archive()
        if not records:
            return []
        scored = []
        q = np.asarray(query_embedding, dtype=np.float64)
        for record in records.values():
            emb = np.array(record.get("embedding", []), dtype=np.float64)
            if emb.shape != q.shape or not emb.size:
                continue
            sim = float(np.dot(q, emb) / (np.linalg.norm(q) * np.linalg.norm(emb) + 1e-8))
            scored.append((sim, record))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [_item_from_dict(r) for _, r in scored[:top_k]]

    def _archive_path_exists(self) -> bool:
        return os.path.exists(self.archive_path)

    def _load_archive(self) -> Dict[str, dict]:
        if not self._archive_path_exists():
            return {}
        try:
            with gzip.open(self.archive_path, "rt", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                self._stats["archived"] = len(data)
                return data
        except Exception:
            log.exception("Failed to load memory archive")
        return {}

    def _write_archive(self, records: Dict[str, dict]) -> None:
        os.makedirs(os.path.dirname(self.archive_path), exist_ok=True)
        with gzip.open(self.archive_path, "wt", encoding="utf-8") as fh:
            json.dump(records, fh, ensure_ascii=False)
        self._stats["archived"] = len(records)

    def _persist_archive(self) -> None:
        if self._archive_path_exists():
            return
        self._write_archive({})

    def get_stats(self) -> dict:
        archived = len(self._load_archive())
        compressed = sum(
            1 for tier in self.tier.values() if tier == "compressed"
        )
        return {
            "mode": self._memory_mode(),
            "active": len(getattr(self.memory, "consolidated", []).items)
            if hasattr(getattr(self.memory, "consolidated", None), "items") else 0,
            "compressed": compressed,
            "archived": archived,
            "archive_path": self.archive_path,
        }
