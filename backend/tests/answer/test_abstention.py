"""R12 — abstention: 8 ragioni esplicite, soglie canoniche, classi di
confidenza (spec R12 I03 e §18)."""

from core.answer import abstention
from core.answer.models import AbstentionReason, Claim


def _cl(cid, ctype="FACT", conf=0.8, verified=True):
    return Claim(id=cid, statement="S r T", type=ctype, confidence=conf,
                 evidence=[cid], provenance=[cid],
                 verification="VERIFIED" if verified else "UNSUPPORTED")


def test_no_reasons_when_fully_supported():
    claims = [_cl("c1")]
    r = abstention.evaluate(
        intent="factual", assembled_count=3, unresolved_entities=[],
        conflicts=[], claims=claims, paths_count=0,
        grounding=1.0, confidence=0.9,
    )
    assert r["abstain"] is False
    assert r["reasons"] == []


def test_insufficient_evidence():
    r = abstention.evaluate(intent="factual", assembled_count=0,
                            claims=[])
    assert AbstentionReason.INSUFFICIENT_EVIDENCE.value in r["reasons"]
    assert r["abstain"] is True


def test_ambiguous_entity():
    r = abstention.evaluate(intent="factual", assembled_count=1,
                            unresolved_entities=["zzz"], claims=[_cl("c1")],
                            grounding=1.0, confidence=0.9)
    assert AbstentionReason.AMBIGUOUS_ENTITY.value in r["reasons"]


def test_conflicting_evidence_non_compare_intent():
    r = abstention.evaluate(intent="factual", assembled_count=2,
                            conflicts=[{"id": "x"}], claims=[_cl("c1")],
                            grounding=1.0, confidence=0.9)
    assert AbstentionReason.CONFLICTING_EVIDENCE.value in r["reasons"]
    assert r["abstain"] is True


def test_conflict_intent_not_abstain():
    r = abstention.evaluate(intent="contradiction", assembled_count=2,
                            conflicts=[{"id": "x"}], claims=[_cl("c1", ctype="CONTRADICTION")],
                            grounding=1.0, confidence=0.9)
    assert AbstentionReason.CONFLICTING_EVIDENCE.value not in r["reasons"]
    assert r["abstain"] is False


def test_invalid_derivation():
    claims = [_cl("c1", ctype="DERIVED_FACT", verified=False)]
    r = abstention.evaluate(intent="factual", assembled_count=2,
                            claims=claims, grounding=1.0, confidence=0.9)
    assert AbstentionReason.INVALID_DERIVATION.value in r["reasons"]


def test_unknown_reason():
    r = abstention.evaluate(intent="unknown", assembled_count=0, claims=[])
    assert AbstentionReason.UNKNOWN.value in r["reasons"]


def test_inference_limit_on_multihop():
    r = abstention.evaluate(intent="multi_hop", assembled_count=2,
                            claims=[], paths_count=0, grounding=1.0,
                            confidence=0.9)
    assert AbstentionReason.INFERENCE_LIMIT.value in r["reasons"]


def test_low_grounding():
    r = abstention.evaluate(intent="factual", assembled_count=2,
                            claims=[_cl("c1")], grounding=0.3,
                            confidence=0.9)
    assert AbstentionReason.LOW_GROUNDING.value in r["reasons"]


def test_low_confidence():
    r = abstention.evaluate(intent="factual", assembled_count=2,
                            claims=[_cl("c1", conf=0.1)],
                            grounding=1.0, confidence=0.1)
    assert AbstentionReason.LOW_CONFIDENCE.value in r["reasons"]
    assert r["abstain"] is True


def test_confidence_class_thresholds():
    assert abstention.confidence_class(0.90) == "HIGH_CONFIDENCE"
    assert abstention.confidence_class(0.55) == "MEDIUM_CONFIDENCE"
    assert abstention.confidence_class(0.20) == "LOW_CONFIDENCE"
    assert abstention.confidence_class(0.05) == "EXPLORATORY"


def test_reason_order_is_fixed():
    r = abstention.evaluate(intent="unknown", assembled_count=0,
                            unresolved_entities=[], conflicts=[], claims=[],
                            paths_count=0, grounding=0.3, confidence=0.0)
    assert r["reasons"] == [
        "insufficient_evidence", "unknown", "low_grounding", "low_confidence",
    ]


def test_evaluate_deterministic():
    args = dict(intent="factual", assembled_count=1, unresolved_entities=[],
                conflicts=[], claims=[_cl("c1")], paths_count=0,
                grounding=1.0, confidence=0.9)
    assert abstention.evaluate(**args) == abstention.evaluate(**args)