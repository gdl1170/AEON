from __future__ import annotations

import logging

import numpy as np

from core.cognitive_orchestrator_v2 import CognitiveOrchestratorV2
from core.cognitive_response_engine import CognitiveResponseEngine
from core.state_manager import get_state
from core.interaction_controller import InteractionController

log = logging.getLogger("aeon")

_sm = get_state()

engine = _sm.engine
memory = _sm.memory
learning = _sm.learning
ontology = _sm.ontology
knowledge_graph = _sm.knowledge_graph
procedural_memory = _sm.procedural_memory
adaptation_tracker = _sm.adaptation_tracker
reasoning_engine = _sm.reasoning_engine
attention = _sm.attention
simulation_engine = _sm.simulation_engine
meta_cognition = _sm.meta_cognition
value_system = _sm.value_system
goal_generator = _sm.goal_generator
decision_engine = _sm.decision_engine
creative_synthesis = _sm.creative_synthesis
social_cognition = _sm.social_cognition
narrative_identity = _sm.narrative_identity
cognitive_economy = _sm.cognitive_economy
global_workspace = _sm.global_workspace
observatory = _sm.observatory

cre = CognitiveResponseEngine()
orchestrator_v2 = CognitiveOrchestratorV2(
    engine=engine,
    memory=memory,
    ontology=ontology,
    knowledge_graph=knowledge_graph,
    reasoning_engine=reasoning_engine,
    reasoning_module=_sm.reasoning,
    simulation_module=_sm.simulation,
    simulation_engine=simulation_engine,
    language_cognition=_sm.language_cognition,
    semantic_graph=_sm.semantic_graph,
    creativity=creative_synthesis,
)

meta = _sm.meta
evaluator = _sm.evaluator
budget = _sm.budget
identity = _sm.identity
identity_evolution = _sm.identity_evolution
bootstrap = _sm.bootstrap
lineage = _sm.lineage
capability = _sm.capability
state = _sm.state
scanner = _sm.scanner
file_parser = _sm.file_parser
orchestrator = _sm.orchestrator
reasoning = _sm.reasoning
simulation = _sm.simulation
autonomy = _sm.autonomy
exploration = _sm.exploration
progression = _sm.progression
communication = _sm.communication
plugins = _sm.plugins
self_model = _sm.self_model
goal_manager = _sm.goal_manager
world_model = _sm.world_model
curiosity_engine = _sm.curiosity_engine
motivation = _sm.motivation
reflection = _sm.reflection
knowledge_validation = _sm.knowledge_validation
time_engine = _sm.time_engine
experience_engine = _sm.experience_engine
stability_engine = _sm.stability_engine
maturity_engine = _sm.maturity_engine
truth_engine = _sm.truth_engine
coherence_engine = _sm.coherence_engine
runtime = _sm.runtime
scheduler = _sm.scheduler
message_bus = _sm.message_bus
thought_engine = _sm.thought_engine
semantic_graph = _sm.semantic_graph
language_cognition = _sm.language_cognition
language_generator = _sm.language_generator
language_learning = _sm.language_learning
internal_language = _sm.internal_language
concept_formation = _sm.concept_formation
concept_space = _sm.concept_space
internal_representation = _sm.internal_representation
multilingual_mapper = _sm.multilingual_mapper
semantic_language_engine = _sm.semantic_language_engine
language_acquisition = _sm.language_acquisition
grammar_engine = _sm.grammar_engine
language_state = _sm.language_state
language_evolution_state = _sm.language_evolution_state
reality_alignment = _sm.reality_alignment
concept_emergence = _sm.concept_emergence
dynamic_concept_space = _sm.dynamic_concept_space
meta_learning = _sm.meta_learning
evolution_controller = _sm.evolution_controller
knowledge_generation = _sm.knowledge_generation
user_model = _sm.user_model
user_interface = _sm.user_interface
explanation_engine = _sm.explanation_engine
neural_specialization = _sm.neural_specialization
neural_plasticity = _sm.neural_plasticity
neural_population = _sm.neural_population
concept_space_engine = _sm.concept_space_engine
language_evolution = _sm.language_evolution
self_organization = _sm.self_organization
collective_intelligence = _sm.collective_intelligence
cognitive_state = _sm.cognitive_state
validation = _sm.validation
kacf_engine = getattr(_sm, 'kacf_engine', None)
kacf_orchestrator = getattr(_sm, 'kacf_orchestrator', None)
acef_engine = getattr(_sm, 'acef_engine', None)
cmc = getattr(_sm, 'cmc', None)
fabric = getattr(_sm, 'fabric', None)
fabric_runtime = getattr(_sm, 'fabric_runtime', None)

# ── Perception lifecycle owner (injected by main.py at startup) ──
# The PerceptionManager owns the web-scanner background loop. It is created
# in main.py (so boot stays independent from external acquisition) and
# registered here so API routes can start it on demand (e.g. /web/schedule).
perception = None

# ── Cognitive cycle (prediction → error → learning → revision) ──
prediction_engine = getattr(_sm, 'prediction_engine', None)
memory_of_change = getattr(_sm, 'memory_of_change', None)
cognitive_cycle = getattr(_sm, 'cognitive_cycle', None)

# ── Service interfaces (Protocol-based, injectable) ──
services = getattr(_sm, 'services', None)
learning_controller = getattr(_sm, 'learning_controller', None)
reflection_engine = getattr(_sm, 'reflection_engine', None)
experience_replay = getattr(_sm, 'experience_replay', None)
state_analyzer = getattr(_sm, 'state_analyzer', None)
interaction_orchestrator = getattr(_sm, 'interaction_orchestrator', None)
interaction_controller = getattr(_sm, 'interaction_controller', None) or InteractionController(
    curiosity_engine=curiosity_engine,
)
cognitive_transparency = getattr(_sm, 'cognitive_transparency', None)
sufficiency_engine = getattr(_sm, 'sufficiency_engine', None)
neural_observatory = getattr(_sm, 'neural_observatory', None)

cognitive_router = getattr(_sm, 'cognitive_router', None)
trace = getattr(cognitive_router, 'trace', None) if cognitive_router else None
retrieval_trace = getattr(cognitive_router, 'retrieval_trace', None) if cognitive_router else None
intent_classifier = getattr(_sm, 'intent_classifier', None)
query_normalizer = getattr(_sm, 'query_normalizer', None)

accf_thinking = getattr(_sm, 'accf_thinking', None)
accf_telling = getattr(_sm, 'accf_telling', None)
accf_bus = getattr(_sm, 'accf_bus', None)

conversation_learning = getattr(_sm, 'conversation_learning', None)

document_provenance = getattr(_sm, 'document_provenance', None)

abstract_reasoning_layer = getattr(_sm, 'abstract_reasoning_layer', None)

cognitive_problem_solver = getattr(_sm, 'cognitive_problem_solver', None)

# ── LIL (Language Interface Layer) ──
air = getattr(_sm, 'air', None)
uncertainty_realizer = getattr(_sm, 'uncertainty_realizer', None)
communication_planner = getattr(_sm, 'communication_planner', None)
feedback_learner = getattr(_sm, 'feedback_learner', None)
contradiction_objects = getattr(_sm, 'contradiction_objects', None)
lil_interface = getattr(_sm, 'lil_interface', None)

# ── Ethics modules ──
ethical_router = getattr(_sm, 'ethical_router', None)
ethical_nudge = getattr(_sm, 'ethical_nudge', None)
ethics_review_board = getattr(_sm, 'ethics_review_board', None)
dilemma_resolver = getattr(_sm, 'dilemma_resolver', None)

# ── ACOS (AEON Cognitive Operating System) ──
acos = getattr(_sm, 'acos', None)
