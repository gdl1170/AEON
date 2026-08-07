from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import numpy as np

from models.state import CognitiveKnowledgeState

log = logging.getLogger("aeon")


class KnowledgeSufficiencyEngine:
    """Evaluates whether AEON has enough knowledge to answer a query.

    Query → Concept Extraction → Memory Search → Knowledge Evaluation → Confidence Analysis
    """

    MIN_CONFIDENCE_TO_ANSWER = 0.3
    MIN_ITEMS_TO_ANSWER = 1

    def __init__(self, memory=None, ontology=None, knowledge_graph=None):
        self._memory = memory
        self._ontology = ontology
        self._knowledge_graph = knowledge_graph

    def evaluate(
        self,
        query: str,
        embedding: np.ndarray,
        top_k: int = 5,
        normalized_query: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Evaluate knowledge sufficiency — uses normalized entities/concepts if available."""
        if normalized_query:
            extracted_concepts = normalized_query.search_terms or normalized_query.concepts or normalized_query.entities
        else:
            extracted_concepts = self._extract_concepts(query)
        memory_results = self._search_memory(embedding, top_k)
        knowledge_eval = self._evaluate_knowledge(memory_results, extracted_concepts)
        confidence = self._analyze_confidence(memory_results, knowledge_eval)

        missing_info = self._identify_missing(extracted_concepts, memory_results)
        recommended = self._recommend_action(knowledge_eval, confidence, missing_info)

        return {
            "query": query[:100],
            "knowledge_available": knowledge_eval["has_knowledge"],
            "confidence": round(confidence, 4),
            "missing_information": missing_info,
            "recommended_action": recommended,
            "requested_entities": normalized_query.entities if normalized_query else [],
            "candidate_knowledge_found": [
                {
                    "id": getattr(m, 'id', ''),
                    "content": (getattr(m, 'content', '') or '')[:100],
                    "confidence": getattr(m, 'confidence', 0),
                    "knowledge_state": getattr(m, 'knowledge_state', 'unknown'),
                    "source": getattr(m, 'source', ''),
                }
                for m in memory_results[:5]
            ],
            "coverage_score": round(knowledge_eval.get("coverage_ratio", 0), 4),
            "details": {
                "concepts_extracted": extracted_concepts,
                "memory_matches": len(memory_results),
                "knowledge_evaluation": knowledge_eval,
                "confidence_analysis": {
                    "memory_confidence": knowledge_eval.get("avg_memory_confidence", 0),
                    "coverage_ratio": knowledge_eval.get("coverage_ratio", 0),
                    "validated_ratio": knowledge_eval.get("validated_ratio", 0),
                },
            },
        }

    def _extract_concepts(self, query: str) -> List[str]:
        """Extract key concepts from query text."""
        stop_words = {"il", "lo", "la", "i", "gli", "le", "un", "uno", "una",
                      "del", "dello", "della", "dei", "degli", "delle",
                      "al", "allo", "alla", "ai", "agli", "alle",
                      "dal", "dallo", "dalla", "dai", "dagli", "dalle",
                      "con", "su", "per", "tra", "fra", "che", "cosa",
                      "quale", "quali", "come", "quando", "dove", "perche",
                      "è", "e", "di", "a", "da", "in", "what", "which",
                      "how", "where", "when", "why", "the", "a", "an",
                      "is", "are", "was", "were", "do", "does", "did"}
        words = query.lower().split()
        concepts = []
        for w in words:
            clean = w.strip(".,!?;:()[]{}\"'")
            if len(clean) > 2 and clean not in stop_words:
                concepts.append(clean)
        # Bigrams for better concept extraction
        for i in range(len(words) - 1):
            bigram = f"{words[i]} {words[i+1]}"
            clean_words = [w.strip(".,!?;:()[]{}\"'") for w in bigram.split()]
            if all(len(w) > 2 and w not in stop_words for w in clean_words):
                concepts.append(bigram)
        return list(set(concepts))

    def _search_memory(self, embedding: np.ndarray, top_k: int) -> List[Any]:
        """Search memory for relevant knowledge."""
        if not self._memory:
            return []
        try:
            return self._memory.retrieve(embedding, top_k=top_k)
        except Exception as e:
            log.debug(f"memory search error: {e}")
            return []

    def _evaluate_knowledge(
        self, memory_results: List[Any], concepts: List[str]
    ) -> Dict[str, Any]:
        """Evaluate the quality and relevance of retrieved knowledge."""
        has_knowledge = len(memory_results) >= self.MIN_ITEMS_TO_ANSWER
        validated_count = 0
        total_confidence = 0.0
        total_items = len(memory_results)

        for item in memory_results:
            ks = getattr(item, 'knowledge_state', 'observation') or 'observation'
            ks_str = ks.value if hasattr(ks, 'value') else str(ks)
            if ks_str == "validated":
                validated_count += 1
            item_conf = getattr(item, 'confidence', 0.0)
            if item_conf is None or item_conf != item_conf:
                item_conf = 0.0
            total_confidence += item_conf

        avg_conf = total_confidence / max(total_items, 1)
        validated_ratio = validated_count / max(total_items, 1)

        concept_coverage = 0.0
        if concepts and memory_results:
            matched = 0
            for c in concepts:
                for item in memory_results:
                    content = (getattr(item, 'content', '') or '').lower()
                    if c in content:
                        matched += 1
                        break
            concept_coverage = matched / len(concepts)

        return {
            "has_knowledge": has_knowledge,
            "item_count": total_items,
            "validated_count": validated_count,
            "validated_ratio": round(validated_ratio, 3),
            "avg_memory_confidence": round(avg_conf, 3),
            "coverage_ratio": round(concept_coverage, 3),
        }

    def _analyze_confidence(self, memory_results: List[Any], knowledge_eval: Dict[str, Any]) -> float:
        """Compute overall confidence from memory and knowledge evaluation."""
        if not memory_results:
            return 0.0
        avg_mem_conf = knowledge_eval.get("avg_memory_confidence", 0)
        coverage = knowledge_eval.get("coverage_ratio", 0)
        validated_ratio = knowledge_eval.get("validated_ratio", 0)
        confidence = avg_mem_conf * 0.4 + coverage * 0.3 + validated_ratio * 0.3
        # Safe NaN/None guard
        if confidence is None or confidence != confidence:
            confidence = 0.0
        return min(0.99, max(0.0, confidence))

    def _identify_missing(self, concepts: List[str], memory_results: List[Any]) -> List[str]:
        """Identify concepts that are missing from memory."""
        missing = []
        for c in concepts:
            found = False
            for item in memory_results:
                content = (getattr(item, 'content', '') or '').lower()
                if c in content:
                    found = True
                    break
            if not found:
                missing.append(c)
        return missing

    def _recommend_action(
        self, knowledge_eval: Dict[str, Any], confidence: float, missing_info: List[str]
    ) -> str:
        """Recommend the appropriate action based on knowledge evaluation."""
        if knowledge_eval.get("has_knowledge", False) and confidence >= self.MIN_CONFIDENCE_TO_ANSWER:
            return "answer"
        if confidence < self.MIN_CONFIDENCE_TO_ANSWER and missing_info:
            return "request_learning"
        if missing_info:
            return "search_memory"
        return "ask_clarification"

    def get_state(self) -> Dict[str, Any]:
        return {"ready": True}
