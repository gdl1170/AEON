import sys

sys.path.insert(0, '.')

from core.state_manager import get_state


def test_domain_query_with_graph_returns_self_memory():
    sm = get_state()
    router = sm.cognitive_router
    emb = router._engine.embed_text
    router._semantic_learning.learn(
        "Python è un linguaggio di programmazione interpretato.\n"
        "Python supporta la programmazione orientata agli oggetti.",
        source="graph_test.md",
    )
    res = router.process("cosa conosci di python?", emb("cosa conosci di python?"))
    assert res["response_mode"] == "domain_knowledge"
    assert res["graph_knowledge"] is True
    view = res["self_memory"]
    assert view is not None
    assert view["exists"] is True
    assert view["name"] == "python"
    assert view["connections"] >= 1
    assert any(r["relation_type"] == "is_a" for r in view["relations"])


def test_domain_query_unknown_node_honest_answer():
    sm = get_state()
    router = sm.cognitive_router
    emb = router._engine.embed_text
    res = router.process(
        "cosa conosci di falconeria nucleare?",
        emb("cosa conosci di falconeria nucleare?"),
    )
    assert res["response_mode"] == "domain_knowledge"
    assert res["graph_knowledge"] is False
    assert res["self_memory"] is None
    assert "Conoscenza su falconeria nucleare" in res["answer"]
    assert "non ho ancora acquisito informazioni verificabili" in res["answer"]


def test_domain_query_imports_profile_into_graph():
    sm = get_state()
    router = sm.cognitive_router
    emb = router._engine.embed_text
    import time

    from core.evolutionary_memory import KnowledgeItem

    sm.memory.consolidated.add(KnowledgeItem(
        id="gq_promote", content="Python è un linguaggio di programmazione",
        embedding=emb("Python è un linguaggio di programmazione"),
        confidence=0.8, creation_time=time.time(), last_access=time.time(),
        access_count=2, source="promote_test"))
    res = router.process("cosa conosci di python?", emb("cosa conosci di python?"))
    assert res["graph_knowledge"] is True
    assert res["self_memory"]["exists"] is True
