from __future__ import annotations

import logging
import os
import threading
import time

from core.adaptation_memory import AdaptationTracker
from core.attention_mechanism import AttentionMechanism
from core.autonomy_module import AutonomyModule
from core.budget_manager import BudgetManager
from core.cognitive_engine import CognitiveEngine
from core.cognitive_runtime import CognitiveRuntime
from core.coherence_engine import CoherenceEngine
from core.communication_api import CommunicationAPI
from core.cognitive_validation_framework import CognitiveValidationFramework
from core.collective_intelligence import CollectiveIntelligence
from core.concept_emergence_engine import ConceptEmergenceEngine
from core.concept_space_engine import ConceptSpaceEngine
from core.concept_formation_engine import ConceptFormationEngine
from core.dynamic_concept_space import DynamicConceptSpace
from core.evolution_controller import EvolutionController
from core.knowledge_generation_engine import KnowledgeGenerationEngine
from core.language_evolution_engine import LanguageEvolutionEngine
from core.meta_learning_engine import MetaLearningEngine
from core.concept_space import ConceptSpace
from core.curiosity_engine import CuriosityEngine
from core.neural_plasticity import NeuralPlasticityEngine
from core.neural_population_engine import NeuralPopulationEngine
from core.neural_specialization import NeuralSpecializationEngine
from core.reality_alignment import RealityAlignment
from core.self_organization_engine import SelfOrganizationEngine
from core.error_evaluator import ErrorEvaluator
from core.evolutionary_memory import EvolutionaryMemory
from core.experience_engine import ExperienceEngine
from core.exploration_module import ExplorationModule
from core.file_parser import FileInfo, FileParser
from core.goal_manager import GoalManager
from core.identity_module import IdentityModule
from core.internal_thought_engine import InternalThoughtEngine
from core.internal_language import InternalLanguage
from core.internal_representation import InternalRepresentationEngine
from core.knowledge_validation import KnowledgeValidationEngine
from core.language_acquisition_engine import LanguageAcquisitionEngine
from core.multilingual_mapper import MultilingualMapper
from core.semantic_language_engine import SemanticLanguageEngine
from core.language_cognition import LanguageCognition
from core.language_generator import LanguageGenerator
from core.language_learning import LanguageLearning
from core.semantic_graph import SemanticGraph
from core.simulation_engine import SimulationEngine
from core.ontology_engine import OntologyEngine
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.learning_engine import LearningEngine
from core.maturity_engine import MaturityEngine
from core.meta_network import MetaNetwork
from core.motivation_module import MotivationModule
from core.neural_message_bus import NeuralMessageBus
from core.neural_scheduler import NeuralScheduler
from core.persistence import load_state, save_state
from core.plugin_registry import PluginRegistry
from core.event_bus import EventBus
from core.procedural_memory import ProceduralMemory
from core.progression_module import ProgressionModule
from core.reasoning_engine import ReasoningEngine
from core.reasoning_memory import ReasoningMemory
from core.reasoning_module import ReasoningModule
from core.reflection_module import ReflectionModule
from core.self_model import SelfModel
from core.simulation_module import SimulationModule
from core.stability_engine import StabilityEngine
from core.synthesis_orchestrator import SynthesisOrchestrator
from core.time_engine import TimeEngine
from core.truth_engine import TruthEngine
from core.user_cognitive_interface import UserCognitiveInterface
from core.user_model import UserState
from core.explanation_engine import ExplanationEngine
from core.web_scanner import WebScanner
from core.cognitive_bootstrap import CognitiveBootstrapEngine
from core.cognitive_capability import CognitiveCapabilityEngine
from core.cognitive_lineage import SnapshotLineageEngine
from core.grammar_engine import GrammarEngine
from core.identity_evolution_engine import IdentityEvolutionEngine
from core.conversation_learning import ConversationLearningEngine
from core.candidate_knowledge import CandidateKnowledgeStore
from core.episodic_memory import EpisodicMemory
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.cognitive_memory_controller import CognitiveMemoryController
from core.experience_replay import ExperienceReplay
from core.interaction_orchestrator import InteractionOrchestrator
from core.interaction_controller import InteractionController
from core.cognitive_transparency import CognitiveTransparency
from core.cognitive_cycle import CognitiveCycle
from core.prediction_engine import PredictionEngine
from core.memory_of_change import MemoryOfChange
from models.cognitive_state import CognitiveState
from core.world_model import WorldModel
from models.state import AutonomyPhase, LanguageEvolutionState, LanguageState, SystemState

log = logging.getLogger("aeon")

_save_lock = False
_save_done = threading.Event()
_SAVE_INTERVAL = 10.0
_FORCE_SAVE_INTERVAL = 30.0


def setup_logging() -> None:
    level = getattr(logging, os.environ.get("AEON_LOG_LEVEL", "INFO").upper())
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(name)s] %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )


class AEONState:
    def __init__(self) -> None:
        self._dirty = 0
        self._last_save_time = 0.0
        self._last_force_save = 0.0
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
        self.state.connection_count = sum(
            len(n.connections) for n in self.engine.neurons.values()
        )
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

        from core.dcf.accf import ACCFConfig, ACCFEventBus, NarrativeGenerator, ThinkingEngine, TellingEngine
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

        from core.air import AIRRepresentationEngine
        from core.uncertainty_realizer import UncertaintyRealizer
        from core.communication_intent import CommunicationIntentPlanner
        from core.feedback_learner import FeedbackLearner
        from core.contradiction_object import ContradictionObjectEngine
        from core.lil_interface import LILInterface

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


        self.interaction_orchestrator.bootstrap(
            engine=self.engine, memory=self.memory, ontology=self.ontology,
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

        from core.meta_cognitive_monitor import MetaCognitiveMonitor
        from core.value_system import ValueSystem
        from core.goal_generator import GoalGenerator
        from core.executive_decision_engine import ExecutiveDecisionEngine
        from core.creative_synthesis import CreativeSynthesis
        from core.social_cognition import SocialCognition
        from core.narrative_identity import NarrativeIdentity
        from core.cognitive_economy import CognitiveEconomy
        from core.global_workspace import GlobalWorkspace
        from core.observatory import AEONObservatory

        self.meta_cognition = MetaCognitiveMonitor(embed_fn=self.engine.embed_text)
        self.value_system = ValueSystem()
        self.goal_generator = GoalGenerator(embed_fn=self.engine.embed_text)
        self._init_ethics()
        self.decision_engine = ExecutiveDecisionEngine(embed_fn=self.engine.embed_text)
        self.creative_synthesis = CreativeSynthesis(embed_fn=self.engine.embed_text)
        self.social_cognition = SocialCognition(embed_fn=self.engine.embed_text)
        self.narrative_identity = NarrativeIdentity(embed_fn=self.engine.embed_text)
        self.cognitive_economy = CognitiveEconomy()
        self.global_workspace = GlobalWorkspace(embed_fn=self.engine.embed_text)
        self.observatory = AEONObservatory(embed_fn=self.engine.embed_text)
        self.observatory.set_cei_provider(self._canonical_cei)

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

        self._init_network_plasticity()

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
        semantic_learning = getattr(
            getattr(self, "cognitive_router", None), "_semantic_learning", None
        )
        validator = (
            semantic_learning.validator if semantic_learning is not None else None
        )
        consolidation = (
            semantic_learning.consolidation if semantic_learning is not None else None
        )
        self.region_registry = CognitiveRegionRegistry()
        install_regions(self.region_registry, {
            "perception": self.engine,
            "semantic_learning": semantic_learning,
            "entity_recognition": validator,
            "knowledge_acquisition": getattr(self, "acquisition", None),
            "validation": self.knowledge_validation,
            "memory_consolidation": consolidation,
            "reasoning": self.reasoning_engine,
            "decision": self.decision_engine,
            "response_generation": self.cognitive_router,
        })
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
                "ACOS: stored memory dim %s differs from profile target %s; "
                "keeping engine dim %s",
                stored_dim, target, self.engine.n_dims,
            )
            return
        try:
            self.engine.rebuild_embedding(mode)
        except Exception:
            log.exception("ACOS embedding profile apply failed")

    def _init_ethics(self) -> None:
        from aeon_core.ethics.ethical_core import EthicalCore
        from core.ethical_router import EthicalRouter
        from core.ethical_nudge import EthicalNudgeEngine
        from core.ethics_review_board import EthicsReviewBoard
        from core.dilemma_resolver import DilemmaResolver

        self._ethical_core = EthicalCore()
        self.ethical_router = EthicalRouter(
            ethical_core=self._ethical_core, value_system=self.value_system,
        )
        self.ethical_nudge = EthicalNudgeEngine(
            ethical_core=self._ethical_core, value_system=self.value_system,
        )
        self.ethics_review_board = EthicsReviewBoard(value_system=self.value_system)
        self.dilemma_resolver = DilemmaResolver(value_system=self.value_system)

    def _canonical_cei(self):
        """Canonical Cognitive Evolution Index, shared with /evolution/cei."""
        snapshot = self.validation._capture_snapshot("CEI")
        verified = snapshot.memory.get("verified_knowledge", 0)
        total_mem = max(snapshot.memory.get("total", 1), 1)
        consolidated = snapshot.memory.get("consolidated_count", 0)
        knowledge_score = max(verified / total_mem, consolidated / max(total_mem, 1) * 0.5)
        reasoning_score = min(1.0, snapshot.reasoning.get("total_operations", 0) / 100)
        autonomy_score = snapshot.autonomy.get("autonomy_level", 0)
        lang_score = snapshot.language.get("semantic_coherence", 0)
        identity_score = snapshot.identity.get("stability", 0.5)
        creativity_score = min(1.0, snapshot.curiosity.get("curiosity_score", 0) * 1.5)
        avg_reliability = snapshot.neural.get("avg_reliability", 0.5)
        stability_score = float(identity_score * 0.5 + avg_reliability * 0.5)
        value = self.validation.compute_cei(
            knowledge_score=knowledge_score,
            reasoning_score=reasoning_score,
            autonomy_score=autonomy_score,
            language_score=lang_score,
            identity_score=identity_score,
            creativity_score=creativity_score,
            stability_score=stability_score,
        )
        dims = [
            ("knowledge", knowledge_score, 0.22),
            ("reasoning", reasoning_score, 0.17),
            ("autonomy", autonomy_score, 0.13),
            ("language", lang_score, 0.13),
            ("identity", identity_score, 0.13),
            ("creativity", creativity_score, 0.09),
            ("stability", stability_score, 0.13),
        ]
        return value, dims

    def _init_router(self) -> None:
        from core.cognitive_router import CognitiveRouter
        from core.knowledge_object import KnowledgeObjectStore
        from core.query_normalizer import QueryNormalizer
        from core.query_intent_classifier import QueryIntentClassifier
        from core.knowledge_sufficiency_engine import KnowledgeSufficiencyEngine
        from core.cognitive_response_engine import CognitiveResponseEngine
        from core.reflection_engine import ReflectionEngine
        from core.relevance.semantic_relevance_validator import SemanticRelevanceValidator
        self.intent_classifier = QueryIntentClassifier()
        self.query_normalizer = QueryNormalizer()
        self.sufficiency_engine = KnowledgeSufficiencyEngine()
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
        self.gap_store = KnowledgeGapStore()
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
        if hasattr(self.cognitive_router, "_semantic_learning"):
            self.file_parser.set_semantic_learning(
                self.cognitive_router._semantic_learning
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
        semantic_learning = getattr(
            getattr(self, "cognitive_router", None), "_semantic_learning", None
        )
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
        )
        if semantic_learning is not None:
            semantic_learning.set_acquisition(self.acquisition)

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
                self.acquisition.register_knowledge_hook(
                    self.network_evolution.on_knowledge_validated
                )
            except Exception:
                pass

    def _init_service_layer(self) -> None:
        """Wire the high-level service layer: KACF knowledge pipeline,
        ACEF education framework, Cognitive Execution Fabric, and the
        learning/reflection/analysis services + service container."""
        from core.kacf_engine import KACFEngine
        from core.kacf_orchestrator import KACFOrchestrator
        from core.acef_engine import AdaptiveCognitiveEducationFramework
        from core.cognitive_fabric import CognitiveExecutionFabric, CognitiveRuntimeFabric
        from core.cognitive_learning_controller import CognitiveLearningController
        from core.cognitive_state_analyzer import CognitiveStateAnalyzer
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
            self.neural_observatory = NeuralObservatoryService(
                event_bus=self.event_bus)
            self.neural_observatory.start()
        except Exception:
            log.warning("NeuralObservatory: startup wiring failed", exc_info=True)
            self.neural_observatory = None

    def _register_fabric_modules(self) -> None:
        from core.kacf_fabric_module import KACFFabricModule
        from core.acef_fabric_module import ACEFFabricModule
        from core.cmc_fabric_module import CMCFabricModule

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
                ce.internal_questions.append({
                    "question": q, "source": "init", "timestamp": time.time(),
                })
                ce.total_questions_generated += 1
        if not ce.knowledge_gaps:
            for gap_text in [
                "Relationship between curiosity and knowledge acquisition",
                "How confidence levels affect decision quality",
                "Mechanisms of self-improvement in cognitive architectures",
            ]:
                ce.knowledge_gaps.append({
                    "gap": gap_text, "importance": 0.5,
                    "discovered_at": time.time(),
                })
        ce.curiosity_score = max(ce.curiosity_score, 0.45)

        # ── GoalManager: seed with foundational self-improvement goals ──
        gm = self.goal_manager
        if not gm.goals:
            gm.add_goal("growth", "Establish baseline cognitive capabilities",
                        priority=0.8, source="init",
                        target_metric="neuron_count", target_value=20)
            gm.add_goal("knowledge", "Expand knowledge base through file analysis",
                        priority=0.7, source="init",
                        target_metric="memory_size", target_value=50)
            gm.add_goal("improvement", "Reduce average error rate below 0.3",
                        priority=0.6, source="init",
                        target_metric="error", target_value=0.3)

        # ── WorldModel: seed with self-knowledge entities ──
        wm = self.world_model
        if not wm.entities:
            for name, desc, conf in [
                ("AEON self", "Adaptive Evolutionary Ontological Network", 0.8),
                ("Neural substrate", "384-dim sentence-transformer embeddings", 0.7),
                ("Memory system", "Ephemeral + Consolidated evolutionary memory", 0.7),
                ("Cognitive modules", "87+ specialized cognitive processing modules", 0.6),
            ]:
                eid = str(_uuid.uuid4())[:8]
                from core.world_model import WorldEntity
                entity = WorldEntity(name=name, entity_type="self",
                                     description=desc, source="init",
                                     reliability=conf)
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
            rf.insights.append(
                "System initialized: 384-dim embeddings, 87+ modules, "
                "evolutionary memory active"
            )

        # ── Motivation: already has default drives, just ensure non-zero ──
        mot = self.motivation
        if mot.drives.get("knowledge_acquisition", 0) < 0.1:
            mot.drives["knowledge_acquisition"] = 0.35

    def restore(self) -> bool:
        loaded = load_state(
            self.engine, self.memory, self.learning,
            self.meta, self.evaluator, self.budget,
            self.identity, self.state, self.scanner, self.file_parser,
            self.reasoning, self.simulation, self.autonomy,
            self.exploration, self.progression, self.communication,
            self.plugins,
            self.self_model, self.goal_manager, self.world_model,
            self.curiosity_engine, self.motivation, self.reflection,
            self.knowledge_validation, self.time_engine, self.experience_engine,
            self.stability_engine, self.maturity_engine, self.truth_engine,
            self.coherence_engine,
            self.language_acquisition, self.language_state,
            self.concept_space, self.internal_representation,
            self.multilingual_mapper, self.semantic_language_engine,
            self.language_evolution_state,
            ontology=self.ontology, knowledge_graph=self.knowledge_graph,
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
        )
        if loaded:
            log.info("State restored from disk")
        else:
            log.info("Fresh start — no prior state found")
        self.sync_language_evolution_state()
        self._run_acos_memory_tiering()
        return loaded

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
            les.vocabulary_size = len(getattr(self.engine, 'vocab', {}) or {})
            les.internal_symbols = len(getattr(self.internal_representation, 'symbols', {}) or {})
            les.meanings_evolved = len(getattr(self.semantic_language_engine, 'concepts', {}) or {})
            les.concept_count = len(getattr(self.concept_formation, 'concepts', {}) or {})
            les.semantic_graph = len(getattr(self.concept_space, 'concepts', {}) or {})
            mappings = self.language_acquisition.get_multilingual_mappings()
            les.multilingual_mappings = len(mappings) if mappings else 0
        except Exception:
            log.exception("Failed to sync language_evolution_state")

    def mark_dirty(self) -> None:
        self._dirty += 1

    def persist(self) -> None:
        global _save_lock
        now = time.time()

        if _save_lock:
            return

        if self._dirty == 0 and (now - self._last_force_save) < _FORCE_SAVE_INTERVAL:
            return

        if (now - self._last_save_time) < _SAVE_INTERVAL and self._dirty == 0:
            return

        _save_lock = True
        dirty = self._dirty
        _save_done.clear()

        def _run_save() -> None:
            global _save_lock
            saved = False
            try:
                save_state(
                    self.engine, self.memory, self.learning,
                    self.meta, self.evaluator, self.budget,
                    self.identity, self.state, self.scanner, self.file_parser,
                    self.reasoning, self.simulation, self.autonomy,
                    self.exploration, self.progression, self.communication,
                    self.plugins,
                    self.self_model, self.goal_manager, self.world_model,
                    self.curiosity_engine, self.motivation, self.reflection,
                    self.knowledge_validation, self.time_engine, self.experience_engine,
                    self.stability_engine, self.maturity_engine, self.truth_engine,
                    self.coherence_engine,
                    self.language_acquisition, self.language_state,
                    self.concept_space, self.internal_representation,
                    self.multilingual_mapper, self.semantic_language_engine,
                    self.language_evolution_state,
                    ontology=self.ontology, knowledge_graph=self.knowledge_graph,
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
                    lil_interface=self.lil_interface,
                    cognitive_cycle=self.cognitive_cycle,
                    knowledge_object_store=self.knowledge_object_store,
                    reasoning_memory=self.reasoning_memory,
                    episodic_memory=self.episodic_memory,
                    candidate_store=self.candidate_store,
                    mcrl=self.mcrl,
                    document_provenance=self.document_provenance,
                    abstract_reasoning_layer=self.abstract_reasoning_layer,
                    cognitive_problem_solver=self.cognitive_problem_solver,
                )
                saved = True
            except Exception:
                log.exception("Save failed")
            finally:
                _save_lock = False
                # Only count the save as done on success; on failure keep the
                # dirty counter so the next cycle retries (no silent data loss).
                if saved:
                    self._dirty = max(0, self._dirty - dirty)
                    self._last_save_time = time.time()
                    if now - self._last_force_save >= _FORCE_SAVE_INTERVAL:
                        self._last_force_save = now
                _save_done.set()

        threading.Thread(target=_run_save, daemon=True, name="aeon-persist").start()

    def flush(self, timeout: float = 30.0) -> bool:
        """Block until an in-flight background save completes (if any).

        Returns immediately when no save is in flight (avoids a 30s stall at
        shutdown right after a no-op persist)."""
        global _save_lock
        if not _save_lock:
            return True
        try:
            return _save_done.wait(timeout)
        except Exception:
            return False

    def mark_module_dirty(self, module_key: str) -> None:
        from core.persistence import mark_dirty
        mark_dirty(module_key)
        self._dirty += 1

    def reset(self) -> None:
        old_scanner_urls = list(getattr(self.scanner, 'custom_urls', []))
        old_scanner_history = list(getattr(self.scanner, 'scan_history', []))
        old_scanner_topics = list(getattr(self.scanner, 'topics', []))
        old_scanner_schedule = getattr(self.scanner, 'schedule', None)

        old_file_ids = list(getattr(self.file_parser, 'files', {}).keys())
        old_file_data = {fid: dict(fi.__dict__) for fid, fi in getattr(self.file_parser, 'files', {}).items()}
        old_upload_dir = getattr(self.file_parser, 'upload_dir', '')

        old_semantic_graph = self.semantic_graph
        old_language_cognition = self.language_cognition
        old_language_generator = self.language_generator

        old_lineage = self.lineage
        old_bootstrap = self.bootstrap
        old_capability = self.capability

        self.engine = CognitiveEngine(n_neurons=20)
        self.memory = EvolutionaryMemory()
        self.learning = LearningEngine(self.engine, self.memory)
        self.meta = MetaNetwork()
        self.evaluator = ErrorEvaluator()
        self.budget = BudgetManager()
        self.identity = IdentityModule()
        self.state = SystemState()
        self.state.neuron_count = len(self.engine.neurons)
        self.state.connection_count = sum(
            len(n.connections) for n in self.engine.neurons.values()
        )
        self.scanner = WebScanner(embed_fn=self.engine.embed_text)
        self.file_parser = FileParser()

        # Restore scanner data
        self.scanner.custom_urls = old_scanner_urls
        self.scanner.scan_history = old_scanner_history
        self.scanner.topics = old_scanner_topics
        if old_scanner_schedule:
            from core.web_scanner import ScanSchedule
            self.scanner.schedule = ScanSchedule(
                interval_seconds=old_scanner_schedule.interval_seconds,
                countries=list(getattr(old_scanner_schedule, 'countries', [])),
                queries=list(getattr(old_scanner_schedule, 'queries', [])),
                custom_urls=list(getattr(old_scanner_schedule, 'custom_urls', [])),
                active=False,
                last_scan=getattr(old_scanner_schedule, 'last_scan', 0.0),
                next_scan=getattr(old_scanner_schedule, 'next_scan', 0.0),
                total_scans=getattr(old_scanner_schedule, 'total_scans', 0),
            )

        # Restore file parser data
        if old_upload_dir:
            self.file_parser.upload_dir = old_upload_dir
            os.makedirs(old_upload_dir, exist_ok=True)
        self.file_parser._name_index.clear()
        for fid, fd in old_file_data.items():
            from core.file_parser import FileInfo
            info = FileInfo(
                file_id=fd.get('id', fid),
                filename=fd.get('filename', ''),
                original_name=fd.get('original_name', ''),
                ext=fd.get('ext', ''),
                size=fd.get('size', 0),
                content=fd.get('content', ''),
                chunks=list(fd.get('chunks', [])),
                timestamp=fd.get('timestamp', time.time()),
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

        from core.dcf.accf import ACCFConfig, ACCFEventBus, NarrativeGenerator, ThinkingEngine, TellingEngine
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

        from core.air import AIRRepresentationEngine
        from core.uncertainty_realizer import UncertaintyRealizer
        from core.communication_intent import CommunicationIntentPlanner
        from core.feedback_learner import FeedbackLearner
        from core.contradiction_object import ContradictionObjectEngine
        from core.lil_interface import LILInterface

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
            engine=self.engine, memory=self.memory, ontology=self.ontology,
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
        self._init_network_plasticity()
        self._init_service_layer()
        self._init_cognitive_regions()
        self.scanner.set_store_callback(lambda *a: None)
        log.info("System reset completed cleanly")

STATE = AEONState()


def get_state() -> AEONState:
    return STATE
