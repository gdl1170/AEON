"""R12 — verifier: grounding e hallucination_risk (claim -> evidence -> KG),
verdicti strutturali (spec R12 §16)."""

from core.answer import verifier
from core.answer.models import Claim, Evidence


def _ev(cid, prov=None):
    return Evidence(claim_id=cid, source="S", relation="r", target="T",
                    confidence=0.8, provenance=prov or [cid])


def _cl(cid, ctype, conf=0.8, ev=None, prov=None):
    return Claim(id=cid, statement="S r T", type=ctype, confidence=conf,
                 evidence=ev or [cid], provenance=prov or ev or [cid])


def test_verify_empty():
    r = verifier.verify_claims([], [])
    assert r["grounding"] == 0.0
    assert r["verified"] == 0
    assert r["total_claims"] == 0


def test_fact_verified_with_evidence():
    ev = [_ev("e1")]
    claims_list = [_cl("c1", "FACT", ev=["e1"])]
    r = verifier.verify_claims(claims_list, ev)
    assert r["verified"] == 1
    assert r["grounding"] == 1.0
    assert r["hallucination_risk"] == 0.0


def test_fact_unsupported_without_evidence():
    ev = [_ev("e1")]
    claims_list = [_cl("c1", "FACT", ev=["missing"])]
    r = verifier.verify_claims(claims_list, ev)
    assert r["unsupported"] == 1
    assert r["hallucination_risk"] == 1.0


def test_derived_fact_requires_all_parents():
    ev = [_ev("a"), _ev("b")]
    claims_list = [_cl("c1", "DERIVED_FACT", prov=["a", "b"])]
    r = verifier.verify_claims(claims_list, ev)
    assert r["verified"] == 1
    # togliamo un padre -> la catena e invalida
    r2 = verifier.verify_claims(claims_list, ev[:1])
    assert r2["unsupported"] == 1


def test_conflict_verified_when_parents_exist():
    ev = [_ev("a"), _ev("b")]
    claims_list = [_cl("c1", "CONTRADICTION", prov=["a", "b"])]
    r = verifier.verify_claims(claims_list, ev)
    assert r["verified"] == 1


def test_confidence_floor():
    ev = [_ev("e1")]
    claims_list = [_cl("c1", "FACT", conf=0.05, ev=["e1"])]
    r = verifier.verify_claims(claims_list, ev, floors={"FACT": 0.1})
    assert r["unsupported"] == 1


def test_mixed_grounding():
    ev = [_ev("e1"), _ev("e2")]
    claims_list = [
        _cl("c1", "FACT", ev=["e1"]),
        _cl("c2", "FACT", ev=["e2"]),
        _cl("c3", "FACT", ev=["missing"]),
    ]
    r = verifier.verify_claims(claims_list, ev)
    assert r["grounding"] == round(2 / 3, 4)
    assert r["hallucination_risk"] == round(1 - 2 / 3, 4)


def test_per_claim_verdicts():
    ev = [_ev("e1")]
    claims_list = [_cl("c1", "FACT", ev=["e1"]), _cl("c2", "FACT", ev=["x"])]
    r = verifier.verify_claims(claims_list, ev)
    verdicts = {p["claim_id"]: p["verdict"] for p in r["per_claim"]}
    assert verdicts == {"c1": "VERIFIED", "c2": "UNSUPPORTED"}
    assert claims_list[0].verification == "VERIFIED"
    assert claims_list[1].verification == "UNSUPPORTED"


def test_verify_deterministic():
    ev = [_ev("e1"), _ev("e2")]
    claims_list = [_cl("c1", "FACT", ev=["e1"]), _cl("c2", "DERIVED_FACT", prov=["e1", "e2"])]
    a = verifier.verify_claims(claims_list, ev)
    b = verifier.verify_claims(list(reversed(claims_list)), list(reversed(ev)))
    assert a["verified"] == b["verified"]
    assert a["grounding"] == b["grounding"]