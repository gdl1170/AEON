from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from core.dcf.aeml.models import (
    AeonManifest, CognitiveParameters, CompatibilityResult,
    EvolutionCertificate, EvolutionReadinessResult, TargetSystem,
)

log = logging.getLogger("aeon.aeml.compatibility")


class CompatibilityChecker:
    def check(
        self,
        target: TargetSystem,
        manifest: AeonManifest,
        certificate: Optional[EvolutionCertificate] = None,
        parameters: Optional[CognitiveParameters] = None,
    ) -> CompatibilityResult:
        if target.value not in manifest.compatibility:
            return CompatibilityResult(
                target_system=target,
                compatible=False,
                score=0.0,
                warnings=[f"Target {target.value} not in compatibility list"],
            )

        if target == TargetSystem.AEON:
            return self._check_aeon(manifest, certificate, parameters)
        elif target == TargetSystem.LLM:
            return self._check_llm(manifest, certificate, parameters)
        elif target == TargetSystem.ROBOT:
            return self._check_robot(manifest, certificate, parameters)
        elif target == TargetSystem.DIGITAL_TWIN:
            return self._check_digital_twin(manifest, certificate, parameters)
        return CompatibilityResult(
            target_system=target,
            compatible=False,
            score=0.0,
            warnings=["Unknown target system"],
        )

    def _check_aeon(
        self,
        manifest: AeonManifest,
        certificate: Optional[EvolutionCertificate] = None,
        parameters: Optional[CognitiveParameters] = None,
    ) -> CompatibilityResult:
        warnings = []
        if parameters:
            if parameters.min_param < 60:
                warnings.append(f"Low parameter minimum: {parameters.min_param}%")

        score = manifest.evolution_score / 100.0 if manifest.evolution_score > 0 else 0.5
        compatible = score >= 0.7

        return CompatibilityResult(
            target_system=TargetSystem.AEON,
            compatible=compatible,
            score=score * 100,
            warnings=warnings,
            required_conversions=["memory_mapping", "knowledge_graph_sync"],
        )

    def _check_llm(
        self,
        manifest: AeonManifest,
        certificate: Optional[EvolutionCertificate] = None,
        parameters: Optional[CognitiveParameters] = None,
    ) -> CompatibilityResult:
        warnings = []
        if parameters and parameters.knowledge < 65:
            warnings.append("Low knowledge quality for LLM conversion")

        score = (manifest.evolution_score / 100.0) * 0.8 if manifest.evolution_score > 0 else 0.4
        compatible = score >= 0.5

        return CompatibilityResult(
            target_system=TargetSystem.LLM,
            compatible=compatible,
            score=score * 100,
            warnings=warnings,
            required_conversions=[
                "system_personality_export",
                "knowledge_base_conversion",
                "rag_database_generation",
                "preference_model_export",
                "fine_tuning_dataset_export",
            ],
        )

    def _check_robot(
        self,
        manifest: AeonManifest,
        certificate: Optional[EvolutionCertificate] = None,
        parameters: Optional[CognitiveParameters] = None,
    ) -> CompatibilityResult:
        warnings = []
        if parameters and parameters.adaptation < 60:
            warnings.append("Low adaptation capability for robotic embodiment")

        score = (manifest.evolution_score / 100.0) * 0.75 if manifest.evolution_score > 0 else 0.3
        compatible = score >= 0.5

        return CompatibilityResult(
            target_system=TargetSystem.ROBOT,
            compatible=compatible,
            score=score * 100,
            warnings=warnings,
            required_conversions=[
                "cognitive_controller_export",
                "decision_layer_conversion",
                "behaviour_model_export",
                "embodied_adaptation_config",
            ],
        )

    def _check_digital_twin(
        self,
        manifest: AeonManifest,
        certificate: Optional[EvolutionCertificate] = None,
        parameters: Optional[CognitiveParameters] = None,
    ) -> CompatibilityResult:
        warnings = []
        if parameters and parameters.self_reflection < 55:
            warnings.append("Low self-reflection for digital twin simulation")

        score = (manifest.evolution_score / 100.0) * 0.85 if manifest.evolution_score > 0 else 0.4
        compatible = score >= 0.5

        return CompatibilityResult(
            target_system=TargetSystem.DIGITAL_TWIN,
            compatible=compatible,
            score=score * 100,
            warnings=warnings,
            required_conversions=[
                "cognitive_simulation_model_export",
                "behavioural_model_conversion",
                "reasoning_profile_export",
            ],
        )

    def check_all(self, manifest: AeonManifest, certificate: Optional[EvolutionCertificate] = None, parameters: Optional[CognitiveParameters] = None) -> List[CompatibilityResult]:
        return [
            self.check(TargetSystem.AEON, manifest, certificate, parameters),
            self.check(TargetSystem.LLM, manifest, certificate, parameters),
            self.check(TargetSystem.ROBOT, manifest, certificate, parameters),
            self.check(TargetSystem.DIGITAL_TWIN, manifest, certificate, parameters),
        ]
