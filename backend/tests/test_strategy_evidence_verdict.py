"""Evolution Task A: evidence-based comparison verdict.

Verifies that a StrategyComparison verdict is driven by REAL evidence-backed
outcome assessment — the shared entity/relation certainty + producer
confidence + support strands — NOT by response length (verbosity).

Also verifies the comparison record carries enough context to explain:
what was produced, why it was/wasn't supported, which evidence, who won, why.
"""

from core.strategy_comparison import StrategyComparison, StrategyOutcome


def _mk(event_id, strategy,
        confidence_after=0.5,
        entity_match_certainty=None, relation_match_certainty=None,
        supporting_evidence=None, knowledge_gaps=None,
        conclusion="answer", quality=None):
    return StrategyOutcome(
        event_id=event_id,
        strategy=strategy,
        reasoning_path=[],
        outcome=conclusion,
        confidence_before=0.5,
        confidence_after=confidence_after,
        error_before=0.2,
        error_after=0.2,
        doubt_before=0.3,
        doubt_after=0.3,
        quality=(quality if quality is not None else min(1.0, len(conclusion) / 200.0)),
        supporting_evidence=list(supporting_evidence) if supporting_evidence else None,
        knowledge_gaps=list(knowledge_gaps) if knowledge_gaps else None,
        strategy_confidence=confidence_after,
        entity_match_certainty=entity_match_certainty,
        relation_match_certainty=relation_match_certainty,
        evidence_units=(
            [{"text": "relazione: X -> Y", "confidence": 0.9}]
            if relation_match_certainty else (
                [{"text": "X e un ente", "confidence": entity_match_certainty}]
                if entity_match_certainty else None
            )
        ),
    )


def test_verbosity_alone_does_not_win():
    """A longer, unsupported answer must NOT beat a shorter, evidence-backed one."""
    # S0: long, verbose conclusion, but NO supporting evidence, NO certainty, low conf
    s0 = _mk("e0", "REASONING_ENGINE",
             confidence_after=0.3, conclusion="A" * 500, quality=1.0)
    # S1: short, but strong relation certainty + high confidence
    s1 = _mk("e1", "MEMORY_DEDUCTION",
             confidence_after=0.9, relation_match_certainty=0.9,
             conclusion="X -> Y", quality=0.05, supporting_evidence=["mem"])

    comp = StrategyComparison(query_id="q1", primary=s0, alternative=s1)
    # verd often "S1_better" (evidence-backed) even though S0 is far longer
    assert comp.verdict == "S1_better"
    assert comp.evidence_assessment["primary_supported"] is False


def test_relationally_supported_beats_unsupported():
    s0 = _mk("e0", "REASONING_ENGINE", relation_match_certainty=0.85,
             confidence_after=0.8, supporting_evidence=["rel"])
    s1 = _mk("e1", "MEMORY_DEDUCTION", confidence_after=0.5)
    comp = StrategyComparison(query_id="q2", primary=s0, alternative=s1)
    assert comp.verdict == "S0_better"


def test_symmetric_inconclusive_when_no_evidence():
    s0 = _mk("e0", "REASONING_ENGINE", confidence_after=0.5)
    s1 = _mk("e1", "MEMORY_DEDUCTION", confidence_after=0.5)
    comp = StrategyComparison(query_id="q3", primary=s0, alternative=s1)
    assert comp.verdict == "inconclusive"


def test_record_is_self_explanatory():
    s0 = _mk("e0", "REASONING_ENGINE", relation_match_certainty=0.8,
             confidence_after=0.7, supporting_evidence=["r1"])
    s1 = _mk("e1", "MEMORY_DEDUCTION", confidence_after=0.4)
    comp = StrategyComparison(query_id="q4", primary=s0, alternative=s1)
    d = comp.to_dict()

    # explains what was produced (outcomes + premises + evidence units)
    assert d["primary"]["strategy"] == "REASONING_ENGINE"
    assert d["primary"]["evidence_units"] is not None
    # why it was considered supported/unupported
    a_p = d["evidence_assessment"]["primary_assessment"]["assessment"]
    assert isinstance(a_p, str)
    assert a_p != "no_evidence"
    # which evidence
    assert d["evidence_assessment"]["primary_assessment"]["evidence"]["relation_match_certainty"] > 0
    # who won
    assert d["verdict"] == "S0_better"
    assert d["evidence_assessment"]["winner"] == "primary"
    # why
    assert isinstance(d["evidence_assessment"]["reason"], str)
    # verbosity no longer the verdict authority; kept as diagnostic only
    assert "legacy_verbosity_score" in d
    assert isinstance(d["legacy_verbosity_score"], float)
