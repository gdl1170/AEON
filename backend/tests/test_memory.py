import time

import numpy as np

from core.evolutionary_memory import (
    ConsolidatedMemory,
    EphemeralMemory,
    EvolutionaryMemory,
    IdentityMemory,
    KnowledgeItem,
)
from models.state import QuestionAnalysis


def test_knowledge_item():
    emb = np.random.randn(64)
    item = KnowledgeItem(
        id="test1",
        content="test knowledge",
        embedding=emb,
        confidence=0.8,
        creation_time=time.time(),
        last_access=time.time(),
        access_count=1,
        source="test",
    )
    assert item.id == "test1"
    assert item.confidence == 0.8


def test_ephemeral_add():
    m = EphemeralMemory(max_size=10)
    for i in range(15):
        item = KnowledgeItem(
            id=f"e{i}", content=f"item {i}",
            embedding=np.random.randn(64), confidence=0.5,
            creation_time=time.time(), last_access=time.time(),
            access_count=1, source="test",
        )
        m.add(item)
    assert len(m.items) <= 10


def test_ephemeral_search():
    m = EphemeralMemory()
    for i in range(5):
        item = KnowledgeItem(
            id=f"e{i}", content=f"item {i}",
            embedding=np.random.randn(64), confidence=0.5,
            creation_time=time.time(), last_access=time.time(),
            access_count=1, source="test",
        )
        m.add(item)
    query = np.random.randn(64)
    results = m.search(query, top_k=3)
    assert len(results) <= 3


def test_consolidated_memory():
    m = ConsolidatedMemory()
    item = KnowledgeItem(
        id="c1", content="consolidated",
        embedding=np.random.randn(64), confidence=0.9,
        creation_time=time.time(), last_access=time.time(),
        access_count=5, source="test", verified=True,
    )
    m.add(item)
    assert m.get_all() == [item]


def test_consolidated_relations():
    m = ConsolidatedMemory()
    a = KnowledgeItem(id="a", content="A", embedding=np.random.randn(64), confidence=0.8,
                      creation_time=time.time(), last_access=time.time(), access_count=1, source="test")
    b = KnowledgeItem(id="b", content="B", embedding=np.random.randn(64), confidence=0.8,
                      creation_time=time.time(), last_access=time.time(), access_count=1, source="test")
    m.add(a)
    m.add(b)
    m.relate("a", "b", 0.9)
    assert ("a", "b") in m.relations
    assert "b" in a.related_ids


def test_evolutionary_memory_store_retrieve():
    em = EvolutionaryMemory()
    emb = np.random.randn(64)
    analysis = QuestionAnalysis(
        content="test", novelty=0.5, complexity=0.5,
        intention="general", tokens=["test"], embedding=emb,
        timestamp=time.time(),
    )
    em.store_experience(analysis, "test answer", 0.8, 0.1)
    results = em.retrieve(emb, top_k=5)
    assert len(results) >= 1


def test_identity_memory():
    im = IdentityMemory()
    vec = np.random.randn(32)
    vec = vec / np.linalg.norm(vec)
    im.update(vec, 0.05)
    assert np.linalg.norm(im.identity_vector) > 0
    assert im.get_stability() <= 1.0
