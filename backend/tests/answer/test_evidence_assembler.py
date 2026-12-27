"""R12 — evidence assembly: dedup, cap, ordering deterministico
(spec R12 §11)."""

from core.answer import evidence_assembly
from core.answer.models import Evidence, MAX_EVIDENCE


def _ev(cid, conf, src="S", rel="R", tgt="T"):
    return Evidence(
        claim_id=cid, source=src, relation=rel, target=tgt,
        confidence=conf, provenance=[cid],
    )


def test_assemble_legacy_empty():
    assert evidence_assembly.assemble([]) == []


def test_assemble_legacy_ordered():
    items = [
        {"claim_id": "a", "confidence": 0.4, "source": "s", "relation": "r", "target": "t"},
        {"claim_id": "b", "confidence": 0.9, "source": "s", "relation": "r", "target": "t"},
    ]
    out = evidence_assembly.assemble(items, max_evidence=1)
    assert out and out[0]["claim_id"] == "b"


def test_assemble_legacy_cap():
    items = [{"claim_id": "e%d" % i, "confidence": 0.5, "source": "s",
              "relation": "r", "target": "t"} for i in range(50)]
    out = evidence_assembly.assemble(items, max_evidence=8)
    assert len(out) == 8


def test_max_evidence_constant():
    assert MAX_EVIDENCE == 8


def test_assemble_evidence_dedup():
    evs = [_ev("e1", 0.8), _ev("e1", 0.6), _ev("e2", 0.7)]
    out = evidence_assembly.assemble_evidence(evs)
    ids = [e.claim_id for e in out]
    assert ids.count("e1") == 1


def test_assemble_evidence_ordered_and_capped():
    evs = [_ev("e%d" % i, float(i) % 9 / 10 + 0.05, src="src%d" % (i % 3))
           for i in range(30)]
    out = evidence_assembly.assemble_evidence(evs, max_evidence=8)
    assert len(out) == 8
    confs = [e.confidence for e in out]
    assert confs == sorted(confs, reverse=True)


def test_assemble_evidence_deterministic():
    evs = [_ev("e1", 0.7), _ev("e2", 0.8), _ev("e3", 0.6)]
    a = [e.claim_id for e in evidence_assembly.assemble_evidence(evs)]
    b = [e.claim_id for e in evidence_assembly.assemble_evidence(list(reversed(evs)))]
    assert a == b


def test_select_top():
    evs = [_ev("a", 0.3), _ev("b", 0.9), _ev("c", 0.6)]
    top = evidence_assembly.select_top(evs, n=2)
    assert [e.claim_id for e in top] == ["b", "c"]