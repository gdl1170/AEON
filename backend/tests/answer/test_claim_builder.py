"""R12 — claims: costruzione claim (FACT/DERIVED_FACT/CAUSE/CONTRADICTION),
nessun fatto inventato, determinismo (spec R12 §5, §13)."""

from core.answer import claims
from core.answer.models import Claim, Evidence


def _ev(cid, s, rel, t, conf, prov=None, origin="kg_edge"):
    return Evidence(claim_id=cid, source=s, relation=rel, target=t,
                    confidence=conf, provenance=prov or [cid], origin=origin)


def test_build_legacy_empty():
    assert claims.build([], [], []) == []


def test_build_legacy_causal_type():
    ev = [_ev("e1", "Energia", "causes", "Movimento", 0.8)]
    out = claims.build([ev[0].to_dict()], [], [])
    assert out[0]["type"] == "CAUSE"


def test_build_legacy_conflict():
    c = _ev("c1", "A", "CONTRADICTION", "B vs C", 0.9, origin="conflict")
    out = claims.build([], [], [c.to_dict()])
    assert out[0]["type"] == claims.CONTRADICTION


def test_build_claims_fact():
    ev = [_ev("e1", "Flask", "written_in", "Python", 0.85)]
    out = claims.build_claims(evidence=ev)
    assert len(out) == 1
    c = out[0]
    assert c.type == claims.FACT
    assert c.statement == "Flask written_in Python"
    assert c.evidence == ["e1"]
    assert c.verification == "UNVERIFIED"


def test_build_claims_cause():
    ev = [_ev("e1", "Alimentazione", "causes", "Energia", 0.8)]
    out = claims.build_claims(evidence=ev)
    assert out[0].type == claims.CAUSE


def test_build_claims_derived():
    d = _ev("derived:x", "Python", "is_a", "Concetto", 0.81, origin="derived_transitive")
    out = claims.build_claims(evidence=[], derived=[d])
    assert len(out) == 1
    assert out[0].type == claims.DERIVED_FACT


def test_build_claims_conflict():
    c = _ev("conflict:x", "Studi", "CONTRADICTION", "Dato A vs Dato B", 0.9,
            origin="conflict")
    out = claims.build_claims(evidence=[], conflicts=[c])
    assert out[0].type == claims.CONTRADICTION


def test_build_claims_multihop_path():
    p = _ev("multihop:a|b", "Flask", "written_in", "Linguaggio", 0.81,
            origin="multihop", prov=["a", "b"])
    out = claims.build_claims(evidence=[], paths=[p])
    assert out[0].type == claims.DERIVED_FACT


def test_build_claims_negation_returns_empty_absent_conflict():
    ev = [_ev("e1", "X", "is_a", "Y", 0.9)]
    assert claims.build_claims(evidence=ev, negation=True) == []


def test_build_claims_negation_keeps_conflict():
    ev = [_ev("e1", "X", "is_a", "Y", 0.9)]
    conflicts = [_ev("c1", "X", "CONTRADICTION", "Y vs notY", 0.9,
                     origin="conflict")]
    out = claims.build_claims(evidence=ev, conflicts=conflicts, negation=True)
    assert any(c.type == claims.CONTRADICTION for c in out)


def test_build_claims_deterministic_order():
    ev = [_ev("e1", "A", "r", "B", 0.6), _ev("e2", "A", "r", "B", 0.9)]
    a = [c.statement for c in claims.build_claims(evidence=ev)]
    b = [c.statement for c in claims.build_claims(evidence=list(reversed(ev)))]
    assert a == b


def test_is_unknown():
    assert claims.is_unknown([]) is True
    assert claims.is_unknown([{"claim": "x"}]) is False