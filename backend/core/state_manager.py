from __future__ import annotations

import contextlib
import logging
import os
import threading
import time
from typing import Any, Dict, Optional

import numpy as np

from core.adaptation_memory import AdaptationTracker
from core.attention_mechanism import AttentionMechanism
from core.autonomy_module import AutonomyModule
from core.behavioral_adaptation import (
    BehavioralAdaptationEngine,
    ReasoningPolicyStore,
    _derive_reasoning_strategy,
    _sign_from_confidence,
    outcome_quality,
    primary_declared_strategy,
)
from core.budget_manager import BudgetManager
from core.candidate_knowledge import CandidateKnowledgeStore
from core.cognitive_adaptation import CognitiveAdaptationStore
from core.cognitive_bootstrap import CognitiveBootstrapEngine
from core.cognitive_capability import CognitiveCapabilityEngine
from core.cognitive_continuity import CognitiveContinuityStore
from core.cognitive_cycle import CognitiveCycle
from core.cognitive_engine import CognitiveEngine
from core.cognitive_lineage import SnapshotLineageEngine
from core.cognitive_memory_controller import CognitiveMemoryController
from core.cognitive_runtime import CognitiveRuntime
from core.cognitive_transparency import CognitiveTransparency
from core.cognitive_validation_framework import CognitiveValidationFramework
from core.coherence_engine import CoherenceEngine
from core.collective_intelligence import CollectiveIntelligence
from core.communication_api import CommunicationAPI
from core.concept_emergence_engine import ConceptEmergenceEngine
from core.concept_formation_engine import ConceptFormationEngine
from core.concept_space import ConceptSpace
from core.concept_space_engine import ConceptSpaceEngine
from core.conversation_learning import ConversationLearningEngine
from core.curiosity_engine import CuriosityEngine
from core.dynamic_concept_space import DynamicConceptSpace
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.episodic_memory import EpisodicMemory
from core.error_evaluator import ErrorEvaluator
from core.error_handling import log_silent_error
from core.event_bus import Event, EventBus
from core.evolution_controller import EvolutionController
from core.evolution_history import StateTransitionLedger
from core.evolutionary_continuity import EvolutionContinuityStore
from core.evolutionary_memory import EvolutionaryMemory
from core.experience_engine import ExperienceEngine
from core.experience_replay import ExperienceReplay
from core.explanation_engine import ExplanationEngine
from core.exploration_module import ExplorationModule
from core.file_parser import FileInfo, FileParser
from core.goal_manager import GoalManager
from core.grammar_engine import GrammarEngine
from core.identity_evolution_engine import IdentityEvolutionEngine
from core.identity_module import IdentityModule
from core.interaction_controller import InteractionController
from core.interaction_orchestrator import InteractionOrchestrator
from core.internal_language import InternalLanguage
from core.internal_representation import InternalRepresentationEngine
from core.internal_thought_engine import InternalThoughtEngine
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_generation_engine import KnowledgeGenerationEngine
from core.knowledge_memory_projection import KnowledgeMemoryProjection
from core.knowledge_reuse import KnowledgeReuseStore
from core.knowledge_validation import KnowledgeValidationEngine
from core.language_acquisition_engine import LanguageAcquisitionEngine
from core.language_cognition import LanguageCognition
from core.language_evolution_engine import LanguageEvolutionEngine
from core.language_generator import LanguageGenerator
from core.language_learning import LanguageLearning
from core.launch_policy import (
    acquire_canonical_writer_lock,
    authorize_launch_write,
    is_canonical_writer,
)
from core.launch_policy import (
    writer_lock_held as launch_writer_lock_held,
)
from core.learning_engine import LearningEngine
from core.maintenance import _MAINTENANCE_ACTIVATED_AT as _maintenance_activated_at
from core.maintenance import _MAINTENANCE_MODE as _maintenance_mode_flag
from core.maintenance import (
    CANONICAL_ARTIFACT,
    MaintenanceCapability,
    authorize_canonical_write,
    maintenance_write,
)
from core.maintenance import (
    maintenance_active_for as _maintenance_active_for,
)
from core.maintenance import (
    maintenance_mode as _maintenance_mode,
)
from core.maintenance import (
    set_maintenance_mode as _set_maintenance_mode,
)
from core.maturity_engine import MaturityEngine
from core.memory_of_change import MemoryOfChange
from core.memory_retrieval_controller import MemoryRetrievalController
from core.meta_learning_engine import MetaLearningEngine
from core.meta_network import MetaNetwork
from core.motivation_module import MotivationModule
from core.multilingual_mapper import MultilingualMapper
from core.neural_message_bus import NeuralMessageBus
from core.neural_plasticity import NeuralPlasticityEngine
from core.neural_population_engine import NeuralPopulationEngine
from core.neural_scheduler import NeuralScheduler
from core.neural_specialization import NeuralSpecializationEngine
from core.ontology_engine import OntologyEngine
from core.persistence import _save_incremental, load_state
from core.persistence_safety import RecoveryRequired
from core.plugin_registry import PluginRegistry
from core.prediction_engine import PredictionEngine
from core.procedural_memory import ProceduralMemory
from core.progression_module import ProgressionModule
from core.reality_alignment import RealityAlignment
from core.reasoning_engine import ReasoningEngine
from core.reasoning_memory import ReasoningMemory
from core.reasoning_module import ReasoningModule
from core.reflection_module import ReflectionModule
from core.self_correction import SelfCorrectionStore
from core.self_model import SelfModel
from core.self_organization_engine import SelfOrganizationEngine
from core.semantic_graph import SemanticGraph
from core.semantic_graph_projection import SemanticGraphProjection
from core.semantic_language_engine import SemanticLanguageEngine
from core.simulation_engine import SimulationEngine
from core.simulation_module import SimulationModule
from core.source_continuum import SourceContinuum
from core.stability_engine import StabilityEngine
from core.strategy_comparison import StrategyComparisonStore
from core.strategy_exploration_budget import StrategyExplorationBudget
from core.strategy_exploration_policy import StrategyExplorationPolicy
from core.synthesis_orchestrator import SynthesisOrchestrator
from core.time_engine import TimeEngine
from core.truth_engine import TruthEngine
from core.user_cognitive_interface import UserCognitiveInterface
from core.user_model import UserState
from core.web_scanner import WebScanner
from core.world_model import WorldModel
from models.cognitive_state import CognitiveState
from models.state import LanguageEvolutionState, LanguageState, SystemState

log = logging.getLogger("aeon")


def _json_safe(value: Any) -> Any:
    """Project an arbitrary payload onto a JSON-serialisable value.

    Event payloads carry live objects (e.g. CandidateKnowledge.provenance is a
    list of Provenance instances that reference their candidate), which cannot
    be written to a persistent store. Anything that is not already a plain JSON
    value is rendered as text, so the provenance survives as evidence instead of
    breaking the save of the whole artifact.
    """
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(v) for v in value]
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        try:
            return _json_safe(to_dict())
        except Exception as exc:
            # Not a silent swallow: a broken to_dict() means structured data is
            # degraded to a truncated string, which must be observable.
            log.warning("to_dict() failed for %s, degrading to str: %s",
                        type(value).__name__, exc)
    return str(value)[:240]


_save_lock = threading.Lock()
_save_done = threading.Event()
_SAVE_INTERVAL = 10.0
# Serialising the state holds the interpreter lock, so every question waits for
# it. After a save that took this long or more, automatic saves rest for a
# multiple of its duration; a forced save never waits.
_SLOW_SAVE_SECONDS = 0.5
_SAVE_REST_FACTOR = 10.0
_FORCE_SAVE_INTERVAL = 30.0

# Maintenance mode (AEON_MAINTENANCE_MODE=1): freezes canonical persistence.
# The live dev server's periodic_save_loop re-stamps _meta.written_at every
# ~30s (full save even when clean), which re-drifts the certified canonical
# after every re-cert while the server runs. With maintenance ON, every
# non-forced persist() is a no-op at the single choke-point, so backend/state.json
# is byte-stable during audit/recertification work.
#
# force=True is NOT an authorisation. While the freeze is on, a forced persist
# also needs a MaintenanceCapability from core.maintenance.maintenance_write,
# so the automatic shutdown flush (main.py) can no longer rewrite the certified
# blob on exit. Turning maintenance off resumes normal autosave.
#
# The policy itself lives in the dependency-free leaf module core.maintenance,
# so the sidecar write gate (core.state_artifacts) can consult the SAME decision
# without importing this heavy module (which lazily imports core.acos). These
# names stay importable from here: the documented public API
# core.state_manager.maintenance_mode() is unchanged.
#
# _MAINTENANCE_MODE below is a DEPRECATED import-time snapshot kept only for
# back-compat with code that imported it. It is NOT the write gate and it goes
# stale the moment set_maintenance_mode() runs. The gate is
# authorize_canonical_write(), which reads maintenance_mode() at call time.
_MAINTENANCE_MODE = _maintenance_mode_flag
_MAINTENANCE_ACTIVATED_AT = _maintenance_activated_at

set_maintenance_mode = _set_maintenance_mode
maintenance_mode = _maintenance_mode
maintenance_active_for = _maintenance_active_for


@contextlib.contextmanager
def maintenance_admin(purpose: str):
    """The ONE authorised path to write the canonical while the freeze is on.

    Automatic shutdown persistence does not come through here (it cannot: it
    holds no capability), which is what makes the certified blob byte-stable
    across an exit of a maintenance-mode runtime. An operator who genuinely
    needs to write under the freeze calls this explicitly, and every use is
    traced in ``core.maintenance.capability_trace()``.

    ``purpose`` is free text and lands in the trace: "why" is the operator's
    statement, the gate only verifies "who" and "what".
    """
    with maintenance_write(purpose, artifact=CANONICAL_ARTIFACT) as cap:
        yield cap


def setup_logging() -> None:
    level = getattr(logging, os.environ.get("AEON_LOG_LEVEL", "INFO").upper())
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )


def _rebuild_consolidated_index(memory) -> int:
    """Re-index restored consolidated items into the vector index.

    ``persistence.load_state`` assigns ``consolidated.items`` directly; the
    VectorIndex has no ids after a boot, so ``ConsolidatedMemory.search``
    (which uses the index above 50 items) returned nothing. Returns the
    number of ids added; idempotent.
    """
    consolidated = getattr(memory, "consolidated", None)
    index = getattr(consolidated, "_index", None)
    items = getattr(consolidated, "items", None)
    if index is None or not items:
        return 0
    known = set(getattr(index, "_ids", ()) or ())
    added = 0
    for item_id, item in items.items():
        if item_id in known:
            continue
        index.add(item_id, item.embedding)
        added += 1
    return added


class AEONState:
    def __init__(self, data_dir: Optional[str] = None) -> None:
        self._last_save_time = 0.0
        self._last_force_save = 0.0
        if data_dir is None:
            data_dir = os.environ.get("AEON_DATA_DIR")
        self.data_dir = os.path.abspath(data_dir) if data_dir else None
        self.event_bus = EventBus()
        self.engine = CognitiveEngine(n_neurons=20)
        self.memory = EvolutionaryMemory()
        self.learning = LearningEngine(self.engine, self.memory)
        self.meta = MetaNetwork()
        self.evaluator = ErrorEvaluator()
        self.budget = BudgetManager()
        self.identity = IdentityModule()
        self.state = SystemState()
        self.state.neuron_count = len(self.engine.neurons)
        self.state.connection_count = sum(len(n.connections) for n in self.engine.neurons.values())
        self.scanner = WebScanner(embed_fn=self.engine.embed_text)
        self.file_parser = FileParser()
        self.orchestrator = SynthesisOrchestrator(self.engine, self.memory, self.file_parser)

        self.reasoning = ReasoningModule(self.memory, embed_fn=self.engine.embed_text)
        self.simulation = SimulationModule(self.memory, embed_fn=self.engine.embed_text)
        self.autonomy = AutonomyModule(self.memory)
        self.exploration = ExplorationModule(self.memory, embed_fn=self.engine.embed_text)
        self.progression = ProgressionModule(self.memory)
        self.communication = CommunicationAPI(entity_id="aeon_primary")
        self.plugins = PluginRegistry()

        self.self_model = SelfModel(self.memory)
        self.goal_manager = GoalManager()
        self.world_model = WorldModel(self.memory)
        self.curiosity_engine = CuriosityEngine(self.memory, embed_fn=self.engine.embed_text)
        self.motivation = MotivationModule()
        self.reflection = ReflectionModule(self.memory)

        self.knowledge_validation = KnowledgeValidationEngine(self.memory)
        self.time_engine = TimeEngine()
        self.experience_engine = ExperienceEngine(self.memory)
        self.stability_engine = StabilityEngine()
        self.maturity_engine = MaturityEngine()
        self.truth_engine = TruthEngine()
        self.coherence_engine = CoherenceEngine()

        self.semantic_graph = SemanticGraph()
        self.ontology = OntologyEngine(embed_fn=self.engine.embed_text)
        self.knowledge_graph = EnhancedKnowledgeGraph()
        self.procedural_memory = ProceduralMemory(embed_fn=self.engine.embed_text)
        self.adaptation_tracker = AdaptationTracker()
        self.cognitive_adaptation = CognitiveAdaptationStore(data_dir=self.data_dir)
        self.knowledge_reuse = KnowledgeReuseStore(event_bus=self.event_bus, data_dir=self.data_dir)
        self.behavioral_adaptation = BehavioralAdaptationEngine(event_bus=self.event_bus, data_dir=self.data_dir)
        self.evolutionary_continuity = EvolutionContinuityStore(
            data_dir=self.data_dir,
            event_bus=self.event_bus,
        )
        self.cognitive_continuity = CognitiveContinuityStore(
            data_dir=self.data_dir,
            event_bus=self.event_bus,
        )
        self.reasoning_policy = ReasoningPolicyStore(event_bus=self.event_bus, data_dir=self.data_dir)
        self.strategy_exploration_budget = StrategyExplorationBudget()
        self.strategy_exploration_policy = StrategyExplorationPolicy(
            budget=self.strategy_exploration_budget,
        )
        self.strategy_comparison_store = StrategyComparisonStore(data_dir=self.data_dir)
        self.reasoning_engine = ReasoningEngine(embed_fn=self.engine.embed_text)
        self.reasoning_memory = ReasoningMemory()
        self.attention = AttentionMechanism(embed_fn=self.engine.embed_text)
        self.simulation_engine = SimulationEngine(embed_fn=self.engine.embed_text)
        self.internal_language = InternalLanguage()
        self.language_cognition = LanguageCognition(
            semantic_graph=self.semantic_graph,
            memory=self.memory,
        )
        self.language_generator = LanguageGenerator(
            language=self.language_cognition,
            semantic_graph=self.semantic_graph,
        )
        self.language_learning = LanguageLearning(
            morphology=self.language_cognition.morphology,
        )

        self.language_acquisition = LanguageAcquisitionEngine(
            embed_fn=self.engine.embed_text,
        )

        self.language_state = LanguageState()

        self.concept_space = ConceptSpace(embed_fn=self.engine.embed_text)
        self.internal_representation = InternalRepresentationEngine()
        self.multilingual_mapper = MultilingualMapper()
        self.semantic_language_engine = SemanticLanguageEngine(
            embed_fn=self.engine.embed_text,
            concept_space=self.concept_space,
            internal_repr=self.internal_representation,
            multilingual_mapper=self.multilingual_mapper,
            memory=self.memory,
        )
        self.language_evolution_state = LanguageEvolutionState()

        self.concept_emergence = ConceptEmergenceEngine(
            embed_fn=self.engine.embed_text,
        )
        self.dynamic_concept_space = DynamicConceptSpace(
            embed_fn=self.engine.embed_text,
        )
        self.meta_learning = MetaLearningEngine()
        self.evolution_controller = EvolutionController()
        self.knowledge_generation = KnowledgeGenerationEngine(
            embed_fn=self.engine.embed_text,
        )

        self.user_model = UserState()
        self.user_interface = UserCognitiveInterface()
        self.explanation_engine = ExplanationEngine()

        self.concept_formation = ConceptFormationEngine(
            embed_fn=self.engine.embed_text,
        )

        self.reality_alignment = RealityAlignment(
            embed_fn=self.engine.embed_text,
        )

        self.neural_specialization = NeuralSpecializationEngine(
            n_dims=self.engine.n_dims,
        )
        self.neural_plasticity = NeuralPlasticityEngine()
        self.neural_population = NeuralPopulationEngine(
            embed_fn=self.engine.embed_text,
        )

        self.concept_space_engine = ConceptSpaceEngine(
            embed_fn=self.engine.embed_text,
        )
        self.language_evolution = LanguageEvolutionEngine()
        self.self_organization = SelfOrganizationEngine()
        self.collective_intelligence = CollectiveIntelligence()
        self.cognitive_state = CognitiveState()

        self.identity_evolution = IdentityEvolutionEngine()
        self.bootstrap = CognitiveBootstrapEngine()
        self.lineage = SnapshotLineageEngine()
        self.capability = CognitiveCapabilityEngine()
        self.evolution_history = StateTransitionLedger()
        self.grammar_engine = GrammarEngine(self.language_acquisition)

        self.message_bus = NeuralMessageBus()
        self.scheduler = NeuralScheduler(
            embed_fn=self.engine.embed_text,
            message_bus=self.message_bus,
            num_workers=4,
        )
        self.thought_engine = InternalThoughtEngine(
            memory=self.memory,
            embed_fn=self.engine.embed_text,
        )
        self.runtime = CognitiveRuntime(embed_fn=self.engine.embed_text)

        from core.dcf.accf import ACCFConfig, ACCFEventBus, NarrativeGenerator, TellingEngine, ThinkingEngine

        self.accf_config = ACCFConfig.from_env()
        self.accf_bus = ACCFEventBus(self.accf_config)
        self.accf_narrative = NarrativeGenerator(self.accf_config)
        self.accf_thinking = ThinkingEngine(self.accf_config, self.accf_bus, self.accf_narrative)
        self.accf_telling = TellingEngine(self.accf_config, self.accf_bus, self.accf_narrative)

        self.conversation_learning = ConversationLearningEngine(
            embed_fn=self.engine.embed_text,
            memory=self.memory,
        )

        self.cmc = CognitiveMemoryController(
            memory=self.memory,
            ontology=self.ontology,
            procedural_memory=self.procedural_memory,
            experience_engine=self.experience_engine,
            knowledge_validation=self.knowledge_validation,
            embed_fn=self.engine.embed_text,
        )
        self.curiosity_engine.bind_cmc(self.cmc)
        self.memory_retrieval = MemoryRetrievalController(
            cmc=self.cmc,
            semantic_memory=self.semantic_graph,
            procedural_memory=self.procedural_memory,
            embed_fn=self.engine.embed_text,
        )

        from core.air import AIRRepresentationEngine
        from core.communication_intent import CommunicationIntentPlanner
        from core.contradiction_object import ContradictionObjectEngine
        from core.feedback_learner import FeedbackLearner
        from core.lil_interface import LILInterface
        from core.uncertainty_realizer import UncertaintyRealizer

        self.air = AIRRepresentationEngine(embed_fn=self.engine.embed_text)
        self.air.bind(
            semantic_graph=self.semantic_graph,
            knowledge_graph=self.knowledge_graph,
            ontology=self.ontology,
            cmc=self.cmc,
            multilingual_mapper=self.multilingual_mapper,
        )
        self.uncertainty_realizer = UncertaintyRealizer()
        self.feedback_learner = FeedbackLearner()
        self.contradiction_objects = ContradictionObjectEngine(
            cmc=self.cmc,
            uncertainty_realizer=self.uncertainty_realizer,
        )
        self.communication_planner = CommunicationIntentPlanner(
            air=self.air,
            uncertainty_realizer=self.uncertainty_realizer,
            grammar_engine=self.grammar_engine,
            language_generator=self.language_generator,
            semantic_language_engine=self.semantic_language_engine,
            feedback_learner=self.feedback_learner,
            multilingual_mapper=self.multilingual_mapper,
            language_acquisition=self.language_acquisition,
        )
        self.lil_interface = LILInterface(
            air=self.air,
            uncertainty_realizer=self.uncertainty_realizer,
            planner=self.communication_planner,
            feedback_learner=self.feedback_learner,
            contradiction_objects=self.contradiction_objects,
            language_cognition=self.language_cognition,
            semantic_language_engine=self.semantic_language_engine,
            conversation_learning=self.conversation_learning,
            cmc=self.cmc,
            multilingual_mapper=self.multilingual_mapper,
            embed_fn=self.engine.embed_text,
        )

        self.experience_replay = ExperienceReplay(
            memory=self.memory,
            concept_formation=self.concept_formation,
            event_bus=self.event_bus,
        )

        self.interaction_orchestrator = InteractionOrchestrator(
            embed_fn=self.engine.embed_text,
        )
        self.interaction_controller = InteractionController(
            curiosity_engine=self.curiosity_engine,
        )
        self.cognitive_transparency = CognitiveTransparency()

        self._init_ethics()

        self.interaction_orchestrator.bootstrap(
            engine=self.engine,
            memory=self.memory,
            ontology=self.ontology,
        )

        self.runtime.bind_modules(
            scheduler=self.scheduler,
            message_bus=self.message_bus,
            thought_engine=self.thought_engine,
            engine=self.engine,
            memory=self.memory,
            meta_network=self.meta,
            goal_manager=self.goal_manager,
            curiosity=self.curiosity_engine,
            reflection=self.reflection,
            autonomy=self.autonomy,
            evaluator=self.evaluator,
            identity=self.identity,
            world_model=self.world_model,
            stability=self.stability_engine,
            coherence=self.coherence_engine,
            semantic_graph=self.semantic_graph,
            language_cognition=self.language_cognition,
            language_generator=self.language_generator,
            language_learning=self.language_learning,
            internal_language=self.internal_language,
            language_acquisition=self.language_acquisition,
            concept_space=self.concept_space,
            internal_representation=self.internal_representation,
            multilingual_mapper=self.multilingual_mapper,
            semantic_language_engine=self.semantic_language_engine,
            concept_formation=self.concept_formation,
            reality_alignment=self.reality_alignment,
            neural_specialization=self.neural_specialization,
            neural_plasticity=self.neural_plasticity,
            event_bus=self.event_bus,
            accf_thinking=self.accf_thinking,
            accf_telling=self.accf_telling,
            accf_bus=self.accf_bus,
            experience_replay=self.experience_replay,
            meta_learning=self.meta_learning,
            self_organization=self.self_organization,
            concept_emergence=self.concept_emergence,
            cmc=self.cmc,
        )
        self.validation = CognitiveValidationFramework()
        self.validation.bind_modules(
            cognitive_engine=self.engine,
            memory=self.memory,
            state=self.state,
            neural_specialization=self.neural_specialization,
            neural_plasticity=self.neural_plasticity,
            language_state=self.language_state,
            language_cognition=self.language_cognition,
            language_acquisition=self.language_acquisition,
            semantic_language_engine=self.semantic_language_engine,
            language_evolution_state=self.language_evolution_state,
            concept_emergence=self.concept_emergence,
            dynamic_concept_space=self.dynamic_concept_space,
            meta_learning=self.meta_learning,
            evolution_controller=self.evolution_controller,
            knowledge_generation=self.knowledge_generation,
            concept_formation=self.concept_formation,
            concept_space=self.concept_space,
            semantic_graph=self.semantic_graph,
            reasoning=self.reasoning,
            simulation=self.simulation,
            world_model=self.world_model,
            identity=self.identity,
            curiosity_engine=self.curiosity_engine,
            motivation=self.motivation,
            autonomy=self.autonomy,
            reflection=self.reflection,
            reality_alignment=self.reality_alignment,
        )
        self.runtime.set_persist_callback(self.persist)
        self.runtime.bind_evolution_inputs(self._coherence_inputs, budget=self.budget)
        from core.formal_protocol import FormalProtocol
        self.formal_protocol = FormalProtocol(self.event_bus)
        self.interaction_orchestrator.bind_stores(self._orchestrator_stores)

        from core.cognitive_economy import CognitiveEconomy
        from core.creative_synthesis import CreativeSynthesis
        from core.executive_decision_engine import ExecutiveDecisionEngine
        from core.global_workspace import GlobalWorkspace
        from core.goal_generator import GoalGenerator
        from core.meta_cognitive_monitor import MetaCognitiveMonitor
        from core.narrative_identity import NarrativeIdentity
        from core.observatory import AEONObservatory
        from core.social_cognition import SocialCognition
        from core.value_system import ValueSystem

        self.meta_cognition = MetaCognitiveMonitor(embed_fn=self.engine.embed_text)
        self.value_system = ValueSystem()
        self.goal_generator = GoalGenerator(embed_fn=self.engine.embed_text)
        self.decision_engine = ExecutiveDecisionEngine(embed_fn=self.engine.embed_text)
        self.creative_synthesis = CreativeSynthesis(embed_fn=self.engine.embed_text)
        self.social_cognition = SocialCognition(embed_fn=self.engine.embed_text)
        self.narrative_identity = NarrativeIdentity(embed_fn=self.engine.embed_text)
        self.cognitive_economy = CognitiveEconomy()
        self.global_workspace = GlobalWorkspace(embed_fn=self.engine.embed_text)
        self.observatory = AEONObservatory(embed_fn=self.engine.embed_text)

        # ── Meta-Cognitive Representation Layer (MCRL) ──
        # Osservatore evolutivo della rappresentazione dello stato cognitivo.
        # Read-only su conoscenza/reasoning/validation: regola solo i parametri
        # di presentazione (soglie e framing), mai i dati di apprendimento.
        from core.mcrl import MetaCognitiveRepresentationLayer

        self.mcrl = MetaCognitiveRepresentationLayer(
            embed_fn=self.engine.embed_text,
            observatory=self.observatory,
        )

        # ── Document Provenance Registry (File Upload pipeline) ──
        # Traccia ogni documento caricato nel ciclo cognitivo (provenienza
        # per concetto). Consultato dalla knowledge explanation, mai dai
        # moduli vincolati. Persistibile tramite to_dict/restore.
        from core.document_provenance import DocumentProvenanceRegistry

        self.document_provenance = DocumentProvenanceRegistry()

        # ── Abstract Reasoning Layer (ARL) ──
        # Livello tra acquisizione informativa e reasoning: genera ipotesi
        # concettuali (stato candidate) da pattern/analogie e le sottopone al
        # CandidateKnowledgeStore via l'API pubblica della KAE. Non scrive mai
        # direttamente nel Knowledge Graph.
        from core.abstract_reasoning_layer import AbstractReasoningLayer

        self.abstract_reasoning_layer = AbstractReasoningLayer(
            embed_fn=self.engine.embed_text,
        )

        # ── Cognitive Problem Solver (CPS) ──
        # Orchestratore cognitivo del problem solving: coordina (mai duplica)
        # ARL, World Model, Reasoning Engine ed Executive Decision lungo la
        # pipeline Problema → Understanding → Astrazione → Ipotesi →
        # Simulazione → Verifica → Decisione → Validazione → Apprendimento.
        # Non scrive mai direttamente nel Knowledge Graph: ogni soluzione
        # validata passa dal CandidateKnowledgeStore via l'API della KAE.
        from core.cognitive_problem_solver import CognitiveProblemSolver

        self.cognitive_problem_solver = CognitiveProblemSolver(
            embed_fn=self.engine.embed_text,
            arl=self.abstract_reasoning_layer,
            world_model=self.world_model,
            reasoning_engine=self.reasoning_engine,
            decision_engine=self.decision_engine,
            acquisition=getattr(self, "acquisition", None),
            reasoning_memory=self.reasoning_memory,
            episodic_memory=getattr(self, "episodic_memory", None),
            neural_plasticity=self.neural_plasticity,
        )

        from core.cognitive_evolution_observatory import CognitiveEvolutionObservatory

        self.cognitive_evolution_observatory = CognitiveEvolutionObservatory(
            embed_fn=self.engine.embed_text,
        )

        self.prediction_engine = PredictionEngine(embed_fn=self.engine.embed_text)
        self.memory_of_change = MemoryOfChange()
        self.cognitive_cycle = CognitiveCycle(
            embed_fn=self.engine.embed_text,
            prediction_engine=self.prediction_engine,
            memory_of_change=self.memory_of_change,
            memory=self.memory,
            cmc=self.cmc,
            air=self.air,
            world_model=self.world_model,
            reality_alignment=self.reality_alignment,
            curiosity_engine=self.curiosity_engine,
            observatory=self.observatory,
            event_bus=self.event_bus,
        )

        self._init_acos()
        self._init_router()
        self._init_acquisition()
        self.cognitive_router.set_candidate_store(self.candidate_store)

        self._init_network_plasticity()

        self._init_source_continuum()
        self._init_knowledge_memory_projection()

        # il CPS riceve i riferimenti finali di acquisizione/memoria episodica
        # creati da _init_acquisition (il CPS è costruito prima di essi)
        if hasattr(self, "cognitive_problem_solver"):
            cps = self.cognitive_problem_solver
            cps.acquisition = getattr(self, "acquisition", None)
            cps.episodic_memory = getattr(self, "episodic_memory", None)

        self.cognitive_evolution_observatory.bind_modules(
            memory=self.memory,
            concept_formation=self.concept_formation,
            memory_of_change=self.memory_of_change,
            thought_engine=self.thought_engine,
            reasoning_engine=self.reasoning_engine,
            knowledge_graph=self.knowledge_graph,
            world_model=self.world_model,
            engine=self.engine,
            language_cognition=self.language_cognition,
            acos=self.acos,
            neural_plasticity=self.neural_plasticity,
            self_model=self.self_model,
            event_bus=self.event_bus,
        )

        self.modules = {
            "cognitive_engine": self.engine,
            "memory": self.memory,
            "acos": self.acos,
            "learning": self.learning,
            "reasoning": self.reasoning,
            "simulation": self.simulation,
            "exploration": self.exploration,
            "identity": self.identity,
            "self_model": self.self_model,
            "goal_manager": self.goal_manager,
            "world_model": self.world_model,
            "curiosity_engine": self.curiosity_engine,
            "motivation": self.motivation,
            "reflection": self.reflection,
            "knowledge_validation": self.knowledge_validation,
            "time_engine": self.time_engine,
            "experience_engine": self.experience_engine,
            "stability_engine": self.stability_engine,
            "maturity_engine": self.maturity_engine,
            "truth_engine": self.truth_engine,
            "coherence_engine": self.coherence_engine,
            "message_bus": self.message_bus,
            "scheduler": self.scheduler,
            "thought_engine": self.thought_engine,
            "runtime": self.runtime,
            "semantic_graph": self.semantic_graph,
            "language_cognition": self.language_cognition,
            "language_generator": self.language_generator,
            "language_learning": self.language_learning,
            "internal_language": self.internal_language,
            "concept_formation": self.concept_formation,
            "reality_alignment": self.reality_alignment,
            "neural_specialization": self.neural_specialization,
            "neural_plasticity": self.neural_plasticity,
            "observatory": self.observatory,
            "cognitive_evolution_observatory": self.cognitive_evolution_observatory,
            "event_bus": self.event_bus,
            "prediction_engine": self.prediction_engine,
            "memory_of_change": self.memory_of_change,
            "cognitive_cycle": self.cognitive_cycle,
            "acquisition": self.acquisition,
            "episodic_memory": self.episodic_memory,
            "candidate_store": self.candidate_store,
            "network_evolution": self.network_evolution,
        }

        self._init_service_layer()

        self._init_cognitive_regions()

        self._seed_initial_data()

    def _init_cognitive_regions(self) -> None:
        """Bind the 9 functional neural regions (distributed model) to their
        live component instances. Telemetry only: regions are distinct
        instances with no shared weights."""
        from core.cognitive_regions import CognitiveRegionRegistry, install_regions

        semantic_learning = getattr(getattr(self, "cognitive_router", None), "_semantic_learning", None)
        validator = semantic_learning.validator if semantic_learning is not None else None
        consolidation = semantic_learning.consolidation if semantic_learning is not None else None
        self.region_registry = CognitiveRegionRegistry()
        install_regions(
            self.region_registry,
            {
                "perception": self.engine,
                "semantic_learning": semantic_learning,
                "entity_recognition": validator,
                "knowledge_acquisition": getattr(self, "acquisition", None),
                "validation": self.knowledge_validation,
                "memory_consolidation": consolidation,
                "reasoning": self.reasoning_engine,
                "decision": self.decision_engine,
                "response_generation": self.cognitive_router,
            },
        )
        if getattr(self, "cognitive_router", None) is not None:
            self.cognitive_router.region_registry = self.region_registry
        if getattr(self, "acquisition", None) is not None:
            self.acquisition.region_registry = self.region_registry
        if semantic_learning is not None:
            semantic_learning.region_registry = self.region_registry

    def _init_acos(self) -> None:
        from core.acos import ACOS

        def concept_labels(embedding):
            try:
                concepts = self.concept_formation.get_active_concepts(min_confidence=0.3)
                return [getattr(c, "label", "") for c in concepts][:6]
            except Exception:
                return []

        def hypothesis(topic):
            try:
                emb = self.engine.embed_text(topic)
                return self.thought_engine.generate_hypothesis(topic, emb)
            except Exception:
                return None

        self.acos = ACOS(
            {
                "engine": self.engine,
                "memory": self.memory,
                "retrieval_fn": lambda emb, top_k=5: self.memory.retrieve(emb, top_k),
                "concept_fn": concept_labels,
                "hypothesis_fn": hypothesis,
                "world_model": self.world_model,
                "evaluator": self.evaluator,
                "scheduler": self.runtime._scheduler,
            }
        )
        self.acos.boot()
        self._apply_acos_embedding()
        try:
            self.runtime.bind_acos(self.acos)
        except Exception:
            log.exception("ACOS runtime bind failed")

    def _apply_acos_embedding(self) -> None:
        profile = self.acos.adaptive.profile()
        mode = profile.embedding_mode
        if mode == "auto":
            return
        stored_dim = None
        consolidated = getattr(self.memory, "consolidated", None)
        if consolidated is not None and consolidated.items:
            first = next(iter(consolidated.items.values()))
            emb = getattr(first, "embedding", None)
            if emb is not None:
                stored_dim = emb.shape[0]
        if mode == "medium":
            target = profile.embedding_dim
        elif mode == "legacy":
            target = 64
        else:
            target = 384
        if stored_dim is not None and stored_dim != target:
            log.warning(
                "ACOS: stored memory dim %s differs from profile target %s; keeping engine dim %s",
                stored_dim,
                target,
                self.engine.n_dims,
            )
            return
        try:
            self.engine.rebuild_embedding(mode)
        except Exception:
            log.exception("ACOS embedding profile apply failed")

    def _init_ethics(self) -> None:
        from aeon_core.ethics.ethical_core import EthicalCore

        from core.dilemma_resolver import DilemmaResolver
        from core.ethical_nudge import EthicalNudgeEngine
        from core.ethical_router import EthicalRouter
        from core.ethics_review_board import EthicsReviewBoard

        self._ethical_core = EthicalCore()
        self.ethical_router = EthicalRouter(
            ethical_core=self._ethical_core,
            value_system=None,
        )
        self.ethical_nudge = EthicalNudgeEngine(
            ethical_core=self._ethical_core,
            value_system=None,
        )
        self.ethics_review_board = EthicsReviewBoard(value_system=None)
        self.dilemma_resolver = DilemmaResolver(value_system=None)

    def _init_router(self) -> None:
        from core.cognitive_response_engine import CognitiveResponseEngine
        from core.cognitive_router import CognitiveRouter
        from core.knowledge_object import KnowledgeObjectStore
        from core.knowledge_sufficiency_engine import KnowledgeSufficiencyEngine
        from core.query_intent_classifier import QueryIntentClassifier
        from core.query_normalizer import QueryNormalizer
        from core.reflection_engine import ReflectionEngine
        from core.relevance.semantic_relevance_validator import SemanticRelevanceValidator

        self.intent_classifier = QueryIntentClassifier()
        self.query_normalizer = QueryNormalizer()
        self.sufficiency_engine = KnowledgeSufficiencyEngine(
            memory=self.memory,
            knowledge_graph=self.knowledge_graph,
        )
        self.knowledge_object_store = KnowledgeObjectStore()
        self.reflection_engine = ReflectionEngine(
            memory=self.memory,
            knowledge_validation=self.knowledge_validation,
            truth_engine=self.truth_engine,
            sufficiency_engine=self.sufficiency_engine,
        )
        self.semantic_relevance_validator = SemanticRelevanceValidator(
            embed_fn=self.engine.embed_text,
            ontology=self.ontology,
            knowledge_graph=self.knowledge_graph,
        )
        from core.knowledge_gap_store import KnowledgeGapStore

        self.gap_store = KnowledgeGapStore(
            data_dir=getattr(self, "_pending_epoch_dir", None) or self.data_dir)
        self.cognitive_router = CognitiveRouter(
            language_cognition=self.language_cognition,
            concept_formation=self.concept_formation,
            sufficiency_engine=self.sufficiency_engine,
            memory=self.memory,
            knowledge_graph=self.knowledge_graph,
            ontology=self.ontology,
            reasoning_engine=self.reasoning_engine,
            reasoning_module=self.reasoning,
            simulation_module=self.simulation,
            reflection_engine=self.reflection_engine,
            creative_synthesis=self.creative_synthesis,
            cognitive_response_engine=CognitiveResponseEngine(),
            engine=self.engine,
            evaluator=self.evaluator,
            event_bus=self.event_bus,
            intent_classifier=self.intent_classifier,
            query_normalizer=self.query_normalizer,
            semantic_relevance_validator=self.semantic_relevance_validator,
            memory_of_change=self.memory_of_change,
            thought_engine=self.thought_engine,
            acos=self.acos,
            observatory=self.observatory,
            self_model=self.self_model,
            world_model=self.world_model,
            cognitive_evolution_observatory=self.cognitive_evolution_observatory,
            procedural_memory=self.procedural_memory,
            knowledge_object_store=self.knowledge_object_store,
            reasoning_memory=self.reasoning_memory,
            gap_store=self.gap_store,
        )
        # One formal transition per question, in the router: its ethics
        # operator (P3) can refuse an answer before anything is retrieved.
        self.cognitive_router._formal_protocol = getattr(self, "formal_protocol", None)
        if hasattr(self.cognitive_router, "_semantic_learning"):
            self.file_parser.set_semantic_learning(self.cognitive_router._semantic_learning)
        # RC-8 / FASE B — inject the read-only resolver that returns the
        # retained text of documents the FileParser kept. A PROVIDER (lambda) is
        # injected, not a snapshot: the parser object is replaced on
        # restore/reset. No source text is ever written back anywhere.
        try:
            from core.evidence_census import resolver_from_file_parser
            self.cognitive_router.set_source_resolver(
                resolver_from_file_parser(lambda: self.file_parser)
            )
            self.cognitive_router.set_definition_sources(
                lambda: list(self.source_continuum._sources.values())
            )
        except Exception as exc:
            log.warning(
                "EvidenceSourceResolverUnavailable",
                extra={"error": str(exc)},
            )

    def _init_acquisition(self) -> None:
        """Wire the Knowledge Acquisition Engine: the single write gateway
        for the three knowledge memories (KG, episodic, reasoning)."""
        if getattr(self, "acquisition", None) is not None:
            episodic = self.episodic_memory
            candidates = self.candidate_store
        else:
            episodic = EpisodicMemory()
            candidates = CandidateKnowledgeStore()
        self.episodic_memory = episodic
        self.candidate_store = candidates
        semantic_learning = getattr(getattr(self, "cognitive_router", None), "_semantic_learning", None)
        self.acquisition = KnowledgeAcquisitionEngine(
            knowledge_graph=self.knowledge_graph,
            memory=self.memory,
            ontology=self.ontology,
            knowledge_validation=self.knowledge_validation,
            truth_engine=self.truth_engine,
            reasoning_memory=self.reasoning_memory,
            semantic_learning=semantic_learning,
            event_bus=self.event_bus,
            embed_fn=self.engine.embed_text,
            episodic_memory=episodic,
            candidate_store=candidates,
            gap_store=getattr(self, "gap_store", None),
            evolution_history=getattr(self, "evolution_history", None),
        )
        if semantic_learning is not None:
            semantic_learning.set_acquisition(self.acquisition)
        # What the knowledge is worth, and why. It never writes the graph; with
        # AEON_KNOWLEDGE_QUALITY on, a doubtful relation waits for a person.
        from core.linguistic.gate import LinguisticGate
        from core.linguistic.gate import enabled as linguistic_on
        from core.linguistic.service import LinguisticService
        from core.quality.engine import CognitiveQualityEngine
        from core.quality.gate import SemanticGate
        from core.quality.ledger import CONFIRMED
        from core.quality.relations import VALID
        from core.relation_verbalizer import set_second_reader

        self.quality = CognitiveQualityEngine(
            lambda: self.knowledge_graph, lambda: self.candidate_store,
            lambda: getattr(self, "file_parser", None),
            read_sources=lambda: list(getattr(getattr(self, "source_continuum", None), "_sources", {}).values()),
            ontology=lambda: self.ontology, memory=lambda: self.memory,
            thoughts=lambda: getattr(self, "thought_engine", None), acquisition=lambda: self.acquisition,
            reading=lambda ident: self.linguistic.last_reading(ident),
            plain=lambda *relation: linguistic_on() and self.linguistic.plainly(*relation))
        self.acquisition.validation_pipeline.register(SemanticGate(self.quality))
        if getattr(self, "cognitive_router", None) is not None:
            self.cognitive_router.set_quality(self.quality)
        # How a text is read. It interprets and proposes, the checks above decide; with
        # AEON_LINGUISTIC_ENGINE on, a relation its sentence does not say waits for a person.
        self.linguistic = LinguisticService(
            lambda: self.knowledge_graph, lambda: self.quality.sources(), lambda: self.memory,
            decided=lambda ident: (self.quality.ledger.decision(ident) or {}).get("decision") == CONFIRMED,
            accepts=lambda subject, predicate, obj, sentence: self.quality.assess(subject, predicate, obj, [sentence]).verdict == VALID)
        self.acquisition.linguistic = self.linguistic
        # Answers and checks read a sentence again before they trust it: with ALIE too.
        set_second_reader(self.linguistic.statements, linguistic_on)
        self.acquisition.validation_pipeline.register(LinguisticGate(self.linguistic))
        # The last check of an answer: with AEON_ANSWER_GATE on, what no sentence supports is not said.
        from core.integrity.service import IntegrityService

        self.integrity = IntegrityService(lambda: self.knowledge_graph, lambda: self.candidate_store, lambda: self.quality.sources(),
                                          names=lambda: [f.original_name for f in getattr(self.file_parser, "files", {}).values() if getattr(f, "original_name", "")],
                                          says=lambda r: self.quality.assess(r["subject"], r["predicate"], r["object"], r["evidence"][:1]).verdict == VALID)

        # F5: cognitive reactivation bridge — memory → candidate (never
        # memory → knowledge). Uses the canonical KAE candidate channel.
        from core.cognitive_reactivation import CognitiveReactivation

        self.cognitive_reactivation = CognitiveReactivation(kae=self.acquisition)

    def _init_network_plasticity(self) -> None:
        """Wire the additive NetworkEvolutionService (knowledge-driven
        neural plasticity). Pure extension: registers a knowledge hook on
        the KAE and subscribes the event bus to `knowledge_added`; the
        service never modifies memory, KG or existing pipelines."""
        from core.cognitive.network_evolution import NetworkEvolutionService

        self.network_evolution = NetworkEvolutionService(
            event_bus=self.event_bus,
            observatory=self.observatory,
        )
        self.network_evolution.bind_networks(
            engine=self.engine,
            neural_plasticity=self.neural_plasticity,
            neural_specialization=self.neural_specialization,
            neural_population=self.neural_population,
        )
        if getattr(self, "acquisition", None) is not None:
            try:
                self.acquisition.register_knowledge_hook(self.network_evolution.on_knowledge_validated)
            except Exception as exc:
                log_silent_error("state_manager", "internal", exc=exc)

    def _init_source_continuum(self) -> None:
        """Wire the SourceContinuum: cognitive memory of ingested sources."""
        self.source_continuum = SourceContinuum(
            event_bus=self.event_bus,
            acquisition=getattr(self, "acquisition", None),
            gap_store=getattr(self, "gap_store", None),
            learning_sink=getattr(self, "learning", None),
            ledger=getattr(self, "evolution_history", None),
        )

    def _init_knowledge_memory_projection(self) -> None:
        """Wire the KnowledgeMemoryProjection: bridge KAE → EvolutionaryMemory."""
        self.knowledge_memory_projection = KnowledgeMemoryProjection(
            memory=self.memory,
            embed_fn=self.engine.embed_text,
        )
        if getattr(self, "acquisition", None) is not None:
            try:
                self.acquisition.register_knowledge_hook(self.knowledge_memory_projection.on_knowledge_validated)
            except Exception as exc:
                log_silent_error("state_manager", "internal", exc=exc)
        # Semantic memory: the same validated facts, projected into the
        # SemanticGraph (embedding space). Read-only towards the KG (INV-11).
        self.semantic_graph_projection = SemanticGraphProjection(
            lambda: getattr(self, "semantic_graph", None),
            embed_fn=self.engine.embed_text,
        )
        if getattr(self, "acquisition", None) is not None:
            try:
                self.acquisition.register_knowledge_hook(self.semantic_graph_projection.on_knowledge_validated)
            except Exception as exc:
                log_silent_error("state_manager", "semantic_projection", exc=exc)
        # Anchored neurons follow the KG as it grows: each validated relation
        # anchors its two concepts and wires them now, not at the next boot.
        if getattr(self, "acquisition", None) is not None:
            try:
                self.acquisition.register_knowledge_hook(self._anchor_validated_knowledge)
                self.acquisition.register_knowledge_hook(self._log_learned_relation)
            except Exception as exc:
                log_silent_error("state_manager", "anchor_hook", exc=exc)

        self.self_correction = SelfCorrectionStore(
            data_dir=getattr(self, "_pending_epoch_dir", None) or self.data_dir,
            event_bus=self.event_bus,
        )
        self.self_correction.set_reuse_store(getattr(self, "knowledge_reuse", None))
        self.self_correction.set_adaptation_store(getattr(self, "cognitive_adaptation", None))
        self.self_correction.set_reasoning_policy(getattr(self, "reasoning_policy", None))
        self.self_correction.set_behavioral_engine(getattr(self, "behavioral_adaptation", None))
        self.self_correction.set_continuity_store(getattr(self, "evolutionary_continuity", None))
        self.self_correction.set_identity_evolution(getattr(self, "identity_evolution", None))

        adaptation = getattr(self, "cognitive_adaptation", None)
        if adaptation is not None:
            try:
                adaptation.set_reuse_store(getattr(self, "knowledge_reuse", None))
            except Exception:
                log.debug("learning bridge: adaptation wiring failed", exc_info=True)

        behavioral = getattr(self, "behavioral_adaptation", None)
        if behavioral is not None:
            try:
                behavioral.set_reuse_store(getattr(self, "knowledge_reuse", None))
                behavioral.set_adaptation_store(adaptation)
                behavioral.set_reasoning_policy(getattr(self, "reasoning_policy", None))
            except Exception:
                log.debug("learning bridge: behavioral wiring failed", exc_info=True)

        continuity = getattr(self, "evolutionary_continuity", None)
        if continuity is not None:
            try:
                continuity.set_reuse_store(getattr(self, "knowledge_reuse", None))
                continuity.set_adaptation_store(adaptation)
                continuity.set_behavioral_engine(behavioral)
                continuity.set_reasoning_policy(getattr(self, "reasoning_policy", None))
            except Exception:
                log.debug("learning bridge: continuity wiring failed", exc_info=True)

        cog_cont = getattr(self, "cognitive_continuity", None)
        if cog_cont is not None:
            try:
                cog_cont.set_reuse_store(getattr(self, "knowledge_reuse", None))
                cog_cont.set_adaptation_store(adaptation)
                cog_cont.set_reasoning_policy(getattr(self, "reasoning_policy", None))
                cog_cont.set_behavioral_engine(behavioral)
                cog_cont.set_self_correction_store(getattr(self, "self_correction", None))
                cog_cont.set_continuity_store(continuity)
                cog_cont.set_identity_evolution(getattr(self, "identity_evolution", None))
            except Exception:
                log.debug("learning bridge: cognitive continuity wiring failed", exc_info=True)

        if getattr(self, "event_bus", None) is not None:
            try:
                self.event_bus.subscribe(
                    event_type="knowledge.used",
                    handler=self._on_knowledge_reuse_event,
                )
            except Exception:
                log.debug("learning bridge: event bus subscribe failed", exc_info=True)

            # contradiction.detected → negative learning. The event has two real
            # producers (KnowledgeReuseStore.record_contradiction and the
            # SourceContinuum conflicting-candidate branch) and several
            # observers, but nothing translated it into the adaptation store, so
            # apply_contradiction was unreachable from production and negative
            # learning was structurally empty.
            try:
                self.event_bus.subscribe(
                    event_type="contradiction.detected",
                    handler=self._on_contradiction_detected,
                )
            except Exception:
                log.debug("contradiction bridge: subscribe failed", exc_info=True)

        if getattr(self, "cognitive_router", None) is not None and hasattr(
            self.cognitive_router, "set_reasoning_policy"
        ):
            try:
                self.cognitive_router.set_reasoning_policy(getattr(self, "reasoning_policy", None))
            except Exception:
                log.debug("learning bridge: router policy wiring failed", exc_info=True)

        if getattr(self, "cognitive_router", None) is not None and hasattr(
            self.cognitive_router, "set_behavioral_engine"
        ):
            try:
                self.cognitive_router.set_behavioral_engine(getattr(self, "behavioral_adaptation", None))
            except Exception:
                log.debug("learning bridge: router behavioral wiring failed", exc_info=True)

        if getattr(self, "cognitive_router", None) is not None and hasattr(
            self.cognitive_router, "set_strategy_exploration_policy"
        ):
            try:
                self.cognitive_router.set_strategy_exploration_policy(
                    getattr(self, "strategy_exploration_policy", None))
            except Exception:
                log.debug("learning bridge: router exploration wiring failed", exc_info=True)

        if getattr(self, "cognitive_router", None) is not None and hasattr(
            self.cognitive_router, "set_strategy_exploration_budget"
        ):
            try:
                self.cognitive_router.set_strategy_exploration_budget(
                    getattr(self, "strategy_exploration_budget", None))
            except Exception:
                log.debug("learning bridge: router exploration budget wiring failed", exc_info=True)

        if getattr(self, "cognitive_router", None) is not None and hasattr(
            self.cognitive_router, "set_strategy_comparison_store"
        ):
            try:
                self.cognitive_router.set_strategy_comparison_store(
                    getattr(self, "strategy_comparison_store", None))
            except Exception:
                log.debug("learning bridge: router comparison store wiring failed", exc_info=True)

        # Comparison → policy bridge: wire the reasoning policy into the
        # comparison store so verdicts are forwarded as policy evidence.
        comp_store = getattr(self, "strategy_comparison_store", None)
        pol_store = getattr(self, "reasoning_policy", None)
        if comp_store is not None and pol_store is not None and hasattr(
            comp_store, "set_policy_store"
        ):
            try:
                comp_store.set_policy_store(pol_store)
            except Exception:
                log.debug("learning bridge: comparison→policy wiring failed", exc_info=True)

    def _on_contradiction_detected(self, event: Event) -> None:
        """Runtime bridge: contradiction.detected → negative learning.

        A contradiction is a VERIFIED conflict: it is only published after a
        candidate was actually classified as conflicting against consolidated
        knowledge, never on a rejection, an unknown or a merely compatible
        relation. Only an OPEN contradiction lowers confidence; a resolved one
        is history and must not re-trigger.
        """
        try:
            if not hasattr(event, "type") or not hasattr(event, "data"):
                return
            if str(event.type or "") != "contradiction.detected":
                return
            data = dict(event.data or {})
            label = str(data.get("concept_label") or "").strip()
            if not label:
                return
            if str(data.get("resolution_status") or "open") != "open":
                return

            event_id = str(data.get("event_id") or "")
            # One contradiction = one negative-learning event. The same conflict
            # reaches the bus twice (published by the acquisition path, then
            # re-published by KnowledgeReuseStore) and each publication carries
            # its own event_id, so the id alone would apply the penalty twice.
            evidence_key = (
                label,
                str(data.get("evidence_a") or ""),
                str(data.get("evidence_b") or ""),
            )
            seen: set = getattr(self, "_contradiction_bridge_seen", set())
            if (event_id and event_id in seen) or evidence_key in seen:
                return
            self._contradiction_bridge_seen = seen
            seen.add(evidence_key)
            if event_id:
                seen.add(event_id)

            # Concept-level first-class state. The acquisition path detects the
            # conflict on the CANDIDATE ledger and publishes the event, but
            # KnowledgeReuseStore is the store self_correction reads to decide
            # ATTR_CONTRADICTED; without this the contradiction existed only in
            # the candidate lifecycle and no causal attribution could ever name
            # it. Dedup inside record_contradiction makes this idempotent for
            # events KnowledgeReuseStore published itself (it returns the
            # existing open entry before re-publishing, so there is no loop).
            reuse_store = getattr(self, "knowledge_reuse", None)
            if reuse_store is not None and hasattr(
                    reuse_store, "record_contradiction"):
                try:
                    reuse_store.record_contradiction(
                        label,
                        evidence_a=str(data.get("evidence_a") or ""),
                        evidence_b=str(data.get("evidence_b") or ""),
                        confidence=data.get("confidence"),
                        provenance_a=_json_safe(data.get("provenance_a")),
                        provenance_b=_json_safe(data.get("provenance_b")),
                        resolution_status=str(
                            data.get("resolution_status") or "open"),
                        source_id=str(data.get("source_id") or ""),
                    )
                except Exception:
                    log.debug("contradiction bridge: reuse record failed",
                              exc_info=True)
            adaptation = getattr(self, "cognitive_adaptation", None)
            if adaptation is None:
                return
            adaptation.apply_contradiction(
                label,
                evidence_a=str(data.get("evidence_a") or ""),
                evidence_b=str(data.get("evidence_b") or ""),
                source_id=str(data.get("source_id") or ""),
            )
        except Exception:
            log.debug("contradiction bridge: apply_contradiction failed", exc_info=True)

    def _on_knowledge_reuse_event(self, event: Event) -> None:
        """Runtime learning bridge: knowledge.used → adaptation → policy → behavior."""
        try:
            if not hasattr(event, "type") or not hasattr(event, "data"):
                return
            if str(event.type or "") != "knowledge.used":
                return
            data = dict(event.data or {})
            label = str(data.get("concept_label") or "").strip()
            if not label:
                return
            stage = str(data.get("stage") or "")
            if stage not in ("activated", "used_in_reasoning", "used_in_response"):
                return

            event_id = str(data.get("event_id") or "")
            seen: set = getattr(self, "_learning_bridge_seen", set())
            if event_id and event_id in seen:
                return
            if event_id:
                self._learning_bridge_seen = seen
                seen.add(event_id)

            adaptation = getattr(self, "cognitive_adaptation", None)
            reasoning_policy = getattr(self, "reasoning_policy", None)
            behavioral = getattr(self, "behavioral_adaptation", None)
            continuity = getattr(self, "evolutionary_continuity", None)
            cog_cont = getattr(self, "cognitive_continuity", None)
            sc_store = getattr(self, "self_correction", None)
            if adaptation is None or reasoning_policy is None or behavioral is None or continuity is None:
                return

            ld = adaptation.apply_reuse_outcome(data)
            if ld is None:
                return

            strategy = "INTENT_BUILDER"
            sign = None
            quality = None
            try:
                strategy = _derive_reasoning_strategy(data) or "INTENT_BUILDER"
                # REJECTED-ATTEMPT GUARD (false-success fix): a REASONING_ENGINE
                # trace present in the path WITHOUT a primary declaration
                # (``strategy_primary: REASONING_ENGINE``) is an attempt the
                # router already REJECTED and recorded as a FAILURE
                # (_record_rejected_reasoning_attempts). Crediting it here too
                # would double-count the same attempt as a SUCCESS and inflate
                # RE's learned preference. Only a genuine primary declaration is
                # a real RE outcome; the attempt stays observable in the reuse
                # event and in the router's rejected-attempt ledger.
                if strategy == "REASONING_ENGINE" and (
                        primary_declared_strategy(data) != "REASONING_ENGINE"):
                    strategy = ""
                cb = data.get("confidence_before")
                ca = data.get("confidence_after")
                if strategy and cb is not None and ca is not None:
                    sign = _sign_from_confidence(cb, ca)
                    quality = outcome_quality(sign, cb, ca, evidence_strength=1.0)
            except Exception:
                log.debug("learning bridge: strategy derivation failed", exc_info=True)

            try:
                # Canonical policy context = the lowercase form used by the
                # planner (_plan_context_key) and the comparison→policy bridge.
                # The raw concept label may be mixed-case (e.g. "Atlas"); writing
                # it verbatim fragments the same real domain across case-variant
                # keys so learned preference can never be re-read by
                # preferred_order. Normalize to lowercase here, in this producer.
                # A rejected RE attempt resolves to "" and is NOT recorded: the
                # router owns its failure record; this bridge must not fabricate
                # a second outcome for a strategy that did not produce anything.
                if strategy:
                    reasoning_policy.record_outcome(
                        label.lower(),
                        strategy,
                        sign=sign,
                        quality=quality,
                        event_id=data.get("event_id", ""),
                        source_id=data.get("source_id", ""),
                    )
            except Exception:
                log.debug("learning bridge: reasoning_policy record_outcome failed", exc_info=True)

            try:
                behavioral.decide(
                    label,
                    error=data.get("error_after"),
                    doubt=data.get("doubt_after"),
                    trigger="knowledge_reuse",
                )
            except Exception:
                log.debug("learning bridge: behavioral decide failed", exc_info=True)

            # Real session identity from the self-correction restart ladder
            # (s1, s2, ...). The previous hardcoded "runtime" overrode the real
            # session inside self_correction.observe (episode_session =
            # meta.session_id or session), so every episode carried the same
            # literal and a restart could never create a distinct session.
            # Empty when the store is absent: each consumer then falls back to
            # its own default instead of receiving a fabricated identity.
            session_id = ""
            if sc_store is not None:
                try:
                    session_id = str(sc_store.current_session(label) or "")
                except Exception:
                    session_id = ""

            try:
                continuity.observe(
                    label,
                    meta={
                        "trigger": "knowledge_reuse",
                        "mode": stage,
                        "event_id": data.get("event_id", ""),
                        "source_id": data.get("source_id", ""),
                        "query_id": data.get("query_id", ""),
                        "session_id": session_id,
                    },
                )
            except Exception:
                log.debug("learning bridge: continuity observe failed", exc_info=True)

            if cog_cont is not None:
                try:
                    cog_cont.observe(
                        label,
                        meta={
                            "trigger": "knowledge_reuse",
                            "mode": stage,
                            "event_id": data.get("event_id", ""),
                            "source_id": data.get("source_id", ""),
                            "query_id": data.get("query_id", ""),
                            "session_id": session_id,
                        },
                    )
                except Exception:
                    log.debug("learning bridge: cognitive continuity observe failed", exc_info=True)

            if sc_store is not None:
                try:
                    sc_store.observe(
                        label,
                        meta={
                            "trigger": "knowledge_reuse",
                            "mode": stage,
                            "event_id": data.get("event_id", ""),
                            "source_id": data.get("source_id", ""),
                            "query_id": data.get("query_id", ""),
                            "session_id": session_id,
                        },
                    )
                except Exception:
                    log.debug("learning bridge: self-correction observe failed", exc_info=True)
        except Exception:
            log.debug("learning bridge: unexpected error", exc_info=True)

    def _init_service_layer(self) -> None:
        """Wire the high-level service layer: KACF knowledge pipeline,
        ACEF education framework, Cognitive Execution Fabric, and the
        learning/reflection/analysis services + service container."""
        from core.acef_engine import AdaptiveCognitiveEducationFramework
        from core.cognitive_fabric import CognitiveExecutionFabric, CognitiveRuntimeFabric
        from core.cognitive_learning_controller import CognitiveLearningController
        from core.cognitive_state_analyzer import CognitiveStateAnalyzer
        from core.kacf_engine import KACFEngine
        from core.kacf_orchestrator import KACFOrchestrator
        from services.service_container import ServiceContainer

        self.kacf_engine = KACFEngine(
            memory=self.memory,
            ontology=self.ontology,
            knowledge_graph=self.knowledge_graph,
            file_parser=self.file_parser,
            experience_engine=self.experience_engine,
            embed_fn=self.engine.embed_text,
            acquisition=self.acquisition,
        )
        self.kacf_orchestrator = KACFOrchestrator(
            self.kacf_engine,
            embed_fn=self.engine.embed_text,
        )

        self.acef_engine = AdaptiveCognitiveEducationFramework(
            memory=self.memory,
            ontology=self.ontology,
            reasoning=self.reasoning,
            simulation=self.simulation,
            goal_manager=self.goal_manager,
            curiosity_engine=self.curiosity_engine,
            kacf_engine=self.kacf_engine,
            evaluator=self.evaluator,
            embed_fn=self.engine.embed_text,
        )

        self.fabric = CognitiveExecutionFabric()
        self.fabric_runtime = CognitiveRuntimeFabric(self.fabric)

        self._register_fabric_modules()

        self.learning_controller = CognitiveLearningController(
            concept_formation=self.concept_formation,
            ontology_engine=self.ontology,
            knowledge_graph=self.knowledge_graph,
            knowledge_validation=self.knowledge_validation,
            truth_engine=self.truth_engine,
            memory=self.memory,
            event_bus=self.event_bus,
            acquisition=self.acquisition,
        )
        self.state_analyzer = CognitiveStateAnalyzer(memory=self.memory)

        self.services = ServiceContainer(self)
        self.services.build()

        # ── Neural Observatory (Fase 1, observability only) ──
        # Passive subscriber to the existing EventBus: records cognitive
        # activity for the observatory API. Never writes to any memory.
        try:
            from core.neural_observatory import NeuralObservatoryService

            self.neural_observatory = NeuralObservatoryService(event_bus=self.event_bus)
            self.neural_observatory.start()
        except Exception:
            log.warning("NeuralObservatory: startup wiring failed", exc_info=True)
            self.neural_observatory = None

    def _register_fabric_modules(self) -> None:
        from core.acef_fabric_module import ACEFFabricModule
        from core.cmc_fabric_module import CMCFabricModule
        from core.kacf_fabric_module import KACFFabricModule

        self.fabric.register_module(KACFFabricModule(self.fabric, self.kacf_engine, self.kacf_orchestrator))
        self.fabric.register_module(ACEFFabricModule(self.fabric, self.acef_engine))
        self.fabric.register_module(CMCFabricModule(self.fabric, self.cmc))

    def _seed_initial_data(self) -> None:
        """Populate cognitive modules with initial data so the system
        is never in an empty state on startup."""
        import uuid as _uuid

        # ── CuriosityEngine: seed with self-reflective questions ──
        ce = self.curiosity_engine
        if not ce.internal_questions:
            seed_qs = [
                "Why is adaptive learning important for cognitive systems?",
                "How does error-driven learning relate to memory consolidation?",
                "What are the underlying principles of autonomous reasoning?",
                "How can I verify that my knowledge representations are stable?",
                "What would happen if my neural substrate changed its topology?",
            ]
            for q in seed_qs:
                ce.internal_questions.append(
                    {
                        "question": q,
                        "source": "init",
                        "timestamp": time.time(),
                    }
                )
                ce.total_questions_generated += 1
        if not ce.knowledge_gaps:
            for gap_text in [
                "Relationship between curiosity and knowledge acquisition",
                "How confidence levels affect decision quality",
                "Mechanisms of self-improvement in cognitive architectures",
            ]:
                ce.knowledge_gaps.append(
                    {
                        "gap": gap_text,
                        "importance": 0.5,
                        "discovered_at": time.time(),
                    }
                )
        ce.curiosity_score = max(ce.curiosity_score, 0.45)

        # ── GoalManager: seed with foundational self-improvement goals ──
        gm = self.goal_manager
        if not gm.goals:
            gm.add_goal(
                "growth",
                "Establish baseline cognitive capabilities",
                priority=0.8,
                source="init",
                target_metric="neuron_count",
                target_value=20,
            )
            gm.add_goal(
                "knowledge",
                "Expand knowledge base through file analysis",
                priority=0.7,
                source="init",
                target_metric="memory_size",
                target_value=50,
            )
            gm.add_goal(
                "improvement",
                "Reduce average error rate below 0.3",
                priority=0.6,
                source="init",
                target_metric="error",
                target_value=0.3,
            )

        # ── WorldModel: seed with self-knowledge entities ──
        wm = self.world_model
        if not wm.entities:
            for name, desc, conf in [
                ("AEON self", "Adaptive Evolutionary Ontological Network", 0.8),
                ("Neural substrate", "384-dim sentence-transformer embeddings", 0.7),
                ("Memory system", "Ephemeral + Consolidated evolutionary memory", 0.7),
                ("Cognitive modules", "87+ specialized cognitive processing modules", 0.6),
            ]:
                _eid = str(_uuid.uuid4())[:8]
                from core.world_model import WorldEntity

                entity = WorldEntity(name=name, entity_type="self", description=desc, source="init", reliability=conf)
                entity.confirmation_level = conf
                wm.entities[name] = entity
            wm.add_hypothesis(
                "AEON can achieve self-improvement through autonomous learning",
                ["File upload system", "Evolutionary memory", "Neural plasticity"],
                confidence=0.5,
            )

        # ── Reflection: seed with initial insight ──
        rf = self.reflection
        if not rf.insights:
            rf.insights.append("System initialized: 384-dim embeddings, 87+ modules, evolutionary memory active")

        # ── Motivation: already has default drives, just ensure non-zero ──
        mot = self.motivation
        if mot.drives.get("knowledge_acquisition", 0) < 0.1:
            mot.drives["knowledge_acquisition"] = 0.35

    def _orchestrator_stores(self) -> Dict[str, Any]:
        return {
            "cmc": getattr(self, "cmc", None),
            "simulation_engine": getattr(self, "simulation_engine", None),
            "knowledge_graph": getattr(self, "knowledge_graph", None),
        }

    def _coherence_inputs(self) -> Dict[str, Any]:
        """Real inputs of Coh = clip(K + I + D - P, 0, 1), read at call time."""
        from core.conflict_verdicts import classify_candidates

        candidates = self.candidate_store.all() if getattr(self, "candidate_store", None) else []
        effective = classify_candidates(candidates)["conflicting_effective"]
        validated = sum(1 for c in candidates if c.state == "validated")
        judged = validated + effective
        return {
            "knowledge_consistency": validated / judged if judged else 1.0,
            "identity_stability": float(self.identity.stability),
            "contradictions_unresolved": int(effective),
            "recent_decisions": [
                {"score": 1.0 - float(e)} for e in list(self.evaluator.error_history)[-20:]
            ],
        }

    def ensure_neural_population(self) -> Dict[str, Any]:
        """Grow the runtime engine to the seeded typed population. Never persists."""
        report = self.engine.ensure_typed_population()
        report["knowledge"] = self._seed_knowledge_neurons()
        self.state.neuron_count = len(self.engine.neurons)
        self.state.connection_count = sum(len(n.connections) for n in self.engine.neurons.values())
        log.info("Neural population at boot: %s", report)
        return report

    def restore(self) -> bool:
        try:
            # load_state APPENDS several persisted lists to the live stores
            # instead of replacing them (reasoning_engine.traces,
            # procedural_memory.execution_history, goal_manager goals,
            # experience_engine.experiences, adaptation_tracker.adaptations,
            # simulation_engine counterfactuals/results). Starting from a
            # non-empty list (a second restore in the same process: test
            # epochs, runtime reload, a second TestClient boot) duplicated the
            # history N->2N and the next persist wrote the doubled blob to
            # state.json (runaway state growth that stalled the full suite).
            # A restore replaces state: clear first, and put the in-memory
            # lists back only when no persisted state existed.
            _appended_lists = [
                self.reasoning_engine.traces,
                self.procedural_memory.execution_history,
                self.goal_manager.goals,
                self.goal_manager.completed_goals,
                self.experience_engine.experiences,
                self.adaptation_tracker.adaptations,
                self.simulation_engine.counterfactuals,
                self.simulation_engine.results,
            ]
            _prev_appended = [(lst, list(lst)) for lst in _appended_lists]
            for _lst in _appended_lists:
                _lst.clear()
            loaded = load_state(
                self.engine,
                self.memory,
                self.learning,
                self.meta,
                self.evaluator,
                self.budget,
                self.identity,
                self.state,
                self.scanner,
                self.file_parser,
                self.reasoning,
                self.simulation,
                self.autonomy,
                self.exploration,
                self.progression,
                self.communication,
                self.plugins,
                self.self_model,
                self.goal_manager,
                self.world_model,
                self.curiosity_engine,
                self.motivation,
                self.reflection,
                self.knowledge_validation,
                self.time_engine,
                self.experience_engine,
                self.stability_engine,
                self.maturity_engine,
                self.truth_engine,
                self.coherence_engine,
                self.language_acquisition,
                self.language_state,
                self.concept_space,
                self.internal_representation,
                self.multilingual_mapper,
                self.semantic_language_engine,
                self.language_evolution_state,
                ontology=self.ontology,
                knowledge_graph=self.knowledge_graph,
                concept_formation=self.concept_formation,
                procedural_memory=self.procedural_memory,
                adaptation_tracker=self.adaptation_tracker,
                reasoning_engine=self.reasoning_engine,
                attention=self.attention,
                simulation_engine=self.simulation_engine,
                meta_cognition=self.meta_cognition,
                value_system=self.value_system,
                goal_generator=self.goal_generator,
                decision_engine=self.decision_engine,
                creative_synthesis=self.creative_synthesis,
                social_cognition=self.social_cognition,
                narrative_identity=self.narrative_identity,
                cognitive_economy=self.cognitive_economy,
                global_workspace=self.global_workspace,
                observatory=self.observatory,
                cognitive_evolution_observatory=self.cognitive_evolution_observatory,
                lineage=self.lineage,
                bootstrap=self.bootstrap,
                capability=self.capability,
                conversation_learning=self.conversation_learning,
                cmc=self.cmc,
                cognitive_cycle=self.cognitive_cycle,
                knowledge_object_store=self.knowledge_object_store,
                reasoning_memory=self.reasoning_memory,
                episodic_memory=self.episodic_memory,
                candidate_store=self.candidate_store,
                mcrl=self.mcrl,
                document_provenance=self.document_provenance,
                abstract_reasoning_layer=self.abstract_reasoning_layer,
                cognitive_problem_solver=self.cognitive_problem_solver,
                evolution_history=self.evolution_history,
                source_continuum=getattr(self, "source_continuum", None),
                knowledge_reuse=getattr(self, "knowledge_reuse", None),
                behavioral_adaptation=getattr(self, "behavioral_adaptation", None),
                evolutionary_continuity=getattr(self, "evolutionary_continuity", None),
                cognitive_adaptation=getattr(self, "cognitive_adaptation", None),
                reasoning_policy=getattr(self, "reasoning_policy", None),
                strategy_exploration_policy=getattr(self, "strategy_exploration_policy", None),
                strategy_comparison_store=getattr(self, "strategy_comparison_store", None),
            )
        except RecoveryRequired:
            log.error(
                "RECOVERY_REQUIRED: state cannot be loaded and no valid backup "
                "exists — refusing to boot with an empty state (fail-closed)."
            )
            raise
        # A file that exists but did not load completely is still the good copy:
        # until a restart reads it, this runtime must not replace it.
        from core.persistence import SAVE_PATH
        self.load_incomplete = (
            not loaded and os.path.exists(SAVE_PATH) and os.path.getsize(SAVE_PATH) > 2)
        if self.load_incomplete:
            log.error("STATE_LOAD_INCOMPLETE: %s exists but could not be read in full; "
                      "saving is suspended so that the file is not overwritten", SAVE_PATH)
        if loaded:
            reindexed = _rebuild_consolidated_index(self.memory)
            log.info("State restored from disk (memory index: %d items)", reindexed)
        else:
            for _lst, _prev in _prev_appended:
                _lst[:] = _prev
            log.info("EMPTY_STATE: no prior state file found — fresh start allowed")
        self._repair_answer_counters()
        self._merge_duplicate_experiences()
        self.sync_language_evolution_state()
        self._run_acos_memory_tiering()
        self._project_semantic_memory()
        self._mark_exercise_sentences()
        from core.quality.gate import make_room

        make_room(self.candidate_store)
        return loaded

    def _repair_answer_counters(self) -> None:
        """A state saved before 2026-11-14 can hold answer counters inflated
        by training cycles; see ``core.live_metrics.repair_answer_counters``."""
        from core.live_metrics import repair_answer_counters
        try:
            outcome = repair_answer_counters(self.state)
        except Exception:
            log.warning("answer counter repair failed", exc_info=True)
            return
        if outcome.get("repaired"):
            log.warning(
                "ANSWER_COUNTERS_REPAIRED: training cycles had been counted as "
                "answers; before=%s after=%s (mean error preserved)",
                outcome["before"], outcome["after"])

    def _merge_duplicate_experiences(self) -> None:
        """A state saved before 2026-12-04 can hold the same passage twice
        (one document uploaded under two names); see ``core.memory_dedup``."""
        from core.memory_dedup import merge_duplicate_experiences
        try:
            merged = merge_duplicate_experiences(self.memory)
        except Exception:
            log.warning("duplicate experience merge failed", exc_info=True)
            return
        if merged:
            log.warning("DUPLICATE_EXPERIENCES_MERGED: %d identical passages "
                        "reinforce the item already in memory", merged)

    def _seed_knowledge_neurons(self) -> Dict[str, Any]:
        """Grow one neuron per concept the KAE consolidated (runtime only)."""
        try:
            from core.knowledge_acquisition_engine import VALIDATED_RULE_PREFIX

            kg = self.knowledge_graph
            nodes = getattr(kg, "nodes", None) or {}
            concepts: Dict[str, Any] = {}
            relations = []
            for edge in sorted(getattr(kg, "edges", None) or [], key=lambda e: str(e.id)):
                if getattr(edge, "obsolete", False):
                    continue
                if not any(str(r).startswith(VALIDATED_RULE_PREFIX) for r in (edge.rules or [])):
                    continue
                a, b = nodes.get(edge.source_id), nodes.get(edge.target_id)
                if a is None or b is None:
                    continue
                for node in (a, b):
                    concepts.setdefault(node.label, (float(edge.confidence or 0.5), node.embedding))
                relations.append((a.label, b.label, float(edge.confidence or 0.5)))
            items = []
            for label in sorted(concepts, key=str.casefold):
                confidence, stored = concepts[label]
                # The node carries the encoding of its label: encoding 3,000
                # labels again took 12 s at every boot.
                emb = stored if stored is not None and np.any(stored) else self.engine.embed_text(label)
                items.append((label, emb, confidence))
            return self.engine.seed_from_knowledge(items, relations)
        except Exception as exc:
            log_silent_error("state_manager", "seed_knowledge_neurons", exc=exc)
            return {"added": 0, "skipped": f"{type(exc).__name__}"}

    def _log_learned_relation(self, payload: Dict[str, Any]) -> None:
        """KAE hook: the learning log lists each relation when it is learned."""
        from core.relation_verbalizer import phrase_for

        self.learning_controller._generate_learning_event(
            event_type="consolidation", module="knowledge_acquisition",
            description=f"{payload.get('subject')} {phrase_for(str(payload.get('predicate')), 'out')} "
                        f"{payload.get('object')} ({payload.get('source')})",
            impact=float(payload.get("confidence") or 0.0))

    def _anchor_validated_knowledge(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """KAE hook: anchor the two concepts of a just-validated relation.

        Same operation as the boot seeding (`seed_from_knowledge`), applied to
        one relation as soon as the KAE consolidates it: the system evolves
        while it runs, so the neural layer must not wait for a restart.
        Idempotent (content-keyed neuron ids); runtime only, nothing persisted.
        """
        try:
            data = payload if isinstance(payload, dict) else getattr(payload, "data", {}) or {}
            kg = self.knowledge_graph
            labels = []
            for key in ("subject", "object"):
                raw = str(data.get(key, "") or "").strip()
                if not raw:
                    return {"added": 0, "skipped": "missing_endpoint"}
                node = kg.find_node(raw) if kg is not None else None
                if node is None:
                    return {"added": 0, "skipped": "endpoint_not_in_graph"}
                labels.append(str(node.label))
            conf = float(data.get("confidence", 0.5) or 0.5)
            items = [(label, self.engine.embed_text(label), conf) for label in labels]
            out = self.engine.seed_from_knowledge(items, [(labels[0], labels[1], conf)])
            self.state.neuron_count = len(self.engine.neurons)
            self.state.connection_count = sum(
                len(n.connections) for n in list(self.engine.neurons.values()))
            return out
        except Exception as exc:
            log_silent_error("state_manager", "anchor_validated_knowledge", exc=exc)
            return {"added": 0, "skipped": type(exc).__name__}

    def _project_semantic_memory(self) -> None:
        """Rebuild the SemanticGraph from the consolidated KG after a restore."""
        projection = getattr(self, "semantic_graph_projection", None)
        if projection is None:
            return
        try:
            count = projection.project_existing(self.knowledge_graph)
            log.info("Semantic memory projected from the KG: %d relations", count)
        except Exception as exc:
            log_silent_error("state_manager", "semantic_projection", exc=exc)

    def _mark_exercise_sentences(self) -> None:
        """Tell the answers which source sentences are only exercises.

        Edges read out of them before 2026-12-23 stay in the graph, unstated.
        """
        try:
            from core.relation_verbalizer import set_exercise_sentences
            sources = list(self.source_continuum._sources.values())
            count = set_exercise_sentences(u.text for rec in sources for u in rec.units)
            log.info("Exercise sentences never stated as facts: %d", count)
        except Exception as exc:
            log_silent_error("state_manager", "exercise_sentences", exc=exc)

    def _run_acos_memory_tiering(self) -> None:
        acos = getattr(self, "acos", None)
        if acos is None:
            return
        engine = getattr(acos.adaptive, "engine", None)
        if engine is None or engine.memory_tiers is None:
            return
        if engine.profile.memory_mode == "full":
            return
        try:
            moved = engine.memory_tiers.run_initial_tiering()
            if moved:
                log.info("ACOS memory tiering archived %s cold items", moved)
        except Exception:
            log.exception("ACOS memory tiering failed")

    def sync_language_evolution_state(self) -> None:
        """Derive language_evolution_state from real subsystems (SSOT: engine.vocab)."""
        try:
            les = self.language_evolution_state
            les.vocabulary_size = len(getattr(self.engine, "vocab", {}) or {})
            les.internal_symbols = len(getattr(self.internal_representation, "symbols", {}) or {})
            les.meanings_evolved = len(getattr(self.semantic_language_engine, "concepts", {}) or {})
            les.concept_count = len(getattr(self.concept_formation, "concepts", {}) or {})
            les.semantic_graph = len(getattr(self.concept_space, "concepts", {}) or {})
            mappings = self.language_acquisition.get_multilingual_mappings()
            les.multilingual_mappings = len(mappings) if mappings else 0
        except Exception:
            log.exception("Failed to sync language_evolution_state")

    def mark_dirty(self) -> None:
        from core.persistence import mark_dirty as _mark_dirty

        _mark_dirty("*")

    def _persist_kwargs(self) -> dict:
        """Gather the save caller kwargs (references only) on the current
        thread — the worker thread then only commits the prepared payload."""
        return dict(
            engine=self.engine, memory=self.memory, learning=self.learning,
            meta=self.meta, evaluator=self.evaluator, budget=self.budget,
            identity=self.identity, state=self.state, scanner=self.scanner,
            file_parser=self.file_parser, reasoning=self.reasoning,
            simulation=self.simulation, autonomy=self.autonomy,
            exploration=self.exploration, progression=self.progression,
            communication=self.communication, plugins=self.plugins,
            self_model=self.self_model, goal_manager=self.goal_manager,
            world_model=self.world_model, curiosity_engine=self.curiosity_engine,
            motivation=self.motivation, reflection=self.reflection,
            knowledge_validation=self.knowledge_validation,
            time_engine=self.time_engine, experience_engine=self.experience_engine,
            stability_engine=self.stability_engine, maturity_engine=self.maturity_engine,
            truth_engine=self.truth_engine, coherence_engine=self.coherence_engine,
            language_acquisition=self.language_acquisition,
            language_state=self.language_state, concept_space=self.concept_space,
            internal_representation=self.internal_representation,
            multilingual_mapper=self.multilingual_mapper,
            semantic_language_engine=self.semantic_language_engine,
            language_evolution_state=self.language_evolution_state,
            ontology=self.ontology, knowledge_graph=self.knowledge_graph,
            concept_formation=self.concept_formation,
            procedural_memory=self.procedural_memory,
            adaptation_tracker=self.adaptation_tracker,
            reasoning_engine=self.reasoning_engine, attention=self.attention,
            simulation_engine=self.simulation_engine,
            meta_cognition=self.meta_cognition, value_system=self.value_system,
            goal_generator=self.goal_generator, decision_engine=self.decision_engine,
            creative_synthesis=self.creative_synthesis,
            social_cognition=self.social_cognition,
            narrative_identity=self.narrative_identity,
            cognitive_economy=self.cognitive_economy,
            global_workspace=self.global_workspace, observatory=self.observatory,
            cognitive_evolution_observatory=self.cognitive_evolution_observatory,
            lineage=self.lineage, bootstrap=self.bootstrap,
            capability=self.capability,
            conversation_learning=self.conversation_learning,
            cmc=self.cmc, lil_interface=self.lil_interface,
            cognitive_cycle=self.cognitive_cycle,
            knowledge_object_store=self.knowledge_object_store,
            reasoning_memory=self.reasoning_memory,
            episodic_memory=self.episodic_memory,
            candidate_store=self.candidate_store,
            mcrl=self.mcrl,
            document_provenance=self.document_provenance,
            abstract_reasoning_layer=self.abstract_reasoning_layer,
            cognitive_problem_solver=self.cognitive_problem_solver,
            evolution_history=self.evolution_history,
            source_continuum=getattr(self, "source_continuum", None),
            knowledge_reuse=getattr(self, "knowledge_reuse", None),
            behavioral_adaptation=getattr(self, "behavioral_adaptation", None),
            evolutionary_continuity=getattr(self, "evolutionary_continuity", None),
            cognitive_adaptation=getattr(self, "cognitive_adaptation", None),
            reasoning_policy=getattr(self, "reasoning_policy", None),
            strategy_exploration_policy=getattr(self, "strategy_exploration_policy", None),
            strategy_comparison_store=getattr(self, "strategy_comparison_store", None),
        )

    def persist(self,
                force: bool = False,
                capability: Optional["MaintenanceCapability"] = None) -> None:
        global _save_lock
        from core.persistence import SAVE_PATH, is_dirty

        # Launch contract FIRST: may this *process* write the canonical at all?
        # core.launch_policy resolves AEON_PERSISTENCE_POLICY at call time
        # (undefined/unrecognised -> read_only) and requires the process-lifetime
        # canonical writer lock, so a second live runtime cannot become a writer
        # behind the operator's back. The lock is taken here, lazily, so every
        # write path is covered — not just the HTTP boot path.
        if is_canonical_writer() and not launch_writer_lock_held():
            ok, lock_reason = acquire_canonical_writer_lock(SAVE_PATH)
            if not ok:
                log.error("canonical writer lock refused: reason=%s path=%s",
                          lock_reason, SAVE_PATH)
        launch_allowed, launch_reason = authorize_launch_write(
            writer="core.state_manager")
        if not launch_allowed:
            # The runtime asks every few seconds; a read-only stack would log
            # this line forever. /health already reports the policy.
            log.log(logging.INFO if force else logging.DEBUG,
                    "canonical persist skipped: reason=%s force=%s", launch_reason, force)
            return

        if getattr(self, "linguistic", None) is not None:
            self.linguistic.registry.save(0.0 if force else self.linguistic.registry.EVERY)

        if getattr(self, "load_incomplete", False):
            log.log(logging.ERROR if force else logging.DEBUG,
                    "canonical persist skipped: reason=state_load_incomplete force=%s", force)
            return

        # Runtime-authoritative policy: read maintenance_mode() NOW, never a
        # module-level snapshot. The snapshot went stale the moment
        # set_maintenance_mode() flipped core.maintenance's own global while this
        # module kept its import-time copy, so the gate could disagree with the
        # policy (and with state_artifacts.authorize, which calls the function).
        allowed, reason = authorize_canonical_write(
            force=force, capability=capability, writer="core.state_manager")
        if not allowed:
            log.info("canonical persist skipped: reason=%s force=%s", reason, force)
            return

        now = time.time()
        if not force and now < getattr(self, "_autosave_rest_until", 0.0):
            return

        if force:
            # An explicit forced persist must not be silently dropped behind an
            # in-flight background save: wait for it so the forced write is the
            # one the caller observes after flush()/wait. Request-path saves
            # remain non-blocking.
            acquired = _save_lock.acquire(timeout=30.0)
        else:
            acquired = _save_lock.acquire(blocking=False)
        if not acquired:
            return

        spawned = False
        try:
            if force:
                from core.persistence import mark_dirty as _mark_dirty

                _mark_dirty("*")

            if not is_dirty() and (now - self._last_force_save) < _FORCE_SAVE_INTERVAL:
                return

            if (now - self._last_save_time) < _SAVE_INTERVAL and not is_dirty():
                return

            _save_done.clear()

            kwargs = self._persist_kwargs()

            def _run_save(kwargs: dict, force_full: bool, started: float) -> None:
                global _save_lock
                saved = False
                committed = False
                try:
                    committed = _save_incremental(kwargs, force_full=force_full)
                    saved = True
                except Exception:
                    log.exception("Save failed")
                finally:
                    # Dirty tracking lives in persistence._dirty_modules and is
                    # cleared only after a successful write (see _save_incremental).
                    # On failure the dirty set stays intact for the next retry
                    # (no silent data loss).
                    if saved:
                        self._last_save_time = time.time()
                        took = self._last_save_time - started
                        self._autosave_rest_until = (
                            self._last_save_time + took * _SAVE_REST_FACTOR
                            if took >= _SLOW_SAVE_SECONDS else 0.0)
                        if now - self._last_force_save >= _FORCE_SAVE_INTERVAL:
                            self._last_force_save = now
                    # Sidecars are anchored to the canonical epoch: they are
                    # written by this thread only when the state document was
                    # actually committed. A cache-only pass leaves them alone,
                    # so a sidecar can never be ahead of state.json.
                    if committed:
                        self._save_auxiliary_stores()
                    # Signal BEFORE releasing: a forced save waiting for the lock
                    # clears the event, and a late set() made the shutdown flush
                    # believe that save had already finished.
                    _save_done.set()
                    _save_lock.release()

            threading.Thread(
                target=_run_save,
                args=(kwargs, force, now),
                daemon=True,
                name="aeon-persist",
            ).start()
            spawned = True
        finally:
            if not spawned:
                _save_lock.release()

    def _save_auxiliary_stores(self) -> None:
        """Persist the small stores that hang off the canonical epoch.

        Runs on the save thread immediately after `state.json` is committed,
        never from the request thread and never on a cache-only pass.
        """
        sc = getattr(self, "self_correction", None)
        if sc is not None:
            try:
                sc.save()
            except Exception:
                log.debug("self_correction save failed", exc_info=True)

        cc_store = getattr(self, "cognitive_continuity", None)
        if cc_store is not None:
            try:
                cc_store.save()
            except Exception:
                log.debug("cognitive_continuity save failed", exc_info=True)

    def flush(self, timeout: float = 30.0) -> bool:
        """Block until an in-flight background save completes (if any).

        Returns immediately when no save is in flight (avoids a 30s stall at
        shutdown right after a no-op persist)."""
        global _save_lock
        if not _save_lock.locked():
            return True
        try:
            return _save_done.wait(timeout)
        except Exception:
            return False

    def mark_module_dirty(self, module_key: str) -> None:
        from core.persistence import mark_dirty

        mark_dirty(module_key)

    def reset(self, *, epoch_dir: Optional[str] = None) -> None:
        """Rebuild the process-wide cognitive runtime state.

        Production semantics (``epoch_dir=None``): unchanged — the
        persistence-backed stores are reconstructed against the real data
        directory (they reload their on-disk mirrors), and the long-lived
        identity objects (lineage, scanner/file data, semantic graph,
        bootstrap/capability/evolution history) are preserved in place.

        Test/reboot semantics (``epoch_dir=<fresh dir>``): every
        persistence-backed store is rebuilt against a totally empty epoch
        directory, and the long-lived persistence stores that are NOT rebuilt
        by a plain reset (``strategy_comparison_store``, ``knowledge_graph``)
        are rebound to fresh empty instances. This is the explicit
        "clean runtime epoch" boundary: no state left by a prior runtime or a
        prior test module can survive. ``get_state()`` stays construct-only
        (M7): restore() remains the only boot persistence source.
        """
        old_scanner_urls = list(getattr(self.scanner, "custom_urls", []))
        old_scanner_history = list(getattr(self.scanner, "scan_history", []))
        old_scanner_topics = list(getattr(self.scanner, "topics", []))
        old_scanner_schedule = getattr(self.scanner, "schedule", None)

        _old_file_ids = list(getattr(self.file_parser, "files", {}).keys())
        old_file_data = {fid: dict(fi.__dict__) for fid, fi in getattr(self.file_parser, "files", {}).items()}
        old_upload_dir = getattr(self.file_parser, "upload_dir", "")

        old_semantic_graph = self.semantic_graph
        old_language_cognition = self.language_cognition
        old_language_generator = self.language_generator

        old_lineage = self.lineage
        old_bootstrap = self.bootstrap
        old_capability = self.capability
        old_evolution_history = self.evolution_history

        persistence_root = os.path.abspath(epoch_dir) if epoch_dir is not None else self.data_dir
        self._pending_epoch_dir = persistence_root if epoch_dir is not None else None

        self.engine = CognitiveEngine(n_neurons=20)
        self.engine.ensure_typed_population()
        self.memory = EvolutionaryMemory()
        self.learning = LearningEngine(self.engine, self.memory)
        self.meta = MetaNetwork()
        self.evaluator = ErrorEvaluator()
        self.budget = BudgetManager()
        self.identity = IdentityModule()
        self.state = SystemState()
        self.state.neuron_count = len(self.engine.neurons)
        self.state.connection_count = sum(len(n.connections) for n in self.engine.neurons.values())
        self.scanner = WebScanner(embed_fn=self.engine.embed_text)
        self.file_parser = FileParser()

        self.adaptation_tracker = AdaptationTracker()
        self.cognitive_adaptation = CognitiveAdaptationStore(data_dir=persistence_root)
        self.knowledge_reuse = KnowledgeReuseStore(event_bus=self.event_bus, data_dir=persistence_root)
        self.behavioral_adaptation = BehavioralAdaptationEngine(event_bus=self.event_bus, data_dir=persistence_root)
        self.evolutionary_continuity = EvolutionContinuityStore(
            data_dir=persistence_root,
            event_bus=self.event_bus,
        )
        self.reasoning_policy = ReasoningPolicyStore(event_bus=self.event_bus, data_dir=persistence_root)

        if epoch_dir is not None:
            self.strategy_comparison_store = StrategyComparisonStore(data_dir=persistence_root)
            self.knowledge_graph = EnhancedKnowledgeGraph()
            # Clean-epoch boundary: the KnowledgeAcquisitionEngine survives a
            # plain reset, and _init_acquisition preserves its candidate_store/
            # episodic_memory when acquisition is not None — so a previous
            # test module's candidates would leak into the next module. Force
            # _init_acquisition to rebuild a fresh store for the new epoch.
            self.acquisition = None
            # DocumentProvenanceRegistry is built only in __init__ (never in
            # reset), so the previous module's upload-provenance records would
            # survive into the next epoch and make the next module's /ask see
            # INFORMATION where it expects SEMANTIC_SIGNAL.
            from core.document_provenance import DocumentProvenanceRegistry
            self.document_provenance = DocumentProvenanceRegistry()

        # Restore scanner data
        self.scanner.custom_urls = old_scanner_urls
        self.scanner.scan_history = old_scanner_history
        self.scanner.topics = old_scanner_topics
        if old_scanner_schedule:
            from core.web_scanner import ScanSchedule

            self.scanner.schedule = ScanSchedule(
                interval_seconds=old_scanner_schedule.interval_seconds,
                countries=list(getattr(old_scanner_schedule, "countries", [])),
                queries=list(getattr(old_scanner_schedule, "queries", [])),
                custom_urls=list(getattr(old_scanner_schedule, "custom_urls", [])),
                active=False,
                last_scan=getattr(old_scanner_schedule, "last_scan", 0.0),
                next_scan=getattr(old_scanner_schedule, "next_scan", 0.0),
                total_scans=getattr(old_scanner_schedule, "total_scans", 0),
            )

        # Restore file parser data
        if old_upload_dir:
            self.file_parser.upload_dir = old_upload_dir
            os.makedirs(old_upload_dir, exist_ok=True)
        self.file_parser._name_index.clear()
        for fid, fd in old_file_data.items():
            info = FileInfo(
                file_id=fd.get("id", fid),
                filename=fd.get("filename", ""),
                original_name=fd.get("original_name", ""),
                ext=fd.get("ext", ""),
                size=fd.get("size", 0),
                content=fd.get("content", ""),
                chunks=list(fd.get("chunks", [])),
                timestamp=fd.get("timestamp", time.time()),
            )
            self.file_parser.files[fid] = info
            self.file_parser._name_index[info.original_name.lower()] = fid

        self.orchestrator = SynthesisOrchestrator(self.engine, self.memory, self.file_parser)
        self.reasoning = ReasoningModule(self.memory, embed_fn=self.engine.embed_text)
        self.simulation = SimulationModule(self.memory, embed_fn=self.engine.embed_text)
        self.autonomy = AutonomyModule(self.memory)
        self.exploration = ExplorationModule(self.memory, embed_fn=self.engine.embed_text)
        self.progression = ProgressionModule(self.memory)
        self.communication = CommunicationAPI(entity_id="aeon_primary")
        self.plugins = PluginRegistry()

        self.self_model = SelfModel(self.memory)
        self.goal_manager = GoalManager()
        self.world_model = WorldModel(self.memory)
        self.curiosity_engine = CuriosityEngine(self.memory, embed_fn=self.engine.embed_text)
        self.motivation = MotivationModule()
        self.reflection = ReflectionModule(self.memory)

        self.knowledge_validation = KnowledgeValidationEngine(self.memory)
        self.time_engine = TimeEngine()
        self.experience_engine = ExperienceEngine(self.memory)
        self.stability_engine = StabilityEngine()
        self.maturity_engine = MaturityEngine()
        self.truth_engine = TruthEngine()
        self.coherence_engine = CoherenceEngine()

        self.semantic_graph = old_semantic_graph or SemanticGraph()
        self.internal_language = InternalLanguage()
        self.language_cognition = old_language_cognition or LanguageCognition(
            semantic_graph=self.semantic_graph,
            memory=self.memory,
        )
        self.language_generator = old_language_generator or LanguageGenerator(
            language=self.language_cognition,
            semantic_graph=self.semantic_graph,
        )

        self.lineage = old_lineage
        self.bootstrap = old_bootstrap
        self.capability = old_capability
        self.evolution_history = old_evolution_history
        self.language_learning = LanguageLearning(
            morphology=self.language_cognition.morphology,
        )

        self.language_acquisition = LanguageAcquisitionEngine(
            embed_fn=self.engine.embed_text,
        )

        self.language_state = LanguageState()

        self.concept_space = ConceptSpace(embed_fn=self.engine.embed_text)
        self.internal_representation = InternalRepresentationEngine()
        self.multilingual_mapper = MultilingualMapper()
        self.semantic_language_engine = SemanticLanguageEngine(
            embed_fn=self.engine.embed_text,
            concept_space=self.concept_space,
            internal_repr=self.internal_representation,
            multilingual_mapper=self.multilingual_mapper,
            memory=self.memory,
        )
        self.language_evolution_state = LanguageEvolutionState()

        self.concept_emergence = ConceptEmergenceEngine(
            embed_fn=self.engine.embed_text,
        )
        self.dynamic_concept_space = DynamicConceptSpace(
            embed_fn=self.engine.embed_text,
        )
        self.meta_learning = MetaLearningEngine()
        self.evolution_controller = EvolutionController()
        self.knowledge_generation = KnowledgeGenerationEngine(
            embed_fn=self.engine.embed_text,
        )

        self.user_model = UserState()
        self.user_interface = UserCognitiveInterface()
        self.explanation_engine = ExplanationEngine()

        self.concept_formation = ConceptFormationEngine(
            embed_fn=self.engine.embed_text,
        )

        self.reality_alignment = RealityAlignment(
            embed_fn=self.engine.embed_text,
        )

        self.neural_specialization = NeuralSpecializationEngine(
            n_dims=self.engine.n_dims,
        )
        self.neural_plasticity = NeuralPlasticityEngine()
        self.neural_population = NeuralPopulationEngine(
            embed_fn=self.engine.embed_text,
        )

        self.concept_space_engine = ConceptSpaceEngine(
            embed_fn=self.engine.embed_text,
        )
        self.language_evolution = LanguageEvolutionEngine()
        self.self_organization = SelfOrganizationEngine()
        self.collective_intelligence = CollectiveIntelligence()
        self.cognitive_state = CognitiveState()

        self.identity_evolution = IdentityEvolutionEngine()
        self.grammar_engine = GrammarEngine(self.language_acquisition)

        self.message_bus = NeuralMessageBus()
        self.scheduler = NeuralScheduler(
            embed_fn=self.engine.embed_text,
            message_bus=self.message_bus,
            num_workers=4,
        )
        self.thought_engine = InternalThoughtEngine(
            memory=self.memory,
            embed_fn=self.engine.embed_text,
        )
        self.runtime = CognitiveRuntime(embed_fn=self.engine.embed_text)

        from core.dcf.accf import ACCFConfig, ACCFEventBus, NarrativeGenerator, TellingEngine, ThinkingEngine

        self.accf_config = ACCFConfig.from_env()
        self.accf_bus = ACCFEventBus(self.accf_config)
        self.accf_narrative = NarrativeGenerator(self.accf_config)
        self.accf_thinking = ThinkingEngine(self.accf_config, self.accf_bus, self.accf_narrative)
        self.accf_telling = TellingEngine(self.accf_config, self.accf_bus, self.accf_narrative)

        self.conversation_learning = ConversationLearningEngine(
            embed_fn=self.engine.embed_text,
            memory=self.memory,
        )

        self.cmc = CognitiveMemoryController(
            memory=self.memory,
            ontology=self.ontology,
            procedural_memory=self.procedural_memory,
            experience_engine=self.experience_engine,
            knowledge_validation=self.knowledge_validation,
            embed_fn=self.engine.embed_text,
        )
        self.curiosity_engine.bind_cmc(self.cmc)
        self.memory_retrieval = MemoryRetrievalController(
            cmc=self.cmc,
            semantic_memory=self.semantic_graph,
            procedural_memory=self.procedural_memory,
            embed_fn=self.engine.embed_text,
        )

        from core.air import AIRRepresentationEngine
        from core.communication_intent import CommunicationIntentPlanner
        from core.contradiction_object import ContradictionObjectEngine
        from core.feedback_learner import FeedbackLearner
        from core.lil_interface import LILInterface
        from core.uncertainty_realizer import UncertaintyRealizer

        self.air = AIRRepresentationEngine(embed_fn=self.engine.embed_text)
        self.air.bind(
            semantic_graph=self.semantic_graph,
            knowledge_graph=self.knowledge_graph,
            ontology=self.ontology,
            cmc=self.cmc,
            multilingual_mapper=self.multilingual_mapper,
        )
        self.uncertainty_realizer = UncertaintyRealizer()
        self.feedback_learner = FeedbackLearner()
        self.contradiction_objects = ContradictionObjectEngine(
            cmc=self.cmc,
            uncertainty_realizer=self.uncertainty_realizer,
        )
        self.communication_planner = CommunicationIntentPlanner(
            air=self.air,
            uncertainty_realizer=self.uncertainty_realizer,
            grammar_engine=self.grammar_engine,
            language_generator=self.language_generator,
            semantic_language_engine=self.semantic_language_engine,
            feedback_learner=self.feedback_learner,
            multilingual_mapper=self.multilingual_mapper,
            language_acquisition=self.language_acquisition,
        )
        self.lil_interface = LILInterface(
            air=self.air,
            uncertainty_realizer=self.uncertainty_realizer,
            planner=self.communication_planner,
            feedback_learner=self.feedback_learner,
            contradiction_objects=self.contradiction_objects,
            language_cognition=self.language_cognition,
            semantic_language_engine=self.semantic_language_engine,
            conversation_learning=self.conversation_learning,
            cmc=self.cmc,
            multilingual_mapper=self.multilingual_mapper,
            embed_fn=self.engine.embed_text,
        )

        self.experience_replay = ExperienceReplay(
            memory=self.memory,
            concept_formation=self.concept_formation,
            event_bus=self.event_bus,
        )

        self.interaction_orchestrator = InteractionOrchestrator(
            embed_fn=self.engine.embed_text,
        )
        self.interaction_controller = InteractionController(
            curiosity_engine=self.curiosity_engine,
        )
        self.cognitive_transparency = CognitiveTransparency()

        self._init_ethics()

        self.interaction_orchestrator.bootstrap(
            engine=self.engine,
            memory=self.memory,
            ontology=self.ontology,
        )

        self.runtime.bind_modules(
            scheduler=self.scheduler,
            message_bus=self.message_bus,
            thought_engine=self.thought_engine,
            engine=self.engine,
            memory=self.memory,
            meta_network=self.meta,
            goal_manager=self.goal_manager,
            curiosity=self.curiosity_engine,
            reflection=self.reflection,
            autonomy=self.autonomy,
            evaluator=self.evaluator,
            identity=self.identity,
            world_model=self.world_model,
            stability=self.stability_engine,
            coherence=self.coherence_engine,
            semantic_graph=self.semantic_graph,
            language_cognition=self.language_cognition,
            language_generator=self.language_generator,
            language_learning=self.language_learning,
            internal_language=self.internal_language,
            language_acquisition=self.language_acquisition,
            concept_space=self.concept_space,
            internal_representation=self.internal_representation,
            multilingual_mapper=self.multilingual_mapper,
            semantic_language_engine=self.semantic_language_engine,
            concept_formation=self.concept_formation,
            reality_alignment=self.reality_alignment,
            neural_specialization=self.neural_specialization,
            neural_plasticity=self.neural_plasticity,
            event_bus=self.event_bus,
            accf_thinking=self.accf_thinking,
            accf_telling=self.accf_telling,
            accf_bus=self.accf_bus,
            experience_replay=self.experience_replay,
            meta_learning=self.meta_learning,
            self_organization=self.self_organization,
            concept_emergence=self.concept_emergence,
            cmc=self.cmc,
        )
        self.validation = CognitiveValidationFramework()
        self.validation.bind_modules(
            cognitive_engine=self.engine,
            memory=self.memory,
            state=self.state,
            neural_specialization=self.neural_specialization,
            neural_plasticity=self.neural_plasticity,
            language_state=self.language_state,
            language_cognition=self.language_cognition,
            language_acquisition=self.language_acquisition,
            semantic_language_engine=self.semantic_language_engine,
            language_evolution_state=self.language_evolution_state,
            concept_emergence=self.concept_emergence,
            dynamic_concept_space=self.dynamic_concept_space,
            meta_learning=self.meta_learning,
            evolution_controller=self.evolution_controller,
            knowledge_generation=self.knowledge_generation,
            concept_formation=self.concept_formation,
            concept_space=self.concept_space,
            semantic_graph=self.semantic_graph,
            reasoning=self.reasoning,
            simulation=self.simulation,
            world_model=self.world_model,
            identity=self.identity,
            curiosity_engine=self.curiosity_engine,
            motivation=self.motivation,
            autonomy=self.autonomy,
            reflection=self.reflection,
            reality_alignment=self.reality_alignment,
        )
        self.runtime.set_persist_callback(self.persist)
        self.runtime.bind_evolution_inputs(self._coherence_inputs, budget=self.budget)
        self.interaction_orchestrator.bind_stores(self._orchestrator_stores)

        self.prediction_engine = PredictionEngine(embed_fn=self.engine.embed_text)
        self.memory_of_change = MemoryOfChange()
        self.cognitive_cycle = CognitiveCycle(
            embed_fn=self.engine.embed_text,
            prediction_engine=self.prediction_engine,
            memory_of_change=self.memory_of_change,
            memory=self.memory,
            cmc=self.cmc,
            air=self.air,
            world_model=self.world_model,
            reality_alignment=self.reality_alignment,
            curiosity_engine=self.curiosity_engine,
            observatory=self.observatory,
            event_bus=self.event_bus,
        )

        self._init_acos()

        self.modules = {
            "cognitive_engine": self.engine,
            "memory": self.memory,
            "acos": self.acos,
            "learning": self.learning,
            "reasoning": self.reasoning,
            "simulation": self.simulation,
            "exploration": self.exploration,
            "identity": self.identity,
            "self_model": self.self_model,
            "goal_manager": self.goal_manager,
            "world_model": self.world_model,
            "curiosity_engine": self.curiosity_engine,
            "motivation": self.motivation,
            "reflection": self.reflection,
            "knowledge_validation": self.knowledge_validation,
            "time_engine": self.time_engine,
            "experience_engine": self.experience_engine,
            "stability_engine": self.stability_engine,
            "maturity_engine": self.maturity_engine,
            "truth_engine": self.truth_engine,
            "coherence_engine": self.coherence_engine,
            "message_bus": self.message_bus,
            "scheduler": self.scheduler,
            "thought_engine": self.thought_engine,
            "runtime": self.runtime,
            "semantic_graph": self.semantic_graph,
            "language_cognition": self.language_cognition,
            "language_generator": self.language_generator,
            "language_learning": self.language_learning,
            "language_acquisition": self.language_acquisition,
            "concept_space": self.concept_space,
            "internal_representation": self.internal_representation,
            "multilingual_mapper": self.multilingual_mapper,
            "semantic_language_engine": self.semantic_language_engine,
            "internal_language": self.internal_language,
            "concept_formation": self.concept_formation,
            "reality_alignment": self.reality_alignment,
            "neural_specialization": self.neural_specialization,
            "neural_plasticity": self.neural_plasticity,
            "event_bus": self.event_bus,
            "prediction_engine": self.prediction_engine,
            "memory_of_change": self.memory_of_change,
            "cognitive_cycle": self.cognitive_cycle,
            "observatory": self.observatory,
            "cognitive_evolution_observatory": self.cognitive_evolution_observatory,
        }
        self._init_router()
        self._init_acquisition()
        self.cognitive_router.set_candidate_store(self.candidate_store)
        self._init_network_plasticity()
        self._init_source_continuum()
        self._init_knowledge_memory_projection()
        self._init_service_layer()
        self._init_cognitive_regions()
        self.scanner.set_store_callback(lambda *a, **k: None)
        self._pending_epoch_dir = None
        log.info("System reset completed cleanly")


_STATE = None


def get_state() -> AEONState:
    """Return the process-wide AEONState singleton.

    Construction is lazy (first call). Persistence restore is intentionally NOT
    triggered here: it happens in the app ``lifespan`` (or an explicit
    ``restore()`` call), so a corrupt/no-backup state fails closed at BOOT
    (RecoveryRequired/NoValidBackup propagates out of the startup handler)
    instead of being swallowed during ``import main``. M7 recovery contract.
    """
    global _STATE
    if _STATE is None:
        _STATE = AEONState()
    return _STATE
