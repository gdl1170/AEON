from __future__ import annotations
import uuid
import time
from enum import Enum
from dataclasses import dataclass, field
from typing import Optional


class SourceType(Enum):
    EPUB = "epub"
    PDF = "pdf"
    TXT = "txt"
    HTML = "html"
    USER_INPUT = "user_input"
    WEB_SCRAPE = "web_scrape"
    FILE_UPLOAD = "file_upload"


class ProcessingStatus(Enum):
    REGISTERED = "registered"
    PARSING = "parsing"
    SEGMENTED = "segmented"
    CONCEPTS_EXTRACTED = "concepts_extracted"
    VALIDATED = "validated"
    CONSOLIDATED = "consolidated"
    REJECTED = "rejected"
    FAILED = "failed"


@dataclass
class SourceMetadata:
    source_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    filename: str = ""
    origin: str = ""
    source_type: SourceType = SourceType.TXT
    timestamp: float = field(default_factory=time.time)
    author: str = ""
    domain: str = ""
    reliability: float = 0.5
    size_bytes: int = 0
    language: str = ""

    def to_dict(self) -> dict:
        return {
            "source_id": self.source_id,
            "filename": self.filename,
            "origin": self.origin,
            "source_type": self.source_type.value,
            "timestamp": self.timestamp,
            "author": self.author,
            "domain": self.domain,
            "reliability": self.reliability,
            "size_bytes": self.size_bytes,
            "language": self.language,
        }


@dataclass
class KnowledgeSourceExperience:
    experience_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    metadata: SourceMetadata = field(default_factory=SourceMetadata)
    raw_content: str = ""
    processing_status: ProcessingStatus = ProcessingStatus.REGISTERED
    fragment_count: int = 0
    concept_count: int = 0
    validated_count: int = 0
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "experience_id": self.experience_id,
            "metadata": self.metadata.to_dict(),
            "raw_length": len(self.raw_content),
            "processing_status": self.processing_status.value,
            "fragment_count": self.fragment_count,
            "concept_count": self.concept_count,
            "validated_count": self.validated_count,
            "error": self.error,
        }
