"""R12 — composer: riordina/aggrega, MAI inventa fatti; template fissi,
determinismo, provenance (spec R12 §23)."""

from core.answer import composer
from core.answer.models import (
    AnswerStatus,
    Claim,
    Evidence,
    PipelineResult,
)


def _resolved_result(**over):
    base = dict(
        question="q", normalized="q", intent="factual", answer_mode="direct",
        query_id="qqq", plan_id="ppp",
    )
    base.update(over)
    return PipelineResult(**base)


def _ev(cid, s="A", rel="r", t="B", prov=None):
    return Evidence(claim_id=cid, source=s, relation=rel, target=t,
                    confidence=0.9, provenance=prov or [cid])


def _cl(cid, statement, ctype="FACT", verified=True, prov=None):
    return Claim(id=cid, statement=statement, type=ctype, confidence=0.9,
                 evidence=[cid], provenance=prov or [cid],
                 verification="VERIFIED" if verified else "UNSUPPORTED")


def test_unknown_template():
    r = _resolved_result()
    r.status = AnswerStatus.UNKNOWN.value
    r.abstention = {"reasons": ["insufficient_evidence"], "explanation": "x"}
    out = composer.compose(r)
    assert "Non esiste evidenza sufficiente" in out
    assert "insufficient_evidence" in out


def test_conflicting_template():
    r = _resolved_result(answer_mode="comparative")
    r.status = AnswerStatus.CONFLICTING.value
    r.conflicts = [
        _ev("c1", "Studi", "CONTRADICTION", "Dato A vs Dato B",
            prov=["f1", "f2"]),
    ]
    out = composer.compose(r)
    assert "contraddizione" in out.lower()
    assert "Studi" in out
    assert "f1" in out and "f2" in out  # provenance presente nel testo


def test_verified_direct_dedup():
    r = _resolved_result()
    r.status = AnswerStatus.VERIFIED.value
    r.claims = [
        _cl("c1", "Flask written_in Python"),
        _cl("c2", "Flask written_in Python"),  # dup (roles diversi)
        _cl("c3", "Python is_a Linguaggio"),
    ]
    r.assembled = [_ev("c1"), _ev("c2"), _ev("c3")]
    out = composer.compose(r)
    assert out.count("Flask written_in Python") == 1
    assert "Risposta:" in out


def test_verified_causal_headline():
    r = _resolved_result(answer_mode="causal")
    r.status = AnswerStatus.VERIFIED.value
    r.claims = [_cl("c1", "Alimentazione causes Energia", ctype="CAUSE")]
    r.assembled = [_ev("c1")]
    assert "Relazione causale determinata" in composer.compose(r)


def test_verified_procedural_numbered():
    r = _resolved_result(answer_mode="procedural")
    r.status = AnswerStatus.VERIFIED.value
    r.claims = [_cl("c1", "Step A"), _cl("c2", "Step B")]
    r.assembled = [_ev("c1"), _ev("c2")]
    out = composer.compose(r)
    assert "1) Step A" in out and "2) Step B" in out


def test_no_verified_claims_yields_abstention_text():
    r = _resolved_result()
    r.status = AnswerStatus.VERIFIED.value
    r.claims = [_cl("c1", "X", verified=False)]
    r.assembled = [_ev("c1")]
    out = composer.compose(r)
    assert "Non esiste evidenza sufficiente" in out


def test_composer_never_generates_sentence():
    r = _resolved_result()
    r.status = AnswerStatus.VERIFIED.value
    r.claims = [_cl("c1", "A written_in B")]
    r.assembled = [_ev("c1")]
    out = composer.compose(r)
    assert "Risposta: A written_in B" == out


def test_composer_deterministic():
    def build():
        r = _resolved_result()
        r.status = AnswerStatus.VERIFIED.value
        r.claims = [_cl("c1", "B is_a C"), _cl("c2", "A written_in B")]
        r.assembled = [_ev("c1"), _ev("c2")]
        return composer.compose(r)
    assert build() == build()