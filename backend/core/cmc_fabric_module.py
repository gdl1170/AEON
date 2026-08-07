from __future__ import annotations

import logging
from typing import Any, Dict

from core.cognitive_fabric import CognitiveExecutionFabric, CognitiveModule
from core.cognitive_fabric_models import EventPriority
from core.cognitive_memory_controller import CognitiveMemoryController

log = logging.getLogger("aeon.fabric.cmc")


class CMCFabricModule(CognitiveModule):
    def __init__(
        self,
        fabric: CognitiveExecutionFabric,
        cmc: CognitiveMemoryController,
    ):
        super().__init__("cognitive_memory_controller", fabric)
        self._cmc = cmc

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        action = payload.get("action", "status")

        if action == "query":
            query = payload.get("query", "")
            emb = payload.get("embedding", None)
            ctx = payload.get("context", None)
            result = self._cmc.query(query, emb, ctx)
            self.publish_event("cmc_query_complete", confidence=result.get("knowledge_score", 0.5),
                               metadata={"memory_first": result.get("memory_first", False)})
            return {"confidence": result.get("knowledge_score", 0.5), "result": result}

        if action == "store":
            content = payload.get("content", "")
            mtype = payload.get("memory_type", "semantic")
            from models.cmc_models import MemoryType
            entry = self._cmc.store(content, MemoryType(mtype),
                                     payload.get("confidence", 0.5),
                                     payload.get("importance", 0.5),
                                     payload.get("source_type", ""),
                                     payload.get("source_location", ""))
            self.publish_event("cmc_stored", confidence=entry.confidence,
                               metadata={"entry_id": entry.entry_id[:8]})
            return {"confidence": entry.confidence, "entry": entry.to_dict()}

        if action == "retrieve":
            query = payload.get("query", "")
            results = self._cmc.retrieve(query)
            return {"confidence": 0.7, "results": results, "count": len(results)}

        if action == "validate":
            content = payload.get("content", "")
            result = self._cmc.validate(content, payload.get("source_type", ""),
                                         payload.get("confidence", 0.5))
            return {"confidence": result.confidence, "validation": result.to_dict()}

        if action == "detect_gaps":
            query = payload.get("query", "")
            emb = payload.get("embedding", None)
            gap = self._cmc.detect_gaps(query, emb)
            return {"confidence": 0.7, "gap": gap.to_dict() if gap else None}

        if action == "consolidate":
            result = self._cmc.consolidate(payload.get("min_importance", 0.3))
            return {"confidence": 0.8, "result": result}

        if action == "forget":
            result = self._cmc.forget(payload.get("threshold", 0.15))
            return {"confidence": 0.8, "result": result}

        if action == "resolve_conflict":
            cid = payload.get("conflict_id", "")
            from models.cmc_models import ConflictResolutionType
            res = ConflictResolutionType(payload.get("resolution", "keep_existing"))
            ok = self._cmc.resolve_conflict(cid, res, payload.get("preferred_entry"))
            return {"confidence": 0.9, "success": ok}

        if action == "trace":
            entry_id = payload.get("entry_id", "")
            trace = self._cmc.trace_source(entry_id)
            return {"confidence": 0.8, "trace": trace}

        if action == "status":
            state = self._cmc.get_state()
            self.publish_event("cmc_status", confidence=0.9, metadata=state)
            return {"confidence": 0.9, "state": state}

        return {"confidence": 0.0, "error": f"unknown_action:{action}"}
