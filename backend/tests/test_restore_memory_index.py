"""Restore must rebuild the consolidated-memory vector index.

``persistence.load_state`` fills ``memory.consolidated.items`` directly, but
``ConsolidatedMemory.search`` delegates to ``_index`` when there are more
than 50 items. After a boot the index had no ids, so retrieval silently
returned nothing from the 900+ restored consolidated items.
"""

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory, KnowledgeItem
from core.state_manager import _rebuild_consolidated_index


def _item(i: int) -> KnowledgeItem:
    emb = np.zeros(384)
    emb[i % 384] = 1.0
    return KnowledgeItem(
        id=f"c{i}",
        content=f"documento {i}",
        embedding=emb,
        confidence=0.9,
        creation_time=float(i),
        last_access=float(i),
        access_count=1,
        source="test",
    )


def _restored_memory(n: int = 60) -> EvolutionaryMemory:
    mem = EvolutionaryMemory()
    for i in range(n):
        # Simulates persistence restore: items assigned without index.add().
        mem.consolidated.items[f"c{i}"] = _item(i)
    return mem


def test_restored_consolidated_items_are_retrievable_after_rebuild():
    mem = _restored_memory()
    query = _item(7).embedding
    assert mem.consolidated.search(query, top_k=3) == []

    rebuilt = _rebuild_consolidated_index(mem)

    assert rebuilt == 60
    hits = mem.consolidated.search(query, top_k=3)
    assert hits and hits[0].id == "c7"


def test_rebuild_is_idempotent():
    mem = _restored_memory(10)
    assert _rebuild_consolidated_index(mem) == 10
    assert _rebuild_consolidated_index(mem) == 0
    hits = mem.consolidated.search(_item(3).embedding, top_k=1)
    assert hits and hits[0].id == "c3"
