from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class SyntaxNode:
    role: str
    text: str
    children: List[SyntaxNode] = field(default_factory=list)
    confidence: float = 1.0

    def to_dict(self) -> Dict:
        return {
            "role": self.role,
            "text": self.text[:40],
            "confidence": round(self.confidence, 3),
            "children": [c.to_dict() for c in self.children],
        }


ROLE_PATTERNS = [
    (r"\b(what|who|where|when|why|how|which)\b", "question_word"),
    (r"\b(is|are|was|were|am|be|been|being)\b", "verb_copula"),
    (r"\b(have|has|had|do|does|did|will|would|can|could|may|might|shall|should)\b", "verb_aux"),
    (r"\b(a|an|the)\b", "determiner"),
    (r"\b(in|on|at|to|for|of|with|by|from|as|about|into|through|during|before|after)\b", "preposition"),
    (r"\b(and|or|but|if|because|so|although|while|since|unless|though)\b", "conjunction"),
    (r"\b(I|you|he|she|it|we|they|me|him|her|us|them|my|your|his|its|our|their)\b", "pronoun"),
    (r"\b(very|quite|almost|really|too|enough|just|also|only|even|still|already)\b", "adverb"),
]

POSITIVE_WORDS = {"yes", "true", "correct", "right", "good", "great", "excellent", "positive", "agree"}
NEGATIVE_WORDS = {"no", "false", "incorrect", "wrong", "bad", "poor", "negative", "disagree"}
QUESTION_WORDS = {"what", "who", "where", "when", "why", "how", "which", "define", "explain", "tell"}


class SyntaxEngine:
    def __init__(self) -> None:
        self._parse_cache: Dict[str, SyntaxNode] = {}

    def parse(self, sentence: str) -> SyntaxNode:
        sentence = sentence.strip()
        if sentence in self._parse_cache:
            return self._parse_cache[sentence]
        words = re.findall(r"[a-zA-ZàèéìòùÀÈÉÌÒÙ]+|[^\w\s]", sentence.lower())
        words = [w for w in words if w.strip()]
        root = self._build_tree(words, sentence)
        self._parse_cache[sentence] = root
        if len(self._parse_cache) > 200:
            keys = list(self._parse_cache.keys())[-100:]
            self._parse_cache = {k: self._parse_cache[k] for k in keys}
        return root

    def _build_tree(self, words: List[str], original: str) -> SyntaxNode:
        if not words:
            return SyntaxNode(role="empty", text=original, confidence=0.5)
        if words[0] in QUESTION_WORDS:
            return SyntaxNode(
                role="question",
                text=original,
                children=self._build_children(words[1:], original),
                confidence=0.9,
            )
        if any(w in POSITIVE_WORDS for w in words):
            return SyntaxNode(role="affirmation", text=original, confidence=0.8)
        if any(w in NEGATIVE_WORDS for w in words):
            return SyntaxNode(role="negation", text=original, confidence=0.8)
        return SyntaxNode(
            role="statement",
            text=original,
            children=self._build_children(words, original),
            confidence=0.7,
        )

    def _build_children(self, words: List[str], original: str) -> List[SyntaxNode]:
        children = []
        for i, w in enumerate(words[:10]):
            role = "word"
            for pattern, r in ROLE_PATTERNS:
                if re.match(pattern, w):
                    role = r
                    break
            children.append(SyntaxNode(role=role, text=w, confidence=0.6))
        return children

    def get_intention(self, tree: SyntaxNode) -> str:
        if tree.role == "question":
            return "information_seeking"
        if tree.role == "affirmation":
            return "confirmation"
        if tree.role == "negation":
            return "rejection"
        return "statement"

    def get_subject(self, tree: SyntaxNode) -> Optional[str]:
        for child in tree.children:
            if child.role == "pronoun":
                return child.text
        if tree.children:
            return tree.children[0].text
        return None

    def get_action(self, tree: SyntaxNode) -> Optional[str]:
        for child in tree.children:
            if child.role in ("verb_copula", "verb_aux"):
                idx = tree.children.index(child)
                if idx + 1 < len(tree.children):
                    return tree.children[idx + 1].text
                return child.text
        for child in tree.children:
            if child.role == "word" and len(child.text) > 3:
                return child.text
        return None

    def get_state(self) -> Dict:
        return {"parse_cache_size": len(self._parse_cache)}
