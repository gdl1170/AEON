from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set


@dataclass
class Phoneme:
    symbol: str
    frequency: float = 0.0
    first_seen: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {"symbol": self.symbol, "frequency": round(self.frequency, 4)}


class PhonologyLayer:
    def __init__(self) -> None:
        self.phonemes: Dict[str, Phoneme] = {}
        self.token_cache: Dict[str, List[str]] = {}
        self._total_tokens: int = 0

    def tokenize(self, text: str) -> List[str]:
        text = text.lower().strip()
        if text in self.token_cache:
            return list(self.token_cache[text])
        tokens = re.findall(r"[a-zA-ZàèéìòùÀÈÉÌÒÙ]+|[0-9]+|[^\w\s]", text)
        tokens = [t for t in tokens if t.strip()]
        self.token_cache[text] = tokens
        self._total_tokens += len(tokens)
        for token in tokens:
            for symbol in token[:8]:
                if symbol not in self.phonemes:
                    self.phonemes[symbol] = Phoneme(symbol=symbol)
                self.phonemes[symbol].frequency += 1.0 / max(len(tokens), 1)
        return tokens

    def get_symbol_embedding(self, symbol: str, dim: int = 16) -> List[float]:
        seed = int(hashlib.md5(symbol.encode()).hexdigest(), 16) % (2**31)
        import numpy as np
        rng = np.random.RandomState(seed)
        return rng.randn(dim).tolist()

    def get_state(self) -> Dict:
        return {
            "phonemes": len(self.phonemes),
            "total_tokens": self._total_tokens,
            "top_symbols": sorted(
                [p.to_dict() for p in self.phonemes.values()],
                key=lambda x: -x["frequency"],
            )[:20],
        }
