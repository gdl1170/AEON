"""Evidence Relevance Ranking Layer.

Livello intermedio di valutazione tra Retrieval e rappresentazione dello
stato cognitivo. Decide se un elemento recuperato è *utile per rispondere*
e non solo *disponibile*: nessuna informazione diventa "Conclusione
principale" solo perché è stata recuperata, è la prima fonte, ha frequenza
elevata o proviene da una fonte affidabile. Deve superare una soglia di
pertinenza rispetto alla domanda.

Ogni elemento è valutato su sette assi:
  - semantic_similarity: somiglianza semantica col testo della domanda;
  - concept_alignment:  allineamento coi concetti attivati/risolti;
  - domain_relevance:  appartenenza al dominio/tema della domanda;
  - query_intent:      compatibilità col tipo di risposta attesa;
  - source_reliability: affidabilità della fonte (tipo/origine);
  - temporal_relevance: recenza del dato (decadimento esponenziale);
  - contradiction_level: livello di contraddizione con altre evidenze (penalità).

Il livello è INDIPENDENTE da Knowledge Graph, Knowledge Acquisition Engine,
Reasoning Engine e MCRL: agisce esclusivamente come filtro cognitivo tra
informazione recuperata e rappresentazione dello stato. Non muta la
conoscenza: può solo scartare evidenze irrilevanti per la risposta.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

NO_RELEVANT_MSG = (
    "Informazioni recuperate presenti, ma nessuna sufficientemente "
    "pertinente alla domanda."
)

# Pesi deterministici dei sei assi positivi (somma = 1.0). La contraddizione
# è una penalità sottratta al totale ponderato.
DEFAULT_WEIGHTS: Dict[str, float] = {
    "semantic_similarity": 0.32,
    "concept_alignment": 0.27,
    "domain_relevance": 0.16,
    "query_intent": 0.10,
    "source_reliability": 0.10,
    "temporal_relevance": 0.05,
}
CONTRADICTION_PENALTY_WEIGHT: float = 0.12

DEFAULT_MIN_RELEVANCE: float = 0.45
DEFAULT_TEMPORAL_HALF_LIFE_DAYS: int = 30

SOURCE_RELIABILITY: Dict[str, float] = {
    "knowledge_graph": 1.0,
    "kg": 1.0,
    "reasoning": 0.9,
    "memory": 0.8,
    "fused": 0.75,
    "file": 0.7,
    "web": 0.5,
    "unknown": 0.5,
}

# Marcatori di contenuto giornalistico/cronaca: abbassano la compatibilità
# col tipo di risposta atteso per domande di spiegazione/conoscenza.
_NEWS_MARKERS: tuple = (
    "funerale", "funerali", "cronaca", "oggi", "ieri", "domani", "ultima ora",
    "reuters", "ansa", "republica", "repubblica", "corriere", "tribunale",
    "procura", "indagine", "inchiesta", "vittima", "decesso", "lutto",
)

_QUERY_STOPWORDS = {
    "di", "del", "della", "dei", "degli", "il", "lo", "la", "le", "i", "gli",
    "un", "uno", "una", "e", "o", "ma", "che", "non", "si", "su", "per",
    "con", "da", "in", "a", "al", "alla", "anche", "sono", "come", "ha",
    "hai", "cos", "cosa", "quale", "quali", "qual", "che", "cosa", "mi",
    "puoi", "dimmi", "spiega", "parlami", "racconta", "conosci", "sai",
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "what", "which", "who", "how", "why",
    "is", "are", "was", "were", "do", "does", "can", "you", "me", "about",
}

_DEFINITIONAL_QUERY = (
    "cos", "cosa è", "cos'e", "che cos", "what is", "define", "definition",
    "significa", "spiegami", "spiega", "explain", "che cosa", "in breve",
)


def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    norm_a = np.linalg.norm(a)
    norm_b = np.linalg.norm(b)
    if norm_a < 1e-8 or norm_b < 1e-8:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


def _text_similarity(a: str, b: str) -> float:
    words_a = set(a.lower().split())
    words_b = set(b.lower().split())
    if not words_a or not words_b:
        return 0.0
    intersection = words_a & words_b
    union = words_a | words_b
    return len(intersection) / len(union) if union else 0.0


def extract_query_concepts(query: str, resolved_concepts: Optional[List[str]] = None) -> List[str]:
    """Concetti rilevanti della domanda: concetti risolti + token significativi."""
    concepts: List[str] = []
    if resolved_concepts:
        concepts.extend(str(c) for c in resolved_concepts if str(c).strip())
    for w in query.split():
        token = w.strip("?!.,:;\"'").lower()
        if len(token) > 2 and token not in _QUERY_STOPWORDS:
            concepts.append(token)
    return list(dict.fromkeys(concepts))


@dataclass
class RelevanceScore:
    """Punteggio di pertinenza per un singolo elemento recuperato."""
    item_id: str
    content_preview: str
    semantic_similarity: float = 0.0
    concept_alignment: float = 0.0
    domain_relevance: float = 0.0
    query_intent: float = 0.0
    source_reliability: float = 0.0
    temporal_relevance: float = 0.0
    contradiction_level: float = 0.0
    score: float = 0.0
    passed: bool = False
    dominant_factors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "item_id": self.item_id,
            "content_preview": self.content_preview,
            "semantic_similarity": round(self.semantic_similarity, 3),
            "concept_alignment": round(self.concept_alignment, 3),
            "domain_relevance": round(self.domain_relevance, 3),
            "query_intent": round(self.query_intent, 3),
            "source_reliability": round(self.source_reliability, 3),
            "temporal_relevance": round(self.temporal_relevance, 3),
            "contradiction_level": round(self.contradiction_level, 3),
            "relevance": round(self.score, 3),
            "passed": self.passed,
            "dominant_factors": self.dominant_factors,
        }


@dataclass
class EvidenceRankingResult:
    """Esito diagnostico del livello di ranking."""
    query: str
    threshold: float
    items_retrieved: int
    items_passed: int
    scores: List[RelevanceScore]
    best: Optional[RelevanceScore]
    selected: bool
    reason: str
    anomalies: List[Dict[str, Any]]
    message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "threshold": round(self.threshold, 3),
            "items_retrieved": self.items_retrieved,
            "items_passed": self.items_passed,
            "selected": self.selected,
            "reason": self.reason,
            "message": self.message,
            "best": self.best.to_dict() if self.best else None,
            "scores": [s.to_dict() for s in self.scores],
            "anomalies": self.anomalies,
        }


class EvidenceRelevanceRankingLayer:
    """Filtro cognitivo tra informazione recuperata e rappresentazione dello stato."""

    def __init__(
        self,
        weights: Optional[Dict[str, float]] = None,
        min_relevance: float = DEFAULT_MIN_RELEVANCE,
        temporal_half_life_days: int = DEFAULT_TEMPORAL_HALF_LIFE_DAYS,
    ) -> None:
        merged = dict(DEFAULT_WEIGHTS)
        if weights:
            merged.update(weights)
        self.weights = merged
        self.min_relevance = min_relevance
        self.temporal_half_life = temporal_half_life_days * 86400.0

    # ── API pubblica ─────────────────────────────────────────────────────

    def rank(
        self,
        query: str,
        query_embedding: Optional[np.ndarray],
        items: List[Any],
        graph: Any = None,
        resolved_concepts: Optional[List[str]] = None,
    ) -> EvidenceRankingResult:
        """Valuta ogni elemento recuperato e seleziona la conclusione.

        items: sequenza di oggetti con id, content, source_type,
        source_origin, confidence, concepts, timestamp, embedding, weight
        (compatibile con EvidenceNode). Nessun elemento è modificato.
        """
        query_concepts = extract_query_concepts(query, resolved_concepts)

        scores: List[RelevanceScore] = []
        for item in items:
            item_id = self._item_id(item)
            metrics = self._evaluate(
                query=query,
                query_embedding=query_embedding,
                query_concepts=query_concepts,
                item=item,
                graph=graph,
            )
            score = self._composite(metrics)
            dominant = self._dominant_factors(metrics)
            scores.append(RelevanceScore(
                item_id=item_id,
                content_preview=self._preview(item),
                **{k: v for k, v in metrics.items() if k in RelevanceScore.__annotations__},
                score=score,
                passed=score >= self.min_relevance,
                dominant_factors=dominant,
            ))

        scores.sort(key=lambda s: s.score, reverse=True)
        passed = [s for s in scores if s.passed]

        anomalies = self._detect_anomalies(scores, items)

        if passed:
            best = passed[0]
            selected = True
            reason = self._selection_reason(best)
            message = ""
        else:
            best = None
            selected = False
            reason = (
                f"Nessuno dei {len(scores)} elementi recuperati raggiunge "
                f"la soglia di pertinenza {self.min_relevance:.2f}."
            )
            message = NO_RELEVANT_MSG

        return EvidenceRankingResult(
            query=query,
            threshold=self.min_relevance,
            items_retrieved=len(scores),
            items_passed=len(passed),
            scores=scores,
            best=best,
            selected=selected,
            reason=reason,
            anomalies=anomalies,
            message=message,
        )

    def select(self, result: EvidenceRankingResult) -> Optional[RelevanceScore]:
        """Elemento selezionato come conclusione (None se nessuno passa)."""
        if not result.selected:
            return None
        return result.best

    # ── metriche ─────────────────────────────────────────────────────────

    def _evaluate(
        self,
        query: str,
        query_embedding: Optional[np.ndarray],
        query_concepts: List[str],
        item: Any,
        graph: Any,
    ) -> Dict[str, float]:
        content = self._content(item)
        item_concepts = self._concepts(item)

        semantic = self._semantic_similarity(query, query_embedding, item)
        concept = self._concept_alignment(query_concepts, item_concepts, content)
        domain = self._domain_relevance(query_concepts, content)
        intent = self._query_intent(query, content, query_concepts)
        reliability = self._source_reliability(item)
        temporal = self._temporal_relevance(item)
        contradiction = self._contradiction_level(item, graph)

        return {
            "semantic_similarity": semantic,
            "concept_alignment": concept,
            "domain_relevance": domain,
            "query_intent": intent,
            "source_reliability": reliability,
            "temporal_relevance": temporal,
            "contradiction_level": contradiction,
        }

    def _semantic_similarity(self, query: str, query_embedding: Optional[np.ndarray], item: Any) -> float:
        emb = getattr(item, "embedding", None)
        if query_embedding is not None and emb is not None:
            return max(0.0, _cosine_similarity(query_embedding, emb))
        return max(0.0, _text_similarity(query, self._content(item)))

    def _concept_alignment(self, query_concepts: List[str], item_concepts: List[str], content: str) -> float:
        if not query_concepts:
            return 0.0
        query_set = set(query_concepts)
        matched = sum(1 for c in query_set if c in item_concepts)
        if matched > 0:
            return min(1.0, matched / len(query_set))
        # fallback: verifica della presenza dei concetti nel contenuto
        content_lower = content.lower()
        matched_in_content = sum(1 for c in query_set if c in content_lower)
        return min(1.0, matched_in_content / len(query_set)) * 0.6

    def _domain_relevance(self, query_concepts: List[str], content: str) -> float:
        if not query_concepts:
            return 0.0
        content_lower = content.lower()
        covered = sum(1 for c in query_concepts if c in content_lower)
        return min(1.0, covered / len(query_concepts))

    def _query_intent(self, query: str, content: str, query_concepts: List[str]) -> float:
        q_lower = query.lower()
        definitional = any(m in q_lower for m in _DEFINITIONAL_QUERY)
        content_lower = content.lower()

        score = 0.0
        if query_concepts:
            covered = sum(1 for c in query_concepts if c in content_lower)
            score += min(1.0, covered / len(query_concepts)) * 0.6

        news_hits = sum(1 for m in _NEWS_MARKERS if m in content_lower)
        if definitional:
            score -= min(0.4, news_hits * 0.15)
        if news_hits == 0:
            score += 0.1

        return float(max(0.0, min(1.0, score)))

    def _source_reliability(self, item: Any) -> float:
        source_type = str(getattr(item, "source_type", "unknown")).lower()
        reliability = SOURCE_RELIABILITY.get(source_type, 0.5)
        origin = str(getattr(item, "source_origin", "")).lower()
        if "validated" in origin or "consolidated" in origin:
            reliability = min(1.0, reliability + 0.15)
        return reliability

    def _temporal_relevance(self, item: Any) -> float:
        ts = getattr(item, "timestamp", None)
        if ts is None:
            return 0.5
        try:
            age = max(0.0, time.time() - float(ts))
        except (TypeError, ValueError):
            return 0.5
        return float(math.exp(-age / self.temporal_half_life))

    def _contradiction_level(self, item: Any, graph: Any) -> float:
        if graph is None or not hasattr(graph, "edges"):
            return 0.0
        item_id = self._item_id(item)
        count = 0
        for edge in graph.edges:
            relation = str(getattr(edge, "relation", ""))
            if relation != "contradicts":
                continue
            if getattr(edge, "source_id", None) == item_id or getattr(edge, "target_id", None) == item_id:
                count += 1
        metadata = getattr(item, "metadata", {}) or {}
        if metadata.get("contradicts"):
            count += 1
        return min(1.0, count * 0.4)

    # ── composizione ─────────────────────────────────────────────────────

    def _composite(self, metrics: Dict[str, float]) -> float:
        weighted = sum(self.weights[k] * metrics[k] for k in self.weights)
        weighted -= CONTRADICTION_PENALTY_WEIGHT * metrics["contradiction_level"]
        return float(max(0.0, min(1.0, weighted)))

    @staticmethod
    def _dominant_factors(metrics: Dict[str, float]) -> List[str]:
        labels = {
            "semantic_similarity": "somiglianza semantica",
            "concept_alignment": "allineamento concettuale",
            "domain_relevance": "pertinenza di dominio",
            "query_intent": "tipo di risposta atteso",
            "source_reliability": "affidabilità della fonte",
            "temporal_relevance": "recenza",
        }
        top = sorted(labels, key=lambda k: metrics[k], reverse=True)[:3]
        return [labels[k] for k in top if metrics[k] >= 0.3]

    def _selection_reason(self, best: RelevanceScore) -> str:
        factors = " + ".join(best.dominant_factors) if best.dominant_factors else "pertinenza complessiva"
        return (
            f"Selezionato '{best.item_id}' (relevance {best.score:.2f}): "
            f"{factors} superano la soglia {self.min_relevance:.2f}."
        )

    # ── anomalie ─────────────────────────────────────────────────────────

    def _detect_anomalies(self, scores: List[RelevanceScore], items: List[Any]) -> List[Dict[str, Any]]:
        anomalies: List[Dict[str, Any]] = []
        weight_by_id: Dict[str, float] = {}
        for item in items:
            weight_by_id[self._item_id(item)] = float(getattr(item, "weight", 0.0) or 0.0)

        for s in scores:
            # fonte affidabile ma semanticamente irrilevante
            if s.source_reliability >= 0.5 and s.semantic_similarity < 0.1 and not s.passed:
                anomalies.append({
                    "type": "fonte_affidabile_ma_irrilevante",
                    "item_id": s.item_id,
                    "detail": "Fonte considerata affidabile ma contenuto non pertinente alla domanda.",
                })
            # l'elemento più "pesante" del grafo non è il più pertinente
            weight = weight_by_id.get(s.item_id, 0.0)
            if weight >= 0.8 and s.score < self.min_relevance:
                anomalies.append({
                    "type": "peso_disallineato_dalla_pertinenza",
                    "item_id": s.item_id,
                    "detail": "Elemento con peso elevato nel grafo ma pertinenza sotto soglia.",
                })

        # de-duplica per tipo+item
        seen = set()
        unique = []
        for a in anomalies:
            key = (a["type"], a["item_id"])
            if key not in seen:
                seen.add(key)
                unique.append(a)
        return unique

    # ── helper item ──────────────────────────────────────────────────────

    @staticmethod
    def _item_id(item: Any) -> str:
        return str(getattr(item, "id", id(item)))

    @staticmethod
    def _content(item: Any) -> str:
        return str(getattr(item, "content", str(item)))

    @staticmethod
    def _preview(item: Any) -> str:
        content = EvidenceRelevanceRankingLayer._content(item)
        return content[:80] + ("..." if len(content) > 80 else "")

    @staticmethod
    def _concepts(item: Any) -> List[str]:
        concepts = getattr(item, "concepts", None)
        if concepts:
            return [str(c) for c in concepts]
        return EvidenceRelevanceRankingLayer._content(item).lower().split()
