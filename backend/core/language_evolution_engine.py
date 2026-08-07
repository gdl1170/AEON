from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class SymbolMapping:
    symbol: str = ""
    concept_id: str = ""
    language: str = "it"
    confidence: float = 0.5
    first_seen: float = field(default_factory=time.time)
    usage_count: int = 0


@dataclass
class SemanticEvolution:
    concept_id: str = ""
    previous_meanings: List[str] = field(default_factory=list)
    current_meaning: str = ""
    drift_amount: float = 0.0
    last_shift: float = field(default_factory=time.time)


class LanguageEvolutionEngine:
    def __init__(self) -> None:
        self.symbols: Dict[str, SymbolMapping] = {}
        self.evolutions: Dict[str, SemanticEvolution] = {}
        self.total_meanings_learned = 0
        self.total_disambiguations = 0
        self.total_symbols_created = 0

    def link_concept_to_symbol(self, symbol: str, concept_id: str,
                                 language: str = "it") -> str:
        key = f"{symbol}:{concept_id}:{language}"
        if key not in self.symbols:
            self.symbols[key] = SymbolMapping(
                symbol=symbol,
                concept_id=concept_id,
                language=language,
            )
            self.total_symbols_created += 1
            if concept_id not in self.evolutions:
                self.evolutions[concept_id] = SemanticEvolution(
                    concept_id=concept_id,
                    current_meaning=symbol,
                )
                self.total_meanings_learned += 1
        else:
            self.symbols[key].usage_count += 1
        return key

    def find_symbol(self, concept_id: str, language: str = "it") -> Optional[str]:
        for mapping in self.symbols.values():
            if mapping.concept_id == concept_id and mapping.language == language:
                return mapping.symbol
        return None

    def find_concept(self, symbol: str, language: str = "it") -> Optional[str]:
        keys = [k for k, m in self.symbols.items()
                if m.symbol == symbol and m.language == language]
        if not keys:
            return None
        # return the most used concept for this symbol
        best = max(keys, key=lambda k: self.symbols[k].usage_count)
        return self.symbols[best].concept_id

    def record_semantic_drift(self, concept_id: str, old_meaning: str,
                                new_meaning: str, drift: float) -> None:
        if concept_id not in self.evolutions:
            self.evolutions[concept_id] = SemanticEvolution(concept_id=concept_id)
        evo = self.evolutions[concept_id]
        evo.previous_meanings.append(evo.current_meaning or old_meaning)
        if len(evo.previous_meanings) > 10:
            evo.previous_meanings = evo.previous_meanings[-5:]
        evo.current_meaning = new_meaning
        evo.drift_amount = drift
        evo.last_shift = time.time()
        self.total_meanings_learned += 1

    def disambiguate(self, symbol: str, context_concepts: List[str],
                      language: str = "it") -> Optional[str]:
        candidates = [
            m for m in self.symbols.values()
            if m.symbol == symbol and m.language == language
        ]
        if len(candidates) <= 1:
            return candidates[0].concept_id if candidates else None
        scored = []
        for cand in candidates:
            match = sum(1 for c in context_concepts if c == cand.concept_id)
            scored.append((match, cand.confidence, cand.usage_count, cand))
        scored.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
        self.total_disambiguations += 1
        return scored[0][3].concept_id if scored else None

    def get_state(self) -> Dict[str, Any]:
        return {
            "total_symbols": len(self.symbols),
            "total_evolutions": len(self.evolutions),
            "total_meanings_learned": self.total_meanings_learned,
            "total_disambiguations": self.total_disambiguations,
            "total_symbols_created": self.total_symbols_created,
            "recent_evolutions": [
                {
                    "concept_id": e.concept_id,
                    "current_meaning": e.current_meaning,
                    "drift": round(e.drift_amount, 4),
                }
                for e in list(self.evolutions.values())[-5:]
            ],
        }

    def reset(self) -> None:
        self.symbols.clear()
        self.evolutions.clear()
        self.total_meanings_learned = 0
        self.total_disambiguations = 0
        self.total_symbols_created = 0
