from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.cognitive_fabric_models import (
    CognitiveFabricEvent,
    CognitiveSnapshot,
    ConflictRecord,
    ConflictResolution,
    EventPriority,
    ModuleMetrics,
    ModuleProposal,
    ModuleStatus,
)
from core.error_handling import log_silent_error

log = logging.getLogger("aeon.fabric")


class FabricEventBus:
    def __init__(self, max_events: int = 50000) -> None:
        self._events: List[CognitiveFabricEvent] = []
        self._subscriptions: Dict[str, List[Callable]] = {}
        self._module_subscriptions: Dict[str, List[Callable]] = {}
        self._max_events = max_events
        self._type_counters: Dict[str, int] = {}
        self._module_counters: Dict[str, int] = {}

    def publish(self, event: CognitiveFabricEvent) -> str:
        self._events.append(event)
        if len(self._events) > self._max_events:
            self._events = self._events[-self._max_events:]

        self._type_counters[event.event_type] = self._type_counters.get(event.event_type, 0) + 1
        self._module_counters[event.source_module] = self._module_counters.get(event.source_module, 0) + 1

        for callback in self._subscriptions.get(event.event_type, []):
            try:
                callback(event)
            except Exception as e:
                log.warning("Event callback error for %s: %s", event.event_type, e)

        for callback in self._module_subscriptions.get(event.source_module, []):
            try:
                callback(event)
            except Exception as e:
                log.warning("Module callback error for %s: %s", event.source_module, e)

        if event.target_module:
            for callback in self._module_subscriptions.get(event.target_module, []):
                try:
                    callback(event)
                except Exception as exc:
                    log_silent_error("cognitive_fabric", "internal", exc=exc)

        return event.event_id

    def subscribe(self, event_type: Optional[str] = None,
                  module_id: Optional[str] = None,
                  callback: Optional[Callable] = None) -> None:
        if callback is None:
            return
        if event_type:
            self._subscriptions.setdefault(event_type, []).append(callback)
        if module_id:
            self._module_subscriptions.setdefault(module_id, []).append(callback)

    def query(self, event_type: Optional[str] = None,
              module_id: Optional[str] = None,
              since: Optional[float] = None,
              until: Optional[float] = None,
              limit: int = 100,
              min_priority: Optional[EventPriority] = None) -> List[CognitiveFabricEvent]:
        results = self._events
        if event_type:
            results = [e for e in results if e.event_type == event_type]
        if module_id:
            results = [e for e in results if e.source_module == module_id or e.target_module == module_id]
        if since:
            results = [e for e in results if e.timestamp >= since]
        if until:
            results = [e for e in results if e.timestamp <= until]
        if min_priority:
            results = [e for e in results if e.priority.value >= min_priority.value]
        return sorted(results, key=lambda e: e.timestamp, reverse=True)[:limit]

    def get_statistics(self) -> Dict[str, Any]:
        return {
            "total_events": len(self._events),
            "event_types": dict(sorted(self._type_counters.items(), key=lambda x: -x[1])[:20]),
            "modules": dict(sorted(self._module_counters.items(), key=lambda x: -x[1])[:20]),
            "timespan": {
                "earliest": self._events[0].timestamp if self._events else 0,
                "latest": self._events[-1].timestamp if self._events else 0,
            },
        }

    def clear(self) -> None:
        self._events.clear()
        self._type_counters.clear()
        self._module_counters.clear()


class CSMS:
    def __init__(self, event_bus: FabricEventBus) -> None:
        self._event_bus = event_bus
        self._snapshots: List[CognitiveSnapshot] = []
        self._conflicts: List[ConflictRecord] = []
        self._max_snapshots = 1000
        self._cycle = 0
        self._current_state: Dict[str, Any] = {}

    def get_current_state(self) -> Dict[str, Any]:
        return dict(self._current_state)

    def get_state_key(self, key: str, default: Any = None) -> Any:
        return self._current_state.get(key, default)

    def receive_proposal(self, proposal: ModuleProposal) -> Tuple[bool, Optional[ConflictRecord]]:
        key = proposal.target_state_key
        current_value = self._current_state.get(key)

        if current_value is not None and current_value != proposal.proposed_value:
            fake_incoming = ModuleProposal(
                module_id="__current__", event_type="state",
                target_state_key=key, proposed_value=current_value,
                confidence=0.8, priority=EventPriority.NORMAL,
            )
            conflict = self._resolve_conflict(key, [fake_incoming, proposal])
            self._conflicts.append(conflict)
            if conflict.resolved:
                self._current_state[key] = conflict.resolved_value
                return True, conflict
            return False, conflict

        self._current_state[key] = proposal.proposed_value
        return True, None

    def _resolve_conflict(self, key: str,
                          proposals: List[ModuleProposal]) -> ConflictRecord:
        from collections import Counter
        cid = str(uuid.uuid4())
        values = [p.proposed_value for p in proposals]
        value_counts = Counter(str(v) for v in values)
        most_common = value_counts.most_common(1)

        if most_common and most_common[0][1] > 1:
            resolved_value = values[[str(v) for v in values].index(most_common[0][0])]
            resolution = ConflictResolution.MERGE
            reasoning = f"Majority consensus: {most_common[0][1]}/{len(proposals)} proposals agree"
        else:
            best = max(proposals, key=lambda p: p.confidence * (1 + p.priority.value))
            resolved_value = best.proposed_value
            resolution = ConflictResolution.HIGHEST_CONFIDENCE
            reasoning = f"Selected proposal from {best.module_id} (confidence={best.confidence:.2f}, priority={best.priority.name})"

        return ConflictRecord(
            conflict_id=cid,
            timestamp=time.time(),
            state_key=key,
            proposals=proposals,
            resolution=resolution,
            resolved_value=resolved_value,
            resolved=True,
            resolution_reasoning=reasoning,
        )

    def create_snapshot(self) -> CognitiveSnapshot:
        sid = str(uuid.uuid4())
        parent = self._snapshots[-1] if self._snapshots else None
        self._cycle += 1
        snapshot = CognitiveSnapshot(
            snapshot_id=sid,
            timestamp=time.time(),
            cycle=self._cycle,
            state=dict(self._current_state),
            parent_id=parent.snapshot_id if parent else None,
        )
        self._snapshots.append(snapshot)
        if len(self._snapshots) > self._max_snapshots:
            self._snapshots = self._snapshots[-self._max_snapshots:]
        return snapshot

    def get_snapshot(self, snapshot_id: str) -> Optional[CognitiveSnapshot]:
        for s in self._snapshots:
            if s.snapshot_id == snapshot_id:
                return s
        return None

    def get_latest_snapshot(self) -> Optional[CognitiveSnapshot]:
        return self._snapshots[-1] if self._snapshots else None

    def get_snapshots(self, limit: int = 50) -> List[CognitiveSnapshot]:
        return sorted(self._snapshots, key=lambda s: s.timestamp, reverse=True)[:limit]

    def get_conflicts(self, limit: int = 50) -> List[ConflictRecord]:
        return sorted(self._conflicts, key=lambda c: c.timestamp, reverse=True)[:limit]

    def get_state_size(self) -> int:
        return len(self._current_state)

    def set_state(self, key: str, value: Any) -> None:
        self._current_state[key] = value


class FabricScheduler:
    def __init__(self, event_bus: FabricEventBus, max_workers: int = 8) -> None:
        self._event_bus = event_bus
        self._max_workers = max_workers
        self._tasks: Dict[str, asyncio.Task] = {}
        self._module_metrics: Dict[str, ModuleMetrics] = {}
        self._module_handlers: Dict[str, Callable] = {}
        self._module_budgets: Dict[str, float] = {}
        self._default_budget = 1.0
        self._running = False
        self._queue: asyncio.Queue = asyncio.Queue()

    def register_module(self, module_id: str,
                        handler: Callable,
                        budget: float = 1.0) -> None:
        self._module_handlers[module_id] = handler
        self._module_budgets[module_id] = budget
        self._module_metrics[module_id] = ModuleMetrics(module_id=module_id)

    def get_metrics(self, module_id: str) -> Optional[ModuleMetrics]:
        return self._module_metrics.get(module_id)

    def get_all_metrics(self) -> Dict[str, ModuleMetrics]:
        return dict(self._module_metrics)

    async def enqueue(self, module_id: str, payload: Dict[str, Any]) -> None:
        budget = self._module_budgets.get(module_id, self._default_budget)
        if budget <= 0:
            return
        await self._queue.put((module_id, payload))

    async def start(self) -> None:
        self._running = True
        asyncio.create_task(self._worker_loop())

    async def stop(self) -> None:
        self._running = False
        for tid, task in self._tasks.items():
            task.cancel()
        self._tasks.clear()

    async def _worker_loop(self) -> None:
        while self._running:
            try:
                module_id, payload = await asyncio.wait_for(self._queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue
            except Exception:
                continue

            handler = self._module_handlers.get(module_id)
            if not handler:
                continue

            metrics = self._module_metrics[module_id]
            metrics.status = ModuleStatus.RUNNING
            start = time.time()
            error = None
            confidence = 0.5

            try:
                if asyncio.iscoroutinefunction(handler):
                    result = await handler(payload)
                else:
                    result = await asyncio.get_event_loop().run_in_executor(None, handler, payload)

                if isinstance(result, dict):
                    confidence = result.get("confidence", 0.5)
            except Exception as e:
                error = str(e)
                log.warning("Module %s error: %s", module_id, error)

            elapsed = (time.time() - start) * 1000
            metrics.record_execution(elapsed, confidence, error)
            metrics.status = ModuleStatus.IDLE if not error else ModuleStatus.ERROR

    def pause_module(self, module_id: str) -> bool:
        metrics = self._module_metrics.get(module_id)
        if metrics:
            metrics.status = ModuleStatus.PAUSED
            return True
        return False

    def resume_module(self, module_id: str) -> bool:
        metrics = self._module_metrics.get(module_id)
        if metrics:
            metrics.status = ModuleStatus.IDLE
            return True
        return False

    def restart_module(self, module_id: str) -> bool:
        metrics = self._module_metrics.get(module_id)
        if metrics:
            metrics.status = ModuleStatus.IDLE
            metrics.error_count = 0
            metrics.last_error = None
            return True
        return False

    def get_tasks(self) -> Dict[str, Any]:
        return {
            "pending": self._queue.qsize(),
            "active": len(self._tasks),
            "max_workers": self._max_workers,
        }


class CognitiveModule:
    def __init__(self, module_id: str, fabric: CognitiveExecutionFabric) -> None:
        self.module_id = module_id
        self._fabric = fabric
        self._event_bus = fabric.event_bus
        self._csms = fabric.csms
        self._scheduler = fabric.scheduler
        self._status = ModuleStatus.IDLE
        self._metrics = ModuleMetrics(module_id=module_id)

    @property
    def current_state(self) -> Dict[str, Any]:
        return self._csms.get_current_state()

    def get_state(self, key: str, default: Any = None) -> Any:
        return self._csms.get_state_key(key, default)

    def propose(self, key: str, value: Any, confidence: float = 0.8,
                priority: EventPriority = EventPriority.NORMAL,
                evidence: Optional[List[str]] = None,
                reasoning: str = "",
                cost: float = 0.1,
                time_ms: float = 100.0,
                mem_mb: float = 10.0) -> Tuple[bool, Optional[ConflictRecord]]:
        proposal = ModuleProposal(
            module_id=self.module_id,
            event_type=f"{self.module_id}.propose",
            target_state_key=key,
            proposed_value=value,
            confidence=confidence,
            priority=priority,
            evidence=evidence or [],
            reasoning=reasoning,
            estimated_cost=cost,
            estimated_time_ms=time_ms,
            estimated_memory_mb=mem_mb,
        )
        return self._csms.receive_proposal(proposal)

    def publish_event(self, event_type: str,
                      target_module: Optional[str] = None,
                      proposed_state: Optional[Dict[str, Any]] = None,
                      confidence: float = 1.0,
                      priority: EventPriority = EventPriority.NORMAL,
                      correlation_id: Optional[str] = None,
                      metadata: Optional[Dict[str, Any]] = None) -> str:
        event = CognitiveFabricEvent(
            event_id=str(uuid.uuid4()),
            timestamp=time.time(),
            source_module=self.module_id,
            target_module=target_module,
            event_type=event_type,
            priority=priority,
            correlation_id=correlation_id,
            before_state=dict(self._csms.get_current_state()),
            proposed_state=proposed_state or {},
            confidence=confidence,
            metadata=metadata or {},
        )
        return self._event_bus.publish(event)

    def get_metrics(self) -> ModuleMetrics:
        return self._metrics

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError


class CognitiveExecutionFabric:
    def __init__(self, max_events: int = 50000, max_workers: int = 8) -> None:
        self.event_bus = FabricEventBus(max_events=max_events)
        self.csms = CSMS(self.event_bus)
        self.scheduler = FabricScheduler(self.event_bus, max_workers=max_workers)
        self._modules: Dict[str, CognitiveModule] = {}
        self._runtime: Optional[CognitiveRuntimeFabric] = None
        self._start_time: float = 0.0
        self._running: bool = False

    def register_module(self, module: CognitiveModule,
                        handler: Optional[Callable] = None,
                        budget: float = 1.0) -> None:
        self._modules[module.module_id] = module
        if handler:
            self.scheduler.register_module(module.module_id, handler, budget)
        self.event_bus.subscribe(module_id=module.module_id,
                                 callback=lambda e: self._on_module_event(e, module))

    def get_module(self, module_id: str) -> Optional[CognitiveModule]:
        return self._modules.get(module_id)

    def get_all_modules(self) -> Dict[str, CognitiveModule]:
        return dict(self._modules)

    def get_module_ids(self) -> List[str]:
        return list(self._modules.keys())

    def _on_module_event(self, event: CognitiveFabricEvent,
                         module: CognitiveModule) -> None:
        pass

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._start_time = time.time()
        await self.scheduler.start()
        log.info("CognitiveExecutionFabric started — %d modules registered", len(self._modules))

    async def stop(self) -> None:
        self._running = False
        await self.scheduler.stop()
        log.info("CognitiveExecutionFabric stopped")

    def create_snapshot(self) -> CognitiveSnapshot:
        return self.csms.create_snapshot()

    def get_status(self) -> Dict[str, Any]:
        return {
            "running": self._running,
            "uptime_seconds": round(time.time() - self._start_time, 1) if self._start_time else 0,
            "modules_count": len(self._modules),
            "state_size": self.csms.get_state_size(),
            "cycle": self.csms._cycle,
            "events_total": self.event_bus.get_statistics()["total_events"],
            "snapshots_total": len(self.csms._snapshots),
            "conflicts_total": len(self.csms._conflicts),
            "scheduler": self.scheduler.get_tasks(),
        }

    def get_event_timeline(self, limit: int = 100) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self.event_bus.query(limit=limit)]

    def get_conflicts(self, limit: int = 50) -> List[Dict[str, Any]]:
        return [c.to_dict() for c in self.csms.get_conflicts(limit=limit)]

    def get_snapshots(self, limit: int = 50) -> List[Dict[str, Any]]:
        return [s.to_dict() for s in self.csms.get_snapshots(limit=limit)]

    def get_latest_snapshot(self) -> Optional[Dict[str, Any]]:
        s = self.csms.get_latest_snapshot()
        return s.to_dict() if s else None

    def get_modules_status(self) -> List[Dict[str, Any]]:
        seen = set()
        result = []
        for mid, module in self._modules.items():
            seen.add(mid)
            metrics = self.scheduler.get_metrics(mid)
            info = {
                "module_id": mid,
                "status": metrics.status.value if metrics else ModuleStatus.IDLE.value,
            }
            if metrics:
                info.update(metrics.to_dict())
            result.append(info)
        for mid, metrics in self.scheduler.get_all_metrics().items():
            if mid not in seen:
                info = {"module_id": mid, "status": metrics.status.value}
                info.update(metrics.to_dict())
                result.append(info)
        return result

    def get_workers_status(self) -> Dict[str, Any]:
        return self.scheduler.get_tasks()

    def get_state(self) -> Dict[str, Any]:
        return self.csms.get_current_state()


class CognitiveRuntimeFabric:
    def __init__(self, fabric: CognitiveExecutionFabric,
                 tick_interval: float = 2.0,
                 snapshot_interval: float = 30.0) -> None:
        self._fabric = fabric
        self._tick_interval = tick_interval
        self._snapshot_interval = snapshot_interval
        self._running = False
        self._tasks: List[asyncio.Task] = []

    async def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._tasks.append(asyncio.create_task(self._tick_loop()))
        self._tasks.append(asyncio.create_task(self._snapshot_loop()))
        log.info("CognitiveRuntimeFabric started")

    async def stop(self) -> None:
        self._running = False
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()

    async def _tick_loop(self) -> None:
        while self._running:
            await asyncio.sleep(self._tick_interval)
            try:
                pass
            except Exception:
                log.exception("Fabric tick error")

    async def _snapshot_loop(self) -> None:
        while self._running:
            await asyncio.sleep(self._snapshot_interval)
            try:
                self._fabric.create_snapshot()
            except Exception:
                log.exception("Snapshot creation error")
