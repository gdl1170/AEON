"""Tests for KNOWLEDGE_COUNT semantic counting.

Verifies that count queries respect:
- target_type filtering (pianeti vs oggetti)
- subject identification
- relation-aware counting
"""

import math

import numpy as np

from core.evolutionary_memory import KnowledgeItem
from core.knowledge_acquisition_engine import authorized_write
from core.query_normalizer import QueryNormalizer
from core.utils import safe_confidence
from models.query_intent import IntentResult, IntentType, SemanticQueryPlan

# ── safe_confidence unit tests ──

class TestSafeConfidence:
    def test_none_returns_default(self):
        assert safe_confidence(None) == 0.0
        assert safe_confidence(None, 0.5) == 0.5

    def test_nan_returns_default(self):
        assert safe_confidence(float("nan")) == 0.0
        assert safe_confidence(math.nan) == 0.0

    def test_inf_returns_default(self):
        assert safe_confidence(float("inf")) == 0.0
        assert safe_confidence(float("-inf")) == 0.0

    def test_valid_float(self):
        assert safe_confidence(0.5) == 0.5
        assert safe_confidence(0.0) == 0.0
        assert safe_confidence(1.0) == 1.0

    def test_clamps_to_range(self):
        assert safe_confidence(-0.5) == 0.0
        assert safe_confidence(1.5) == 1.0

    def test_string_parsing(self):
        assert safe_confidence("0.75") == 0.75
        assert safe_confidence("invalid") == 0.0


# ── Semantic Query Plan unit tests ──

class TestSemanticQueryPlan:
    """Verify that the query plan extracts correct subject/relation/target_type."""

    def test_plan_pianeti_sistema_solare(self):
        """Query: 'Quanti pianeti contiene il sistema solare?'"""
        normalizer = QueryNormalizer()
        intent = IntentResult(
            intent=IntentType.KNOWLEDGE_COUNT,
            entities=["Sistema Solare"],
            concepts=["sistema", "solare", "pianeti"],
            operation="count",
            raw_query="Quanti pianeti contiene il sistema solare?",
        )
        plan = normalizer._build_query_plan(intent.entities, intent)
        assert plan.operation == "count"
        assert plan.relation == "contains"
        assert plan.target_type == "pianeta"
        assert plan.subject == "Sistema Solare"

    def test_plan_satelliti_terra(self):
        """Query: 'Quanti satelliti naturali ha la Terra?'"""
        normalizer = QueryNormalizer()
        intent = IntentResult(
            intent=IntentType.KNOWLEDGE_COUNT,
            entities=["Terra"],
            concepts=["satelliti", "naturali"],
            operation="count",
            raw_query="Quanti satelliti naturali ha la Terra?",
        )
        plan = normalizer._build_query_plan(intent.entities, intent)
        assert plan.operation == "count"
        assert plan.relation == "has_member"
        assert plan.target_type == "satellite"
        assert plan.subject == "Terra"

    def test_plan_oggetti_sistema_solare(self):
        """Query: 'Quanti oggetti conosci del sistema solare?'"""
        normalizer = QueryNormalizer()
        intent = IntentResult(
            intent=IntentType.KNOWLEDGE_COUNT,
            entities=["Sistema Solare"],
            concepts=["oggetti"],
            operation="count",
            raw_query="Quanti oggetti conosci del sistema solare?",
        )
        plan = normalizer._build_query_plan(intent.entities, intent)
        assert plan.operation == "count"
        # "oggetti" maps to target_type "object" (different from "pianeta")
        assert plan.target_type == "object"
        assert plan.subject == "Sistema Solare"

    def test_plan_count_planets_english(self):
        """Query: 'How many planets does the solar system have?'"""
        normalizer = QueryNormalizer()
        intent = IntentResult(
            intent=IntentType.KNOWLEDGE_COUNT,
            entities=["Solar System"],
            concepts=["planets"],
            operation="count",
            raw_query="How many planets does the solar system have?",
        )
        plan = normalizer._build_query_plan(intent.entities, intent)
        assert plan.operation == "count"
        assert plan.relation == "contains"
        assert plan.target_type == "pianeta"
        assert plan.subject == "Solar System"


# ── Explicit fact extraction tests ──

class TestExplicitFactExtraction:
    """Test that _find_explicit_count_fact works correctly."""

    def make_mem_item(self, content: str, confidence: float = 0.8,
                       source: str = "test", entity_type: str = "") -> KnowledgeItem:
        return KnowledgeItem(
            id=f"test_{hash(content) % 10000}",
            content=content,
            embedding=np.zeros(384),
            confidence=confidence,
            entity_type=entity_type,
            creation_time=0,
            last_access=0,
            access_count=1,
            source=source,
        )

    def test_finds_explicit_planet_count(self):
        """Explicit fact 'Il sistema solare contiene otto pianeti' should be found."""
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        items = [
            self.make_mem_item("Il sistema solare contiene otto pianeti: Mercurio, Venere, Terra, Marte, Giove, Saturno, Urano e Nettuno.", 0.95),
        ]
        plan = SemanticQueryPlan(
            subject="Sistema Solare",
            target_entity="Sistema Solare",
            operation="count",
            relation="contains",
            target_type="pianeta",
        )
        result = router._find_explicit_count_fact(
            "Quanti pianeti contiene il sistema solare?",
            ["Sistema Solare"],
            ["pianeti"],
            items,
            plan,
        )
        assert result is not None
        answer, conf, doubt = result
        assert "8" in answer or "otto" in answer
        assert conf >= 0.95

    def test_finds_digit_count(self):
        """Explicit fact with digit '8 planets' should be found."""
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        items = [
            self.make_mem_item("The solar system has 8 planets.", 0.9),
        ]
        plan = SemanticQueryPlan(
            subject="Solar System",
            target_entity="Solar System",
            operation="count",
            relation="contains",
            target_type="planet",
        )
        result = router._find_explicit_count_fact(
            "How many planets in the solar system?",
            ["Solar System"],
            ["planets"],
            items,
            plan,
        )
        assert result is not None
        answer, conf, doubt = result
        assert "8" in answer
        assert conf >= 0.95

    def test_satellite_fact(self):
        """'La Terra ha una luna' should yield count=1."""
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        items = [
            self.make_mem_item("La Terra ha una luna naturale.", 0.9),
        ]
        plan = SemanticQueryPlan(
            subject="Terra",
            target_entity="Terra",
            operation="count",
            relation="has_member",
            target_type="satellite",
        )
        result = router._find_explicit_count_fact(
            "Quanti satelliti naturali ha la Terra?",
            ["Terra"],
            ["satelliti"],
            items,
            plan,
        )
        assert result is not None
        answer, conf, doubt = result
        assert "1" in answer or "una" in answer
        assert conf >= 0.95

    def test_no_fact_returns_none(self):
        """When no explicit fact exists, should return None."""
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        items = [
            self.make_mem_item("Marte è un pianeta rosso.", 0.7),
        ]
        plan = SemanticQueryPlan(
            subject="Sistema Solare",
            target_entity="Sistema Solare",
            operation="count",
            relation="contains",
            target_type="pianeta",
        )
        result = router._find_explicit_count_fact(
            "Quanti pianeti?",
            ["Sistema Solare"],
            ["pianeti"],
            items,
            plan,
        )
        assert result is None


# ── Knowledge Graph count tests ──

class TestKnowledgeGraphCounting:
    """Test that _count_from_knowledge_graph works correctly."""

    def test_kg_with_typed_nodes(self):
        """KG with typed 'planet' nodes should return correct count."""
        import numpy as np

        from core.cognitive_router import CognitiveRouter
        from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph

        kg = EnhancedKnowledgeGraph()
        with authorized_write("knowledge_acquisition_engine"):
            # Create the Solar System node
            ss_id = kg.add_node("Sistema Solare", node_type="system",
                                embedding=np.zeros(384), confidence=0.99)
            # Add planet nodes
            planet_names = ["Mercurio", "Venere", "Terra", "Marte",
                            "Giove", "Saturno", "Urano", "Nettuno"]
            for name in planet_names:
                nid = kg.add_node(name, node_type="planet",
                                  embedding=np.zeros(384), confidence=0.95)
                kg.add_edge(ss_id, nid, relation_type="contains",
                            weight=1.0, confidence=0.95)

        router = CognitiveRouter(knowledge_graph=kg)
        plan = SemanticQueryPlan(
            subject="Sistema Solare",
            target_entity="Sistema Solare",
            operation="count",
            relation="contains",
            target_type="planet",
        )
        result = router._count_from_knowledge_graph(
            ["Sistema Solare"], ["pianeti"], plan,
        )
        assert result is not None
        answer, conf, doubt = result
        assert "8" in answer
        assert conf >= 0.90

    def test_kg_no_match_returns_none(self):
        """KG without matching nodes should return None."""
        from core.cognitive_router import CognitiveRouter
        from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph

        kg = EnhancedKnowledgeGraph()
        with authorized_write("knowledge_acquisition_engine"):
            kg.add_node("Sistema Solare", node_type="system",
                        embedding=np.zeros(384))
        # No planet nodes

        router = CognitiveRouter(knowledge_graph=kg)
        plan = SemanticQueryPlan(
            subject="Sistema Solare",
            target_entity="Sistema Solare",
            operation="count",
            relation="contains",
            target_type="planet",
        )
        result = router._count_from_knowledge_graph(
            ["Sistema Solare"], ["pianeti"], plan,
        )
        assert result is None


# ── Semantic source ranking tests ──

class TestSemanticRanking:
    """Test that _score_item_relevance orders items correctly."""

    def make_item(self, content: str, confidence: float = 0.5,
                   entity_type: str = "") -> KnowledgeItem:
        return KnowledgeItem(
            id=f"test_{hash(content) % 10000}",
            content=content,
            embedding=np.zeros(384),
            confidence=confidence,
            entity_type=entity_type,
            creation_time=0,
            last_access=0,
            access_count=1,
            source="test",
        )

    def test_entity_match_highest_priority(self):
        """Item matching the entity should score higher."""
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        item_a = self.make_item("Sistema Solare contiene 8 pianeti.", 0.5)
        item_b = self.make_item("Le mele sono frutti.", 0.9)
        plan = SemanticQueryPlan(
            subject="Sistema Solare",
            operation="count", relation="contains", target_type="pianeta",
        )
        score_a = router._score_item_relevance(
            item_a, ["Sistema Solare"], ["pianeti"], plan)
        score_b = router._score_item_relevance(
            item_b, ["Sistema Solare"], ["pianeti"], plan)
        assert score_a > score_b

    def test_target_type_match_boosts_score(self):
        """Item containing the target_type should get boosted."""
        from core.cognitive_router import CognitiveRouter
        router = CognitiveRouter()
        item_a = self.make_item("Pianeti del sistema solare.", 0.5,
                                 entity_type="planet")
        item_b = self.make_item("Mele e pere.", 0.5)
        plan = SemanticQueryPlan(
            subject="Sistema Solare",
            operation="count", relation="contains", target_type="planet",
        )
        score_a = router._score_item_relevance(
            item_a, ["Sistema Solare"], ["pianeti"], plan)
        score_b = router._score_item_relevance(
            item_b, ["Sistema Solare"], ["pianeti"], plan)
        assert score_a > score_b


# ── TEST_COUNT_PLANETS: "Quanti pianeti contiene il sistema solare?" ──

class TestCountPlanetsIntegration:
    """TEST_COUNT_PLANETS: Input pianeti → output 8 pianeti, non 44 elementi."""

    def test_query_plan_is_correct(self):
        """Verify the query plan extracts pianeta + Sistema Solare."""
        normalizer = QueryNormalizer()
        intent = IntentResult(
            intent=IntentType.KNOWLEDGE_COUNT,
            entities=["Sistema Solare"],
            concepts=["pianeti"],
            operation="count",
            raw_query="Quanti pianeti contiene il sistema solare?",
        )
        plan = normalizer._build_query_plan(intent.entities, intent)
        assert plan.subject == "Sistema Solare"
        assert plan.target_type == "pianeta"
        assert plan.relation == "contains"

    def test_kg_count_returns_eight_planets(self):
        """When KG has 8 planet nodes, count returns 8."""
        from core.cognitive_router import CognitiveRouter
        from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph

        kg = EnhancedKnowledgeGraph()
        with authorized_write("knowledge_acquisition_engine"):
            ss_id = kg.add_node("Sistema Solare", node_type="system",
                                embedding=np.zeros(384), confidence=0.99)
            for name in ["Mercurio", "Venere", "Terra", "Marte",
                          "Giove", "Saturno", "Urano", "Nettuno"]:
                nid = kg.add_node(name, node_type="planet",
                                  embedding=np.zeros(384), confidence=0.95)
                kg.add_edge(ss_id, nid, relation_type="contains",
                            weight=1.0, confidence=0.95)

        router = CognitiveRouter(knowledge_graph=kg)
        plan = SemanticQueryPlan(
            subject="Sistema Solare", target_entity="Sistema Solare",
            operation="count", relation="contains", target_type="planet",
        )
        result = router._count_from_knowledge_graph(
            ["Sistema Solare"], ["pianeti"], plan)
        assert result is not None
        answer, confidence, doubt = result
        assert "8" in answer
        assert confidence >= 0.90

    def test_fact_priority_over_generic_count(self):
        """Explicit fact takes priority over generic comma counting."""
        from core.cognitive_router import CognitiveRouter

        router = CognitiveRouter()
        plan = SemanticQueryPlan(
            subject="Sistema Solare", target_entity="Sistema Solare",
            operation="count", relation="contains", target_type="pianeta",
        )
        # Simulate memory items: one explicit fact, one generic list
        items = [
            KnowledgeItem(
                id="fact_1",
                content="Il sistema solare contiene 8 pianeti.",
                embedding=np.zeros(384),
                confidence=0.95,
                creation_time=0, last_access=0, access_count=1,
                source="test_scientific",
                verified=True,
            ),
            KnowledgeItem(
                id="generic_1",
                content="Sistema Solare, Via Lattea, Buco Nero, Materia Oscura, Energia Oscura, Antonino Frascati",
                embedding=np.zeros(384),
                confidence=0.5,
                creation_time=0, last_access=0, access_count=1,
                source="test_generic",
            ),
        ]
        result = router._find_explicit_count_fact(
            "Quanti pianeti contiene il sistema solare?",
            ["Sistema Solare"], ["pianeti"], items, plan,
        )
        assert result is not None
        answer, confidence, doubt = result
        assert "8" in answer or "otto" in answer
        assert confidence >= 0.95


# ── TEST_COUNT_ELEMENTS_DIFFERENCE: "oggetti" ≠ "pianeti" ──

class TestCountElementsDifference:
    """TEST_COUNT_ELEMENTS_DIFFERENCE: 'oggetti' should differ from 'pianeti'."""

    def test_oggetti_has_different_target_type(self):
        """"oggetti" query produces different target_type than "pianeti"."""
        normalizer = QueryNormalizer()
        intent_planets = IntentResult(
            intent=IntentType.KNOWLEDGE_COUNT,
            entities=["Sistema Solare"],
            concepts=["pianeti"],
            operation="count",
            raw_query="Quanti pianeti ha il sistema solare?",
        )
        intent_objects = IntentResult(
            intent=IntentType.KNOWLEDGE_COUNT,
            entities=["Sistema Solare"],
            concepts=["oggetti"],
            operation="count",
            raw_query="Quanti oggetti conosci del sistema solare?",
        )
        plan_planets = normalizer._build_query_plan(
            intent_planets.entities, intent_planets)
        plan_objects = normalizer._build_query_plan(
            intent_objects.entities, intent_objects)

        assert plan_planets.target_type != plan_objects.target_type, \
            f"pianeti->{plan_planets.target_type} should differ from oggetti->{plan_objects.target_type}"
        assert plan_planets.target_type == "pianeta"
        assert plan_objects.target_type == "object"

    def test_count_differs_when_types_differ(self):
        """KG with planets only should give 8 for planets, 0 for objects."""
        from core.cognitive_router import CognitiveRouter
        from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph

        kg = EnhancedKnowledgeGraph()
        with authorized_write("knowledge_acquisition_engine"):
            ss_id = kg.add_node("Sistema Solare", node_type="system",
                                embedding=np.zeros(384))
            for name in ["Mercurio", "Venere", "Terra", "Marte",
                          "Giove", "Saturno", "Urano", "Nettuno"]:
                nid = kg.add_node(name, node_type="planet",
                                  embedding=np.zeros(384))
                kg.add_edge(ss_id, nid, relation_type="contains")

        router = CognitiveRouter(knowledge_graph=kg)

        # Count planets
        plan_planets = SemanticQueryPlan(
            subject="Sistema Solare", target_entity="Sistema Solare",
            operation="count", relation="contains", target_type="planet",
        )
        result_planets = router._count_from_knowledge_graph(
            ["Sistema Solare"], ["pianeti"], plan_planets)
        assert result_planets is not None
        assert "8" in result_planets[0]

        # Count objects (should be 0 since no nodes have type "object")
        plan_objects = SemanticQueryPlan(
            subject="Sistema Solare", target_entity="Sistema Solare",
            operation="count", relation="contains", target_type="object",
        )
        result_objects = router._count_from_knowledge_graph(
            ["Sistema Solare"], ["oggetti"], plan_objects)
        assert result_objects is None  # No objects found


# ── TEST_SATELLITE: "Quanti satelliti naturali ha la Terra?" ──

class TestSatelliteCount:
    """TEST_SATELLITE: Natural satellites of Earth → count=1."""

    def test_satellite_query_plan(self):
        """Query plan should extract satellite + Terra."""
        normalizer = QueryNormalizer()
        intent = IntentResult(
            intent=IntentType.KNOWLEDGE_COUNT,
            entities=["Terra"],
            concepts=["satelliti", "naturali"],
            operation="count",
            raw_query="Quanti satelliti naturali ha la Terra?",
        )
        plan = normalizer._build_query_plan(intent.entities, intent)
        assert plan.subject == "Terra"
        assert plan.target_type == "satellite"
        assert plan.relation == "has_member"

    def test_earth_has_one_satellite(self):
        """Earth has 1 natural satellite in KG."""
        from core.cognitive_router import CognitiveRouter
        from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph

        kg = EnhancedKnowledgeGraph()
        with authorized_write("knowledge_acquisition_engine"):
            earth_id = kg.add_node("Terra", node_type="planet",
                                   embedding=np.zeros(384))
            moon_id = kg.add_node("Luna", node_type="satellite",
                                  embedding=np.zeros(384))
            kg.add_edge(earth_id, moon_id, relation_type="has_member",
                        weight=1.0, confidence=0.99)

        router = CognitiveRouter(knowledge_graph=kg)
        plan = SemanticQueryPlan(
            subject="Terra", target_entity="Terra",
            operation="count", relation="has_member", target_type="satellite",
        )
        result = router._count_from_knowledge_graph(
            ["Terra"], ["satelliti"], plan)
        assert result is not None
        answer, confidence, doubt = result
        assert "1" in answer
        assert confidence >= 0.90

    def test_not_forty_four(self):
        """Ensure answer is NOT '44 elementi correlati'."""
        from core.cognitive_router import CognitiveRouter
        from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph

        kg = EnhancedKnowledgeGraph()
        with authorized_write("knowledge_acquisition_engine"):
            earth_id = kg.add_node("Terra", node_type="planet",
                                   embedding=np.zeros(384))
            moon_id = kg.add_node("Luna", node_type="satellite",
                                  embedding=np.zeros(384))
            kg.add_edge(earth_id, moon_id, relation_type="has_member")

        router = CognitiveRouter(knowledge_graph=kg)
        plan = SemanticQueryPlan(
            subject="Terra", target_entity="Terra",
            operation="count", relation="has_member", target_type="satellite",
        )
        result = router._count_from_knowledge_graph(
            ["Terra"], ["satelliti"], plan)
        assert result is not None
        answer, confidence, doubt = result
        assert "44" not in answer
        assert "elementi" not in answer.lower()
