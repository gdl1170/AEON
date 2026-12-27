"""SymbolMemory — AEON's local Neural Language Substrate.

The substrate is a persistent, experience-driven memory of linguistic symbols
and their learned associations. It is the embodiment of:

    Esperienza -> Concetto -> Significato -> Simbolo

Principles enforced here:

- ``symbol != concept``: a symbol can be linked to several concepts with
  different contextual weights (polysemy); several symbols in different
  languages can be linked to the same concept (multilingualism).
- No pretrained embeddings, no LLM, no torch: the learned weight structures
  (symbol->concept links, symbol->symbol transition weights, semantic
  vectors) are built entirely from local experience with numpy.
- Every significant change keeps provenance (I-LANG-14).
- The memory grows, strengthens, weakens and prunes under an explicit
  budget (I-LANG-9).

The ``transitions`` table is a first-order (recurrent) Markov structure over
the symbol stream: it powers next-symbol prediction and provides the
self-supervised learning signal (prediction error) that drives learning
without any annotated dataset.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.error_handling import log_silent_error
from models.language_models import (
    ContextState,
    LanguageExperience,
    LanguageSequence,
    LinguisticPattern,
    SymbolConceptLink,
    SymbolProvenance,
    SymbolRecord,
)

_DEFAULT_STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "del", "dello",
    "della", "dei", "degli", "delle", "al", "allo", "alla", "ai", "agli",
    "alle", "dal", "dallo", "dalla", "dai", "dagli", "dalle", "nel", "nello",
    "nella", "nei", "negli", "nelle", "con", "su", "per", "tra", "fra", "di",
    "a", "da", "in", "che", "e", "ed", "o", "ma", "se", "non", "ci", "si",
    "the", "of", "to", "on", "at", "and", "or", "is", "are",
    "was", "were", "it", "he", "she", "they", "we", "you", "i",
}


class SymbolMemory:
    """Persistent, self-learning memory of linguistic symbols."""

    def __init__(
        self,
        *,
        embed_fn: Optional[Any] = None,
        max_symbols: int = 8000,
        learning_rate: float = 0.1,
        event_bus: Optional[Any] = None,
    ) -> None:
        self.embed_fn = embed_fn
        self.max_symbols = max_symbols
        self.learning_rate = learning_rate
        self.event_bus = event_bus

        self.symbols: Dict[str, SymbolRecord] = {}
        self.concept_symbols: Dict[str, List[str]] = {}
        self.transitions: Dict[Tuple[str, str], float] = {}
        self._protected_concepts: set = set()

        self.experiences: List[LanguageExperience] = []
        self.patterns: Dict[str, LinguisticPattern] = {}
        self.sequences: Dict[str, LanguageSequence] = {}
        self.context_states: List[ContextState] = []

        self.predictions_made: int = 0
        self.predictions_correct: int = 0
        self.prediction_error: float = 0.0
        self.doubt: float = 0.0
        self.last_prune: float = 0.0
        self.pruned_symbols: int = 0
        self.self_updates: int = 0

        self._max_experiences = 500
        self._max_context_states = 200
        self._max_patterns = 600
        self._max_sequences = 600

    # ── helpers ────────────────────────────────────────────────────────
    @staticmethod
    def _key(language: str, symbol: str) -> str:
        return f"{language}:{symbol}"

    @staticmethod
    def _is_stop(symbol: str) -> bool:
        return symbol.lower() in _DEFAULT_STOPWORDS

    def _record(self, key: str, experience: str, source: str,
                reason: str, prior: str = "", new: str = "",
                confidence: float = 0.5) -> None:
        sym = self.symbols.get(key)
        if sym is None:
            return
        sym.evolution_history.append(SymbolProvenance(
            experience=experience, source=source, reason=reason,
            prior_state=prior, new_state=new, confidence=confidence,
        ))
        if len(sym.evolution_history) > 200:
            sym.evolution_history = sym.evolution_history[-150:]

    def protect_concept(self, concept_id: str) -> None:
        """Mark a concept as fundamental so pruning never removes its symbols."""
        self._protected_concepts.add(concept_id)

    # ── observation / learning ─────────────────────────────────────────
    def observe(
        self,
        symbol: str,
        language: str,
        context_text: str,
        context_vector: Optional[np.ndarray] = None,
        concept_id: Optional[str] = None,
        *,
        source: str = "experience",
        role_hint: Optional[str] = None,
        local_vector: Optional[np.ndarray] = None,
    ) -> Dict[str, Any]:
        """Register an observation of ``symbol`` in ``context_text``.

        A single experience yields: a symbol record update (activation,
        confidence, utility), a weighted symbol->concept link (when a concept
        is active), co-occurrence / transition learning, a self-supervised
        prediction update, learned patterns/sequences, a recorded
        LanguageExperience (prediction, error, doubt, learning signal) and an
        adaptive plasticity update. ``local_vector`` (when provided) is AEON's
        own deterministic, model-free representation of the symbol; the
        optional ``context_vector`` remains the outer bootstrap context.
        """
        try:
            key = self._key(language, symbol.lower())
            now = time.time()
            new_symbol = key not in self.symbols

            vec = local_vector if local_vector is not None else context_vector

            if new_symbol:
                rec = SymbolRecord(
                    symbol=symbol.lower(),
                    language=language,
                    first_seen=now,
                    last_seen=now,
                    activation=0.2,
                    utility=0.0,
                    semantic_vector=(
                        list(vec) if vec is not None else []
                    ),
                )
                self.symbols[key] = rec
                self._record(key, context_text, source, "symbol_created",
                             new="new symbol")
            else:
                rec = self.symbols[key]
                rec.last_seen = now
                if vec is not None:
                    dim = len(vec) if hasattr(vec, "__len__") else 64
                    old = np.array(rec.semantic_vector or [0.0] * dim)
                    nv = old * 0.9 + np.asarray(vec) * 0.1
                    rec.semantic_vector = nv.tolist()

            rec.frequency += 1
            rec.confidence = min(1.0, rec.confidence + 0.02)
            rec.activation = min(1.0, rec.activation + 0.08)
            rec.utility = min(1.0, rec.utility + 0.05)
            rec.usage_history.append(now)
            if len(rec.usage_history) > 200:
                rec.usage_history = rec.usage_history[-150:]
            rec.contexts.append(context_text[:120])
            if len(rec.contexts) > 40:
                rec.contexts = rec.contexts[-30:]

            if role_hint:
                self._learn_role(key, role_hint)

            linked = False
            if concept_id is not None:
                linked = self._link(key, concept_id, context_text,
                                    context_vector, source)
            elif rec.concept_links:
                linked = self._strengthen_best_link(key, context_vector, context_text)

            self._learn_context_relations(key, context_text, language)
            pred = self._update_prediction(key, context_text, language)
            self._learn_patterns(language, context_text)
            self._learn_sequences(language, context_text)
            self._record_context_state(key, context_text, rec.activation)
            self._record_experience(context_text, language, pred,
                                    source=source)

            self._enforce_budget()
            self._publish("language.symbol_learned", {
                "symbol": rec.symbol, "language": language,
                "frequency": rec.frequency, "confidence": round(rec.confidence, 3),
                "activation": round(rec.activation, 3),
                "utility": round(rec.utility, 3),
                "linked": linked, "new": new_symbol,
            })
            return {"symbol": rec.symbol, "new": new_symbol, "linked": linked,
                    "frequency": rec.frequency}
        except Exception as exc:
            log_silent_error("symbol_memory", "internal", exc=exc)
            return {"symbol": symbol, "new": False, "linked": False, "error": True}

    def _link(self, key: str, concept_id: str, context_text: str,
              context_vector: Optional[np.ndarray], source: str) -> bool:
        rec = self.symbols.get(key)
        if rec is None:
            return False
        existing = next((l for l in rec.concept_links if l.concept_id == concept_id), None)
        if existing is not None:
            prior = existing.weight
            existing.weight = min(1.0, existing.weight + self.learning_rate)
            existing.confidence = min(1.0, existing.confidence + 0.05)
            existing.contexts.append(context_text[:80])
            existing.updated_at = time.time()
            self._record(key, context_text, source, "link_strengthened",
                         prior=f"w={prior:.3f}", new=f"w={existing.weight:.3f}",
                         confidence=existing.confidence)
        else:
            rec.concept_links.append(SymbolConceptLink(
                concept_id=concept_id, weight=0.3, confidence=0.3,
                contexts=[context_text[:80]],
            ))
            self.concept_symbols.setdefault(concept_id, [])
            if key not in self.concept_symbols[concept_id]:
                self.concept_symbols[concept_id].append(key)
            self._record(key, context_text, source, "symbol_concept_linked",
                         new=f"concept={concept_id}", confidence=0.3)
            self._publish("language.symbol_linked", {
                "symbol": rec.symbol, "language": rec.language,
                "concept_id": concept_id, "weight": 0.3,
            })
        return True

    def _strengthen_best_link(self, key: str, context_vector: Optional[np.ndarray],
                              context_text: str) -> bool:
        rec = self.symbols.get(key)
        if rec is None or not rec.concept_links:
            return False
        best = max(rec.concept_links, key=lambda l: l.weight * l.confidence)
        best.weight = min(1.0, best.weight + 0.5 * self.learning_rate)
        best.updated_at = time.time()
        best.contexts.append(context_text[:80])
        return True

    def _learn_role(self, key: str, role_hint: str) -> None:
        rec = self.symbols.get(key)
        if rec is None:
            return
        rec.grammatical_roles[role_hint] = min(
            1.0, rec.grammatical_roles.get(role_hint, 0.0) + 0.1)

    def _learn_context_relations(self, key: str, context_text: str,
                                 language: str) -> None:
        rec = self.symbols.get(key)
        if rec is None:
            return
        others = [w.lower().strip(".,!?;:\"'()[]{}")
                  for w in context_text.split() if w.strip()]
        for w in others:
            if self._is_stop(w) or w.lower() == rec.symbol:
                continue
            okey = self._key(language, w)
            if okey == key:
                continue
            rec.relations[okey] = min(1.0, rec.relations.get(okey, 0.0) + 0.08)

    def _update_prediction(self, key: str, context_text: str,
                           language: str) -> Optional[Dict[str, Any]]:
        """Delta-rule update of the recurrent transition structure.

        Uses the actual observed symbol as supervision: if the prediction was
        correct the transition strengthens, otherwise it weakens. This is the
        self-supervised learning signal (prediction error) of the substrate.
        Also updates doubt and adaptive plasticity (error alto + doubt alto
        => maggiore plasticità).
        """
        content = [w.lower().strip(".,!?;:\"'()[]{}")
                   for w in context_text.split() if w.strip()]
        prev = None
        last_err = 0.0
        for w in content:
            if self._is_stop(w):
                continue
            ckey = self._key(language, w)
            if prev is not None:
                pair = (prev, ckey)
                current = self.transitions.get(pair, 0.0)
                if current <= 0.0:
                    self.transitions[pair] = 0.05
                    last_err = 1.0
                    self.predictions_made += 1
                else:
                    pred = self.predict_next(prev.split(":", 1)[1], language)
                    expected = f"{language}:{w}"
                    correct = bool(pred and pred["next"] == expected)
                    self.predictions_made += 1
                    if correct:
                        self.predictions_correct += 1
                        self.transitions[pair] = min(
                            1.0, current + self.learning_rate)
                    else:
                        self.transitions[pair] = max(
                            0.0, current - self.learning_rate * 0.5)
                    err = 0.0 if correct else 1.0
                    last_err = max(last_err, err)
                    self.prediction_error = self.prediction_error * 0.9 + err * 0.1
            prev = ckey
        self.doubt = min(1.0, self.doubt * 0.9 + last_err * 0.1)
        if last_err > 0:
            for rec in self.symbols.values():
                rec.utility = max(0.0, rec.utility - 0.005)
        return {"error": round(self.prediction_error, 4),
                "doubt": round(self.doubt, 4)}

    @property
    def plasticity(self) -> float:
        """Adaptive plasticity: higher when error/doubt are high."""
        return min(2.0, 1.0 + self.prediction_error + self.doubt)

    def self_reinforce(self, symbol: str, language: str,
                       concept_id: Optional[str] = None) -> Dict[str, Any]:
        """Apply a real self-supervised learning signal (used by self-training).

        Strengthens the best learned association of ``symbol`` and marks the
        update with provenance, so self-training produces genuine neural change
        (I-LANG-10), not merely generated questions.
        """
        try:
            key = self._key(language, symbol.lower())
            rec = self.symbols.get(key)
            if rec is None:
                return {"found": False}
            pred = self.predict_next(symbol, language)
            signal = 0.0
            if pred:
                pair = (key, pred["next"])
                self.transitions[pair] = min(
                    1.0, self.transitions.get(pair, 0.0)
                    + self.learning_rate * self.plasticity)
                signal = self.learning_rate * self.plasticity
                self.predictions_correct += 1
                self.predictions_made += 1
                self._record(key, f"self_train:{pred['next']}", "self_training",
                             "self_reinforced", new=f"signal={signal:.3f}",
                             confidence=min(1.0, pred["confidence"] + signal))
            if concept_id is not None:
                self._link(key, concept_id, f"self_train:{symbol}", None,
                           "self_training")
            rec.utility = min(1.0, rec.utility + 0.02)
            self.self_updates += 1
            self._record_experience(f"self_train:{symbol}", language, pred,
                                    source="self_training",
                                    signal=signal)
            self._publish("language.feedback", {
                "symbol": rec.symbol, "language": language,
                "source": "self_training", "positive": True,
                "weight": round(signal, 3),
            })
            return {"found": True, "signal": round(signal, 4),
                    "plasticity": round(self.plasticity, 3),
                    "prediction": pred}
        except Exception as exc:
            log_silent_error("symbol_memory", "internal", exc=exc)
            return {"found": False, "error": True}

    def predict_next(self, symbol: str, language: str) -> Optional[Dict[str, Any]]:
        """Next-symbol prediction from the learned transition structure."""
        key = self._key(language, symbol.lower())
        candidates = [(nxt, w) for (prv, nxt), w in self.transitions.items()
                      if prv == key and nxt.startswith(f"{language}:")]
        if not candidates:
            return None
        nxt, w = max(candidates, key=lambda x: x[1])
        return {"next": nxt, "weight": round(w, 4), "confidence": round(min(1.0, w), 3)}

    # ── grammar / sequence / experience learning ───────────────────────
    def _learn_patterns(self, language: str, context_text: str) -> None:
        """Learn positional/contextual patterns with confidence (I-LANG grammar).

        Bootstrap rules are allowed, but the learned confidence (derived from
        observed co-occurrence) makes grammar a progressively learned skill,
        not a static rule set.
        """
        content = [w.lower().strip(".,!?;:\"'()[]{}")
                   for w in context_text.split() if w.strip()]
        for idx, w in enumerate(content):
            if idx + 1 >= len(content):
                break
            nxt = content[idx + 1]
            key = f"{language}:{w}->{nxt}"
            pat = self.patterns.get(key)
            if pat is None:
                self.patterns[key] = LinguisticPattern(
                    pattern_type="adjacency",
                    content=f"{w} {nxt}",
                    language=language,
                    confidence=0.05,
                    position_hint=idx,
                    provenance=["experience"],
                )
            else:
                pat.frequency += 1
                pat.confidence = min(1.0, pat.confidence + 0.02)
                pat.last_seen = time.time()
        if len(self.patterns) > self._max_patterns:
            for k in list(self.patterns):
                if self.patterns[k].frequency <= 1:
                    self.patterns.pop(k, None)
                    if len(self.patterns) <= self._max_patterns:
                        break

    def _learn_sequences(self, language: str, context_text: str) -> None:
        """Learn ordered symbol sequences (windowed) with confidence."""
        content = [w.lower().strip(".,!?;:\"'()[]{}")
                   for w in context_text.split() if w.strip()]
        for i in range(len(content) - 2):
            seq = tuple(content[i:i + 3])
            key = f"{language}:{' '.join(seq)}"
            rec = self.sequences.get(key)
            if rec is None:
                self.sequences[key] = LanguageSequence(
                    symbols=list(seq), language=language,
                    confidence=0.05, frequency=1,
                )
            else:
                rec.frequency += 1
                rec.confidence = min(1.0, rec.confidence + 0.03)
                rec.last_seen = time.time()
        if len(self.sequences) > self._max_sequences:
            for k in list(self.sequences):
                if self.sequences[k].frequency <= 1:
                    self.sequences.pop(k, None)
                    if len(self.sequences) <= self._max_sequences:
                        break

    def _record_context_state(self, key: str, context_text: str,
                              activation: float) -> None:
        self.context_states.append(ContextState(
            symbol=key.split(":", 1)[-1],
            language=key.split(":", 1)[0],
            context_text=context_text[:120],
            activation=activation,
        ))
        if len(self.context_states) > self._max_context_states:
            self.context_states = self.context_states[-self._max_context_states:]

    def _record_experience(self, context_text: str, language: str,
                           pred: Optional[Dict[str, Any]],
                           source: str = "experience",
                           signal: Optional[float] = None) -> None:
        err = self.prediction_error
        doubt = self.doubt
        if signal is None:
            signal = self.learning_rate * (1.0 - err)
        self.experiences.append(LanguageExperience(
            input_text=context_text[:120],
            language=language,
            prediction=(pred or {}).get("next", ""),
            error=round(err, 4),
            doubt=round(doubt, 4),
            learning_signal=round(signal, 4),
            source=source,
            symbols=[k.split(":", 1)[-1] for k in self.symbols][-10:],
            provenance=["experience_recorded"],
        ))
        if len(self.experiences) > self._max_experiences:
            self.experiences = self.experiences[-self._max_experiences:]

    # ── disambiguation / comprehension ─────────────────────────────────
    def disambiguate(self, symbol: str, language: str,
                     context_vector: Optional[np.ndarray] = None,
                     context_text: str = "") -> Dict[str, Any]:
        """Select the active concept for a symbol occurrence (I-LANG-7)."""
        key = self._key(language, symbol.lower())
        rec = self.symbols.get(key)
        if rec is None or not rec.concept_links:
            return {"symbol": symbol, "active": None, "alternatives": []}
        scored = []
        cv = np.asarray(context_vector) if context_vector is not None else None
        for link in rec.concept_links:
            sim = 1.0
            if cv is not None and rec.semantic_vector:
                sv = np.asarray(rec.semantic_vector)
                if sv.shape[0] == cv.shape[0]:
                    denom = (np.linalg.norm(cv) * np.linalg.norm(sv)) + 1e-8
                    sim = float(np.dot(cv, sv) / denom)
                else:
                    sim = 0.5  # dimensional mismatch: rely on weights only
            ctx_bonus = 0.05 if any(
                c[:20] == context_text[:20] for c in link.contexts) else 0.0
            score = link.weight * link.confidence * max(0.0, sim) + ctx_bonus
            scored.append((score, link))
        scored.sort(reverse=True, key=lambda x: x[0])
        return {
            "symbol": symbol,
            "active": scored[0][1].concept_id if scored else None,
            "score": round(scored[0][0], 4) if scored else 0.0,
            "alternatives": [{"concept_id": l.concept_id,
                              "weight": round(l.weight, 3),
                              "confidence": round(l.confidence, 3)}
                             for _, l in scored[1:4]],
        }

    def familiarity(self, sentence: str, language: str) -> float:
        """Mean learned transition weight across adjacent content symbols.

        Used to separate *linguistic plausibility* from *grounded truth*:
        a grammatically valid but never-observed association (e.g. "cane
        vola") yields a low familiarity / high doubt score.
        """
        content = [w.lower().strip(".,!?;:\"'()[]{}")
                   for w in sentence.split()
                   if w.strip() and not self._is_stop(w)]
        if len(content) < 2:
            return 0.0
        weights = []
        for a, b in zip(content[:-1], content[1:]):
            weights.append(self.transitions.get(
                (self._key(language, a), self._key(language, b)), 0.0))
        return float(np.mean(weights)) if weights else 0.0

    # ── feedback / correction ──────────────────────────────────────────
    def apply_feedback(self, symbol: str, language: str, concept_id: str,
                       positive: bool, source: str = "user_feedback") -> Dict[str, Any]:
        """User feedback modifies link weight and confidence (I-LANG-8)."""
        key = self._key(language, symbol.lower())
        rec = self.symbols.get(key)
        if rec is None:
            return {"symbol": symbol, "found": False}
        link = next((l for l in rec.concept_links if l.concept_id == concept_id), None)
        if link is None:
            link = SymbolConceptLink(concept_id=concept_id, weight=0.2, confidence=0.2)
            rec.concept_links.append(link)
            self.concept_symbols.setdefault(concept_id, []).append(key)
        prior_w, prior_c = link.weight, link.confidence
        if positive:
            link.weight = min(1.0, link.weight + 0.15)
            link.confidence = min(1.0, link.confidence + 0.15)
            rec.utility = min(1.0, rec.utility + 0.1)
        else:
            link.weight = max(0.0, link.weight - 0.2)
            link.confidence = max(0.0, link.confidence - 0.15)
            rec.utility = max(0.0, rec.utility - 0.1)
            rec.activation = max(0.0, rec.activation - 0.05)
        link.updated_at = time.time()
        self._record(key, concept_id, source,
                     "feedback_positive" if positive else "feedback_negative",
                     prior=f"w={prior_w:.3f}", new=f"w={link.weight:.3f}",
                     confidence=link.confidence)
        self._publish("language.feedback", {
            "symbol": rec.symbol, "language": language,
            "concept_id": concept_id, "positive": positive,
            "weight": round(link.weight, 3),
        })
        return {"symbol": symbol, "found": True,
                "weight_before": round(prior_w, 3),
                "weight_after": round(link.weight, 3),
                "confidence_before": round(prior_c, 3),
                "confidence_after": round(link.confidence, 3)}

    # ── multilingualism ────────────────────────────────────────────────
    def equate(self, language_a: str, symbol_a: str,
               language_b: str, symbol_b: str, concept_id: str,
               confidence: float = 0.6) -> None:
        """Link two symbols (different languages) to the same concept."""
        for lang, sym in ((language_a, symbol_a), (language_b, symbol_b)):
            key = self._key(lang, sym.lower())
            rec = self.symbols.get(key)
            if rec is None:
                self.observe(sym, lang, sym, concept_id=concept_id)
                continue
            link = next((l for l in rec.concept_links if l.concept_id == concept_id), None)
            if link is None:
                rec.concept_links.append(SymbolConceptLink(
                    concept_id=concept_id, weight=0.5,
                    confidence=max(confidence, 0.5)))
                self.concept_symbols.setdefault(concept_id, []).append(key)
            self._record(key, f"{language_a}:{symbol_a}={language_b}:{symbol_b}",
                         "multilingual_equivalence", "concept_shared",
                         confidence=confidence)

    # ── evolution / pruning ────────────────────────────────────────────
    def decay(self) -> int:
        """Slowly weaken unused links so the network never grows unboundedly."""
        weakened = 0
        for rec in self.symbols.values():
            for link in list(rec.concept_links):
                if link.weight > 0.1:
                    link.weight -= 0.005
                    weakened += 1
        return weakened

    def prune(self, *, min_confidence: float = 0.15,
              min_frequency: int = 2, min_age: float = 300.0,
              min_utility: float = 0.1) -> int:
        """Prune weak, old and useless symbols without touching fundamental ones.

        A symbol is removable only when every linked concept is unprotected,
        confidence is low, utility is low, frequency is low and it has been
        unused for ``min_age`` seconds (I-LANG-9 / plasticità).
        """
        now = time.time()
        removed = []
        for key, rec in self.symbols.items():
            protected = any(cid in self._protected_concepts
                            for l in rec.concept_links
                            for cid in [l.concept_id])
            if protected:
                continue
            age = now - rec.last_seen
            if (rec.confidence < min_confidence and
                    rec.utility < min_utility and
                    rec.frequency < min_frequency and
                    age > min_age):
                removed.append(key)
        for key in removed:
            rec = self.symbols.pop(key, None)
            if rec is None:
                continue
            for l in rec.concept_links:
                idx = self.concept_symbols.get(l.concept_id, [])
                if key in idx:
                    idx.remove(key)
                    if not idx:
                        self.concept_symbols.pop(l.concept_id, None)
        self.pruned_symbols += len(removed)
        self.last_prune = now
        if removed:
            self._publish("language.pruned", {"removed": removed, "count": len(removed)})
        return len(removed)

    def _enforce_budget(self) -> None:
        if len(self.symbols) <= self.max_symbols:
            return
        candidates = sorted(
            ((k, r) for k, r in self.symbols.items()
             if not any(l.concept_id in self._protected_concepts
                        for l in r.concept_links)),
            key=lambda x: (x[1].confidence, x[1].frequency),
        )
        excess = len(self.symbols) - self.max_symbols
        for key, _ in candidates[:excess]:
            self.symbols.pop(key, None)

    # ── observability ──────────────────────────────────────────────────
    def _publish(self, event_type: str, data: Dict[str, Any]) -> None:
        if self.event_bus is None or not hasattr(self.event_bus, "publish"):
            return
        try:
            self.event_bus.publish(event_type, data, source="symbol_memory")
        except Exception as exc:
            log_silent_error("symbol_memory", "internal", exc=exc)

    # ── metrics ────────────────────────────────────────────────────────
    def metrics(self) -> Dict[str, float]:
        symbols = list(self.symbols.values())
        linked = sum(1 for s in symbols if s.concept_links)
        mean_link_conf = 0.0
        n_links = 0
        for s in symbols:
            for l in s.concept_links:
                mean_link_conf += l.confidence
                n_links += 1
        if n_links:
            mean_link_conf /= n_links
        roles = sum(1 for s in symbols if s.grammatical_roles)
        acc = (self.predictions_correct / self.predictions_made
               if self.predictions_made else 0.0)
        mean_utility = float(np.mean([s.utility for s in symbols])) if symbols else 0.0
        mean_activation = float(np.mean([s.activation for s in symbols])) if symbols else 0.0
        return {
            "lexical_growth": float(len(symbols)),
            "semantic_grounding": float(linked / len(symbols)) if symbols else 0.0,
            "symbol_concept_confidence": round(mean_link_conf, 4),
            "language_prediction_error": round(self.prediction_error, 4),
            "grammar_consistency": round(roles / len(symbols), 4) if symbols else 0.0,
            "prediction_accuracy": round(acc, 4),
            "transitions": float(len(self.transitions)),
            "mean_utility": round(mean_utility, 4),
            "mean_activation": round(mean_activation, 4),
            "doubt": round(self.doubt, 4),
            "plasticity": round(self.plasticity, 3),
            "patterns": float(len(self.patterns)),
            "sequences": float(len(self.sequences)),
            "experiences": float(len(self.experiences)),
            "self_updates": float(self.self_updates),
        }

    # ── persistence ────────────────────────────────────────────────────
    def to_dict(self) -> Dict[str, Any]:
        return {
            "symbols": {k: r.to_dict() for k, r in self.symbols.items()},
            "concept_symbols": {k: v for k, v in self.concept_symbols.items()},
            "transitions": {
                f"{a}|{b}": round(w, 4) for (a, b), w in self.transitions.items()
            },
            "protected_concepts": sorted(self._protected_concepts),
            "predictions_made": self.predictions_made,
            "predictions_correct": self.predictions_correct,
            "prediction_error": round(self.prediction_error, 4),
            "doubt": round(self.doubt, 4),
            "pruned_symbols": self.pruned_symbols,
            "self_updates": self.self_updates,
            "experiences": [e.to_dict() for e in self.experiences[-100:]],
            "patterns": {k: p.to_dict() for k, p in self.patterns.items()},
            "sequences": {k: s.to_dict() for k, s in self.sequences.items()},
            "context_states": [c.to_dict() for c in self.context_states[-50:]],
        }

    def restore(self, data: Dict[str, Any]) -> None:
        """Deterministic restore of the whole substrate (I-LANG-15)."""
        if not data:
            return
        self.symbols.clear()
        self.concept_symbols.clear()
        self.transitions.clear()
        self.experiences = []
        self.patterns = {}
        self.sequences = {}
        self.context_states = []
        self._protected_concepts = set(data.get("protected_concepts", []))
        for key, rd in (data.get("symbols") or {}).items():
            rec = SymbolRecord(
                symbol=rd.get("symbol", key.split(":", 1)[-1]),
                language=rd.get("language", "it"),
                frequency=rd.get("frequency", 0),
                contexts=rd.get("contexts", []),
                confidence=rd.get("confidence", 0.3),
                activation=rd.get("activation", 0.0),
                utility=rd.get("utility", 0.0),
                first_seen=rd.get("first_seen", 0.0),
                last_seen=rd.get("last_seen", 0.0),
                semantic_vector=rd.get("semantic_vector", []),
                relations={k: float(v) for k, v in (rd.get("relations") or {}).items()},
                grammatical_roles={k: float(v)
                                   for k, v in (rd.get("grammatical_roles") or {}).items()},
                usage_history=rd.get("usage_history", []),
            )
            for cd in rd.get("concept_links", []):
                rec.concept_links.append(SymbolConceptLink(
                    concept_id=cd.get("concept_id", ""),
                    weight=cd.get("weight", 0.3),
                    confidence=cd.get("confidence", 0.3),
                    contexts=cd.get("contexts", []),
                    created_at=cd.get("updated_at", 0.0),
                    updated_at=cd.get("updated_at", 0.0),
                ))
            for pd in rd.get("evolution_history", []):
                rec.evolution_history.append(SymbolProvenance(
                    experience=pd.get("experience", ""),
                    source=pd.get("source", ""),
                    reason=pd.get("reason", ""),
                    prior_state=pd.get("prior_state", ""),
                    new_state=pd.get("new_state", ""),
                    timestamp=pd.get("timestamp", 0.0),
                    confidence=pd.get("confidence", 0.5),
                ))
            self.symbols[key] = rec
        self.concept_symbols = {
            k: list(v) for k, v in (data.get("concept_symbols") or {}).items()
        }
        for key, w in (data.get("transitions") or {}).items():
            a, _, b = key.partition("|")
            self.transitions[(a, b)] = float(w)
        self.predictions_made = data.get("predictions_made", 0)
        self.predictions_correct = data.get("predictions_correct", 0)
        self.prediction_error = data.get("prediction_error", 0.0)
        self.doubt = data.get("doubt", 0.0)
        self.pruned_symbols = data.get("pruned_symbols", 0)
        self.self_updates = data.get("self_updates", 0)
        for ed in data.get("experiences", [])[-self._max_experiences:]:
            self.experiences.append(LanguageExperience(
                input_text=ed.get("input_text", ""),
                language=ed.get("language", "it"),
                prediction=ed.get("prediction", ""),
                error=ed.get("error", 0.0),
                doubt=ed.get("doubt", 0.0),
                learning_signal=ed.get("learning_signal", 0.0),
                source=ed.get("source", "experience"),
                symbols=ed.get("symbols", []),
                timestamp=ed.get("timestamp", 0.0),
                provenance=ed.get("provenance", []),
            ))
        for key, pd_ in (data.get("patterns") or {}).items():
            self.patterns[key] = LinguisticPattern(
                pattern_type=pd_.get("pattern_type", "adjacency"),
                content=pd_.get("content", ""),
                language=pd_.get("language", "it"),
                confidence=pd_.get("confidence", 0.0),
                frequency=pd_.get("frequency", 1),
                position_hint=pd_.get("position_hint", -1),
                provenance=pd_.get("provenance", []),
                last_seen=pd_.get("last_seen", 0.0),
            )
        for key, sd in (data.get("sequences") or {}).items():
            self.sequences[key] = LanguageSequence(
                symbols=sd.get("symbols", []),
                language=sd.get("language", "it"),
                confidence=sd.get("confidence", 0.0),
                frequency=sd.get("frequency", 1),
                last_seen=sd.get("last_seen", 0.0),
            )
        for cd in data.get("context_states", [])[-self._max_context_states:]:
            self.context_states.append(ContextState(
                symbol=cd.get("symbol", ""),
                language=cd.get("language", "it"),
                context_text=cd.get("context_text", ""),
                activation=cd.get("activation", 0.0),
                timestamp=cd.get("timestamp", 0.0),
            ))

    # ── inspection ─────────────────────────────────────────────────────
    def get_symbol(self, symbol: str, language: str) -> Optional[Dict[str, Any]]:
        rec = self.symbols.get(self._key(language, symbol.lower()))
        return rec.to_dict() if rec else None

    def list_symbols(self, language: str = "it", limit: int = 100) -> List[Dict[str, Any]]:
        recs = [r for k, r in self.symbols.items() if k.startswith(f"{language}:")]
        recs.sort(key=lambda r: (-r.frequency, -r.confidence))
        return [r.to_dict() for r in recs[:limit]]

    def get_state(self) -> Dict[str, Any]:
        m = self.metrics()
        return {
            "symbols_count": len(self.symbols),
            "concepts_count": len(self.concept_symbols),
            "transitions": len(self.transitions),
            "patterns": len(self.patterns),
            "sequences": len(self.sequences),
            "experiences": len(self.experiences),
            "predictions_made": self.predictions_made,
            "predictions_correct": self.predictions_correct,
            "pruned_symbols": self.pruned_symbols,
            "self_updates": self.self_updates,
            "doubt": round(self.doubt, 4),
            "plasticity": round(self.plasticity, 3),
            "metrics": m,
        }
