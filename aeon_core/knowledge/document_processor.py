from __future__ import annotations
import uuid
import time
import re
from dataclasses import dataclass, field
from typing import Optional
from .knowledge_models import KnowledgeSourceExperience, SourceType, ProcessingStatus


@dataclass
class DocumentFragment:
    fragment_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    text: str = ""
    chapter: str = ""
    section: str = ""
    position: int = 0
    source_reference: str = ""
    confidence: float = 0.5
    word_count: int = 0
    language: str = ""

    def to_dict(self) -> dict:
        return {
            "fragment_id": self.fragment_id,
            "text_preview": self.text[:200],
            "chapter": self.chapter,
            "section": self.section,
            "position": self.position,
            "source_reference": self.source_reference,
            "confidence": self.confidence,
            "word_count": self.word_count,
            "language": self.language,
        }


class DocumentProcessor:

    def __init__(self):
        self.min_fragment_length: int = 20
        self.max_fragment_length: int = 2000
        self.supported_types: set[SourceType] = {
            SourceType.TXT, SourceType.HTML, SourceType.USER_INPUT,
            SourceType.WEB_SCRAPE, SourceType.FILE_UPLOAD,
        }

    def process(self, source: KnowledgeSourceExperience) -> list[DocumentFragment]:
        if not source.raw_content.strip():
            return []

        source.processing_status = ProcessingStatus.PARSING

        fragments = self._segment_text(source.raw_content, source.metadata.filename)

        for i, frag in enumerate(fragments):
            frag.position = i
            frag.source_reference = source.metadata.source_id

        source.fragment_count = len(fragments)
        source.processing_status = ProcessingStatus.SEGMENTED

        return fragments

    def _segment_text(self, text: str, filename: str = "") -> list[DocumentFragment]:
        fragments = []
        lines = text.split("\n")
        current_chapter = "introduction"
        current_section = ""
        buffer = []

        for line in lines:
            stripped = line.strip()

            chapter_match = re.match(r"^(?:chapter|capitolo|sezione|section)\s+(\d+)\s*[.:]?\s*(.*)$", stripped, re.IGNORECASE)
            if chapter_match:
                if buffer:
                    frag = self._make_fragment(buffer, current_chapter, current_section)
                    if frag:
                        fragments.append(frag)
                    buffer = []
                current_chapter = f"chapter_{chapter_match.group(1)}"
                current_section = chapter_match.group(2).strip() or current_section
                continue

            section_match = re.match(r"^#{1,3}\s+(.+)$", stripped)
            if section_match:
                if buffer:
                    frag = self._make_fragment(buffer, current_chapter, current_section)
                    if frag:
                        fragments.append(frag)
                    buffer = []
                current_section = section_match.group(1).strip()
                continue

            if stripped:
                buffer.append(stripped)
            elif buffer:
                frag = self._make_fragment(buffer, current_chapter, current_section)
                if frag:
                    fragments.append(frag)
                buffer = []

        if buffer:
            frag = self._make_fragment(buffer, current_chapter, current_section)
            if frag:
                fragments.append(frag)

        return fragments

    def _make_fragment(self, lines: list[str], chapter: str, section: str) -> Optional[DocumentFragment]:
        text = " ".join(lines)
        text = re.sub(r"\s+", " ", text).strip()
        words = text.split()
        word_count = len(words)

        if word_count < 3:
            return None

        if len(text) > self.max_fragment_length:
            text = text[:self.max_fragment_length]

        return DocumentFragment(
            text=text,
            chapter=chapter,
            section=section,
            word_count=word_count,
            confidence=min(0.9, 0.3 + word_count * 0.001),
        )
