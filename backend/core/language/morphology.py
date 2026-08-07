from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple


@dataclass
class Morpheme:
    root: str
    variants: List[str] = field(default_factory=list)
    frequency: float = 0.0
    first_seen: float = field(default_factory=time.time)
    derivations: List[str] = field(default_factory=list)


COMMON_ROOTS: Dict[str, List[str]] = {
    "learn": ["learn", "learning", "learner", "learned"],
    "know": ["know", "knowledge", "known", "knowing"],
    "think": ["think", "thought", "thinking", "thinker"],
    "create": ["create", "creation", "creative", "creator"],
    "evolve": ["evolve", "evolution", "evolving", "evolutionary"],
    "connect": ["connect", "connection", "connected", "connecting"],
    "perceive": ["perceive", "perception", "perceptive", "perceiving"],
    "reason": ["reason", "reasoning", "reasoned", "reasonable"],
    "communicate": ["communicate", "communication", "communicative"],
    "understand": ["understand", "understanding", "understood"],
}


class MorphologyLayer:
    def __init__(self) -> None:
        self.morphemes: Dict[str, Morpheme] = {}
        self._word_to_root: Dict[str, str] = {}
        for root, variants in COMMON_ROOTS.items():
            m = Morpheme(root=root, variants=variants, frequency=0.1)
            self.morphemes[root] = m
            for v in variants:
                self._word_to_root[v] = root

    def analyze(self, word: str) -> Tuple[Optional[str], List[str]]:
        word = word.lower().strip()
        root = self._word_to_root.get(word)
        if root:
            m = self.morphemes[root]
            m.frequency += 0.01
            return root, m.variants
        for root, m in self.morphemes.items():
            if word.startswith(root) and len(word) > len(root):
                diff = word[len(root):]
                m.frequency += 0.005
                if diff not in m.derivations:
                    m.derivations.append(diff)
                return root, m.variants
        return None, []

    def learn_word(self, word: str, root: Optional[str] = None) -> str:
        word = word.lower().strip()
        if not word:
            return ""
        if root is None:
            root = word[:max(3, len(word) // 2)]
        if root not in self.morphemes:
            self.morphemes[root] = Morpheme(root=root)
        self.morphemes[root].frequency += 0.1
        if word not in self.morphemes[root].variants:
            self.morphemes[root].variants.append(word)
        self._word_to_root[word] = root
        return root

    def get_state(self) -> Dict:
        return {
            "morphemes": len(self.morphemes),
            "word_mappings": len(self._word_to_root),
            "top_roots": sorted(
                [{"root": m.root, "variants": len(m.variants), "freq": round(m.frequency, 3)}
                 for m in self.morphemes.values()],
                key=lambda x: -x["freq"],
            )[:15],
        }
