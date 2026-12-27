"""R12 — retrieval: SOLO read dal KG, soglia, alias, provenance e
determinismo (spec R12 §10-11)."""

import numpy as np

from core.answer import retrieval
from core.answer.models import Evidence
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph


def _kg():
    kg = EnhancedKnowledgeGraph()
    kg.set_write_guard(lambda: True)
    f = kg.add_node("Flask", "tecnologia", np.zeros(4), confidence=0.9)
    p = kg.add_node("Python", "tecnologia", np.zeros(4),
                    confidence=0.95, aliases=["linguaggio python"])
    kg.add_edge(f, p, "written_in", weight=0.9, confidence=0.9)
    kg.add_edge(p, "Python", "is_a", weight=0.0, confidence=0.0)  # no-op guard
    return kg


def test_retrieve_legacy_empty_entities():
    assert retrieval.retrieve([]) == []


def test_retrieve_legacy_basic():
    edges = [
        {"id": "e1", "source": "Flask", "relation": "written_in",
         "target": "Python", "confidence": 0.9, "kg": ["kg1"]},
        {"id": "e2", "source": "Flask", "relation": "is_a",
         "target": "Python", "confidence": 0.2, "kg": ["kg2"]},
    ]
    out = retrieval.retrieve(["Flask"], kg_edges=edges)
    # soglia minima 0.5 esclude l'edge a conf 0.2
    assert len(out) == 1
    assert out[0]["relation"] == "written_in"


def test_retrieve_legacy_deterministic_order():
    edges = [
        {"id": "e1", "source": "A", "relation": "r1", "target": "B", "confidence": 0.7},
        {"id": "e2", "source": "A", "relation": "r2", "target": "B", "confidence": 0.9},
    ]
    out1 = retrieval.retrieve(["A"], kg_edges=edges)
    out2 = retrieval.retrieve(["A"], kg_edges=list(reversed(edges)))
    assert [e["claim_id"] for e in out1] == [e["claim_id"] for e in out2]


def test_retrieve_from_kg_alias_resolution():
    kg = _kg()
    ev = retrieval.retrieve_from_kg(kg, ["linguaggio python"])
    # alias -> nodo Python; recupera l'edge written_in incidente
    assert len(ev) >= 1
    assert all(isinstance(e, Evidence) for e in ev)


def test_retrieve_from_kg_relation_filter():
    kg = _kg()
    ev = retrieval.retrieve_from_kg(kg, ["Flask"], relations=["written_in"])
    assert all(e.relation == "written_in" for e in ev)


def test_retrieve_from_kg_no_mutation():
    kg = _kg()
    n0, e0 = len(kg.nodes), len(kg.edges)
    retrieval.retrieve_from_kg(kg, ["Flask"])
    assert len(kg.nodes) == n0 and len(kg.edges) == e0


def test_retrieve_from_kg_node_facts():
    kg = EnhancedKnowledgeGraph()
    kg.set_write_guard(lambda: True)
    kg.add_node("Eco", "prodotto", np.zeros(4),
                description="Sistema a basso costo", confidence=0.8)
    ev = retrieval.retrieve_from_kg(kg, ["Eco"])
    assert any(e.origin == "kg_node" and "Sistema a basso costo" in e.target
               for e in ev)


def test_retrieve_from_kg_obsolete_excluded_today():
    kg = _kg()
    # coppia dedicata con relation VALIDA (add_edge richiede node-id,
    # relazione dal taxonomo: "depends_on"); niente labels nel write.
    sid = kg.add_node("Debian", "sistema", np.zeros(4), confidence=0.8)
    tid = kg.add_node("Vecchio driver", "driver", np.zeros(4), confidence=0.8)
    kg.add_edge(sid, tid, "depends_on", weight=0.6, confidence=0.7)
    for e in kg.edges:
        if e.relation_type == "depends_on":
            e.obsolete = True
    ev_today = retrieval.retrieve_from_kg(kg, ["Debian"])
    assert all(e.relation != "depends_on" for e in ev_today)
    ev_hist = retrieval.retrieve_from_kg(kg, ["Debian"], include_obsolete=True)
    assert any(e.relation == "depends_on" for e in ev_hist)


def test_retrieve_from_kg_deterministic():
    kg = _kg()
    a = retrieval.retrieve_from_kg(kg, ["Flask"])
    b = retrieval.retrieve_from_kg(kg, ["Flask"])
    assert [e.claim_id for e in a] == [e.claim_id for e in b]


def test_retrieve_from_kg_provenance_present():
    kg = _kg()
    ev = retrieval.retrieve_from_kg(kg, ["Flask"])
    for e in ev:
        assert e.provenance  # claim -> evidence -> KG


def test_retrieve_from_kg_min_confidence():
    kg = _kg()
    ev = retrieval.retrieve_from_kg(kg, ["Flask"], min_confidence=0.99)
    assert len(ev) == 0