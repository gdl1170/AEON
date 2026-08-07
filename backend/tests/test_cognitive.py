import numpy as np

from core.cognitive_engine import CognitiveEngine, _get_sentence_model


def _expected_dims() -> int:
    return 384 if _get_sentence_model() else 64


def test_engine_initialization():
    e = CognitiveEngine(n_neurons=10, n_dims=32)
    assert len(e.neurons) == 10
    assert e.n_dims == _expected_dims()
    for n in e.neurons.values():
        assert n.internal_state.shape == (_expected_dims(),)


def test_embed_text():
    e = CognitiveEngine(5)
    emb = e.embed_text("hello world")
    assert emb.shape == (_expected_dims(),)
    assert np.linalg.norm(emb) > 0


def test_embed_text_empty():
    e = CognitiveEngine(5)
    emb = e.embed_text("")
    assert emb.shape == (_expected_dims(),)


def test_embed_text_max_tokens():
    e = CognitiveEngine(5)
    text = "word " * 5000
    emb = e.embed_text(text)
    assert emb.shape == (_expected_dims(),)


def test_embed_text_deterministic():
    e = CognitiveEngine(5)
    a = e.embed_text("deterministic test")
    b = e.embed_text("deterministic test")
    assert np.allclose(a, b)


def test_process_question():
    e = CognitiveEngine(5)
    emb = e.embed_text("test")
    out = e.process_question(emb)
    assert out.shape == (_expected_dims(),)


def test_generate_response():
    e = CognitiveEngine(5)
    from models.state import QuestionAnalysis
    emb = e.embed_text("what is ai")
    processed = e.process_question(emb)
    analysis = QuestionAnalysis.from_text("what is ai", emb)
    answer, confidence, doubt = e.generate_response(processed, analysis)
    assert isinstance(answer, str)
    assert len(answer) > 0
    assert 0 <= confidence <= 1
    assert 0 <= doubt <= 1


def test_learn_from_experience():
    e = CognitiveEngine(5)
    n_before = len(e.neurons)
    emb = e.embed_text("new concept to learn")
    e.learn_from_experience(emb, 0.5, 0.6)
    assert len(e.neurons) > n_before


def test_prune_weak_neurons():
    e = CognitiveEngine(10)
    e.prune_weak_neurons(threshold=0.0)
    assert len(e.neurons) >= 8


def test_get_network_graph():
    e = CognitiveEngine(5)
    graph = e.get_network_graph()
    assert "nodes" in graph
    assert "edges" in graph
    assert len(graph["nodes"]) == 5
