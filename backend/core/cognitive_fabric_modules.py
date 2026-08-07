from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from core.cognitive_fabric import CognitiveExecutionFabric, CognitiveModule
from core.cognitive_fabric_models import EventPriority, ModuleStatus

log = logging.getLogger("aeon.fabric.modules")


class LanguageFabricModule(CognitiveModule):
    def __init__(self, fabric: CognitiveExecutionFabric,
                 language_cognition=None, language_generator=None,
                 language_acquisition=None, semantic_language_engine=None,
                 grammar_engine=None, multilingual_mapper=None) -> None:
        super().__init__("language_engine", fabric)
        self._cognition = language_cognition
        self._generator = language_generator
        self._acquisition = language_acquisition
        self._semantic = semantic_language_engine
        self._grammar = grammar_engine
        self._multilingual = multilingual_mapper

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        action = payload.get("action", "understand")
        text = payload.get("text", "")

        if action == "understand" and self._cognition:
            result = self._cognition.process_text(text)
            confidence = getattr(result, "confidence", 0.5) if hasattr(result, "confidence") else 0.5
            self.publish_event("text_understood", proposed_state={"last_utterance": text},
                               confidence=confidence)
            return {"confidence": confidence, "result": str(result)}

        if action == "generate" and self._generator:
            result = self._generator.generate(text)
            return {"confidence": 0.7, "result": str(result)}

        if action == "semantic" and self._semantic:
            result = self._semantic.process(text)
            return {"confidence": 0.6, "result": str(result)}

        return {"confidence": 0.0, "result": ""}


class MemoryFabricModule(CognitiveModule):
    def __init__(self, fabric: CognitiveExecutionFabric,
                 evolutionary_memory=None, learning_engine=None,
                 procedural_memory=None, adaptation_tracker=None) -> None:
        super().__init__("memory_engine", fabric)
        self._memory = evolutionary_memory
        self._learning = learning_engine
        self._procedural = procedural_memory
        self._adaptation = adaptation_tracker

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        action = payload.get("action", "recall")
        query = payload.get("query", "")

        if action == "recall" and self._memory:
            items = self._memory.search(query, top_k=5)
            return {"confidence": 0.8, "items": len(items)}

        if action == "consolidate" and self._memory:
            count = self._memory.consolidate()
            self.publish_event("memory_consolidated", confidence=0.7,
                               metadata={"consolidated": count})
            return {"confidence": 0.7, "consolidated": count}

        return {"confidence": 0.0, "items": 0}


class OntologyFabricModule(CognitiveModule):
    def __init__(self, fabric: CognitiveExecutionFabric,
                 ontology_engine=None, knowledge_graph=None,
                 concept_space=None, semantic_graph=None) -> None:
        super().__init__("ontology_engine", fabric)
        self._ontology = ontology_engine
        self._kg = knowledge_graph
        self._concept_space = concept_space
        self._semantic_graph = semantic_graph

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        action = payload.get("action", "query")
        entity = payload.get("entity", "")

        if action == "query" and self._ontology:
            result = self._ontology.query(entity)
            return {"confidence": 0.7, "result": str(result)}

        if action == "create_concept" and self._ontology:
            concept = payload.get("concept", "")
            result = self._ontology.create_concept(concept)
            self.publish_event("concept_created", confidence=0.8,
                               metadata={"concept": concept})
            return {"confidence": 0.8, "created": result}

        if action == "find_path" and self._ontology:
            from_entity = payload.get("from", "")
            to_entity = payload.get("to", "")
            path = self._ontology.find_path(from_entity, to_entity)
            return {"confidence": 0.6, "path": path}

        return {"confidence": 0.0}


class ReasoningFabricModule(CognitiveModule):
    def __init__(self, fabric: CognitiveExecutionFabric,
                 reasoning_engine=None, reasoning_module=None) -> None:
        super().__init__("reasoning_engine", fabric)
        self._engine = reasoning_engine
        self._module = reasoning_module

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        action = payload.get("action", "deduce")
        premises = payload.get("premises", [])
        query = payload.get("query", "")

        if action == "deduce" and self._engine:
            result = self._engine.deduce(premises, query)
            confidence = getattr(result, "confidence", 0.5) if hasattr(result, "confidence") else 0.5
            self.publish_event("reasoning_completed", confidence=confidence,
                               metadata={"action": action})
            return {"confidence": confidence, "result": str(result)}

        if action == "analogy" and self._engine:
            source = payload.get("source", "")
            target = payload.get("target", "")
            result = self._engine.analogy(source, target)
            return {"confidence": 0.5, "result": str(result)}

        return {"confidence": 0.0, "result": ""}


class WorldModelFabricModule(CognitiveModule):
    def __init__(self, fabric: CognitiveExecutionFabric,
                 world_model=None) -> None:
        super().__init__("world_model", fabric)
        self._world_model = world_model

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return {"confidence": 0.5, "status": "ok"}


class IdentityFabricModule(CognitiveModule):
    def __init__(self, fabric: CognitiveExecutionFabric,
                 identity_module=None, narrative_identity=None,
                 self_model=None) -> None:
        super().__init__("identity_engine", fabric)
        self._identity = identity_module
        self._narrative = narrative_identity
        self._self_model = self_model

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        action = payload.get("action", "status")

        if action == "stability" and self._identity:
            stability = self._identity.stability
            return {"confidence": 0.8, "stability": stability}

        return {"confidence": 0.5, "stability": 0.5}


class CuriosityFabricModule(CognitiveModule):
    def __init__(self, fabric: CognitiveExecutionFabric,
                 curiosity_engine=None) -> None:
        super().__init__("curiosity_engine", fabric)
        self._curiosity = curiosity_engine

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if self._curiosity:
            gaps = self._curiosity.knowledge_gaps
            score = self._curiosity.curiosity_score
            return {"confidence": 0.6, "gaps": len(gaps), "score": score}
        return {"confidence": 0.0, "gaps": 0, "score": 0.0}


class PlanningFabricModule(CognitiveModule):
    def __init__(self, fabric: CognitiveExecutionFabric,
                 goal_manager=None, goal_generator=None,
                 decision_engine=None) -> None:
        super().__init__("planning_engine", fabric)
        self._goals = goal_manager
        self._goal_gen = goal_generator
        self._decisions = decision_engine

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        action = payload.get("action", "status")

        if action == "goals" and self._goals:
            active = sum(1 for g in self._goals.goals if g.active)
            return {"confidence": 0.7, "active_goals": active}

        if action == "decide" and self._decisions:
            options = payload.get("options", [])
            result = self._decisions.evaluate(options)
            return {"confidence": 0.6, "decision": str(result)}

        return {"confidence": 0.0}


class SimulationFabricModule(CognitiveModule):
    def __init__(self, fabric: CognitiveExecutionFabric,
                 simulation_engine=None, simulation_module=None) -> None:
        super().__init__("simulation_engine", fabric)
        self._engine = simulation_engine
        self._module = simulation_module

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return {"confidence": 0.5, "status": "idle"}


class CapabilityFabricModule(CognitiveModule):
    def __init__(self, fabric: CognitiveExecutionFabric,
                 plugin_registry=None) -> None:
        super().__init__("capability_engine", fabric)
        self._plugins = plugin_registry

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        action = payload.get("action", "list")

        if action == "list" and self._plugins:
            caps = self._plugins.list_capabilities()
            return {"confidence": 0.8, "capabilities": len(caps)}

        return {"confidence": 0.5, "capabilities": 0}


class LearningFabricModule(CognitiveModule):
    def __init__(self, fabric: CognitiveExecutionFabric,
                 learning_engine=None, meta_learning=None) -> None:
        super().__init__("learning_engine", fabric)
        self._learning = learning_engine
        self._meta = meta_learning

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return {"confidence": 0.5, "status": "idle"}
