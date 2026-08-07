from __future__ import annotations

import logging
from typing import Any, Dict

from core.cognitive_fabric import CognitiveExecutionFabric, CognitiveModule
from core.cognitive_fabric_models import EventPriority
from core.acef_engine import AdaptiveCognitiveEducationFramework

log = logging.getLogger("aeon.fabric.acef")


class ACEFFabricModule(CognitiveModule):
    def __init__(
        self,
        fabric: CognitiveExecutionFabric,
        acef_engine: AdaptiveCognitiveEducationFramework,
    ):
        super().__init__("acef_engine", fabric)
        self._acef = acef_engine

    async def process(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        action = payload.get("action", "status")

        if action == "profile":
            domain = payload.get("domain", "")
            profile = self._acef.analyze_profile(domain)
            self.publish_event(
                "acef_profile_analyzed",
                confidence=0.8,
                metadata={"domain": domain, "knowledge_level": profile.knowledge_level},
            )
            return {"confidence": 0.8, "profile": profile.to_dict()}

        if action == "detect_gaps":
            gaps = self._acef.detect_gaps()
            gap_count = len(gaps)
            self.publish_event(
                "acef_gaps_detected",
                confidence=0.7,
                metadata={"gap_count": gap_count},
            )
            return {"confidence": 0.7, "gaps": [g.to_dict() for g in gaps]}

        if action == "create_goal":
            domain = payload.get("domain", "general")
            description = payload.get("description", "")
            target = payload.get("target_level", 0.8)
            priority = payload.get("priority", 0.5)
            source = payload.get("source", "fabric")
            goal = self._acef.create_goal(domain, description, target, priority, source)
            self.publish_event(
                "acef_goal_created",
                confidence=0.9,
                metadata={"goal_id": goal.goal_id, "domain": domain},
            )
            return {"confidence": 0.9, "goal": goal.to_dict()}

        if action == "build_curriculum":
            domain = payload.get("domain", "general")
            target = payload.get("target", "advanced")
            nodes = self._acef.build_curriculum(domain, target)
            return {"confidence": 0.7, "nodes": nodes, "count": len(nodes)}

        if action == "recommend":
            recs = self._acef.recommend_next()
            return {"confidence": 0.7, "recommendations": recs}

        if action == "tutor":
            concept = payload.get("concept", "")
            question = payload.get("question", "")
            result = self._acef.tutor(concept, question)
            return {"confidence": 0.7, "tutor_result": result}

        if action == "generate_material":
            topic = payload.get("topic", "")
            domain = payload.get("domain", "")
            mtype = payload.get("material_type", "exercise")
            material = self._acef.generate_material(topic, domain, mtype)
            return {"confidence": 0.7, "material": material.to_dict()}

        if action == "status":
            state = self._acef.get_state()
            self.publish_event(
                "acef_status",
                confidence=0.9,
                metadata=state,
            )
            return {"confidence": 0.9, "state": state}

        if action == "assess":
            concept = payload.get("concept", "")
            mastery = self._acef.assess_concept(concept)
            return {"confidence": 0.8, "mastery": mastery.to_dict()}

        if action == "evolve":
            domain = payload.get("domain", "general")
            count = self._acef.evolve_curriculum(domain)
            return {"confidence": 0.7, "adaptations": count}

        return {"confidence": 0.0, "error": f"unknown_action:{action}"}
