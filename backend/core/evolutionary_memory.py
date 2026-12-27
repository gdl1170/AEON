from __future__ import annotations

import heapq
import math
import re
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np

from enum import Enum

from models.state import QuestionAnalysis
from core.evolutionary_memory_router import EvolutionaryMemoryRouter

# F-07 retrieval relevance: merge epistemically comparable hits, allow a
# lexical support signal for cross-lingual queries (the embedding model is
# English; Italian questions about English chunks score low on cosine alone)
# and drop out-of-corpus hits instead of always returning top_k neighbours.
_RETRIEVE_COSINE_HIGH = 0.56
_RETRIEVE_COSINE_MIN = 0.30
_RETRIEVE_LEXICAL_MIN = 0.35
_RETRIEVE_COVERAGE_MIN = 0.50
_RETRIEVE_LEXICAL_ALPHA = 0.8
_RETRIEVE_TOKEN_RE = re.compile(r"[a-zàèéìòù0-9_+#]+(?:\.[a-z0-9]+)*")
_RETRIEVE_STOPWORDS = frozenset("""
a ad agli ai al alla alle allo anche che chi ci coi col come con contro cui da
dagli dai dal dalla dalle dallo dall dell degli dei del della delle dello di
dopo dove e ed egli ella esse essi fra gli ha hai hanno ho i il in io la le lei
li lo loro lui ma mi mia mie mio nei nel nella nelle nello noi non nostra
nostre nostri nostro o ogni per perché più poi qual quale quali quando quanto
quella quelle quelli quello questa queste questi questo se sei si sia siamo
siete sono sta stati stato su sua sue sui sul sulla sulle sullo suo suoi tra tu
tua tue tuo tuoi un una uno vi voi vostra vostre vostri vostro è all cos dell
nell sull dall
an and are as at be can could did do does for from had has have he her his how
if in into is it its me my no nor not of on once only or other our out over own
same she should so some such than that the their them then there these they
this those through to too under until up very was we were what when where
which while who whom why will with would you your
""".split())


def _retrieve_tokens(text: str) -> Set[str]:
    """Content tokens used by the F-07 lexical support signal."""
    return {
        token
        for token in _RETRIEVE_TOKEN_RE.findall((text or "").lower())
        if len(token) > 1 and token not in _RETRIEVE_STOPWORDS
    }


class EmbeddingCache:
    """LRU cache for embeddings to avoid recomputation."""

    def __init__(self, max_size: int = 500) -> None:
        self._cache: OrderedDict[str, np.ndarray] = OrderedDict()
        self._max_size = max_size

    def get(self, text: str) -> Optional[np.ndarray]:
        if text in self._cache:
            self._cache.move_to_end(text)
            return self._cache[text]
        return None

    def put(self, text: str, embedding: np.ndarray) -> None:
        if text in self._cache:
            self._cache.move_to_end(text)
        else:
            if len(self._cache) >= self._max_size:
                self._cache.popitem(last=False)
        self._cache[text] = embedding

    def __len__(self) -> int:
        return len(self._cache)


class VectorIndex:
    """Simple vector index using numpy for fast similarity search."""

    def __init__(self, n_dims: int = 64, promotion_router: Any = None) -> None:
        self.n_dims = n_dims
        self._ids: List[str] = []
        self._matrix: Optional[np.ndarray] = None
        self._norms: Optional[np.ndarray] = None
        self._dirty = True

    def add(self, item_id: str, embedding: np.ndarray) -> None:
        self._ids.append(item_id)
        self._dirty = True

    def remove(self, item_id: str) -> None:
        if item_id in self._ids:
            self._ids.remove(item_id)
            self._dirty = True

    def _build_index(self, embeddings: Dict[str, np.ndarray]) -> None:
        """Build or rebuild the cached matrix from embeddings."""
        valid_ids = [eid for eid in self._ids if eid in embeddings]
        if valid_ids:
            self._ids = valid_ids
            self._matrix = np.array([embeddings[eid] for eid in valid_ids])
            self._norms = np.linalg.norm(self._matrix, axis=1)
        else:
            self._matrix = None
            self._norms = None
        self._dirty = False

    def search(self, query: np.ndarray, embeddings: Dict[str, np.ndarray],
               top_k: int = 5) -> List[Tuple[str, float]]:
        if not self._ids:
            return []

        if self._dirty:
            self._build_index(embeddings)

        if self._matrix is None or len(self._ids) == 0:
            return []

        q_norm = np.linalg.norm(query)
        if q_norm < 1e-8:
            return []

        sims = np.dot(self._matrix, query) / (self._norms * q_norm + 1e-8)
        k = min(top_k, len(self._ids))
        top_indices = np.argpartition(sims, -k)[-k:]
        top_indices = top_indices[np.argsort(sims[top_indices])[::-1]]

        return [(self._ids[i], float(sims[i])) for i in top_indices]


class KnowledgeStatus(str, Enum):
    CONFIRMED = "confirmed"
    PROBABLE = "probable"
    UNCERTAIN = "uncertain"
    REJECTED = "rejected"


@dataclass
class KnowledgeItem:
    id: str
    content: str
    embedding: np.ndarray
    confidence: float
    creation_time: float
    last_access: float
    access_count: int
    source: str
    verified: bool = False
    related_ids: List[str] = field(default_factory=list)
    status: KnowledgeStatus = KnowledgeStatus.UNCERTAIN
    verification_count: int = 0
    error_history: List[float] = field(default_factory=list)
    confidence_factors: Optional[Any] = None
    evolution_history: List[Dict[str, Any]] = field(default_factory=list)
    version: int = 1
    knowledge_state: str = "observation"
    entity_type: str = ""


class EphemeralMemory:
    def __init__(self, max_size: int = 100) -> None:
        self.items: List[KnowledgeItem] = []
        self.max_size = max_size
        self.hypotheses: List[KnowledgeItem] = []

    def add(self, item: KnowledgeItem) -> None:
        self.items.append(item)
        if len(self.items) > self.max_size:
            keep = self.max_size // 2
            self.items = heapq.nlargest(
                keep, self.items, key=lambda x: x.confidence * x.access_count
            )

    def add_hypothesis(self, content: str, embedding: np.ndarray) -> KnowledgeItem:
        import uuid
        item = KnowledgeItem(
            id=str(uuid.uuid4())[:8],
            content=content,
            embedding=embedding,
            confidence=np.random.uniform(0.1, 0.3),
            creation_time=time.time(),
            last_access=time.time(),
            access_count=0,
            source="hypothesis",
        )
        self.hypotheses.append(item)
        return item

    def search(self, query_embedding: np.ndarray, top_k: int = 5) -> List[KnowledgeItem]:
        q_norm = np.linalg.norm(query_embedding)
        scored = []
        for item in self.items + self.hypotheses:
            sim = np.dot(query_embedding, item.embedding) / (
                q_norm * np.linalg.norm(item.embedding) + 1e-8
            )
            scored.append((sim, item))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [item for _, item in scored[:top_k]]

    def get_all(self) -> List[KnowledgeItem]:
        return self.items + self.hypotheses


class ConsolidatedMemory:
    MAX_ITEMS = 1000

    def __init__(self, n_dims: int = 64, promotion_router: Any = None) -> None:
        self.items: Dict[str, KnowledgeItem] = {}
        self.relations: Dict[Tuple[str, str], float] = {}
        self.stable_knowledge: Dict[str, KnowledgeItem] = {}
        self.contradiction_hypotheses: List[Dict[str, Any]] = []
        self._index = VectorIndex(n_dims)
        self._embedding_cache = EmbeddingCache(max_size=500)
        self._promotion_router = promotion_router or EvolutionaryMemoryRouter()

    def add(self, item: KnowledgeItem) -> None:
        self.items[item.id] = item
        self._index.add(item.id, item.embedding)
        if len(self.items) > self.MAX_ITEMS:
            to_evict = len(self.items) - self.MAX_ITEMS
            worst = heapq.nsmallest(
                to_evict,
                self.items.items(),
                key=lambda kv: (kv[1].confidence * kv[1].access_count, kv[1].creation_time),
            )
            for old_id, _ in worst:
                self.items.pop(old_id, None)
                self.stable_knowledge.pop(old_id, None)
                self._index.remove(old_id)

    def relate(self, id1: str, id2: str, strength: float) -> None:
        self.relations[(id1, id2)] = strength
        if id1 in self.items and id2 in self.items:
            if id2 not in self.items[id1].related_ids:
                self.items[id1].related_ids.append(id2)
            if id1 not in self.items[id2].related_ids:
                self.items[id2].related_ids.append(id1)

    def search(self, query_embedding: np.ndarray, top_k: int = 5) -> List[KnowledgeItem]:
        if len(self.items) > 50:
            results = self._index.search(
                query_embedding,
                {eid: item.embedding for eid, item in self.items.items()},
                top_k=top_k,
            )
            return [self.items[eid] for eid, _ in results if eid in self.items]

        q_norm = np.linalg.norm(query_embedding)
        scored = []
        for item in self.items.values():
            sim = np.dot(query_embedding, item.embedding) / (
                q_norm * np.linalg.norm(item.embedding) + 1e-8
            )
            scored.append((sim * item.confidence, item))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [item for _, item in scored[:top_k]]

    def search_stable(self, query_embedding: np.ndarray, top_k: int = 5) -> List[KnowledgeItem]:
        if len(self.stable_knowledge) > 20:
            results = self._index.search(
                query_embedding,
                {eid: item.embedding for eid, item in self.stable_knowledge.items()},
                top_k=top_k,
            )
            return [self.stable_knowledge[eid] for eid, _ in results if eid in self.stable_knowledge]

        q_norm = np.linalg.norm(query_embedding)
        scored = []
        for item in self.stable_knowledge.values():
            sim = np.dot(query_embedding, item.embedding) / (
                q_norm * np.linalg.norm(item.embedding) + 1e-8
            )
            scored.append((sim * item.confidence, item))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [item for _, item in scored[:top_k]]

    def consolidate(self, item: KnowledgeItem,
                    frequency_bonus: float = 0.0,
                    importance: float = 0.5,
                    historical_value: float = 0.0) -> None:
        decision = self._promotion_router.verified_promotion_allowed(item=item)
        if not decision.allowed:
            return
        score = (item.confidence * 0.4 + frequency_bonus * 0.2 +
                 importance * 0.2 + historical_value * 0.2)
        if score > 0.6:
            if item.knowledge_state != "external_claim":
                item.verified = True
            self.add(item)
            if score > 0.8:
                self.stable_knowledge[item.id] = item

    def advanced_consolidation(self, item: KnowledgeItem,
                                access_frequency: float,
                                importance_score: float,
                                historical_significance: float) -> str:
        decision = self._promotion_router.verified_promotion_allowed(item=item)
        if not decision.allowed:
            return "ephemeral"
        confidence_score = item.confidence * 0.3
        frequency_score = access_frequency * 0.25
        importance_score_w = importance_score * 0.25
        history_score = historical_significance * 0.2
        total = confidence_score + frequency_score + importance_score_w + history_score

        stage = "ephemeral"
        if total > 0.8:
            if item.knowledge_state != "external_claim":
                item.verified = True
            self.stable_knowledge[item.id] = item
            self.add(item)
            stage = "stable_knowledge"
        elif total > 0.6:
            if item.knowledge_state != "external_claim":
                item.verified = True
            self.add(item)
            stage = "consolidated"
        elif total > 0.4:
            self.add(item)
            stage = "consolidated_weak"
        else:
            stage = "ephemeral"
        return stage

    def record_contradiction(self, item_a: KnowledgeItem, item_b: KnowledgeItem,
                              description: str) -> None:
        self.contradiction_hypotheses.append({
            "item_a_id": item_a.id,
            "item_b_id": item_b.id,
            "description": description,
            "resolved": False,
            "created_at": time.time(),
        })
        if len(self.contradiction_hypotheses) > 200:
            self.contradiction_hypotheses = self.contradiction_hypotheses[-100:]

    def get_all(self) -> List[KnowledgeItem]:
        return list(self.items.values())


class IdentityMemory:
    def __init__(self) -> None:
        self.identity_vector: np.ndarray = np.random.randn(32) * 0.1
        self.principles: List[str] = [
            "learn_from_errors",
            "seek_knowledge",
            "maintain_coherence",
            "optimize_resources",
            "evolve_gradually",
        ]
        self.history: List[Dict] = []
        self.stable_strategies: Dict[str, float] = {}

    def update(self, new_vector: np.ndarray, mutation_rate: float = 0.01) -> None:
        self.identity_vector = (1.0 - mutation_rate) * self.identity_vector + mutation_rate * new_vector
        self.identity_vector = self.identity_vector / (np.linalg.norm(self.identity_vector) + 1e-8)

    def record_event(self, event: Dict) -> None:
        self.history.append({**event, "timestamp": time.time()})
        if len(self.history) > 1000:
            self.history = self.history[-500:]

    def get_stability(self) -> float:
        if len(self.history) < 10:
            return 1.0
        recent = [h for h in self.history[-10:] if h.get("type") == "structural_change"]
        return 1.0 / (1.0 + len(recent))

    def get_all(self) -> Dict:
        return {
            "identity_vector": [float(v) for v in self.identity_vector.tolist()],
            "principles": self.principles,
            "history": self.history[-50:],
            "strategies": self.stable_strategies,
        }


class HistoricalMemory:
    def __init__(self) -> None:
        self.records: List[Dict] = []
        self.max_records = 1000

    def record(self, event_type: str, description: str, module: str,
               impact: float, state_snapshot: Optional[Dict] = None) -> Dict:
        record = {
            "timestamp": time.time(),
            "event_type": event_type,
            "description": description[:200],
            "module": module,
            "impact": impact,
            "state_snapshot": state_snapshot or {},
        }
        self.records.append(record)
        if len(self.records) > self.max_records:
            self.records = self.records[-self.max_records // 2:]
        return record

    def query(self, module: Optional[str] = None,
              event_type: Optional[str] = None,
              limit: int = 50) -> List[Dict]:
        results = self.records
        if module:
            results = [r for r in results if r["module"] == module]
        if event_type:
            results = [r for r in results if r["event_type"] == event_type]
        return results[-limit:]

    def get_recent(self, count: int = 20) -> List[Dict]:
        return self.records[-count:]

    def clear(self) -> None:
        self.records = []


class KnowledgeGraph:
    def __init__(self) -> None:
        self.concept_nodes: Dict[str, Dict[str, Any]] = {}
        self.edges: List[Dict[str, Any]] = []
        self._edge_set: set = set()
        self._max_edges = 5000

    def add_concept(self, concept_id: str, label: str, embedding: np.ndarray,
                    source: str = "unknown", confidence: float = 0.5) -> None:
        if concept_id not in self.concept_nodes:
            self.concept_nodes[concept_id] = {
                "label": label,
                "embedding": embedding,
                "source": source,
                "confidence": confidence,
                "created_at": time.time(),
                "access_count": 0,
                "related_concepts": set(),
            }

    def relate(self, from_id: str, to_id: str, relation: str = "related",
               strength: float = 0.5) -> None:
        if from_id in self.concept_nodes and to_id in self.concept_nodes:
            edge_key = (from_id, to_id, relation)
            if edge_key in self._edge_set:
                return
            edge = {
                "source": from_id,
                "target": to_id,
                "relation": relation,
                "strength": strength,
                "created_at": time.time(),
            }
            self.edges.append(edge)
            self._edge_set.add(edge_key)
            if len(self.edges) > self._max_edges:
                self.edges = self.edges[-self._max_edges // 2:]
                self._edge_set = {(e["source"], e["target"], e["relation"]) for e in self.edges}
            self.concept_nodes[from_id]["related_concepts"].add(to_id)
            self.concept_nodes[to_id]["related_concepts"].add(from_id)

    def find_path(self, concept_a: str, concept_b: str,
                  max_depth: int = 3) -> List[str]:
        if concept_a not in self.concept_nodes or concept_b not in self.concept_nodes:
            return []
        visited = {concept_a}
        queue = deque([[concept_a]])
        while queue:
            path = queue.popleft()
            node = path[-1]
            if node == concept_b:
                return path
            if len(path) >= max_depth:
                continue
            for neighbor in self.concept_nodes[node].get("related_concepts", []):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(path + [neighbor])
        return []

    def get_state(self) -> Dict[str, Any]:
        return {
            "concept_count": len(self.concept_nodes),
            "edge_count": len(self.edges),
            "recent_concepts": [
                {"id": cid, "label": info["label"], "confidence": info["confidence"]}
                for cid, info in list(self.concept_nodes.items())[-20:]
            ],
        }


class EvolutionaryMemory:
    def __init__(self, promotion_router: Any = None) -> None:
        self.ephemeral = EphemeralMemory()
        self._promotion_router = promotion_router or EvolutionaryMemoryRouter()
        self.consolidated = ConsolidatedMemory(promotion_router=self._promotion_router)
        self.identity = IdentityMemory()
        self.historical = HistoricalMemory()
        self.knowledge_graph = KnowledgeGraph()
        self._retrieve_cache: Dict[str, List[KnowledgeItem]] = {}
        self._retrieve_cache_order: List[str] = []
        self._retrieve_tokens_signature: Optional[str] = None
        self._retrieve_token_sets: Dict[str, Set[str]] = {}
        self._retrieve_df: Dict[str, int] = {}

    def _cache_retrieve(self, key: str, results: List[KnowledgeItem]) -> None:
        self._retrieve_cache[key] = results
        self._retrieve_cache_order.append(key)
        if len(self._retrieve_cache_order) > 10:
            old = self._retrieve_cache_order.pop(0)
            self._retrieve_cache.pop(old, None)

    @staticmethod
    def _is_binary(text: str) -> bool:
        if not text:
            return True
        control_chars = 0
        for c in text:
            o = ord(c)
            if o < 9 or (13 < o < 32):
                control_chars += 1
        return control_chars / max(len(text), 1) > 0.10

    def _is_uninformative(self, answer: str) -> bool:
        triggers = [
            "i don't have information",
            "i don't know",
            "non ho informazioni",
            "non lo so",
            "upload files or scan web sources",
            "carica documenti o esegui scansioni",
            # Retrieval fallbacks are templates, not knowledge. Storing them
            # turned the self-Q&A loop into a source of learned "experience"
            # ("A: I found relevant information: …" repeated the same
            # snippet fragments) — report 2026-12-12.
            "i found relevant information",
            "ho trovato queste informazioni",
            "based on my sources",
            "i'm analyzing this through my neural network",
        ]
        return any(t in answer.lower() for t in triggers)

    def _is_duplicate(self, embedding: np.ndarray, threshold: float = 0.92) -> bool:
        q_norm = np.linalg.norm(embedding)
        if q_norm < 1e-8:
            return False

        # Use VectorIndex for O(1) lookup instead of O(n) scan for consolidated memory
        if self.consolidated.items:
            results = self.consolidated._index.search(
                embedding,
                {eid: item.embedding for eid, item in self.consolidated.items.items()},
                top_k=1,
            )
            if results and results[0][1] > threshold:
                return True

        # Still need to check ephemeral memory linearly
        for item in self.ephemeral.items:
            sim = np.dot(embedding, item.embedding) / (
                q_norm * np.linalg.norm(item.embedding) + 1e-8
            )
            if sim > threshold:
                return True
        return False

    def store_experience_raw(self, item: KnowledgeItem) -> None:
        """Store a pre-built KnowledgeItem directly (no embedding derivation)."""
        self.ephemeral.items.append(item)
        decision = self._promotion_router.confidence_promotion_allowed(item=item)
        if decision.allowed and (item.verified or item.confidence >= 0.7):
            self.consolidated.add(item)
        self._invalidate_retrieve_cache()

    def store_experience(self, question: QuestionAnalysis, answer: str, confidence: float, error: float) -> None:
        content = f"Q: {question.content} A: {answer}"
        if EvolutionaryMemory._is_binary(content):
            return
        if self._is_uninformative(answer):
            return
        if self._is_duplicate(question.embedding):
            return
        item = KnowledgeItem(
            id=f"exp_{int(time.time())}",
            content=content,
            embedding=question.embedding,
            confidence=confidence,
            creation_time=time.time(),
            last_access=time.time(),
            access_count=1,
            source="experience",
            verified=error < 0.2,
        )
        decision = self._promotion_router.automatic_consolidation_allowed(item=item)
        if error < 0.3 and decision.allowed:
            self.consolidated.add(item)
        else:
            self.ephemeral.add(item)
        self._invalidate_retrieve_cache()

        self.historical.record(
            event_type="experience" if error < 0.3 else "learning_opportunity",
            description=f"Q: {question.content[:80]} | Confidence: {confidence:.2f} | Error: {error:.2f}",
            module="memory",
            impact=1.0 - error,
        )

        # NOTE (cognitive invariant): the shared Knowledge Graph is the only
        # semantic memory; legacy `self.knowledge_graph` writes are retired.
        # Graph updates for experiences go through the Knowledge Acquisition
        # Engine only.

    def _invalidate_retrieve_cache(self) -> None:
        self._retrieve_cache.clear()
        self._retrieve_cache_order.clear()
        self._retrieve_tokens_signature = None
        self._retrieve_token_sets = {}
        self._retrieve_df = {}

    def _retrieve_membership_signature(self) -> str:
        return (
            f"{len(self.ephemeral.items)}|{len(self.ephemeral.hypotheses)}|"
            f"{len(self.consolidated.items)}|{len(self.consolidated.stable_knowledge)}"
        )

    def _retrieve_token_index(
        self, signature: str,
    ) -> Tuple[Dict[str, Set[str]], Dict[str, int]]:
        if self._retrieve_tokens_signature != signature:
            token_sets: Dict[str, Set[str]] = {}
            df: Dict[str, int] = {}
            items = (
                list(self.ephemeral.items)
                + list(self.ephemeral.hypotheses)
                + list(self.consolidated.items.values())
            )
            for item in items:
                if item.id in token_sets:
                    continue
                tokens = _retrieve_tokens(item.content)
                token_sets[item.id] = tokens
                for token in tokens:
                    df[token] = df.get(token, 0) + 1
            self._retrieve_tokens_signature = signature
            self._retrieve_token_sets = token_sets
            self._retrieve_df = df
        return self._retrieve_token_sets, self._retrieve_df

    def retrieve(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        query_text: Optional[str] = None,
    ) -> List[KnowledgeItem]:
        import hashlib

        emb_key = hashlib.md5(
            np.round(query_embedding * 10).astype(np.int32).tobytes()
        ).hexdigest()[:12]
        signature = self._retrieve_membership_signature()
        text_key = (
            hashlib.md5(query_text.encode("utf-8")).hexdigest()[:12]
            if query_text
            else "-"
        )
        cache_key = f"{emb_key}_{top_k}_{text_key}_{signature}"
        cached = self._retrieve_cache.get(cache_key)
        if cached is not None:
            return cached

        query = np.asarray(query_embedding, dtype=float)
        q_norm = float(np.linalg.norm(query))
        if q_norm < 1e-8:
            self._cache_retrieve(cache_key, [])
            return []

        query_tokens = _retrieve_tokens(query_text) if query_text else set()
        weights: Dict[str, float] = {}
        token_sets: Dict[str, Set[str]] = {}
        if query_tokens:
            token_sets, df = self._retrieve_token_index(signature)
            n_docs = max(len(token_sets), 1)
            weights = {
                token: (
                    math.log((n_docs + 1) / (df[token] + 1)) + 1.0
                    if token in df
                    else 2.0
                )
                for token in query_tokens
            }
        weight_total = sum(weights.values()) or 1.0

        items = (
            list(self.ephemeral.items)
            + list(self.ephemeral.hypotheses)
            + list(self.consolidated.items.values())
        )
        scored: List[Tuple[float, KnowledgeItem]] = []
        seen_ids: Set[str] = set()
        for item in items:
            if item.id in seen_ids:
                continue
            seen_ids.add(item.id)
            embedding = np.asarray(item.embedding, dtype=float)
            cos = float(
                np.dot(query, embedding)
                / (q_norm * float(np.linalg.norm(embedding)) + 1e-8)
            )
            lexical = 0.0
            if query_tokens:
                item_tokens = token_sets.get(item.id, set())
                matched = [t for t in weights if t in item_tokens]
                lexical = sum(weights[t] for t in matched) / weight_total
                coverage = len(matched) / len(query_tokens)
                accepted = cos >= _RETRIEVE_COSINE_HIGH or (
                    cos >= _RETRIEVE_COSINE_MIN
                    and lexical >= _RETRIEVE_LEXICAL_MIN
                    and coverage > _RETRIEVE_COVERAGE_MIN
                )
            else:
                accepted = True
            if not accepted:
                continue
            scored.append((cos + _RETRIEVE_LEXICAL_ALPHA * lexical, item))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        filtered: List[KnowledgeItem] = []
        seen_content: Set[str] = set()
        for _, item in scored:
            preview = item.content[:80].lower().strip()
            if preview in seen_content:
                continue
            seen_content.add(preview)
            filtered.append(item)
            if len(filtered) >= top_k:
                break
        self._cache_retrieve(cache_key, filtered)
        return filtered

    def promote_to_consolidated(self, item_id: str) -> None:
        for item in self.ephemeral.items:
            if item.id == item_id:
                decision = self._promotion_router.promotion_allowed(
                    item=item, operation="promote_to_consolidated")
                if not decision.allowed:
                    return
                self.ephemeral.items.remove(item)
                self.consolidated.add(item)
                self._invalidate_retrieve_cache()
                return

    def semantic_consolidation(self) -> Dict[str, Any]:
        # Build concept hierarchy from consolidated knowledge
        items = list(self.consolidated.items.values())
        if len(items) < 3:
            return {"concepts": 0, "categories": 0}

        # Pre-compute all embeddings and norms for vectorized operations
        embeddings = np.array([item.embedding for item in items])
        norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
        normed = embeddings / (norms + 1e-8)

        # Vectorized similarity matrix: O(n²) but in C via numpy
        sims_matrix = normed @ normed.T

        # Group by similarity to form categories
        categories = {}
        categorized = set()
        for i, item_a in enumerate(items):
            if item_a.id in categorized:
                continue
            cat_name = item_a.content[:30]
            cat_members = [item_a.id]
            categorized.add(item_a.id)

            # Use pre-computed similarity row
            similar_mask = (sims_matrix[i] > 0.7) & (np.arange(len(items)) > i)
            for j in np.where(similar_mask)[0]:
                item_b = items[j]
                if item_b.id not in categorized:
                    cat_members.append(item_b.id)
                    categorized.add(item_b.id)

            if len(cat_members) > 1:
                cat_id = f"cat_{int(time.time())}_{len(categories)}"
                categories[cat_id] = {
                    "name": cat_name,
                    "member_ids": cat_members,
                    "created_at": time.time(),
                }
                # NOTE (cognitive invariant): legacy memory-graph writes are
                # retired; categorization now lives in the shared KG only,
                # written via the Knowledge Acquisition Engine.

        # Build causal relations from temporal patterns (vectorized)
        creation_times = np.array([item.creation_time for item in items])
        time_diffs = creation_times[:, np.newaxis] - creation_times[np.newaxis, :]
        # Within 5 minutes (300 seconds)
        time_mask = (time_diffs > 0) & (time_diffs < 300)
        # Combine with similarity threshold
        causal_mask = time_mask & (sims_matrix > 0.5)

        for i, j in zip(*np.where(causal_mask)):
            time_diff = time_diffs[i, j]
            # NOTE (cognitive invariant): legacy memory-graph writes are
            # retired; causal relations live in the shared KG only.

        return {
            "concepts": len(self.knowledge_graph.concept_nodes),
            "categories": len(categories),
            "edges": len(self.knowledge_graph.edges),
        }

    def get_all(self) -> List[KnowledgeItem]:
        return (
            list(self.ephemeral.items)
            + list(self.ephemeral.hypotheses)
            + list(self.consolidated.items.values())
        )

    def get_all_memory(self) -> Dict:
        return {
            "ephemeral": [
                {"id": i.id, "content": i.content[:100], "confidence": float(i.confidence)}
                for i in self.ephemeral.get_all()
            ],
            "consolidated": [
                {
                    "id": i.id,
                    "content": i.content[:100],
                    "confidence": float(i.confidence),
                    "verified": bool(i.verified),
                }
                for i in self.consolidated.get_all()
            ],
            "identity": self.identity.get_all(),
            "historical": {
                "recent_events": self.historical.get_recent(20),
                "total_events": len(self.historical.records),
            },
            "knowledge_graph": self.knowledge_graph.get_state(),
        }
