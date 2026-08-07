from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from core.dcf.aeml.models import AeonExport, AeonManifest, TargetSystem

log = logging.getLogger("aeon.aeml.adapter")


class RuntimeAdapter:
    def convert(self, export: AeonExport, target: TargetSystem) -> Dict[str, Any]:
        if target == TargetSystem.AEON:
            return self._to_aeon(export)
        elif target == TargetSystem.LLM:
            return self._to_llm(export)
        elif target == TargetSystem.ROBOT:
            return self._to_robot(export)
        elif target == TargetSystem.DIGITAL_TWIN:
            return self._to_digital_twin(export)
        return {"error": f"Unsupported target: {target}"}

    def _to_aeon(self, export: AeonExport) -> Dict[str, Any]:
        return {
            "target": "aeon",
            "aeon_id": export.aeon_id,
            "evolution_score": export.evolution_score,
            "parameters": export.parameters.to_dict() if export.parameters else {},
            "capabilities": export.certificate.capabilities if export.certificate else [],
            "mapped": {
                "memory": "full_transfer",
                "knowledge": "full_sync",
                "cognitive_config": "preserved",
            },
            "version": export.version,
        }

    def _to_llm(self, export: AeonExport) -> Dict[str, Any]:
        params = export.parameters.to_dict() if export.parameters else {}
        return {
            "target": "llm",
            "system_personality": self._build_personality(export),
            "knowledge_base": {
                "format": "rag_ready",
                "entries_count": export.certificate.knowledge_size if export.certificate else 0,
                "quality_score": params.get("knowledge", 0),
            },
            "preference_model": {
                "confidence_threshold": params.get("decision_reliability", 50) / 100.0,
                "adaptation_rate": params.get("adaptation", 50) / 100.0,
            },
            "fine_tuning_dataset": {
                "format": "instruction_tuning",
                "estimated_size": export.certificate.training_cycles if export.certificate else 0,
            },
        }

    def _to_robot(self, export: AeonExport) -> Dict[str, Any]:
        params = export.parameters.to_dict() if export.parameters else {}
        return {
            "target": "robot",
            "cognitive_controller": {
                "decision_model": "multi_criteria",
                "reasoning_capability": params.get("reasoning", 50) / 100.0,
                "adaptation_rate": params.get("adaptation", 50) / 100.0,
            },
            "behaviour_model": {
                "autonomy_level": params.get("autonomy", 50) / 100.0,
                "social_intelligence": params.get("social_intelligence", 50) / 100.0,
            },
            "embodied_config": {
                "sensor_integration": "compatible",
                "motor_control": "abstract",
            },
        }

    def _to_digital_twin(self, export: AeonExport) -> Dict[str, Any]:
        params = export.parameters.to_dict() if export.parameters else {}
        return {
            "target": "digital_twin",
            "simulation_model": {
                "cognitive_profile": params,
                "reasoning_accuracy": params.get("reasoning", 50) / 100.0,
                "self_reflection": params.get("self_reflection", 50) / 100.0,
            },
            "behavioural_profile": {
                "decision_reliability": params.get("decision_reliability", 50) / 100.0,
                "adaptation": params.get("adaptation", 50) / 100.0,
            },
        }

    def _build_personality(self, export: AeonExport) -> Dict[str, Any]:
        params = export.parameters.to_dict() if export.parameters else {}
        return {
            "aeon_id": export.aeon_id,
            "traits": {
                "analytical": params.get("reasoning", 50) / 100.0,
                "adaptive": params.get("adaptation", 50) / 100.0,
                "autonomous": params.get("autonomy", 50) / 100.0,
                "social": params.get("social_intelligence", 50) / 100.0,
                "reflective": params.get("self_reflection", 50) / 100.0,
            },
            "knowledge_threshold": params.get("knowledge", 50) / 100.0,
            "security_level": params.get("security_maturity", 50) / 100.0,
        }
