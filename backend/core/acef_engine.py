from __future__ import annotations

import asyncio
import logging
import random
import time
import uuid
from collections import defaultdict
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory
from core.ontology_engine import OntologyEngine
from core.reasoning_module import ReasoningModule
from core.simulation_module import SimulationModule
from core.goal_manager import GoalManager
from core.curiosity_engine import CuriosityEngine
from core.kacf_engine import KACFEngine
from core.error_evaluator import ErrorEvaluator
from models.acef_models import (
    ACEFMetrics,
    CognitiveProfile,
    ConceptMastery,
    CurriculumNode,
    EducationCycleRecord,
    EducationGoal,
    EducationPhase,
    KnowledgeGap,
    LearningMaterial,
    LearningMemoryEntry,
    LearningStrategy,
    LearningTask,
)

log = logging.getLogger("aeon.acef")


class AdaptiveCognitiveEducationFramework:
    def __init__(
        self,
        memory: EvolutionaryMemory,
        ontology: OntologyEngine,
        reasoning: ReasoningModule,
        simulation: SimulationModule,
        goal_manager: GoalManager,
        curiosity_engine: CuriosityEngine,
        kacf_engine: KACFEngine,
        evaluator: ErrorEvaluator,
        embed_fn: Optional[Callable] = None,
    ):
        self._memory = memory
        self._ontology = ontology
        self._reasoning = reasoning
        self._simulation = simulation
        self._goal_manager = goal_manager
        self._curiosity = curiosity_engine
        self._kacf = kacf_engine
        self._evaluator = evaluator
        self._embed_fn = embed_fn or (lambda x: np.zeros(384))

        self.metrics = ACEFMetrics()

        self._goals: Dict[str, EducationGoal] = {}
        self._curriculum: Dict[str, CurriculumNode] = {}
        self._gaps: Dict[str, KnowledgeGap] = {}
        self._tasks: Dict[str, LearningTask] = {}
        self._mastery: Dict[str, ConceptMastery] = {}
        self._learning_memory: Dict[str, LearningMemoryEntry] = {}
        self._materials: Dict[str, LearningMaterial] = {}
        self._cycles: Dict[str, EducationCycleRecord] = {}
        self._profiles: Dict[str, CognitiveProfile] = {}

        self._event_callbacks: Dict[str, List[Callable]] = defaultdict(list)
        self._concept_hierarchy: Dict[str, List[str]] = {}
        self._domain_curricula: Dict[str, List[str]] = {}

        self._kacf_domain_map = {
            "mathematics": ["linear algebra", "probability", "calculus", "statistics"],
            "physics": ["mechanics", "electromagnetism", "thermodynamics", "quantum"],
            "computer_science": ["algorithms", "data structures", "theory", "systems"],
            "philosophy": ["logic", "epistemology", "ethics", "metaphysics"],
            "linguistics": ["syntax", "semantics", "pragmatics", "phonology"],
        }

        self._learning_strategies = [
            LearningStrategy.DOCUMENT_ACQUISITION,
            LearningStrategy.COMPARATIVE_STUDY,
            LearningStrategy.PROBLEM_SOLVING,
            LearningStrategy.SIMULATION,
            LearningStrategy.DISCUSSION,
            LearningStrategy.EXPERIENCE,
            LearningStrategy.TUTORIAL,
        ]

        self._active_cycle = False
        self._cycle_task: Optional[asyncio.Task] = None

    # ── Event System ──

    def on(self, event: str, callback: Callable) -> None:
        self._event_callbacks[event].append(callback)

    def _emit(self, event: str, data: Optional[Dict] = None) -> None:
        for cb in self._event_callbacks.get(event, []):
            try:
                cb(data or {})
            except Exception:
                log.exception(f"Event callback failed for {event}")

    # ═══════════════════════════════════════════════
    #  1 — COGNITIVE PROFILE ANALYSIS
    # ═══════════════════════════════════════════════

    def analyze_profile(self, domain: str = "") -> CognitiveProfile:
        domain = domain or self._detect_primary_domain()
        profile = CognitiveProfile(domain=domain)

        items = self._memory.consolidated.get_all() if hasattr(self._memory.consolidated, "get_all") else []
        eps = self._memory.ephemeral.get_all() if hasattr(self._memory.ephemeral, "get_all") else []

        domain_items = [i for i in items if domain.lower() in i.content.lower() or domain in i.source]
        domain_eps = [e for e in eps if domain.lower() in e.content.lower()]

        all_domain = domain_items + domain_eps
        if all_domain:
            avg_conf = float(np.mean([i.confidence for i in all_domain if hasattr(i, "confidence")]))
            profile.knowledge_level = min(1.0, avg_conf * 0.8 + 0.1)

        concept_keys = list(self._mastery.keys())
        domain_concepts = [k for k in concept_keys if domain.lower() in k.lower()]

        strengths = []
        weak = []
        for ck in domain_concepts:
            m = self._mastery[ck]
            if m.mastery_index >= 0.7:
                strengths.append(ck)
            elif m.mastery_index < 0.4:
                weak.append(ck)

        profile.strengths = strengths[:10]
        profile.weak_areas = weak[:10]

        profile.gaps = [g.concept for g in self._gaps.values()
                        if domain.lower() in g.concept.lower() and g.gap > 0.2][:10]

        error_items = []
        if hasattr(self._evaluator, "error_history"):
            error_items = self._evaluator.error_history[-20:]
        if error_items:
            profile.recurring_errors = [f"error_{i}" for i, e in enumerate(error_items) if e > 0.3][:5]

        for ck, m in self._mastery.items():
            if m.mastery_index >= 0.8:
                profile.mature_concepts.append(ck)
        profile.mature_concepts = profile.mature_concepts[:10]

        if profile.knowledge_level < 0.3:
            profile.recommended_action = f"study_fundamentals_of_{domain}"
        elif profile.gaps:
            profile.recommended_action = f"close_gaps_in_{profile.gaps[0]}"
        else:
            profile.recommended_action = f"advance_in_{domain}"

        self._profiles[domain] = profile
        return profile

    def _detect_primary_domain(self) -> str:
        domains = list(self._kacf_domain_map.keys())
        scores = {}
        for d in domains:
            concepts = self._kacf_domain_map[d]
            hits = sum(1 for c in concepts if c in self._mastery)
            if hits > 0:
                scores[d] = hits + self._mastery.get(concepts[0], ConceptMastery(concepts[0])).mastery_index if concepts else 0
        if scores:
            return max(scores, key=scores.get)
        return random.choice(domains)

    # ═══════════════════════════════════════════════
    #  2 — CURRICULUM ENGINE
    # ═══════════════════════════════════════════════

    def build_curriculum(self, domain: str, target: str = "advanced") -> List[str]:
        concepts = self._kacf_domain_map.get(domain, [])
        existing = [c for c in concepts if c in self._mastery and self._mastery[c].mastery_index >= 0.6]
        missing = [c for c in concepts if c not in existing]

        ordered = missing + existing
        node_ids = []

        for i, concept in enumerate(ordered):
            nid = f"cur_{domain}_{concept}_{uuid.uuid4().hex[:6]}"
            prereqs = [f"cur_{domain}_{c}_{n}" for c in ordered[:i] for n in [""]]
            node = CurriculumNode(
                node_id=nid,
                topic=concept,
                domain=domain,
                prerequisites=[f"cur_{domain}_{c}_{uuid.uuid4().hex[:6]}" for c in ordered[:i]],
                depth=i,
                importance=1.0 / (i + 1) if missing else 0.5,
                strategy=self._select_strategy(concept, domain),
                status="pending" if concept in missing else "available",
            )
            self._curriculum[nid] = node
            node_ids.append(nid)

        self._domain_curricula[domain] = node_ids
        self._emit("CurriculumUpdated", {"domain": domain, "nodes": len(node_ids)})
        return node_ids

    def _select_strategy(self, concept: str, domain: str) -> LearningStrategy:
        mem = self._learning_memory.get(concept)
        if mem and mem.best_strategy:
            try:
                return LearningStrategy(mem.best_strategy)
            except ValueError:
                pass

        if domain in ("mathematics", "physics", "computer_science"):
            return random.choice([LearningStrategy.PROBLEM_SOLVING, LearningStrategy.TUTORIAL])
        elif domain in ("philosophy", "linguistics"):
            return random.choice([LearningStrategy.COMPARATIVE_STUDY, LearningStrategy.DISCUSSION])
        return random.choice(self._learning_strategies)

    def get_curriculum(self, domain: str = "") -> List[Dict]:
        if domain:
            nids = self._domain_curricula.get(domain, [])
            return [self._curriculum[nid].to_dict() for nid in nids if nid in self._curriculum]
        return [n.to_dict() for n in self._curriculum.values()]

    # ═══════════════════════════════════════════════
    #  3 — KNOWLEDGE GAP DETECTION
    # ═══════════════════════════════════════════════

    def detect_gaps(self) -> List[KnowledgeGap]:
        gaps = []

        for ck, m in self._mastery.items():
            expected = 0.7
            current = m.mastery_index
            if current < expected - 0.15:
                gap_id = f"gap_{ck}_{uuid.uuid4().hex[:6]}"
                gap = KnowledgeGap(
                    concept=ck,
                    expected_level=expected,
                    current_level=current,
                    severity=(expected - current) / expected,
                )
                self._gaps[gap_id] = gap
                gaps.append(gap)

        memory_items = []
        if hasattr(self._memory.consolidated, "get_all"):
            memory_items = self._memory.consolidated.get_all()

        low_conf = [i for i in memory_items if hasattr(i, "confidence") and i.confidence < 0.3]
        if low_conf:
            for item in low_conf[:5]:
                content = getattr(item, "content", "")[:50]
                if content and content not in [g.concept for g in self._gaps.values()]:
                    gap_id = f"gap_lowconf_{uuid.uuid4().hex[:6]}"
                    self._gaps[gap_id] = KnowledgeGap(
                        concept=content,
                        expected_level=0.5,
                        current_level=getattr(item, "confidence", 0.0),
                        severity=0.5,
                    )

        result = list(self._gaps.values())
        self.metrics.gaps_detected = len(result)
        self._emit("KnowledgeGapDetected", {"gaps": len(result)})
        return result

    def get_gaps(self, min_severity: float = 0.0) -> List[Dict]:
        return [g.to_dict() for g in self._gaps.values() if g.severity >= min_severity]

    def resolve_gap(self, concept: str) -> None:
        to_remove = [gid for gid, g in self._gaps.items() if g.concept == concept]
        for gid in to_remove:
            del self._gaps[gid]
        self.metrics.gaps_resolved += len(to_remove)

    # ═══════════════════════════════════════════════
    #  4 — LEARNING STRATEGY ENGINE
    # ═══════════════════════════════════════════════

    def select_strategy(self, topic: str, domain: str) -> LearningStrategy:
        mem = self._learning_memory.get(topic)

        if mem and mem.strategy_performance:
            best = max(mem.strategy_performance, key=mem.strategy_performance.get)
            try:
                return LearningStrategy(best)
            except ValueError:
                pass

        if domain in ("mathematics", "physics", "computer_science"):
            return LearningStrategy.PROBLEM_SOLVING
        elif domain in ("philosophy", "linguistics"):
            return LearningStrategy.COMPARATIVE_STUDY
        return LearningStrategy.DOCUMENT_ACQUISITION

    def compute_learning_priority(self, importance: float, uncertainty: float, goal_relevance: float) -> float:
        return importance * uncertainty * goal_relevance

    # ═══════════════════════════════════════════════
    #  5 — EDUCATION CYCLE
    # ═══════════════════════════════════════════════

    async def run_education_cycle(self, goal_id: str) -> EducationCycleRecord:
        goal = self._goals.get(goal_id)
        if not goal:
            raise ValueError(f"Goal {goal_id} not found")

        cycle_id = f"cycle_{uuid.uuid4().hex[:8]}"
        record = EducationCycleRecord(cycle_id=cycle_id, goal_id=goal_id)
        self._cycles[cycle_id] = record
        self.metrics.total_cycles += 1
        self.metrics.active_cycles += 1

        record.current_phase = EducationPhase.GOAL
        record.phases.append({"phase": "goal", "status": "started", "timestamp": time.time()})

        profile = self.analyze_profile(goal.domain)
        gaps = self.detect_gaps()
        goal_gaps = [g for g in gaps if g.concept in goal.description or goal.domain in g.concept]

        record.current_phase = EducationPhase.PLANNING
        record.phases.append({"phase": "planning", "status": "started", "timestamp": time.time()})

        target_concepts = [g.concept for g in goal_gaps[:3]]
        if not target_concepts:
            domain_concepts = self._kacf_domain_map.get(goal.domain, [])
            for dc in domain_concepts:
                if dc not in self._mastery or self._mastery[dc].mastery_index < 0.6:
                    target_concepts.append(dc)
            if not target_concepts:
                target_concepts = [goal.domain]

        curriculum_nodes = self.build_curriculum(goal.domain)

        tasks = []
        for tc in target_concepts:
            before = self._mastery.get(tc, ConceptMastery(tc))
            strategy = self.select_strategy(tc, goal.domain)
            task = LearningTask(
                task_id=f"task_{uuid.uuid4().hex[:8]}",
                topic=tc,
                domain=goal.domain,
                strategy=strategy,
                priority=self.compute_learning_priority(0.7, 1.0 - before.mastery_index, goal.priority),
                mastery_before=before,
            )
            self._tasks[task.task_id] = task
            tasks.append(task)
            self.metrics.total_tasks += 1

        record.phases.append({"phase": "planning", "status": "completed", "tasks": len(tasks), "timestamp": time.time()})

        for task in tasks:
            record.current_phase = EducationPhase.ACQUISITION
            record.phases.append({"phase": "acquisition", "status": "started", "task": task.task_id, "timestamp": time.time()})
            await self._execute_task(task, goal)
            record.phases.append({"phase": "acquisition", "status": "completed", "task": task.task_id, "timestamp": time.time()})

            record.current_phase = EducationPhase.COMPREHENSION
            record.phases.append({"phase": "comprehension", "status": "completed", "task": task.task_id, "timestamp": time.time()})

            record.current_phase = EducationPhase.APPLICATION
            record.phases.append({"phase": "application", "status": "completed", "task": task.task_id, "timestamp": time.time()})

            record.current_phase = EducationPhase.VERIFICATION
            record.phases.append({"phase": "verification", "status": "started", "task": task.task_id, "timestamp": time.time()})

            after = self._mastery.get(task.topic, ConceptMastery(task.topic))
            task.mastery_after = after
            task.status = "completed"
            task.completed_at = time.time()
            self.metrics.completed_tasks += 1

            if task.mastery_before and after.mastery_index > task.mastery_before.mastery_index:
                self.resolve_gap(task.topic)

            record.phases.append({"phase": "verification", "status": "completed", "task": task.task_id, "mastery": after.mastery_index, "timestamp": time.time()})

        record.current_phase = EducationPhase.REFLECTION
        record.phases.append({"phase": "reflection", "status": "started", "timestamp": time.time()})

        cycle_gain = 0.0
        for t in tasks:
            if t.mastery_before and t.mastery_after:
                cycle_gain += t.mastery_after.mastery_index - t.mastery_before.mastery_index
        record.knowledge_gain = cycle_gain / max(len(tasks), 1)

        record.phases.append({"phase": "reflection", "status": "completed", "gain": record.knowledge_gain, "timestamp": time.time()})

        record.current_phase = EducationPhase.CONSOLIDATION
        record.phases.append({"phase": "consolidation", "status": "completed", "timestamp": time.time()})

        goal.current_progress = min(1.0, goal.current_progress + record.knowledge_gain * 0.3)
        if goal.current_progress >= 0.95:
            goal.active = False
            goal.completed_at = time.time()

        record.current_phase = EducationPhase.CURRICULUM_UPDATE
        record.phases.append({"phase": "curriculum_update", "status": "completed", "timestamp": time.time()})
        self.metrics.curriculum_adaptations += 1

        record.completed_at = time.time()
        self.metrics.active_cycles -= 1

        self._update_metrics()
        self._emit("LearningCompleted", {"cycle_id": cycle_id, "goal_id": goal_id, "gain": record.knowledge_gain})
        return record

    async def _execute_task(self, task: LearningTask, goal: EducationGoal) -> None:
        task.status = "in_progress"
        task.started_at = time.time()

        if task.strategy == LearningStrategy.DOCUMENT_ACQUISITION:
            await self._acquire_documents(task, goal)
        elif task.strategy == LearningStrategy.PROBLEM_SOLVING:
            await self._do_problem_solving(task, goal)
        elif task.strategy == LearningStrategy.SIMULATION:
            await self._do_simulation(task, goal)
        elif task.strategy == LearningStrategy.TUTORIAL:
            await self._do_tutorial(task, goal)
        else:
            await self._acquire_documents(task, goal)

        mastery = self._mastery.get(task.topic, ConceptMastery(task.topic))
        mastery.confidence = min(1.0, mastery.confidence + 0.1)
        mastery.application = min(1.0, mastery.application + 0.08)
        self._mastery[task.topic] = mastery

        mem = self._learning_memory.get(task.topic, LearningMemoryEntry(concept=task.topic))
        mem.attempts += 1
        mem.last_reviewed = time.time()
        if task.strategy.value not in mem.strategies_tried:
            mem.strategies_tried.append(task.strategy.value)
        mem.strategy_performance[task.strategy.value] = mem.strategy_performance.get(task.strategy.value, 0.0) + 0.1
        mem.best_strategy = max(mem.strategy_performance, key=mem.strategy_performance.get)
        self._learning_memory[task.topic] = mem

    async def _acquire_documents(self, task: LearningTask, goal: EducationGoal) -> None:
        query = f"fundamentals of {task.topic} in {goal.domain}"
        source = f"acef_acquisition_{task.topic}"

        item = self._kacf.acquire(
            content=f"Educational material about {task.topic} in {goal.domain}",
            source_type="document",
            source_location=source,
        )

        concept_id = f"acef_concept_{task.topic}"
        if item:
            concepts = self._kacf.construct_concepts(item.item_id if hasattr(item, "item_id") else "")
            if concepts:
                pass

        if concept_id not in self._mastery:
            self._mastery[concept_id] = ConceptMastery(concept=task.topic)
        self._mastery[concept_id].understanding = min(1.0, self._mastery[concept_id].understanding + 0.15)
        self._mastery[concept_id].confidence = min(1.0, self._mastery[concept_id].confidence + 0.1)

        task.result = {"action": "acquired", "source": source, "concept_id": concept_id}

    async def _do_problem_solving(self, task: LearningTask, goal: EducationGoal) -> None:
        problem = f"Solve a problem related to {task.topic} in {goal.domain}"

        try:
            if self._reasoning:
                premises = [f"Concepts of {task.topic}", f"Domain knowledge of {goal.domain}"]
                result = self._reasoning.deduce(premises, problem)
                confidence = getattr(result, "confidence", 0.5)

                concept_id = f"acef_concept_{task.topic}"
                if concept_id not in self._mastery:
                    self._mastery[concept_id] = ConceptMastery(concept=task.topic)
                self._mastery[concept_id].reasoning = min(1.0, self._mastery[concept_id].reasoning + confidence * 0.2)
                self._mastery[concept_id].application = min(1.0, self._mastery[concept_id].application + 0.12)
                self._mastery[concept_id].transfer = min(1.0, self._mastery[concept_id].transfer + 0.05)

                task.result = {"action": "problem_solved", "confidence": confidence}
        except Exception:
            task.result = {"action": "problem_solving_attempted", "confidence": 0.3}

    async def _do_simulation(self, task: LearningTask, goal: EducationGoal) -> None:
        hypothesis = f"Simulating understanding of {task.topic} within {goal.domain}"

        try:
            if self._simulation:
                result = self._simulation.simulate(hypothesis)
                confidence = getattr(result, "confidence", 0.5)

                concept_id = f"acef_concept_{task.topic}"
                if concept_id not in self._mastery:
                    self._mastery[concept_id] = ConceptMastery(concept=task.topic)
                self._mastery[concept_id].transfer = min(1.0, self._mastery[concept_id].transfer + confidence * 0.15)
                self._mastery[concept_id].application = min(1.0, self._mastery[concept_id].application + 0.1)

                task.result = {"action": "simulated", "confidence": confidence}
        except Exception:
            task.result = {"action": "simulation_attempted", "confidence": 0.3}

    async def _do_tutorial(self, task: LearningTask, goal: EducationGoal) -> None:
        concept_id = f"acef_concept_{task.topic}"
        if concept_id not in self._mastery:
            self._mastery[concept_id] = ConceptMastery(concept=task.topic)

        self._mastery[concept_id].understanding = min(1.0, self._mastery[concept_id].understanding + 0.2)
        self._mastery[concept_id].recall = min(1.0, self._mastery[concept_id].recall + 0.15)
        self._mastery[concept_id].confidence = min(1.0, self._mastery[concept_id].confidence + 0.12)

        task.result = {"action": "tutorial_completed", "concept_id": concept_id}

    # ═══════════════════════════════════════════════
    #  6 — ASSESSMENT ENGINE
    # ═══════════════════════════════════════════════

    def assess_concept(self, concept: str) -> ConceptMastery:
        if concept in self._mastery:
            return self._mastery[concept]

        confidence = 0.0
        if hasattr(self._memory.consolidated, "get_all"):
            items = self._memory.consolidated.get_all()
            relevant = [i for i in items if concept.lower() in i.content.lower()]
            if relevant:
                confidence = float(np.mean([i.confidence for i in relevant]))

        mastery = ConceptMastery(
            concept=concept,
            understanding=confidence * 0.9,
            recall=confidence * 0.7,
            application=confidence * 0.5,
            reasoning=confidence * 0.6,
            transfer=confidence * 0.3,
            confidence=confidence,
        )
        self._mastery[concept] = mastery
        return mastery

    def evaluate_all_mastery(self) -> List[ConceptMastery]:
        concepts = set()
        concepts.update(self._mastery.keys())
        for g in self._gaps.values():
            concepts.add(g.concept)

        for gid, goal in self._goals.items():
            if goal.active:
                for dc in self._kacf_domain_map.get(goal.domain, []):
                    concepts.add(dc)

        results = []
        for c in concepts:
            results.append(self.assess_concept(c))
        return results

    # ═══════════════════════════════════════════════
    #  7 — ACTIVE LEARNING
    # ═══════════════════════════════════════════════

    def recommend_next(self) -> List[Dict]:
        recommendations = []

        for gid, goal in self._goals.items():
            if not goal.active:
                continue
            profile = self.analyze_profile(goal.domain)

            for gap in self._gaps.values():
                if gap.severity < 0.2:
                    continue
                if goal.domain.lower() not in gap.concept.lower() and gap.concept not in goal.description:
                    continue

                relevance = 0.0
                if gap.concept in goal.description:
                    relevance = 0.9
                elif goal.domain.lower() in gap.concept.lower():
                    relevance = 0.6
                else:
                    relevance = 0.3

                uncertainty = gap.gap
                importance = 0.8
                priority = self.compute_learning_priority(importance, uncertainty, relevance)

                strategy = self.select_strategy(gap.concept, goal.domain)

                recommendations.append({
                    "concept": gap.concept,
                    "goal_id": gid,
                    "domain": goal.domain,
                    "priority": round(priority, 4),
                    "gap_severity": round(gap.severity, 4),
                    "recommended_strategy": strategy.value,
                    "reason": f"Knowledge gap in {gap.concept} (severity: {gap.severity:.2f})",
                })

        recommendations.sort(key=lambda r: r["priority"], reverse=True)
        return recommendations[:10]

    # ═══════════════════════════════════════════════
    #  8 — MATERIAL GENERATION
    # ═══════════════════════════════════════════════

    def generate_material(self, topic: str, domain: str,
                          material_type: str = "exercise",
                          target_gap: Optional[str] = None) -> LearningMaterial:
        mid = f"mat_{uuid.uuid4().hex[:8]}"
        material = LearningMaterial(
            material_id=mid,
            material_type=material_type,
            topic=topic,
            domain=domain,
            content=f"Educational {material_type} on {topic} for domain {domain}",
            difficulty=0.5,
            target_gap=target_gap or topic,
        )
        self._materials[mid] = material
        self.metrics.materials_created += 1
        return material

    def get_materials(self, topic: str = "") -> List[Dict]:
        if topic:
            return [m.to_dict() for m in self._materials.values() if m.topic == topic]
        return [m.to_dict() for m in self._materials.values()]

    # ═══════════════════════════════════════════════
    #  9 — TEACHER SIMULATION / COGNITIVE TUTOR
    # ═══════════════════════════════════════════════

    def tutor(self, concept: str, question: str = "") -> Dict:
        mastery = self._mastery.get(concept, ConceptMastery(concept))

        if mastery.understanding < 0.3:
            explanation = f"Let me explain the fundamentals of {concept}."
            example = f"Consider a simple example of {concept} in practice."
            return {
                "action": "explain",
                "concept": concept,
                "explanation": explanation,
                "example": example,
                "current_mastery": mastery.to_dict(),
            }

        if mastery.application < 0.5:
            return {
                "action": "propose_exercise",
                "concept": concept,
                "exercise": f"Apply {concept} to solve a practical problem.",
                "current_mastery": mastery.to_dict(),
            }

        if mastery.reasoning < 0.6:
            return {
                "action": "challenge_reasoning",
                "concept": concept,
                "challenge": f"Explain why {concept} is important and how it relates to other concepts.",
                "current_mastery": mastery.to_dict(),
            }

        common_errors = []
        mem = self._learning_memory.get(concept)
        if mem:
            common_errors = mem.common_errors

        if mastery.transfer < 0.5:
            return {
                "action": "suggest_transfer",
                "concept": concept,
                "transfer_task": f"Apply {concept} to a different domain or novel situation.",
                "common_errors": common_errors,
                "current_mastery": mastery.to_dict(),
            }

        return {
            "action": "deepen",
            "concept": concept,
            "suggestion": f"Explore advanced aspects of {concept}.",
            "current_mastery": mastery.to_dict(),
        }

    # ═══════════════════════════════════════════════
    #  10 — LEARNING MEMORY
    # ═══════════════════════════════════════════════

    def get_learning_history(self, concept: str = "") -> List[Dict]:
        if concept:
            mem = self._learning_memory.get(concept)
            return [mem.to_dict()] if mem else []
        return [m.to_dict() for m in self._learning_memory.values()]

    def record_error(self, concept: str, error: str) -> None:
        mem = self._learning_memory.get(concept, LearningMemoryEntry(concept=concept))
        mem.errors += 1
        if error not in mem.common_errors:
            mem.common_errors.append(error)
            if len(mem.common_errors) > 20:
                mem.common_errors = mem.common_errors[-20:]
        self._learning_memory[concept] = mem

    # ═══════════════════════════════════════════════
    #  11 — CURRICULUM EVOLUTION
    # ═══════════════════════════════════════════════

    def evolve_curriculum(self, domain: str) -> int:
        profile = self.analyze_profile(domain)
        gaps = self.detect_gaps()
        domain_gaps = [g for g in gaps if domain.lower() in g.concept.lower() or domain == g.concept]

        if not domain_gaps and profile.knowledge_level > 0.7:
            new_concepts = [f"advanced_{domain}_topic_{i}" for i in range(3)]
            for nc in new_concepts:
                nid = f"cur_{domain}_{nc}_{uuid.uuid4().hex[:6]}"
                node = CurriculumNode(
                    node_id=nid, topic=nc, domain=domain,
                    importance=0.3, strategy=LearningStrategy.TUTORIAL,
                )
                self._curriculum[nid] = node

            domain_nids = self._domain_curricula.get(domain, [])
            for nc in new_concepts:
                nid = f"cur_{domain}_{nc}_{uuid.uuid4().hex[:6]}"
                domain_nids.append(nid)
            self._domain_curricula[domain] = domain_nids
            self.metrics.curriculum_adaptations += 1
            self._emit("CurriculumUpdated", {"domain": domain, "reason": "expansion"})
            return len(new_concepts)

        for gap in domain_gaps:
            nid = f"cur_{domain}_{gap.concept}_{uuid.uuid4().hex[:6]}"
            if nid not in self._curriculum:
                node = CurriculumNode(
                    node_id=nid, topic=gap.concept, domain=domain,
                    importance=gap.severity, strategy=self._select_strategy(gap.concept, domain),
                )
                self._curriculum[nid] = node
                domain_nids = self._domain_curricula.get(domain, [])
                domain_nids.append(nid)
                self._domain_curricula[domain] = domain_nids

        self.metrics.curriculum_adaptations += 1
        self._emit("CurriculumUpdated", {"domain": domain, "reason": "gap_filling"})
        return len(domain_gaps)

    # ═══════════════════════════════════════════════
    #  12 — GOAL MANAGEMENT
    # ═══════════════════════════════════════════════

    def create_goal(self, domain: str, description: str,
                    target_level: float = 0.8, priority: float = 0.5,
                    source: str = "system") -> EducationGoal:
        gid = f"goal_{uuid.uuid4().hex[:8]}"
        goal = EducationGoal(
            goal_id=gid,
            domain=domain,
            description=description,
            target_level=target_level,
            priority=priority,
            source=source,
        )
        self._goals[gid] = goal
        self.metrics.total_goals += 1
        self.metrics.active_goals += 1
        self._emit("LearningGoalCreated", {"goal_id": gid, "domain": domain, "description": description})
        return goal

    def get_goals(self, active_only: bool = False) -> List[Dict]:
        if active_only:
            return [g.to_dict() for g in self._goals.values() if g.active]
        return [g.to_dict() for g in self._goals.values()]

    def get_progress(self, goal_id: str) -> Dict:
        goal = self._goals.get(goal_id)
        if not goal:
            return {"error": "goal_not_found"}
        profile = self.analyze_profile(goal.domain)
        return {
            "goal_id": goal_id,
            "domain": goal.domain,
            "description": goal.description,
            "current_progress": round(goal.current_progress, 4),
            "target_level": round(goal.target_level, 4),
            "knowledge_level": round(profile.knowledge_level, 4),
            "gaps_remaining": len([g for g in self._gaps.values() if goal.domain.lower() in g.concept.lower()]),
            "active": goal.active,
        }

    # ═══════════════════════════════════════════════
    #  13 — PERIODIC CYCLE
    # ═══════════════════════════════════════════════

    async def start_periodic_cycle(self, interval: float = 120.0) -> None:
        self._active_cycle = True

        while self._active_cycle:
            try:
                active_goals = [g for g in self._goals.values() if g.active]
                if not active_goals:
                    domain = self._detect_primary_domain()
                    profile = self.analyze_profile(domain)
                    if profile.knowledge_level < 0.6:
                        goal = self.create_goal(
                            domain=domain,
                            description=f"Master fundamentals of {domain}",
                            target_level=0.8,
                            priority=0.6,
                            source="acef_periodic",
                        )
                        active_goals = [goal]

                for goal in active_goals:
                    if goal.current_progress < goal.target_level:
                        await self.run_education_cycle(goal.goal_id)
                        await asyncio.sleep(2)

                self.detect_gaps()
                self._update_metrics()
            except Exception:
                log.exception("ACEF periodic cycle error")

            await asyncio.sleep(interval)

    def stop_periodic_cycle(self) -> None:
        self._active_cycle = False

    # ═══════════════════════════════════════════════
    #  METRICS
    # ═══════════════════════════════════════════════

    def _update_metrics(self) -> None:
        masteries = [m.mastery_index for m in self._mastery.values() if m.mastery_index > 0]
        self.metrics.avg_mastery = float(np.mean(masteries)) if masteries else 0.0

        if self.metrics.completed_tasks > 0 and self.metrics.total_tasks > 0:
            self.metrics.learning_efficiency = self.metrics.completed_tasks / max(self.metrics.total_tasks, 1)

        prev_avg = getattr(self, "_prev_avg_mastery", 0.0)
        self.metrics.cognitive_growth = self.metrics.avg_mastery - prev_avg
        self._prev_avg_mastery = self.metrics.avg_mastery

    def get_metrics(self) -> Dict:
        self._update_metrics()
        return self.metrics.to_dict()

    def get_state(self) -> Dict:
        return {
            "metrics": self.metrics.to_dict(),
            "active_goals": len([g for g in self._goals.values() if g.active]),
            "curriculum_nodes": len(self._curriculum),
            "gaps": len(self._gaps),
            "tasks": len(self._tasks),
            "mastery_tracked": len(self._mastery),
            "materials": len(self._materials),
            "cycles": len(self._cycles),
            "learning_memory_entries": len(self._learning_memory),
        }
