from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import numpy as np

log = logging.getLogger("aeon")


class CognitiveService:
    def __init__(self, engine, learning, meta, evaluator, budget, event_bus=None):
        self._engine = engine
        self._learning = learning
        self._meta = meta
        self._evaluator = evaluator
        self._budget = budget
        self._event_bus = event_bus

    @property
    def engine(self): return self._engine
    @property
    def learning(self): return self._learning
    @property
    def meta_network(self): return self._meta
    @property
    def evaluator(self): return self._evaluator
    @property
    def budget(self): return self._budget

    def embed_text(self, text: str) -> np.ndarray:
        result = self._engine.embed_text(text)
        if self._event_bus:
            self._event_bus.publish("cognitive.thought", {"text": text[:100], "embedding_shape": result.shape},
                                    source="cognitive", correlation_id=None)
        return result

    def process_question(self, embedding: np.ndarray) -> Any:
        result = self._engine.process_question(embedding)
        if self._event_bus:
            self._event_bus.publish("cognitive.evaluated", {"embedding_shape": embedding.shape},
                                    source="cognitive")
        return result

    def generate_response_structured(self, processed, analysis, memory, neural_lm, conversation_context):
        return self._engine.generate_response_structured(processed, analysis, memory=memory, neural_lm=neural_lm, conversation_context=conversation_context)

    def learn_from_experience(self, embedding: np.ndarray, error: float, doubt: float) -> None:
        self._engine.learn_from_experience(embedding, error, doubt)

    def get_network_graph(self) -> Dict:
        return self._engine.get_network_graph()

    def get_activation_data(self) -> Dict:
        return self._engine.get_activation_data()

    def get_state(self) -> Dict:
        state = {}
        try:
            state["engine"] = self._engine.get_state()
        except Exception:
            state["engine"] = {}
        try:
            state["learning"] = self._learning.get_learning_state()
        except Exception:
            state["learning"] = {}
        try:
            state["meta"] = self._meta.get_state()
        except Exception:
            state["meta"] = {}
        try:
            state["evaluator"] = self._evaluator.get_state()
        except Exception:
            state["evaluator"] = {}
        try:
            state["budget"] = self._budget.get_state()
        except Exception:
            state["budget"] = {}
        return state


class MemoryService:
    def __init__(self, memory, cmc, knowledge_validation, experience_engine, event_bus=None):
        self._memory = memory
        self._cmc = cmc
        self._knowledge_validation = knowledge_validation
        self._experience_engine = experience_engine
        self._event_bus = event_bus

    @property
    def memory(self): return self._memory
    @property
    def cmc(self): return self._cmc
    @property
    def knowledge_validation(self): return self._knowledge_validation
    @property
    def experience_engine(self): return self._experience_engine

    def retrieve(self, embedding: np.ndarray, top_k: int = 5) -> List:
        results = self._memory.retrieve(embedding, top_k=top_k)
        if self._event_bus:
            self._event_bus.publish("memory.retrieved", {"top_k": top_k, "count": len(results)},
                                    source="memory")
        return results

    def store_experience(self, analysis, answer, confidence, error) -> None:
        self._memory.store_experience(analysis, answer, confidence, error)
        if self._event_bus:
            self._event_bus.publish("memory.stored", {"confidence": confidence, "error": error},
                                    source="memory")

    def get_all_memory(self) -> Dict:
        return self._memory.get_all_memory()


class ReasoningService:
    def __init__(self, reasoning, reasoning_engine, simulation, simulation_engine, event_bus=None):
        self._reasoning = reasoning
        self._reasoning_engine = reasoning_engine
        self._simulation = simulation
        self._simulation_engine = simulation_engine
        self._event_bus = event_bus

    @property
    def reasoning(self): return self._reasoning
    @property
    def reasoning_engine(self): return self._reasoning_engine
    @property
    def simulation(self): return self._simulation
    @property
    def simulation_engine(self): return self._simulation_engine

    def deduce(self, premises: List[str], query: str) -> Any:
        result = self._reasoning.deduce(premises, query)
        if self._event_bus:
            self._event_bus.publish("reasoning.deduced", {"premises": premises[:3], "query": query[:50]},
                                    source="reasoning")
        return result

    def induce(self, premises: List[str]) -> Any:
        result = self._reasoning.induce(premises)
        if self._event_bus:
            self._event_bus.publish("reasoning.induced", {"premises": premises[:3]}, source="reasoning")
        return result

    def analogize(self, source: str, target: str) -> Any:
        result = self._reasoning.analogize(source, target)
        if self._event_bus:
            self._event_bus.publish("reasoning.analogized", {"source": source[:50], "target": target[:50]},
                                    source="reasoning")
        return result

    def simulate(self, hypothesis: str, context: Optional[Dict] = None) -> Any:
        result = self._simulation.simulate(hypothesis, context=context)
        if self._event_bus:
            self._event_bus.publish("reasoning.simulated", {"hypothesis": hypothesis[:50]},
                                    source="reasoning")
        return result

    def get_state(self) -> Dict:
        state = {}
        try:
            state["reasoning"] = self._reasoning.get_state()
        except Exception:
            state["reasoning"] = {}
        try:
            state["reasoning_engine"] = self._reasoning_engine.get_state()
        except Exception:
            state["reasoning_engine"] = {}
        try:
            state["simulation"] = self._simulation.get_state()
        except Exception:
            state["simulation"] = {}
        try:
            state["simulation_engine"] = self._simulation_engine.get_state()
        except Exception:
            state["simulation_engine"] = {}
        return state


class LanguageService:
    def __init__(self, language_cognition, language_generator, language_acquisition,
                 language_learning, grammar_engine, semantic_language_engine,
                 internal_language, multilingual_mapper, event_bus=None):
        self._language_cognition = language_cognition
        self._language_generator = language_generator
        self._language_acquisition = language_acquisition
        self._language_learning = language_learning
        self._grammar_engine = grammar_engine
        self._semantic_language_engine = semantic_language_engine
        self._internal_language = internal_language
        self._multilingual_mapper = multilingual_mapper
        self._event_bus = event_bus

    @property
    def language_cognition(self): return self._language_cognition
    @property
    def language_generator(self): return self._language_generator
    @property
    def language_acquisition(self): return self._language_acquisition
    @property
    def language_learning(self): return self._language_learning
    @property
    def grammar_engine(self): return self._grammar_engine
    @property
    def semantic_language_engine(self): return self._semantic_language_engine
    @property
    def internal_language(self): return self._internal_language
    @property
    def multilingual_mapper(self): return self._multilingual_mapper

    def understand(self, text: str, embedding: np.ndarray) -> Optional[Dict]:
        try:
            result = self._language_cognition.understand(text, embedding)
            if self._event_bus and result:
                self._event_bus.publish("language.understood", {"text": text[:100],
                                        "comprehension": result.get("comprehension", 0)},
                                        source="language")
            return result
        except Exception:
            return None

    def generate(self, concept, context: Optional[Dict] = None) -> str:
        text = self._language_generator.generate(concept, context)
        if self._event_bus:
            self._event_bus.publish("language.generated", {"concept": str(concept)[:50],
                                    "text": text[:100]}, source="language")
        return text

    def translate(self, text: str, from_lang: str, to_lang: str) -> str:
        return self._language_acquisition.translate_text(text, from_lang, to_lang)

    def get_state(self) -> Dict:
        state = {}
        for name, obj in [
            ("language_cognition", self._language_cognition),
            ("language_generator", self._language_generator),
            ("language_acquisition", self._language_acquisition),
            ("language_learning", self._language_learning),
            ("grammar_engine", self._grammar_engine),
            ("semantic_language_engine", self._semantic_language_engine),
            ("internal_language", self._internal_language),
            ("multilingual_mapper", self._multilingual_mapper),
        ]:
            try:
                state[name] = obj.get_state()
            except Exception:
                try:
                    state[name] = obj.to_dict()
                except Exception:
                    state[name] = {}
        return state


class IdentityService:
    def __init__(self, identity, self_model, narrative_identity):
        self._identity = identity
        self._self_model = self_model
        self._narrative_identity = narrative_identity

    @property
    def identity(self): return self._identity
    @property
    def self_model(self): return self._self_model
    @property
    def narrative_identity(self): return self._narrative_identity

    def update(self, embedding: np.ndarray, error: float, magnitude: float) -> None:
        self._identity.update(embedding, error, magnitude)

    def get_identity(self) -> Dict:
        return self._identity.get_identity()

    def get_state(self) -> Dict:
        state = {}
        try:
            state["identity"] = self._identity.get_identity()
        except Exception:
            state["identity"] = {}
        try:
            state["self_model"] = {
                "capabilities": dict(self._self_model.capabilities),
            }
        except Exception:
            state["self_model"] = {}
        try:
            state["narrative_identity"] = self._narrative_identity.get_state()
        except Exception:
            state["narrative_identity"] = {}
        return state


class GoalService:
    def __init__(self, goal_manager, goal_generator, curiosity_engine, motivation):
        self._goal_manager = goal_manager
        self._goal_generator = goal_generator
        self._curiosity_engine = curiosity_engine
        self._motivation = motivation

    @property
    def goal_manager(self): return self._goal_manager
    @property
    def goal_generator(self): return self._goal_generator
    @property
    def curiosity_engine(self): return self._curiosity_engine
    @property
    def motivation(self): return self._motivation

    def get_highest_priority_goal(self) -> Any:
        return self._goal_manager.get_highest_priority_goal()

    def derive_goals_from_experience(self, **kwargs) -> None:
        self._goal_manager.derive_goals_from_experience(**kwargs)

    def update_motivation(self, **kwargs) -> None:
        self._motivation.update_drives(**kwargs)

    def compute_curiosity(self, **kwargs) -> float:
        return self._curiosity_engine.compute_curiosity(**kwargs)

    def get_state(self) -> Dict:
        state = {}
        try:
            state["goal_manager"] = self._goal_manager.get_state()
        except Exception:
            state["goal_manager"] = {}
        try:
            state["goal_generator"] = self._goal_generator.get_state()
        except Exception:
            state["goal_generator"] = {}
        try:
            state["curiosity"] = self._curiosity_engine.get_state()
        except Exception:
            state["curiosity"] = {}
        try:
            state["motivation"] = self._motivation.get_state()
        except Exception:
            state["motivation"] = {}
        return state


class RelevanceService:
    def __init__(self, semantic_relevance_validator, domain_alignment, event_bus=None):
        self._validator = semantic_relevance_validator
        self._domain_alignment = domain_alignment
        self._event_bus = event_bus

    @property
    def validator(self): return self._validator
    @property
    def domain_alignment(self): return self._domain_alignment

    def validate(self, query, resolved_concepts, retrieved_chunks):
        report, gap = self._validator.validate(query, resolved_concepts, retrieved_chunks)
        if self._event_bus:
            self._event_bus.publish(
                "relevance.validated",
                {
                    "accepted": len(report.validated_documents),
                    "rejected": len(report.rejected_documents),
                    "avg_score": report.average_score,
                    "action": report.recommended_action,
                },
                source="relevance",
            )
        return report, gap

    def get_state(self) -> Dict:
        try:
            return self._validator.get_state()
        except Exception:
            return {}


class ServiceContainer:
    def __init__(self, state):
        self._state = state
        self._services: Dict[str, object] = {}
        self._event_bus = getattr(state, 'event_bus', None)

    def build(self) -> None:
        s = self._state
        eb = self._event_bus
        self._services["cognitive"] = CognitiveService(
            s.engine, s.learning, s.meta, s.evaluator, s.budget, event_bus=eb,
        )
        self._services["memory"] = MemoryService(
            s.memory, s.cmc, s.knowledge_validation, s.experience_engine, event_bus=eb,
        )
        self._services["reasoning"] = ReasoningService(
            s.reasoning, s.reasoning_engine, s.simulation, s.simulation_engine, event_bus=eb,
        )
        self._services["language"] = LanguageService(
            s.language_cognition, s.language_generator, s.language_acquisition,
            s.language_learning, s.grammar_engine, s.semantic_language_engine,
            s.internal_language, s.multilingual_mapper, event_bus=eb,
        )
        self._services["identity"] = IdentityService(
            s.identity, s.self_model, s.narrative_identity,
        )
        self._services["goals"] = GoalService(
            s.goal_manager, s.goal_generator, s.curiosity_engine, s.motivation,
        )
        self._services["relevance"] = RelevanceService(
            getattr(s, 'semantic_relevance_validator', None),
            getattr(s, 'domain_alignment', None),
            event_bus=eb,
        )

    @property
    def event_bus(self):
        return self._event_bus

    @property
    def cognitive(self) -> CognitiveService:
        return self._services.get("cognitive")

    @property
    def memory(self) -> MemoryService:
        return self._services.get("memory")

    @property
    def reasoning(self) -> ReasoningService:
        return self._services.get("reasoning")

    @property
    def language(self) -> LanguageService:
        return self._services.get("language")

    @property
    def identity(self) -> IdentityService:
        return self._services.get("identity")

    @property
    def goals(self) -> GoalService:
        return self._services.get("goals")

    @property
    def relevance(self) -> RelevanceService:
        return self._services.get("relevance")

    def get(self, name: str) -> object:
        return self._services.get(name)
