"""Gap D5: the concept engine writes no node on its own.

A concept enters the Knowledge Graph only as an endpoint of a relation that the
acquisition engine validated and consolidated. A negated or hedged sentence
yields no relation, so it can admit no concept ("Il Quorbit non è scritto in
Java" must not make Java a node).
"""
from __future__ import annotations

import ast

import core.concept_learning_engine as cle_module
from tests.test_concept_learning_promotion_integrity import _engine


class _RecordingAcquisition:
    """Acquisition double: records every write request, consolidates on validate."""

    def __init__(self, kg):
        self.kg = kg
        self.nodes_written = []
        self.submitted = []

    def ingest_node(self, **kw):  # must never be called
        self.nodes_written.append(kw.get("label"))
        return "n"

    def submit_candidate(self, subj, pred, obj, **kw):
        self.submitted.append((subj, pred, obj, kw.get("evidence")))
        return type("C", (), {"id": f"c{len(self.submitted)}"})()

    def validate_candidate(self, cid):
        subj, _pred, obj, _ev = self.submitted[int(cid[1:]) - 1]
        self.kg.add(subj)
        self.kg.add(obj)
        return "validated"


class _KG:
    def __init__(self, labels=()):
        self.labels = {l.lower(): l for l in labels}

    def add(self, label):
        self.labels.setdefault(label.lower(), label)

    def find_node(self, label):
        return self.labels.get((label or "").strip().lower())


def _run(text, kg_labels=()):
    eng = _engine()
    kg = _KG(kg_labels)
    acq = _RecordingAcquisition(kg)
    eng._acquisition = acq
    result = eng.process_text(text, source_id="file:t.txt", knowledge_graph=kg)
    return result, acq, kg


def test_no_direct_node_write_in_the_engine_source():
    tree = ast.parse(open(cle_module.__file__, encoding="utf-8").read())
    calls = [n.func.attr for n in ast.walk(tree)
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    assert "ingest_node" not in calls


def test_an_entity_with_no_relation_is_not_written():
    result, acq, kg = _run("Il documento cita Kotlin. Poi parla di Kotlin ancora.")
    assert acq.nodes_written == []
    assert kg.find_node("Kotlin") is None
    assert result.kg_nodes == 0


def test_a_negated_sentence_yields_no_relation_and_no_node():
    result, acq, kg = _run("Il Quorbit non usa Java. Il team ama Java.")
    assert all("Java" not in (s + " " + o) for s, _p, o, _e in acq.submitted)
    assert kg.find_node("Java") is None
    assert acq.nodes_written == []


def test_a_hedged_sentence_yields_no_relation():
    _r, acq, _kg = _run("Forse la Terra è piatta.")
    assert acq.submitted == []


def test_a_validated_relation_creates_its_endpoints_through_the_kae():
    result, acq, kg = _run("Il Python ha una sintassi chiara.", kg_labels=("Python",))
    assert acq.nodes_written == []
    assert acq.submitted, "the affirmative relation must reach the KAE"
    subj, _pred, obj, ev = acq.submitted[0]
    assert ev and "sintassi" in ev[0]
    assert kg.find_node(obj) is not None
    assert result.kg_edges >= 1
    # Python already existed: it is not counted as a node created here.
    assert result.kg_nodes == 1, (subj, obj)


def test_relation_frames_refuse_negated_and_hedged_sentences():
    eng = _engine()
    for text in ("Il Quorbit non usa Java.", "Quorbit non ha un compilatore.",
                 "Forse la Terra è piatta.", "Se il Quorbit usa Java, allora è lento."):
        assert eng._extract_relations_from_sentences([text], []) == [], text
    got = eng._extract_relations_from_sentences(["Il Quorbit usa Java."], [])
    assert [(r["subject"], r["predicate"], r["object"]) for r in got] == [("Quorbit", "uses", "Java")]
