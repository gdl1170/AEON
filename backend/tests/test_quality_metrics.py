import time

from core.state_manager import get_state
from models.state import OutputQualityMetric


def test_output_quality_metric_dataclass():
    m = OutputQualityMetric(
        timestamp=time.time(),
        question_hash="abc123",
        response_length=100,
        confidence_score=0.85,
        doubt_score=0.15,
        num_neurons_activated=5,
        num_sources_used=3,
        response_time_ms=245.0,
    )
    assert m.question_hash == "abc123"
    assert m.confidence_score == 0.85
    assert m.user_satisfaction is None


def test_output_quality_metric_with_satisfaction():
    m = OutputQualityMetric(
        timestamp=time.time(),
        question_hash="abc123",
        response_length=100,
        confidence_score=0.85,
        doubt_score=0.15,
        num_neurons_activated=5,
        num_sources_used=3,
        response_time_ms=245.0,
        user_satisfaction=0.9,
    )
    assert m.user_satisfaction == 0.9


def test_system_state_quality_history():
    gs = get_state()
    initial_len = len(gs.state.output_quality_history)
    gs.state.output_quality_history.append(
        OutputQualityMetric(
            timestamp=time.time(),
            question_hash="test",
            response_length=50,
            confidence_score=0.7,
            doubt_score=0.3,
            num_neurons_activated=3,
            num_sources_used=1,
            response_time_ms=100.0,
        )
    )
    assert len(gs.state.output_quality_history) == initial_len + 1
