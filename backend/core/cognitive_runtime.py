from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from core.dcf.accf.cognitive_event_bus import ACCFEventBus
from core.dcf.accf.models import EventPriority
from core.error_handling import log_silent_error
from core.event_bus import EventBus
from core.internal_thought_engine import InternalThought, InternalThoughtEngine
from models.state import CognitiveCycleState, SleepMode

log = logging.getLogger("aeon.runtime")

# Liveness heartbeat: keeps the passive Neural Observatory fed with at least a
# periodic system.tick so observability UIs are never stuck on a silent bus
# when the engine is idle. Excluded from cognitive metrics by the frontend.
_HEARTBEAT_INTERVAL = 2.5

# The cognitive tick: scheduler, neural bus, event bus, internal thoughts. The
# sleep-mode cycle keeps its own 30 s period.
_COGNITIVE_TICK_INTERVAL = 2.0
_AWAKE_THOUGHTS_KEPT = 200


class RuntimePhase(Enum):
    BOOT = "boot"
    COLD = "cold"
    WARM = "warm"
    ACTIVE = "active"
    STEADY = "steady"


class CognitiveRuntime:
    def __init__(self, embed_fn: Optional[Callable] = None) -> None:
        self.state = CognitiveCycleState()
        self.phase = RuntimePhase.BOOT
        self._embed_fn = embed_fn or (lambda x: np.zeros(64))
        self._start_time: float = time.time()
        self._cycle_interval: float = 30.0
        self._cycle_tick: float = 0.0

        self._scheduler = None
        self._message_bus = None
        self._thought_engine = None
        self._engine_ref = None
        self._memory_ref = None
        self._meta_ref = None
        self._goal_manager_ref = None
        self._curiosity_ref = None
        self._reflection_ref = None
        self._autonomy_ref = None
        self._evaluator_ref = None
        self._identity_ref = None
        self._world_model_ref = None
        self._stability_ref = None
        self._coherence_ref = None
        self._event_bus_ref: Optional[EventBus] = None
        self._accf_thinking = None
        self._accf_telling = None
        self._accf_bus: Optional[ACCFEventBus] = None
        self._experience_replay = None
        self._meta_learning = None
        self._self_organization = None
        self._concept_emergence = None
        self._cmc_ref = None
        self._learning_cycle_count = 0
        self._acos_ref = None

        self._tasks: List[asyncio.Task] = []
        self._running: bool = False
        self._persist_callback: Optional[Callable] = None
        self._last_heartbeat: float = 0.0

        self.cognitive_ticks: int = 0
        # Kept apart from the InternalThoughtEngine bound below: the report
        # "cosa hai appreso" renders that engine's thoughts, and a timer must not
        # change what an answer says.
        self.awake_thoughts: deque = deque(maxlen=_AWAKE_THOUGHTS_KEPT)
        self._awake_thought_engine: Optional[InternalThoughtEngine] = None
        self.last_plasticity: Dict[str, Any] = {}
        self.last_change: Dict[str, Any] = {}
        self.last_birth: Optional[Dict[str, Any]] = None
        self._coherence_inputs: Optional[Callable[[], Dict[str, Any]]] = None
        self._budget_ref = None

    def bind_modules(self, scheduler, message_bus, thought_engine,
                     engine, memory, meta_network,
                     goal_manager, curiosity, reflection,
                     autonomy, evaluator, identity,
                     world_model, stability, coherence,
                     semantic_graph=None, language_cognition=None,
                     language_generator=None, language_learning=None,
                     internal_language=None, concept_formation=None,
                     reality_alignment=None,
                     neural_specialization=None,
                     neural_plasticity=None,
                     language_acquisition=None,
                     concept_space=None,
                     internal_representation=None,
                     multilingual_mapper=None,
                     semantic_language_engine=None,
                      language_evolution_state=None,
                      event_bus=None,
                       accf_thinking=None,
                       accf_telling=None,
                       accf_bus=None,
                       experience_replay=None,
                       meta_learning=None,
                       self_organization=None,
                       concept_emergence=None,
                       cmc=None) -> None:
        self._scheduler = scheduler
        self._message_bus = message_bus
        self._thought_engine = thought_engine
        self._engine_ref = engine
        self._memory_ref = memory
        self._meta_ref = meta_network
        self._goal_manager_ref = goal_manager
        self._curiosity_ref = curiosity
        self._reflection_ref = reflection
        self._autonomy_ref = autonomy
        self._evaluator_ref = evaluator
        self._identity_ref = identity
        self._world_model_ref = world_model
        self._stability_ref = stability
        self._coherence_ref = coherence
        self._semantic_graph = semantic_graph
        self._language_cognition = language_cognition
        self._language_generator = language_generator
        self._language_learning = language_learning
        self._internal_language = internal_language
        self._concept_formation = concept_formation
        self._reality_alignment = reality_alignment
        self._neural_specialization = neural_specialization
        self._neural_plasticity = neural_plasticity
        self._language_acquisition = language_acquisition
        self._concept_space = concept_space
        self._internal_representation = internal_representation
        self._multilingual_mapper = multilingual_mapper
        self._semantic_language_engine = semantic_language_engine
        self._language_evolution_state = language_evolution_state
        self._event_bus_ref = event_bus
        self._accf_thinking = accf_thinking
        self._accf_telling = accf_telling
        self._accf_bus = accf_bus
        self._experience_replay = experience_replay
        self._meta_learning = meta_learning
        self._self_organization = self_organization
        self._concept_emergence = concept_emergence
        self._cmc_ref = cmc
        self._cognitive_cycle_ref = None
        self._curiosity_idle_budget = {
            "max_questions_per_cycle": 2,
            "max_cycles_between_curiosity": 3,
            "last_curiosity_cycle": 0.0,
        }

    def bind_acos(self, acos) -> None:
        self._acos_ref = acos

    def bind_cognitive_cycle(self, cognitive_cycle: Any = None) -> None:
        self._cognitive_cycle_ref = cognitive_cycle

    def set_persist_callback(self, callback: Callable) -> None:
        self._persist_callback = callback

    def bind_evolution_inputs(self, coherence_inputs: Callable[[], Dict[str, Any]],
                              budget: Any = None) -> None:
        self._coherence_inputs = coherence_inputs
        self._budget_ref = budget

    def _budget_fraction(self) -> float:
        budget = self._budget_ref
        total = float(getattr(budget, "total_budget", 0.0) or 0.0)
        if total <= 0:
            return 1.0
        return float(np.clip(float(budget.available) / total, 0.0, 1.0))

    # ── ACCF Bridge: cognitive_runtime → ACCF Thinking/Telling engines ──

    def _bridge_reflection_to_thinking(self, error_trend: list, doubt_trend: list,
                                       goals_data: list) -> None:
        if not self._accf_thinking:
            return
        try:
            avg_err = float(np.mean(error_trend[-5:])) if error_trend else 0.0
            avg_conf = 1.0 - avg_err
            goal_summary = "; ".join(
                f"{g['type']}({g['progress']:.0%})" for g in goals_data[:5]
            ) if goals_data else "no active goals"
            self._accf_thinking.add_reflection(
                content=f"Cycle reflection: avg_error={avg_err:.3f}, "
                        f"goals=[{goal_summary}]",
                confidence=avg_conf,
                priority=EventPriority.MEDIUM,
            )
            # ── error trend analysis ──
            if len(error_trend) >= 3:
                recent_err = error_trend[-3:]
                trend_dir = "improving" if recent_err[-1] < recent_err[0] else "worsening"
                self._accf_thinking.add_reflection(
                    content=f"Error trend: {trend_dir} "
                            f"({recent_err[0]:.3f} → {recent_err[-1]:.3f})",
                    confidence=avg_conf,
                    priority=EventPriority.MEDIUM,
                )
            # ── doubt analysis ──
            if doubt_trend:
                avg_doubt = float(np.mean(doubt_trend[-5:]))
                if avg_doubt > 0.5:
                    self._accf_thinking.add_hypothesis(
                        content=f"High doubt ({avg_doubt:.3f}) — "
                                f"knowledge representations may be uncertain",
                        confidence=1.0 - avg_doubt,
                    )
            # ── error-driven hypotheses ──
            if avg_err > 0.6:
                self._accf_thinking.add_hypothesis(
                        content=f"High error rate ({avg_err:.3f}) suggests "
                                f"neural network requires rebalancing",
                        confidence=0.5,
                    )
            if avg_err > 0.4 and avg_err <= 0.6:
                self._accf_thinking.add_hypothesis(
                    content=f"Moderate error ({avg_err:.3f}) — "
                            f"consider increasing learning rate",
                    confidence=0.6,
                )
            # ── goal-driven curiosities ──
            if len(goals_data) > 0:
                stalled = [g for g in goals_data if g["progress"] < 0.1]
                if stalled:
                    self._accf_thinking.add_curiosity(
                        question=f"{len(stalled)} goals with <10% progress — "
                                 f"are objectives misaligned?",
                        description=f"Stalled: {[g['type'] for g in stalled[:3]]}",
                        priority=EventPriority.HIGH,
                    )
                high_progress = [g for g in goals_data if g["progress"] > 0.7]
                if high_progress:
                    self._accf_thinking.add_reflection(
                        content=f"{len(high_progress)} goals near completion "
                                f"({', '.join(g['type'] for g in high_progress[:3])})",
                        confidence=0.8,
                        priority=EventPriority.LOW,
                    )
            # ── neuron health reflection ──
            if self._engine_ref:
                neurons = self._engine_ref.neurons
                active_count = sum(1 for n in neurons.values() if n.activation_count > 0)
                total = len(neurons)
                if total > 0:
                    activity_ratio = active_count / total
                    self._accf_thinking.add_reflection(
                        content=f"Neural health: {active_count}/{total} neurons "
                                f"active ({activity_ratio:.0%})",
                        confidence=activity_ratio,
                        priority=EventPriority.LOW,
                    )
        except Exception:
            log.debug("ACCF bridge reflection→thinking failed", exc_info=True)

    def _bridge_learning_to_telling(self, thoughts_count: int,
                                    curiosity_score: float) -> None:
        if not self._accf_telling:
            return
        try:
            if thoughts_count > 0:
                self._accf_telling.add_learning(
                    concept="background_learning_cycle",
                    description=f"Generated {thoughts_count} internal thoughts "
                                f"(curiosity={curiosity_score:.3f})",
                    accuracy_after=curiosity_score,
                    module="cognitive_runtime",
                )
            # ── curiosity-driven discoveries ──
            if curiosity_score > 0.7:
                self._accf_telling.add_discovery(
                    content=f"High curiosity ({curiosity_score:.3f}) — "
                            f"knowledge gaps detected in background learning",
                    confidence=curiosity_score,
                    source_module="cognitive_runtime",
                )
            # ── thought quality analysis ──
            if thoughts_count > 3:
                self._accf_telling.add_learning(
                    concept="thought_generation",
                    description=f"Rich thought stream: {thoughts_count} thoughts "
                                f"generated, curiosity driving exploration",
                    accuracy_after=min(1.0, curiosity_score * 1.2),
                    module="cognitive_runtime",
                )
            # ── memory consolidation learning ──
            if self._memory_ref:
                consolidated_count = len(self._memory_ref.consolidated.items)
                ephemeral_count = len(self._memory_ref.ephemeral.items)
                if consolidated_count > 0:
                    ratio = consolidated_count / max(1, consolidated_count + ephemeral_count)
                    self._accf_telling.add_learning(
                        concept="memory_consolidation",
                        description=f"Consolidated: {consolidated_count}, "
                                    f"Ephemeral: {ephemeral_count} "
                                    f"({ratio:.0%} consolidated)",
                        accuracy_after=ratio,
                        module="cognitive_runtime",
                    )
            # ── internal language thought ──
            if self._internal_language and self.state.last_internal_thought:
                thought = self.state.last_internal_thought
                if thought:
                    self._accf_telling.add_discovery(
                        content=f"Internal monologue: {str(thought)[:120]}",
                        confidence=0.4,
                        source_module="internal_language",
                    )
        except Exception:
            log.debug("ACCF bridge learning→telling failed", exc_info=True)

    def _bridge_evolution_to_thinking(self, change: float, stress: float,
                                      performance: float) -> None:
        if not self._accf_thinking:
            return
        try:
            # ── always produce a monitoring experiment ──
            self._accf_thinking.add_experiment(
                name=f"evolution_monitor_p{performance:.0%}",
                description=f"change={change:.3f}, stress={stress:.3f}, "
                            f"perf={performance:.3f}",
                hypothesis="Network topology adapts to environmental demand",
            )
            # ── high change → triggered evolution ──
            if change > 0.3:
                self._accf_thinking.add_experiment(
                    name="auto_evolution_triggered",
                    description=f"Change ({change:.3f}) exceeded threshold — "
                                f"evolving network topology",
                    hypothesis="High change rate triggers autonomous evolution",
                )
                self._accf_thinking.add_reflection(
                    content=f"Evolution triggered: change={change:.3f}, "
                            f"stress={stress:.3f}",
                    confidence=min(1.0, change),
                    priority=EventPriority.HIGH,
                )
            # ── stress analysis ──
            if stress > 0.5:
                self._accf_thinking.add_hypothesis(
                    content=f"High stress ({stress:.3f}) — "
                            f"system may need consolidation",
                    confidence=1.0 - stress,
                )
            # ── performance analysis ──
            if performance > 0.7:
                self._accf_thinking.add_reflection(
                    content=f"Strong performance ({performance:.0%}) — "
                            f"system operating well",
                    confidence=performance,
                    priority=EventPriority.LOW,
                )
            elif performance < 0.3:
                self._accf_thinking.add_hypothesis(
                    content=f"Low performance ({performance:.0%}) — "
                            f"consider strategy adjustment",
                    confidence=1.0 - performance,
                )
        except Exception:
            log.debug("ACCF bridge evolution→thinking failed", exc_info=True)

    def _bridge_tick_to_thinking(self, activated: int, memory_items: int,
                                 sleep_mode: str) -> None:
        if not self._accf_thinking or activated == 0:
            return
        try:
            total_neurons = len(self._engine_ref.neurons) if self._engine_ref else 0
            activation_ratio = activated / max(1, total_neurons)
            self._accf_thinking.add_reflection(
                content=f"Tick [{sleep_mode}]: {activated}/{total_neurons} neurons "
                        f"activated ({activation_ratio:.0%}), "
                        f"{memory_items} memory items processed",
                confidence=min(1.0, 0.3 + activation_ratio * 0.7),
                priority=EventPriority.LOW,
            )
            if activation_ratio > 0.5:
                self._accf_thinking.add_hypothesis(
                    content=f"High activation ({activation_ratio:.0%}) — "
                            f"network is in exploration mode",
                    confidence=activation_ratio,
                )
            if memory_items > 5:
                self._accf_thinking.add_curiosity(
                    question=f"Processing {memory_items} memory items — "
                             f"which will consolidate into long-term knowledge?",
                    description=f"Active memory consolidation during {sleep_mode}",
                    priority=EventPriority.LOW,
                )
        except Exception:
            log.debug("ACCF bridge tick→thinking failed", exc_info=True)

    def _bridge_tick_to_telling(self, activated: int, concepts_recorded: int) -> None:
        if not self._accf_telling or activated == 0:
            return
        try:
            self._accf_telling.add_learning(
                concept="neural_activation_cycle",
                description=f"Activated {activated} neurons, "
                            f"recorded {concepts_recorded} local concepts",
                accuracy_after=min(1.0, activated / max(1, len(self._engine_ref.neurons))),
                module="cognitive_runtime",
            )
            if concepts_recorded > 0:
                self._accf_telling.add_discovery(
                    content=f"Formed {concepts_recorded} new concept associations "
                            f"during neural activation",
                    confidence=0.5,
                    source_module="cognitive_runtime",
                )
        except Exception:
            log.debug("ACCF bridge tick→telling failed", exc_info=True)

    def _publish(self, event_type: str, data: dict, source: str = "cognitive_runtime",
                 priority: EventPriority = EventPriority.MEDIUM) -> None:
        if self._event_bus_ref is not None:
            try:
                self._event_bus_ref.publish(event_type, data, source=source, priority=priority)
            except Exception as exc:
                log_silent_error("cognitive_runtime", "internal", exc=exc)

    def _publish_thoughts_to_orchestrator(self, thoughts: List[Any]) -> None:
        if not thoughts or not hasattr(self, "_cmc_ref") or self._cmc_ref is None:
            return
        try:
            for thought in thoughts[:3]:
                content = getattr(thought, "content", "")
                if not content:
                    continue
                confidence = float(getattr(thought, "confidence", 0.5) or 0.5)
                if hasattr(self._cmc_ref, "store"):
                    try:
                        self._cmc_ref.store(
                            content=content,
                            source="internal_thought",
                            importance=confidence,
                            metadata={
                                "thought_id": getattr(thought, "thought_id", ""),
                                "category": getattr(thought, "category", "reflection"),
                                "generated_by": "internal_thought_engine",
                            },
                        )
                    except Exception as exc:
                        log_silent_error("cognitive_runtime", "thought_store", exc=exc)
        except Exception:
            log.debug("Publishing thoughts to orchestrator failed", exc_info=True)

    def _concept_label(self, item: Any) -> str:
        label = getattr(item, "entity_type", "") or ""
        if not label:
            content = getattr(item, "content", "") or ""
            label = content[:40].strip() or ""
        return label.replace("\n", " ").strip()

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self.phase = RuntimePhase.COLD
        log.info("CognitiveRuntime starting in cold phase")
        self._tasks.append(asyncio.create_task(self._continuous_cycle()))
        self._tasks.append(asyncio.create_task(self._sleep_mode_manager()))
        self._tasks.append(asyncio.create_task(self._evolution_cycle()))
        self._tasks.append(asyncio.create_task(self._heartbeat_loop()))
        self._tasks.append(asyncio.create_task(self._cognitive_tick_loop()))
        for eng in (self._accf_thinking, self._accf_telling):
            if eng is not None:
                try:
                    await eng.start()
                except Exception:
                    log.debug("ACCF engine start failed", exc_info=True)

    async def stop(self) -> None:
        self._running = False
        for eng in (self._accf_thinking, self._accf_telling):
            if eng is not None:
                try:
                    await eng.stop()
                except Exception as exc:
                    log_silent_error("cognitive_runtime", "internal", exc=exc)
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        log.info("CognitiveRuntime stopped")

    async def _continuous_cycle(self) -> None:
        while self._running:
            start = time.time()
            try:
                await self._tick()
            except asyncio.CancelledError:
                break
            except Exception:
                log.exception("Runtime cycle error")
            elapsed = (time.time() - start) * 1000
            self.state.last_cycle_duration_ms = elapsed
            self.state.cycle_count += 1
            self.state.uptime_seconds = time.time() - self._start_time
            self.state.alive = True
            self.state.pending_messages = (
                self._message_bus.get_stats()["pending_inboxes"]
                if self._message_bus else 0
            )
            self._update_phase()
            await asyncio.sleep(max(0.1, self._cycle_interval - elapsed / 1000))

    async def _heartbeat_loop(self) -> None:
        """Publish a periodic system.tick so the observability layer always
        sees a live bus, independent of the slow cognitive cycle."""
        while self._running:
            await asyncio.sleep(_HEARTBEAT_INTERVAL)
            self._last_heartbeat = time.time()
            self._publish(
                "system.tick",
                {"ts": self._last_heartbeat, "source": "runtime_heartbeat"},
                priority=EventPriority.LOW,
            )

    async def _cognitive_tick_loop(self) -> None:
        while self._running:
            await asyncio.sleep(_COGNITIVE_TICK_INTERVAL)
            try:
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, self.run_cognitive_tick)
            except asyncio.CancelledError:
                break
            except Exception:
                log.exception("Cognitive tick error")

    def run_cognitive_tick(self) -> Dict[str, Any]:
        """One 2-second tick. Never writes to a neuron, a memory or the graph.

        The drive is one neuron's own state, taken in turn, which is spontaneous
        activity rather than a stimulus.
        """
        engine = self._engine_ref
        if engine is None or self._scheduler is None or not engine.neurons:
            return {}
        neurons = list(engine.neurons.values())
        self.cognitive_ticks += 1
        seed = neurons[self.cognitive_ticks % len(neurons)]
        cycle = self._scheduler.pulse(engine.neurons, np.array(seed.internal_state), top_k=8)

        by_type: Dict[str, int] = {}
        for nid in cycle.activated_ids:
            neuron = engine.neurons.get(nid)
            if neuron is not None:
                by_type[neuron.specialization] = by_type.get(neuron.specialization, 0) + 1
        dominant = sorted(by_type.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] if by_type else ""

        thought = InternalThought(
            thought_id=f"tick_{self.cognitive_ticks}",
            content=(
                f"Attivita' spontanea da un neurone {seed.specialization}: "
                f"{len(cycle.activated_ids)} attivi, prevale {dominant}, "
                f"{cycle.broadcasts_sent} messaggi"
            ),
            source="cognitive_tick",
            confidence=float(seed.confidence),
            category="self_evaluation",
        )
        self.awake_thoughts.append(thought)
        fresh = 1 + self._generate_awake_thoughts(engine)
        self.state.total_internal_thoughts += fresh

        if self._message_bus:
            self.state.total_broadcasts = self._message_bus.get_stats()["total_sent"]
        report = {
            "tick": self.cognitive_ticks,
            "activated": len(cycle.activated_ids),
            "messages": cycle.broadcasts_sent,
            "dominant_type": dominant,
            "thoughts": fresh,
        }
        self._publish("cognitive.tick", report, priority=EventPriority.LOW)
        return report

    def _generate_awake_thoughts(self, engine: Any) -> int:
        if self._curiosity_ref is None or self._memory_ref is None:
            return 0
        if self._awake_thought_engine is None:
            self._awake_thought_engine = InternalThoughtEngine(self._memory_ref, self._embed_fn)
        neurons = list(engine.neurons.values())
        gaps = [g.get("gap", "") for g in list(self._curiosity_ref.knowledge_gaps)[-5:]]
        errors = self._evaluator_ref.error_history[-5:] if self._evaluator_ref else []
        thoughts = self._awake_thought_engine.generate_thoughts(
            curiosity_score=float(self._curiosity_ref.curiosity_score),
            knowledge_gaps=[g for g in gaps if g],
            avg_confidence=float(np.mean([n.confidence for n in neurons])) if neurons else 0.0,
            error_rate=float(np.mean(errors)) if errors else 0.0,
            neuron_count=len(neurons),
        )
        self.awake_thoughts.extend(thoughts)
        return len(thoughts)

    def _update_phase(self) -> None:
        uptime = time.time() - self._start_time
        if uptime < 10:
            self.phase = RuntimePhase.BOOT
        elif uptime < 60:
            self.phase = RuntimePhase.COLD
        elif uptime < 300:
            self.phase = RuntimePhase.WARM
        elif uptime < 3600:
            self.phase = RuntimePhase.ACTIVE
        else:
            self.phase = RuntimePhase.STEADY

    async def _tick(self) -> None:
        if not all([self._scheduler, self._engine_ref, self._memory_ref]):
            return
        now = time.time()
        idle_signal = np.zeros(self._engine_ref.n_dims)
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._run_tick_sync, now, idle_signal)

    def _run_tick_sync(self, now: float, idle_signal: np.ndarray) -> None:
        if self.state.sleep_mode == SleepMode.ACTIVE:
            memory = self._memory_ref
            engine = self._engine_ref
            activated = 0
            concepts_recorded = 0
            if memory and engine:
                all_items = list(memory.consolidated.items.values())[:20]
                if not all_items:
                    all_items = memory.ephemeral.items[:10]
                for item in all_items[:3]:
                    input_signal = item.embedding
                    active_ids = engine._select_neurons(input_signal, top_k=6)
                    activated += len(active_ids)
                    for nid in active_ids:
                        neuron = engine.neurons.get(nid)
                        if neuron is not None:
                            neuron.activate(input_signal)
                            neuron.update_cycle()
                            neuron.adjust_connections_autonomously()
                            local_mem = self._scheduler.get_local_memory(nid)
                            if local_mem is not None:
                                concept = self._concept_label(item)
                                if concept:
                                    local_mem.record_concept(concept)
                                    concepts_recorded += 1
            else:
                cycle = self._scheduler.schedule_cycle(
                    self._engine_ref.neurons, idle_signal, top_k=8,
                )
                activated += len(cycle.activated_ids)
                for nid in cycle.activated_ids:
                    neuron = self._engine_ref.neurons.get(nid)
                    if neuron is not None:
                        neuron.update_cycle()
                        neuron.adjust_connections_autonomously()
            if activated:
                self._publish("cognitive.thought", {"neurons_activated": activated, "source": "internal_cycle"})
                self._bridge_tick_to_thinking(activated, len(all_items) if memory and engine else 0, self.state.sleep_mode.value)
                self._bridge_tick_to_telling(activated, concepts_recorded)

        elif self.state.sleep_mode == SleepMode.CONSOLIDATION:
            self._engine_ref._record_snapshot("consolidation_cycle")
            pruned = self._engine_ref.prune_weak_neurons()
            self.state.total_connections_pruned += pruned
            if pruned:
                self._publish("memory.consolidated", {"neurons_pruned": pruned})
            # ── ACCF: consolidation events ──
            if self._accf_thinking:
                try:
                    total_neurons = len(self._engine_ref.neurons)
                    self._accf_thinking.add_reflection(
                        content=f"Consolidation: pruned {pruned} weak neurons, "
                                f"{total_neurons} remaining",
                        confidence=0.7,
                        priority=EventPriority.LOW,
                    )
                except Exception as exc:
                    log_silent_error("cognitive_runtime", "internal", exc=exc)
            if self._accf_telling:
                try:
                    self._accf_telling.add_learning(
                        concept="memory_consolidation",
                        description=f"Pruned {pruned} weak neurons, "
                                    f"stable memory consolidated",
                        accuracy_after=0.7,
                        module="cognitive_runtime",
                    )
                except Exception as exc:
                    log_silent_error("cognitive_runtime", "internal", exc=exc)

        elif self.state.sleep_mode == SleepMode.REFLECTION:
            self._run_reflection_cycle(now)

        elif self.state.sleep_mode == SleepMode.LEARNING:
            self._run_learning_cycle(now)

        if self._message_bus:
            bus_stats = self._message_bus.get_stats()
            self.state.total_broadcasts = bus_stats["total_sent"]

        if self._meta_ref and self._evaluator_ref:
            error_trend = self._evaluator_ref.error_history
            doubt_trend = self._evaluator_ref.doubt_history
            real_error = float(np.mean(error_trend[-5:])) if error_trend else 0.0
            real_doubt = float(np.mean(doubt_trend[-5:])) if doubt_trend else 0.0
            stress = self._meta_ref.compute_stress(error_trend, question_rate=0.02)
            performance = 1.0 - np.mean(error_trend[-5:]) if len(error_trend) >= 5 else 0.5
            _change = self._meta_ref.compute_change(
                error=real_error, doubt=real_doubt, stress=stress,
                performance=performance, budget=self._budget_fraction(),
            )

        self._run_temporal_memory_step(now)

        if self._cognitive_cycle_ref is not None:
            try:
                self._cognitive_cycle_ref.step(
                    text=getattr(self.state, 'last_user_input', '') or '',
                    source="runtime_tick",
                    confidence=0.5,
                    external=False,
                )
            except Exception:
                log.debug("Cognitive cycle step failed", exc_info=True)

        self._run_curiosity_idle_cycle(now)

    def _run_reflection_cycle(self, now: float) -> None:
        if not all([self._reflection_ref, self._evaluator_ref, self._goal_manager_ref]):
            return
        error_trend = self._evaluator_ref.error_history
        doubt_trend = self._evaluator_ref.doubt_history
        goals_data = []
        if self._goal_manager_ref:
            goals_data = [
                {"id": g.id, "type": g.goal_type, "progress": g.progress, "priority": g.priority}
                for g in self._goal_manager_ref.goals if g.active
            ]
        if self._reflection_ref and self._engine_ref:
            engine_state = self._engine_ref.get_state() if hasattr(self._engine_ref, "get_state") else {}
            real_avg_conf = float(engine_state.get("avg_confidence", 0.5))
            real_autonomy = float(getattr(self._autonomy_ref, "autonomy_level", 0.5))
            self._reflection_ref.reflect(
                error_history=error_trend,
                doubt_history=doubt_trend,
                avg_confidence=real_avg_conf,
                neuron_count=len(self._engine_ref.neurons),
                connection_count=sum(len(n.connections) for n in self._engine_ref.neurons.values()),
                vocab_size=len(self._engine_ref.vocab) if hasattr(self._engine_ref, 'vocab') else 0,
                progression_composite=float(engine_state.get("avg_confidence", 0.5)),
                autonomy_level=real_autonomy,
                goals=goals_data,
            )
            self._publish("cognitive.evaluated", {
                "avg_error": float(np.mean(error_trend[-5:])) if error_trend else 0.0,
                "goal_count": len(goals_data),
            })
            self._bridge_reflection_to_thinking(error_trend, doubt_trend, goals_data)

    def _run_learning_cycle(self, now: float) -> None:
        self._learning_cycle_count += 1
        engine = self._engine_ref
        memory = self._memory_ref
        error_trend = self._evaluator_ref.error_history if self._evaluator_ref else []
        doubt_trend = self._evaluator_ref.doubt_history if self._evaluator_ref else []
        real_error = float(np.mean(error_trend[-5:])) if error_trend else 0.0
        real_doubt = float(np.mean(doubt_trend[-5:])) if doubt_trend else 0.0
        if engine and memory:
            items = list(memory.consolidated.items.values())[:10]
            if not items:
                items = memory.ephemeral.items[:5]
            for item in items:
                _processed = engine.process_question(item.embedding)
                engine.learn_from_experience(item.embedding, error=real_error, doubt=real_doubt)
            engine.prune_weak_neurons(threshold=0.005)
            engine._record_snapshot("background_learning")
        if self._curiosity_ref and engine:
            curiosity_score = self._curiosity_ref.curiosity_score
            gaps = [g["gap"] for g in self._curiosity_ref.knowledge_gaps[-5:]]
            engine_state = engine.get_state() if hasattr(engine, "get_state") else {}
            real_avg_conf = float(engine_state.get("avg_confidence", 0.5))
            thoughts = self._thought_engine.generate_thoughts(
                curiosity_score=curiosity_score,
                knowledge_gaps=gaps,
                avg_confidence=real_avg_conf,
                error_rate=real_error,
                neuron_count=len(engine.neurons),
            )
            self.state.total_internal_thoughts += len(thoughts)
            if thoughts:
                self._publish("cognitive.learned", {"thoughts": len(thoughts), "curiosity": curiosity_score})
                self._bridge_learning_to_telling(len(thoughts), curiosity_score)
                self._publish_thoughts_to_orchestrator(thoughts)
        if self._internal_language:
            thought = self._internal_language.think()
            self.state.last_internal_thought = thought

        # ── Autonomous learning components ──
        try:
            if self._experience_replay and self._learning_cycle_count % 5 == 0:
                self._experience_replay.replay(top_k=3)
                self._publish("cognitive.replay", {"cycle": self._learning_cycle_count})
        except Exception:
            log.debug("Experience replay failed in learning cycle")

        try:
            if self._concept_emergence and self._learning_cycle_count % 3 == 0 and self._concept_formation:
                self._concept_emergence.run_emergence_cycle(self._concept_formation)
                self._publish("cognitive.emergence", {"cycle": self._learning_cycle_count})
        except Exception:
            log.debug("Concept emergence failed in learning cycle")

        try:
            if self._self_organization and self._learning_cycle_count % 10 == 0:
                if engine:
                    analysis = self._self_organization.analyze(
                        engine.neurons, engine.neurons,
                        getattr(self._memory_ref, 'consolidated', None),
                    )
                    if analysis.get("should_modify", False):
                        proposal = self._self_organization.propose_change(analysis)
                        if proposal:
                            self._publish("cognitive.self_organization", {
                                "proposal": proposal.get("change_type", "unknown"),
                                "cycle": self._learning_cycle_count,
                            })
        except Exception:
            log.debug("Self-organization failed in learning cycle")

    async def _sleep_mode_manager(self) -> None:
        while self._running:
            await asyncio.sleep(30)
            try:
                old_mode = self.state.sleep_mode
                if self.state.sleep_mode == SleepMode.ACTIVE:
                    uptime = time.time() - self._start_time
                    if self._cycle_tick > 50:
                        self.state.sleep_mode = SleepMode.REFLECTION
                    elif uptime > 120 and np.random.random() < 0.3:
                        self.state.sleep_mode = SleepMode.CONSOLIDATION
                elif self.state.sleep_mode in (SleepMode.REFLECTION, SleepMode.CONSOLIDATION):
                    self.state.sleep_mode = SleepMode.LEARNING
                elif self.state.sleep_mode == SleepMode.LEARNING:
                    self.state.sleep_mode = SleepMode.ACTIVE
                    self._cycle_tick = 0
                if old_mode != self.state.sleep_mode:
                    self._publish("state.changed", {
                        "from": old_mode.value, "to": self.state.sleep_mode.value,
                        "phase": self.phase.value,
                    })
            except Exception:
                log.exception("Sleep mode manager error")

    async def _evolution_cycle(self) -> None:
        while self._running:
            await asyncio.sleep(60)
            try:
                if not all([self._meta_ref, self._evaluator_ref, self._engine_ref]):
                    continue
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(None, self._run_evolution_sync)
            except Exception:
                log.exception("Evolution cycle error")

    def _run_evolution_sync(self) -> None:
        if self._acos_ref is not None:
            try:
                self._acos_ref.run_diagnostics()
            except Exception:
                log.debug("ACOS diagnostics failed in evolution cycle")
        error_trend = self._evaluator_ref.error_history
        doubt_trend = self._evaluator_ref.doubt_history
        real_error = float(np.mean(error_trend[-10:])) if error_trend else 0.0
        real_doubt = float(np.mean(doubt_trend[-10:])) if doubt_trend else 0.0
        stress = self._meta_ref.compute_stress(error_trend, question_rate=0.02)
        performance = 1.0 - np.mean(error_trend[-10:]) if len(error_trend) >= 10 else 0.5
        change = self._meta_ref.compute_change(
            error=real_error, doubt=real_doubt, stress=stress,
            performance=performance, budget=self._budget_fraction(),
        )
        crossed = change > self._meta_ref.change_threshold
        self.last_change = {
            "value": float(change),
            "threshold": float(self._meta_ref.change_threshold),
            "crossed": bool(crossed),
            "error": real_error,
            "doubt": real_doubt,
            "stress": float(stress),
            "performance": float(performance),
            "budget": self._budget_fraction(),
        }
        if crossed:
            self._engine_ref._record_snapshot("auto_evolution")
            self._bridge_evolution_to_thinking(change, stress, performance)
        # C7: over the threshold a neuron is born from a pending experience.
        self.last_birth = None
        grow = getattr(self._engine_ref, "grow_on_change", None)
        if crossed and callable(grow):
            try:
                birth = grow(float(change), float(self._meta_ref.change_threshold))
            except Exception as exc:
                log.warning("background birth failed: %s", exc)
                birth = None
            self.last_birth = birth
            self.last_change["birth"] = birth
            if birth and birth.get("born"):
                self.state.total_neurons_born += 1
                self._publish("neuron.born", {
                    "neuron_id": birth["neuron_id"],
                    "connections": birth["connections"],
                    "change": birth["change"],
                    "threshold": birth["threshold"],
                    "novelty": birth["novelty"],
                    "cause": "change_threshold_crossed",
                })

        self.last_plasticity = self._engine_ref.decay_connections()
        self._update_coherence()

        if self._concept_formation:
            evolved = self._concept_formation.evolve_concepts(time.time())
            self.state.total_concepts_evolved += evolved
            if evolved:
                self._publish("concept.created", {"evolved": evolved, "total": len(self._concept_formation.concepts)})

            if self._memory_ref and self._engine_ref:
                for mitem in list(self._memory_ref.consolidated.get_all())[:3]:
                    emb = mitem.embedding if hasattr(mitem, 'embedding') else None
                    if emb is not None:
                        self._concept_formation.observe_experience(
                            embedding=emb,
                            source_id=mitem.id,
                            context=mitem.content[:100],
                        )

        if self._reality_alignment:
            wm_conf = 0.5
            if self._world_model_ref is not None and getattr(self._world_model_ref, "entities", None):
                rels = [e.reliability for e in self._world_model_ref.entities.values()]
                wm_conf = float(np.mean(rels)) if rels else 0.5
            concept_conf = 0.5
            if self._concept_formation and self._concept_formation.concepts:
                concept_conf = float(np.mean([
                    c.confidence for c in self._concept_formation.concepts.values()
                ]))
            error_trend = self._evaluator_ref.error_history if self._evaluator_ref else []
            pred_error = float(np.mean(error_trend[-5:])) if error_trend else 0.0
            alignment = self._reality_alignment.compute_alignment(
                wm_conf, concept_conf, pred_error,
                self._reality_alignment.state.total_observations,
            )
            curiosity = getattr(self._curiosity_ref, 'curiosity_score', 0.3)
            uncertainty = 1.0 - alignment
            alt_count = len(self._reality_alignment.alternative_groups)
            ref_depth = getattr(self._reflection_ref, 'cycle_count', 0) * 0.01
            self._reality_alignment.compute_epistemic_index(
                curiosity, uncertainty, alt_count, ref_depth,
            )
            rev_rate = self._reality_alignment.state.concept_revisions * 0.05
            self._reality_alignment.compute_stability_plasticity(
                alignment, self._reality_alignment.state.epistemic_index, rev_rate,
            )
            self._publish("state.changed", {
                "alignment": alignment, "epistemic_index": self._reality_alignment.state.epistemic_index,
            })

        if self._neural_plasticity and self._engine_ref:
            created = self._neural_plasticity.create_connections(self._engine_ref.neurons)
            pruned = self._neural_plasticity.prune_connections(self._engine_ref.neurons)
            self.state.total_connections_created += created
            self.state.total_connections_pruned += pruned
            if created or pruned:
                self._publish("concept.updated", {"connections_created": created, "connections_pruned": pruned})

        if self._neural_specialization and self._engine_ref:
            specs = {}
            for nid, n in self._engine_ref.neurons.items():
                spec = self._neural_specialization.analyze_neuron(
                    nid, n.internal_state, n.connections,
                    n.activation_count, n.confidence,
                    getattr(n, 'activity_level', 0.0),
                )
                specs[nid] = spec
                if spec != "general":
                    n.specialization = spec
            mem_nids = sorted(self._engine_ref.neurons.keys(),
                              key=lambda x: self._engine_ref.neurons[x].activation_count,
                              reverse=True)[:6]
            if len(mem_nids) >= 2:
                self._neural_specialization.form_or_update_network(
                    "memory_network", "memory", mem_nids, self._engine_ref.neurons,
                )
            concept_nids = [nid for nid, spec in specs.items() if spec == "concept"][:6]
            if len(concept_nids) >= 2:
                self._neural_specialization.form_or_update_network(
                    "concept_network", "concept", concept_nids, self._engine_ref.neurons,
                )
            lang_nids = [nid for nid, spec in specs.items() if spec == "language"][:6]
            if len(lang_nids) >= 2:
                self._neural_specialization.form_or_update_network(
                    "language_network", "language", lang_nids, self._engine_ref.neurons,
                )

            if self._neural_plasticity:
                self._neural_plasticity.compute_metrics(
                    self._engine_ref.neurons, specs,
                )

    def _update_coherence(self) -> None:
        if self._coherence_ref is None or self._coherence_inputs is None:
            return
        try:
            inputs = self._coherence_inputs()
            self._coherence_ref.compute_coherence(
                knowledge_consistency=float(inputs["knowledge_consistency"]),
                identity_stability=float(inputs["identity_stability"]),
                contradictions_unresolved=int(inputs["contradictions_unresolved"]),
                recent_decisions=list(inputs["recent_decisions"]),
            )
        except Exception as exc:
            log_silent_error("cognitive_runtime", "coherence", exc=exc)

    def _run_temporal_memory_step(self, now: float) -> None:
        """Section 4/13/15 integration: drives the four-state forgetting
        gradient (STRONG→WEAK→LATENT→INACTIVE) and demotes weakened memories
        to LATENT instead of deleting them. Runs decay every cycle and the
        forget sweep only sporadically to keep importance fresh."""
        cmc = self._cmc_ref
        if cmc is None:
            return
        try:
            self._cycle_tick += 1
            decayed = cmc.decay_step()
            if decayed:
                self._publish("memory.temporal_decay", {"demoted": decayed})
            if self._cycle_tick % 5 == 0:
                forget = cmc.forget(threshold=0.12)
                if sum(forget["demoted_to_latent"].values()) or sum(forget["evicted"].values()):
                    self._publish("memory.temporal_forget", forget)
                    self._bridge_temporal_memory_to_thinking(forget, decayed)
            if self._cycle_tick % 3 == 0:
                self.state.temporal_memory = cmc.get_memory_states()
        except Exception:
            log.debug("Temporal memory step failed", exc_info=True)

    def _run_curiosity_idle_cycle(self, now: float) -> None:
        if not self._curiosity_ref or not self._engine_ref or not self._memory_ref:
            return
        budget = self._curiosity_idle_budget
        if now - budget["last_curiosity_cycle"] < 30.0:
            return
        if self.state.sleep_mode not in (SleepMode.ACTIVE, SleepMode.REFLECTION):
            return
        budget["last_curiosity_cycle"] = now
        try:
            items = list(self._memory_ref.consolidated.items.values())[:5]
            if not items:
                items = self._memory_ref.ephemeral.items[:3]
            if not items:
                return
            for item in items[:budget["max_questions_per_cycle"]]:
                embedding = getattr(item, 'embedding', None)
                if embedding is None:
                    continue
                questions = self._curiosity_ref.generate_internal_questions(
                    context_embedding=embedding,
                    context_text=item.content or "",
                    max_questions=1,
                    strict_sources=True,
                )
                for q in questions:
                    self._publish("curiosity.internal_question", {
                        "question": q,
                        "source": "idle_cycle",
                        "topic": item.content[:60],
                    })
        except Exception:
            log.debug("Curiosity idle cycle failed", exc_info=True)

    def _bridge_temporal_memory_to_thinking(self, forget: Dict,
                                            decayed: int) -> None:
        if not self._accf_thinking:
            return
        try:
            demoted = sum(forget.get("demoted_to_latent", {}).values())
            evicted = sum(forget.get("evicted", {}).values())
            self._accf_thinking.add_reflection(
                content=f"Temporal memory: {decayed} entries demoted by decay, "
                        f"{demoted} forgotten→latent, {evicted} obsolete evicted",
                confidence=0.6,
                priority=EventPriority.LOW,
            )
            if demoted:
                self._accf_thinking.add_curiosity(
                    question=f"{demoted} memories became latent — "
                             f"what information could reactivate them?",
                    description="Latent memory awaiting reactivation",
                    priority=EventPriority.LOW,
                )
        except Exception:
            log.debug("ACCF bridge temporal→thinking failed", exc_info=True)

    def get_dashboard_data(self) -> Dict:
        if not self._engine_ref:
            return {"state": "initializing"}
        neurons = self._engine_ref.neurons
        active = sum(1 for n in neurons.values() if n.sleep_mode == "ACTIVE")
        sleeping = sum(1 for n in neurons.values() if n.sleep_mode in ("SLEEP",))
        learning = sum(1 for n in neurons.values() if n.sleep_mode == "LEARNING")
        return {
            "phase": self.phase.value,
            "cycle": self.state.cycle_count,
            "sleep_mode": self.state.sleep_mode.value,
            "uptime_seconds": int(self.state.uptime_seconds),
            "neurons": {
                "total": len(neurons),
                "active": active,
                "sleeping": sleeping,
                "learning": learning,
            },
            "network": {
                "connections": sum(len(n.connections) for n in neurons.values()),
                "created": self.state.total_connections_created,
                "pruned": self.state.total_connections_pruned,
                "neurons_born_background": getattr(self.state, "total_neurons_born", 0),
                "last_birth": self.last_birth,
            },
            "internal_thoughts": self.state.total_internal_thoughts,
            "broadcasts": self.state.total_broadcasts,
            "last_cycle_ms": round(self.state.last_cycle_duration_ms, 2),
            "workers": self.state.workers_active,
            "pending_messages": self.state.pending_messages,
            "language": {
                "vocab_size": len(self._language_learning.symbols) if self._language_learning else 0,
                "concepts": len(self._semantic_graph.concepts) if self._semantic_graph else 0,
                "last_thought": self.state.last_internal_thought,
            } if self._language_learning else None,
            "concepts": {
                "total": len(self._concept_formation.concepts) if self._concept_formation else 0,
                "evolved": self.state.total_concepts_evolved,
                "emergent": len(self._concept_formation.get_emergent_concepts()) if self._concept_formation else 0,
            } if self._concept_formation else None,
            "reality": {
                "alignment": round(self._reality_alignment.state.alignment_score, 3) if self._reality_alignment else 0.5,
                "epistemic_index": round(self._reality_alignment.state.epistemic_index, 3) if self._reality_alignment else 0.5,
                "hypotheses": self._reality_alignment.state.active_hypotheses if self._reality_alignment else 0,
                "observations": self._reality_alignment.state.total_observations if self._reality_alignment else 0,
                "revisions": self._reality_alignment.state.concept_revisions if self._reality_alignment else 0,
            } if self._reality_alignment else None,
            "substrate": {
                "functional_networks": len(self._neural_specialization.functional_networks) if self._neural_specialization else 0,
                "plasticity": round(self._neural_plasticity.metrics.global_plasticity, 3) if self._neural_plasticity else 0.5,
                "coherence": round(self._neural_plasticity.metrics.global_coherence, 3) if self._neural_plasticity else 0.7,
                "specialization_index": round(self._neural_plasticity.metrics.specialization_index, 3) if self._neural_plasticity else 0.0,
                "connection_density": round(self._neural_plasticity.metrics.connection_density, 3) if self._neural_plasticity else 0.0,
            } if self._neural_specialization else None,
        }
