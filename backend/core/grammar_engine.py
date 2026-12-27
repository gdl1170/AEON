from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from models.language_models import GrammarProduction, GrammarRule, LanguageToken

if TYPE_CHECKING:  # annotation-only names; no runtime import
    from core.language_acquisition_engine import LanguageAcquisitionEngine

log = logging.getLogger("aeon.grammar_engine")


class ParseNode:
    def __init__(
        self,
        symbol: str,
        is_terminal: bool = False,
        children: Optional[List[ParseNode]] = None,
        token: Optional[LanguageToken] = None,
    ):
        self.symbol = symbol
        self.is_terminal = is_terminal
        self.children = children or []
        self.token = token
        self.confidence = 1.0

    def to_dict(self) -> Dict:
        return {
            "symbol": self.symbol,
            "is_terminal": self.is_terminal,
            "token": self.token.to_dict() if self.token else None,
            "confidence": round(self.confidence, 3),
            "children": [c.to_dict() for c in self.children],
        }


class GrammarEngine:
    def __init__(self, acquisition: "LanguageAcquisitionEngine"):
        self.acquisition = acquisition
        self._productions: List[GrammarProduction] = acquisition.get_grammar_productions()
        self._rules: Dict[str, GrammarRule] = {}
        for rule in acquisition.get_grammar_rules():
            self._rules[rule.name] = rule
        self._parse_cache: Dict[str, ParseNode] = {}
        self._max_cache = 200
        self._parse_count = 0
        self._generation_count = 0

    def refresh_rules(self) -> None:
        self._productions = self.acquisition.get_grammar_productions()
        for rule in self.acquisition.get_grammar_rules():
            self._rules[rule.name] = rule

    def parse(self, text: str, language: str = "it") -> Dict[str, Any]:
        self.refresh_rules()
        cache_key = f"{language}:{text.lower().strip()}"
        if cache_key in self._parse_cache:
            return self._parse_cache[cache_key].to_dict()

        words = [w.lower().strip(".,!?;:") for w in text.split() if w.strip()]
        self._parse_count += 1

        root = self._build_parse_tree(words, language)
        tree_dict = root.to_dict() if root else {"symbol": "FAIL", "children": []}
        self._parse_cache[cache_key] = root

        if len(self._parse_cache) > self._max_cache:
            excess = len(self._parse_cache) - self._max_cache
            for _ in range(excess):
                self._parse_cache.pop(next(iter(self._parse_cache)))

        return {
            "text": text,
            "language": language,
            "parse_tree": tree_dict,
            "word_count": len(words),
            "sentence_type": self._classify_sentence(words, language),
        }

    def _build_parse_tree(
        self, words: List[str], language: str
    ) -> Optional[ParseNode]:
        if not words:
            return None
        pos_tags = self._tag_pos(words, language)
        tree = self._apply_productions(words, pos_tags, language)
        return tree or self._build_flat_tree(words, pos_tags, language)

    def _tag_pos(
        self, words: List[str], language: str
    ) -> List[Tuple[str, str]]:
        result = []
        for word in words:
            token = self.acquisition.get_token(word, language)
            if token:
                pos = token.pos
            else:
                pos = self._guess_pos(word, language)
            result.append((word, pos))
        return result

    def _guess_pos(self, word: str, language: str) -> str:
        rules = self.acquisition._morphology_rules.get(language, {})
        if language == "it":
            gender_rules = rules.get("gender_rules", [])
            for rule in reversed(gender_rules):
                if word.endswith(rule["suffix"]):
                    return "noun"
            if any(word.endswith(c) for c in ["are", "ere", "ire"]):
                return "verb"
            if any(word.endswith(c) for c in ["mente"]):
                return "adverb"
            if any(word.endswith(c) for c in ["issimo", "issima"]):
                return "adjective"
        elif language == "en":
            if any(word.endswith(c) for c in ["ing", "ed", "ate", "ify"]):
                return "verb"
            if any(word.endswith(c) for c in ["ly"]):
                return "adverb"
            if any(word.endswith(c) for c in ["ness", "tion", "ment"]):
                return "noun"
            if any(word.endswith(c) for c in ["ous", "ive", "able", "ful"]):
                return "adjective"
        return "noun"

    def _apply_productions(
        self, words: List[str], pos_tags: List[Tuple[str, str]], language: str
    ) -> Optional[ParseNode]:
        productions = self._productions
        if language == "it":
            start_symbol = "F"
            noun_term = "Sostantivo"
            verb_term = "Verbo"
        else:
            start_symbol = "S"
            noun_term = "Noun"
            verb_term = "Verb"

        terminals_map = {
            "noun": noun_term,
            "verb": verb_term,
            "adjective": "Aggettivo" if language == "it" else "Adjective",
            "article": "Articolo" if language == "it" else "Article",
            "preposition": "Preposizione" if language == "it" else "Preposition",
            "adverb": "Avverbio" if language == "it" else "Adverb",
            "pronoun": "Pronome" if language == "it" else "Pronoun",
            "conjunction": "Congiunzione" if language == "it" else "Conjunction",
            "proper_noun": "Nome_Proprio" if language == "it" else "Proper_Noun",
            "auxiliary": "Ausiliare" if language == "it" else "Auxiliary",
        }

        terminals = [terminals_map.get(p, noun_term) for _, p in pos_tags]
        root = ParseNode(symbol=start_symbol)

        for prod in productions:
            if prod.lhs == start_symbol:
                match = self._match_production(prod, terminals)
                if match is not None:
                    used = match
                    child = ParseNode(symbol=prod.lhs)
                    for i, sym in enumerate(prod.rhs):
                        if sym in terminals_map.values():
                            _idx = used[i] if isinstance(used, dict) else (
                                used[i] if isinstance(used, list) else i
                            )
                            if isinstance(used, list) and i < len(used):
                                word, pos = pos_tags[used[i]]
                                token = self.acquisition.get_token(word, language)
                                leaf = ParseNode(symbol=sym, is_terminal=True, token=token)
                                child.children.append(leaf)
                            elif i < len(pos_tags):
                                word, pos = pos_tags[i]
                                token = self.acquisition.get_token(word, language)
                                leaf = ParseNode(symbol=sym, is_terminal=True, token=token)
                                child.children.append(leaf)
                        else:
                            child.children.append(ParseNode(symbol=sym))
                    root.children.append(child)
                    return root
        return None

    def _match_production(
        self, prod: GrammarProduction, terminals: List[str]
    ) -> Optional[List[int]]:
        _non_terminals = [sym for sym in prod.rhs if not sym[0].isupper()]
        term_indices = []
        idx = 0
        for sym in prod.rhs:
            if sym[0].isupper():
                if idx >= len(terminals):
                    return None
                term_indices.append(idx)
                idx += 1
        if idx == len(terminals):
            return term_indices
        return None

    def _build_flat_tree(
        self, words: List[str], pos_tags: List[Tuple[str, str]], language: str
    ) -> ParseNode:
        start = "F" if language == "it" else "S"
        root = ParseNode(symbol=start)
        for i, (word, pos) in enumerate(pos_tags):
            token = self.acquisition.get_token(word, language)
            leaf = ParseNode(symbol=pos.upper(), is_terminal=True, token=token)
            root.children.append(leaf)
        return root

    def _classify_sentence(self, words: List[str], language: str) -> str:
        question_words_it = {"cosa", "chi", "dove", "quando", "come", "perché", "quale"}
        question_words_en = {"what", "who", "where", "when", "why", "how", "which"}
        qw = question_words_it if language == "it" else question_words_en
        if words and words[0] in qw:
            return "interrogative"
        if words and words[0] in {"non", "not", "mai", "never", "nessuno", "no"}:
            return "negative"
        if words and words[0] in {"se", "if", "when", "quando", "mentre", "while"}:
            return "conditional"
        return "declarative"

    def generate(
        self,
        concepts: List[str],
        intention: str = "statement",
        language: str = "it",
        max_words: int = 15,
    ) -> Dict[str, Any]:
        self.refresh_rules()
        self._generation_count += 1
        words = self._select_words(concepts, language)
        if not words:
            return {"sentence": "", "steps": [], "language": language}

        template = self._build_syntactic_template(intention, language)
        sentence = self._apply_template(template, words, language)

        if not sentence:
            sentence = " ".join(words[:max_words])

        steps = [
            {"stage": "concept_selection", "content": f"Selected {len(words)} words", "confidence": 0.8},
            {"stage": "syntax_building", "content": f"Built {template} structure", "confidence": 0.7},
            {"stage": "sentence_assembly", "content": sentence[:80], "confidence": 0.75},
        ]

        if len(sentence.split()) > max_words:
            sentence = " ".join(sentence.split()[:max_words])

        return {
            "sentence": sentence,
            "steps": steps,
            "word_count": len(sentence.split()),
            "language": language,
            "intention": intention,
        }

    def _select_words(self, concepts: List[str], language: str) -> List[str]:
        selected = []
        for concept in concepts:
            concept_links = getattr(self.acquisition, '_concept_links', {})
            token_candidates = concept_links.get(concept, [])
            matched = None
            for token_key in token_candidates:
                lang_tokens = getattr(self.acquisition, 'tokens', {}).get(language, {})
                if token_key in lang_tokens:
                    matched = token_key
                    break
            if matched:
                selected.append(matched)
                continue
            for token_key, token in self.acquisition.tokens.get(language, {}).items():
                concept_links = getattr(token, 'concept_links', [])
                if concept in concept_links:
                    selected.append(token.symbol)
                    break
        return selected

    def _build_syntactic_template(self, intention: str, language: str) -> str:
        templates = {
            "it": {
                "statement": "SN SV",
                "question": "SV SN",
                "negation": "SN non SV",
                "affirmation": "SN SV SN",
                "conditional": "se SN SV SN",
            },
            "en": {
                "statement": "NP VP",
                "question": "VP NP",
                "negation": "NP not VP",
                "affirmation": "NP VP NP",
                "conditional": "if NP VP NP",
            },
        }
        lang_templates = templates.get(language, templates["it"])
        return lang_templates.get(intention, lang_templates["statement"])

    def _apply_template(
        self, template: str, words: List[str], language: str
    ) -> str:
        if language == "it":
            articles = {"noun": self._select_article_it(words[0]) if words else "il"}
        else:
            articles = {"noun": "the"}

        sentence_parts = []
        word_idx = 0
        for part in template.split():
            if part in ("SN", "NP"):
                if word_idx < len(words):
                    if word_idx == 0 and words[word_idx] not in {"io", "tu", "lui", "lei", "noi", "voi", "loro", "I", "you", "he", "she", "we", "they"}:
                        sentence_parts.append(articles.get("noun", "il"))
                    sentence_parts.append(words[word_idx])
                    word_idx += 1
            elif part in ("SV", "VP"):
                if word_idx < len(words):
                    sentence_parts.append(words[word_idx])
                    word_idx += 1
            else:
                sentence_parts.append(part)
        return " ".join(sentence_parts)

    def _select_article_it(self, word: str) -> str:
        endings = {"a": "la", "e": "la", "o": "il", "i": "il", "ione": "la", "tore": "il"}
        for suffix, art in endings.items():
            if word.endswith(suffix):
                return art
        return "il"

    def evaluate_grammaticality(self, text: str, language: str = "it") -> Dict[str, Any]:
        parse_result = self.parse(text, language)
        _words = parse_result.get("parse_tree", {}).get("children", [])

        rules_checked = []
        violations = []
        score = 1.0

        for rule in self._rules.values():
            checked = False
            if rule.name == "article_noun_agreement":
                checked = True
                arts = sum(1 for w in text.lower().split()
                           if w in {"il", "la", "lo", "le", "gli", "i", "the", "a", "an"})
                nouns = sum(1 for _, pos in self._tag_pos(text.split(), language)
                            if pos in ("noun", "Sostantivo", "Noun"))
                if arts > nouns:
                    violations.append(rule.name)
                    score -= 0.1

            rules_checked.append({
                "rule": rule.name,
                "checked": checked,
                "passed": rule.name not in violations,
                "confidence": rule.confidence,
            })

        return {
            "text": text,
            "language": language,
            "grammaticality_score": round(max(0.0, score), 3),
            "rules_checked": rules_checked[:10],
            "violations": violations,
            "parse_tree": parse_result["parse_tree"],
        }

    def get_state(self) -> Dict:
        return {
            "parse_count": self._parse_count,
            "generation_count": self._generation_count,
            "cache_size": len(self._parse_cache),
            "production_count": len(self._productions),
            "rule_count": len(self._rules),
        }
