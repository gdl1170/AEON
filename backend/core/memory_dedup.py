"""One episodic experience per content (2026-12-04).

The same document uploaded under two file names stored each passage twice in
``EvolutionaryMemory``: 108 identical pairs on the live state. The consolidated
store holds at most ``MAX_ITEMS`` items and evicts the weakest, so a duplicate
is not harmless: it pushes a different passage out.

An identical passage reinforces the item already there (access count, merge
note with the second source) instead of being stored again. Content identity
is the passage with whitespace collapsed and case folded; nothing is fuzzy.

Kept outside ``core/evolutionary_memory.py`` (protected baseline): it works on
the memory's public stores, so the protected class is unchanged.
"""
from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional

from core.error_handling import log_silent_error

_MAX_MERGE_NOTES = 20


def content_key(content: Any) -> str:
    return re.sub(r"\s+", " ", str(content or "")).strip().casefold()


def _all_items(memory: Any) -> List[Any]:
    out: List[Any] = []
    consolidated = getattr(getattr(memory, "consolidated", None), "items", None) or {}
    out.extend(consolidated.values() if isinstance(consolidated, dict) else consolidated)
    out.extend(getattr(getattr(memory, "ephemeral", None), "items", None) or [])
    return out


def same_content_item(memory: Any, content: Any) -> Optional[Any]:
    """The stored item with the same content, consolidated first; else None."""
    key = content_key(content)
    if not key:
        return None
    for item in _all_items(memory):
        if content_key(getattr(item, "content", "")) == key:
            return item
    return None


def _reinforce(kept: Any, other: Any) -> None:
    kept.access_count = int(getattr(kept, "access_count", 0) or 0) + max(
        1, int(getattr(other, "access_count", 0) or 0))
    kept.confidence = max(float(getattr(kept, "confidence", 0.0) or 0.0),
                          float(getattr(other, "confidence", 0.0) or 0.0))
    kept.last_access = max(float(getattr(kept, "last_access", 0.0) or 0.0),
                           float(getattr(other, "last_access", 0.0) or 0.0))
    history = getattr(kept, "evolution_history", None)
    if isinstance(history, list):
        history.append({"event": "duplicate_merged",
                        "source": str(getattr(other, "source", "") or ""),
                        "merged_id": str(getattr(other, "id", "") or ""),
                        "time": time.time()})
        if len(history) > _MAX_MERGE_NOTES:
            del history[:-_MAX_MERGE_NOTES]


def reinforce_if_present(memory: Any, item: Any) -> bool:
    """Reinforce the stored item with the same content as ``item``.

    Returns True when one existed (the caller must not store ``item``), False
    otherwise. Storing and consolidating stay with the caller: this module
    never decides consolidation.
    """
    existing = same_content_item(memory, getattr(item, "content", ""))
    if existing is None or existing is item:
        return False
    _reinforce(existing, item)
    return True


def merge_duplicate_experiences(memory: Any) -> int:
    """Merge items of identical content already in memory; returns how many.

    The consolidated item is kept (the oldest when several are), the others
    reinforce it and are removed. Idempotent.
    """
    store = getattr(memory, "consolidated", None)
    items: Dict[str, Any] = getattr(store, "items", None) or {}
    ephemeral = getattr(getattr(memory, "ephemeral", None), "items", None)
    keep: Dict[str, Any] = {}
    merged = 0
    for iid, item in sorted(items.items(),
                            key=lambda kv: (getattr(kv[1], "creation_time", 0) or 0, kv[0])):
        key = content_key(getattr(item, "content", ""))
        if not key:
            continue
        if key not in keep:
            keep[key] = item
            continue
        _reinforce(keep[key], item)
        items.pop(iid, None)
        getattr(store, "stable_knowledge", {}).pop(iid, None)
        index = getattr(store, "_index", None)
        if index is not None:
            try:
                index.remove(iid)
            except Exception as exc:  # VectorIndex.remove never raises; keep it observable
                log_silent_error("memory_dedup", "index_remove", exc=exc)
        merged += 1
    if isinstance(ephemeral, list):
        survivors = []
        for item in ephemeral:
            key = content_key(getattr(item, "content", ""))
            if key and key in keep:
                _reinforce(keep[key], item)
                merged += 1
                continue
            if key:
                keep[key] = item
            survivors.append(item)
        ephemeral[:] = survivors
    if merged and hasattr(memory, "_invalidate_retrieve_cache"):
        memory._invalidate_retrieve_cache()
    return merged
