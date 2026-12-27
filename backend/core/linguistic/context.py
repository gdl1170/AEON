"""ContextDisambiguationEngine: which meaning a word has here.

"Access" in "Il docente crea una tabella con Access" is the program; in "Ho
richiesto l'accesso al sistema" it is the way in. The choice counts the words of
each meaning found around it, the nearest first: the sentence, the sentences
beside it, what the Knowledge Graph links to the word, the whole document, and
last the subject everything else is about. When no level tells two meanings
apart the word stays ``AMBIGUOUS_MEANING``: the choice is never forced.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, FrozenSet, List, Optional, Sequence, Set, Tuple

from core.linguistic.contracts import AMBIGUOUS_MEANING, CLEAR, Token
from core.linguistic.lexicon import Match, SemanticLexicon, Sense, longest_terms

CONTEXT_VERSION = "context/1"
SENTENCE, NEARBY, GRAPH, DOCUMENT, SUBJECT = "frase", "frasi vicine", "grafo", "documento", "argomento"
WRITING, ONLY = "scrittura", "unico"
_STOP = frozenset("""il lo la i gli le un uno una di a da in con su per tra fra e o che si non è sono come più del della dei delle dal nel sul al alla
the an of to in on at by for with and or that is are as it its from this chi cui suo sua ogni altro altri parte cosa""".split())


@dataclass
class Mention:
    """A term of the lexicon met in a sentence."""

    first: int                          # token index
    last: int
    text: str
    matches: List[Match]
    segment: int = 0


@dataclass
class DisambiguationResult:
    term: str
    first: int
    last: int
    span: Tuple[int, int]
    selected: str = ""
    label: str = ""
    level: str = ""
    evidence: List[str] = field(default_factory=list)
    alternatives: List[Dict[str, Any]] = field(default_factory=list)
    reason: str = ""
    state: str = CLEAR
    confidence: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {**self.__dict__, "span": list(self.span)}


def words_of(tokens: Sequence[Token]) -> Set[str]:
    """Forms and basic forms of the words that carry meaning."""
    return {w for t in tokens if t.pos not in ("PUNCT", "SYM", "DET", "ADP", "CCONJ", "PRON") for w in (t.norm.lower(), t.lemma.lower())} - _STOP


class ContextDisambiguationEngine:
    """``neighbours(label)``: the labels the Knowledge Graph links to a word."""

    def __init__(self, lexicon: SemanticLexicon, neighbours: Optional[Callable[[str], Sequence[str]]] = None) -> None:
        self.lexicon = lexicon
        self._neighbours = neighbours or (lambda label: ())
        self._cues: Dict[str, FrozenSet[str]] = {}

    def mentions(self, tokens: Sequence[Token], language: str, segment: int = 0) -> List[Mention]:
        """Terms of the lexicon in a sentence, the longest at every position."""
        kept = [t for t in tokens]
        found = longest_terms([t.norm for t in kept], [t.lemma for t in kept], lambda text: self.lexicon.find(text, language) or self.lexicon.find(text), self.lexicon.longest)
        out = []
        for first, last, matches in found:
            group = kept[first:last + 1]
            if len(group) == 1 and group[0].pos in ("DET", "ADP", "PRON", "CCONJ", "SCONJ", "AUX", "PUNCT", "SYM", "ADV", "NUM"):
                continue
            matches = [m for m in matches if self._can_be(m, group)]
            if matches:
                out.append(Mention(group[0].i, group[-1].i, " ".join(t.norm for t in group), matches, segment))
        return out

    @staticmethod
    def _can_be(m: Match, group: Sequence[Token]) -> bool:
        """A verb is not a program, and a noun is not an action."""
        if len(group) > 1:
            return True
        verb = m.sense.id.endswith(".verb")
        return verb == (group[0].pos == "VERB") or group[0].pos == "VERB" and m.sense.name and group[0].norm[:1].isupper()

    def cues(self, sense_id: str) -> FrozenSet[str]:
        """The words that go with a meaning: listed ones and the names of its linked meanings."""
        if sense_id not in self._cues:
            sense = self.lexicon.senses[sense_id]
            words = set(sense.cues)
            for _, linked in sense.links:
                other = self.lexicon.senses.get(linked)
                if other:
                    for terms in other.terms.values():
                        words |= {w.lower() for text, _ in terms for w in text.split() if len(w) > 3}
            own = {w.lower() for terms in sense.terms.values() for text, _ in terms for w in text.split()}
            self._cues[sense_id] = frozenset(words - own - _STOP)
        return self._cues[sense_id]

    def resolve(self, mention: Mention, sentence: Sequence[Token], nearby: Set[str], document: Set[str], domains: Counter,
                domain: str = "", beside: Sequence[Sense] = ()) -> DisambiguationResult:
        """``beside``: the sure meanings of the other terms of the sentence."""
        inside = [t for t in sentence if mention.first <= t.i <= mention.last]
        result = DisambiguationResult(mention.text, mention.first, mention.last, (inside[0].start, inside[-1].end))
        options = list(mention.matches)
        if len(options) == 1:
            return self._choose(result, options[0], options, ONLY, [], "l'unico significato che il lessico conosce")
        opening = next((t.i for t in sentence if t.pos not in ("PUNCT", "SYM")), -1) == mention.first
        names = [m for m in options if m.sense.name and any(t.norm[:1].isupper() for t in inside)]
        if names and len(names) < len(options) and not opening and not all(t.norm[:1].isupper() for t in sentence if t.pos in ("NOUN", "VERB", "ADJ", "PROPN")):
            if len(names) == 1:
                return self._choose(result, names[0], options, WRITING, [inside[0].norm], "è scritto con la maiuscola a metà frase: è un nome")
            options = names
        for other in beside:                                       # "Excel è un programma": Excel is one
            kinds = {s.id for s in self.lexicon.wider(other.id)} | {x for _, x in other.links}
            near = [m for m in options if m.sense.id in kinds]
            if len(near) == 1:
                return self._choose(result, near[0], options, SENTENCE, [other.label], f"nella frase c'è «{other.label}», che il lessico lega a questo significato")
        around = words_of([t for t in sentence if not mention.first <= t.i <= mention.last])
        linked = {w for label in self._neighbours(mention.text) for w in label.lower().split()} - _STOP
        found: Dict[str, Set[str]] = {m.sense.id: set() for m in options}
        for level, words in ((SENTENCE, around), (NEARBY, nearby), (GRAPH, linked), (DOCUMENT, document)):
            for m in options:
                found[m.sense.id] |= self.cues(m.sense.id) & words
            best = self._ahead(options, lambda m: len(found[m.sense.id]))
            if best:
                seen = sorted(found[best.sense.id])
                return self._choose(result, best, options, level, seen, f"vicino ({level}) ci sono parole di questo significato: {', '.join(seen[:6])}", found)
        subject = Counter(domains)
        if domain:
            subject[domain] += 1
        best = self._ahead(options, lambda m: subject.get(m.sense.domain, 0))
        if best:
            return self._choose(result, best, options, SUBJECT, [best.sense.domain], f"il resto del testo parla di {best.sense.domain}", found)
        result.state = AMBIGUOUS_MEANING
        result.alternatives = self._alternatives(options, found)
        result.reason = "il contesto non distingue i significati possibili: serve una revisione"
        return result

    @staticmethod
    def _ahead(options: Sequence[Match], score: Callable[[Match], int]) -> Optional[Match]:
        ranked = sorted(options, key=lambda m: (-score(m), m.sense.id))
        return ranked[0] if score(ranked[0]) > score(ranked[1]) else None

    def _choose(self, result: DisambiguationResult, best: Match, options: Sequence[Match], level: str, evidence: List[str], reason: str,
                found: Optional[Dict[str, Set[str]]] = None) -> DisambiguationResult:
        result.selected, result.label, result.level, result.evidence, result.reason = best.sense.id, best.sense.label, level, evidence, reason
        result.alternatives = self._alternatives([m for m in options if m.sense.id != best.sense.id], found or {})
        return result

    @staticmethod
    def _alternatives(options: Sequence[Match], found: Dict[str, Set[str]]) -> List[Dict[str, Any]]:
        return [{"sense": m.sense.id, "label": m.sense.label, "definition": m.sense.definition, "evidence": sorted(found.get(m.sense.id, ()))} for m in options]


def subject_domains(mentions: Sequence[Mention]) -> Counter:
    """What the text is about, counted on the terms that have one meaning only."""
    return Counter(m.matches[0].sense.domain for m in mentions if len(m.matches) == 1 and m.matches[0].sense.domain != "generale")
