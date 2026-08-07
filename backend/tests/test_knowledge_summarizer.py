"""Knowledge Summarizer + Cognitive Memory Synthesis tests.

AEON must never answer "cosa hai imparato" with raw documents: memory must
be transformed into knowledge. These tests verify that the summarizer
discards documents, extracts concepts/relations, consolidates real
knowledge, resolves internal identifiers and produces a valid
"COSA HO IMPARATO" synthesis.
"""

import re
import time

import numpy as np
import pytest

from core.cognitive.knowledge_summarizer import (
    KnowledgeSummarizer,
    KnowledgeSummary,
    KnowledgeSummaryBuilder,
    KnowledgeSummaryValidator,
)


def _item(content, conf=0.8, source="conversation", t=None, verified=True,
          cid=None):
    return type("Item", (), {
        "id": cid or f"exp_{int(time.time() * 1000)}_{len(content)}",
        "content": content, "confidence": conf, "access_count": 2,
        "creation_time": t or time.time() - 120,
        "last_access": time.time(), "source": source,
        "verified": verified, "knowledge_state": "observation",
        "embedding": np.zeros(8),
    })()


class _Concept:
    def __init__(self, label, conf=0.85, stability=0.8, emergent=False,
                 relations=None):
        self.label = label
        self.linguistic_name = label
        self.confidence = conf
        self.stability = stability
        self.is_emergent = emergent
        self.formed_at = time.time() - 60
        self.relations = relations or []


class _Node:
    def __init__(self, nid, label, node_type="concept"):
        self.id = nid
        self.label = label
        self.node_type = node_type
        self.created_at = time.time() - 60


class _Edge:
    def __init__(self, source_id, target_id, relation_type, weight):
        self.id = "edge_0001"
        self.source_id = source_id
        self.target_id = target_id
        self.relation_type = relation_type
        self.weight = weight


def _clean_mock_state():
    class Epi:
        items = [
            _item("Ceuta è una enclave spagnola.", conf=0.8),
            _item("Franco Baresi è stato storico capitano del Milan.", conf=0.9),
            _item("Meloni ha partecipato al vertice europeo a Bruxelles.",
                  conf=0.8),
            _item("Melilla è collegata ai flussi migratori.", conf=0.75),
            _item("https://www.tuttosport.it/articolo/123 pagina web", source="web:IT:tuttosport", verified=False),
            _item("Cookie banner: accetta tutti i cookie per continuare",
                  source="web:IT:ansa", verified=False),
            _item("Copyright © 2026 RTI S.p.A. Tutti i diritti riservati",
                  source="web:IT:mediaset", verified=False),
            _item("Q: che cosa hai imparato A: Concetti evoluti: 536",
                  source="experience", verified=False),
        ]
        hypotheses = []

    class Cons:
        items = {}

    class Hist:
        events = []

    class KG:
        edges = []

    class Mem:
        ephemeral = Epi()
        consolidated = Cons()
        historical = Hist()
        knowledge_graph = KG()

    class CF:
        concepts = {
            "concept_f351b3": _Concept("Baresi"),
        }

    class Rev:
        def __init__(self, ts):
            self.belief_id = "b1"
            self.timestamp = ts

    class MOC:
        def get_revisions(self):
            return {"r1": Rev(time.time() - 5)}

        def get_beliefs(self):
            return {}

    class Eng:
        vocab = {"ceuta": np.zeros(8), "milano": np.zeros(8),
                 "europa": np.zeros(8)}
        neurons = {}
        _last_activated_ids = []

    class Thought:
        thoughts = [type("T", (), {
            "content": "forse esiste una simmetria tra i flussi migratori",
            "resolved": False, "category": "gap", "confidence": 0.3,
        })()]

    return dict(memory=Mem(), concept_formation=CF(), memory_of_change=MOC(),
                thought_engine=Thought(), engine=Eng())


class TestKnowledgeSummarizerPipeline:
    def test_discards_documents_and_keeps_clean_statements(self):
        summarizer = KnowledgeSummarizer(**_clean_mock_state())
        ks = summarizer.summarize()
        assert ks.documents_discarded == 4
        assert len(ks.consolidated_knowledge) >= 3
        assert ks.covered_experiences >= 4

    def test_extracts_real_concepts(self):
        summarizer = KnowledgeSummarizer(**_clean_mock_state())
        ks = summarizer.summarize()
        labels = [c["label"].lower() for c in ks.new_concepts]
        assert "baresi" in labels
        assert "ceuta" in labels
        assert "meloni" in labels
        assert "melilla" in labels
        for c in ks.new_concepts:
            assert "concept_" not in c["label"]
            assert "experience_" not in c["label"]

    def test_builds_relations_from_copula_and_verb(self):
        summarizer = KnowledgeSummarizer(**_clean_mock_state())
        ks = summarizer.summarize()
        rels = {r["source"].lower(): r for r in ks.new_relations}
        assert "ceuta" in rels
        assert "baresi" in rels
        assert "meloni" in rels
        baresi = rels["baresi"]
        assert "capitano del milan" in baresi["relation"].lower()

    def test_consolidates_verified_knowledge(self):
        summarizer = KnowledgeSummarizer(**_clean_mock_state())
        ks = summarizer.summarize()
        statements = " ".join(k["statement"] for k in ks.consolidated_knowledge).lower()
        assert "ceuta" in statements
        assert "baresi" in statements
        assert "melilla" in statements
        for k in ks.consolidated_knowledge:
            assert "http" not in k["statement"]
            assert "cookie" not in k["statement"].lower()

    def test_detects_patterns_and_categories(self):
        summarizer = KnowledgeSummarizer(**_clean_mock_state())
        ks = summarizer.summarize()
        pattern_labels = [p["label"] for p in ks.patterns]
        assert any("calcio" in p for p in pattern_labels)
        assert any("migrazione" in p for p in pattern_labels)
        assert ks.categories

    def test_resolves_internal_identifiers(self):
        state = _clean_mock_state()
        state["memory"].ephemeral.items.insert(
            0,
            _item("concept_f351b3 è il più grande difensore del calcio italiano.",
                  conf=0.8),
        )
        summarizer = KnowledgeSummarizer(**state)
        ks = summarizer.summarize()
        joined = " ".join(k["statement"] for k in ks.consolidated_knowledge).lower()
        assert "concept_f351b3" not in joined
        assert "baresi" in joined
        assert ks.internal_ids_resolved >= 1

    def test_cognitive_confidence_in_range(self):
        summarizer = KnowledgeSummarizer(**_clean_mock_state())
        ks = summarizer.summarize()
        assert 0.30 <= ks.confidence <= 0.95
        assert ks.confidence > 0.4
        assert 0.0 <= ks.consolidation_level <= 1.0
        assert ks.last_evolution != "mai"

    def test_summary_is_valid(self):
        summarizer = KnowledgeSummarizer(**_clean_mock_state())
        ks = summarizer.summarize()
        conf, ok, issues = KnowledgeSummaryValidator().validate(ks)
        assert ok is True, issues
        assert issues == []
        assert conf == ks.confidence

    def test_no_raw_documents_in_answer(self):
        summarizer = KnowledgeSummarizer(**_clean_mock_state())
        ks = summarizer.summarize()
        text = KnowledgeSummaryBuilder.build(ks).lower()
        for marker in ("http", "www.", "cookie", "©", "copyright",
                       "tuttosport", "mediaset", "ansa", "concept_",
                       "exp_", "q: che cosa"):
            assert marker not in text, f"raw marker leaked: {marker}"


class TestKnowledgeSummaryValidator:
    def _make(self, **overrides):
        summary = KnowledgeSummary(
            new_concepts=[{"label": "Ceuta"}],
            new_relations=[{"source": "Ceuta", "relation": "enclave spagnola",
                            "target": "", "style": "copula"}],
            consolidated_knowledge=[{"statement": "Ceuta è una enclave spagnola.",
                                     "confidence": 0.8, "sources": "conversazione"}],
            confidence=0.7,
        )
        for key, value in overrides.items():
            setattr(summary, key, value)
        return summary

    def test_accepts_valid_summary(self):
        conf, ok, issues = KnowledgeSummaryValidator().validate(self._make())
        assert ok is True
        assert issues == []
        assert conf == 0.7

    def test_rejects_internal_ids(self):
        summary = self._make(
            consolidated_knowledge=[
                {"statement": "concept_f351b3 è associato al Milan.",
                 "confidence": 0.8, "sources": "x"}],
        )
        conf, ok, issues = KnowledgeSummaryValidator().validate(summary)
        assert ok is False
        assert any("identificatori" in i for i in issues)
        assert conf <= 0.30

    def test_rejects_urls_and_html(self):
        summary = self._make(
            consolidated_knowledge=[
                {"statement": "vedi https://www.tuttosport.it per i dettagli",
                 "confidence": 0.8, "sources": "web"}],
        )
        _, ok, issues = KnowledgeSummaryValidator().validate(summary)
        assert ok is False
        assert any("URL" in i for i in issues)

    def test_rejects_missing_relation(self):
        conf, ok, issues = KnowledgeSummaryValidator().validate(self._make(
            new_relations=[]))
        assert ok is False
        assert any("relazione" in i for i in issues)
        assert conf <= 0.30

    def test_rejects_missing_concepts_and_knowledge(self):
        summary = self._make(new_concepts=[], consolidated_knowledge=[])
        _, ok, issues = KnowledgeSummaryValidator().validate(summary)
        assert ok is False
        assert any("concetto" in i for i in issues)
        assert any("conoscenza consolidata" in i for i in issues)

    def test_rejects_newspaper_titles(self):
        summary = self._make(
            consolidated_knowledge=[
                {"statement": "l'articolo di oggi spiega il vertice",
                 "confidence": 0.8, "sources": "x"}],
        )
        _, ok, issues = KnowledgeSummaryValidator().validate(summary)
        assert ok is False
        assert any("documento" in i for i in issues)


class TestKnowledgeSummaryBuilder:
    def test_layout_header_and_sections(self):
        summary = KnowledgeSummary(
            new_concepts=[{"label": "Ceuta"}, {"label": "Baresi"}],
            new_relations=[{"source": "Ceuta", "relation": "enclave spagnola",
                            "target": "", "style": "copula"},
                           {"source": "Meloni", "relation": "ha partecipato a",
                            "target": "vertice europeo", "style": "verb"}],
            consolidated_knowledge=[
                {"statement": "Ceuta è una enclave spagnola.",
                 "confidence": 0.8, "sources": "conversazione"}],
            patterns=[{"label": "migrazione", "count": 3, "share": 0.5}],
            hypotheses=[{"content": "forse esiste una simmetria",
                         "confidence": 0.3}],
            vocabulary={"size": 24, "examples": ["ceuta", "milano"]},
            categories=[{"label": "luogo", "count": 1}],
            consolidation_level=0.82,
            last_evolution="5 minuti fa",
            confidence=0.7,
        )
        text = KnowledgeSummaryBuilder.build(summary)
        assert text.startswith("COSA HO IMPARATO")
        for section in ("Nuovi concetti", "Nuove relazioni",
                        "Conoscenze consolidate", "Pattern osservati",
                        "Ipotesi ancora aperte", "Vocabolario arricchito",
                        "Nuove categorie", "Livello di consolidamento",
                        "Ultima evoluzione"):
            assert section in text
        assert "Ceuta → enclave spagnola" in text
        assert "Meloni → ha partecipato a → vertice europeo" in text
        assert "+24 termini" in text
        assert "82%" in text
        assert "5 minuti fa" in text

    def test_minimal_fallback_without_data(self):
        text = KnowledgeSummaryBuilder.build(KnowledgeSummary())
        assert text.startswith("COSA HO IMPARATO")
        assert "sintesi affidabile" in text


class TestSummarizerRegeneration:
    def test_widens_window_and_relaxes_when_sparse(self):
        state = _clean_mock_state()
        old = time.time() - 30 * 24 * 3600
        state["memory"].ephemeral.items = [
            _item("Ceuta è una enclave spagnola.", conf=0.8, t=old),
        ]
        state["memory"].consolidated.items = {}
        summarizer = KnowledgeSummarizer(**state, time_window_seconds=3600)
        ks = summarizer.summarize()
        assert ks.covered_experiences >= 1
        assert ks.last_evolution != "mai"
        conf, ok, issues = KnowledgeSummaryValidator().validate(ks)
        assert ok is True, issues


def test_self_knowledge_layer_uses_summarizer_for_memory_queries():
    from core.cognitive.self_knowledge import (
        SelfKnowledgeLayer,
        SELF_LEARNING,
    )

    summarizer = KnowledgeSummarizer(**_clean_mock_state())
    layer = SelfKnowledgeLayer(
        summarizer=summarizer,
        engine=_clean_mock_state()["engine"],
    )
    resp = layer.answer("cosa hai imparato")
    assert resp is not None
    assert resp.category == SELF_LEARNING
    assert resp.answer.startswith("# COSA HO APPRESO")
    assert "## Nuovi concetti" in resp.answer
    assert "## Nuove relazioni scoperte" in resp.answer
    assert "## Evoluzione cognitiva" in resp.answer
    assert "## Limiti attuali" in resp.answer
    text = resp.answer.lower()
    for marker in ("http", "cookie", "©", "concept_", "exp_"):
        assert marker not in text
    assert resp.validator_verdict["valid"] is True
    assert 0.3 <= resp.confidence <= 0.95
    assert resp.curiosity_questions

    external = layer.answer("quali sono le leggi della termodinamica")
    assert external is None


def test_web_shaped_text_does_not_leak_fragments():
    samples = [
        "Alla guida di Dior, la nuova campagna di marketing vede il ritorno "
        "dello stilista Galliano. Dior guida la nuova campagna di marketing.",
        "Jonathan Anderson è il nuovo direttore creativo di Dior. Trump "
        "annuncia la ripresa dei negoziati con l'Iran.",
    ]
    items = [_item(s, source="web:IT:repubblica", verified=False)
             for s in samples]

    class E:
        items = []
        hypotheses = []

    class C:
        items = {}

    class H:
        events = []

    class K:
        edges = []

    E.items = items

    class M:
        ephemeral = E()
        consolidated = C()
        historical = H()
        knowledge_graph = K()

    summarizer = KnowledgeSummarizer(memory=M(), concept_formation=None)
    ks = summarizer.summarize()

    leading = {"il", "lo", "la", "un", "uno", "una", "all", "alla", "alle",
               "al", "ai", "allo", "agli", "del", "della", "dei", "delle",
               "dal", "dalla", "dai", "dalle", "nel", "nella", "nei"}
    for r in ks.new_relations:
        first = r["source"].split()[0].lower()
        assert first not in leading
        assert not re.search(r"[.!?]\s+[A-ZÀ-Ü]", r["source"] + " " +
                             r["relation"] + " " + r["target"])

    labels = [c["label"].lower() for c in ks.new_concepts]
    assert any("dior" in label for label in labels)
    assert not any(label in leading for label in labels)
