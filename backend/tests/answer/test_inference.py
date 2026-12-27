"""R12 — inference: transitivita SAGGIA (stessa relazione), conflitti KAE,
percorsi multi-hop bounded, deterministici (spec R12 §13-15, §45)."""

from core.answer import inference
from core.answer.models import Evidence


def _ev(cid, s, rel, t, conf):
    return Evidence(claim_id=cid, source=s, relation=rel, target=t,
                    confidence=conf, provenance=[cid])


def test_transitive_same_relation():
    edges = [
        _ev("a", "Python", "is_a", "Linguaggio", 0.95),
        _ev("b", "Linguaggio", "is_a", "Concetto", 0.9),
    ]
    out = inference.transitive_closure(edges)
    assert len(out) == 1
    d = out[0]
    assert d.source == "Python"
    assert d.relation == "is_a"
    assert d.target == "Concetto"
    assert d.origin == "derived_transitive"
    # contratto originale: min(0.95, 0.9) * 0.9 = 0.81
    assert abs(d.confidence - 0.81) < 1e-6
    assert set(d.provenance) == {"a", "b"}


def test_transitive_no_mixed_relations():
    # A part_of B + B is_a C: NON compone (relazioni diverse) -> nessun derive
    edges = [
        _ev("a", "A", "part_of", "B", 0.9),
        _ev("b", "B", "is_a", "C", 0.9),
    ]
    assert inference.transitive_closure(edges) == []


def test_transitive_non_transitive_relation_safe():
    # "supports" non e transitiva nel taxonomo
    edges = [
        _ev("a", "A", "supports", "B", 0.9),
        _ev("b", "B", "supports", "C", 0.9),
    ]
    assert inference.transitive_closure(edges) == []


def test_transitive_bounds_hops():
    edges = []
    for i in range(6):
        edges.append(_ev("e%d" % i, "N%d" % i, "part_of", "N%d" % (i + 1), 0.8))
    out = inference.transitive_closure(edges, max_hops=2)
    for d in out:
        assert len(d.provenance) <= 3  # <= max_hops + 1 claim nel path


def test_detect_conflict_same_source_relation_diff_targets():
    edges = [
        _ev("a", "Studi", "supports", "Dato A", 0.9),
        _ev("b", "Studi", "supports", "Dato B", 0.9),
    ]
    out = inference.detect_conflicts(edges)
    assert len(out) == 1
    c = out[0]
    assert c.relation == "CONTRADICTION"
    assert c.origin == "conflict"
    assert set(c.provenance) == {"a", "b"}


def test_detect_conflict_same_pair_same_relation_not_conflict():
    # stesso (source, relation, target) duplicate non e contraddizione
    edges = [
        _ev("a", "X", "supports", "Y", 0.9),
        _ev("b", "X", "supports", "Y", 0.9),
    ]
    assert inference.detect_conflicts(edges) == []


def test_detect_conflict_evidential():
    edges = [
        _ev("a", "Studi", "evidence_for", "Dato A", 0.8),
        _ev("b", "Studi", "evidence_against", "Dato A", 0.7),
    ]
    out = inference.detect_conflicts(edges)
    assert any(c.origin == "conflict" for c in out)


def test_derive_paths_multihop():
    edges = [
        _ev("a", "Flask", "written_in", "Python", 0.9),
        _ev("b", "Python", "is_a", "Linguaggio", 0.95),
    ]
    paths = inference.derive_paths(edges, start_entities=["Flask"])
    assert any(p.origin == "multihop" for p in paths)
    hop = [p for p in paths if p.origin == "multihop"][0]
    assert len(hop.provenance) == 2
    assert set(hop.provenance) == {"a", "b"}


def test_derive_paths_no_single_edge():
    edges = [_ev("a", "Flask", "written_in", "Python", 0.9)]
    paths = inference.derive_paths(edges, start_entities=["Flask"])
    assert all(p.origin != "multihop" for p in paths)


def test_derive_paths_bounded_by_branching():
    edges = []
    for i in range(6):
        edges.append(_ev("e%d" % i, "A", "related", "T%d" % i, 0.9))
    paths = inference.derive_paths(edges, start_entities=["A"], max_branching=2)
    expected_roots = {"T0", "T1"}
    assert all(p.target in expected_roots for p in paths)


def test_infer_pipeline_structure():
    edges = [
        _ev("a", "Python", "is_a", "Linguaggio", 0.95),
        _ev("b", "Linguaggio", "is_a", "Concetto", 0.9),
        _ev("c", "Studi", "supports", "Dato A", 0.9),
        _ev("d", "Studi", "supports", "Dato B", 0.9),
    ]
    out = inference.infer(edges)
    assert set(out) == {"derived", "conflicts", "paths"}
    assert any(e.origin == "derived_transitive" for e in out["derived"])
    assert len(out["conflicts"]) == 1


def test_infer_never_mutates_input():
    edges = [
        _ev("a", "Python", "is_a", "Linguaggio", 0.95),
        _ev("b", "Linguaggio", "is_a", "Concetto", 0.9),
    ]
    snapshot = [e.claim_id for e in edges]
    inference.infer(edges)
    assert [e.claim_id for e in edges] == snapshot