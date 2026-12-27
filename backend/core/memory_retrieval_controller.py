from __future__ import annotations

import logging
from typing import Any, Dict, List

import numpy as np

from core.error_handling import log_silent_error
from core.procedural_memory import ANSWER_PROCEDURE_CATEGORY

log = logging.getLogger("aeon.memory_retrieval")


class MemoryRetrievalController:
    """Unified retrieval controller that aggregates multiple memory stores.

    Aggregates results from:
    - CognitiveMemoryController (semantic/episodic/concept stores + EvolutionaryMemory)
    - SemanticMemorySystem (KG keyword search)
    - SymbolMemory (symbol disambiguation)
    - ProceduralMemory (procedure search)

    Returns a single ranked list of memory items with source attribution.
    """

    def __init__(
        self,
        cmc: Any = None,
        semantic_memory: Any = None,
        symbol_memory: Any = None,
        procedural_memory: Any = None,
        embed_fn=None,
    ):
        self.cmc = cmc
        self.semantic_memory = semantic_memory
        self.symbol_memory = symbol_memory
        self.procedural_memory = procedural_memory
        self.embed_fn = embed_fn or (lambda x: np.zeros(64))

    def retrieve(self, query: str, embedding: np.ndarray, top_k: int = 5) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        seen_content = set()

        if self.cmc is not None and hasattr(self.cmc, "activate"):
            try:
                cmc_hits = self.cmc.activate(query, embedding)
                for hit in (cmc_hits or [])[:top_k]:
                    content = str(hit.get("content") or hit.get("text") or "").strip()
                    if not content or content in seen_content:
                        continue
                    seen_content.add(content)
                    results.append({
                        "content": content,
                        "score": float(hit.get("score", hit.get("confidence", 0.5))),
                        "source": "cmc",
                        "metadata": hit,
                    })
            except Exception:
                log_silent_error("memory_retrieval", "cmc", exc=True)

        if self.semantic_memory is not None and hasattr(self.semantic_memory, "search"):
            try:
                sm_hits = self.semantic_memory.search(embedding, top_k=top_k)
                for hit in (sm_hits or [])[:top_k]:
                    label = str(getattr(hit, "label", "") or getattr(hit, "name", "") or "").strip()
                    if not label or label in seen_content:
                        continue
                    seen_content.add(label)
                    results.append({
                        "content": label,
                        "score": float(getattr(hit, "confidence", 0.5)),
                        "source": "semantic_memory",
                        "metadata": {"node_type": getattr(hit, "node_type", getattr(hit, "type", ""))},
                    })
            except Exception:
                log_silent_error("memory_retrieval", "semantic_memory", exc=True)

        if self.symbol_memory is not None and hasattr(self.symbol_memory, "disambiguate"):
            try:
                tokens = [t.strip(".,!?;:") for t in query.lower().split() if t.strip()]
                for token in tokens[:3]:
                    disambig = self.symbol_memory.disambiguate(token, "it", embedding, query)
                    if disambig:
                        sym = str(disambig.get("symbol") or token).strip()
                        if sym and sym not in seen_content:
                            seen_content.add(sym)
                            results.append({
                                "content": sym,
                                "score": float(disambig.get("score", 0.3)),
                                "source": "symbol_memory",
                                "metadata": disambig,
                            })
            except Exception:
                log_silent_error("memory_retrieval", "symbol_memory", exc=True)

        if self.procedural_memory is not None and hasattr(self.procedural_memory, "search"):
            try:
                proc_hits = self.procedural_memory.search(query, top_k=3)
                proc_hits = [h for h in (proc_hits or [])
                             if getattr(h, "category", "") != ANSWER_PROCEDURE_CATEGORY]
                for hit in proc_hits[:3]:
                    name = str(getattr(hit, "name", "") or getattr(hit, "title", "") or "").strip()
                    if not name or name in seen_content:
                        continue
                    seen_content.add(name)
                    results.append({
                        "content": name,
                        "score": float(getattr(hit, "confidence", 0.4)),
                        "source": "procedural_memory",
                        "metadata": {"procedure": name},
                    })
            except Exception:
                log_silent_error("memory_retrieval", "procedural_memory", exc=True)

        results.sort(key=lambda r: r.get("score", 0.0), reverse=True)
        return results[:top_k]

    def get_state(self) -> Dict[str, Any]:
        return {
            "cmc_connected": self.cmc is not None,
            "semantic_memory_connected": self.semantic_memory is not None,
            "symbol_memory_connected": self.symbol_memory is not None,
            "procedural_memory_connected": self.procedural_memory is not None,
        }
