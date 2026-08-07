from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from models.language_models import (
    LanguageConcept,
    SemanticEvolutionTrace,
)


@dataclass
class SemanticLanguageState:
    concepts_count: int = 0
    evolution_traces: int = 0
    semantic_confidence: float = 0.5
    comprehension_score: float = 0.3
    language_growth_rate: float = 0.0
    internal_symbols_used: int = 0
    meanings_evolved: int = 0
    last_update: float = field(default_factory=time.time)

    def to_dict(self) -> Dict:
        return {
            "concepts": self.concepts_count,
            "evolutions": self.evolution_traces,
            "semantic_confidence": round(self.semantic_confidence, 3),
            "comprehension": round(self.comprehension_score, 3),
            "growth_rate": round(self.language_growth_rate, 4),
            "meanings_evolved": self.meanings_evolved,
        }


class SemanticLanguageEngine:
    """
    Sistema linguistico semantico evolutivo.
    
    Principio: Parola != Significato
    Il significato e costruito attraverso: Esperienza -> Concetto -> Significato -> Simbolo
    
    L: C -> S  (dal concetto al simbolo linguistico)
    """

    def __init__(self, embed_fn: Callable = lambda x: np.zeros(64),
                 concept_space=None,
                 internal_repr=None,
                 multilingual_mapper=None,
                 memory=None):
        self.embed_fn = embed_fn
        self.concept_space = concept_space
        self.internal_repr = internal_repr
        self.multilingual = multilingual_mapper
        self.memory = memory

        self.state = SemanticLanguageState()
        self.concepts: Dict[str, LanguageConcept] = {}
        self.evolution_traces: List[SemanticEvolutionTrace] = []
        self._initial_meanings: Dict[str, str] = {}

    def load_initial_dictionary(self, words: Dict[str, Dict[str, Any]],
                                language: str = "it") -> int:
        count = 0
        for word, info in words.items():
            definition = info.get("definition", info.get("meaning", ""))
            self._initial_meanings[f"{language}:{word}"] = definition
            vector = self.embed_fn(word).tolist() if callable(self.embed_fn) else [0.0] * 64

            lc = LanguageConcept(
                symbol=word,
                language=language,
                concept_vector=vector,
                meaning=definition,
                confidence=0.5,
                experience_links=["initial_dictionary"],
            )

            cat = info.get("categories", info.get("category", []))
            if isinstance(cat, str):
                cat = [cat]
            if cat:
                cid = None
                if self.concept_space:
                    cid = self.concept_space.create_concept(
                        label=word, vector=np.array(vector),
                        source="dictionary", language=language, symbol=word,
                    )
                if cid and self.multilingual:
                    self.multilingual.add_mapping(cid, language, word, 0.6)

            self.concepts[f"{language}:{word}"] = lc
            count += 1

        self.state.concepts_count = len(self.concepts)
        return count

    def understand_sentence(self, text: str, context_embedding: np.ndarray,
                            language: str = "it") -> Dict[str, Any]:
        words = [w.lower().strip(".,!?;:\"'()[]{}") for w in text.split() if w.strip()]
        concepts_found: List[LanguageConcept] = []
        unknown_words: List[str] = []
        activated_meanings: List[Dict] = []

        for word in words:
            key = f"{language}:{word}"
            lc = self.concepts.get(key)
            if lc is None:
                for k, v in self.concepts.items():
                    if k.endswith(f":{word}"):
                        lc = v
                        break

            if lc is None:
                unknown_words.append(word)
                lc = self._create_from_unknown(word, language, context_embedding)
                key = f"{language}:{word}"
                self.concepts[key] = lc

            lc.usage_frequency += 1
            lc.confidence = min(1.0, lc.confidence + 0.02)
            lc.last_updated = time.time()
            concepts_found.append(lc)

            ctx_entry = {
                "text": text[:80],
                "time": time.time(),
                "embedding_sample": context_embedding[:4].tolist() if hasattr(context_embedding, 'tolist') else [],
            }
            lc.context_history.append(ctx_entry)
            if len(lc.context_history) > 50:
                lc.context_history = lc.context_history[-30:]

            sim = float(np.dot(context_embedding, np.array(lc.concept_vector))) / 1e-8
            activated = self._find_similar_concepts(context_embedding, language, top_k=3)
            activated_labels = [a["symbol"] for a in activated]

            meaning_update = self._update_meaning_from_context(lc, text, context_embedding)

            activated_meanings.append({
                "symbol": lc.symbol,
                "meaning": lc.meaning[:80] if lc.meaning else "",
                "confidence": round(lc.confidence, 3),
                "similar_concepts": activated_labels,
                "meaning_updated": meaning_update,
            })

        memory_context = ""
        if self.memory:
            mem_items = self.memory.retrieve(context_embedding, top_k=3) if hasattr(self.memory, 'retrieve') else []
            memory_context = [m.content[:80] for m in mem_items if hasattr(m, 'content')][:3] if mem_items else []

        comprehension = min(1.0, len(concepts_found) / max(len(words), 1))
        self.state.comprehension_score = self.state.comprehension_score * 0.9 + comprehension * 0.1
        self.state.semantic_confidence = self.state.semantic_confidence * 0.95 + (comprehension * 0.05)

        result = {
            "text": text,
            "language": language,
            "words_found": len(concepts_found),
            "words_total": len(words),
            "comprehension": round(comprehension, 3),
            "unknown_words": unknown_words,
            "concepts": [{
                "symbol": c.symbol,
                "meaning": c.meaning[:60] if c.meaning else "",
                "confidence": round(c.confidence, 3),
                "usage": c.usage_frequency,
                "abstraction": round(getattr(c, 'abstraction_level', 0), 3),
            } for c in concepts_found],
            "activated_meanings": activated_meanings[:5],
            "memory_context": memory_context,
            "semantic_confidence": round(self.state.semantic_confidence, 3),
        }

        self.state.last_update = time.time()
        return result

    def _create_from_unknown(self, word: str, language: str,
                              context: np.ndarray) -> LanguageConcept:
        vector = context.tolist() if hasattr(context, 'tolist') else [0.0] * 64
        lc = LanguageConcept(
            symbol=word,
            language=language,
            concept_vector=vector,
            meaning=f"Learned from context: {word}",
            confidence=0.2,
            usage_frequency=1,
        )
        cid = None
        if self.concept_space:
            cid = self.concept_space.create_concept(
                label=word, vector=context,
                source="context", language=language, symbol=word,
            )
        if cid and self.multilingual:
            self.multilingual.add_mapping(cid, language, word, 0.3)
        self.state.concepts_count = len(self.concepts)
        return lc

    def _find_similar_concepts(self, vector: np.ndarray, language: str,
                                top_k: int = 5) -> List[Dict]:
        scored = []
        for key, lc in self.concepts.items():
            if not key.startswith(f"{language}:"):
                continue
            cv = np.array(lc.concept_vector)
            sim = float(np.dot(vector, cv) / (np.linalg.norm(vector) * np.linalg.norm(cv) + 1e-8))
            scored.append((sim * lc.confidence, lc))
        scored.sort(reverse=True, key=lambda x: x[0])
        return [{"symbol": lc.symbol, "similarity": round(s, 3), "confidence": round(lc.confidence, 3)}
                for s, lc in scored[:top_k]]

    def _update_meaning_from_context(self, lc: LanguageConcept,
                                       text: str,
                                       context: np.ndarray) -> bool:
        old_meaning = lc.meaning
        if lc.confidence < 0.3:
            lc.meaning = f"{old_meaning} | context: {text[:50]}"
            lc.confidence = min(0.5, lc.confidence + 0.1)
            self._record_evolution(lc.symbol, old_meaning, lc.meaning, "context_learning", 0.3)
            return True
        if lc.usage_frequency > 5 and lc.confidence > 0.6:
            old_vec = np.array(lc.concept_vector)
            new_vec = old_vec * 0.95 + context * 0.05
            lc.concept_vector = new_vec.tolist()
            shift = float(np.linalg.norm(new_vec - old_vec))
            if shift > 0.01:
                self._record_evolution(lc.symbol, old_meaning, f"{lc.meaning} (evolved)",
                                      "semantic_drift", shift)
                self.state.meanings_evolved += 1
                return True
        return False

    def _record_evolution(self, symbol: str, old: str, new: str,
                           source: str, confidence: float) -> None:
        trace = SemanticEvolutionTrace(
            symbol=symbol,
            old_meaning=old,
            new_meaning=new,
            experience_source=source,
            confidence=min(1.0, confidence),
        )
        self.evolution_traces.append(trace)
        if len(self.evolution_traces) > 500:
            self.evolution_traces = self.evolution_traces[-300:]
        self.state.evolution_traces = len(self.evolution_traces)

    def learn_semantic_meaning(self, word: str, context: str,
                                experience_vector: np.ndarray,
                                language: str = "it") -> Dict:
        key = f"{language}:{word.lower()}"
        lc = self.concepts.get(key)
        if lc is None:
            lc = self._create_from_unknown(word.lower(), language, experience_vector)
            self.concepts[key] = lc

        old_meaning = lc.meaning
        old_vec = np.array(lc.concept_vector)

        new_vec = old_vec * 0.85 + experience_vector * 0.15
        lc.concept_vector = new_vec.tolist()
        lc.confidence = min(1.0, lc.confidence + 0.05)
        lc.usage_frequency += 1
        lc.last_updated = time.time()
        lc.context_history.append({"text": context[:80], "time": time.time()})
        if len(lc.context_history) > 50:
            lc.context_history = lc.context_history[-30:]

        meaning_shift = float(np.linalg.norm(new_vec - old_vec))
        if meaning_shift > 0.05:
            if lc.confidence < 0.6:
                lc.meaning = f"{lc.meaning[:60]} (refined by experience)"
            self._record_evolution(word, old_meaning, f"{lc.meaning} (evolved)", context, meaning_shift)
            self.state.meanings_evolved += 1

        if self.concept_space:
            cid = self.concept_space.find_concept(word, language)
            if cid:
                cid.experience_ids.append(str(time.time()))
                cid.last_updated = time.time()

        self.state.semantic_confidence = self.state.semantic_confidence * 0.95 + lc.confidence * 0.05
        self.state.language_growth_rate = self.state.concepts_count / max(self.state.evolution_traces, 1)

        return {
            "word": word,
            "old_meaning": old_meaning[:60] if old_meaning else "",
            "confidence_before": round(lc.confidence - 0.05, 3),
            "confidence_after": round(lc.confidence, 3),
            "meaning_shift": round(meaning_shift, 4),
            "usage_count": lc.usage_frequency,
        }

    def generate_sentence(self, concept_label: str, language: str = "it",
                           intention: str = "statement") -> Dict:
        key = None
        for k, lc in self.concepts.items():
            if lc.symbol.lower() == concept_label.lower() and k.startswith(f"{language}:"):
                key = k
                break
        if key is None:
            for k, lc in self.concepts.items():
                if lc.symbol.lower() == concept_label.lower():
                    key = k
                    break

        if key is None:
            cid = None
            if self.concept_space:
                cn = self.concept_space.find_concept(concept_label, language)
                if cn:
                    cid = cn.id
            if cid and self.multilingual:
                translated = self.multilingual.get_all_for_concept(cid)
            else:
                translated = {}
            return f"I don't have a semantic concept for '{concept_label}' yet. [{', '.join(translated.values())}]"

        lc = self.concepts[key]
        similar = self._find_similar_concepts(np.array(lc.concept_vector), language, top_k=3)
        similar_labels = [s["symbol"] for s in similar if s["symbol"] != lc.symbol]

        if intention == "definition" and lc.meaning:
            template = f"{lc.symbol.capitalize()}: {lc.meaning}"
        elif intention == "relationship" and similar_labels:
            template = f"{lc.symbol.capitalize()} is related to {', '.join(similar_labels[:2])} in my semantic network."
        elif intention == "explanation":
            template = f"Based on {lc.usage_frequency} experiences, {lc.symbol} is understood with {round(lc.confidence * 100)}% confidence."
        else:
            template = f"I understand {lc.symbol} as a concept with {len(similar)} related meanings in my semantic space."

        if self.internal_repr:
            human_readable = self.internal_repr.translate_to_human(template)
            template = human_readable

        return {
            "text": template,
            "concept": lc.symbol,
            "confidence": round(lc.confidence, 3),
            "usage": lc.usage_frequency,
            "meaning": lc.meaning[:60] if lc.meaning else "",
            "similar_concepts": similar_labels[:3],
            "intention": intention,
        }

    def generate_sentence_from_concept(self, concept_label: str, language: str = "it",
                                        max_words: int = 30) -> str:
        cid = None
        if self.concept_space:
            cn = self.concept_space.find_concept(concept_label, language)
            if cn:
                cid = cn.id

        key = None
        for k, lc in self.concepts.items():
            if lc.symbol.lower() == concept_label.lower():
                key = k
                break

        if key is None:
            return f"I do not have a representation for '{concept_label}'."

        lc = self.concepts[key]
        if cid and self.concept_space:
            related = [r for r in self.concept_space.concepts[cid].relations[:3]]
            related_labels = []
            for r in related:
                rc = self.concept_space.concepts.get(r["target"])
                if rc:
                    related_labels.append(rc.label)
            relation_part = f" It relates to {', '.join(related_labels)}." if related_labels else ""
        else:
            relation_part = ""

        sentence = f"{lc.symbol.capitalize()} is a concept I know with {round(lc.confidence * 100)}% confidence.{relation_part}"
        words = sentence.split()
        if len(words) > max_words:
            sentence = " ".join(words[:max_words]) + "."
        return sentence

    def get_evolution_history(self, limit: int = 20) -> List[Dict]:
        return [t.to_dict() for t in self.evolution_traces[-limit:]]

    def language_reflection(self) -> Dict[str, Any]:
        polysemy_count = 0
        ambiguous_concepts = []
        missing_categories = set()
        coherence_issues = []

        for key, lc in self.concepts.items():
            if lc.confidence < 0.3 and lc.usage_frequency > 3:
                ambiguous_concepts.append(lc.symbol)
            if len(lc.context_history) > 10:
                ctx_texts = [c.get("text", "")[:30] for c in lc.context_history[-10:]]
                unique_contexts = len(set(ctx_texts))
                if unique_contexts < 3:
                    coherence_issues.append({
                        "symbol": lc.symbol,
                        "issue": "context_repetition",
                        "unique_contexts": unique_contexts,
                    })

        polysemy_map = {}
        for key, lc in self.concepts.items():
            base_word = lc.symbol.lower()
            if base_word not in polysemy_map:
                polysemy_map[base_word] = []
            polysemy_map[base_word].append(lc.language)
            if len(polysemy_map[base_word]) > 1:
                polysemy_count += 1

        known_concepts = set(self.concepts.keys())
        if self.concept_space:
            for cid, cn in self.concept_space.concepts.items():
                for lang, sym in cn.language_symbols.items():
                    key = f"{lang}:{sym.lower()}"
                    if key not in known_concepts and cn.confidence > 0.5:
                        pass

        reflection = {
            "timestamp": time.time(),
            "total_insights": 0,
            "polysemy_count": polysemy_count,
            "ambiguous_concepts": ambiguous_concepts[:10],
            "ambiguous_count": len(ambiguous_concepts),
            "coherence_issues": coherence_issues[:10],
            "coherence_issue_count": len(coherence_issues),
            "low_confidence_concepts": sum(1 for lc in self.concepts.values() if lc.confidence < 0.3),
            "high_confidence_concepts": sum(1 for lc in self.concepts.values() if lc.confidence > 0.8),
            "avg_confidence": float(np.mean([lc.confidence for lc in self.concepts.values()])) if self.concepts else 0.0,
            "meaning_stability": self._compute_semantic_stability(),
            "meaning_diversity": len(set(lc.meaning[:30] for lc in self.concepts.values() if lc.meaning)),
        }
        reflection["total_insights"] = (
            reflection["polysemy_count"]
            + reflection["ambiguous_count"]
            + reflection["coherence_issue_count"]
        )
        return reflection

    def _compute_semantic_stability(self) -> float:
        if len(self.evolution_traces) < 2:
            return 1.0
        recent = self.evolution_traces[-50:]
        if len(recent) < 2:
            return 1.0
        shifts = [abs(t.confidence) for t in recent if hasattr(t, 'confidence')]
        if not shifts:
            return 1.0
        mean_shift = float(np.mean(shifts))
        return max(0.0, min(1.0, 1.0 - mean_shift))

    def compute_metrics(self) -> Dict[str, float]:
        sc = self.state.semantic_confidence
        lc = 0.0
        if self.concepts:
            lc = float(np.mean([c.confidence for c in self.concepts.values()]))
        cg = self.state.language_growth_rate
        le = len(self.evolution_traces) / max(len(self.concepts), 1)
        sl = 0.0
        if self.concepts and hasattr(self, 'concept_space') and self.concept_space:
            mapped = sum(1 for key, lc in self.concepts.items() if self.concept_space.find_concept(lc.symbol, lc.language))
            sl = mapped / len(self.concepts)
        return {
            "semantic_comprehension": round(sc, 4),
            "language_coherence": round(lc, 4),
            "concept_growth": round(cg, 4),
            "linguistic_evolution": round(le, 4),
            "symbol_link": round(sl, 4),
        }

    def neural_activate(self, word: str, language: str = "it",
                        neural_embed_fn: Optional[Callable] = None) -> Dict[str, Any]:
        emb_fn = neural_embed_fn or self.embed_fn
        vector = emb_fn(word)
        key = f"{language}:{word.lower()}"
        lc = self.concepts.get(key)
        if lc is None:
            lc = self._create_from_unknown(word.lower(), language, vector)

        lc.usage_frequency += 1
        activation_strength = lc.confidence * (1.0 + 0.1 * lc.usage_frequency)
        similar = self._find_similar_concepts(vector, language, top_k=5)
        similar_ids = [s["symbol"] for s in similar if s["similarity"] > 0.3]

        return {
            "word": word,
            "activation": round(min(1.0, activation_strength), 4),
            "concept_vector": lc.concept_vector[:8],
            "similar_concepts": similar_ids[:5],
            "pattern_stability": round(lc.confidence, 4),
            "memory_link": lc.meaning[:60] if lc.meaning else "",
        }

    def reason_about_concept(self, concept_label: str, language: str = "it",
                             reasoner: Any = None) -> Dict[str, Any]:
        key = None
        for k, lc in self.concepts.items():
            if lc.symbol.lower() == concept_label.lower() and k.startswith(f"{language}:"):
                key = k
                break
        if key is None:
            return {"concept": concept_label, "found": False, "error": "Unknown concept"}

        lc = self.concepts[key]
        cid = None
        relations = []
        if self.concept_space:
            cn = self.concept_space.find_concept(concept_label, language)
            if cn:
                cid = cn.id
                relations = cn.relations[:10]
                for r in relations:
                    r
        causal = [r for r in relations if r.get("type") == "causal"]
        associative = [r for r in relations if r.get("type") == "related"]

        result = {
            "concept": concept_label,
            "found": True,
            "confidence": round(lc.confidence, 3),
            "usage": lc.usage_frequency,
            "causal_relations": [{
                "target": r.get("target", ""),
                "weight": round(r.get("weight", 0), 3),
            } for r in causal],
            "associative_relations": [{
                "target": r.get("target", ""),
                "weight": round(r.get("weight", 0), 3),
            } for r in associative],
            "inference_possible": len(causal) > 0,
            "reasoning_depth": min(1.0, lc.confidence * (1 + len(relations) * 0.1)),
        }

        if reasoner_fn := reasoner:
            try:
                premises = [f"{concept_label} is related to {r.get('target', '')}" for r in relations[:3]]
                if premises:
                    reasoning = reasoner_fn(premises, f"properties of {concept_label}")
                    if hasattr(reasoning, 'to_dict'):
                        result["reasoning_output"] = reasoning.to_dict()
                    elif isinstance(reasoning, dict):
                        result["reasoning_output"] = reasoning
            except Exception:
                pass
        return result

    def reflect_on_language(self, reflection_module: Any = None) -> Dict[str, Any]:
        language_insights = self.language_reflection()
        if reflection_module and hasattr(reflection_module, 'reflect'):
            try:
                avg_confidence = float(np.mean([lc.confidence for lc in self.concepts.values()])) if self.concepts else 0.0
                error_history = [1.0 - lc.confidence for lc in self.concepts.values()][:100]
                doubt_history = [max(0, 0.5 - lc.confidence) for lc in self.concepts.values()][:100]
                reflection_module.reflect(
                    error_history=error_history,
                    doubt_history=doubt_history,
                    avg_confidence=avg_confidence,
                    neuron_count=len(self.concepts),
                    connection_count=len(self.evolution_traces),
                    vocab_size=len(self.concepts),
                    progression_composite=avg_confidence,
                    autonomy_level=self.state.semantic_confidence,
                    goals=[{"goal": "improve_semantic_understanding", "priority": 0.8}],
                )
            except Exception:
                pass
        return language_insights

    def get_state(self) -> Dict:
        vocab_labels = [lc.symbol for lc in self.concepts.values()]
        self.state.language_growth_rate = len(self.concepts) / max(self.state.evolution_traces, 1) if self.state.evolution_traces > 0 else 0
        return {
            "state": self.state.to_dict(),
            "vocabulary_sample": vocab_labels[:30],
            "vocabulary_size": len(self.concepts),
            "recent_evolutions": self.get_evolution_history(limit=5),
        }