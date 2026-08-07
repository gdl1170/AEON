from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional, Tuple

from core.dcf.models import ArtifactType, CognitiveArtifact

log = logging.getLogger("aeon.dcf.validator")


ValidationResult = Tuple[bool, List[str]]


def validate_artifact(
    artifact: CognitiveArtifact,
    config: Any = None,
) -> ValidationResult:
    errors: List[str] = []

    if not artifact.artifact_id:
        errors.append("Missing artifact_id")

    if not artifact.source_id:
        errors.append("Missing source_id")

    if artifact.confidence < 0.0 or artifact.confidence > 1.0:
        errors.append(f"Invalid confidence: {artifact.confidence}")

    if artifact.trust_weight < 0.0 or artifact.trust_weight > 1.0:
        errors.append(f"Invalid trust_weight: {artifact.trust_weight}")

    if artifact.ttl <= 0:
        errors.append(f"Invalid ttl: {artifact.ttl}")

    if artifact.is_expired():
        errors.append(f"Artifact expired (created={artifact.created_at}, ttl={artifact.ttl})")

    type_validators = {
        ArtifactType.KNOWLEDGE: _validate_knowledge,
        ArtifactType.BELIEF: _validate_belief,
        ArtifactType.HYPOTHESIS: _validate_hypothesis,
        ArtifactType.CONCEPT: _validate_concept,
        ArtifactType.REASONING: _validate_reasoning,
        ArtifactType.CAPABILITY_DELTA: _validate_capability_delta,
        ArtifactType.GOAL: _validate_goal,
        ArtifactType.CAUSAL: _validate_causal,
        ArtifactType.PREDICTION: _validate_prediction,
        ArtifactType.LEARNING: _validate_learning,
    }

    validator = type_validators.get(artifact.artifact_type)
    if validator:
        type_errors = validator(artifact.data)
        errors.extend(type_errors)

    if config:
        max_size = getattr(config, "artifact_max_size", 1_048_576)
        size = _estimate_size(artifact)
        if size > max_size:
            errors.append(f"Artifact too large: {size} > {max_size}")

    return len(errors) == 0, errors


def _estimate_size(artifact: CognitiveArtifact) -> int:
    return len(str(artifact.to_dict()))


def _validate_knowledge(data: Dict[str, Any]) -> List[str]:
    errors = []
    if "content" not in data and "statement" not in data:
        errors.append("Knowledge artifact missing content or statement")
    return errors


def _validate_belief(data: Dict[str, Any]) -> List[str]:
    errors = []
    if "concept" not in data:
        errors.append("Belief artifact missing concept")
    if "confidence" in data:
        c = data["confidence"]
        if not isinstance(c, (int, float)) or c < 0 or c > 1:
            errors.append(f"Invalid belief confidence: {c}")
    return errors


def _validate_hypothesis(data: Dict[str, Any]) -> List[str]:
    errors = []
    if "hypothesis" not in data:
        errors.append("Hypothesis artifact missing hypothesis text")
    return errors


def _validate_concept(data: Dict[str, Any]) -> List[str]:
    errors = []
    if "name" not in data:
        errors.append("Concept artifact missing name")
    return errors


def _validate_reasoning(data: Dict[str, Any]) -> List[str]:
    errors = []
    if "steps" not in data and "conclusion" not in data:
        errors.append("Reasoning artifact missing steps or conclusion")
    return errors


def _validate_capability_delta(data: Dict[str, Any]) -> List[str]:
    errors = []
    if "deltas" not in data or not isinstance(data["deltas"], dict):
        errors.append("Capability delta artifact missing deltas dict")
    return errors


def _validate_goal(data: Dict[str, Any]) -> List[str]:
    errors = []
    if "description" not in data and "goal" not in data:
        errors.append("Goal artifact missing description or goal")
    return errors


def _validate_causal(data: Dict[str, Any]) -> List[str]:
    errors = []
    if "cause" not in data or "effect" not in data:
        errors.append("Causal artifact missing cause or effect")
    return errors


def _validate_prediction(data: Dict[str, Any]) -> List[str]:
    errors = []
    if "prediction" not in data:
        errors.append("Prediction artifact missing prediction text")
    return errors


def _validate_learning(data: Dict[str, Any]) -> List[str]:
    errors = []
    if "insight" not in data and "pattern" not in data:
        errors.append("Learning artifact missing insight or pattern")
    return errors
