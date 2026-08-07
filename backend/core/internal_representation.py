from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


@dataclass
class InternalSymbol:
    code: str
    concept_label: str
    compressed_info: float
    experience_count: int
    created_at: float
    last_used: float
    human_translation: str
    confidence: float

    def to_dict(self) -> Dict:
        return {
            "code": self.code,
            "concept": self.concept_label[:40],
            "compression": round(self.compressed_info, 3),
            "experiences": self.experience_count,
            "translation": self.human_translation[:60],
            "confidence": round(self.confidence, 3),
        }


@dataclass
class InternalRepresentationState:
    total_symbols: int = 0
    avg_compression: float = 0.0
    total_activations: int = 0
    last_created: float = 0.0

    def to_dict(self) -> Dict:
        return {
            "total_symbols": self.total_symbols,
            "avg_compression": round(self.avg_compression, 3),
            "total_activations": self.total_activations,
        }


class InternalRepresentationEngine:
    """
    AEON internal symbolic system for cognitive compression.
    Pensiero != Linguaggio. AEON puo creare simboli interni
    per rappresentare concetti complessi in forma compatta.
    """

    def __init__(self):
        self.symbols: Dict[str, InternalSymbol] = {}
        self.human_map: Dict[str, str] = {}
        self.state = InternalRepresentationState()
        self._seq = 0

    def create_symbol(self, concept_label: str, description: str = "",
                      experiences: int = 1,
                      confidence: float = 0.5) -> InternalSymbol:
        for sym in self.symbols.values():
            if sym.concept_label.lower() == concept_label.lower():
                sym.experience_count += experiences
                sym.confidence = min(1.0, sym.confidence + 0.05)
                sym.last_used = time.time()
                self.state.total_activations += 1
                return sym

        self._seq += 1
        code = f"AEON:INT:{self._seq:04d}"

        description_chars = len(description) or max(len(concept_label), 10)
        compression_ratio = min(1.0, experiences / max(description_chars, 1) * 10)

        symbol = InternalSymbol(
            code=code,
            concept_label=concept_label,
            compressed_info=compression_ratio,
            experience_count=experiences,
            created_at=time.time(),
            last_used=time.time(),
            human_translation=concept_label,
            confidence=confidence,
        )
        self.symbols[code] = symbol
        self.human_map[code] = concept_label
        self.state.total_symbols = len(self.symbols)
        self.state.avg_compression = float(np.mean([s.compressed_info for s in self.symbols.values()] if self.symbols else [0.0]))
        self.state.last_created = time.time()
        self.state.total_activations += 1
        return symbol

    def resolve_symbol(self, code: str) -> Optional[str]:
        if code in self.symbols:
            self.symbols[code].last_used = time.time()
            self.state.total_activations += 1
            return self.symbols[code].human_translation
        if code in self.human_map:
            return self.human_map[code]
        return None

    def translate_to_human(self, internal_thought: str) -> str:
        for code, sym in self.symbols.items():
            if code in internal_thought:
                internal_thought = internal_thought.replace(code, sym.human_translation)
        return internal_thought

    def compress_concept_set(self, concept_labels: List[str],
                             descriptions: List[str]) -> InternalSymbol:
        joined_label = "::".join(concept_labels[:5])
        joined_desc = " | ".join(descriptions[:5])
        total_exp = sum(
            1 for s in self.symbols.values()
            if any(c.lower() in s.concept_label.lower() for c in concept_labels)
        )
        return self.create_symbol(
            f"[{joined_label}]",
            description=joined_desc,
            experiences=max(1, total_exp),
        )

    def get_compression_metrics(self) -> Dict:
        if not self.symbols:
            return {"avg_compression": 0, "total_symbols": 0}
        compressions = [s.compressed_info for s in self.symbols.values()]
        return {
            "avg_compression": round(float(np.mean(compressions)), 3),
            "total_symbols": len(self.symbols),
            "total_activations": self.state.total_activations,
            "symbols": [s.to_dict() for s in list(self.symbols.values())[-20:]],
        }

    def get_state(self) -> Dict:
        return self.state.to_dict()