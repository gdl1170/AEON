"""What the retained documents say about words, names and exercises.

Each document is read once and remembered by its content, so a new upload costs
its own pass and nothing else (about 1 s per MB). Read-only.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter, OrderedDict
from dataclasses import dataclass
from typing import Any, Dict, FrozenSet, Iterator, List, Mapping, Optional, Set, Tuple

from core.knowledge_extraction import _split_sentences, exercise_sentences
from core.quality.evidence import EXACT, NORMALIZED, NOT_FOUND, UNVERIFIABLE, classify_source, source_groups
from core.quality.taxonomy import types_in_text
from core.relation_verbalizer import _exercise_key, _is_exercise

#: A capital inside a sentence marks a name; at its beginning it proves nothing.
_WORDS = re.compile(r"(?<=[a-zà-ü,] )(?P<name>[A-ZÀ-Ü]\w*)|\b(?P<low>[a-zà-ü]\w*)")
_TOKENS = re.compile(r"[^\W_]\w*")


_BROKEN = re.compile(r"(?<=[^\W\d_])[-\xad] (?=[a-zà-ü])")
NORMALIZATION = "spaces, letter case, words split at the end of a line, final punctuation"


def flat(text: str) -> str:
    """The declared normalisation (``NORMALIZATION``); no word is changed."""
    return _BROKEN.sub("", " ".join(str(text).split())).casefold()


@dataclass(frozen=True)
class _Document:
    flat: str
    names: Mapping[str, int]
    lower: Mapping[str, int]
    types: Mapping[str, Dict[str, Tuple[int, str]]]
    exercises: FrozenSet[str]
    sentences: Tuple[str, ...]


_read: "OrderedDict[str, _Document]" = OrderedDict()


def _read_document(text: str) -> _Document:
    key = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()
    if key in _read:
        _read.move_to_end(key)
        return _read[key]
    names: Counter = Counter()
    lower: Counter = Counter()
    for m in _WORDS.finditer(text.replace("’", "'")):
        if m.group("name"):
            names[m.group("name")] += 1
        else:
            lower[m.group("low")] += 1
    document = _Document(
        flat=flat(text), names=names, lower=lower, types=types_in_text([text]),
        exercises=frozenset(exercise_sentences(text)),
        sentences=tuple(s.strip() for s in _split_sentences(" ".join(text.split())) if 15 <= len(s) <= 400))
    _read[key] = document
    while len(_read) > 128:
        _read.popitem(last=False)
    return document


class SourceIndex:
    """One view over all the retained documents (origin -> text)."""

    def __init__(self, texts: Mapping[str, str]) -> None:
        self.texts = {str(k).strip().lower(): v for k, v in texts.items() if v and v.strip()}
        self._docs = {k: _read_document(v) for k, v in sorted(self.texts.items())}
        self.groups = source_groups(self.texts)
        self.named: Dict[str, Dict[str, Tuple[int, str]]] = {}
        for origin, doc in self._docs.items():
            if self.groups[origin] != origin:
                continue  # the same book under another name counts once
            for name, nouns in doc.types.items():
                seen = self.named.setdefault(name, {})
                for noun, (times, example) in nouns.items():
                    before = seen.get(noun, (0, example))
                    seen[noun] = (before[0] + times, before[1])
        self._postings: Optional[Dict[str, Set[Tuple[str, int]]]] = None
        self._verified: Dict[Tuple[str, str], str] = {}

    def is_name(self, word: str) -> Optional[bool]:
        """Do the sources write it as a name? ``None`` when they never use it."""
        cap = word[:1].upper() + word[1:]
        names = sum(d.names.get(cap, 0) for d in self._docs.values())
        lower = sum(d.lower.get(word.lower(), 0) for d in self._docs.values())
        return names > lower if names + lower else None

    def times(self, word: str) -> int:
        """How often the sources write the word in lower case."""
        return sum(d.lower.get(word, 0) for d in self._docs.values())

    def is_exercise(self, sentence: str) -> bool:
        key = _exercise_key(sentence)
        return _is_exercise(sentence) or any(key in d.exercises for d in self._docs.values())

    def verify(self, sentence: str, source: Any) -> str:
        """How a sentence compares with the document it is said to come from."""
        origin = classify_source(source).origin.lower()
        if origin not in self.texts:
            return UNVERIFIABLE
        key = (origin, sentence)
        if key not in self._verified:
            wanted = flat(sentence).rstrip(" .;:,")
            self._verified[key] = (EXACT if sentence in self.texts[origin] else
                                   NORMALIZED if wanted and wanted in self._docs[origin].flat else NOT_FOUND)
        return self._verified[key]

    def group_of(self, source: Any) -> str:
        origin = classify_source(source).origin.lower()
        return self.groups.get(origin, origin)

    def sentences_with(self, subject: str, obj: str, besides: str = "") -> Iterator[Tuple[str, str]]:
        """(origin, sentence) of the other documents that hold both phrases."""
        if self._postings is None:
            self._postings = {}
            for origin, doc in self._docs.items():
                if self.groups[origin] == origin:
                    for i, sentence in enumerate(doc.sentences):
                        for word in set(_TOKENS.findall(sentence.lower())):
                            if len(word) > 2:
                                self._postings.setdefault(word, set()).add((origin, i))
        words = {w for w in _TOKENS.findall(f"{subject} {obj}".lower()) if len(w) > 2}
        lists: List[Set[Tuple[str, int]]] = sorted((self._postings.get(w, set()) for w in words), key=len)
        if not lists:
            return
        for origin, i in sorted(set.intersection(*lists)):
            if origin != besides:
                yield origin, self._docs[origin].sentences[i]
