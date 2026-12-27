"""R12 — Grounding / Relevance (spec §15-16, R12-I01).

Grounding = rapporto claim verificati / totale; hallucination_risk = 1-grounding.
Un claim e VERIFIED solo se TUTTE le sue fonti esistono nell'indice evidence
(verifier). Il semantic_similarity del breakdown 9-segnale segue lo stesso
principio: adesione della risposta alle evidenze. Nessun IO.
"""

from core.answer import verifier
from core.answer.models import Claim, Evidence
from core.answer.orchestrator import answer_sync


def _ev(cid, conf=0.8, origin="kg_edge"):
    return Evidence(claim_id=cid, source="S", relation="r", target="T",
                    confidence=conf, origin=origin, provenance=[cid])


def test_grounding_full_when_all_supported():
    claims = [Claim(id="c1", statement="S r T", type="FACT",
                    confidence=0.8, evidence=["e1"])]
    evidence = [_ev("e1")]
    report = verifier.verify_claims(claims, evidence)
    assert report["grounding"] == 1.0
    assert report["hallucination_risk"] == 0.0
    assert report["verified"] == 1


def test_grounding_zero_when_source_missing():
    claims = [Claim(id="c1", statement="S r T", type="FACT",
                    confidence=0.8, evidence=["e_missing"])]
    evidence = [_ev("e1")]
    report = verifier.verify_claims(claims, evidence)
    assert report["grounding"] == 0.0
    assert report["hallucination_risk"] == 1.0
    assert report["unsupported"] == 1
    assert claims[0].verification == "UNSUPPORTED"


def test_derived_grounded_only_with_all_parents():
    # DERIVED_FACT: richiede che TUTTI i padri della catena esistano.
    d_child = Claim(id="d1", statement="A part_of C", type="DERIVED_FACT",
                    confidence=0.81, provenance=["e1", "e2"])
    full = verifier.verify_claims([d_child], [_ev("e1"), _ev("e2")])
    assert full["grounding"] == 1.0
    d_orphan = Claim(id="d1", statement="A part_of C", type="DERIVED_FACT",
                     confidence=0.81, provenance=["e1", "missing"])
    partial = verifier.verify_claims([d_orphan], [_ev("e1"), _ev("e2")])
    assert partial["grounding"] == 0.0


def test_answer_engine_grounding_reported(sample_kg):
    r = answer_sync("cos'è la Ultimate Raspberry?", kg=sample_kg)
    # claim tutti verificati: grounding pieno, hallucination_risk zero.
    assert r.verification["grounding"] == 1.0
    assert r.verification["hallucination_risk"] == 0.0
    # semantic_similarity (nono-segnale): adesione della risposta.
    assert r.confidence_9_signal["semantic_similarity"] == 1.0


def test_unknown_has_zero_grounding(sample_kg):
    r = answer_sync("che cos'è il quasiconcetto inesistente?", kg=sample_kg)
    assert r.verification["grounding"] == 0.0
    assert r.verification["hallucination_risk"] == 1.0
    assert r.confidence_9_signal["context_coverage"] == 0.0