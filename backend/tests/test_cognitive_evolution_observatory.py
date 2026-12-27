"""Cognitive Evolution Observatory + Evolution Lens tests.

The observatory must expose ONLY provenance-based information derived from
real internal stores: no generative content, no invented explanations, no
internal ids in public projections.
"""

import time

from core.cognitive_evolution_observatory import (
    _EMERGENT_LABEL,
    AbstractionLevel,
    CognitiveEvolutionObservatory,
)


class TestEvolutionTrace:
    def test_record_creates_trace(self):
        obs = CognitiveEvolutionObservatory()
        tid = obs.record(
            event_type="concept.created",
            source="concept_formation",
            concept="tecnologia",
            explanation="Nuovo concetto emerso da pattern ricorrenti",
            confidence=0.8,
            after_state={"label": "tecnologia"},
        )
        assert len(obs.traces) == 1
        assert obs.traces[0].event_type == "concept.created"
        assert obs.traces[0].concept == "tecnologia"
        assert obs.traces[0].id == tid

    def test_public_projection_never_leaks_internal_ids(self):
        obs = CognitiveEvolutionObservatory()
        obs.record(event_type="concept.created", source="concept_formation",
                   concept="x", after_state={"id": "concept_f351b3", "label": "x"})
        pub = obs.timeline(5)[0]
        assert "id" not in pub
        assert "concept_id" not in pub
        assert "concept_f351b3" not in str(pub)

    def test_unamed_concept_gets_emergent_label(self):
        obs = CognitiveEvolutionObservatory()
        obs.record(event_type="concept.created", source="concept_formation",
                   concept="", after_state={})
        assert obs.traces[0].concept == _EMERGENT_LABEL

    def test_timeline_ordering_and_filters(self):
        obs = CognitiveEvolutionObservatory()
        obs.record(event_type="concept.created", source="concept_formation",
                   concept="a")
        time.sleep(0.01)
        obs.record(event_type="concept.created", source="concept_formation",
                   concept="b")
        time.sleep(0.01)
        obs.record(event_type="memory.forgotten", source="cmc", concept="c")
        tl = obs.timeline(limit=10)
        assert tl[0]["concept"] == "c"  # most recent first
        assert len(obs.timeline(event_type="concept.created")) == 2
        assert len(obs.timeline(source="cmc")) == 1


class TestConceptInspector:
    def test_concept_inspector_aggregates_traces(self):
        obs = CognitiveEvolutionObservatory()
        obs.record(event_type="concept.created", source="concept_formation",
                   concept="fisica", confidence=0.7,
                   after_state={"label": "fisica"})
        obs.record(event_type="concept.relation_added", source="knowledge_graph",
                   concept="fisica", confidence=0.6,
                   after_state={"source": "fisica", "target": "matematica",
                                "relation": "richiede"})
        insp = obs.concept_inspector("fisica")
        assert insp["trace_count"] == 2
        assert insp["has_name"] is True
        assert len(insp["relations"]) >= 1
        assert insp["relations"][0]["relation"] == "richiede"

    def test_maturity_score_from_usage(self):
        obs = CognitiveEvolutionObservatory()
        assert obs.maturity_score("mai_visto") == 0.0
        for _ in range(6):
            obs.record(event_type="concept.updated", source="concept_formation",
                       concept="stabile", confidence=0.8,
                       after_state={"label": "stabile"})
        assert obs.maturity_score("stabile") > 0.0
        assert obs.maturity_score("stabile") <= 100.0


class TestReasoningViewer:
    def test_reasoning_traces_empty_without_engine(self):
        obs = CognitiveEvolutionObservatory()
        result = obs.reasoning_traces()
        assert result["total"] == 0

    def test_reasoning_traces_with_bound_engine(self):
        obs = CognitiveEvolutionObservatory()

        class FakeTrace:
            def __init__(self):
                self.id = "trace_123456"
                self.query = "qual è la causa?"
                self.inferences = []
                self.final_conclusion = "conclusione"
                self.overall_confidence = 0.7
                self.duration = 1.2
                self.timestamp = time.time()
                self.status = "completed"

        class FakeEngine:
            traces = [FakeTrace()]

        obs.bind_modules(reasoning_engine=FakeEngine())
        result = obs.reasoning_traces()
        assert result["total"] == 1
        assert result["traces"][0]["conclusion"] == "conclusione"

        by_id = obs.reasoning_traces(trace_id="trace_123456")
        assert by_id["trace"]["id"] == "trace_12"


class TestMemoryLineage:
    def test_memory_lineage_not_found(self):
        obs = CognitiveEvolutionObservatory()
        result = obs.memory_lineage("sconosciuto")
        assert result["found"] is False

    def test_memory_lineage_found(self):
        obs = CognitiveEvolutionObservatory()

        class FakeItem:
            id = "item_abcdef12"
            content = "l'energia si conserva"
            confidence = 0.8
            access_count = 4
            creation_time = time.time() - 100

        class FakeEphemeral:
            items = [FakeItem()]

        class FakeMemory:
            ephemeral = FakeEphemeral()
            consolidated = type("C", (), {"items": {}})()

        obs.bind_modules(memory=FakeMemory())
        result = obs.memory_lineage("item_abcdef12")
        assert result["found"] is True
        assert result["store"] == "ephemeral"
        assert result["confidence"] == 0.8


class TestExplain:
    def test_explain_unknown_concept(self):
        obs = CognitiveEvolutionObservatory()
        result = obs.explain("xyz_mai_sentito")
        assert result["known"] is False
        assert result["provenance"] == []

    def test_explain_known_concept_has_provenance(self):
        obs = CognitiveEvolutionObservatory()
        obs.record(event_type="concept.created", source="concept_formation",
                   concept="biologia", explanation="emerso da pattern",
                   after_state={"label": "biologia"})
        result = obs.explain("biologia")
        assert result["known"] is True
        assert result["provenance"]
        assert result["provenance"][0]["source"] == "concept_formation"
        assert "emerso" in result["provenance"][0]["explanation"]


class TestEvolutionSummary:
    def test_summary_shape(self):
        obs = CognitiveEvolutionObservatory()
        summary = obs.evolution_summary()
        for key in ("knowledge_growth", "new_concepts", "strengthened_concepts",
                    "forgotten_concepts", "new_relations", "uncertainties",
                    "open_questions"):
            assert key in summary
        assert 0.0 <= summary["knowledge_growth"] <= 1.0

    def test_summary_counts_new_relations(self):
        obs = CognitiveEvolutionObservatory()
        obs.record(event_type="concept.relation_added", source="knowledge_graph",
                   concept="a", after_state={"source": "a", "target": "b"})
        obs.record(event_type="concept.relation_added", source="knowledge_graph",
                   concept="b", after_state={"source": "b", "target": "c"})
        assert obs.evolution_summary()["new_relations"] >= 2


class TestEvolutionGraph:
    def test_graph_returns_edges_from_relation_traces(self):
        obs = CognitiveEvolutionObservatory()

        class FakeConcept:
            label = "fisica"
            linguistic_name = "fisica"
            confidence = 0.8
            stability = 0.6
            is_emergent = False
            formed_at = time.time() - 3600
            properties = {"features": ["forza"]}
            embedding = None

        obs.bind_modules(concept_formation=type(
            "CF", (), {"concepts": {"c1": FakeConcept()}})())
        obs.record(event_type="concept.relation_added", source="knowledge_graph",
                   concept="fisica",
                   after_state={"source": "fisica", "target": "matematica",
                                "relation": "richiede"})
        graph = obs.evolution_graph()
        assert len(graph["nodes"]) >= 1
        assert graph["nodes"][0]["label"] == "fisica"


class TestAbstractionLevels:
    def test_rank_order(self):
        assert AbstractionLevel.rank("TOKEN") < AbstractionLevel.rank("TERM")
        assert AbstractionLevel.rank("TERM") < AbstractionLevel.rank("CONCEPT")
        assert AbstractionLevel.rank("CONCEPT") < AbstractionLevel.rank("KNOWLEDGE")

    def test_maturity_level_mapping(self):
        from core.cognitive_evolution_observatory import _maturity_level
        assert _maturity_level(85) == "KNOWLEDGE"
        assert _maturity_level(60) == "CONCEPT"
        assert _maturity_level(40) == "TERM"
        assert _maturity_level(5) == "TOKEN"


class TestPersistenceContract:
    def test_state_roundtrip(self):
        obs = CognitiveEvolutionObservatory()
        obs.record(event_type="concept.created", source="concept_formation",
                   concept="vettori", confidence=0.9,
                   after_state={"label": "vettori"})
        state = obs.get_state()
        obs2 = CognitiveEvolutionObservatory()
        obs2.restore(state)
        assert len(obs2.traces) == 1
        assert obs2.traces[0].concept == "vettori"
        assert obs2.traces[0].confidence == 0.9

    def test_debug_state_keeps_ids(self):
        obs = CognitiveEvolutionObservatory()
        obs.record(event_type="concept.created", source="concept_formation",
                   concept="x", after_state={"label": "x"})
        dbg = obs.debug_state()
        assert dbg["total_traces"] == 1
        assert "id" in dbg["traces"][0]


class TestContinuityEventForwarding:
    """The observatory must forward the continuity.* event family so that the
    SSE /source-evolution/stream can surface AUTONOMOUS COGNITIVE CONTINUITY
    verdicts in the live ticker. Events not in the whitelist must be dropped."""

    def _rig(self):
        from core.event_bus import EventBus
        bus = EventBus()
        obs = CognitiveEvolutionObservatory()
        obs.bind_modules(event_bus=bus)
        return bus, obs

    def test_continuity_events_are_recorded_from_event_bus(self):
        bus, obs = self._rig()
        for etype in (
            "continuity.observed",
            "continuity.persisted",
            "continuity.reused",
            "continuity.outcome",
            "continuity.verified",
            "continuity.not_verified",
        ):
            bus.publish(etype, {"concept": "Ultimate Raspberry",
                                "concept_label": "Ultimate Raspberry",
                                "confidence": 0.6}, source="cognitive_continuity")
        types = [t.event_type for t in obs.traces]
        for etype in (
            "continuity.observed",
            "continuity.persisted",
            "continuity.reused",
            "continuity.outcome",
            "continuity.verified",
            "continuity.not_verified",
        ):
            assert etype in types

    def test_non_whitelisted_events_are_dropped(self):
        bus, obs = self._rig()
        bus.publish("continuity.verified", {"concept": "Ultimate Raspberry"},
                    source="cognitive_continuity")
        bus.publish("unrelated.made_up_event", {"x": 1}, source="anything")
        assert len(obs.traces) == 1
        assert obs.traces[0].event_type == "continuity.verified"
