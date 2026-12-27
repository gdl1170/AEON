from __future__ import annotations

import logging
from typing import Any, Callable

from core.state_manager import get_state

log = logging.getLogger("aeon")


class _LazyState:
    """Lazy proxy over the global AEON state.

    AD-3: importing this module (and thus the API package) must not construct
    the cognitive state nor load the embedding model. The proxy resolves
    ``get_state()`` only on first attribute access, which happens at request
    runtime.
    """

    _instance: "_LazyState | None" = None

    def __new__(cls) -> "_LazyState":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __getattr__(self, name: str) -> Any:
        return getattr(get_state(), name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name.startswith("_"):
            super().__setattr__(name, value)
            return
        setattr(get_state(), name, value)

    def __call__(self, *args, **kwargs) -> Any:
        return get_state()(*args, **kwargs)


class _LazyAttr:
    """Lazy resolver for a component of the global state (e.g. ``engine``).

    Resolved on every access: the state replaces its components on reset and
    snapshot load, and a cached object would keep serving the old one. Writes
    are forwarded to the component (``state.total_questions += 1`` must change
    the state, not this proxy). ``cache=True`` only for objects this module
    constructs itself (``cre``, ``orchestrator_v2``).
    """

    def __init__(self, resolver: Callable[[], Any], cache: bool = False) -> None:
        object.__setattr__(self, "_resolver", resolver)
        object.__setattr__(self, "_cache", cache)
        object.__setattr__(self, "_value", None)
        object.__setattr__(self, "_resolved", False)

    def _get(self) -> Any:
        if not self._cache:
            return self._resolver()
        if not self._resolved:
            object.__setattr__(self, "_value", self._resolver())
            object.__setattr__(self, "_resolved", True)
        return self._value

    def __getattr__(self, name: str) -> Any:
        return getattr(self._get(), name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name.startswith("_"):
            object.__setattr__(self, name, value)
            return
        setattr(self._get(), name, value)

    def __call__(self, *args, **kwargs) -> Any:
        return self._get()(*args, **kwargs)

    def __repr__(self) -> str:
        return repr(self._get())


_sm = _LazyState()


def _resolve(name: str) -> Callable[[], Any]:
    def resolver():
        sm = get_state()
        value = getattr(sm, name, None)
        if name == "interaction_controller" and value is None:
            from core.interaction_controller import InteractionController
            value = InteractionController(
                curiosity_engine=getattr(sm, "curiosity_engine", None),
            )
            try:  # one controller per state, not one per access
                setattr(sm, name, value)
            except Exception:
                log.debug("interaction_controller not attachable to state")
        return value

    return resolver


def _resolve_trace(name: str) -> Callable[[], Any]:
    def resolver():
        sm = get_state()
        router = getattr(sm, "cognitive_router", None)
        return getattr(router, name, None) if router else None

    return resolver


def _resolve_cre() -> Any:
    from core.cognitive_response_engine import CognitiveResponseEngine
    return CognitiveResponseEngine()


def _resolve_orchestrator_v2() -> Any:
    from core.cognitive_orchestrator_v2 import CognitiveOrchestratorV2
    sm = get_state()
    return CognitiveOrchestratorV2(
        engine=sm.engine,
        memory=sm.memory,
        ontology=sm.ontology,
        knowledge_graph=sm.knowledge_graph,
        reasoning_engine=sm.reasoning_engine,
        reasoning_module=sm.reasoning,
        simulation_module=sm.simulation,
        simulation_engine=sm.simulation_engine,
        language_cognition=sm.language_cognition,
        semantic_graph=sm.semantic_graph,
        creativity=sm.creative_synthesis,
    )


cre = _LazyAttr(_resolve_cre, cache=True)
orchestrator_v2 = _LazyAttr(_resolve_orchestrator_v2, cache=True)

# Direct `_sm.<attr>` aliases exposed as lazy proxies (module-level names used
# by route consumers).
acos = _LazyAttr(_resolve("acos"))
bootstrap = _LazyAttr(_resolve("bootstrap"))
capability = _LazyAttr(_resolve("capability"))
cognitive_cycle = _LazyAttr(_resolve("cognitive_cycle"))
identity = _LazyAttr(_resolve("identity"))
identity_evolution = _LazyAttr(_resolve("identity_evolution"))
lineage = _LazyAttr(_resolve("lineage"))
memory_of_change = _LazyAttr(_resolve("memory_of_change"))
observatory = _LazyAttr(_resolve("observatory"))
prediction_engine = _LazyAttr(_resolve("prediction_engine"))
self_model = _LazyAttr(_resolve("self_model"))
state = _LazyAttr(_resolve("state"))
validation = _LazyAttr(_resolve("validation"))


def __getattr__(name: str) -> Any:
    if name == "_sm":
        return _sm
    if name == "cre":
        return cre
    if name == "orchestrator_v2":
        return orchestrator_v2
    if name in _ALIAS_SET:
        return _LazyAttr(_resolve(name))
    if name == "trace":
        return _LazyAttr(_resolve_trace("trace"))
    if name == "retrieval_trace":
        return _LazyAttr(_resolve_trace("retrieval_trace"))
    raise AttributeError(f"module 'api.routes._shared' has no attribute {name!r}")


_ALIAS_SET = frozenset({
    "engine", "memory", "learning", "ontology", "knowledge_graph",
    "procedural_memory", "adaptation_tracker", "reasoning_engine", "attention",
    "simulation_engine", "meta_cognition", "value_system", "goal_generator",
    "decision_engine", "creative_synthesis", "social_cognition",
    "narrative_identity", "cognitive_economy", "global_workspace",
    "meta", "evaluator", "budget", "scanner", "file_parser", "orchestrator",
    "reasoning", "simulation", "autonomy", "exploration", "progression",
    "communication", "plugins", "goal_manager", "world_model",
    "curiosity_engine", "motivation", "reflection", "knowledge_validation",
    "time_engine", "experience_engine", "stability_engine", "maturity_engine",
    "truth_engine", "coherence_engine", "runtime", "scheduler", "message_bus",
    "thought_engine", "semantic_graph", "language_cognition",
    "language_generator", "language_learning", "internal_language",
    "concept_formation", "concept_space", "internal_representation",
    "multilingual_mapper", "semantic_language_engine", "language_acquisition",
    "grammar_engine", "language_state", "language_evolution_state",
    "symbol_memory",
    "reality_alignment", "concept_emergence", "dynamic_concept_space",
    "meta_learning", "evolution_controller", "knowledge_generation",
    "user_model", "user_interface", "explanation_engine",
    "neural_specialization", "neural_plasticity", "neural_population",
    "concept_space_engine", "language_evolution", "self_organization",
    "collective_intelligence", "cognitive_state", "kacf_engine",
    "kacf_orchestrator", "acef_engine", "cmc", "fabric", "fabric_runtime",
    "services", "learning_controller", "reflection_engine",
    "experience_replay", "state_analyzer", "interaction_orchestrator",
    "interaction_controller", "cognitive_transparency", "sufficiency_engine",
    "neural_observatory", "cognitive_router", "intent_classifier",
    "query_normalizer", "accf_thinking", "accf_telling", "accf_bus",
    "conversation_learning", "document_provenance",
    "abstract_reasoning_layer", "cognitive_problem_solver", "air",
    "uncertainty_realizer", "communication_planner", "feedback_learner",
    "contradiction_objects", "lil_interface", "ethical_router",
    "ethical_nudge", "ethics_review_board", "dilemma_resolver",
    "source_continuum", "source_reprocessing_engine",
})
