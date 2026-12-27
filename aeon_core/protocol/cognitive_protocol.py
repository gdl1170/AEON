from __future__ import annotations
import time
import hashlib
import numpy as np
from typing import Optional
from ..models.cognitive_object import CognitiveObject, ObjectType, RelationType, SourceInfo
from ..models.cognitive_state import CognitiveState
from ..models.memory import Memory, MemoryLevel
from ..models.knowledge_graph import KnowledgeGraph
from ..models.identity import Identity
from ..models.workspace import Workspace
from ..models.experience import Experience, IntentType
from .protocol_phases import (
    Phase1Output, Phase2Output, Phase3Output, Phase4Output,
    Phase5Output, Phase6Output, Phase7Output, Phase8Output,
    Phase9Output, Phase10Output, Phase11Output, Phase12Output,
    Phase13Output, Phase14Output, Phase15Output, Phase16Output,
    Phase17Output, Phase18Output, Phase19Output, Phase20Output,
    Phase21Output, Phase22Output, Phase23Output, Phase24Output,
    Phase25Output, Phase26Output, Phase27Output, Phase28Output,
    Phase29Output, Phase30Output, PhaseResults,
)


#: Dimension of concept vectors, shared with the neural networks.
VECTOR_DIMS = 64


class CognitiveProtocol:
    def __init__(
        self,
        objects: dict[str, CognitiveObject],
        state: CognitiveState,
        memory: Memory,
        graph: KnowledgeGraph,
        identity: Identity,
        workspace: Workspace,
    ):
        self.objects = objects
        self.state = state
        self.memory = memory
        self.graph = graph
        self.identity = identity
        self.workspace = workspace
        self.ethical_core = None
        # Concept vectors must live in the same space as the networks that read
        # them (LanguageNetwork / ConceptNetwork default to 64): a mixed-size
        # workspace cannot be averaged and stopped the runtime at the 2nd input.
        self.vector_dims = VECTOR_DIMS

    def set_ethical_core(self, ethical_core):
        self.ethical_core = ethical_core

    def process(self, experience: Experience) -> PhaseResults:
        results = PhaseResults()

        results.phase1 = self._phase1_language(experience)
        if not results.phase1:
            return results

        results.phase2 = self._phase2_concept_extraction(results.phase1, experience)
        if not results.phase2:
            return results

        ethical_check = self._phase3_ethics(results.phase2, experience)
        results.phase3 = ethical_check
        if ethical_check and ethical_check.action == "blocked":
            return results

        results.phase4 = self._phase4_memory_store(results.phase2, experience)
        if not results.phase4:
            return results

        results.phase5 = self._phase5_inference(results.phase4, experience)

        self._phase6_consolidation()
        weak_count = sum(1 for o in self.objects.values() if o.confidence < 0.1 and o.importance < 0.1)
        results.phase6 = Phase6Output(
            merged_count=0,
            decayed_count=weak_count,
        )

        results.phase7 = self._phase7_metacognitive(experience)

        results.phase8 = self._phase8_identity()

        results.phase9 = self._phase9_statistics()

        results.phase10 = self._phase10_evolution()
        results.phase11 = self._phase11_counterfactual()
        results.phase12 = self._phase12_action_calibration()

        results.phase13 = self._phase13_reality_grounding()
        results.phase14 = self._phase14_drive_evaluation()
        results.phase15 = self._phase15_global_workspace()
        results.phase16 = self._phase16_self_model()
        results.phase17 = self._phase17_affective_regulation()
        results.phase18 = self._phase18_social_cognition()
        results.phase19 = self._phase19_conceptual_layer()
        results.phase20 = self._phase20_autobiographical()

        results.phase21 = self._phase21_multi_memory()
        results.phase22 = self._phase22_error_taxonomy()
        results.phase23 = self._phase23_cognitive_fitness()
        results.phase24 = self._phase24_continuous_learning()
        results.phase25 = self._phase25_virtual_environment()
        results.phase26 = self._phase26_motivation()
        results.phase27 = self._phase27_identity_evolution()
        results.phase28 = self._phase28_benchmark()
        results.phase29 = self._phase29_adaptation()
        results.phase30 = self._phase30_loop_complete()

        return results

    def _phase1_language(self, experience: Experience) -> Optional[Phase1Output]:
        raw = experience.raw_input.strip()
        if not raw:
            return None
        tokens = raw.split()
        entities = []
        for token in tokens:
            entities.append({"token": token, "type": "word"})
        return Phase1Output(
            tokens=tokens,
            entities=entities,
            structure={"length": len(tokens), "has_question": "?" in raw},
            language="it" if any(c in "àèéìòù" for c in raw) else "en",
        )

    def _phase2_concept_extraction(self, phase1: Phase1Output, experience: Experience) -> Optional[Phase2Output]:
        raw_objects = []
        for token in phase1.tokens:
            clean = token.strip(".,!?;:()[]{}").lower()
            if not clean or len(clean) < 2:
                continue
            hash_bytes = hashlib.md5(clean.encode()).digest()
            vec = [((hash_bytes[i % 16] / 255.0) * 2 - 1) for i in range(self.vector_dims)]
            existing = self.graph.find_by_label(clean, exact=True)
            if not existing:
                obj = CognitiveObject(
                    label=clean,
                    object_type=ObjectType.CONCEPT,
                    vector=vec,
                    confidence=0.3 + experience.novelty * 0.3,
                    importance=0.3,
                    source=SourceInfo(
                        source_id=experience.experience_id,
                        source_type=experience.source,
                        reliability=0.5,
                    ),
                )
                raw_objects.append(obj.to_dict())
        return Phase2Output(raw_objects=raw_objects)

    def _phase3_ethics(self, phase2: Phase2Output, experience: Experience) -> Phase3Output:
        if self.ethical_core:
            return self.ethical_core.evaluate(phase2, experience)
        return Phase3Output(approved=True, warnings=[], action="approved")

    def _phase4_memory_store(self, phase2: Phase2Output, experience: Experience) -> Optional[Phase4Output]:
        stored_ids = []
        for obj_data in phase2.raw_objects:
            obj = CognitiveObject.from_dict(obj_data)
            self.graph.add_object(obj)
            self.objects[obj.object_id] = obj
            level = MemoryLevel.WORKING if experience.novelty > 0.5 else MemoryLevel.SEMANTIC
            self.memory.store(obj.object_id, level, obj.confidence, obj.importance)
            stored_ids.append(obj.object_id)
        return Phase4Output(stored=stored_ids, graph_updated=len(stored_ids) > 0)

    def _phase5_inference(self, phase4: Phase4Output, experience: Experience) -> Phase5Output:
        deductions = []
        candidates = []
        for oid in phase4.stored:
            obj = self.objects.get(oid)
            if not obj:
                continue
            for other in self.graph.objects.values():
                if other.object_id == oid:
                    continue
                sim = obj.similarity(other)
                if sim > 0.8:
                    deduction = CognitiveObject(
                        label=f"{obj.label}_is_a_{other.label}",
                        object_type=ObjectType.DEDUCTION,
                        properties={"premise": obj.object_id, "conclusion": other.object_id},
                        confidence=sim * 0.9,
                        importance=0.4,
                    )
                    deduction.add_relation(obj.object_id, RelationType.DERIVED_FROM)
                    deduction.add_relation(other.object_id, RelationType.IS_A)
                    self.objects[deduction.object_id] = deduction
                    self.graph.add_object(deduction)
                    candidates.append(deduction.object_id)
                    deductions.append({
                        "type": "is_a",
                        "from": obj.object_id,
                        "to": other.object_id,
                        "confidence": sim * 0.9,
                    })
                    break
        return Phase5Output(deductions=deductions, candidates=candidates)

    def _phase6_consolidation(self):
        to_remove = []
        for oid, obj in self.objects.items():
            age = time.time() - obj.created
            if obj.confidence < 0.1 and age > 3600:
                to_remove.append(oid)
        for oid in to_remove:
            self.graph.remove_object(oid)
            self.objects.pop(oid, None)

    def _phase7_metacognitive(self, experience: Experience) -> Phase7Output:
        confidences = [o.confidence for o in self.objects.values()]
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.5
        conflicts = []
        # A conflict is recorded only between two FACT objects, so only FACT
        # pairs are compared (insertion order kept: same conflicts, same order).
        # Comparing every pair first made each question slower as the runtime
        # graph grew (ADR 2026-12-05 §2.1).
        facts = [o for o in self.objects.values() if o.object_type == ObjectType.FACT]
        for i in range(len(facts)):
            for j in range(i + 1, len(facts)):
                o1, o2 = facts[i], facts[j]
                sim = o1.similarity(o2)
                if sim > 0.9:
                    p1 = set(o1.properties.keys())
                    p2 = set(o2.properties.keys())
                    common = p1 & p2
                    for key in common:
                        if o1.properties[key] != o2.properties[key]:
                            conflicts.append({
                                "object_a": o1.object_id,
                                "object_b": o2.object_id,
                                "property": key,
                                "value_a": o1.properties[key],
                                "value_b": o2.properties[key],
                                "severity": "medium",
                            })
        if avg_conf < 0.3:
            knowledge_level = "hypothesis"
        elif avg_conf < 0.6:
            knowledge_level = "validated"
        elif avg_conf < 0.8:
            knowledge_level = "consolidated"
        else:
            knowledge_level = "validated"
        return Phase7Output(
            confidence=avg_conf,
            knowledge_level=knowledge_level,
            conflicts=conflicts,
            gaps=[],
        )

    def _phase8_identity(self) -> Phase8Output:
        state_snapshot = self.state.to_dict()
        self.identity.update(state_snapshot)
        return Phase8Output(
            identity_updated=True,
            delta={"identity_stability": self.identity.stability()},
        )

    def _phase9_statistics(self) -> Phase9Output:
        confidences = [o.confidence for o in self.objects.values()]
        avg_conf = sum(confidences) / len(confidences) if confidences else 0.5
        self.state.update(
            object_count=len(self.objects),
            relation_count=sum(len(o.relations) for o in self.objects.values()),
            average_confidence=avg_conf,
            average_importance=sum(o.importance for o in self.objects.values()) / len(self.objects) if self.objects else 0.5,
        )
        return Phase9Output(
            average_confidence=avg_conf,
            state_snapshot=self.state.to_dict(),
        )

    def _phase10_evolution(self) -> Phase10Output:
        return Phase10Output(
            evolution_events=self.state.evo_total_events,
            growth_rate=self.state.evo_growth_rate,
            regression_rate=self.state.evo_regression_rate,
            learning_efficiency=self.state.evo_learning_efficiency,
            trajectory={
                "growth_rate": self.state.evo_growth_rate,
                "regression_rate": self.state.evo_regression_rate,
                "stability": self.state.evo_stability,
                "learning_efficiency": self.state.evo_learning_efficiency,
            },
        )

    def _phase11_counterfactual(self) -> Phase11Output:
        return Phase11Output(
            counterfactual_count=self.state.counterfactual_total,
            alternative_scenarios=self.state.counterfactual_total,
        )

    def _phase12_action_calibration(self) -> Phase12Output:
        return Phase12Output(
            action_count=self.state.action_total,
            completed_count=self.state.action_completed,
            failed_count=self.state.action_failed,
            avg_prediction_error=self.state.action_avg_prediction_error,
            calibration_bias=self.state.calibration_bias,
            calibration_error=self.state.calibration_error,
        )

    def _phase13_reality_grounding(self) -> Phase13Output:
        return Phase13Output(
            observations_count=self.state.reality_observations,
            model_accuracy=self.state.reality_model_accuracy,
            avg_prediction_error=self.state.reality_avg_error,
            model_validated=self.state.reality_model_accuracy > 0.6,
        )

    def _phase14_drive_evaluation(self) -> Phase14Output:
        return Phase14Output(
            curiosity=self.state.drive_curiosity,
            uncertainty=self.state.drive_uncertainty,
            novelty=self.state.drive_novelty,
            utility=self.state.drive_utility,
            risk=self.state.drive_risk,
            stability=self.state.drive_stability,
            priority_goal=self.state.gw_current_focus,
        )

    def _phase15_global_workspace(self) -> Phase15Output:
        return Phase15Output(
            current_focus=self.state.gw_current_focus,
            active_concepts=self.state.gw_active_concepts,
            attention_state=self.state.gw_attention_state,
            conflicts_resolved=0,
        )

    def _phase16_self_model(self) -> Phase16Output:
        return Phase16Output(
            capabilities_count=self.state.sm_capabilities,
            limitations_count=self.state.sm_limitations,
            failure_patterns_count=self.state.sm_failure_patterns,
            reliable_domains=[],
        )

    def _phase17_affective_regulation(self) -> Phase17Output:
        return Phase17Output(
            uncertainty_level=self.state.ar_uncertainty_level,
            cognitive_load=self.state.ar_cognitive_load,
            risk_state=self.state.ar_risk_state,
            caution_mode=self.state.ar_caution_mode,
            exploration_mode=self.state.ar_exploration_mode,
        )

    def _phase18_social_cognition(self) -> Phase18Output:
        return Phase18Output(
            agents_known=self.state.sc_agents_known,
            interactions_total=self.state.sc_total_interactions,
        )

    def _phase19_conceptual_layer(self) -> Phase19Output:
        return Phase19Output(
            total_representations=self.state.cl_representations,
            patterns_count=self.state.cl_patterns,
            causal_links_count=self.state.cl_causal_links,
        )

    def _phase20_autobiographical(self) -> Phase20Output:
        return Phase20Output(
            total_events=self.state.am_events,
            high_impact_events=self.state.am_high_impact_events,
            learning_events=0,
            error_events=0,
        )

    def _phase21_multi_memory(self) -> Phase21Output:
        return Phase21Output(
            memory_total=self.state.multi_memory_total,
            memory_semantic=self.state.multi_semantic,
            memory_episodic=self.state.multi_episodic,
            memory_procedural=self.state.multi_procedural,
            memory_causal=self.state.multi_causal_count,
            memory_self=self.state.multi_self_count,
        )

    def _phase22_error_taxonomy(self) -> Phase22Output:
        return Phase22Output(
            errors_total=self.state.errors_total,
            errors_unresolved=self.state.errors_unresolved,
            errors_high_impact=self.state.errors_high_impact,
            most_frequent_error="",
        )

    def _phase23_cognitive_fitness(self) -> Phase23Output:
        return Phase23Output(
            fitness_overall=self.state.fitness_overall,
            fitness_knowledge=self.state.fitness_knowledge,
            fitness_prediction=self.state.fitness_prediction,
            fitness_adaptation=self.state.fitness_adaptation,
        )

    def _phase24_continuous_learning(self) -> Phase24Output:
        return Phase24Output(
            learning_rate=self.state.learning_rate,
            improvement_trend=self.state.learning_improvement_trend,
            model_updates=self.state.learning_model_updates,
            strategy_updates=self.state.learning_strategy_updates,
        )

    def _phase25_virtual_environment(self) -> Phase25Output:
        return Phase25Output(
            virtual_actions=self.state.virtual_actions,
            virtual_objects=self.state.virtual_objects,
        )

    def _phase26_motivation(self) -> Phase26Output:
        return Phase26Output(
            motivation_goals=self.state.motivation_goals,
            motivation_top_score=self.state.motivation_top_score,
            motivation_top_goal=self.state.gw_current_focus,
        )

    def _phase27_identity_evolution(self) -> Phase27Output:
        return Phase27Output(
            identity_events=self.state.identity_evolution_events,
            identity_high_impact=self.state.identity_high_impact_changes,
        )

    def _phase28_benchmark(self) -> Phase28Output:
        return Phase28Output(
            benchmark_evaluations=self.state.benchmark_evaluations,
            benchmark_overall=self.state.benchmark_overall,
        )

    def _phase29_adaptation(self) -> Phase29Output:
        return Phase29Output(
            adaptation_count=self.state.learning_strategy_updates,
            adaptation_type="continuous",
        )

    def _phase30_loop_complete(self) -> Phase30Output:
        return Phase30Output(
            cognitive_loop_complete=True,
            cycle_time=time.time(),
        )
