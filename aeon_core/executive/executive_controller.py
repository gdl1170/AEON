from __future__ import annotations
import time
from typing import Optional

from ..models.cognitive_state import CognitiveState
from ..models.experience import Experience
from ..models.workspace import Workspace

from .executive_decision import ExecutiveDecision, DecisionPriority, ExecutiveState
from .resource_manager import ResourceManager
from .planner import Planner, CognitiveTask, TaskStatus
from .attention_manager import AttentionManager
from .conflict_resolver import ConflictResolver, ArbitrationResult
from .executive_policy import ExecutivePolicy, PolicyType
from .cognitive_event import CognitiveEvent, EventType, EventLog


class ExecutiveController:

    def __init__(self, workspace: Workspace, state: CognitiveState):
        self.state = state
        self.exec_state = ExecutiveState()
        self.resource_manager = ResourceManager()
        self.planner = Planner()
        self.attention_manager = AttentionManager(workspace)
        self.conflict_resolver = ConflictResolver()
        self.policy = ExecutivePolicy()
        self.event_log = EventLog()

        self._process_cycle: int = 0

    def decide_next_process(self, candidates: list[dict]) -> ExecutiveDecision:
        self._process_cycle += 1
        self.resource_manager.tick()

        policy_priorities = {
            p: self.policy.get_process_priority(p)
            for p in set(c["name"] for c in candidates)
        }

        resolution: ArbitrationResult = self.conflict_resolver.resolve(
            candidates, policy_priorities, self.state.to_dict()
        )

        winner_data = next(
            (c for c in candidates if c["name"] == resolution.winner),
            None,
        )

        if not winner_data or not resolution.winner:
            return ExecutiveDecision(
                selected_process="idle",
                motivation="Nessun processo candidato disponibile",
                explanation="ExecutiveController: nessun processo da eseguire.",
            )

        if not self.resource_manager.can_run(resolution.winner):
            budget_state = self.resource_manager.budget.to_dict()
            return ExecutiveDecision(
                selected_process="wait",
                priority=DecisionPriority.LOW,
                motivation=f"Budget insufficiente per {resolution.winner}",
                explanation=f"Budget cognitivo {budget_state['usage_ratio']:.0%} esaurito. "
                           f"Attesa rigenerazione.",
            )

        cost = self.resource_manager.process_cost(resolution.winner)["cost"]
        benefit = self.resource_manager.estimate_benefit(
            resolution.winner, {"state": self.state.to_dict()}
        )

        decision = ExecutiveDecision(
            selected_process=resolution.winner,
            priority=self._priority_from_score(winner_data.get("score", 5)),
            estimated_cost=cost,
            expected_benefit=benefit,
            motivation=resolution.motivation,
            explanation=resolution.explanation,
            resource_allocation={"budget_allocated": cost},
            context={
                "cycle": self._process_cycle,
                "candidates": [c["name"] for c in candidates],
                "deferred": resolution.deferred_processes,
            },
        )

        self.exec_state.record_decision(decision)
        self.exec_state.running_process = decision.selected_process
        self.exec_state.resource_budget = self.resource_manager.budget.total
        self.exec_state.budget_reserved = self.resource_manager.budget.reserved

        self.event_log.record(
            EventType.EXECUTIVE_DECISION_GENERATED,
            source="executive_controller",
            data=decision.to_dict(),
            explanation=decision.explanation,
        )

        self.resource_manager.allocate(decision.selected_process)

        return decision

    def complete_process(self, process_name: str):
        self.resource_manager.release(process_name)
        self.exec_state.running_process = ""

        self.event_log.record(
            EventType.PROCESS_COMPLETED,
            source="executive_controller",
            data={"process": process_name},
            explanation=f"Processo {process_name} completato.",
        )

    def interrupt_process(self, process_name: str, reason: str = ""):
        self.resource_manager.release(process_name)
        self.exec_state.running_process = ""

        self.event_log.record(
            EventType.PROCESS_INTERRUPTED,
            source="executive_controller",
            data={"process": process_name, "reason": reason},
            explanation=f"Processo {process_name} interrotto: {reason}",
        )

    def update_plan(self, reflection_report, curiosity_output):
        new_tasks = self.planner.plan_cycle(
            reflection_report, curiosity_output, self.state.to_dict()
        )
        queued = 0
        for task in new_tasks:
            if self.planner.add_task(task):
                self.event_log.record(
                    EventType.TASK_QUEUED,
                    source="planner",
                    data=task.to_dict(),
                    explanation=f"Task pianificato: {task.name}",
                )
                queued += 1
        self.exec_state.current_plan = [
            t.name for t in self.planner.pending_tasks()
        ]

    def set_policy(self, policy_type: PolicyType):
        self.policy.set_policy(policy_type)
        self.exec_state.policy_active = policy_type.value
        self.event_log.record(
            EventType.EXECUTIVE_POLICY_CHANGED,
            source="executive_controller",
            data={"policy": policy_type.value},
            explanation=f"Policy cambiata in {policy_type.value}",
        )

    def get_process_candidates(self) -> list[dict]:
        state_dict = self.state.to_dict()
        processes = ["reflection", "consolidation", "learning", "curiosity", "identity", "planning", "acquisition", "validation", "ontology_update"]
        candidates = []
        for p in processes:
            if not self.resource_manager.can_run(p):
                continue
            cost = self.resource_manager.process_cost(p)["cost"]
            benefit = self.resource_manager.estimate_benefit(p, {"state": state_dict})
            candidates.append({
                "name": p,
                "estimated_cost": cost,
                "expected_benefit": benefit,
                "motivation": f"Processo {p} candidato (beneficio={benefit:.2f}, costo={cost:.2f})",
            })
        return candidates

    def tick(self) -> Optional[ExecutiveDecision]:
        candidates = self.get_process_candidates()
        if not candidates:
            return ExecutiveDecision(
                selected_process="idle",
                motivation="Nessun processo candidato disponibile",
                explanation="Tutti i processi hanno costo > budget disponibile.",
            )
        decision = self.decide_next_process(candidates)
        return decision

    def _priority_from_score(self, score: float) -> DecisionPriority:
        if score >= 8:
            return DecisionPriority.CRITICAL
        elif score >= 6:
            return DecisionPriority.HIGH
        elif score >= 4:
            return DecisionPriority.MEDIUM
        elif score >= 2:
            return DecisionPriority.LOW
        return DecisionPriority.BACKGROUND

    def stats(self) -> dict:
        return {
            "executive_state": self.exec_state.to_dict(),
            "resource": self.resource_manager.stats(),
            "planner": self.planner.stats(),
            "policy": self.policy.to_dict(),
            "events": self.event_log.stats(),
            "cycle": self._process_cycle,
        }
