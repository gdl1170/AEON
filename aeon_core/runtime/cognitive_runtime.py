from __future__ import annotations
import time
import threading
from typing import Optional

from ..models.cognitive_object import CognitiveObject
from ..models.cognitive_state import CognitiveState
from ..models.memory import Memory, MemoryLevel
from ..models.knowledge_graph import KnowledgeGraph
from ..models.identity import Identity
from ..models.workspace import Workspace
from ..models.experience import Experience

from ..protocol.cognitive_protocol import CognitiveProtocol
from ..protocol.protocol_phases import PhaseResults

from ..neural.language_network import LanguageNetwork
from ..neural.concept_network import ConceptNetwork
from ..neural.attention_network import AttentionNetwork
from ..neural.associative_memory_network import AssociativeMemoryNetwork
from ..neural.prediction_network import PredictionNetwork
from ..neural.abstraction_network import AbstractionNetwork
from ..neural.base_network import NetworkOutput

from ..processes.reflection_cycle import ReflectionCycle
from ..processes.consolidation_cycle import ConsolidationCycle
from ..processes.learning_cycle import LearningCycle
from ..processes.identity_cycle import IdentityCycle
from ..processes.curiosity_cycle import CuriosityCycle
from ..processes.sleep_cycle import SleepCycle, SleepState, SleepPhase

from ..ethics.ethical_core import EthicalCore

from ..executive.executive_controller import ExecutiveController
from ..executive.executive_decision import ExecutiveDecision, DecisionPriority
from ..executive.executive_policy import PolicyType
from ..executive.cognitive_event import EventType

from ..knowledge.acquisition_engine import AcquisitionEngine
from ..knowledge.knowledge_models import KnowledgeSourceExperience, SourceMetadata, SourceType, ProcessingStatus
from ..knowledge.knowledge_awareness import KnowledgeAwareness
from ..knowledge.knowledge_query import KnowledgeQueryEngine
from ..knowledge.knowledge_gap import detect_knowledge_gaps
from ..belief.belief_state import BeliefState
from ..belief.belief_revision import BeliefRevision
from ..belief.hypothesis_manager import HypothesisManager
from ..understanding.understanding_state import UnderstandingState, UnderstandingLevel
from ..understanding.understanding_evaluator import UnderstandingEvaluator
from ..understanding.explanation_tracker import ExplanationTracker
from ..simulation.world_model import WorldModel
from ..simulation.internal_simulator import InternalSimulator
from ..simulation.causal_model import CausalModel
from ..simulation.scenario import ChangedVariable, RealityStatus
from ..simulation.simulation_evaluator import SimulationEvaluator

from ..evolution.evolution_memory import EvolutionMemory
from ..evolution.evolution_analyzer import EvolutionAnalyzer
from ..evolution.evolution_event import EvolutionEvent
from ..counterfactual.counterfactual_engine import CounterfactualEngine
from ..action.action_engine import ActionEngine
from ..action.calibration_engine import CalibrationEngine
from ..action.action_object import Action, ActionStatus

from ..reality.reality_interface import RealityInterface
from ..reality.reality_observation import RealityObservation
from ..drives.drive_system import DriveSystem
from ..drives.drive_state import DriveState
from ..global_workspace.global_workspace import GlobalWorkspace
from ..global_workspace.workspace_state import GlobalWorkspaceState
from ..self_model.self_model import SelfModel
from ..self_model.self_analysis import SelfAnalysis
from ..affective.affective_regulation import AffectiveRegulation
from ..affective.affective_state import AffectiveState
from ..social.social_model import SocialModel
from ..social.agent_model import AgentModel
from ..conceptual.conceptual_space import ConceptualSpace
from ..conceptual.representation import Representation
from ..autobiographical.autobiographical_memory import AutobiographicalMemory
from ..autobiographical.autobiographical_event import AutobiographicalEvent
from ..evolution_controller.cognitive_evolution_controller import CognitiveEvolutionController
from ..evolution_controller.information_gain_curiosity import InformationGainCuriosity
from ..evolution_controller.evolution_proposal import EvolutionProposal

from ..multi_memory.multi_memory import MultiMemory, MemoryType, MemoryEntry
from ..errors.error_analyzer import ErrorAnalyzer
from ..errors.cognitive_error import CognitiveError, ErrorType
from ..fitness.cognitive_fitness import CognitiveFitness
from ..learning.learning_engine import ContinuousLearningEngine
from ..learning.learning_event import LearningEvent
from ..virtual_world.environment import VirtualWorld, EnvironmentObject
from ..motivation.motivation_engine import MotivationEngine
from ..motivation.motivation_state import MotivationState
from ..identity_evolution.identity_evolution_engine import IdentityEvolutionEngine
from ..identity_evolution.identity_history import IdentityHistory
from ..benchmark.cognitive_evaluation_engine import CognitiveEvaluationEngine
from ..benchmark.benchmark_result import BenchmarkResult, EvaluationDimension

from ..observatory.observatory_bus import CognitiveEventBus
from ..observatory.observable_state import ObservableState
from ..observatory.observatory_metrics import CognitiveGrowthIndex
from ..observatory.observatory_event import EventSeverity

from .scheduler import Scheduler


class CognitiveRuntime:

    def __init__(self):
        self.objects: dict[str, CognitiveObject] = {}
        self.state = CognitiveState()
        self.memory = Memory()
        self.graph = KnowledgeGraph()
        self.identity = Identity()
        self.workspace = Workspace()

        self.protocol = CognitiveProtocol(
            objects=self.objects,
            state=self.state,
            memory=self.memory,
            graph=self.graph,
            identity=self.identity,
            workspace=self.workspace,
        )

        self.ethical = EthicalCore()
        self.protocol.set_ethical_core(self.ethical)

        self.language_net = LanguageNetwork()
        self.protocol.vector_dims = self.language_net.n_dims
        self.concept_net = ConceptNetwork()
        self.attention_net = AttentionNetwork()
        self.associative_net = AssociativeMemoryNetwork()
        self.prediction_net = PredictionNetwork()
        self.abstraction_net = AbstractionNetwork()

        # Collaboration bookkeeping: the ``NetworkOutput`` produced by each of
        # the specialised networks on the last processed experience.  All six
        # networks now forward on every experience (see ``process_experience``),
        # so this is the trace of their joint contribution.
        self.last_network_outputs: dict[str, NetworkOutput] = {}

        self.reflection = ReflectionCycle()
        self.consolidation = ConsolidationCycle()
        self.learning_cycle = LearningCycle()
        self.identity_cycle = IdentityCycle()
        self.curiosity_cycle = CuriosityCycle()
        self.sleep_cycle = SleepCycle()
        self.sleep_state = SleepState()

        self.executive = ExecutiveController(self.workspace, self.state)

        self.acquisition = AcquisitionEngine(
            objects=self.objects,
            graph=self.graph,
            memory=self.memory,
            state=self.state,
            protocol=self.protocol,
            ethical=self.ethical,
        )

        self.belief_state = BeliefState()
        self.belief_revision = BeliefRevision(self.belief_state)
        self.hypothesis_manager = HypothesisManager(self.belief_state)
        self.understanding_state = UnderstandingState()
        self.understanding_evaluator = UnderstandingEvaluator(self.understanding_state)
        self.explanation_tracker = ExplanationTracker()

        self.causal_model = CausalModel()
        self.world_model = WorldModel(self.causal_model)
        self.simulator = InternalSimulator(self.world_model, self.causal_model)
        self.sim_evaluator = SimulationEvaluator()

        self.evo_memory = EvolutionMemory()
        self.evo_analyzer = EvolutionAnalyzer(self.evo_memory)
        self.counterfactual = CounterfactualEngine(self.causal_model)
        self.calibration = CalibrationEngine()
        self.action_engine = ActionEngine(self.causal_model, self.calibration)

        self.reality = RealityInterface()
        self.drives = DriveSystem()
        self.global_workspace = GlobalWorkspace()
        self.self_model = SelfModel()
        self.self_analysis = SelfAnalysis(self.self_model)
        self.affective = AffectiveRegulation()
        self.social = SocialModel()
        self.conceptual = ConceptualSpace()
        self.autobiographical = AutobiographicalMemory()
        self.evolution_controller = CognitiveEvolutionController()
        self.info_curiosity = InformationGainCuriosity()

        self.multi_memory = MultiMemory()
        self.error_analyzer = ErrorAnalyzer()
        self.fitness = CognitiveFitness()
        self.learning_engine = ContinuousLearningEngine()
        self.virtual_world = VirtualWorld()
        self.motivation = MotivationEngine()
        self.identity_evolution = IdentityEvolutionEngine()
        self.benchmark = CognitiveEvaluationEngine()

        self.observatory_bus = CognitiveEventBus()
        self.observable_state = ObservableState()
        self.growth_index = CognitiveGrowthIndex()

        self.awareness = KnowledgeAwareness(
            objects=self.objects,
            graph=self.graph,
            state=self.state,
            memory=self.memory,
            identity=self.identity,
            consolidation=self.acquisition.consolidation,
            belief_state=self.belief_state,
            understanding_state=self.understanding_state,
        )
        self.query_engine = KnowledgeQueryEngine(self.awareness)

        self.scheduler = Scheduler()
        self._running = False
        self._lock = threading.RLock()
        self._tick_count = 0

    def process_experience(self, experience: Experience) -> PhaseResults:
        with self._lock:
            self.state.update(total_experiences=self.state.total_experiences + 1)

            network_outputs: dict[str, NetworkOutput] = {}

            lang_out = self.language_net.forward(self.workspace, self.objects, self.graph, self.memory, experience)
            network_outputs[self.language_net.name] = lang_out
            if lang_out.metadata.get("embedding"):
                experience.embedding = lang_out.metadata["embedding"]
                intent_val = lang_out.metadata.get("intent", "informational")

            for oid, score in lang_out.activations.items():
                self.workspace.load(oid, score)

            if experience.embedding:
                concept_out = self.concept_net.forward(self.workspace, self.objects, self.graph, self.memory)
                network_outputs[self.concept_net.name] = concept_out
                for oid, score in concept_out.activations.items():
                    self.workspace.load(oid, score)

            # The remaining four specialised networks read the shared workspace
            # and feed their activations back into it (attention → associative
            # memory → prediction → abstraction).  Previously they were
            # instantiated but never invoked, so the assembly never ran as a
            # whole; now every network collaborates on the same experience.
            for net in (self.attention_net, self.associative_net,
                        self.prediction_net, self.abstraction_net):
                net_out = net.forward(self.workspace, self.objects, self.graph, self.memory)
                network_outputs[net.name] = net_out
                for oid, score in net_out.activations.items():
                    self.workspace.load(oid, score)

            self.last_network_outputs = network_outputs

            results = self.protocol.process(experience)

            self.executive.event_log.record(
                EventType.EXPERIENCE_PROCESSED,
                source="runtime",
                data={"experience_id": experience.experience_id, "confidence": results.phase7.confidence if results.phase7 else 0.0},
            )

            if results.phase10:
                self.state.update(
                    evo_growth_rate=results.phase10.growth_rate,
                    evo_learning_efficiency=results.phase10.learning_efficiency,
                )

            if results.phase12:
                self.state.update(
                    action_total=results.phase12.action_count,
                    action_completed=results.phase12.completed_count,
                    action_failed=results.phase12.failed_count,
                    action_avg_prediction_error=results.phase12.avg_prediction_error,
                    calibration_error=results.phase12.calibration_error,
                    calibration_bias=results.phase12.calibration_bias,
                )

            if results.phase11:
                self.state.update(counterfactual_total=results.phase11.counterfactual_count)

            if results.phase13:
                self.state.update(
                    reality_observations=results.phase13.observations_count,
                    reality_model_accuracy=results.phase13.model_accuracy,
                    reality_avg_error=results.phase13.avg_prediction_error,
                )

            if results.phase14:
                self.state.update(
                    drive_curiosity=results.phase14.curiosity,
                    drive_uncertainty=results.phase14.uncertainty,
                    drive_novelty=results.phase14.novelty,
                    drive_utility=results.phase14.utility,
                    drive_risk=results.phase14.risk,
                    drive_stability=results.phase14.stability,
                )

            if results.phase15:
                self.state.update(
                    gw_current_focus=results.phase15.current_focus,
                    gw_active_concepts=results.phase15.active_concepts,
                    gw_attention_state=results.phase15.attention_state,
                )

            if results.phase16:
                self.state.update(
                    sm_capabilities=results.phase16.capabilities_count,
                    sm_limitations=results.phase16.limitations_count,
                    sm_failure_patterns=results.phase16.failure_patterns_count,
                )

            if results.phase17:
                self.state.update(
                    ar_uncertainty_level=results.phase17.uncertainty_level,
                    ar_cognitive_load=results.phase17.cognitive_load,
                    ar_risk_state=results.phase17.risk_state,
                    ar_caution_mode=results.phase17.caution_mode,
                    ar_exploration_mode=results.phase17.exploration_mode,
                )

            if results.phase18:
                self.state.update(
                    sc_agents_known=results.phase18.agents_known,
                    sc_total_interactions=results.phase18.interactions_total,
                )

            if results.phase19:
                self.state.update(
                    cl_representations=results.phase19.total_representations,
                    cl_patterns=results.phase19.patterns_count,
                    cl_causal_links=results.phase19.causal_links_count,
                )

            if results.phase20:
                self.state.update(
                    am_events=results.phase20.total_events,
                    am_high_impact_events=results.phase20.high_impact_events,
                )

            if results.phase21:
                self.state.update(
                    multi_memory_total=results.phase21.memory_total,
                    multi_semantic=results.phase21.memory_semantic,
                    multi_episodic=results.phase21.memory_episodic,
                    multi_procedural=results.phase21.memory_procedural,
                    multi_causal_count=results.phase21.memory_causal,
                    multi_self_count=results.phase21.memory_self,
                )

            if results.phase22:
                self.state.update(
                    errors_total=results.phase22.errors_total,
                    errors_unresolved=results.phase22.errors_unresolved,
                    errors_high_impact=results.phase22.errors_high_impact,
                )

            if results.phase23:
                self.state.update(
                    fitness_overall=results.phase23.fitness_overall,
                    fitness_knowledge=results.phase23.fitness_knowledge,
                    fitness_prediction=results.phase23.fitness_prediction,
                    fitness_adaptation=results.phase23.fitness_adaptation,
                )

            if results.phase24:
                self.state.update(
                    learning_rate=results.phase24.learning_rate,
                    learning_improvement_trend=results.phase24.improvement_trend,
                    learning_model_updates=results.phase24.model_updates,
                    learning_strategy_updates=results.phase24.strategy_updates,
                )

            if results.phase25:
                self.state.update(
                    virtual_actions=results.phase25.virtual_actions,
                    virtual_objects=results.phase25.virtual_objects,
                )

            if results.phase26:
                self.state.update(
                    motivation_goals=results.phase26.motivation_goals,
                    motivation_top_score=results.phase26.motivation_top_score,
                )

            if results.phase27:
                self.state.update(
                    identity_evolution_events=results.phase27.identity_events,
                    identity_high_impact_changes=results.phase27.identity_high_impact,
                )

            if results.phase28:
                self.state.update(
                    benchmark_evaluations=results.phase28.benchmark_evaluations,
                    benchmark_overall=results.phase28.benchmark_overall,
                )

            if results.phase7 and results.phase7.confidence < 0.5:
                error = 1.0 - results.phase7.confidence
                doubt = results.phase7.confidence * 0.3
                learn_result = self.learning_cycle.run(
                    experience.embedding or [],
                    error,
                    doubt,
                    self.objects,
                    self.graph,
                    self.memory,
                    self.workspace,
                )
                for oid in learn_result.new_objects:
                    obj = self.objects.get(oid)
                    if obj:
                        self.workspace.load(oid, 0.8)

        self.observatory_bus.emit(
            event_type="EXPERIENCE_PROCESSED",
            source_module="runtime",
            payload={
                "experience_id": experience.experience_id,
                "confidence": results.phase7.confidence if results.phase7 else 0.5,
                "cycle": self.state.cycle,
            },
            confidence=self.state.average_confidence,
            impact=(results.phase7.confidence if results.phase7 else 0.5) - 0.5,
        )

        return results

    def network_contributions(self) -> dict:
        """Per-network contribution on the last processed experience.

        Read-only view of the neural collaboration: how many workspace
        activations and proposals each specialised network contributed.
        """
        return {
            name: {
                "activations": len(out.activations),
                "proposals": len(out.proposals),
            }
            for name, out in self.last_network_outputs.items()
        }

    def tick(self):
        previous_state = self.state.to_dict()
        with self._lock:
            self._tick_count += 1
            self.scheduler.tick()

            executive_decision: ExecutiveDecision = self.executive.tick()

            self.state.update(
                executive_current_focus=self.executive.exec_state.current_focus,
                executive_running_process=self.executive.exec_state.running_process,
                executive_resource_budget=self.executive.exec_state.resource_budget,
                executive_policy_active=self.executive.exec_state.policy_active,
                executive_decisions_count=len(self.executive.exec_state.decisions_history),
                executive_queued_processes=self.executive.exec_state.queued_processes,
            )

            if executive_decision.selected_process == "idle" or executive_decision.selected_process == "wait":
                self.state.update(sleep_phase="IDLE")
                self.workspace.tick_decay()
                return

            process_name = executive_decision.selected_process
            self.state.update(sleep_phase=process_name.upper())

            self._run_process(process_name)

            self.executive.complete_process(process_name)
            self.workspace.tick_decay()

        self.awareness.update()
        profile = self.awareness.knowledge_state.profile
        source_stats = self.acquisition.source_stats()
        self.state.update(
                active_objects=len(self.workspace.active_ids),
                coherence=self._compute_coherence(),
                change_rate=self._compute_change_rate(),
                concepts_pending=len(self.acquisition.consolidation.sources),
                sources_total=source_stats.get("total_sources", 0),
                sources_consolidated=source_stats.get("by_level", {}).get("consolidated", 0),
                source_reliability_avg=source_stats.get("average_reliability", 0.0),
                awareness_total_objects=profile.total_objects,
                awareness_consolidated=profile.consolidated,
                awareness_validated=profile.validated,
                awareness_domains=len(profile.by_domain),
                awareness_avg_confidence=profile.average_confidence,
                awareness_self_stability=self.identity.stability(),
                beliefs_total=self.belief_state.stats()['total'],
                beliefs_hypotheses=self.belief_state.stats()['hypotheses'],
                beliefs_supported=self.belief_state.stats()['by_status'].get('supported', 0),
                beliefs_rejected=self.belief_state.stats()['by_status'].get('rejected', 0),
                understanding_avg_level=self.understanding_state.average_level(),
                understanding_explained_count=len(self.understanding_state.get_by_level(UnderstandingLevel.EXPLAINED)) if hasattr(UnderstandingLevel, 'EXPLAINED') else 0,
                understanding_gaps_count=len(self.understanding_evaluator.find_understanding_gaps(self.objects)),
                understanding_evaluated_count=self.understanding_state.stats()['total'],
                simulation_scenarios_total=len(self.simulator.scenarios),
                simulation_confidence=self.simulator.history.stats()['avg_confidence'],
                simulation_prediction_accuracy=self.simulator.history.accuracy(),
                simulation_causal_relations=self.causal_model.stats()['total_relations'],
                evo_total_events=len(self.evo_memory.events),
                evo_growth_rate=self.evo_analyzer.growth_rate(),
                evo_regression_rate=self.evo_analyzer.regression_rate(),
                evo_stability=self.evo_analyzer.stability_index(),
                evo_learning_efficiency=self.evo_analyzer.learning_efficiency(),
                action_total=len(self.action_engine.actions),
                action_completed=sum(1 for a in self.action_engine.actions.values() if a.status == ActionStatus.COMPLETED),
                action_failed=sum(1 for a in self.action_engine.actions.values() if a.status == ActionStatus.FAILED),
                action_blocked=sum(1 for a in self.action_engine.actions.values() if a.status == ActionStatus.BLOCKED),
                counterfactual_total=len(self.counterfactual.scenarios),
                reality_observations=len(self.reality.observations),
                reality_model_accuracy=self.reality.model_accuracy,
                reality_avg_error=sum(self.reality.prediction_errors[-50:]) / max(len(self.reality.prediction_errors[-50:]), 1) if self.reality.prediction_errors else 0.0,
                drive_curiosity=self.drives.state.curiosity,
                drive_uncertainty=self.drives.state.uncertainty,
                drive_novelty=self.drives.state.novelty,
                drive_utility=self.drives.state.utility,
                drive_risk=self.drives.state.risk,
                drive_stability=self.drives.state.stability,
                drive_goal_relevance=self.drives.state.goal_relevance,
                gw_current_focus=self.global_workspace.state.current_focus,
                gw_active_concepts=len(self.global_workspace.state.active_concepts),
                gw_attention_state=self.global_workspace.state.attention_state,
                sm_capabilities=len(self.self_model.capabilities),
                sm_limitations=len(self.self_model.limitations),
                sm_failure_patterns=len(self.self_model.failure_patterns),
                sm_learning_rate=self.self_model.learning_rate,
                ar_uncertainty_level=self.affective.state.uncertainty_level,
                ar_cognitive_load=self.affective.state.cognitive_load,
                ar_risk_state=self.affective.state.risk_state,
                ar_caution_mode=self.affective.state.caution_mode,
                ar_exploration_mode=self.affective.state.exploration_mode,
                sc_agents_known=len(self.social.agents),
                sc_total_interactions=sum(len(a.behavior_history) for a in self.social.agents.values()),
                cl_representations=len(self.conceptual.representations),
                cl_patterns=len(self.conceptual.patterns),
                cl_causal_links=len(self.conceptual.causal_links),
                am_events=len(self.autobiographical.events),
                am_high_impact_events=len(self.autobiographical.high_impact()),
                multi_memory_total=self.multi_memory.stats()['total_entries'],
                multi_semantic=self.multi_memory.stats()['by_type'].get('semantic', 0),
                multi_episodic=self.multi_memory.stats()['by_type'].get('episodic', 0),
                multi_procedural=self.multi_memory.stats()['by_type'].get('procedural', 0),
                multi_causal_count=self.multi_memory.stats()['by_type'].get('causal', 0),
                multi_self_count=self.multi_memory.stats()['by_type'].get('self', 0),
                errors_total=len(self.error_analyzer.errors),
                errors_unresolved=len(self.error_analyzer.unresolved()),
                errors_high_impact=len(self.error_analyzer.high_impact()),
                fitness_overall=self.fitness.overall(),
                fitness_knowledge=self.fitness.knowledge_quality,
                fitness_belief=self.fitness.belief_accuracy,
                fitness_understanding=self.fitness.understanding_depth,
                fitness_prediction=self.fitness.prediction_accuracy,
                fitness_adaptation=self.fitness.adaptation_rate,
                fitness_identity=self.fitness.identity_stability,
                fitness_learning=self.fitness.learning_efficiency,
                learning_events=len(self.learning_engine.events),
                learning_rate=self.learning_engine.measure_learning_rate(),
                learning_model_updates=sum(1 for e in self.learning_engine.events if e.model_updated),
                learning_strategy_updates=sum(1 for e in self.learning_engine.events if e.strategy_updated),
                learning_improvement_trend=self.learning_engine.improvement_trend(),
                virtual_actions=len(self.virtual_world.history),
                virtual_objects=len(self.virtual_world.state.objects),
                motivation_goals=len(self.motivation.goals),
                motivation_top_score=self.motivation.select_best_goal().get('motivation_score', 0.0) if self.motivation.select_best_goal() else 0.0,
                identity_evolution_events=len(self.identity_evolution.history),
                identity_high_impact_changes=len(self.identity_evolution.high_impact()),
                benchmark_evaluations=len(self.benchmark.results),
                benchmark_overall=self.benchmark.latest().overall if self.benchmark.latest() else 0.0,
            )

        self.drives.evaluate_drive(
            knowledge_uncertainty=1.0 - self.state.average_confidence,
            novelty_score=self.state.drive_novelty,
            goal_value=0.5 + self.state.curiosity_score * 0.3,
            risk_level=self.state.drive_risk,
            stability=self.state.drive_stability,
        )
        self.affective.evaluate(
            uncertainty=self.state.drive_uncertainty,
            risk=self.state.drive_risk,
            cognitive_load=self.state.complexity,
        )
        self.global_workspace.state.uncertainty = self.state.drive_uncertainty
        self.global_workspace.state.attention_state = self.affective.select_mode(self.state.average_confidence)

        self.fitness.evaluate(self.state.to_dict())

        benchmark_result = self.benchmark.evaluate(self.state.to_dict())
        self.state.update(benchmark_overall=benchmark_result.overall, benchmark_evaluations=len(self.benchmark.results))

        self.observable_state = ObservableState.from_cognitive_state(self.state.to_dict())
        self.growth_index.record(self.fitness.overall(), self.state.to_dict())
        self.observatory_bus.emit(
            event_type="TICK_COMPLETED",
            source_module="runtime",
            payload={"tick": self._tick_count, "fitness": self.fitness.overall()},
            confidence=self.state.average_confidence,
            impact=benchmark_result.overall - 0.5,
        )

        action_stats = self.action_engine.stats()
        self.state.update(
            action_avg_prediction_error=action_stats.get("avg_prediction_error", 0.0),
        )
        if action_stats.get("calibration"):
            cal = action_stats["calibration"].get("calibration", {})
            self.state.update(
                calibration_error=cal.get("calibration_error", self.state.calibration_error),
                calibration_bias=cal.get("bias", self.state.calibration_bias),
            )

        cal_data = self.calibration.update_confidence_model()
        self.state.update(
            calibration_error=cal_data.get("calibration_error", self.state.calibration_error),
            calibration_bias=cal_data.get("bias", self.state.calibration_bias),
        )

        new_state = self.state.to_dict()
        if previous_state != new_state:
            impact = self.state.average_confidence - previous_state.get("average_confidence", 0.5)
            self.evo_memory.record_transition(
                previous_state=previous_state,
                new_state=new_state,
                trigger="tick",
                cause=f"tick_{self._tick_count}",
                impact=impact,
                cycle=self.state.cycle,
            )

    def _run_process(self, process_name: str):
        if process_name == "reflection":
            report = self.reflection.run(self.objects, self.state, self.graph, self.workspace)
            if report.has_issues():
                for conflict in report.conflicts[:3]:
                    self.state.update(stress=min(1.0, self.state.stress + 0.05))
            reflection_output = report
            curiosity_output = type('obj', (object,), {'questions': [], 'curiosity_score': self.state.curiosity_score})()
            self.executive.update_plan(reflection_output, curiosity_output)

        elif process_name == "consolidation":
            plan = self.consolidation.run(self.objects, self.memory)
            for oid in plan.forget_candidates:
                self.graph.remove_object(oid)
                self.objects.pop(oid, None)
            for oid, from_lev, to_lev in plan.promote_candidates:
                self.memory.promote(oid, from_lev, to_lev)
            merged = self.graph.merge_similar(threshold=0.85)
            if merged > 0:
                self.state.update(
                    object_count=len(self.objects),
                    relation_count=sum(len(o.relations) for o in self.objects.values()),
                )

        elif process_name == "learning":
            if self.state.curiosity_score > 0.3:
                memory_items = self.memory.search(min_confidence=0.3, top_k=5)
                memories = [
                    self.graph.get_object(m.object_id)
                    for m in memory_items
                    if self.graph.get_object(m.object_id)
                ]
                for mem_obj in memories[:3]:
                    self.workspace.load(mem_obj.object_id, 0.5)
                query = [0.0] * 64
                self.learning_cycle.run(
                    query, 0.4, 0.5,
                    self.objects, self.graph, self.memory, self.workspace,
                )

        elif process_name == "curiosity":
            curiosity_out = self.curiosity_cycle.run(self.objects, self.state, self.graph)
            self.state.update(curiosity_score=curiosity_out.curiosity_score)
            for question in curiosity_out.questions[:2]:
                exp = Experience.from_text(question)
                self.process_experience(exp)

        elif process_name == "identity":
            identity_update = self.identity_cycle.run(self.state, self.identity)
            self.executive.event_log.record(
                EventType.SELF_KNOWLEDGE_UPDATED,
                source="identity_cycle",
                data={"stability": identity_update.stability, "dominant_trait": identity_update.dominant_trait,
                      "total_objects": self.state.awareness_total_objects},
            )

        elif process_name == "self_evaluation":
            gaps = detect_knowledge_gaps(self.objects, self.graph, self.state)
            self.state.update(knowledge_gaps_count=len(gaps))
            if gaps:
                self.executive.event_log.record(
                    EventType.KNOWLEDGE_GAP_DETECTED,
                    source="awareness",
                    data={"gaps": len(gaps), "top_gap": gaps[0].description},
                )
            self.executive.event_log.record(
                EventType.KNOWLEDGE_STATE_UPDATED,
                source="awareness",
                data={"total": self.state.awareness_total_objects,
                      "consolidated": self.state.awareness_consolidated,
                      "domains": self.state.awareness_domains},
            )

        elif process_name == "acquisition":
            pending_sources = [
                s for s in self.acquisition.consolidation.sources.values()
                if s.knowledge_level.value in ("referenced", "partially_processed")
            ]
            if pending_sources:
                for src_rec in pending_sources[:1]:
                    source = self.acquisition.consolidation.get_source(src_rec.source_id)
                    if source:
                        pass
                self.executive.event_log.record(
                    EventType.SOURCE_REGISTERED,
                    source="acquisition_engine",
                    data={"pending": len(pending_sources)},
                )

        elif process_name == "validation":
            validated_count = 0
            self.state.update(
                concepts_pending=max(0, self.state.concepts_pending - 1),
                validation_queue=max(0, self.state.validation_queue - 1),
                concepts_created=self.state.concepts_created + validated_count,
            )

        elif process_name == "ontology_update":
            self.executive.event_log.record(
                EventType.ONTOLOGY_EXTENDED,
                source="runtime",
                data={"total_objects": len(self.objects), "total_relations": sum(len(o.relations) for o in self.objects.values())},
            )

        elif process_name == "planning":
            report = self.reflection.run(self.objects, self.state, self.graph, self.workspace)
            curiosity_out = self.curiosity_cycle.run(self.objects, self.state, self.graph)
            self.executive.update_plan(report, curiosity_out)

        elif process_name == "belief_update":
            active_hypotheses = self.hypothesis_manager.get_active_hypotheses()
            for bh in active_hypotheses[:3]:
                evidence = {
                    "type": "neutral",
                    "strength": 0.1,
                    "source_reliability": self.state.average_confidence,
                    "source_id": "runtime_cycle",
                }
                self.hypothesis_manager.test_hypothesis(bh, evidence)
            self.executive.event_log.record(
                EventType.BELIEF_UPDATED,
                source="runtime",
                data={"active_hypotheses": len(active_hypotheses),
                      "total_beliefs": self.belief_state.stats()['total']},
            )

        elif process_name == "understanding_evaluation":
            for obj in list(self.objects.values())[:5]:
                self.understanding_evaluator.evaluate_understanding(
                    obj, self.graph, self.objects,
                )
            gaps = self.understanding_evaluator.find_understanding_gaps(self.objects)
            if gaps:
                self.executive.event_log.record(
                    EventType.UNDERSTANDING_GAP_DETECTED,
                    source="understanding_evaluator",
                    data={"gaps": len(gaps), "top": gaps[0].get("label", "")},
                )
            self.executive.event_log.record(
                EventType.UNDERSTANDING_EVALUATED,
                source="runtime",
                data={"evaluated": len(self.objects), "gaps": len(gaps)},
            )

        elif process_name == "simulation":
            self.world_model.sync_from_graph(self.graph, self.objects)
            obj_list = list(self.objects.values())
            if obj_list:
                target = obj_list[0]
                result = self.simulator.simulate(
                    f"simulation of {target.label}",
                    self.objects,
                    self.graph,
                    self.state,
                    changed_variables=[
                        ChangedVariable(entity_id=target.object_id, property_name="confidence",
                                        old_value=target.confidence, new_value=target.confidence + 0.1),
                    ],
                    actions=[f"increase confidence of {target.label}"],
                    assumptions=["linear change"],
                )
                self.executive.event_log.record(
                    EventType.SIMULATION_CREATED,
                    source="runtime",
                    data={"scenario_id": result.scenario.scenario_id if result.scenario else "",
                          "confidence": result.overall_confidence},
                )
                self.executive.event_log.record(
                    EventType.SIMULATION_COMPLETED,
                    source="runtime",
                    data={"changes": len(result.predicted_changes),
                          "coherence": result.coherence_score},
                )

        elif process_name == "evolution_analysis":
            evo_stats = self.evo_analyzer.evolution_trajectory()
            learning = self.evo_analyzer.what_have_i_learned(3)
            errors = self.evo_analyzer.what_errors_changed_my_model(3)
            self.executive.event_log.record(
                EventType.EVOLUTION_TRANSITION_RECORDED,
                source="evolution_analyzer",
                data=evo_stats,
            )

        elif process_name == "counterfactual_analysis":
            obj_list = list(self.objects.values())
            if obj_list:
                self.world_model.sync_from_graph(self.graph, self.objects)
                target = obj_list[0]
                cf = self.counterfactual.generate_counterfactual(
                    base_world=self.objects,
                    graph=self.graph,
                    changed_variable=f"{target.label}.confidence",
                )
                self.executive.event_log.record(
                    EventType.COUNTERFACTUAL_GENERATED,
                    source="counterfactual_engine",
                    data={"scenario_id": cf.scenario_id, "predicted_outcome": cf.predicted_outcome},
                )

        elif process_name == "action_execution":
            if self.state.curiosity_score > 0.4:
                action = self.action_engine.plan_action(
                    goal=f"explore uncertainty at cycle {self.state.cycle}",
                    expected_result="new knowledge",
                    risk=1.0 - self.state.average_confidence,
                )
                precheck = self.action_engine.precheck(action, self.objects, self.state)
                self.executive.event_log.record(
                    EventType.ACTION_PLANNED,
                    source="action_engine",
                    data={"action_id": action.action_id, "goal": action.goal, "can_execute": precheck["can_execute"]},
                )
                if precheck["can_execute"]:
                    self.action_engine.execute(action)
                    self.executive.event_log.record(
                        EventType.ACTION_EXECUTED,
                        source="action_engine",
                        data={"action_id": action.action_id, "goal": action.goal},
                    )

        elif process_name == "calibration":
            cal_stats = self.calibration.stats()
            oc = self.calibration.detect_overconfidence()
            uc = self.calibration.detect_underconfidence()
            if oc["overconfident"]:
                self.executive.event_log.record(
                    EventType.OVERCONFIDENCE_DETECTED,
                    source="calibration_engine",
                    data=oc,
                )
            if uc["underconfident"]:
                self.executive.event_log.record(
                    EventType.UNDERCONFIDENCE_DETECTED,
                    source="calibration_engine",
                    data=uc,
                )
            self.executive.event_log.record(
                EventType.CALIBRATION_UPDATED,
                source="calibration_engine",
                data=cal_stats,
            )

        elif process_name == "reality_grounding":
            model_check = self.reality.validate_model()
            if not model_check["valid"]:
                self.causal_model.revise_on_error(model_check["avg_error"])
                self.state.update(reality_model_accuracy=model_check["confidence"])
                self.executive.event_log.record(
                    EventType.WORLD_MODEL_VALIDATED,
                    source="reality_interface",
                    data=model_check,
                )

        elif process_name == "global_workspace_update":
            rep_scores = {}
            for rid in list(self.conceptual.representations.keys())[:20]:
                rep = self.conceptual.representations.get(rid)
                if rep:
                    rep_scores[rid] = rep.confidence
            if rep_scores:
                winner = self.global_workspace.compete(rep_scores)
                self.global_workspace.broadcast(winner)
            self.executive.event_log.record(
                EventType.GW_FOCUS_SELECTED,
                source="global_workspace",
                data=self.global_workspace.stats(),
            )

        elif process_name == "self_model_update":
            self.self_analysis.update_from_experience(
                domain=self.state.gw_current_focus or "general",
                success=self.state.average_confidence > 0.5,
                error=1.0 - self.state.average_confidence,
            )
            self.executive.event_log.record(
                EventType.SM_UPDATED,
                source="self_analysis",
                data=self.self_analysis.summary(),
            )

        elif process_name == "social_cognition":
            for agent in self.social.agents.values():
                agent.reliability = self.social.estimate_reliability(agent.agent_id)
            self.executive.event_log.record(
                EventType.SC_INTERACTION_RECORDED,
                source="social_model",
                data=self.social.stats(),
            )

        elif process_name == "conceptual_encoding":
            for obj in list(self.objects.values())[:5]:
                existing = self.conceptual.find_by_label(obj.label)
                if not existing:
                    self.conceptual.create_representation(
                        label=obj.label,
                        rtype="object",
                        properties={"confidence": obj.confidence, "importance": obj.importance},
                    )
            self.executive.event_log.record(
                EventType.CL_REPRESENTATION_CREATED,
                source="conceptual_space",
                data={"total": len(self.conceptual.representations)},
            )

        elif process_name == "autobiographical_recording":
            if self.state.cycle % 10 == 0:
                self.autobiographical.record(
                    event_type="important",
                    description=f"Cognitive cycle completed at state cycle {self.state.cycle}",
                    context={"average_confidence": self.state.average_confidence},
                    impact=self.state.average_confidence - 0.5,
                    cycle=self.state.cycle,
                )

        elif process_name == "information_gain":
            candidates = [
                {"info_gain": 0.5, "goal_relevance": self.state.drive_goal_relevance,
                 "uncertainty": self.state.drive_uncertainty, "novelty": self.state.drive_novelty, "query": "explore"},
                {"info_gain": 0.3, "goal_relevance": 0.7,
                 "uncertainty": 0.4, "novelty": 0.2, "query": "verify"},
            ]
            best = self.info_curiosity.select_query(candidates)
            self.executive.event_log.record(
                EventType.INFO_CURIOSITY_COMPUTED,
                source="info_curiosity",
                data={"best_query": best.get("query", ""), "curiosity_score": best.get("curiosity", 0.0)},
            )

        elif process_name == "self_improvement":
            if self.evo_analyzer.regression_rate() > 0.3:
                proposal = self.evolution_controller.propose_change(
                    change="reduce_regression",
                    reason=f"Regression rate {self.evo_analyzer.regression_rate():.2f} exceeds threshold",
                    expected_benefit=0.3,
                    risk=0.2,
                )
                approved = self.evolution_controller.approve(proposal)
                if approved:
                    self.evolution_controller.implement(proposal)
                    self.executive.event_log.record(
                        EventType.EVO_PROPOSAL_APPROVED,
                        source="evolution_controller",
                        data=proposal.to_dict(),
                    )
                else:
                    self.executive.event_log.record(
                        EventType.EVO_PROPOSAL_REJECTED,
                        source="evolution_controller",
                        data=proposal.to_dict(),
                    )

        elif process_name == "multi_memory_consolidation":
            self.multi_memory.consolidate(threshold_importance=0.3)
            self.executive.event_log.record(
                EventType.MULTI_MEMORY_CONSOLIDATED,
                source="multi_memory",
                data=self.multi_memory.stats(),
            )

        elif process_name == "error_analysis":
            if self.error_analyzer.errors:
                freq = self.error_analyzer.most_frequent_type()
                if freq:
                    for err in self.error_analyzer.unresolved()[:3]:
                        self.error_analyzer.resolve(err.error_id, f"Addressing {freq.value}")
                    self.executive.event_log.record(
                        EventType.ERROR_RESOLVED,
                        source="error_analyzer",
                        data={"resolved": 3, "most_frequent": freq.value},
                    )

        elif process_name == "continuous_learning":
            recent_errors = self.error_analyzer.recent(5)
            avg_error = (
                sum(e.impact for e in recent_errors) / max(len(recent_errors), 1)
            ) if recent_errors else 0.0
            freq_type = self.error_analyzer.most_frequent_type()
            new_strategy = self.learning_engine.modify_strategy(
                freq_type.value if freq_type else "informational",
                "default"
            ) if freq_type else "default"
            self.executive.event_log.record(
                EventType.STRATEGY_UPDATED,
                source="learning_engine",
                data={"avg_error": avg_error, "new_strategy": new_strategy},
            )

        elif process_name == "virtual_environment_interaction":
            obj = self.virtual_world.add_object(f"test_obj_{self._tick_count}")
            result = self.virtual_world.act("observe", obj.object_id)
            self.executive.event_log.record(
                EventType.VIRTUAL_ACTION_EXECUTED,
                source="virtual_world",
                data={"action": "observe", "success": result["success"]},
            )

        elif process_name == "motivation_evaluation":
            self.motivation.add_goal(
                goal=f"improve_knowledge_cycle_{self._tick_count}",
                importance=0.7,
                expected_value=0.6,
                info_gain=self.state.drive_uncertainty,
                risk=1.0 - self.state.average_confidence,
                identity_consistency=self.state.identity_stability,
            )
            best = self.motivation.select_best_goal()
            if best:
                self.executive.event_log.record(
                    EventType.MOTIVATION_GOAL_RANKED,
                    source="motivation_engine",
                    data={"top_goal": best.get("goal", ""), "score": best.get("motivation_score", 0.0)},
                )

        elif process_name == "identity_evolution_tracking":
            if self.state.cycle % 10 == 0:
                prev_state = self.identity_evolution.recent(1)[0].new_state if self.identity_evolution.history else {}
                self.identity_evolution.record_change(
                    event_type="learning",
                    description=f"Identity evaluation at cycle {self.state.cycle}",
                    previous_state=prev_state,
                    new_state=self.state.to_dict(),
                    impact=self.state.average_confidence - 0.5,
                    cycle=self.state.cycle,
                )

        elif process_name == "benchmark_evaluation":
            result = self.benchmark.evaluate(self.state.to_dict())
            self.executive.event_log.record(
                EventType.BENCHMARK_EVALUATED,
                source="benchmark",
                data={"overall": result.overall, "scores": result.scores},
            )

    def simulate(self, hypothesis: str, entity_id: str = "", delta: float = 0.0) -> dict:
        self.world_model.sync_from_graph(self.graph, self.objects)
        variables = []
        if entity_id and entity_id in self.objects:
            obj = self.objects[entity_id]
            variables.append(ChangedVariable(
                entity_id=entity_id,
                property_name="confidence",
                old_value=obj.confidence,
                new_value=max(0.0, min(1.0, obj.confidence + delta)),
            ))
        result = self.simulator.simulate(
            hypothesis, self.objects, self.graph, self.state,
            changed_variables=variables,
            actions=[hypothesis],
            assumptions=["simulation"],
        )
        self.state.update(
            simulation_last_result=result.result_id[:8],
            simulation_scenarios_total=len(self.simulator.scenarios),
        )
        return {
            "scenario_id": result.scenario.scenario_id if result.scenario else "",
            "label": hypothesis,
            "confidence": result.overall_confidence,
            "coherence": result.coherence_score,
            "plausibility": result.plausibility_score,
            "conflicts": result.conflicts,
            "predicted_changes": len(result.predicted_changes),
            "summary": result.summary(),
        }

    def generate_counterfactual(self, hypothesis: str, entity_id: str = "") -> dict:
        self.world_model.sync_from_graph(self.graph, self.objects)
        cf = self.counterfactual.generate_counterfactual(
            base_world=self.objects,
            graph=self.graph,
            changed_variable=hypothesis,
        )
        self.state.update(counterfactual_total=len(self.counterfactual.scenarios))
        return {
            "scenario_id": cf.scenario_id,
            "changed_variable": cf.changed_variable,
            "alternative_chain": cf.alternative_causal_chain,
            "predicted_outcome": cf.predicted_outcome,
            "confidence": cf.confidence,
            "summary": cf.summary(),
        }

    def plan_action(self, goal: str, expected_result: str = "", risk: float = 0.5) -> dict:
        action = self.action_engine.plan_action(goal, expected_result, risk)
        precheck = self.action_engine.precheck(action, self.objects, self.state)
        return {
            "action_id": action.action_id,
            "goal": action.goal,
            "status": action.status,
            "precheck": precheck,
        }

    def observatory_state(self) -> dict:
        self.observable_state = ObservableState.from_cognitive_state(self.state.to_dict())
        return self.observable_state.to_dict()

    def observatory_timeline(self, limit: int = 100) -> list[dict]:
        return self.observatory_bus.timeline(limit)

    def observatory_growth(self) -> dict:
        return self.growth_index.stats()

    def observatory_knowledge_detail(self, object_id: str = "") -> dict:
        if object_id and object_id in self.objects:
            obj = self.objects[object_id]
            return {
                "name": obj.label,
                "knowledge_level": "validated" if obj.confidence > 0.6 else "hypothesis",
                "confidence": obj.confidence,
                "relations": [{"target": r.target_id, "type": r.relation_type} for r in obj.relations],
                "sources": [],
                "understanding_level": self.state.understanding_avg_level,
            }
        return {"objects": [o.to_dict() for o in list(self.objects.values())[:50]]}

    def observatory_belief_detail(self, belief_id: str = "") -> dict:
        stats = self.belief_state.stats()
        if belief_id:
            return {"claim": belief_id, "status": "unknown", "confidence": 0.0, "evidence": [], "revision_history": []}
        return {
            "total": stats.get("total", 0),
            "supported": stats.get("by_status", {}).get("supported", 0),
            "hypotheses": stats.get("hypotheses", 0),
        }

    def observatory_simulation_detail(self, scenario_id: str = "") -> dict:
        if scenario_id and scenario_id in self.simulator.scenarios:
            scenario = self.simulator.scenarios[scenario_id]
            return {
                "scenario": scenario.label,
                "causal_chain": [],
                "predictions": [],
                "confidence": scenario.confidence,
                "status": "SIMULATION",
            }
        return {"total": len(self.simulator.scenarios), "accuracy": self.state.simulation_prediction_accuracy}

    def observatory_understanding_detail(self, object_id: str = "") -> dict:
        return {
            "recognition": self.state.understanding_avg_level,
            "description": max(0, self.state.understanding_avg_level - 0.1),
            "structure": max(0, self.state.understanding_avg_level - 0.2),
            "explanation": max(0, self.state.understanding_avg_level - 0.3),
            "prediction": max(0, self.state.understanding_avg_level - 0.4),
            "transfer": max(0, self.state.understanding_avg_level - 0.5),
        }

    def process_input(self, text: str) -> dict:
        experience = Experience.from_text(text)
        results = self.process_experience(experience)

        response = self._build_response(results, experience)

        return {
            "response": response,
            "confidence": results.phase7.confidence if results.phase7 else 0.5,
            "state": self.state.to_dict(),
            "cycle": self.state.cycle,
        }

    def _build_response(self, results: PhaseResults, experience: Experience) -> str:
        if results.phase7:
            if results.phase7.confidence < 0.3:
                return f"Non ho informazioni sufficienti su '{experience.raw_input}'."
            if results.phase7.confidence > 0.7:
                return f"Riguardo '{experience.raw_input}', ho trovato informazioni pertinenti. Confidenza: {results.phase7.confidence:.0%}."
        return f"Elaborato: '{experience.raw_input}'. Ciclo {self.state.cycle}."

    def _compute_coherence(self) -> float:
        objs = list(self.objects.values())
        if len(objs) < 2:
            return 1.0
        sims = []
        for i in range(min(len(objs), 20)):
            for j in range(i + 1, min(len(objs), 20)):
                sims.append(objs[i].similarity(objs[j]))
        mean_sim = sum(sims) / len(sims) if sims else 0.5
        return 1.0 - abs(mean_sim - 0.5) * 2

    def _compute_change_rate(self) -> float:
        history = self.identity.history
        if len(history) < 10:
            return 0.0
        recent = history[-10:]
        confidences = [h.get("state", {}).get("average_confidence", 0.5) for h in recent]
        if len(confidences) < 2:
            return 0.0
        changes = [abs(confidences[i] - confidences[i - 1]) for i in range(1, len(confidences))]
        return sum(changes) / len(changes)

    def start_background(self, tick_interval: float = 5.0):
        self._running = True

        def _loop():
            while self._running:
                self.tick()
                time.sleep(tick_interval)

        thread = threading.Thread(target=_loop, daemon=True)
        thread.start()

    def stop_background(self):
        self._running = False

    def set_executive_policy(self, policy_type: PolicyType):
        self.executive.set_policy(policy_type)

    def snapshot(self) -> dict:
        return {
            "state": self.state.to_dict(),
            "identity": self.identity.to_dict(),
            "memory": self.memory.to_dict(),
            "graph": self.graph.to_dict(),
            "workspace": self.workspace.to_dict(),
            "executive": self.executive.stats(),
            "acquisition": self.acquisition.source_stats(),
            "sleep_phase": self.sleep_state.current_phase.value,
            "tick_count": self._tick_count,
            "evolution": self.evo_analyzer.evolution_trajectory(),
            "counterfactual": {"total_scenarios": len(self.counterfactual.scenarios)},
            "action": self.action_engine.stats(),
            "reality": self.reality.stats(),
            "drives": self.drives.stats(),
            "global_workspace": self.global_workspace.stats(),
            "self_model": self.self_analysis.summary(),
            "affective": self.affective.stats(),
            "social": self.social.stats(),
            "conceptual": self.conceptual.stats(),
            "autobiographical": self.autobiographical.stats(),
            "info_curiosity": self.info_curiosity.stats(),
            "evolution_controller": self.evolution_controller.stats(),
            "multi_memory": self.multi_memory.stats(),
            "errors": self.error_analyzer.stats(),
            "fitness": self.fitness.to_dict(),
            "learning": self.learning_engine.stats(),
            "virtual_world": self.virtual_world.stats(),
            "motivation": self.motivation.stats(),
            "identity_evolution": self.identity_evolution.stats(),
            "benchmark": self.benchmark.stats(),
            "observatory": {
                "state": self.observable_state.to_dict(),
                "growth": self.growth_index.stats(),
                "events": self.observatory_bus.stats(),
            },
        }
        result = self.query_engine.query(question)
        self.state.update(awareness_last_query=question[:80])
        return {
            "type": result["type"],
            "response": result["response"],
        }

    def stats(self) -> dict:
        mem_stats = self.memory.stats()
        graph_stats = self.graph.stats()
        exec_stats = self.executive.stats()
        source_stats = self.acquisition.source_stats()
        return {
            "cycle": self.state.cycle,
            "objects": len(self.objects),
            "memory": mem_stats,
            "graph": graph_stats,
            "executive": {
                "running_process": self.executive.exec_state.running_process,
                "policy": self.executive.policy.name,
                "budget_usage": self.executive.resource_manager.budget.usage(),
                "decisions": exec_stats.get("executive_state", {}).get("decisions_count", 0),
            },
            "acquisition": {
                "sources": source_stats.get("total_sources", 0),
                "consolidated": source_stats.get("by_level", {}).get("consolidated", 0),
                "avg_reliability": source_stats.get("average_reliability", 0.0),
            },
            "awareness": {
                "total_objects": self.state.awareness_total_objects,
                "consolidated": self.state.awareness_consolidated,
                "validated": self.state.awareness_validated,
                "domains": self.state.awareness_domains,
                "avg_confidence": self.state.awareness_avg_confidence,
                "self_stability": self.state.awareness_self_stability,
            },
            "beliefs": self.belief_state.stats(),
            "understanding": self.understanding_state.stats(),
            "simulation": self.simulator.stats(),
            "identity_stability": self.identity.stability(),
            "curiosity": self.state.curiosity_score,
            "autonomy": self.state.autonomy_level,
            "coherence": self.state.coherence,
            "evolution": self.evo_analyzer.evolution_trajectory(),
            "action": self.action_engine.stats(),
            "calibration": self.calibration.stats(),
            "counterfactual": {
                "total_scenarios": len(self.counterfactual.scenarios),
            },
            "reality": self.reality.stats(),
            "drives": self.drives.stats(),
            "global_workspace": self.global_workspace.stats(),
            "self_model": self.self_analysis.summary(),
            "affective": self.affective.stats(),
            "social": self.social.stats(),
            "conceptual": self.conceptual.stats(),
            "autobiographical": self.autobiographical.stats(),
            "info_curiosity": self.info_curiosity.stats(),
            "evolution_controller": self.evolution_controller.stats(),
            "multi_memory": self.multi_memory.stats(),
            "errors": self.error_analyzer.stats(),
            "fitness": self.fitness.to_dict(),
            "learning": self.learning_engine.stats(),
            "virtual_world": self.virtual_world.stats(),
            "motivation": self.motivation.stats(),
            "identity_evolution": self.identity_evolution.stats(),
            "benchmark": self.benchmark.stats(),
            "observatory": {
                "state": self.observable_state.to_dict(),
                "growth": self.growth_index.stats(),
                "events": self.observatory_bus.stats(),
            },
        }
