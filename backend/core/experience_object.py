from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

import numpy as np

from models.epistemic_models import EpistemicKind


class SourceType(str, Enum):
    USER_MESSAGE = "user_message"
    FILE = "file"
    WEB_PAGE = "web_page"
    SYSTEM_EVENT = "system_event"
    EXPLORATION = "exploration"
    REASONING = "reasoning"
    REFLECTION = "reflection"


class EpistemicStatus(str, Enum):
    """Surface-level epistemic status detected from the utterance itself.
    Distinct from the canonical EpistemicKind used by the belief store;
    use to_epistemic_kind() when data crosses into beliefs (single mapping
    point, so the two enums cannot drift apart)."""
    OBSERVED = "observed"
    REPORTED = "reported"
    INFERRED = "inferred"
    HYPOTHESIZED = "hypothesized"
    VERIFIED = "verified"
    CONTRADICTED = "contradicted"
    UNCERTAIN = "uncertain"

    def to_epistemic_kind(self) -> EpistemicKind:
        return {
            EpistemicStatus.OBSERVED: EpistemicKind.OBSERVATION,
            EpistemicStatus.REPORTED: EpistemicKind.CLAIM,
            EpistemicStatus.INFERRED: EpistemicKind.INFERENCE,
            EpistemicStatus.HYPOTHESIZED: EpistemicKind.HYPOTHESIS,
            EpistemicStatus.VERIFIED: EpistemicKind.FACT,
            EpistemicStatus.CONTRADICTED: EpistemicKind.CONFLICT,
            EpistemicStatus.UNCERTAIN: EpistemicKind.UNKNOWN,
        }[self]


class InteractionMode(str, Enum):
    ANALYSIS = "analysis"
    TEMPORARY = "temporary"
    PERSISTENT = "persistent"
    LEARNING = "learning"
    RESEARCH = "research"


@dataclass
class EpistemicMetadata:
    source_type: SourceType = SourceType.USER_MESSAGE
    epistemic_status: EpistemicStatus = EpistemicStatus.UNCERTAIN
    reliability: float = 0.5
    temporality: float = 0.5
    entities: List[str] = field(default_factory=list)
    domain: str = ""
    language: str = "it"
    contradictions: List[str] = field(default_factory=list)
    supporting_evidence: List[str] = field(default_factory=list)
    confidence: float = 0.5
    source_name: str = ""
    source_url: str = ""
    extracted_at: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def epistemic_kind(self) -> EpistemicKind:
        """Canonical kind carried by this metadata (converted on read from the
        surface status, so the value is always consistent with the belief
        store)."""
        return self.epistemic_status.to_epistemic_kind()


@dataclass
class ExperienceObject:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)
    raw_input: str = ""
    embedding: Optional[np.ndarray] = None
    intent: str = ""
    mode: InteractionMode = InteractionMode.ANALYSIS
    context: Dict[str, Any] = field(default_factory=dict)
    epistemic: EpistemicMetadata = field(default_factory=EpistemicMetadata)
    derived_concepts: List[str] = field(default_factory=list)
    knowledge_gaps: List[str] = field(default_factory=list)
    related_experience_ids: List[str] = field(default_factory=list)
    novelty_score: float = 0.0
    surprise_score: float = 0.0
    processed: bool = False
    response: str = ""
    response_embedding: Optional[np.ndarray] = None
    learning_value: float = 0.0
    was_consolidated: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "raw_input": self.raw_input[:200] if self.raw_input else "",
            "intent": self.intent,
            "mode": self.mode.value,
            "source_type": self.epistemic.source_type.value if self.epistemic else "unknown",
            "epistemic_status": self.epistemic.epistemic_status.value if self.epistemic else "uncertain",
            "novelty": round(self.novelty_score, 3),
            "surprise": round(self.surprise_score, 3),
            "derived_concepts": self.derived_concepts[:5],
            "knowledge_gaps": self.knowledge_gaps[:3],
            "learning_value": round(self.learning_value, 3),
            "was_consolidated": self.was_consolidated,
        }
