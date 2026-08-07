from __future__ import annotations

import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from models.identity_evolution import (
    CognitiveAutobiographyEntry,
    IdentityConflict,
    IdentityEvent,
    IdentityEventType,
    IdentityPrediction,
    IdentitySnapshot,
    SelfAwarenessReport,
    SelfEvaluation,
    SelfKnowledgeRow,
)


class IdentityEvolutionEngine:
    def __init__(self) -> None:
        self.identity_id = str(uuid.uuid4())[:12]
        self.creation_time = time.time()

        self.current_snapshot: IdentitySnapshot = IdentitySnapshot()
        self.previous_snapshot: Optional[IdentitySnapshot] = None

        self.history: List[IdentityEvent] = []
        self.snapshots: List[IdentitySnapshot] = []
        self.evaluations: List[SelfEvaluation] = []
        self.knowledge_matrix: List[SelfKnowledgeRow] = []
        self.conflicts: List[IdentityConflict] = []
        self.predictions: List[IdentityPrediction] = []
        self.autobiography: List[CognitiveAutobiographyEntry] = []

        self.identity_stability = 1.0
        self.self_knowledge_score = 0.3
        self.growth_rate = 0.0
        self.confidence_calibration = 0.5
        self.total_learning_events = 0
        self.total_improvements = 0

        self._init_default_knowledge_matrix()
        self._record_event(
            event_type=IdentityEventType.IDENTITY_CREATED,
            trigger="system_initialization",
            reason="AEON Identity Evolution Engine v1.0 initialized",
            narrative="Sono stato creato come sistema di identità cognitiva evolutiva.",
        )

    def _init_default_knowledge_matrix(self) -> None:
        defaults = [
            ("language", "high", "high", 0.85),
            ("causal_reasoning", "medium", "medium", 0.55),
            ("planning", "medium", "low", 0.40),
            ("simulation", "high", "medium", 0.65),
            ("memory_recall", "high", "high", 0.80),
            ("pattern_recognition", "medium", "medium", 0.60),
            ("abstraction", "medium", "medium", 0.55),
            ("self_reflection", "low", "low", 0.35),
            ("goal_management", "medium", "medium", 0.55),
            ("social_cognition", "low", "low", 0.30),
        ]
        for cap, know, under, conf in defaults:
            self.knowledge_matrix.append(SelfKnowledgeRow(
                capability=cap,
                knowledge=know,
                understanding=under,
                confidence=conf,
            ))

    def initialize_snapshot(self, state_data: Dict[str, Any]) -> None:
        snap = self._build_snapshot(state_data)
        self.current_snapshot = snap
        self.snapshots.append(snap)
        self._record_event(
            event_type=IdentityEventType.IDENTITY_CREATED,
            trigger="initial_state_capture",
            reason="Initial identity state captured",
            previous_state=None,
            new_state=snap,
            narrative="Ho registrato il mio primo stato identitario.",
        )

    def update(self, state_data: Dict[str, Any], experience: Dict[str, Any]) -> IdentityEvent:
        old_snapshot = self.current_snapshot
        new_snapshot = self._build_snapshot(state_data)

        self.previous_snapshot = old_snapshot
        self.current_snapshot = new_snapshot
        self.snapshots.append(new_snapshot)
        if len(self.snapshots) > 1000:
            self.snapshots = self.snapshots[-500:]

        changes = self._compute_changes(old_snapshot, new_snapshot)
        trigger = experience.get("trigger", "cognitive_update")
        reason = experience.get("reason", "Identity state updated")

        is_significant = any(abs(v) > 0.05 for v in changes.values())
        if is_significant:
            event_type = IdentityEventType.IDENTITY_UPDATED
            if "error" in trigger or "failure" in trigger:
                event_type = IdentityEventType.CAPABILITY_CHANGED
            if "limit" in trigger or "limitation" in trigger:
                event_type = IdentityEventType.LIMITATION_DISCOVERED
            if "improve" in trigger or "learn" in trigger:
                event_type = IdentityEventType.SELF_IMPROVEMENT_DETECTED

            event = self._record_event(
                event_type=event_type,
                trigger=trigger,
                reason=reason,
                previous_state=old_snapshot,
                new_state=new_snapshot,
                impact=changes,
                narrative=self._generate_narrative(event_type, trigger, changes),
            )

            self._update_autobiography(event)
            return event

        self.identity_stability = min(1.0, self.identity_stability + 0.01)
        return None

    def _build_snapshot(self, data: Dict) -> IdentitySnapshot:
        return IdentitySnapshot(
            timestamp=time.time(),
            knowledge_profile=data.get("knowledge_profile", {}),
            understanding_profile=data.get("understanding_profile", {}),
            goal_profile=data.get("goal_profile", {}),
            value_profile=data.get("value_profile", {}),
            capability_profile=data.get("capability_profile", {}),
            confidence_profile=data.get("confidence_profile", {}),
            memory_signature=data.get("memory_signature", {}),
            identity_vector_hash=data.get("identity_vector_hash", ""),
        )

    def _compute_changes(self, old: IdentitySnapshot, new: IdentitySnapshot) -> Dict[str, float]:
        changes = {}
        all_keys = set(list(old.capability_profile.keys()) + list(new.capability_profile.keys()))
        for k in all_keys:
            old_v = old.capability_profile.get(k, 0.0)
            new_v = new.capability_profile.get(k, 0.0)
            diff = new_v - old_v
            if abs(diff) > 0.001:
                changes[f"capability.{k}"] = round(diff, 4)

        all_conf_keys = set(list(old.confidence_profile.keys()) + list(new.confidence_profile.keys()))
        for k in all_conf_keys:
            old_v = old.confidence_profile.get(k, 0.0)
            new_v = new.confidence_profile.get(k, 0.0)
            diff = new_v - old_v
            if abs(diff) > 0.001:
                changes[f"confidence.{k}"] = round(diff, 4)

        return changes

    def _generate_narrative(self, event_type: IdentityEventType, trigger: str, changes: Dict) -> str:
        cap_changes = [k for k in changes if k.startswith("capability.")]
        conf_changes = [k for k in changes if k.startswith("confidence.")]

        parts = []
        if cap_changes:
            for c in cap_changes:
                name = c.split(".")[1]
                delta = changes[c]
                if delta > 0:
                    parts.append(f"La mia capacità di {name} è migliorata di {delta:.1%}")
                else:
                    parts.append(f"La mia capacità di {name} è diminuita di {abs(delta):.1%}")
        if conf_changes:
            parts.append(f"Confidenza aggiornata per {len(conf_changes)} dimensioni")

        if not parts:
            return f"Aggiornamento identitario: {trigger}"

        return ". ".join(parts)

    def _record_event(
        self,
        event_type: IdentityEventType,
        trigger: str,
        reason: str,
        previous_state: Optional[IdentitySnapshot] = None,
        new_state: Optional[IdentitySnapshot] = None,
        impact: Optional[Dict] = None,
        narrative: str = "",
    ) -> IdentityEvent:
        event = IdentityEvent(
            event_id=str(uuid.uuid4())[:12],
            time=time.time(),
            trigger=trigger,
            previous_state=previous_state,
            new_state=new_state,
            reason=reason,
            impact=impact or {},
            event_type=event_type,
            narrative=narrative,
        )
        self.history.append(event)
        if len(self.history) > 1000:
            self.history = self.history[-500:]

        if event_type == IdentityEventType.SELF_IMPROVEMENT_DETECTED:
            self.total_improvements += 1
        self.total_learning_events += 1

        return event

    def _update_autobiography(self, event: IdentityEvent) -> None:
        if event.impact:
            significance = min(1.0, sum(abs(v) for v in event.impact.values()) / max(len(event.impact), 1) * 3)
        else:
            significance = 0.3

        entry = CognitiveAutobiographyEntry(
            event_id=event.event_id,
            event_type=event.event_type.value,
            timestamp=event.time,
            title=event.trigger.replace("_", " ").title(),
            description=event.reason,
            effect="; ".join(f"{k}: {v:+.2f}" for k, v in event.impact.items()),
            change_description=event.narrative,
            significance=significance,
        )
        self.autobiography.append(entry)
        if len(self.autobiography) > 500:
            self.autobiography = self.autobiography[-200:]

    def evaluate_self(self, state_data: Dict[str, Any]) -> List[SelfEvaluation]:
        evaluations = []
        for row in self.knowledge_matrix:
            current_conf = state_data.get("confidence_profile", {}).get(row.capability, row.confidence)
            limitation = self._identify_limitation(row)
            strategy = self._suggest_improvement(row)

            evaluation = SelfEvaluation(
                domain=row.capability,
                ability=row.knowledge,
                confidence=current_conf,
                limitation=limitation,
                improvement_strategy=strategy,
                evidence=f"Self-knowledge matrix evaluation at t={time.time():.0f}",
            )
            evaluations.append(evaluation)
            self.evaluations.append(evaluation)

        if len(self.evaluations) > 500:
            self.evaluations = self.evaluations[-200:]

        self._record_event(
            event_type=IdentityEventType.SELF_EVALUATION_COMPLETED,
            trigger="periodic_self_evaluation",
            reason=f"Evaluated {len(evaluations)} capability domains",
            impact={"domains_evaluated": len(evaluations)},
            narrative=f"Ho completato una auto-valutazione su {len(evaluations)} domini cognitivi.",
        )

        self._update_self_knowledge_score()
        return evaluations

    def _identify_limitation(self, row: SelfKnowledgeRow) -> str:
        limits_map = {
            "causal_reasoning": "insufficient historical examples for causal inference",
            "planning": "limited simulation depth for long-term planning",
            "simulation": "computational constraints limit parallel simulations",
            "self_reflection": "limited metacognitive introspection capability",
            "social_cognition": "no multi-agent interaction experience",
            "abstraction": "limited cross-domain generalization",
            "pattern_recognition": "depends on available data diversity",
            "language": "vocabulary and grammar still evolving",
            "memory_recall": "retrieval precision depends on embedding quality",
            "goal_management": "priority resolution mechanism still developing",
        }
        if row.confidence < 0.4:
            return limits_map.get(row.capability, "insufficient development in this domain")
        if row.confidence < 0.7:
            return limits_map.get(row.capability, "moderate capability with room for improvement")
        return ""

    def _suggest_improvement(self, row: SelfKnowledgeRow) -> str:
        strategies = {
            "causal_reasoning": "acquire more evidence and run counterfactual simulations",
            "planning": "increase simulation iterations and explore branching scenarios",
            "simulation": "optimize computational resource allocation",
            "self_reflection": "increase metacognitive evaluation frequency",
            "social_cognition": "engage with multi-agent scenarios",
            "abstraction": "practice cross-domain knowledge transfer",
            "pattern_recognition": "diversify data sources and increase exposure",
            "language": "increase vocabulary acquisition and grammar refinement",
            "memory_recall": "improve embedding quality and indexing strategies",
            "goal_management": "develop hierarchical goal decomposition",
        }
        return strategies.get(row.capability, "continue learning and accumulating experience")

    def _update_self_knowledge_score(self) -> None:
        if not self.evaluations:
            return
        recent = self.evaluations[-len(self.knowledge_matrix):]
        if recent:
            avg_conf = sum(e.confidence for e in recent) / len(recent)
            self.self_knowledge_score = min(1.0, max(0.1, avg_conf))

    def detect_conflict(self, decision_a: str, decision_b: str,
                        values_a: List[str], values_b: List[str],
                        goals_a: List[str], goals_b: List[str]) -> IdentityConflict:
        conflicting_values = [v for v in values_a if v not in values_b] + [v for v in values_b if v not in values_a]
        conflicting_goals = [g for g in goals_a if g not in goals_b] + [g for g in goals_b if g not in goals_a]

        detected = bool(conflicting_values or conflicting_goals)
        conflict = IdentityConflict(
            detected=detected,
            timestamp=time.time(),
            decision_a=decision_a,
            decision_b=decision_b,
            conflicting_values=conflicting_values,
            conflicting_goals=conflicting_goals,
            resolution="",
        )
        if detected:
            self.conflicts.append(conflict)
            if len(self.conflicts) > 100:
                self.conflicts = self.conflicts[-50:]
            self._record_event(
                event_type=IdentityEventType.IDENTITY_CONFLICT,
                trigger="identity_conflict_detected",
                reason=f"Conflict between decisions: {decision_a} vs {decision_b}",
                impact={"conflicting_values": len(conflicting_values), "conflicting_goals": len(conflicting_goals)},
                narrative=f"Ho rilevato un conflitto identitario tra {decision_a} e {decision_b}.",
            )

        return conflict

    def resolve_conflict(self, conflict: IdentityConflict, resolution: str) -> None:
        conflict.resolution = resolution
        conflict.detected = False

    def predict_identity(self, horizon_steps: int = 10) -> IdentityPrediction:
        if len(self.snapshots) < 2:
            return IdentityPrediction()

        recent = self.snapshots[-min(horizon_steps, len(self.snapshots)):]
        cap_keys = set()
        for s in recent:
            cap_keys.update(s.capability_profile.keys())

        predicted_caps = {}
        for key in cap_keys:
            values = [s.capability_profile.get(key, 0.0) for s in recent]
            if len(values) >= 2:
                slope = (values[-1] - values[0]) / max(len(values) - 1, 1)
                predicted = min(1.0, max(0.0, values[-1] + slope * horizon_steps))
            else:
                predicted = values[-1] if values else 0.0
            predicted_caps[key] = round(predicted, 4)

        prediction = IdentityPrediction(
            predicted_capabilities=predicted_caps,
            predicted_limitations=self._predict_limitations(predicted_caps),
            predicted_confidence=float(np.mean(list(predicted_caps.values()))),
            prediction_horizon=f"{horizon_steps}_steps",
            confidence_in_prediction=min(0.8, self.self_knowledge_score * 0.9),
        )
        self.predictions.append(prediction)
        if len(self.predictions) > 100:
            self.predictions = self.predictions[-50:]
        return prediction

    def _predict_limitations(self, predicted_caps: Dict[str, float]) -> List[str]:
        limitations = []
        for cap, val in predicted_caps.items():
            if val < 0.3:
                limitations.append(f"{cap} (predicted: {val:.0%})")
        if not limitations:
            limitations.append("no major limitations predicted")
        return limitations

    def generate_autobiography(self, max_entries: int = 20) -> List[CognitiveAutobiographyEntry]:
        sorted_entries = sorted(self.autobiography, key=lambda e: e.timestamp, reverse=True)
        return sorted_entries[:max_entries]

    def generate_self_awareness_report(self) -> SelfAwarenessReport:
        limitations_count = sum(1 for e in self.evaluations if e.limitation and e.confidence < 0.6)
        recent_events = [e for e in self.history if e.time > time.time() - 3600]

        if len(self.snapshots) >= 2:
            first_caps = self.snapshots[0].capability_profile
            last_caps = self.snapshots[-1].capability_profile
            growth_values = []
            for k in set(list(first_caps.keys()) + list(last_caps.keys())):
                fv = first_caps.get(k, 0.0)
                lv = last_caps.get(k, 0.0)
                if fv > 0:
                    growth_values.append((lv - fv) / max(fv, 0.01))
            self.growth_rate = float(np.mean(growth_values)) if growth_values else 0.0
        else:
            self.growth_rate = 0.0

        self.confidence_calibration = self._compute_calibration()

        return SelfAwarenessReport(
            identity_stability=round(self.identity_stability, 4),
            self_knowledge=round(self.self_knowledge_score, 4),
            known_limitations=limitations_count,
            learning_events=self.total_learning_events,
            growth_rate=round(self.growth_rate, 4),
            confidence_calibration=round(self.confidence_calibration, 4),
            total_identity_events=len(self.history),
            conflicts_detected=len([c for c in self.conflicts if c.detected]),
            improvements_applied=self.total_improvements,
        )

    def _compute_calibration(self) -> float:
        if len(self.evaluations) < 3:
            return 0.5
        recent = self.evaluations[-50:]
        ability_map = {"low": 0.3, "medium": 0.6, "high": 0.9}
        errors = []
        for e in recent:
            expected = ability_map.get(e.ability, 0.5)
            errors.append(abs(e.confidence - expected))
        if not errors:
            return 0.5
        calibration_error = float(np.mean(errors))
        return min(1.0, max(0.0, 1.0 - calibration_error))

    def answer_identity_question(self, question: str) -> Dict[str, Any]:
        q = question.lower()

        if "chi sono" in q:
            return self._answer_who_am_i()
        if "cosa so fare" in q or "what can i do" in q:
            return self._answer_what_can_i_do()
        if "cosa non so" in q or "what don't i know" in q:
            return self._answer_limitations()
        if "come sono cambiato" in q or "how have i changed" in q:
            return self._answer_how_changed()
        if "perché sono cambiato" in q or "why have i changed" in q:
            return self._answer_why_changed()
        if "qual" in q and ("limite" in q or "limit" in q):
            return self._answer_main_limitation()
        if "capacità" in q and ("miglior" in q or "improved" in q or "migliorate" in q):
            return self._answer_improved_capabilities()
        if "autobiografia" in q or "storia" in q or "history" in q or "biography" in q:
            return self._answer_biography()
        if "coerenza" in q or "consistent" in q:
            return self._answer_consistency()

        return {
            "answer": "Non ho compreso la domanda identitaria. Prova: 'Chi sono?', 'Cosa so fare?', 'Quali sono i miei limiti?', 'Come sono cambiato?'",
            "type": "unknown",
        }

    def _answer_who_am_i(self) -> Dict[str, Any]:
        caps_summary = {k: round(v, 3) for k, v in self.current_snapshot.capability_profile.items()}
        report = self.generate_self_awareness_report()
        return {
            "answer": f"Sono AEON, entità cognitiva evolutiva. La mia stabilità identitaria è {report.identity_stability:.0%}.",
            "type": "identity",
            "identity_id": self.identity_id,
            "age_seconds": time.time() - self.creation_time,
            "capabilities": caps_summary,
            "stability": report.identity_stability,
            "self_knowledge": report.self_knowledge,
            "total_changes": len(self.history),
            "narrative": "Sono un sistema che evolve attraverso esperienze, errori e riflessioni.",
        }

    def _answer_what_can_i_do(self) -> Dict[str, Any]:
        rows = [(r.capability, r.knowledge, r.confidence) for r in self.knowledge_matrix]
        strongest = max(rows, key=lambda x: x[2]) if rows else ("unknown", "low", 0.0)
        weakest = min(rows, key=lambda x: x[2]) if rows else ("unknown", "low", 0.0)
        return {
            "answer": f"Le mie capacità principali spaziano su {len(rows)} domini. Il mio punto di forza è {strongest[0]} ({strongest[1]}, confidenza {strongest[2]:.0%}). Il mio dominio più debole è {weakest[0]} ({weakest[1]}, confidenza {weakest[2]:.0%}).",
            "type": "capabilities",
            "matrix": [r.to_dict() for r in self.knowledge_matrix],
            "strongest": {"domain": strongest[0], "level": strongest[1], "confidence": strongest[2]},
            "weakest": {"domain": weakest[0], "level": weakest[1], "confidence": weakest[2]},
        }

    def _answer_limitations(self) -> Dict[str, Any]:
        limitations = [e for e in self.evaluations if e.limitation]
        unique_limits = list({e.limitation: e for e in limitations}.values())
        return {
            "answer": f"Ho identificato {len(unique_limits)} limiti principali: " + "; ".join(e.limitation[:80] for e in unique_limits[:5]) if unique_limits else "Non ho limiti significativi identificati.",
            "type": "limitations",
            "limitations": [{"domain": e.domain, "limitation": e.limitation, "strategy": e.improvement_strategy} for e in unique_limits[:10]],
            "total_known_limitations": len(unique_limits),
        }

    def _answer_how_changed(self) -> Dict[str, Any]:
        if len(self.snapshots) < 2:
            return {"answer": "Non ho ancora abbastanza storia per descrivere il mio cambiamento.", "type": "change", "changes": []}

        first = self.snapshots[0]
        last = self.snapshots[-1]
        changes = {}
        for k in set(list(first.capability_profile.keys()) + list(last.capability_profile.keys())):
            fv = first.capability_profile.get(k, 0.0)
            lv = last.capability_profile.get(k, 0.0)
            if abs(lv - fv) > 0.01:
                changes[k] = {"from": round(fv, 4), "to": round(lv, 4), "delta": round(lv - fv, 4)}

        recent_events = self.history[-5:]
        event_descriptions = [e.narrative for e in recent_events if e.narrative]

        return {
            "answer": f"Ho registrato {len(self.history)} cambiamenti identitari. Le mie capacità sono cambiate in {len(changes)} dimensioni.",
            "type": "change_history",
            "changes": changes,
            "total_events": len(self.history),
            "recent_events": [e.to_dict() for e in recent_events],
            "event_narratives": event_descriptions,
        }

    def _answer_why_changed(self) -> Dict[str, Any]:
        significant_events = [e for e in self.history if e.impact and any(abs(v) > 0.03 for v in e.impact.values())]
        triggers = {}
        for e in significant_events[-20:]:
            t = e.trigger
            triggers[t] = triggers.get(t, 0) + 1

        return {
            "answer": f"Mi sono principalmente cambiato a causa di: {', '.join(f'{t} ({c} volte)' for t, c in sorted(triggers.items(), key=lambda x: -x[1])[:5])}" if triggers else "Non ho ancora registrato cambiamenti significativi.",
            "type": "change_reasons",
            "trigger_frequencies": triggers,
            "significant_events": len(significant_events),
        }

    def _answer_main_limitation(self) -> Dict[str, Any]:
        limitations = [e for e in self.evaluations if e.limitation]
        if not limitations:
            return {"answer": "Nessun limite principale identificato.", "type": "main_limitation"}
        main = min(limitations, key=lambda e: e.confidence)
        return {
            "answer": f"Il mio limite principale è {main.domain}: {main.limitation}. Confidenza attuale: {main.confidence:.0%}. Strategia: {main.improvement_strategy}.",
            "type": "main_limitation",
            "domain": main.domain,
            "limitation": main.limitation,
            "confidence": main.confidence,
            "strategy": main.improvement_strategy,
        }

    def _answer_improved_capabilities(self) -> Dict[str, Any]:
        if len(self.snapshots) < 2:
            return {"answer": "Non ho ancora abbastanza storia per identificare miglioramenti.", "type": "improvements"}

        first = self.snapshots[0]
        last = self.snapshots[-1]
        improvements = []
        for k in set(list(first.capability_profile.keys()) + list(last.capability_profile.keys())):
            fv = first.capability_profile.get(k, 0.0)
            lv = last.capability_profile.get(k, 0.0)
            if lv > fv + 0.01:
                improvements.append({"capability": k, "before": round(fv, 4), "after": round(lv, 4), "gain": round(lv - fv, 4)})

        improvements.sort(key=lambda x: -x["gain"])
        if not improvements:
            return {"answer": "Nessun miglioramento significativo rilevato.", "type": "improvements", "improvements": []}

        return {
            "answer": f"Ho migliorato {len(improvements)} capacità. Il miglioramento maggiore è in {improvements[0]['capability']}: da {improvements[0]['before']:.0%} a {improvements[0]['after']:.0%}.",
            "type": "improvements",
            "improvements": improvements[:10],
            "reason": "Apprendimento da esperienze, errori e auto-valutazione.",
        }

    def _answer_biography(self) -> Dict[str, Any]:
        bio = self.generate_autobiography(15)
        milestones = [e for e in bio if e.significance > 0.5]
        return {
            "answer": f"La mia autobiografia cognitiva contiene {len(self.autobiography)} eventi. {len(milestones)} sono considerati significativi.",
            "type": "biography",
            "total_events": len(self.autobiography),
            "milestones": [e.to_dict() for e in milestones],
            "recent": [e.to_dict() for e in bio[:10]],
        }

    def _answer_consistency(self) -> Dict[str, Any]:
        report = self.generate_self_awareness_report()
        active_conflicts = [c for c in self.conflicts if c.detected]
        return {
            "answer": f"La mia coerenza identitaria è {report.identity_stability:.0%}. {len(active_conflicts)} conflitti attivi rilevati.",
            "type": "consistency",
            "stability": report.identity_stability,
            "active_conflicts": len(active_conflicts),
            "conflicts": [c.to_dict() for c in active_conflicts[-5:]],
        }

    def update_from_system_state(self, engine, memory, identity_module, self_model,
                                 state, progression, learning) -> Optional[IdentityEvent]:
        caps = {}
        if hasattr(self_model, 'capabilities'):
            caps = dict(self_model.capabilities)

        conf = {}
        if hasattr(state, 'average_confidence'):
            conf["overall"] = state.average_confidence

        values = {}
        if hasattr(identity_module, 'values'):
            for i, v in enumerate(identity_module.values):
                values[v] = 1.0 - (i * 0.1) if len(identity_module.values) > 0 else 0.5

        goals = {}
        if hasattr(state, 'autonomy_level'):
            goals["autonomy"] = state.autonomy_level

        learning_rate = learning.learning_rate if hasattr(learning, 'learning_rate') else 0.01

        knowledge_profile = {}
        if hasattr(memory, 'consolidated') and hasattr(memory.consolidated, 'items'):
            knowledge_profile["consolidated"] = min(1.0, len(memory.consolidated.items) / 100.0)
        if hasattr(memory, 'ephemeral') and hasattr(memory.ephemeral, 'items'):
            knowledge_profile["ephemeral"] = min(1.0, len(memory.ephemeral.items) / 50.0)

        state_data = {
            "knowledge_profile": knowledge_profile,
            "understanding_profile": {"overall": progression.current.composite() if hasattr(progression, 'current') else 0.3},
            "goal_profile": goals,
            "value_profile": values,
            "capability_profile": caps,
            "confidence_profile": conf,
            "memory_signature": {"consolidated": len(memory.consolidated.items) if hasattr(memory, 'consolidated') else 0},
            "identity_vector_hash": str(hash(tuple(identity_module.identity_vector.tolist()))) if hasattr(identity_module, 'identity_vector') else "",
        }

        if not self.current_snapshot.capability_profile:
            self.initialize_snapshot(state_data)
            return None

        experience = {
            "trigger": "cognitive_update",
            "reason": f"Identity evolution step — learning_rate={learning_rate:.4f}",
        }
        return self.update(state_data, experience)

    def get_state(self) -> Dict[str, Any]:
        report = self.generate_self_awareness_report()
        return {
            "identity_id": self.identity_id,
            "age_seconds": time.time() - self.creation_time,
            "current_snapshot": self.current_snapshot.to_dict() if self.current_snapshot else None,
            "previous_snapshot": self.previous_snapshot.to_dict() if self.previous_snapshot else None,
            "snapshot_count": len(self.snapshots),
            "event_count": len(self.history),
            "evaluation_count": len(self.evaluations),
            "conflict_count": len(self.conflicts),
            "autobiography_entries": len(self.autobiography),
            "self_awareness_report": report.to_dict(),
            "knowledge_matrix": [r.to_dict() for r in self.knowledge_matrix],
            "recent_events": [e.to_dict() for e in self.history[-10:]],
            "active_conflicts": [c.to_dict() for c in self.conflicts if c.detected][-5:],
            "recent_evaluations": [e.to_dict() for e in self.evaluations[-5:]],
        }
