from __future__ import annotations

import json
import os
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Callable

import numpy as np

from models.language_models import (
    LanguageToken,
    LanguageAcquisitionState,
    GrammarProduction,
    GrammarRule,
    MultilingualMapping,
)


DICTIONARY_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "language", "dictionaries")
GRAMMAR_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "language", "grammar")
SEMANTICS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "language", "semantics")
MORPHOLOGY_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "language", "morphology")


@dataclass
class SemanticRelation:
    target_concept: str
    relation_type: str
    weight: float
    created_at: float = field(default_factory=lambda: __import__("time").time())


class LanguageAcquisitionEngine:
    def __init__(self, embed_fn: Callable = lambda x: np.zeros(64)):
        self.state = LanguageAcquisitionState()
        self.embed_fn = embed_fn
        self.tokens: Dict[str, Dict[str, LanguageToken]] = {}
        self.semantic_relations: Dict[str, List[MultilingualMapping]] = {}
        self._productions: List[GrammarProduction] = []
        self._rules: Dict[str, GrammarRule] = {}
        self._multilingual_mappings: List[MultilingualMapping] = []
        self._concept_links: Dict[str, List[str]] = {}
        self._usage_stats: Dict[str, Dict[str, int]] = {}
        self._new_terms_queue: List[str] = []

        self._load_dictionaries()
        self._load_grammar()
        self._load_semantics()
        self._load_morphology()

    def _load_json(self, path: str) -> Optional[Dict]:
        if not os.path.exists(path):
            return None
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _load_dictionaries(self):
        for lang in ["italian", "english"]:
            path = os.path.join(DICTIONARY_DIR, f"{lang}_dictionary.json")
            data = self._load_json(path)
            if data and "words" in data:
                for word, info in data["words"].items():
                    lang_code = "it" if "italian" in path else "en"
                    self._add_dictionary_word(word, info, lang_code)
        multilingual_path = os.path.join(DICTIONARY_DIR, "multilingual_dictionary.json")
        data = self._load_json(multilingual_path)
        if data and "mappings" in data:
            for m in data["mappings"]:
                mapping = MultilingualMapping(
                    concept_id=m["concept"],
                    language_a="it",
                    word_a=m["it"],
                    language_b="en",
                    word_b=m["en"],
                    confidence=m["confidence"],
                )
                self._multilingual_mappings.append(mapping)
                self.state.multilingual_mappings = len(self._multilingual_mappings)

    def bulk_import_words(self, words: List[Dict[str, Any]], language: str = "it") -> Dict[str, Any]:
        added = 0
        skipped = 0
        errors = []
        for entry in words:
            try:
                word = entry.get("symbol", entry.get("word", "")).strip().lower()
                if not word:
                    continue
                existing = self.get_token(word, language)
                if existing:
                    skipped += 1
                    continue
                pos = entry.get("pos", "unknown")
                categories = entry.get("categories", entry.get("category", []))
                if isinstance(categories, str):
                    categories = [categories]
                token = LanguageToken(
                    symbol=word,
                    pos=pos,
                    lemma=entry.get("lemma", word),
                    definition=entry.get("definition", entry.get("meaning", "")),
                    language=language,
                    categories=categories,
                    grammar_properties=entry.get("grammar_properties", entry.get("morphology", {})),
                    confidence=float(entry.get("confidence", 0.8)),
                    frequency=int(entry.get("frequency", 1)),
                    token_type="word",
                )
                if language not in self.tokens:
                    self.tokens[language] = {}
                self.tokens[language][word] = token
                self.state.learned_terms += 1
                self.state.total_words_learned += 1
                self.state.dictionary_size = sum(len(v) for v in self.tokens.values())
                if language not in self.state.active_languages:
                    self.state.active_languages.append(language)
                added += 1
            except Exception as e:
                errors.append({"word": entry.get("symbol", entry.get("word", "?")), "error": str(e)})
        return {"added": added, "skipped": skipped, "errors": errors, "total": len(words)}

    def _add_dictionary_word(self, word: str, info: Dict, lang: str):
        if lang not in self.tokens:
            self.tokens[lang] = {}
        pos = info.get("pos", "unknown")
        categories = info.get("categories", info.get("category", []))
        if isinstance(categories, str):
            categories = [categories]
        morph = info.get("morphology", {})
        definition = info.get("definition", "")
        token = LanguageToken(
            symbol=word,
            pos=pos,
            lemma=info.get("lemma", word),
            definition=definition,
            language=lang,
            categories=categories,
            grammar_properties=morph,
            confidence=0.8,
            frequency=1,
            token_type="word",
        )
        self.tokens[lang][word] = token
        self.state.dictionary_size = sum(len(v) for v in self.tokens.values())
        self.state.language_confidence[lang] = max(
            self.state.language_confidence.get(lang, 0), 0.8
        )
        if lang not in self.state.active_languages:
            self.state.active_languages.append(lang)

    def _load_grammar(self):
        for lang_key, lang_file in [("it", "italian_grammar"), ("en", "english_grammar")]:
            path = os.path.join(GRAMMAR_DIR, f"{lang_file}.json")
            data = self._load_json(path)
            if data:
                if "productions" in data:
                    for p in data["productions"]:
                        prod = GrammarProduction(
                            lhs=p["lhs"],
                            rhs=p["rhs"],
                            probability=p.get("probability", 0.5),
                            description=p.get("description", ""),
                            confidence=0.7,
                        )
                        self._productions.append(prod)
                if "rules" in data:
                    for r in data["rules"]:
                        rule = GrammarRule(
                            name=r["name"],
                            description=r.get("description", ""),
                            confidence=r.get("confidence", 0.5),
                            category=r.get("category", "syntax"),
                        )
                        self._rules[rule.name] = rule

        universal_path = os.path.join(GRAMMAR_DIR, "universal_grammar.json")
        data = self._load_json(universal_path)
        if data:
            if "universal_principles" in data:
                for p in data["universal_principles"]:
                    rule = GrammarRule(
                        name=p["name"],
                        description=p["description"],
                        confidence=p.get("confidence", 0.5),
                        category="universal",
                    )
                    self._rules[rule.name] = rule

        self.state.grammar_rules = len(self._productions) + len(self._rules)

    def _load_semantics(self):
        path = os.path.join(SEMANTICS_DIR, "semantic_categories.json")
        data = self._load_json(path)
        if data:
            categories = data.get("categories", {})
            for cat_name, cat_info in categories.items():
                for lang_tokens in self.tokens.values():
                    for token in lang_tokens.values():
                        if cat_name in token.categories:
                            pass
            self._semantic_hierarchy = data.get("hierarchy", {})
            self.state.semantic_links = len(categories)

    def _load_morphology(self):
        path = os.path.join(MORPHOLOGY_DIR, "morphology_rules.json")
        data = self._load_json(path)
        self._morphology_rules = data.get("languages", {}) if data else {}

    def get_token(self, word: str, language: str = "it") -> Optional[LanguageToken]:
        word = word.lower().strip(".,!?;:\"'()[]{}")
        if language in self.tokens and word in self.tokens[language]:
            tok = self.tokens[language][word]
            tok.use()
            return tok
        if language in self.tokens:
            for w, tok in self.tokens[language].items():
                if tok.lemma == word or word == tok.lemma:
                    tok.use()
                    return tok
        for lang, tokens in self.tokens.items():
            if word in tokens:
                tok = tokens[word]
                tok.use()
                return tok
        return None

    def get_meaning_vector(self, word: str, language: str = "it") -> np.ndarray:
        token = self.get_token(word, language)
        if token and token.embedding:
            return np.array(token.embedding)
        fallback = self.embed_fn(word)
        if token:
            token.embedding = fallback.tolist()
        return fallback

    def parse_sentence(self, text: str, language: str = "it") -> Dict[str, Any]:
        words = [w.lower().strip(".,!?;:\"'()[]{}") for w in text.split() if w.strip()]
        parsed_tokens: List[Dict] = []
        identified_concepts: List[str] = []
        unknown_words: List[str] = []

        for word in words:
            token = self.get_token(word, language)
            if token:
                parsed_tokens.append({
                    "symbol": token.symbol,
                    "pos": token.pos,
                    "lemma": token.lemma,
                    "confidence": token.confidence,
                    "definition": token.definition,
                    "categories": token.categories,
                    "grammar_properties": token.grammar_properties,
                })
                if token.concept_links:
                    identified_concepts.extend(token.concept_links)
            else:
                unknown_words.append(word)
                parsed_tokens.append({
                    "symbol": word,
                    "pos": "unknown",
                    "lemma": word,
                    "confidence": 0.1,
                    "definition": "",
                    "categories": [],
                    "grammar_properties": {},
                })

        sentence_type = self._classify_sentence(text, parsed_tokens)
        structure = self._analyze_structure(parsed_tokens, language)

        result = {
            "text": text,
            "language": language,
            "tokens": parsed_tokens,
            "word_count": len(words),
            "known_words": len(words) - len(unknown_words),
            "unknown_words": unknown_words,
            "identified_concepts": list(set(identified_concepts)),
            "sentence_type": sentence_type,
            "structure": structure,
        }

        self.state.total_utterances_processed += 1
        if unknown_words:
            for uw in unknown_words:
                self._queue_new_word(uw, language)

        return result

    def _classify_sentence(self, original_text: str, tokens: List[Dict]) -> str:
        text = " ".join(t["symbol"] for t in tokens)
        text_lower = text.lower()
        original_lower = original_text.lower()
        if "?" in original_lower:
            return "interrogative"
        if "!" in original_lower:
            return "imperative"
        if "please" in original_lower:
            return "imperative"
        if any(w in original_lower for w in ["non ", "not ", "never", "mai "]):
            return "negative"
        return "declarative"

    def _analyze_structure(self, tokens: List[Dict], language: str) -> Dict:
        pos_tags = [t["pos"] for t in tokens]
        structure = {"pattern": "unknown", "subject": None, "verb": None, "object": None}

        verb_indices = [i for i, p in enumerate(pos_tags) if p == "verb"]
        noun_indices = [i for i, p in enumerate(pos_tags) if p in ("noun", "pron")]
        adj_indices = [i for i, p in enumerate(pos_tags) if p == "adj"]

        if verb_indices:
            structure["verb"] = tokens[verb_indices[0]]["symbol"]
        if noun_indices:
            structure["subject"] = tokens[noun_indices[0]]["symbol"]
        if len(noun_indices) > 1:
            structure["object"] = tokens[noun_indices[1]]["symbol"]

        if structure["subject"] and structure["verb"] and structure["object"]:
            structure["pattern"] = "SVO"
        elif structure["subject"] and structure["verb"]:
            structure["pattern"] = "SV"
        elif structure["verb"] and structure["object"]:
            structure["pattern"] = "VO"
        else:
            structure["pattern"] = "single"

        structure["has_adjectives"] = len(adj_indices) > 0
        return structure

    def generate_language(self, concept: str, language: str = "it",
                          intention: str = "statement") -> str:
        token = self.get_token(concept, language)
        if not token:
            for lang_tokens in self.tokens.values():
                for t in lang_tokens.values():
                    if concept in t.concept_links or t.lemma == concept:
                        token = t
                        break
                if token:
                    break

        if not token:
            return {"text": f"I don't have a term for '{concept}' yet.", "concept": concept, "language": language, "intention": intention, "confidence": 0.1}

        if intention == "information_seeking":
            template = f"Tell me about {token.lemma}"
        elif intention == "confirmation":
            template = f"Yes, {token.lemma} is correct based on my understanding."
        elif intention == "definition":
            if token.definition:
                template = f"{token.lemma.capitalize()} is defined as: {token.definition}"
            else:
                template = f"I understand {token.lemma} as a {token.pos} concept."
        elif intention == "relationship":
            template = f"{token.lemma} is connected to related concepts in my semantic network."
        else:
            template = f"Based on my understanding, {token.lemma} represents a {', '.join(token.categories[:2]) or 'general'} concept."

        result = {
            "text": template,
            "concept": concept,
            "language": language,
            "intention": intention,
            "confidence": token.confidence,
            "part_of_speech": token.pos,
            "categories": token.categories,
            "definition": token.definition,
        }

        self.state.total_utterances_processed += 1
        return result

    def learn_new_word(self, word: str, context: str = "",
                       language: str = "it",
                       meaning: str = "",
                       concept_id: Optional[str] = None) -> LanguageToken:
        word = word.lower().strip(".,!?;:\"'()[]{}")
        if not word:
            return self._make_placeholder_token(word, language)

        existing = self.get_token(word, language)
        if existing:
            existing.strengthen(0.1)
            existing.use()
            if context and context not in existing.usage_history:
                existing.usage_history.append(context[:50])
            return existing

        guessed_pos = self._guess_pos(word, language)
        token = LanguageToken(
            symbol=word,
            pos=guessed_pos,
            lemma=word,
            definition=meaning or f"Learned term: {word}",
            language=language,
            categories=[guessed_pos + "_learned"],
            confidence=0.3,
            frequency=1,
            token_type="word",
        )

        if context:
            token.usage_history.append(context[:100])

        if concept_id:
            token.concept_links.append(concept_id)

        if language not in self.tokens:
            self.tokens[language] = {}
        self.tokens[language][word] = token
        self.state.learned_terms += 1
        self.state.total_words_learned += 1
        self.state.dictionary_size = sum(len(v) for v in self.tokens.values())
        self._new_terms_queue.append(word)
        if len(self._new_terms_queue) > 100:
            self._new_terms_queue = self._new_terms_queue[-50:]

        return token

    def _make_placeholder_token(self, word: str, lang: str) -> LanguageToken:
        return LanguageToken(
            symbol=word, pos="unknown", lemma=word,
            definition="", language=lang,
            confidence=0.05, frequency=0,
        )

    def _guess_pos(self, word: str, language: str) -> str:
        if language == "it":
            if word.endswith(("are", "ere", "ire")):
                return "verb"
            if word.endswith(("o", "a", "e")) and len(word) > 2:
                return "noun"
            if word.endswith(("mente")):
                return "adv"
        elif language == "en":
            if word.endswith(("ed", "ing", "s")):
                return "verb"
            if word.endswith(("ly")):
                return "adv"
            if word.endswith(("ness", "tion", "sion", "ment", "ity")):
                return "noun"
            if word.endswith(("ful", "ous", "ive", "able", "ible")):
                return "adj"
        return "noun"

    def _queue_new_word(self, word: str, language: str):
        if word not in self._new_terms_queue:
            self._new_terms_queue.append(word)

    def learn_from_context(self, text: str, context_embedding: np.ndarray,
                           language: str = "it") -> Dict:
        words = [w.lower().strip(".,!?;:\"'()[]{}") for w in text.split() if w.strip()]
        learned: List[str] = []
        linked_concepts: List[str] = []

        for word in words:
            token = self.get_token(word, language)
            if token is None:
                token = self.learn_new_word(word, context=text[:200], language=language)
                learned.append(word)
                token.embedding = context_embedding.tolist()
            else:
                token.use()
                token.strengthen(0.02)

            similarity = float(np.dot(context_embedding, self.get_meaning_vector(word, language))) / 1e-8

        for i in range(len(self._new_terms_queue) - 1, -1, -1):
            word = self._new_terms_queue[i]
            token = self.get_token(word, language)
            if token and token.confidence > 0.6:
                self._new_terms_queue.pop(i)

        self.state.vocabulary_growth_rate = (
            self.state.total_words_learned / max(self.state.total_utterances_processed, 1)
        )

        return {
            "words_learned": learned,
            "concepts_linked": linked_concepts,
            "total_vocabulary": self.state.dictionary_size,
            "language_confidence": self.state.language_confidence.get(language, 0),
        }

    def get_word_meaning(self, word: str, language: str = "it") -> Dict:
        token = self.get_token(word, language)
        if not token:
            return {"meaning": None, "confidence": 0, "found": False}

        related_mappings = [
            m for m in self._multilingual_mappings
            if (m.word_a == word and m.language_a == language) or
               (m.word_b == word and m.language_b == language)
        ]

        return {
            "symbol": token.symbol,
            "pos": token.pos,
            "lemma": token.lemma,
            "definition": token.definition,
            "categories": token.categories,
            "confidence": token.confidence,
            "frequency": token.frequency,
            "translations": [
                {"language": m.language_b if m.language_a == language else m.language_a,
                 "word": m.word_b if m.language_a == language else m.word_a,
                 "confidence": m.confidence}
                for m in related_mappings
            ],
            "concept_links": token.concept_links,
            "grammar_properties": token.grammar_properties,
            "found": True,
        }

    def translate_text(self, text: str, from_lang: str = "it",
                       to_lang: str = "en") -> Dict:
        words = [w.lower().strip(".,!?;:") for w in text.split() if w.strip()]
        translated_words: List[str] = []
        confidence_sum = 0.0

        for word in words:
            token = self.get_token(word, from_lang)
            mapped = False
            for m in self._multilingual_mappings:
                src_word = m.word_a if m.language_a == from_lang else m.word_b
                tgt_word = m.word_b if m.language_a == from_lang else m.word_a
                if src_word == word:
                    translated_words.append(tgt_word)
                    confidence_sum += m.confidence
                    mapped = True
                    break
            if not mapped:
                translated_words.append(word)
                confidence_sum += 0.1

        avg_confidence = confidence_sum / max(len(words), 1)
        translated = " ".join(translated_words)

        return {
            "original": text,
            "translated": translated,
            "from": from_lang,
            "to": to_lang,
            "confidence": round(avg_confidence, 3),
            "word_count": len(words),
        }

    def evolve_meaning(self, word: str, experience: np.ndarray,
                        language: str = "it") -> Dict:
        token = self.get_token(word, language)
        if not token:
            return {"success": False, "reason": f"Word '{word}' not found"}

        old_confidence = token.confidence
        token.strengthen(0.03)
        token.use()

        if token.embedding:
            old_embedding = np.array(token.embedding)
            new_embedding = old_embedding * 0.9 + experience * 0.1
            token.embedding = new_embedding.tolist()
            meaning_shift = float(np.linalg.norm(new_embedding - old_embedding))
        else:
            token.embedding = experience.tolist()
            meaning_shift = 0.5

        self.state.semantic_evolution_count += 1

        return {
            "success": True,
            "word": word,
            "old_confidence": round(old_confidence, 3),
            "new_confidence": round(token.confidence, 3),
            "meaning_shift": round(meaning_shift, 4),
            "frequency": token.frequency,
        }

    def language_to_neural_mapping(self, language: str = "it") -> Dict:
        mappings: List[Dict] = []

        for word, token in self.tokens.get(language, {}).items():
            entry = {
                "word": word,
                "pos": token.pos,
                "lemma": token.lemma,
                "confidence": token.confidence,
                "embedding": token.embedding,
                "concept_links": token.concept_links,
                "categories": token.categories,
                "frequency": token.frequency,
            }
            mappings.append(entry)

        mappings.sort(key=lambda x: -x["confidence"])

        return {
            "language": language,
            "total_entries": len(mappings),
            "mappings": mappings[:100],
            "coverage": round(len(mappings) / max(self.state.dictionary_size, 1), 3),
        }

    def get_vocabulary(self, language: str = "it",
                        min_confidence: float = 0.0,
                        sort_by: str = "confidence") -> List[Dict]:
        vocab = []
        for word, token in self.tokens.get(language, {}).items():
            if token.confidence >= min_confidence:
                vocab.append({
                    "symbol": token.symbol,
                    "pos": token.pos,
                    "lemma": token.lemma,
                    "definition": token.definition,
                    "confidence": token.confidence,
                    "frequency": token.frequency,
                    "categories": token.categories,
                })

        if sort_by == "confidence":
            vocab.sort(key=lambda x: -x["confidence"])
        elif sort_by == "frequency":
            vocab.sort(key=lambda x: -x["frequency"])
        elif sort_by == "alphabetical":
            vocab.sort(key=lambda x: x["symbol"])

        return vocab

    def analyze_language_state(self) -> Dict:
        total_vocab = sum(len(v) for v in self.tokens.values())
        total_frequency = sum(
            t.frequency for tokens in self.tokens.values() for t in tokens.values()
        )
        avg_confidence = sum(
            t.confidence for tokens in self.tokens.values() for t in tokens.values()
        ) / max(total_vocab, 1)

        pos_distribution: Dict[str, int] = {}
        for tokens in self.tokens.values():
            for t in tokens.values():
                pos_distribution[t.pos] = pos_distribution.get(t.pos, 0) + 1

        self.state.composite_language_score = (
            avg_confidence * 0.3 +
            min(1.0, total_vocab / 500) * 0.3 +
            self.state.grammar_accuracy * 0.2 +
            self.state.semantic_coherence * 0.2
        )

        return {
            "vocabulary_size": total_vocab,
            "grammar_rules": self.state.grammar_rules,
            "languages": list(self.tokens.keys()),
            "language_confidence": self.state.language_confidence,
            "avg_confidence": round(avg_confidence, 3),
            "total_usage_frequency": total_frequency,
            "pos_distribution": pos_distribution,
            "learned_terms": self.state.learned_terms,
            "new_terms_pending": len(self._new_terms_queue),
            "utterances_processed": self.state.total_utterances_processed,
            "composite_score": round(self.state.composite_language_score, 3),
            "grammar_accuracy": round(self.state.grammar_accuracy, 3),
            "semantic_coherence": round(self.state.semantic_coherence, 3),
            "vocabulary_growth_rate": round(self.state.vocabulary_growth_rate, 4),
        }

    def get_state(self) -> Dict:
        return self.analyze_language_state()

    def get_language_state(self) -> LanguageAcquisitionState:
        return self.state

    def get_grammar_productions(self) -> List[GrammarProduction]:
        return self._productions

    def get_grammar_rules(self) -> List[GrammarRule]:
        return list(self._rules.values())

    def get_multilingual_mappings(self) -> List[MultilingualMapping]:
        return self._multilingual_mappings

    def get_morphology_rules(self) -> Dict:
        return self._morphology_rules

    def get_semantic_hierarchy(self) -> Dict:
        return getattr(self, "_semantic_hierarchy", {})

    def get_new_terms(self) -> List[str]:
        return list(self._new_terms_queue)

    def to_dict(self) -> Dict:
        tokens_dict: Dict[str, Dict[str, Dict]] = {}
        for lang, tokens_map in self.tokens.items():
            tokens_dict[lang] = {
                word: token.to_dict() for word, token in tokens_map.items()
            }

        return {
            "state": self.state.to_dict(),
            "tokens": tokens_dict,
            "productions": [p.to_dict() for p in self._productions],
            "rules": {k: v.to_dict() for k, v in self._rules.items()},
            "multilingual_mappings": [m.to_dict() for m in self._multilingual_mappings],
            "morphology_rules": self._morphology_rules,
            "new_terms_queue": self._new_terms_queue,
        }