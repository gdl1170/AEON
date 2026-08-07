from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Callable, Dict, List, Optional

from core.kacf_engine import KACFEngine
from models.kacf_models import (
    KACFPipelineMetrics,
    KACFReflectionReport,
    SourceType,
    ValidationStatus,
    KnowledgePhase,
)

log = logging.getLogger("aeon.kacf")


class KACFOrchestrator:
    def __init__(self, engine: KACFEngine, embed_fn: Optional[Callable] = None):
        self._engine = engine
        self._embed_fn = embed_fn or (lambda x: [0.0] * 384)
        self._running = False
        self._cycle_interval = 60.0
        self._task: Optional[asyncio.Task] = None
        self._cycle_history: List[Dict] = []

    @property
    def metrics(self) -> KACFPipelineMetrics:
        return self._engine.metrics

    # ── Fase 1+2+3+4+5+6+7 — Pipeline completa acquisizione documento ──

    def acquire_document(self, content: str, source_location: str = "",
                         source_type: str = "document") -> Dict:
        try:
            st = SourceType(source_type)
        except ValueError:
            st = SourceType.DOCUMENT
        item = self._engine.acquire(
            content=content,
            source_type=st,
            source_location=source_location,
        )
        if not item:
            return {"error": "acquisition_failed"}
        self._engine.analyze_semantic(item.item_id)
        self._engine.construct_concepts(item.item_id)
        self._engine.build_ontology(item.item_id)
        self._engine.validate(item.item_id)
        self._engine.consolidate(item.item_id)
        self._engine.cognitive_integration(item.item_id)

        return {
            "item_id": item.item_id,
            "content": item.content[:120],
            "validation_status": item.validation_status.value,
            "confidence": round(item.confidence, 3),
            "importance": round(item.importance, 3),
            "phase": item.phase.value,
            "entities": len(item.entities),
            "concepts": len(item.concepts),
            "relations": len(item.relations),
            "patterns": len(item.patterns),
            "clusters": len(item.clusters),
        }

    def acquire_from_file(self, file_id: str) -> List[Dict]:
        items = self._engine.acquire_from_file(file_id)
        if not items:
            return []
        results = []
        for item in items:
            self._engine.analyze_semantic(item.item_id)
            self._engine.construct_concepts(item.item_id)
            self._engine.build_ontology(item.item_id)
            self._engine.validate(item.item_id)
            self._engine.consolidate(item.item_id)
            self._engine.cognitive_integration(item.item_id)
            results.append({
                "item_id": item.item_id,
                "phase": item.phase.value,
                "validation_status": item.validation_status.value,
                "confidence": round(item.confidence, 3),
                "importance": round(item.importance, 3),
                "entities": len(item.entities),
            })
        return results

    # ── Fase 8 — Interazione / Esperienza ──

    def record_interaction(self, question: str, answer: str,
                           outcome: float, context: str = "",
                           feedback: Optional[float] = None) -> Dict:
        eid = self._engine.record_experience(
            question=question,
            context=context or "",
            answer=answer,
            outcome=outcome,
            feedback=feedback,
        )
        return {
            "experience_id": eid,
            "outcome": outcome,
            "feedback": feedback,
        }

    # ── Fase 9 — Riflessione ──

    def run_reflection_cycle(self) -> Dict:
        report = self._engine.reflect()
        return report.to_dict()

    # ── Fase 10 — Dimenticanza Attiva ──

    def run_forgetting_cycle(self, threshold: float = 0.15,
                             aggressive: bool = False) -> Dict:
        return self._engine.active_forgetting(threshold, aggressive)

    # ── Fase 11 — Apprendimento ──

    def run_learning_cycle(self) -> Dict:
        return self._engine.learn_from_experience()

    # ── Fase 12 — Proposta Capacità ──

    def propose_new_capabilities(self) -> List[Dict]:
        return self._engine.propose_capabilities()

    def implement_capability(self, proposal_id: str) -> Dict:
        ok = self._engine.implement_capability(proposal_id)
        return {"implemented": ok, "proposal_id": proposal_id}

    # ── Manutenzione periodica ──

    def run_periodic_maintenance(self, aggressive_forgetting: bool = False) -> Dict[str, Any]:
        results = self._engine.run_periodic_cycle(aggressive_forgetting)
        self._cycle_history.append({
            "timestamp": time.time(),
            "cycle": self._engine.metrics.pipeline_cycles,
            "results": results,
        })
        if len(self._cycle_history) > 100:
            self._cycle_history = self._cycle_history[-50:]
        return results

    # ── Acquisizione web ──

    def add_web_knowledge(self, content: str, source_url: str,
                          confidence: float = 0.5) -> Dict:
        item = self._engine.acquire_web_content(content, source_url, confidence)
        self._engine.analyze_semantic(item.item_id)
        self._engine.validate(item.item_id)
        if item.confidence > 0.4:
            self._engine.construct_concepts(item.item_id)
            self._engine.build_ontology(item.item_id)
            self._engine.consolidate(item.item_id)
            self._engine.cognitive_integration(item.item_id)
        return {
            "item_id": item.item_id,
            "status": item.validation_status.value,
            "confidence": round(item.confidence, 3),
        }

    def add_structured_knowledge(self, data: Dict, source_location: str = "") -> Dict:
        item = self._engine.acquire_structured(data, source_location)
        self._engine.analyze_semantic(item.item_id)
        self._engine.construct_concepts(item.item_id)
        self._engine.build_ontology(item.item_id)
        self._engine.validate(item.item_id)
        self._engine.consolidate(item.item_id)
        self._engine.cognitive_integration(item.item_id)
        return {
            "item_id": item.item_id,
            "status": item.validation_status.value,
            "confidence": round(item.confidence, 3),
        }

    def add_simulation_knowledge(self, hypothesis: str, outcome: str,
                                 confidence: float, parameters: Optional[Dict] = None) -> Dict:
        item = self._engine.acquire_simulation_result(hypothesis, outcome, confidence, parameters)
        self._engine.analyze_semantic(item.item_id)
        self._engine.construct_concepts(item.item_id)
        self._engine.validate(item.item_id)
        self._engine.consolidate(item.item_id)
        return {
            "item_id": item.item_id,
            "confidence": round(item.confidence, 3),
        }

    # ── Stato e accesso ──

    def get_pipeline_status(self) -> Dict:
        engine_state = self._engine.get_state()
        return {
            "metrics": engine_state["metrics"],
            "quality": engine_state["quality"],
            "items_total": engine_state["items_total"],
            "concepts_total": engine_state["concepts_total"],
            "experiences_total": engine_state["experiences_total"],
            "reflections_total": engine_state["reflections_total"],
            "capability_proposals": engine_state["capability_proposals"],
            "cycle_count": self._engine.metrics.pipeline_cycles,
            "active": self._running,
            "cycle_interval": self._cycle_interval,
        }

    def get_knowledge_items(self, phase: Optional[str] = None,
                            status: Optional[str] = None,
                            limit: int = 50) -> Dict:
        phase_enum = None
        status_enum = None
        if phase:
            try:
                phase_enum = KnowledgePhase(phase)
            except ValueError:
                pass
        if status:
            try:
                status_enum = ValidationStatus(status)
            except ValueError:
                pass
        items = self._engine.get_items(phase_enum, status_enum, limit)
        return {"items": items, "total": len(items)}

    def get_concepts(self, limit: int = 50) -> Dict:
        concepts = self._engine.get_concepts(limit)
        return {"concepts": concepts, "total": len(concepts)}

    def get_experiences(self, limit: int = 20) -> Dict:
        history = self._engine.get_experience_history(limit)
        return {"experiences": history, "total": len(history)}

    def get_reflection_history(self, limit: int = 10) -> Dict:
        reports = getattr(self._engine, '_reflection_reports', [])
        recent = [r.to_dict() for r in reports[-limit:]]
        return {"reflections": recent, "total": len(reports)}

    def get_cycle_history(self, limit: int = 10) -> Dict:
        recent = self._cycle_history[-limit:]
        return {"cycles": recent, "total": len(self._cycle_history)}

    def reset_metrics(self) -> None:
        self._engine.reset_metrics()

    # ── Ciclo periodico ──

    async def start_periodic_cycle(self, interval: float = 60.0) -> None:
        self._running = True
        self._cycle_interval = interval
        self._task = asyncio.create_task(self._cycle_loop())
        log.info("KACF periodic cycle started (interval=%ss)", interval)

    async def stop_periodic_cycle(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        log.info("KACF periodic cycle stopped")

    async def _cycle_loop(self) -> None:
        while self._running:
            await asyncio.sleep(self._cycle_interval)
            try:
                self.run_periodic_maintenance()
            except Exception:
                log.exception("KACF periodic cycle error")
