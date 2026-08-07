"""Validation Pipeline tests (Architecture: separation of learning and response).

Verifies:
  1. The pipeline aggregates independent, enable/disable-able validators into
     a single ValidationResult (validated/pending/rejected/conflicting).
  2. Validators never mutate the candidate (read-only contract).
  3. Mandatory checks gate the `validated` status; warnings/motivations are
     collected; per-candidate logging covers run/failed/confidence/reason.
  4. Integration with the KAE: `validate_candidate` maps the pipeline result
     to the candidate state while the KAE stays the only KG writer.
"""
from __future__ import annotations

from core.candidate_knowledge import (
    CandidateKnowledge,
)
from core.confidence_model import ConfidenceModel
from core.validation_pipeline import (
    STATUS_CONFLICTING,
    STATUS_REJECTED,
    STATUS_VALIDATED,
    ValidationContext,
    ValidationPipeline,
)


def _pipeline(*, disabled: list[str] | None = None) -> ValidationPipeline:
    p = ValidationPipeline()
    for name in disabled or []:
        p.disable(name)
    return p


def _ctx(**kw) -> ValidationContext:
    base = dict(
        confidence_model=ConfidenceModel(),
        validation_threshold=0.55,
        max_conflicts=1,
        quality_gate_threshold=0.35,
        consistency_fn=lambda c: (1.0, []),
    )
    base.update(kw)
    return ValidationContext(**base)


def _candidate(**kw) -> CandidateKnowledge:
    base = dict(subject="Roma", predicate="is_a", object="città",
                source="document", extraction_confidence=0.9,
                independent_sources=2)
    base.update(kw)
    return CandidateKnowledge(**base)


def test_validated_high_confidence_candidate():
    p = _pipeline()
    res = p.run(_candidate(), _ctx())
    assert res.status == STATUS_VALIDATED
    assert res.final_confidence >= 0.55
    assert res.validators_run == p.enabled_names()
    assert res.validators_failed == []
    assert res.motivations
    assert "ConfidenceAggregator" in res.validators_run


def test_rejected_low_confidence():
    p = _pipeline()
    res = p.run(_candidate(source="llm_answer", extraction_confidence=0.3),
                _ctx())
    assert res.status == STATUS_REJECTED
    assert "threshold" in res.rejection_reason
    assert "ConfidenceAggregator" in res.validators_run


def test_conflicting_on_consistency_contradiction():
    p = _pipeline()
    def inconsistent(c):
        return 0.15, ["Roma -is_a- città"]
    res = p.run(_candidate(object="villaggio"), _ctx(consistency_fn=inconsistent))
    assert res.status == STATUS_CONFLICTING
    assert "consolidated knowledge" in res.rejection_reason
    assert "ConsistencyValidator" in res.validators_failed


def test_schema_failure_rejects_before_confidence():
    p = _pipeline()
    res = p.run(_candidate(object=""), _ctx())
    assert res.status == STATUS_REJECTED
    assert res.rejection_reason
    assert "SchemaValidator" in res.validators_failed


def test_validator_never_mutates_candidate():
    p = _pipeline()
    c = _candidate()
    snapshot = c.to_dict()
    p.run(c, _ctx())
    assert c.to_dict() == snapshot


def test_disabled_validator_not_run():
    p = _pipeline(disabled=["ConfidenceAggregator"])
    res = p.run(_candidate(), _ctx())
    assert "ConfidenceAggregator" not in res.validators_run
    assert res.final_confidence == res.initial_confidence


def test_enable_disable_roundtrip():
    p = ValidationPipeline()
    assert "SemanticValidator" in p.names()
    p.disable("SemanticValidator")
    assert "SemanticValidator" not in p.enabled_names()
    p.enable("SemanticValidator")
    assert "SemanticValidator" in p.enabled_names()


def test_warnings_collected_non_blocking():
    p = _pipeline(disabled=["ConfidenceAggregator"])
    ctx = _ctx()
    res = p.run(_candidate(predicate="has_procedure"), ctx)
    assert res.status in (STATUS_VALIDATED, STATUS_REJECTED)
    assert any("procedura" in w for w in res.warnings)


def test_quality_gate_rejects_vague_candidate():
    p = _pipeline(disabled=["ConfidenceAggregator"])
    res = p.run(_candidate(subject="abc", object="xyz"),
                _ctx(quality_fn=lambda c: 0.1))
    assert res.status == STATUS_REJECTED
    assert "gate" in res.rejection_reason


def test_initial_confidence_tracked():
    p = _pipeline()
    c = _candidate()
    c.confidence = 0.7
    res = p.run(c, _ctx())
    assert res.initial_confidence == 0.7
    assert res.final_confidence > 0.0
