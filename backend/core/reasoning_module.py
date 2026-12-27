from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set

import numpy as np

from core.evolutionary_memory import EvolutionaryMemory
from models.state import ReasoningOutput

# Small LOCAL set of generic function words that must not count as a semantic
# match between a query and a memory item. Everything else is derived from the
# real text (deterministic, no LLM, no remote embeddings).
_STOPWORDS: frozenset = frozenset({
    "perche", "perché", "quale", "quali", "come", "cosa", "che", "dove",
    "quando", "quanto", "quanti", "quante", "questo", "questa", "questi",
    "queste", "quello", "quella", "quelli", "quelle", "della", "delle",
    "dello", "degli", "dei", "della", "della", "alla", "alle", "allo",
    "agli", "dalla", "dalle", "sulla", "sulle", "nella", "nelle", "con",
    "senza", "per", "tra", "fra", "anche", "solo", "piu", "più", "molto",
    "molti", "essere", "avere", "stato", "sono", "ma", "se", "poi", "ora",
})


def _meaningful_tokens(text: str) -> Set[str]:
    """Deterministic local tokenization: lowercased words of length >= 3 minus
    the generic stopword set. The ONLY semantic signal used by the deduction
    matching — real text, no fabricated similarity."""
    tokens = set(re.findall(r"[a-zàèéìòù]{3,}", (text or "").lower()))
    return tokens - _STOPWORDS


class ReasoningModule:
    def __init__(self, memory: EvolutionaryMemory, embed_fn=None) -> None:
        self.memory = memory
        self.embed_fn = embed_fn or (lambda x: np.zeros(64))
        self.reasoning_history: List[ReasoningOutput] = []
        self.total_operations: int = 0

    def deduce(self, premises: List[str], query: str) -> ReasoningOutput:
        self.total_operations += 1
        conclusion_parts = []
        supporting = []
        gaps = []
        evidence_units: List[Dict[str, Any]] = []
        query_tokens = _meaningful_tokens(query)
        from core.integrity.gate import enabled
        from core.integrity.noise import usable

        clean = enabled()

        for premise in premises:
            emb = self.embed_fn(premise)
            items = self.memory.retrieve(emb, top_k=3)
            matched = None
            for item in items:
                if item.confidence > 0.5 and query_tokens & _meaningful_tokens(item.content):
                    matched = item
                    break
            text = matched.content if matched is not None else ""
            if matched is not None and clean:
                # A page of a book is not a premise: only its whole sentences on the subject are.
                text = " ".join(usable(matched.content, query_tokens, limit=1))
                if not text or text in conclusion_parts:
                    matched = None
            if matched is not None:
                conclusion_parts.append(text)
                supporting.append(f"From memory: {text[:100]}")
                evidence_units.append({
                    "text": text[:100],
                    "confidence": round(float(matched.confidence), 4),
                })
            else:
                gaps.append(f"No direct knowledge linking: {premise[:50]}")

        if conclusion_parts:
            conclusion = " | ".join(conclusion_parts[:3])
            confidence = min(0.9, 0.5 + 0.1 * len(conclusion_parts))
        else:
            # NO SEMANTIC OUTPUT: no query↔memory relevance was established.
            # An empty conclusion must not be treated as a confident answer by
            # the caller (_reasoning_conclusion_text returns "" and the
            # reasoning loop continues with the existing fallback).
            conclusion = ""
            confidence = 0.0

        output = ReasoningOutput(
            reasoning_type="deduction",
            premises=premises,
            conclusion=conclusion,
            confidence=confidence,
            supporting_evidence=supporting[:3],
            knowledge_gaps=gaps[:3],
            evidence_units=evidence_units,
        )
        self.reasoning_history.append(output)
        if len(self.reasoning_history) > 200:
            self.reasoning_history = self.reasoning_history[-100:]
        return output

    def induce(self, observations: List[str]) -> ReasoningOutput:
        self.total_operations += 1
        patterns = []
        supporting = []
        gaps = []

        for obs in observations:
            emb = self.embed_fn(obs)
            items = self.memory.retrieve(emb, top_k=5)
            for item in items:
                if item.confidence > 0.4:
                    patterns.append(item.content)
                    supporting.append(f"Pattern: {item.content[:100]}")
                    break

        if len(patterns) >= 2:
            shared = self._find_common_concepts(patterns)
            if shared:
                conclusion = f"Induced pattern: {shared}"
                confidence = min(0.8, 0.3 + 0.15 * len(patterns))
            else:
                conclusion = f"Observed {len(patterns)} related patterns but no common abstraction found"
                confidence = 0.4
        else:
            conclusion = "Insufficient observations to induce a pattern"
            confidence = 0.15
            gaps.append("Need more related observations")

        output = ReasoningOutput(
            reasoning_type="induction",
            premises=observations,
            conclusion=conclusion,
            confidence=confidence,
            supporting_evidence=supporting[:5],
            knowledge_gaps=gaps,
        )
        self.reasoning_history.append(output)
        if len(self.reasoning_history) > 200:
            self.reasoning_history = self.reasoning_history[-100:]
        return output

    def compare(self, items: List[str]) -> ReasoningOutput:
        self.total_operations += 1
        embeddings = [self.embed_fn(item) for item in items]
        similarities = []
        supporting = []
        gaps = []

        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                sim = float(np.dot(embeddings[i], embeddings[j]) / (
                    np.linalg.norm(embeddings[i]) * np.linalg.norm(embeddings[j]) + 1e-8
                ))
                similarities.append((items[i][:50], items[j][:50], sim))

        if similarities:
            similarities.sort(key=lambda x: x[2], reverse=True)
            most_similar = similarities[0]
            conclusion = (
                f"Most similar: '{most_similar[0]}' <-> '{most_similar[1]}' "
                f"(similarity: {most_similar[2]:.2f})"
            )
            confidence = 0.5 + 0.3 * most_similar[2]
            for a, b, sim in similarities[:3]:
                supporting.append(f"Similarity {sim:.2f}: {a} vs {b}")
        else:
            conclusion = "Nothing to compare"
            confidence = 0.1

        output = ReasoningOutput(
            reasoning_type="comparison",
            premises=items,
            conclusion=conclusion,
            confidence=min(0.95, confidence),
            supporting_evidence=supporting,
            knowledge_gaps=gaps,
        )
        self.reasoning_history.append(output)
        if len(self.reasoning_history) > 200:
            self.reasoning_history = self.reasoning_history[-100:]
        return output

    def analogize(self, source: str, target: str) -> ReasoningOutput:
        self.total_operations += 1
        source_emb = self.embed_fn(source)
        target_emb = self.embed_fn(target)

        source_items = self.memory.retrieve(source_emb, top_k=5)
        target_items = self.memory.retrieve(target_emb, top_k=5)

        analogies = []
        supporting = []
        gaps = []

        for s_item in source_items:
            for t_item in target_items:
                sim = float(np.dot(s_item.embedding, t_item.embedding) / (
                    np.linalg.norm(s_item.embedding) * np.linalg.norm(t_item.embedding) + 1e-8
                ))
                if sim > 0.4:
                    analogies.append((s_item.content[:80], t_item.content[:80], sim))

        if analogies:
            analogies.sort(key=lambda x: x[2], reverse=True)
            conclusion = (
                f"Analogy found: '{source[:50]}' relates to '{target[:50]}' "
                f"via {len(analogies)} shared patterns"
            )
            confidence = 0.4 + 0.4 * analogies[0][2]
            for s, t, sim in analogies[:3]:
                supporting.append(f"Analogy (sim={sim:.2f}): {s} -> {t}")
        else:
            sim = float(np.dot(source_emb, target_emb) / (
                np.linalg.norm(source_emb) * np.linalg.norm(target_emb) + 1e-8
            ))
            if sim > 0.5:
                conclusion = f"Domains share semantic similarity ({sim:.2f}) but no relational analogy found"
                confidence = 0.3
            else:
                conclusion = "No meaningful analogy found between the domains"
                confidence = 0.1
                gaps.append("Need more knowledge in one or both domains")

        output = ReasoningOutput(
            reasoning_type="analogy",
            premises=[source, target],
            conclusion=conclusion,
            confidence=min(0.95, confidence),
            supporting_evidence=supporting[:3],
            knowledge_gaps=gaps,
        )
        self.reasoning_history.append(output)
        if len(self.reasoning_history) > 200:
            self.reasoning_history = self.reasoning_history[-100:]
        return output

    def search_solutions(self, problem: str, max_solutions: int = 3) -> List[ReasoningOutput]:
        self.total_operations += 1
        emb = self.embed_fn(problem)
        items = self.memory.retrieve(emb, top_k=10)

        solutions = []
        seen = set()
        for item in items:
            if len(solutions) >= max_solutions:
                break
            key = item.content[:80]
            if key in seen:
                continue
            seen.add(key)
            output = ReasoningOutput(
                reasoning_type="solution_search",
                premises=[problem],
                conclusion=item.content[:200],
                confidence=item.confidence * 0.8,
                supporting_evidence=[f"From {item.source}: {item.content[:100]}"],
                knowledge_gaps=[],
            )
            solutions.append(output)
            self.reasoning_history.append(output)

        if not solutions:
            output = ReasoningOutput(
                reasoning_type="solution_search",
                premises=[problem],
                conclusion="No solutions found in current knowledge",
                confidence=0.05,
                supporting_evidence=[],
                knowledge_gaps=["No relevant knowledge for this problem"],
            )
            solutions.append(output)
            self.reasoning_history.append(output)

        if len(self.reasoning_history) > 200:
            self.reasoning_history = self.reasoning_history[-100:]
        return solutions

    def _find_common_concepts(self, texts: List[str]) -> Optional[str]:
        if not texts:
            return None
        word_sets = [set(t.lower().split()[:20]) for t in texts]
        common = word_sets[0]
        for ws in word_sets[1:]:
            common = common & ws
        common = {w for w in common if len(w) > 3}
        if common:
            return ", ".join(sorted(common)[:5])
        return None

    def get_state(self) -> Dict[str, Any]:
        recent = self.reasoning_history[-20:] if self.reasoning_history else []
        return {
            "total_operations": self.total_operations,
            "recent_reasoning": [
                {"type": r.reasoning_type, "conclusion": r.conclusion[:100],
                 "confidence": r.confidence}
                for r in recent
            ],
            "reasoning_count_by_type": self._count_by_type(),
        }

    def _count_by_type(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for r in self.reasoning_history:
            counts[r.reasoning_type] = counts.get(r.reasoning_type, 0) + 1
        return counts
