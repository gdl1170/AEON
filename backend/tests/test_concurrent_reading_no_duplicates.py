"""Two readings of the same text at the same time create one concept and one relation.

Found on 2026-12-23: the background reading and a requested one overlapped and the graph
held "Leonardo da Vinci" twice, each with its own copy of the relation.
"""
import time
from concurrent.futures import ThreadPoolExecutor

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import authorized_write


def _slow(method):
    def wrapped(*args, **kwargs):
        found = method(*args, **kwargs)
        time.sleep(0.02)  # another thread runs between the check and the write
        return found
    return wrapped


def test_concurrent_writers_share_the_node_and_the_edge(monkeypatch):
    kg = EnhancedKnowledgeGraph()
    monkeypatch.setattr(kg, "find_node", _slow(kg.find_node))
    monkeypatch.setattr(kg, "_find_existing_edge", _slow(kg._find_existing_edge))

    def write(_):
        with authorized_write(responsible_module="persistence"):
            a, b = kg.add_node("Leonardo da Vinci"), kg.add_node("Gioconda")
            return a, b, kg.add_edge(a, b, "created", evidence=["Leonardo da Vinci dipinse la Gioconda."])

    with ThreadPoolExecutor(8) as pool:
        written = list(pool.map(write, range(8)))
    assert len(set(written)) == 1
    assert len(kg.nodes) == 2 and len(kg.edges) == 1
