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
from models.neural_determinism import generator as _det_generator
from models.neural_determinism import vector as _det_vector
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

#: The nine neuron types of the live network.
NEURON_TYPES: Tuple[str, ...] = (
    "general", "self", "memory", "concept", "language",
    "attention", "motor", "reasoning", "simulation",
)
TYPED_NEURONS_PER_TYPE: int = 4
#: A knowledge neuron is born only for a concept no neuron already represents.
KNOWLEDGE_NOVELTY_MAX: float = 0.97
#: Upper bound on knowledge neurons created in one boot.
KNOWLEDGE_NEURONS_MAX: int = 1000
#: Pruning floor: the seeded population never shrinks below one full set.
MINIMUM_NEURONS: int = len(NEURON_TYPES) * TYPED_NEURONS_PER_TYPE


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


#: Pending experiences kept for background births (C7).
BACKGROUND_EXPERIENCE_WINDOW = 16
#: An experience this similar to an existing neuron does not seed a new one.
BACKGROUND_NOVELTY_MAX = 0.97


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
        # Experiences seen since the last background birth (C7): each one can
        # seed at most one neuron, so growth stops when questions stop.
        self._pending_experiences: List[np.ndarray] = []

        for ordinal in range(n_neurons):
            n = Neuron.create(self.n_dims, seed=("init", ordinal))
            self.neurons[n.id] = n
        self._wire_random_connections()
        self._record_snapshot("initialized")

    def dimension_status(self) -> Dict[str, Any]:
        """Whether query embeddings can be compared with the neuron states.

        A restored blob keeps its neuron dimension. If the encoder then fails to
        load, ``n_dims`` falls back to the local embedding and every comparison
        raises. Persisted neurons are never rescaled to hide this: callers read
        ``coherent`` and degrade explicitly.
        """
        neuron_dims = sorted({
            int(np.asarray(n.internal_state).shape[0]) for n in self.neurons.values()
        })
        return {
            "encoder_available": self._st_model is not None,
            "embedding_dim": int(self.n_dims),
            "neuron_dims": neuron_dims,
            "coherent": all(d == self.n_dims for d in neuron_dims),
        }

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

    def ensure_typed_population(self, per_type: int = TYPED_NEURONS_PER_TYPE) -> Dict[str, Any]:
        """Hold at least ``per_type`` type-locked neurons for each neuron type.

        Called at boot, after restore. Deterministic: existing neurons are taken
        in insertion order, new ones come from content-keyed seeds. Runtime only,
        this never persists anything. An engine whose neurons cannot be compared
        with the current encoder is left alone rather than given mixed sizes.
        """
        status = self.dimension_status()
        if self.neurons and not status["coherent"]:
            return {"skipped": "incoherent_dimensions", "added": 0, "locked": 0,
                    "total": len(self.neurons)}

        per_type_locked: Dict[str, int] = {t: 0 for t in NEURON_TYPES}
        for neuron in self.neurons.values():
            kind = neuron.specialization
            if kind in per_type_locked and per_type_locked[kind] < per_type:
                neuron.type_locked = True
                per_type_locked[kind] += 1

        # Never-used general neurons take a missing type before any new neuron
        # is created, so a fresh engine ends at exactly one full set.
        spare = [
            n for n in self.neurons.values()
            if not n.type_locked and n.specialization == "general" and n.activation_count == 0
        ]
        retyped = 0
        for kind in NEURON_TYPES:
            while per_type_locked[kind] < per_type and spare:
                neuron = spare.pop(0)
                neuron.specialization = kind
                neuron.type_locked = True
                per_type_locked[kind] += 1
                retyped += 1

        added = 0
        for kind in NEURON_TYPES:
            while per_type_locked[kind] < per_type:
                ordinal = per_type_locked[kind]
                neuron = Neuron.create(self.n_dims, specialization=kind, seed=("typed", kind, ordinal))
                neuron.type_locked = True
                existing = list(self.neurons.keys())
                self.neurons[neuron.id] = neuron
                if existing:
                    picks = _det_generator("typed.wire", kind, ordinal, len(existing)).choice(
                        existing, size=min(4, len(existing)), replace=False,
                    )
                    for slot, target in enumerate(picks):
                        weight = float(
                            _det_generator("typed.weight", kind, ordinal, slot).uniform(0.3, 0.9)
                        )
                        neuron.add_connection(str(target), weight)
                        self.neurons[str(target)].add_connection(neuron.id, weight)
                per_type_locked[kind] += 1
                added += 1

        if added or retyped:
            self._record_snapshot(f"typed_population_{added}_added_{retyped}_retyped")
        return {
            "added": added,
            "retyped": retyped,
            "locked": sum(per_type_locked.values()),
            "total": len(self.neurons),
        }

    def seed_from_knowledge(
        self,
        concepts: List[Tuple[str, np.ndarray, float]],
        relations: List[Tuple[str, str, float]] = (),
        limit: int = KNOWLEDGE_NEURONS_MAX,
    ) -> Dict[str, Any]:
        """One neuron per consolidated concept, wired as the graph relates them.

        ``concepts`` are (label, embedding, confidence) of concepts the KAE
        consolidated; ``relations`` are (label, label, confidence) of their
        validated edges. A concept already represented by a neuron (cosine >=
        KNOWLEDGE_NOVELTY_MAX) anchors that neuron instead of adding one.
        Anchored neurons are never pruned while the concept stays consolidated.
        Deterministic (concepts in label order, content-keyed seeds); runtime
        only, nothing is persisted.
        """
        out = {"added": 0, "anchored_existing": 0, "relations_wired": 0,
               "skipped": "", "total": len(self.neurons)}
        if self.neurons and not self.dimension_status()["coherent"]:
            out["skipped"] = "incoherent_dimensions"
            return out
        by_label: Dict[str, str] = {}
        seen: set = set()
        for label, emb, conf in sorted(concepts, key=lambda c: str(c[0]).casefold()):
            key = str(label).strip().casefold()
            if not key or key in seen:
                continue
            seen.add(key)
            emb = np.asarray(emb, dtype=float)
            if emb.ndim != 1 or emb.size != self.n_dims or not np.any(emb):
                continue
            kid = "k" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:7]
            if kid in self.neurons:  # seeded before (this boot or a persisted one)
                self.neurons[kid].concept_anchor = self.neurons[kid].concept_anchor or str(label)
                by_label[key] = kid
                continue
            ids = list(self.neurons)
            best_id, best_sim = None, -1.0
            if ids:
                matrix = np.array([self.neurons[n].internal_state for n in ids])
                sims = matrix @ emb / (np.linalg.norm(matrix, axis=1) * np.linalg.norm(emb) + 1e-8)
                idx = int(np.argmax(sims))
                best_id, best_sim = ids[idx], float(sims[idx])
            if best_id is not None and best_sim >= KNOWLEDGE_NOVELTY_MAX:
                neuron = self.neurons[best_id]
                if not neuron.concept_anchor:
                    neuron.concept_anchor = str(label)
                    out["anchored_existing"] += 1
                by_label[key] = best_id
                continue
            if out["added"] >= limit:
                continue
            neuron = Neuron.create(self.n_dims, specialization="concept", seed=("knowledge", key))
            neuron.id = kid
            neuron.internal_state = emb * 0.7 + _det_vector(self.n_dims, "knowledge.state", key) * 0.03
            neuron.representation_vector = neuron.internal_state.copy()
            neuron.confidence = max(0.3, min(0.999, float(conf or 0.5)))
            neuron.concept_anchor = str(label)
            if ids:
                order = np.argsort(-sims, kind="stable")[:2]
                for idx in order:
                    target = ids[int(idx)]
                    weight = max(0.3, min(0.9, float(sims[int(idx)])))
                    neuron.add_connection(target, weight)
                    self.neurons[target].add_connection(neuron.id, weight * 0.8)
            self.neurons[neuron.id] = neuron
            by_label[key] = neuron.id
            out["added"] += 1
        for a, b, conf in relations:
            src = by_label.get(str(a).strip().casefold())
            dst = by_label.get(str(b).strip().casefold())
            if not src or not dst or src == dst:
                continue
            weight = max(0.3, min(0.9, float(conf or 0.5)))
            if not any(c.target_id == dst for c in self.neurons[src].connections):
                self.neurons[src].add_connection(dst, weight)
                self.neurons[dst].add_connection(src, weight * 0.8)
                out["relations_wired"] += 1
        if out["added"] or out["relations_wired"]:
            self._record_snapshot(f"knowledge_neurons_{out['added']}_added")
        out["total"] = len(self.neurons)
        return out

    def _wire_random_connections(self, min_connections: int = 4):
        """Wire an initial topology deterministically.

        Keyed by the neuron's position in insertion order, which is itself
        deterministic: the wiring is identical in every process and does not
        depend on the process-global RNG stream.
        """
        ids = list(self.neurons.keys())
        for ordinal, nid in enumerate(ids):
            n_conn = max(min_connections, min(6, len(ids) - 1))
            candidates = [x for x in ids if x != nid]
            targets = _det_generator("wire", ordinal, len(ids)).choice(
                candidates,
                size=min(n_conn, len(candidates)), replace=False,
            )
            for target in targets:
                weight = float(
                    _det_generator("wire.weight", ordinal, len(ids)).uniform(0.3, 0.9)
                )
                self.neurons[nid].add_connection(target, weight)

    def _add_to_vocab(self, token: str, vec: np.ndarray) -> None:
        if token in self.vocab:
            self.vocab.move_to_end(token)
        else:
            self.vocab[token] = vec
        while len(self.vocab) > _VOCAB_MAX:
            self.vocab.popitem(last=False)

    def similarities(self, text: str, others: List[str]) -> List[float]:
        """Cosine of ``text`` with each of ``others``; read-only, nothing is learned."""
        if not others:
            return []
        vectors = self._st_model.encode([text, *others], normalize_embeddings=True, show_progress_bar=False)
        return [float(x) for x in vectors[1:] @ vectors[0]]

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
                # Stable content digest, NOT builtin hash() (see below).
                self._add_to_vocab(clean, _det_vector(self.n_dims, "vocab.token", clean) * 0.05)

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
                # Stable content digest, NOT builtin hash(): str hashing is
                # randomized per process by PYTHONHASHSEED, so the unigram
                # projection -- and therefore every derived embedding and the
                # answer confidence -- used to change from run to run.
                self._add_to_vocab(token, _det_vector(self.n_dims, "vocab.token", token) * 0.05)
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
                    # Stable content digest, NOT builtin hash(): str hashing is
                    # randomized per process by PYTHONHASHSEED, so the bigram
                    # projection -- and therefore the query embedding, the
                    # activated neuron set and the answer confidence -- used to
                    # change from run to run.
                    bigram_vec = _det_vector(
                        self.n_dims, "vocab.bigram", bigram
                    ) * 0.03
                    self._add_to_vocab(bigram, bigram_vec)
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
        self._remember_experience(embedding)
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

    def _remember_experience(self, embedding: np.ndarray) -> None:
        pending = getattr(self, "_pending_experiences", None)
        if pending is None:
            pending = self._pending_experiences = []
        vec = np.asarray(embedding, dtype=float)
        if vec.shape != (self.n_dims,) or not np.any(vec):
            return
        pending.append(vec.copy())
        del pending[:-BACKGROUND_EXPERIENCE_WINDOW]

    def grow_on_change(self, change: float, threshold: float) -> Dict[str, Any]:
        """C7: when C_h crosses the threshold, a neuron is born from experience.

        The seed is the pending experience least represented by the current
        neurons (lowest best cosine). An experience already represented
        (best cosine >= BACKGROUND_NOVELTY_MAX) seeds nothing: crossing the
        threshold is a reason to grow, not a licence to duplicate. At most one
        birth per call; the used experience is consumed, so with no new
        questions there is nothing left to grow from.
        """
        out: Dict[str, Any] = {"born": False, "reason": "", "change": float(change),
                               "threshold": float(threshold), "neuron_id": None,
                               "connections": 0, "novelty": None}
        if change <= threshold:
            out["reason"] = "below_threshold"
            return out
        pending = list(getattr(self, "_pending_experiences", None) or [])
        if not pending:
            out["reason"] = "no_pending_experience"
            return out
        ids = list(self.neurons)
        if ids:
            matrix = np.array([self.neurons[n].internal_state for n in ids])
            norms = np.linalg.norm(matrix, axis=1) + 1e-8
        best_idx, best_sim = -1, 2.0
        for i, emb in enumerate(pending):
            if not ids:
                sim = 0.0
            else:
                sim = float(np.max(matrix @ emb / (norms * (np.linalg.norm(emb) + 1e-8))))
            if round(sim, 6) < round(best_sim, 6):
                best_idx, best_sim = i, sim
        if best_sim >= BACKGROUND_NOVELTY_MAX:
            self._pending_experiences = []
            out["reason"] = "already_represented"
            out["novelty"] = round(1.0 - best_sim, 6)
            return out
        seed = pending[best_idx]
        before = set(self.neurons)
        # Same birth rule as a question-time birth: the novelty of the seed plays
        # the role of the prediction error.
        self.learn_from_experience(seed, error=max(0.31, 1.0 - best_sim), doubt=0.0)
        born = [n for n in self.neurons if n not in before]
        self._pending_experiences = [e for i, e in enumerate(pending) if i != best_idx]
        if not born:
            out["reason"] = "birth_refused"
            return out
        nid = born[0]
        out.update(born=True, reason="threshold_crossed", neuron_id=nid,
                   connections=len(self.neurons[nid].connections),
                   novelty=round(1.0 - best_sim, 6))
        return out

    def learn_from_experience(self, embedding: np.ndarray, error: float, doubt: float) -> None:
        if error > 0.3 or doubt > 0.5:
            # Keyed by the experience content: the same embedding always yields
            # the same neuron state, in any process and in any call order.
            new_neuron = Neuron.create(self.n_dims, seed=("experience", embedding))
            new_neuron.internal_state = (
                embedding * 0.7
                + _det_vector(self.n_dims, "experience.state", embedding) * 0.03
            )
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
                    targets = _det_generator(
                        "experience.targets", embedding, len(ids)
                    ).choice(ids, size=min(2, len(ids)), replace=False)
                    for t in targets:
                        new_neuron.add_connection(t, 0.3)
                        self.neurons[t].add_connection(new_neuron.id, 0.3)

            self._record_snapshot(f"new_neuron_{connections_made}_conn")
            return True
        return False

    def decay_connections(self, factor: float = 0.998, floor: float = 0.05) -> Dict[str, Any]:
        """One evolution cycle of synaptic decay: w <- factor * w.

        Connection weights do not enter ``process_question``, so this does not
        change the output of an answer computed at the same moment.
        """
        before = 0.0
        after = 0.0
        count = 0
        for neuron in list(self.neurons.values()):
            for conn in list(neuron.connections):
                before += conn.weight
                conn.weight = max(floor, conn.weight * factor)
                conn.update_age()
                after += conn.weight
                count += 1
        return {
            "connections": count,
            "factor": factor,
            "mean_weight_before": round(before / count, 6) if count else 0.0,
            "mean_weight_after": round(after / count, 6) if count else 0.0,
        }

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
            for ordinal, nid in enumerate(ids):
                neuron = self.neurons[nid]
                if len(neuron.connections) < 2:
                    available = [x for x in ids if x != nid and x not in [c.target_id for c in neuron.connections]]
                    if available:
                        target = _det_generator(
                            "adapt.target", ordinal, len(ids)
                        ).choice(available)
                        neuron.add_connection(target, 0.3)
                        self.neurons[target].add_connection(nid, 0.3)
                        changed = True

        if changed:
            self._record_snapshot("connection_update")

    def prune_weak_neurons(self, threshold: float = 0.02,
                           min_age: float = 300.0,
                           minimum_neurons: int = MINIMUM_NEURONS) -> int:
        now = time.time()
        removable = len(self.neurons) - minimum_neurons
        if removable <= 0:
            return 0
        weak = []
        for nid, neuron in self.neurons.items():
            age = now - neuron.creation_time
            if age < min_age or neuron.type_locked or neuron.concept_anchor:
                continue
            utility = neuron.compute_utility()
            if utility < threshold:
                weak.append((utility, nid))
        # Stable sort: ties keep insertion order, because neuron ids are random
        # uuids. Utility decays with the clock, so it is compared rounded.
        weak.sort(key=lambda item: round(item[0], 4))
        to_remove = [nid for _, nid in weak[:removable]]

        removed_set = set(to_remove)
        for nid in to_remove:
            del self.neurons[nid]

        # Single pass to clean all connections referencing removed neurons
        for neuron in self.neurons.values():
            neuron.connections = [c for c in neuron.connections if c.target_id not in removed_set]

        if to_remove and self.neurons:
            survivors = sorted(
                self.neurons.values(),
                key=lambda n: (n.compute_utility(), n.confidence),
                reverse=True,
            )
            if len(survivors) >= 2:
                a, b = survivors[0].id, survivors[1].id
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
            "neuron_count": len(self.neurons),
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
