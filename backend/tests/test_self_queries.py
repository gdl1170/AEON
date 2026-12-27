"""Meta-Cognitive Query Detector + Memory Explorer tests.

Self-referential queries must be detected semantically (never by raw
substring), answered exclusively from internal memory, and validated so no
external/web source or invented data leaks into the response.
"""

import time

import numpy as np

from core.cognitive.self_knowledge import (
    SELF_EVOLUTION,
    SELF_EVOLUTION_MODE,
    SELF_KNOWLEDGE,
    SELF_LANGUAGE,
    SELF_LEARNING,
    SELF_MEMORY,
    SELF_NEURAL,
    SELF_REASONING,
    SELF_REPORT_HEADINGS,
    SELF_STATUS,
    SELF_WORLD_MODEL,
    MemoryExplorer,
    MetaCognitiveQueryDetector,
    SelfKnowledgeLayer,
    SelfQueryValidator,
)

SELF_QUERIES = {
    SELF_MEMORY: ["cosa hai appreso", "cosa ricordi", "cosa hai in memoria",
                  "quanto ricordi della nostra conversazione"],
    SELF_LEARNING: ["cosa hai imparato", "cosa stai imparando",
                    "ultimi concetti che hai formato"],
    SELF_STATUS: ["come stai", "come ti senti", "stato cognitivo attuale"],
    SELF_REASONING: ["come ragioni", "come trai le tue conclusioni",
                     "come elabori le informazioni"],
    SELF_EVOLUTION: ["quanto sei evoluto", "come sei cambiato",
                     "qual è il tuo livello evolutivo"],
    SELF_WORLD_MODEL: ["come vedi il mondo", "cosa pensi del mondo",
                       "come interpreti la realtà"],
    SELF_LANGUAGE: ["quante parole conosci", "come parli",
                    "qual è il tuo vocabolario"],
    SELF_NEURAL: ["quanti neuroni hai", "come funziona la tua rete neurale",
                  "qual è il tuo stato neurale"],
    SELF_KNOWLEDGE: ["cosa sai", "cosa conosci", "che argomenti conosci"],
}

EXTERNAL_QUERIES = [
    "quali sono le leggi della termodinamica",
    "spiega la relatività",
    "come funziona un motore",
    "qual è la capitale della Francia",
    "cosa sono i buchi neri",
    "dammi la definizione di energia cinetica",
    "che cos'è la fotosintesi",
]


class TestMetaCognitiveQueryDetector:
    def test_all_self_categories_detected(self):
        detector = MetaCognitiveQueryDetector(embed_fn=None)
        for category, queries in SELF_QUERIES.items():
            for q in queries:
                assert detector.detect(q)[0] == category, (
                    f"'{q}' expected {category}, got {detector.detect(q)[0]}")

    def test_external_queries_not_detected(self):
        detector = MetaCognitiveQueryDetector(embed_fn=None)
        for q in EXTERNAL_QUERIES:
            assert detector.detect(q)[0] is None, f"'{q}' must not be self-referential"

    def test_semantic_matching_not_substring(self):
        detector = MetaCognitiveQueryDetector(embed_fn=None)
        cat, conf, terms = detector.detect("ricordi qualcosa di me")
        assert cat == SELF_MEMORY
        assert terms
        from core.cognitive.self_knowledge import _lemmatize
        query_lemmas = set(_lemmatize("ricordi qualcosa di me"))
        for term in terms:
            assert term in query_lemmas

    def test_embedding_similarity_complements_tokens(self):
        detector = MetaCognitiveQueryDetector(embed_fn=lambda t: np.ones(8))
        cat, _, _ = detector.detect("hai imparato cose nuove ultimamente")
        assert cat == SELF_LEARNING


def _mock_item(content, conf=0.8, t=None, refs=3):
    return type("Item", (), {
        "content": content, "confidence": conf, "access_count": refs,
        "creation_time": t or time.time() - 100, "embedding": np.zeros(8),
    })()


def _mock_state():
    class Epi:
        def __init__(self):
            self.items = [_mock_item("ho imparato la fisica newtoniana")]
            self.hypotheses = []

    class Cons:
        def __init__(self):
            self.items = {"k1": _mock_item("la relatività è verificata")}

    class Hist:
        def __init__(self):
            self.events = []

    class KG:
        def __init__(self):
            self.edges = []

    class Mem:
        def __init__(self):
            self.ephemeral = Epi()
            self.consolidated = Cons()
            self.historical = Hist()
            self.knowledge_graph = KG()

    class Concept:
        def __init__(self, label, formed_at):
            self.label = label
            self.linguistic_name = label
            self.confidence = 0.8
            self.stability = 0.7
            self.is_emergent = False
            self.formed_at = formed_at

    class CF:
        def __init__(self):
            t = time.time()
            self.concepts = {
                "c1": Concept("termodinamica", t - 50),
                "c2": Concept("meccanica", t - 500),
            }

    class Rev:
        def __init__(self, ts):
            self.belief_id = "b1"
            self.old_confidence = 0.5
            self.new_confidence = 0.9
            self.reason = "nuova evidenza"
            self.timestamp = ts

    class MOC:
        def get_revisions(self):
            return {"r1": Rev(time.time() - 10)}

        def get_beliefs(self):
            return {}

    class Eng:
        def __init__(self):
            self.vocab = {"ciao": None, "mondo": None}
            self.neurons = {"n1": type("N", (), {"connections": [1, 2]})()}
            self._last_activated_ids = ["n1"]

    class Thought:
        def __init__(self):
            self.thoughts = [type("T", (), {
                "content": "forse esiste una simmetria", "resolved": False,
                "category": "gap", "confidence": 0.3,
            })()]

    return dict(memory=Mem(), concept_formation=CF(), memory_of_change=MOC(),
                thought_engine=Thought(), engine=Eng())


class TestMemoryExplorer:
    def test_explore_returns_all_structured_objects(self):
        explorer = MemoryExplorer(**_mock_state())
        out = explorer.explore()
        expected = {
            "MemorySummary", "RecentConcepts", "RecentEpisodes",
            "RecentKnowledge", "RecentChanges", "RecentHypotheses",
            "RecentRelations", "RecentBeliefs", "RecentVocabulary",
            "RecentExperiences", "RecentNeuronChanges",
        }
        assert expected <= set(out)
        assert out["RecentConcepts"].count >= 2
        assert out["RecentEpisodes"].count == 1
        assert out["RecentKnowledge"].count == 1
        assert out["RecentChanges"].count == 1
        assert out["RecentVocabulary"].count >= 2
        assert out["RecentNeuronChanges"].count >= 1
        summary = out["MemorySummary"].meta
        assert summary["total_concepts"] >= 2
        assert summary["coverage"]["episodic"]
        assert summary["coverage"]["semantic"]
        assert summary["confidence"] > 0.3

    def test_explore_marks_visited_sections(self):
        explorer = MemoryExplorer(**_mock_state())
        explorer.explore()
        assert "concept_formation" in explorer.visited
        assert "episodic_memory" in explorer.visited
        assert "semantic_memory" in explorer.visited


class TestSelfKnowledgeLayer:
    def test_answer_returns_cosa_ho_appreso_layout(self):
        layer = SelfKnowledgeLayer(**_mock_state())
        resp = layer.answer("cosa hai appreso")
        assert resp is not None
        assert resp.category == SELF_MEMORY
        assert resp.answer.startswith("COSA HO APPRESO")
        assert "Nuovi concetti" in resp.answer
        assert resp.source == "self_knowledge"
        assert resp.memory_objects["RecentConcepts"]["count"] >= 2

    def test_confidence_internal_and_validator(self):
        layer = SelfKnowledgeLayer(**_mock_state())
        resp = layer.answer("cosa hai appreso")
        assert 0.3 <= resp.confidence <= 0.95
        assert resp.validator_verdict["valid"] is True
        assert resp.validator_verdict["issues"] == []

    def test_curiosity_is_memory_related(self):
        layer = SelfKnowledgeLayer(**_mock_state())
        resp = layer.answer("cosa hai appreso")
        for question in resp.curiosity_questions:
            low = question.lower()
            assert "web" not in low and "internet" not in low
        assert resp.curiosity_questions

    def test_external_query_returns_none(self):
        layer = SelfKnowledgeLayer(**_mock_state())
        assert layer.answer("quali sono le leggi della termodinamica") is None

    def test_all_categories_produce_an_answer(self):
        layer = SelfKnowledgeLayer(**_mock_state())
        for category in SELF_QUERIES:
            q = SELF_QUERIES[category][0]
            resp = layer.answer(q)
            assert resp is not None, q
            assert resp.category == category
            # Each report is headed by what was asked (2026-12-19).
            assert resp.answer.startswith(SELF_REPORT_HEADINGS[category]), category


class TestSelfQueryValidator:
    def test_rejects_web_sources(self):
        validator = SelfQueryValidator()
        conf, ok, issues = validator.validate(
            SELF_MEMORY, "COSA HO APPRESO\nfonte web ansa", [type("O", (), {
                "count": 2, "items": [{}]})()], 0.8)
        assert ok is False
        assert any("esterna" in i or "web" in i for i in issues)

    def test_lowers_confidence_without_data(self):
        validator = SelfQueryValidator()
        conf, ok, issues = validator.validate(
            SELF_MEMORY, "COSA HO APPRESO\nnessun dato", [], 0.8)
        assert ok is False
        assert conf <= 0.30

    def test_accepts_real_data_answer(self):
        validator = SelfQueryValidator()
        conf, ok, issues = validator.validate(
            SELF_MEMORY, "COSA HO APPRESO\n• concetti: uno", [type("O", (), {
                "count": 3, "items": [{}]})()], 0.8)
        assert ok is True
        assert 0.4 <= conf <= 0.95


def test_router_routes_self_query_without_external_retrieval():
    from core.state_manager import get_state

    sm = get_state()
    router = sm.cognitive_router
    emb = sm.engine.embed_text("cosa hai appreso")
    res = router.process("cosa hai appreso", emb)
    assert res["response_mode"] == "self_reflection"
    assert res["knowledge_status"] == "self_knowledge"
    assert res["intent"] == SELF_MEMORY
    assert res["answer"].startswith(("# COSA HO APPRESO", "COSA HO APPRESO", "COSA HO IMPARATO"))
    assert res["source_trace"] == [{"source": "self_knowledge", "relevance": 1.0}]
    assert res["curiosity_questions"]
    assert res["self_model_confidence"] > 0.0
    assert res["knowledge_confidence"] == 0.0
    assert res["external_sources"] == 0
    assert res["reasoning_required"] is False
    assert "related_concepts" in res


def test_router_external_query_uses_normal_pipeline():
    from core.state_manager import get_state

    sm = get_state()
    router = sm.cognitive_router
    emb = sm.engine.embed_text("quali sono le leggi della termodinamica")
    res = router.process("quali sono le leggi della termodinamica", emb)
    assert res.get("response_mode") != "self_knowledge"


def test_router_evolution_query_uses_self_evolution_mode():
    from core.state_manager import get_state

    sm = get_state()
    router = sm.cognitive_router
    emb = sm.engine.embed_text("come sei cambiato")
    res = router.process("come sei cambiato", emb)
    assert res["response_mode"] == SELF_EVOLUTION_MODE
    assert res["intent"] == SELF_EVOLUTION
    assert res["answer"].startswith("SELF EVOLUTION REPORT")
    assert "Crescita della conoscenza" in res["answer"]
    assert res["knowledge_status"] == "self_knowledge"
    assert res["external_sources"] == 0
    assert res["self_reflection"]["mode"] == SELF_EVOLUTION_MODE
    assert "related_concepts" in res


def test_router_domain_query_uses_domain_knowledge_mode():
    """'cosa conosci di Python?' must NOT become a self-learning report."""
    from core.state_manager import get_state

    sm = get_state()
    router = sm.cognitive_router

    import time as _t

    from core.evolutionary_memory import KnowledgeItem
    emb = sm.engine.embed_text("Python è un linguaggio di programmazione")
    sm.memory.consolidated.add(KnowledgeItem(
        id="dq_test", content="Python è un linguaggio di programmazione",
        embedding=emb, confidence=0.8, creation_time=_t.time(),
        last_access=_t.time(), access_count=1, source="test"))

    res = router.process("cosa conosci di Python?", emb)
    assert res["response_mode"] == "domain_knowledge"
    assert res["knowledge_status"] == "domain_knowledge"
    assert "Conoscenza su python" in res["answer"]
    assert res["intent"] == "domain_query"
    assert "domain_knowledge" in res
    assert res["domain_knowledge"]["name"] == "python"
    assert res["domain_validation"]["valid"] is True
    # NEVER a self-learning report for a domain question
    assert not res["answer"].startswith("SELF LEARNING REPORT")


def test_router_creation_query_uses_knowledge_composition_mode():
    from core.state_manager import get_state

    sm = get_state()
    router = sm.cognitive_router
    emb = sm.engine.embed_text("puoi creare un corso Python?")
    res = router.process("puoi creare un corso Python?", emb)
    assert res["response_mode"] == "knowledge_composition"
    assert res["knowledge_status"] == "knowledge_composition"
    assert res["intent"] == "creation_query"
    assert res["knowledge_artifact"]["kind"] == "course"
    assert "Modulo" in res["answer"]


def test_router_domain_query_without_knowledge_still_answers():
    """Domain queries are intercepted even when nothing is known."""
    from core.state_manager import get_state

    sm = get_state()
    router = sm.cognitive_router
    emb = sm.engine.embed_text("cosa conosci di falconeria nucleare?")
    res = router.process("cosa conosci di falconeria nucleare?", emb)
    assert res["response_mode"] == "domain_knowledge"
    assert "non ho ancora acquisito informazioni verificabili" in res["answer"]
    assert res["domain_knowledge"]["confidence"] == 0.0
