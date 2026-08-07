"""Neural Observatory (Fase 2: cognitive metrics).

Verifies the analysis layer built on top of NeuralObservatoryService:

  1. ActivationMetrics: rate, avg intensity, peaks, module timing,
     activation frequency, most-active modules, module flows.
  2. MemoryMetrics: per-store reads/writes/hits/misses/growth/latency for
     working/episodic/semantic/reasoning/candidate stores.
  3. ReasoningMetrics: depth, hypotheses, deductions, simulations,
     validations, confidence.
  4. NeuralMetricsEngine produces a combined snapshot and lifetime stats.
"""

from core.event_bus import EventBus
from core.neural_metrics import (
    MEMORY_TYPES,
    MemoryMetrics,
    NeuralMetricsEngine,
    _memory_type_of,
)
from core.neural_observatory import NeuralActivityEvent, NeuralObservatoryService


def _engine_with_events():
    bus = EventBus()
    svc = NeuralObservatoryService(event_bus=bus).start()
    eng = NeuralMetricsEngine(svc)
    svc.subscribe(eng.note)
    return bus, svc, eng


class TestMemoryTypeAttribution:
    def test_memory_type_of(self):
        assert _memory_type_of(NeuralActivityEvent(
            timestamp=0, module_name="working_memory", cognitive_region="memory_consolidation",
            event_type="memory.stored")) == "working_memory"
        assert _memory_type_of(NeuralActivityEvent(
            timestamp=0, module_name="episodic_memory", cognitive_region="r",
            event_type="memory.retrieved")) == "episodic_memory"
        assert _memory_type_of(NeuralActivityEvent(
            timestamp=0, module_name="semantic_graph", cognitive_region="r",
            event_type="memory.retrieved")) == "semantic_memory"
        assert _memory_type_of(NeuralActivityEvent(
            timestamp=0, module_name="reasoning_memory", cognitive_region="r",
            event_type="memory.retrieved")) == "reasoning_memory"
        assert _memory_type_of(NeuralActivityEvent(
            timestamp=0, module_name="candidate_store", cognitive_region="r",
            event_type="candidate.added")) == "candidate_knowledge"
        assert _memory_type_of(NeuralActivityEvent(
            timestamp=0, module_name="perception", cognitive_region="perception",
            event_type="perception.scanned")) is None

    def test_all_memory_types_present_in_output(self):
        events = [
            NeuralActivityEvent(timestamp=0, module_name="working_memory",
                                cognitive_region="r", event_type="memory.stored",
                                memory_writes=1),
            NeuralActivityEvent(timestamp=0, module_name="episodic_memory",
                                cognitive_region="r", event_type="memory.stored",
                                memory_writes=1),
        ]
        out = MemoryMetrics(events).compute()
        assert set(out["stores"]) == set(MEMORY_TYPES)


class TestActivationMetrics:
    def test_activation_fields(self):
        bus, svc, eng = _engine_with_events()
        bus.publish("reasoning.hypothesis_generated", {"reasoning_depth": 3},
                    source="reasoning_engine")
        bus.publish("reasoning.deduced", {"reasoning_depth": 4},
                    source="reasoning_engine", priority="high")
        act = eng.activation()
        assert act["events"] == 2
        assert act["events_per_second"] > 0
        assert act["avg_intensity"] > 0
        assert act["most_active_modules"][0]["module"] == "reasoning_engine"
        assert act["module_frequency"]["reasoning_engine"] == 1.0
        assert act["avg_module_time_ms"]["reasoning_engine"] >= 0
        assert any(f["source"] == "reasoning_engine" for f in act["module_flows"])
        assert "region_activation" in act and "peaks" in act

    def test_activation_peaks_detected(self):
        events = [
            NeuralActivityEvent(timestamp=0, module_name="m", cognitive_region="r",
                                event_type="a", intensity=0.9),
            NeuralActivityEvent(timestamp=1, module_name="m", cognitive_region="r",
                                event_type="b", intensity=0.4),
        ]
        act = ActivationMetricsAdapter(events)
        assert act.compute()["peak_count"] == 1
        assert act.compute()["peaks"][0]["intensity"] == 0.9


def _event(ts, module, etype, **kw):
    defaults = dict(timestamp=ts, module_name=module, cognitive_region="r",
                    event_type=etype)
    defaults.update(kw)
    return NeuralActivityEvent(**defaults)


class ActivationMetricsAdapter:
    def __init__(self, events):
        self._events = events

    def compute(self):
        from core.neural_metrics import ActivationMetrics
        return ActivationMetrics(self._events).compute()


class TestMemoryMetrics:
    def test_reads_writes_and_growth(self):
        events = [
            _event(0, "working_memory", "memory.stored", memory_writes=3),
            _event(1, "working_memory", "memory.retrieved", memory_reads=2),
            _event(2, "episodic_memory", "memory.retrieved", memory_reads=1),
        ]
        out = MemoryMetrics(events).compute()
        wm = out["stores"]["working_memory"]
        assert wm["writes"] == 3
        assert wm["reads"] == 2
        assert wm["growth"] == 1
        ep = out["stores"]["episodic_memory"]
        assert ep["reads"] == 1 and ep["writes"] == 0
        tot = out["totals"]
        assert tot["reads"] == 3 and tot["writes"] == 3

    def test_hit_vs_miss(self):
        events = [
            _event(0, "semantic_graph", "memory.retrieved", memory_reads=1),
            _event(1, "semantic_graph", "memory.not_found"),
        ]
        out = MemoryMetrics(events).compute()
        sem = out["stores"]["semantic_memory"]
        assert sem["hits"] == 1 and sem["misses"] == 1
        assert sem["hit_rate"] == 0.5


class TestReasoningMetrics:
    def test_reasoning_fields(self):
        bus, svc, eng = _engine_with_events()
        bus.publish("reasoning.hypothesis_generated", {"reasoning_depth": 3,
                     "confidence": 0.8}, source="reasoning_engine")
        bus.publish("reasoning.deduced", {"reasoning_depth": 5, "confidence": 0.9},
                    source="reasoning_engine")
        bus.publish("candidate.validated", {"confidence": 0.95}, source="validation")
        bus.publish("simulation.ran", {"reasoning_depth": 2, "confidence": 0.7},
                    source="simulation", priority="high")
        r = eng.reasoning()
        assert r["reasoning_events"] == 3
        assert r["avg_depth"] == round((3 + 5 + 2) / 3, 3)
        assert r["max_depth"] == 5
        assert r["hypotheses"] == 1
        assert r["deductions"] == 1
        assert r["simulations"] == 1
        assert r["validations"] == 1  # candidate.validated → validation, not hypothesis
        assert r["avg_confidence"] > 0


class TestEngine:
    def test_snapshot_contains_all_metric_families(self):
        bus, svc, eng = _engine_with_events()
        bus.publish("reasoning.deduced", {"reasoning_depth": 2}, source="reasoning_engine")
        bus.publish("memory.stored", {"memory_writes": 1}, source="working_memory")
        snap = eng.snapshot()
        assert set(snap) == {"activation", "memory", "reasoning", "lifetime", "timestamp"}
        assert snap["lifetime"]["total_observed"] == 2
        assert snap["lifetime"]["rate_per_second"] >= 0
        assert isinstance(snap["activation"], dict)
        assert isinstance(snap["memory"], dict)
        assert isinstance(snap["reasoning"], dict)

    def test_empty_engine_is_safe(self):
        from core.neural_metrics import NeuralMetricsEngine
        svc = NeuralObservatoryService(event_bus=None)
        eng = NeuralMetricsEngine(svc)
        act = eng.activation()
        mem = eng.memory()
        rea = eng.reasoning()
        assert act["events"] == 0 and act["events_per_second"] == 0.0
        assert mem["totals"]["reads"] == 0
        assert rea["reasoning_events"] == 0
