import sys

sys.path.insert(0, '.')

import numpy as np

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.graph_ingestion import safe_add_edge, safe_add_fact, safe_add_node
from core.knowledge_acquisition_engine import authorized_write
from core.knowledge_facts import (
    KnowledgeFact,
    make_provenance,
)
from core.quality_gate import KnowledgeQualityGate
from core.relation_validator import RelationValidator


def _embed(x):
    return np.zeros(384)


def _kg():
    return EnhancedKnowledgeGraph()


# ── Relation validator (Problem 2) ──

def test_predicate_normalization():
    rv = RelationValidator()
    assert rv.normalize_predicate("is_a") == "is_a"
    assert rv.normalize_predicate("IS_A") == "is_a"
    assert rv.normalize_predicate("supporta") == "supports"
    assert rv.normalize_predicate("composto_da") == "contains"
    assert rv.normalize_predicate("è un") == "is_a"
    assert rv.normalize_predicate(None) is None
    assert rv.normalize_predicate("") is None


def test_fragment_predicates_rejected():
    rv = RelationValidator()
    assert rv.normalize_predicate("UN LINGUAGGIO") is None
    assert rv.normalize_predicate("xyzzy_frag") is None
    assert not rv.is_valid_predicate("Python\n\nPython")


def test_triple_validation_rules():
    rv = RelationValidator()
    ok, reason, canonical = rv.validate_triple("Python", "is_a", "linguaggio di programmazione")
    assert ok and canonical == "is_a"
    ok, reason, _ = rv.validate_triple("", "is_a", "x")
    assert not ok and "vuoto" in reason
    ok, reason, _ = rv.validate_triple("Python", "is_a", "Python")
    assert not ok and "auto-referenza" in reason
    ok, reason, _ = rv.validate_triple("Python", "bogus_rel", "Cache")
    assert not ok


def test_is_a_partitive_object_rejected_by_validator():
    # "tema/parte/argomento della X" non è una classe: niente edge is_a.
    rv = RelationValidator()
    ok, reason, _ = rv.validate_triple("Costituzione", "is_a", "tema della Geografia")
    assert not ok and "partitiva" in reason
    ok, _, _ = rv.validate_triple("Roma", "is_a", "parte della Geografia")
    assert not ok
    ok, _, _ = rv.validate_triple("Firenze", "is_a", "un argomento della Geografia")
    assert not ok
    # Una reale membership di classe resta accettata.
    ok, _, canonical = rv.validate_triple("Python", "is_a", "linguaggio di programmazione")
    assert ok and canonical == "is_a"


def test_is_a_partitive_object_rejected_at_extraction():
    from core.knowledge_extraction import (
        ExtractedConcept,
        RelationExtractor,
        _classify_copula,
    )

    # Livello estrazione: il frame partitivo non produce alcun triple is_a.
    assert _classify_copula("La Costituzione è un tema della Geografia.") is None
    assert _classify_copula("Roma è una parte della Geografia.") is None
    assert _classify_copula("Python è un linguaggio di programmazione.") is not None

    # Integrazione: anche con "Geografia" nota come concetto (che in passato
    # veniva back-mappata da "tema della Geografia" via best()) nessun
    # "Costituzione is_a Geografia" deve essere emesso.
    r = RelationExtractor()
    out = r.extract(
        ["La Costituzione è un tema della Geografia."],
        [ExtractedConcept(label="Geografia")],
        [],
    )
    bad = [
        rel for rel in out
        if rel.subject.lower().strip() == "costituzione"
        and rel.predicate == "is_a"
        and rel.object.lower().strip() == "geografia"
    ]
    assert not bad, f"tripla partitiva incoerente emessa: {bad}"


# ── Safe ingestion (Problem 8) ──

def test_safe_add_edge_accepts_valid_accepts_alias():
    kg = _kg()
    with authorized_write("knowledge_acquisition_engine"):
        eid = safe_add_edge(kg, "Python", "linguaggio di programmazione", "is_a",
                            embed_fn=_embed, confidence=0.8, source="doc.md",
                            provenance=make_provenance(source="doc.md"))
    assert eid is not None
    edge = next(e for e in kg.edges if e.id == eid)
    assert edge.relation_type == "is_a"
    assert edge.kind == "fact"
    assert edge.sources[0]["source"] == "doc.md"
    with authorized_write("knowledge_acquisition_engine"):
        eid2 = safe_add_edge(kg, "Python", "sviluppo", "supporta",
                             embed_fn=_embed, source="doc.md")
    assert eid2 is not None
    assert kg.edges[-1].relation_type == "supports"


def test_safe_add_edge_rejects_noise_triple():
    kg = _kg()
    eid = safe_add_edge(kg, "UN LINGUAGGIO", "programmazione", "related",
                        embed_fn=_embed, source="import")
    assert eid is None
    assert kg.edges == []
    eid = safe_add_edge(kg, "Python", "programmazione", "xyz_frag",
                        embed_fn=_embed, source="import")
    assert eid is None


def test_safe_add_node_rejects_noise():
    kg = _kg()
    with authorized_write("knowledge_acquisition_engine"):
        assert safe_add_node(kg, "Python\n\nPython", embed_fn=_embed) is None
        assert safe_add_node(kg, "Python supporta", embed_fn=_embed) is None
        assert safe_add_node(kg, "Python", embed_fn=_embed) is not None
    assert kg.find_node("Python") is not None


def test_safe_add_inference_edge():
    kg = _kg()
    with authorized_write("knowledge_acquisition_engine"):
        eid = safe_add_edge(kg, "Python", "Django", "associated_with",
                            embed_fn=_embed, kind="inference",
                            rules=["co-occorrenza"], source="kacf")
    assert eid is not None
    edge = next(e for e in kg.edges if e.id == eid)
    assert edge.kind == "inference"
    assert edge.rules == ["co-occorrenza"]


# ── Knowledge facts (Problems 1, 3, 5, 7) ──

def test_fact_provenance_roundtrip():
    prov = make_provenance(source="guida.md", url="https://ex.it/1",
                           author="Mario", date=1700000000.0,
                           excerpt="Python è interpretato.")
    fact = KnowledgeFact(content="Python è interpretato", kind="fact",
                         confidence=0.9, sources=[prov])
    d = fact.to_dict()
    fact2 = KnowledgeFact.from_dict(d)
    assert fact2.content == fact.content
    assert fact2.sources[0].source == "guida.md"
    assert fact2.sources[0].url == "https://ex.it/1"
    assert fact2.sources[0].author == "Mario"
    assert fact2.sources[0].excerpt == "Python è interpretato."


def test_fact_kind_normalization():
    f = KnowledgeFact(content="x", kind="bogus")
    assert f.kind == "fact"
    f = KnowledgeFact(content="x", kind="inference")
    assert f.kind == "inference"
    f = KnowledgeFact(content="x", kind="hypothesis")
    assert f.kind == "hypothesis"


def test_facts_attach_to_nodes():
    kg = _kg()
    with authorized_write("knowledge_acquisition_engine"):
        nid = safe_add_node(kg, "Python", embed_fn=_embed)
        prov = make_provenance(source="doc.md")
        assert safe_add_fact(kg, nid, "Python è interpretato", kind="fact",
                             confidence=0.9, sources=[prov])
        assert safe_add_fact(kg, nid, "Forse Python è lento", kind="hypothesis",
                             confidence=0.2)
        assert safe_add_fact(kg, nid, "   ") is False
    node = kg.nodes[nid]
    assert len(node.get_facts("fact")) == 1
    assert len(node.get_facts("hypothesis")) == 1
    assert len(node.get_facts("inference")) == 0


# ── Quality gate (Problem 8) ──

def test_learn_attaches_facts_with_provenance():
    from core.semantic_learning_layer import SemanticLearningLayer

    kg = _kg()
    layer = SemanticLearningLayer(
        knowledge_graph=kg,
        embed_fn=_embed,
    )
    layer.learn(
        "Python è un linguaggio di programmazione interpretato.\n"
        "Python supporta la programmazione orientata agli oggetti.",
        source="fonte_fatti.md",
    )
    node = kg.find_node("Python")
    assert node is not None
    facts = node.get_facts("fact")
    assert facts, "definition must be stored as a fact"
    assert any("interpretato" in f.content for f in facts)
    assert any(f.sources[0].source == "fonte_fatti.md" for f in facts)
    kinds = {f.kind for f in node.facts}
    assert kinds == {"fact"}

def test_quality_gate_stages():
    gate = KnowledgeQualityGate()
    report = gate.evaluate("Python è un linguaggio di programmazione.",
                           source="guida_python.md")
    assert report["accepted"] is True
    assert all(s["accepted"] for s in report["stages"].values())

    report = gate.evaluate("P", source="")
    assert report["accepted"] is False
    assert report["stages"]["source"]["accepted"] is False
    assert report["stages"]["text"]["accepted"] is False


# ── Persistence roundtrip (Problem 7) ──

def test_kg_persistence_roundtrip_preserves_facts_and_provenance():
    from core.persistence import _kg_to_dict

    kg = _kg()
    with authorized_write("knowledge_acquisition_engine"):
        nid = safe_add_node(kg, "Python", embed_fn=_embed, source="doc.md")
        prov = make_provenance(source="doc.md", url="https://ex.it/py",
                               author="Mario", excerpt="Python è interpretato.")
        safe_add_fact(kg, nid, "Python è interpretato", kind="fact",
                      confidence=0.9, sources=[prov])
        safe_add_edge(kg, "Python", "programmazione", "supports",
                      embed_fn=_embed, source="doc.md", provenance=prov)

        d = _kg_to_dict(kg)
        node_dict = d["nodes"][0]
        assert node_dict["facts"], "facts must be serialized"
        assert node_dict["facts"][0]["sources"][0]["source"] == "doc.md"
        assert node_dict["facts"][0]["sources"][0]["author"] == "Mario"
        edge_dict = d["edges"][0]
        assert edge_dict["sources"][0]["source"] == "doc.md"
        assert edge_dict["kind"] == "fact"

        # mini-restore using the same code pattern as load_state
        kg2 = _kg()
        for nd in d["nodes"]:
            nid2 = kg2.add_node(nd["label"], nd["node_type"], np.zeros(384),
                                nd["description"], nd["confidence"],
                                nd["source"], nd["properties"])
            n2 = kg2.nodes[nid2]
            n2.id = nd["id"]
            kg2.nodes[nd["id"]] = kg2.nodes.pop(nid2)
            kg2._node_index[n2.label.lower().strip()] = nd["id"]
            n2.sources = nd["sources"]
            for fd in nd["facts"]:
                f = KnowledgeFact.from_dict(fd)
                assert f is not None
                n2.facts.append(f)
        for ed in d["edges"]:
            kg2.add_edge(ed["source_id"], ed["target_id"], ed["relation_type"],
                         ed["weight"], ed["confidence"], ed["source"],
                         ed["evidence"], kind=ed["kind"], sources=ed["sources"])
        n_restored = kg2.find_node("Python")
        assert n_restored is not None
        assert n_restored.facts[0].sources[0].author == "Mario"
        assert kg2.edges[0].sources[0]["url"] == "https://ex.it/py"
