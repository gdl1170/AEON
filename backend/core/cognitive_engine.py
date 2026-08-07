from __future__ import annotations

import asyncio
import hashlib
import math
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, Tuple

if TYPE_CHECKING:
    from core.evolutionary_memory import EvolutionaryMemory
    from core.semantic_graph import SemanticGraph

import numpy as np

from core.error_handling import metrics_collector
from models.neuron import Neuron
from models.state import QuestionAnalysis

_USE_SENTENCE_TRANSFORMERS: Optional[bool] = None
_SENTENCE_MODEL = None
_EMBED_POOL = ThreadPoolExecutor(max_workers=2)
_EMBED_CACHE: OrderedDict[str, np.ndarray] = OrderedDict()
_EMBED_CACHE_MAX = 500
_EMBED_CACHE_LOCK = threading.Lock()
_VOCAB_MAX = 5000
_EMBED_MODE: str = "auto"


def _get_sentence_model():
    global _USE_SENTENCE_TRANSFORMERS, _SENTENCE_MODEL
    if _USE_SENTENCE_TRANSFORMERS is None:
        try:
            from sentence_transformers import SentenceTransformer
            _SENTENCE_MODEL = SentenceTransformer(
                "all-MiniLM-L6-v2", local_files_only=True
            )
            _USE_SENTENCE_TRANSFORMERS = True
        except Exception:
            try:
                from sentence_transformers import SentenceTransformer
                _SENTENCE_MODEL = SentenceTransformer("all-MiniLM-L6-v2")
                _USE_SENTENCE_TRANSFORMERS = True
            except Exception:
                _USE_SENTENCE_TRANSFORMERS = False
    return _SENTENCE_MODEL if _USE_SENTENCE_TRANSFORMERS else None


def _model_loadable() -> bool:
    if _USE_SENTENCE_TRANSFORMERS is not None:
        return _USE_SENTENCE_TRANSFORMERS
    try:
        import importlib.util

        return importlib.util.find_spec("sentence_transformers") is not None
    except Exception:
        return False


def _project(vec: np.ndarray, target_dim: int) -> np.ndarray:
    if target_dim == vec.shape[0]:
        return vec
    if target_dim < vec.shape[0]:
        out = vec[:target_dim]
    else:
        out = np.concatenate([vec, np.zeros(target_dim - vec.shape[0])])
    norm = np.linalg.norm(out)
    return out / norm if norm > 0 else out


class CognitiveEngine:

    def __init__(
        self, n_neurons: int = 20, n_dims: int = 64, embedding_mode: str = "auto"
    ) -> None:
        self.neurons: Dict[str, Neuron] = {}
        self.embedding_mode = embedding_mode or "auto"
        self.n_dims, self._st_model = self._resolve_embedding(n_dims)
        self.vocab: OrderedDict[str, np.ndarray] = OrderedDict()
        self.evolution_history: List[Dict] = []
        self._last_active_neurons: List[Dict] = []
        self._last_answer_data: Dict = {}
        self._knowledge_connections: List[Tuple[str, str, float]] = []
        self._last_activated_ids: List[str] = []
        self._neuron_norms: Dict[str, float] = {}

        for _ in range(n_neurons):
            n = Neuron.create(self.n_dims)
            self.neurons[n.id] = n
        self._wire_random_connections()
        self._record_snapshot("initialized")

    def _resolve_embedding(self, n_dims: int):
        mode = self.embedding_mode or "auto"
        if mode == "legacy":
            return max(16, min(n_dims, 64)), None
        model = _get_sentence_model()
        if model is None:
            return n_dims, None
        if mode == "medium":
            target = min(384, max(64, n_dims))
            return target, model
        return 384, model

    def rebuild_embedding(self, embedding_mode: str) -> bool:
        """Switch embedding representation at runtime by re-projecting neurons."""
        old_mode, old_dim = self.embedding_mode, self.n_dims
        if embedding_mode == old_mode:
            return True
        self.embedding_mode = embedding_mode
        self.n_dims, self._st_model = self._resolve_embedding(old_dim)
        if self.n_dims == old_dim:
            return True
        for neuron in self.neurons.values():
            neuron.internal_state = _project(neuron.internal_state, self.n_dims)
            neuron.representation_vector = _project(
                neuron.representation_vector, self.n_dims
            )
        self.vocab = OrderedDict(
            (token, _project(vec, self.n_dims))
            for token, vec in self.vocab.items()
        )
        return True

    def _wire_random_connections(self, min_connections: int = 4):
        ids = list(self.neurons.keys())
        for nid in ids:
            n_conn = max(min_connections, min(6, len(ids) - 1))
            targets = np.random.choice(
                [x for x in ids if x != nid],
                size=min(n_conn, len(ids) - 1), replace=False,
            )
            for target in targets:
                weight = np.random.uniform(0.3, 0.9)
                self.neurons[nid].add_connection(target, weight)

    def _add_to_vocab(self, token: str, vec: np.ndarray) -> None:
        if token in self.vocab:
            self.vocab.move_to_end(token)
        else:
            self.vocab[token] = vec
        while len(self.vocab) > _VOCAB_MAX:
            self.vocab.popitem(last=False)

    def embed_text(self, text: str) -> np.ndarray:
        global _EMBED_CACHE
        with _EMBED_CACHE_LOCK:
            cached = _EMBED_CACHE.get(text)
            if cached is not None and cached.shape[0] == self.n_dims:
                _EMBED_CACHE.move_to_end(text)
                metrics_collector.record_cache(True)
                return cached

        t0 = time.time()
        model = self._st_model
        if model is not None:
            emb = model.encode(text, normalize_embeddings=True, show_progress_bar=False)
            result = np.array(emb, dtype=np.float64)
            if result.shape[0] != self.n_dims:
                result = _project(result, self.n_dims)
        else:
            result = self._embed_text_local(text)

        # Track all words permanently in vocab (even with sentence-transformers)
        for token in text.lower().split():
            clean = token.strip(".,!?;:'\"()[]{}<>")
            if clean and clean not in self.vocab:
                seed = hash(clean) & 0x7FFFFFFF
                rng = np.random.RandomState(seed)
                self._add_to_vocab(clean, rng.randn(self.n_dims) * 0.05)

        with _EMBED_CACHE_LOCK:
            _EMBED_CACHE[text] = result
            if len(_EMBED_CACHE) > _EMBED_CACHE_MAX:
                _EMBED_CACHE.popitem(last=False)
        metrics_collector.record_embedding((time.time() - t0) * 1000)
        metrics_collector.record_cache(False)
        return result

    def _embed_text_local(self, text: str) -> np.ndarray:
        text = text.lower()
        tokens = text.split()
        if not tokens:
            return np.zeros(self.n_dims)

        embedding = np.zeros(self.n_dims)
        freq = {}
        for t in tokens:
            key = t.strip(".,!?;:'\"()[]{}<>")
            if key:
                freq[key] = freq.get(key, 0) + 1

        for i, token in enumerate(tokens):
            token = token.strip(".,!?;:'\"()[]{}<>")
            if not token:
                continue
            if token not in self.vocab:
                seed = hash(token) & 0x7FFFFFFF
                rng = np.random.RandomState(seed)
                self._add_to_vocab(token, rng.randn(self.n_dims) * 0.05)
            else:
                self.vocab.move_to_end(token)

            vec = self.vocab[token].copy()

            freq_weight = 1.0 + 0.3 * math.log(freq.get(token, 0) + 1)
            position_weight = 1.0 + 0.2 * (1.0 - i / max(len(tokens), 1))

            ngram_bonus = np.zeros(self.n_dims)
            if i < len(tokens) - 1:
                bigram = token + "_" + tokens[i + 1]
                if bigram in self.vocab:
                    self.vocab.move_to_end(bigram)
                    ngram_bonus = self.vocab[bigram] * 0.15
                else:
                    bigram_seed = hash(bigram) & 0x7FFFFFFF
                    bigram_rng = np.random.RandomState(bigram_seed)
                    self._add_to_vocab(bigram, bigram_rng.randn(self.n_dims) * 0.03)
                    ngram_bonus = self.vocab[bigram] * 0.15

            embedding += vec * freq_weight * position_weight + ngram_bonus

        norm = np.linalg.norm(embedding)
        if norm > 0:
            embedding = embedding / norm
        return embedding

    async def async_embed_text(self, text: str) -> np.ndarray:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(_EMBED_POOL, self.embed_text, text)

    def process_question(self, embedding: np.ndarray) -> np.ndarray:
        active_neurons = self._select_neurons(embedding)
        self._last_activated_ids = list(active_neurons)
        if not active_neurons:
            return np.zeros(self.n_dims)

        layer_output = embedding.copy()
        for _ in range(3):
            next_output = np.zeros(self.n_dims)
            for nid in active_neurons:
                neuron = self.neurons[nid]
                neuron_output = neuron.activate(layer_output)
                next_output += neuron.weight * neuron_output
                for conn in neuron.connections:
                    if conn.target_id in active_neurons:
                        conn.last_activated = time.time()
                        conn.strength = min(1.0, conn.strength + 0.02)
            layer_output = np.tanh(next_output / max(len(active_neurons), 1))

        layer_output = layer_output * (1.0 + 0.2 * len(active_neurons) / 10.0)
        return layer_output

    def update_neuron_specializations(self, question_type: str, embedding: np.ndarray) -> None:
        for nid in self._last_activated_ids:
            neuron = self.neurons.get(nid)
            if neuron is None:
                continue
            # Boost profile dimension matching question type
            spec_map = {
                "knowledge": "memory",
                "reasoning": "reasoning",
                "language": "language",
                "creativity": "attention",
                "identity": "self",
                "autonomy": "self",
                "stability": "memory",
            }
            target = spec_map.get(question_type, "memory")
            if target in neuron.specialization_profile:
                old = neuron.specialization_profile[target]
                neuron.specialization_profile[target] = min(1.0, old + 0.05)
            neuron.update_specialization()

    def _select_neurons(self, embedding: np.ndarray, top_k: int = 6) -> List[str]:
        emb_norm = np.linalg.norm(embedding)
        nids = list(self.neurons.keys())
        if not nids:
            return []
        states = np.array([self.neurons[nid].internal_state for nid in nids])
        state_norms = np.linalg.norm(states, axis=1)
        sims = np.dot(states, embedding) / (emb_norm * state_norms + 1e-8)

        total_act = sum(n.activation_count for n in self.neurons.values())
        scored: List[Tuple[float, str]] = []
        for i, nid in enumerate(nids):
            neuron = self.neurons[nid]
            utility = neuron.compute_utility()
            boost = 1.0 + 0.5 * (neuron.activation_count / max(total_act, 1))
            scored.append((float(sims[i]) * utility * boost, nid))
        scored.sort(reverse=True, key=lambda x: x[0])

        # Ensure at least 1 neuron per specialization type
        spec_groups: Dict[str, List[Tuple[float, str]]] = {}
        for score, nid in scored:
            n = self.neurons[nid]
            spec = getattr(n, 'specialization', 'general')
            spec_groups.setdefault(spec, []).append((score, nid))

        selected: List[str] = []
        seen: Set[str] = set()
        # Pick the best from each specialization
        for spec, items in spec_groups.items():
            items.sort(reverse=True, key=lambda x: x[0])
            best = items[0][1]
            selected.append(best)
            seen.add(best)

        # Fill remaining with the highest-scored not yet selected
        for _, nid in scored:
            if len(selected) >= top_k:
                break
            if nid not in seen:
                selected.append(nid)
                seen.add(nid)

        return selected

    def retrieve_knowledge(
        self, question_embedding: np.ndarray, memory: EvolutionaryMemory, top_k: int = 3,
    ) -> List[str]:
        return [f.content for f in memory.retrieve(question_embedding, top_k=top_k) if f.content]

    def generate_response(self, processed: np.ndarray, question: QuestionAnalysis,
                          memory: EvolutionaryMemory | None = None,
                          neural_lm: bool = False,
                          conversation_context: Optional[List[Dict[str, Any]]] = None,
                          active_ids: Optional[List[str]] = None) -> Tuple[str, float, float]:
        avg_activation = float(np.mean(np.abs(processed)))
        base_confidence = np.clip(avg_activation * 2.0, 0.05, 0.95)
        familiarity = 0.0
        for nid in (active_ids or [])[:3]:
            n = self.neurons.get(nid)
            if n is None:
                continue
            sim = float(np.dot(question.embedding, n.internal_state) / (
                np.linalg.norm(question.embedding) * np.linalg.norm(n.internal_state) + 1e-8
            ))
            if sim > familiarity:
                familiarity = sim
        familiarity *= 0.3
        confidence = np.clip(base_confidence + familiarity, 0.05, 0.98)
        doubt = np.clip(1.0 - confidence, 0.02, 0.95)

        if neural_lm and len(self.neurons) >= 5:
            from core.neural_lm import NeuralLM
            lm = NeuralLM(self)
            if not active_ids:
                active_ids = self._select_neurons(question.embedding, top_k=6)
            answer = lm.generate(question, active_ids, memory,
                                 max_tokens=300,
                                 conversation_context=conversation_context)
        else:
            answer = self._synthesize_answer(question, memory)

        return answer, confidence, doubt

    def _synthesize_answer(self, question: QuestionAnalysis,
                           memory: EvolutionaryMemory | None = None) -> str:
        import re as _re

        known = []
        if memory:
            items = memory.retrieve(question.embedding, top_k=5)
            for item in items:
                content = item.content.strip() if item.content else ""
                if len(content) < 5:
                    continue
                if any(ord(c) < 9 or (13 < ord(c) < 32) for c in content):
                    continue
                if content.startswith("New pattern from:"):
                    continue
                if "don't have information" in content or \
                   "Upload files or scan web" in content or \
                   "Carica file o esegui una scansione web" in content or \
                   "Non ho informazioni" in content or \
                   "I'm learning from every interaction" in content or \
                   "generic knowledge base" in content or \
                   "show promising results according to" in content or \
                   "mostrano risultati promettenti secondo" in content:
                    continue
                if content.startswith("Q:") and "A:" in content:
                    parts = content.split("A:", 1)
                    if len(parts) > 1 and len(parts[1].strip()) > 10:
                        text = parts[1].strip()
                        for prefix in ["Based on my sources:", "I'm analyzing this through my neural network:",
                                       "I found relevant information:"]:
                            if text.startswith(prefix):
                                text = text[len(prefix):].strip()
                                break
                        text = _re.sub(r"^[A-Z][a-zA-Z]*(-[A-Z][a-zA-Z]*)?:\s*", "", text)
                        text = _re.sub(r"^[A-Za-z][a-zA-Z\s]*[-–—]\s*[A-Z][a-zA-Z]+:\s*", "", text)
                        known.append(text)
                else:
                    cleaned = content.lstrip("\u2022 ").lstrip("- ").strip()
                    cleaned = _re.sub(r"^[A-Z][a-zA-Z]*(-[A-Z][a-zA-Z]*)?:\s*", "", cleaned)
                    cleaned = _re.sub(r"^[A-Za-z][a-zA-Z\s]*[-–—]\s*[A-Z][a-zA-Z]+:\s*", "", cleaned)
                    known.append(cleaned)

        if known:
            seen = set()
            unique = []
            for text in known:
                key = text[:80]
                if key in seen:
                    continue
                seen.add(key)
                unique.append(text)
            if unique:
                return "I found relevant information: " + " ".join(unique[:3])

        words = [w for w in question.content.lower().split() if len(w) > 3]
        topic = " ".join(words[:5]) if words else ""
        if topic:
            return (
                f"I don't have information about '{topic}' yet. "
                "Upload files or scan web sources to add knowledge on this topic."
            )

        return "I don't have information about this topic. Upload files or scan web sources to add knowledge."

    def learn_from_experience(self, embedding: np.ndarray, error: float, doubt: float) -> None:
        if error > 0.3 or doubt > 0.5:
            new_neuron = Neuron.create(self.n_dims)
            new_neuron.internal_state = embedding * 0.7 + np.random.randn(self.n_dims) * 0.03
            new_neuron.confidence = max(0.3, 1.0 - error)
            self.neurons[new_neuron.id] = new_neuron

            emb_norm = np.linalg.norm(embedding)
            neuron_ids = [nid for nid in self.neurons if nid != new_neuron.id]

            if neuron_ids:
                matrix = np.array([self.neurons[nid].internal_state for nid in neuron_ids])
                norms = np.linalg.norm(matrix, axis=1)
                sims = np.dot(matrix, embedding) / (emb_norm * norms + 1e-8)
                k = min(4, len(neuron_ids))
                top_indices = np.argpartition(sims, -k)[-k:]
                top_indices = top_indices[np.argsort(sims[top_indices])[::-1]]
                sims = [(float(sims[idx]), neuron_ids[idx]) for idx in top_indices]
            else:
                sims = []

            connections_made = 0
            for sim, nid in sims:
                if sim > 0.1 or connections_made < 2:
                    weight = max(0.3, min(0.9, sim))
                    new_neuron.add_connection(nid, weight)
                    other = self.neurons[nid]
                    other.add_connection(new_neuron.id, weight * 0.8)
                    connections_made += 1

            if connections_made < 2:
                ids = [x for x in self.neurons.keys() if x != new_neuron.id]
                if ids:
                    targets = np.random.choice(ids, size=min(2, len(ids)), replace=False)
                    for t in targets:
                        new_neuron.add_connection(t, 0.3)
                        self.neurons[t].add_connection(new_neuron.id, 0.3)

            self._record_snapshot(f"new_neuron_{connections_made}_conn")
            return True
        return False

    def adapt_connections(self, error: float) -> None:
        changed = False
        for neuron in self.neurons.values():
            for conn in neuron.connections[:]:
                if error > 0.3:
                    conn.weight = min(1.0, conn.weight * 1.08)
                else:
                    conn.weight = min(1.0, conn.weight * 1.02)

                conn.strength = min(1.0, conn.strength + 0.01 * (1.0 - error))

                if conn.utility() < 0.01 and len(neuron.connections) > 3:
                    neuron.connections.remove(conn)
                    changed = True

        if len(self.neurons) >= 2:
            ids = list(self.neurons.keys())
            for nid in ids:
                neuron = self.neurons[nid]
                if len(neuron.connections) < 2:
                    available = [x for x in ids if x != nid and x not in [c.target_id for c in neuron.connections]]
                    if available:
                        target = np.random.choice(available)
                        neuron.add_connection(target, 0.3)
                        self.neurons[target].add_connection(nid, 0.3)
                        changed = True

        if changed:
            self._record_snapshot("connection_update")

    def prune_weak_neurons(self, threshold: float = 0.02) -> int:
        now = time.time()
        to_remove = []
        for nid, neuron in self.neurons.items():
            if len(self.neurons) <= 20:
                break
            age = now - neuron.creation_time
            if age < 300:
                continue
            if neuron.compute_utility() < threshold:
                to_remove.append(nid)

        removed_set = set(to_remove)
        for nid in to_remove:
            del self.neurons[nid]

        # Single pass to clean all connections referencing removed neurons
        for neuron in self.neurons.values():
            neuron.connections = [c for c in neuron.connections if c.target_id not in removed_set]

        if to_remove and self.neurons:
            survivors = list(self.neurons.keys())
            if len(survivors) >= 2:
                a, b = np.random.choice(survivors, size=2, replace=False)
                self.neurons[a].add_connection(b, 0.25)
                self.neurons[b].add_connection(a, 0.25)

        if to_remove:
            self._record_snapshot(f"pruned_{len(to_remove)}_neurons")
        return len(to_remove)

    def _record_snapshot(self, reason: str = "step"):
        total_conn = 0
        total_conf = 0.0
        total_weight = 0.0
        for n in self.neurons.values():
            total_conn += len(n.connections)
            total_conf += n.confidence
            total_weight += n.weight
        count = max(len(self.neurons), 1)
        self.evolution_history.append({
            "timestamp": time.time(),
            "neuron_count": count - 1,
            "connection_count": total_conn,
            "avg_confidence": total_conf / count,
            "avg_weight": total_weight / count,
            "avg_connections_per_neuron": total_conn / count,
            "vocab_size": len(self.vocab),
            "reason": reason,
        })
        if len(self.evolution_history) > 500:
            self.evolution_history = self.evolution_history[-300:]

    def generate_response_structured(
        self, processed: np.ndarray, question: QuestionAnalysis,
        memory: EvolutionaryMemory | None = None,
        neural_lm: bool = False,
        conversation_context: Optional[List[Dict[str, Any]]] = None,
    ) -> Tuple[str, float, float, int]:
        active_ids = self._last_activated_ids
        answer, confidence, doubt = self.generate_response(
            processed, question, memory, neural_lm, conversation_context,
            active_ids=active_ids,
        )
        num_activated = len(active_ids)
        return answer, confidence, doubt, num_activated

    def get_last_activated_count(self) -> int:
        return len(self._last_activated_ids)

    def get_state(self) -> Dict:
        return {
            "neuron_count": len(self.neurons),
            "connection_count": sum(len(n.connections) for n in self.neurons.values()),
            "avg_confidence": float(np.mean([n.confidence for n in self.neurons.values()])),
            "avg_weight": float(np.mean([n.weight for n in self.neurons.values()])),
            "total_activations": sum(n.activation_count for n in self.neurons.values()),
            "vocab_size": len(self.vocab),
        }

    def get_evolution_history(self) -> List[Dict]:
        return self.evolution_history[-200:]

    def get_network_graph(self) -> Dict:
        nodes = []
        edges = []
        now = time.time()

        # Pre-build connection set for O(1) bidirectional check
        conn_set = set()
        for nid, n in self.neurons.items():
            for c in n.connections:
                conn_set.add((nid, c.target_id))

        for nid, n in self.neurons.items():
            age = now - n.creation_time
            nodes.append({
                "id": nid,
                "weight": round(float(n.weight), 3),
                "confidence": round(float(n.confidence), 3),
                "activation_count": n.activation_count,
                "age": round(age, 1),
                "connections": len(n.connections),
                "utility": round(float(n.compute_utility()), 4),
                "specialization": n.specialization,
            })
        seen = set()
        for nid, n in self.neurons.items():
            for c in n.connections:
                key = tuple(sorted([nid, c.target_id]))
                if key not in seen:
                    seen.add(key)
                    edges.append({
                        "source": nid,
                        "target": c.target_id,
                        "weight": round(float(c.weight), 3),
                        "strength": round(float(c.strength), 3),
                        "bidirectional": (c.target_id, nid) in conn_set,
                    })
        return {"nodes": nodes, "edges": edges}

    def map_neurons_to_concepts(self, semantic_graph: SemanticGraph,
                                 threshold: float = 0.25) -> List[Dict]:
        if not self.neurons or not semantic_graph.concepts:
            return []

        neuron_ids = list(self.neurons.keys())
        concept_ids = list(semantic_graph.concepts.keys())

        # Build matrices for vectorized computation
        neuron_matrix = np.array([self.neurons[nid].internal_state for nid in neuron_ids])
        concept_matrix = np.array([semantic_graph.concepts[cid].embedding for cid in concept_ids])

        # Pre-compute norms
        neuron_norms = np.linalg.norm(neuron_matrix, axis=1, keepdims=True)
        concept_norms = np.linalg.norm(concept_matrix, axis=1, keepdims=True)

        # Single matrix multiply: (n_neurons, dims) x (dims, n_concepts) -> (n_neurons, n_concepts)
        sims = (neuron_matrix / (neuron_norms + 1e-8)) @ (concept_matrix / (concept_norms + 1e-8)).T

        links = []
        for i, nid in enumerate(neuron_ids):
            best_j = int(np.argmax(sims[i]))
            best_sim = float(sims[i, best_j])
            if best_sim > threshold:
                cid = concept_ids[best_j]
                links.append({
                    "neuron_id": nid,
                    "concept_id": cid,
                    "concept_label": semantic_graph.concepts[cid].label,
                    "similarity": round(best_sim, 3),
                })
        return links

    def get_activation_data(self) -> Dict:
        active = self._last_activated_ids or list(self.neurons.keys())[:5]
        path = []
        seen = set()
        for nid in active:
            if nid in self.neurons and nid not in seen:
                seen.add(nid)
                n = self.neurons[nid]
                path.append({
                    "id": nid,
                    "confidence": round(float(n.confidence), 3),
                    "weight": round(float(n.weight), 3),
                    "utility": round(float(n.compute_utility()), 4),
                    "specialization": getattr(n, 'specialization', 'general'),
                })
        answer_data = dict(self._last_answer_data)
        return {"activation_path": path, "answer_data": answer_data}

    # ── Neural Cognitive Substrate (Phase 7) ────────────────────────────────

    def get_substrate_state(self) -> Dict:
        total = len(self.neurons)
        if total == 0:
            return {}
        states = [n.internal_state for n in self.neurons.values()]
        mean_state = np.mean(states, axis=0)
        spec_counts: Dict[str, int] = {}
        for n in self.neurons.values():
            s = getattr(n, 'specialization', 'general')
            spec_counts[s] = spec_counts.get(s, 0) + 1
        activation_levels = [getattr(n, 'activity_level', 0.0) for n in self.neurons.values()]
        return {
            "neuron_count": total,
            "connection_count": sum(len(n.connections) for n in self.neurons.values()),
            "mean_activation": round(float(np.mean(activation_levels)), 3),
            "mean_confidence": round(float(np.mean([n.confidence for n in self.neurons.values()])), 3),
            "specializations": spec_counts,
            "mean_state_norm": round(float(np.linalg.norm(mean_state)), 3),
        }

    def get_functional_network(self, network_type: str) -> Dict:
        nids = []
        for nid, n in self.neurons.items():
            spec = getattr(n, 'specialization', 'general')
            if spec == network_type or network_type == "all":
                nids.append(nid)
        neurons_data = []
        for nid in nids:
            n = self.neurons[nid]
            neurons_data.append({
                "id": nid,
                "specialization": getattr(n, 'specialization', 'general'),
                "activity_level": round(float(getattr(n, 'activity_level', 0.0)), 3),
                "confidence": round(float(n.confidence), 3),
                "connections": len(n.connections),
                "utility": round(float(n.compute_utility()), 4),
            })
        return {
            "network_type": network_type,
            "neuron_count": len(nids),
            "neurons": neurons_data[:50],
        }

    def get_neural_language_mapping(self, semantic_graph) -> Dict:
        if not self.neurons or not semantic_graph.concepts:
            return {"mappings": [], "total": 0}

        neuron_ids = list(self.neurons.keys())
        concept_ids = list(semantic_graph.concepts.keys())

        # Build matrices for vectorized computation
        neuron_matrix = np.array([self.neurons[nid].internal_state for nid in neuron_ids])
        concept_matrix = np.array([semantic_graph.concepts[cid].embedding for cid in concept_ids])

        # Pre-compute norms
        neuron_norms = np.linalg.norm(neuron_matrix, axis=1, keepdims=True)
        concept_norms = np.linalg.norm(concept_matrix, axis=1, keepdims=True)

        # Single matrix multiply
        sims = (neuron_matrix / (neuron_norms + 1e-8)) @ (concept_matrix / (concept_norms + 1e-8)).T

        mappings = []
        # Find all mappings above threshold
        for i, nid in enumerate(neuron_ids):
            for j, cid in enumerate(concept_ids):
                sim = float(sims[i, j])
                if sim > 0.3:
                    mappings.append({
                        "neuron_id": nid,
                        "concept_id": cid,
                        "concept_label": semantic_graph.concepts[cid].label,
                        "similarity": round(sim, 3),
                        "neuron_specialization": getattr(self.neurons[nid], 'specialization', 'general'),
                    })
        return {"mappings": mappings[:100], "total": len(mappings)}
