from typing import Any, Dict, List

import pytest

from aeon_core.cognitive_object import (
    CognitiveObject, ObjectType, SourceInfo, Relation,
)
from aeon_core.neural.language_network import LanguageNetwork as NaiveLanguageNetwork
from aeon_core.neural.concept_network import ConceptNetwork as NaiveConceptNetwork
from aeon_core.memory.memory_system import (
    WorkingMemory, SemanticMemory, EpisodicMemory, MemorySystem,
)
from aeon_core.ontology.knowledge_graph import KnowledgeGraph
from aeon_core.reasoning.inference_engine import InferenceEngine
from aeon_core.metacognition.evaluator import MetacognitiveEvaluator
from aeon_core.ethics.ethical_core import EthicalCore


@pytest.fixture
def lang() -> NaiveLanguageNetwork:
    return NaiveLanguageNetwork()


@pytest.fixture
def concepts(lang: NaiveLanguageNetwork) -> NaiveConceptNetwork:
    return NaiveConceptNetwork(lang)


@pytest.fixture
def working_memory() -> WorkingMemory:
    return WorkingMemory(capacity=10)


@pytest.fixture
def semantic_memory() -> SemanticMemory:
    return SemanticMemory()


@pytest.fixture
def episodic_memory() -> EpisodicMemory:
    return EpisodicMemory(capacity=50)


@pytest.fixture
def memory_system(working_memory, semantic_memory, episodic_memory) -> MemorySystem:
    return MemorySystem(working_memory, semantic_memory, episodic_memory)


@pytest.fixture
def graph(lang: NaiveLanguageNetwork) -> KnowledgeGraph:
    return KnowledgeGraph(language=lang)


@pytest.fixture
def inference() -> InferenceEngine:
    return InferenceEngine()


@pytest.fixture
def evaluator() -> MetacognitiveEvaluator:
    return MetacognitiveEvaluator()


@pytest.fixture
def ethics() -> EthicalCore:
    return EthicalCore()


@pytest.fixture
def acqua_core(lang, concepts, memory_system, graph, inference, evaluator, ethics):
    from aeon_core.core import AeonCore
    from aeon_core.memory.memory_system import MemorySystem

    core = AeonCore()
    core.language = lang
    core.concepts = concepts
    core.memory = memory_system
    core.graph = graph
    core.inference = inference
    core.evaluator = evaluator
    core.ethics = ethics
    return core


@pytest.fixture
def sample_concept() -> CognitiveObject:
    return CognitiveObject(
        concept="acqua",
        type=ObjectType.CONCEPT,
        source=SourceInfo(origin="text_input"),
        confidence=0.6,
        properties={
            "formula": "H2O",
        },
    )


@pytest.fixture
def sample_fact_boiling() -> CognitiveObject:
    obj = CognitiveObject(
        concept="acqua_boiling_point",
        type=ObjectType.FACT,
        source=SourceInfo(origin="text_input"),
        confidence=0.8,
        properties={
            "subject": "acqua", "predicate": "boiling_point", "value": 100.0, "unit": "°C",
        },
    )
    obj.relations.append(Relation(
        predicate="property_of", target_id="", confidence=0.8, source="pattern_extraction",
    ))
    return obj


@pytest.fixture
def sample_fact_freezing() -> CognitiveObject:
    obj = CognitiveObject(
        concept="acqua_freezing_point",
        type=ObjectType.FACT,
        source=SourceInfo(origin="text_input"),
        confidence=0.8,
        properties={
            "subject": "acqua", "predicate": "freezing_point", "value": 0.0, "unit": "°C",
        },
    )
    obj.relations.append(Relation(
        predicate="property_of", target_id="", confidence=0.8, source="pattern_extraction",
    ))
    return obj


@pytest.fixture
def populated_graph(graph: KnowledgeGraph, sample_concept: CognitiveObject,
                    sample_fact_boiling: CognitiveObject) -> KnowledgeGraph:
    graph.add_object(sample_concept)
    graph.add_object(sample_fact_boiling)
    return graph
