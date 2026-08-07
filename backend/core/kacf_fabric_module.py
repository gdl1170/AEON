from __future__ import annotations

import logging
from typing import Any, Dict

from core.cognitive_fabric import CognitiveExecutionFabric, CognitiveModule
from core.cognitive_fabric_models import EventPriority
from core.kacf_engine import KACFEngine
from core.kacf_orchestrator import KACFOrchestrator
from models.kacf_models import SourceType, ValidationStatus

log = logging.getLogger("aeon.fabric.kacf")


class KACFFabricModule(CognitiveModule):
    def __init__(
        self,
        fabric: CognitiveExecutionFabric,
        kacf_engine: KACFEngine,
        kacf_orchestrator: KACFOrchestrator,
    ):
        super().__init__("kacf_engine", fabric)
        self._engine = kacf_engine
        self._orchestrator = kacf_orchestrator

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        action = payload.get("action", "status")

        if action == "acquire":
            content = payload.get("content", "")
            source = payload.get("source", "document")
            location = payload.get("location", "")
            item = self._engine.acquire(
                content=content,
                source_type=SourceType(source) if source else SourceType.DOCUMENT,
                source_location=location,
            )
            self.publish_event(
                "kacf_acquired",
                confidence=0.6,
                metadata={"item_id": item.item_id[:8], "source": source},
            )
            return {"confidence": 0.6, "item_id": item.item_id}

        if action == "pipeline":
            content = payload.get("content", "")
            source_type = payload.get("source_type", "document")
            location = payload.get("location", "")
            result = self._orchestrator.acquire_document(content, location, source_type)
            self.publish_event(
                "kacf_pipeline_complete",
                confidence=result.get("confidence", 0.5),
                metadata={"item_id": result.get("item_id", "")[:8]},
            )
            return {"confidence": result.get("confidence", 0.5), "result": result}

        if action == "reflect":
            report = self._engine.reflect()
            inc_count = len(report.inconsistencies)
            dup_count = len(report.duplicates)
            gap_count = len(report.gaps)
            conn_count = len(report.new_connections)
            self.publish_event(
                "kacf_reflection_complete",
                confidence=0.7,
                metadata={
                    "inconsistencies": inc_count,
                    "duplicates": dup_count,
                    "gaps": gap_count,
                    "connections": conn_count,
                },
            )
            return {
                "confidence": 0.7,
                "inconsistencies": inc_count,
                "duplicates": dup_count,
                "gaps": gap_count,
                "connections": conn_count,
            }

        if action == "forget":
            threshold = payload.get("threshold", 0.15)
            aggressive = payload.get("aggressive", False)
            results = self._engine.active_forgetting(threshold, aggressive)
            self.publish_event(
                "kacf_forgetting_complete",
                confidence=0.8,
                metadata={"forgotten": results["forgotten"]},
            )
            return {"confidence": 0.8, "forgotten": results["forgotten"],
                    "archived": results["archived"], "deprecated": results["deprecated"]}

        if action == "metrics":
            metrics = self._engine.get_metrics()
            quality = self._engine.get_quality_metrics()
            return {"confidence": 0.9, "metrics": metrics, "quality": quality}

        if action == "learn":
            learning = self._engine.learn_from_experience()
            return {"confidence": 0.7, "learning": learning}

        if action == "propose":
            capabilities = self._engine.propose_capabilities()
            return {"confidence": 0.6, "proposals": len(capabilities)}

        if action == "implement":
            proposal_id = payload.get("proposal_id", "")
            ok = self._engine.implement_capability(proposal_id)
            return {"confidence": 0.8, "implemented": ok}

        if action == "experience":
            question = payload.get("question", "")
            answer = payload.get("answer", "")
            outcome = payload.get("outcome", 0.5)
            context = payload.get("context", "")
            feedback = payload.get("feedback")
            result = self._orchestrator.record_interaction(
                question, answer, outcome, context, feedback,
            )
            return {"confidence": 0.7, "experience_id": result["experience_id"]}

        if action == "periodic":
            aggressive = payload.get("aggressive_forgetting", False)
            results = self._orchestrator.run_periodic_maintenance(aggressive)
            return {"confidence": 0.8, "results": results}

        if action == "status":
            state = self._engine.get_state()
            return {"confidence": 0.9, "state": state}

        if action == "quality":
            quality = self._engine.get_quality_metrics()
            return {"confidence": 0.9, "quality": quality}

        return {"confidence": 0.0, "result": "unknown_action"}
