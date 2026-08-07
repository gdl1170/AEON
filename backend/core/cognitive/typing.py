"""
Cognitive artifact typing for AEON.

Pure additive module: introduces an explicit cognitive classification for every
artifact produced by the system (Observation, Pattern, Candidate Knowledge,
Validated Knowledge, Knowledge Graph node, Retrieval Context, Reasoning Trace,
Response) together with promotion rules and a unified source classifier.

It never modifies existing modules: other modules import from here, the shared
source sets replace duplicated local constants with identical content.
"""

from __future__ import annotations

import enum
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


class CognitiveArtifactType(str, enum.Enum):
    """The cognitive category an artifact belongs to."""

    OBSERVATION = "observation"
    """Raw external event (document, input, sensor, web, import). Not knowledge."""

    PATTERN = "pattern"
    """Semantic Learning output. Usable exclusively by the KAE."""

    CANDIDATE_KNOWLEDGE = "candidate_knowledge"
    """Proposed, non-consolidated knowledge (pending/conflicting)."""

    VALIDATED_KNOWLEDGE = "validated_knowledge"
    """Verified knowledge, eligible for the Knowledge Graph."""

    KNOWLEDGE = "knowledge"
    """Consolidated Knowledge Graph node. The only permanent knowledge form."""

    RETRIEVAL_CONTEXT = "retrieval_context"
    """Temporary information recovered during a query. Never evidence."""

    REASONING_TRACE = "reasoning_trace"
    """Inferential chain (premises, rule, inferences, conclusion)."""

    RESPONSE = "response"
    """Temporary manifestation of cognitive state. Never knowledge."""

    CACHE = "cache"
    """Cached artifact. Never knowledge, never evidence."""

    EPISODIC_MEMORY = "episodic_memory"
    """Episodic record. Never evidence, never promotable."""

    LEARNING_SIGNAL = "learning_signal"
    """Pattern/hypothesis/curiosity/knowledge-gap signal."""


# ── Promotion pipeline ────────────────────────────────────────────────────────
# Only the KAE may promote an artifact; jumps are forbidden.

PROMOTION_ORDER: List[CognitiveArtifactType] = [
    CognitiveArtifactType.OBSERVATION,
    CognitiveArtifactType.PATTERN,
    CognitiveArtifactType.CANDIDATE_KNOWLEDGE,
    CognitiveArtifactType.VALIDATED_KNOWLEDGE,
    CognitiveArtifactType.KNOWLEDGE,
]

# Artifacts that may never be promoted along the knowledge pipeline.
NON_PROMOTABLE: frozenset = frozenset({
    CognitiveArtifactType.RESPONSE,
    CognitiveArtifactType.RETRIEVAL_CONTEXT,
    CognitiveArtifactType.EPISODIC_MEMORY,
    CognitiveArtifactType.CACHE,
})

# Only the Knowledge Acquisition Engine may promote pattern -> candidate.
PROMOTION_AUTHORIZED_PRODUCERS: Dict[CognitiveArtifactType, Optional[str]] = {
    CognitiveArtifactType.OBSERVATION: None,
    CognitiveArtifactType.PATTERN: "knowledge_acquisition_engine",
    CognitiveArtifactType.CANDIDATE_KNOWLEDGE: None,
    CognitiveArtifactType.VALIDATED_KNOWLEDGE: None,
}


def next_stage(artifact_type: CognitiveArtifactType) -> Optional[CognitiveArtifactType]:
    """Return the single allowed promotion target, or None if not promotable."""
    if artifact_type not in PROMOTION_ORDER:
        return None
    idx = PROMOTION_ORDER.index(artifact_type)
    if idx + 1 >= len(PROMOTION_ORDER):
        return None
    return PROMOTION_ORDER[idx + 1]


def can_promote(
    artifact_type: CognitiveArtifactType,
    producer: str = "",
) -> bool:
    """An artifact can be promoted only one stage at a time, along the pipeline.

    Response, Retrieval Context, Episodic Memory and Cache are never promotable.
    Patterns may be promoted exclusively by the Knowledge Acquisition Engine.
    """
    if artifact_type in NON_PROMOTABLE:
        return False
    required = PROMOTION_AUTHORIZED_PRODUCERS.get(artifact_type)
    if required is not None:
        return (producer or "").lower() == required
    return next_stage(artifact_type) is not None


# ── Unified source classification ────────────────────────────────────────────
# Single shared source sets (previously duplicated in response_composer and
# cognitive_router with byte-identical content).

TEMPORARY_SOURCES: frozenset = frozenset({
    "memory_ephemeral", "ephemeral", "hypothesis", "web_cache", "web cache",
    "conversation", "conversazioni", "conversation_memory", "user_statement",
    "llm_answer", "cache", "context", "working_memory",
})

# Aliases kept for backward compatibility with existing imports.
_TEMPORARY_SOURCES: frozenset = TEMPORARY_SOURCES
_EVIDENCE_SOURCE_NAMES: frozenset = TEMPORARY_SOURCES

DOCUMENTARY_KEYWORDS: frozenset = frozenset({
    "document", "doc", "manuale", "manual", "articolo", "article", "paper",
    "repository", "dataset", "database", "report", "libro", "book",
    "manual", "schema", "specification", "wiki", "docx", "pdf", "markdown",
})

LEARNING_SIGNAL_SOURCES: frozenset = frozenset({
    "pattern", "hypothesis", "curiosity", "knowledge_gap", "gap",
    "candidate", "conflict", "experiment",
})


def classify_source(source: str) -> str:
    """Classify a source string as 'evidence', 'context' or 'learning_signal'.

    - evidence:      documentary, validated sources only;
    - context:       query, episodic memory, cache, retrieval, history;
    - learning_signal: patterns, hypotheses, curiosity, knowledge gaps.
    """
    s = (source or "").strip().lower()
    if not s:
        return "context"
    if any(s in k for k in LEARNING_SIGNAL_SOURCES) or any(k in s for k in LEARNING_SIGNAL_SOURCES):
        return "learning_signal"
    if s in TEMPORARY_SOURCES:
        return "context"
    if any(k in s for k in DOCUMENTARY_KEYWORDS):
        return "evidence"
    if s in {
        "evidence", "knowledge_graph", "kg", "ontology", "validated",
        "manual", "repo", "source",
    }:
        return "evidence"
    return "context"


def is_temporary_source(source: str) -> bool:
    return (source or "").lower() in TEMPORARY_SOURCES


def is_documentary_source(source: str) -> bool:
    s = (source or "").lower()
    return any(k in s for k in DOCUMENTARY_KEYWORDS)


@dataclass
class ArtifactMetadata:
    """Observability metadata attached to every cognitive artifact."""

    artifact_type: CognitiveArtifactType
    producer: str = ""
    """Module that produced the artifact."""
    memory: str = ""
    """Memory of belonging (episodic/semantic/consolidated/KG/cache)."""
    validation_level: str = ""
    """pending/validated/rejected/consolidated — empty when not applicable."""
    confidence: float = 0.0
    provenance: str = ""
    """Where the artifact came from."""
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "artifact_type": self.artifact_type.value,
            "producer": self.producer,
            "memory": self.memory,
            "validation_level": self.validation_level,
            "confidence": round(float(self.confidence), 4),
            "provenance": self.provenance,
            "created_at": self.created_at,
        }


def annotate(
    artifact: Dict[str, Any],
    artifact_type: CognitiveArtifactType,
    producer: str = "",
    memory: str = "",
    validation_level: str = "",
    confidence: Optional[float] = None,
    provenance: str = "",
) -> Dict[str, Any]:
    """Add cognitive metadata to an artifact dict (additive keys only)."""
    artifact["cognitive_metadata"] = ArtifactMetadata(
        artifact_type=artifact_type,
        producer=producer,
        memory=memory,
        validation_level=validation_level,
        confidence=confidence if confidence is not None else artifact.get("confidence", 0.0),
        provenance=provenance or artifact.get("source", ""),
    ).to_dict()
    return artifact
