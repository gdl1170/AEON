"""CoreferenceResolutionEngine: what "it", "che" or "il software" stand for.

A reference is resolved when one thing only can be meant: it agrees in gender and
number and nothing else near it does. When two fit, both are reported and the
reference stays ``UNRESOLVED_REFERENCE``: guessing the likelier one would put
words in the author's mouth.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from core.linguistic.contracts import CLEAR, UNRESOLVED_REFERENCE, Phrase, Proposition, Token
from core.quality.taxonomy import ancestors

REFERENCE_VERSION = "references/1"
RELATIVE, PRONOUN, IMPLICIT, NOMINAL, ABBREVIATION, FORWARD = "relative", "pronoun", "implicit", "nominal", "abbreviation", "forward"
KIND_TEXTS = {RELATIVE: "pronome relativo", PRONOUN: "pronome", IMPLICIT: "soggetto sottinteso", NOMINAL: "espressione nominale",
              ABBREVIATION: "sigla spiegata prima", FORWARD: "soggetto detto dopo"}
#: Pronouns that stand for a thing named before, with gender and number.
_PRONOUNS: Dict[str, Tuple[str, str]] = {
    "esso": ("m", "s"), "essa": ("f", "s"), "essi": ("m", "p"), "esse": ("f", "p"), "egli": ("m", "s"), "ella": ("f", "s"), "lui": ("m", "s"),
    "lei": ("f", "s"), "loro": ("", "p"), "it": ("", "s"), "they": ("", "p"), "he": ("m", "s"), "she": ("f", "s"), "them": ("", "p"),
}
#: Object pronouns written before the verb: they may stand for something of the same sentence.
_TAKEN: Dict[str, Tuple[str, str]] = {"lo": ("m", "s"), "la": ("f", "s"), "l'": ("", "s"), "li": ("m", "p"), "le": ("f", "p")}
_LAST_NAMED = frozenset(("quest'ultimo", "quest'ultima", "questi ultimi", "queste ultime", "ultimo", "ultima", "latter"))
_POINTING = frozenset(("questo", "quello", "ciò", "this", "that", "these", "those"))
_DEFINITE = frozenset(("il", "the", "questo", "tale", "this", "such", "suddetto"))
_PARENTHESIS = re.compile(r"\(\s*([^()]{2,80}?)\s*\)")


@dataclass
class Reference:
    expression: str
    kind: str
    span: Tuple[int, int]
    antecedent: str = ""
    antecedent_span: Tuple[int, int] = (0, 0)
    candidates: List[str] = field(default_factory=list)
    state: str = CLEAR
    reason: str = ""
    confidence: Optional[float] = None

    def to_dict(self) -> Dict[str, object]:
        return {**self.__dict__, "kind_text": KIND_TEXTS[self.kind], "span": list(self.span), "antecedent_span": list(self.antecedent_span)}


@dataclass
class _Named:
    phrase: Phrase
    segment: int
    role: str
    gender: str
    number: str


class CoreferenceResolutionEngine:
    """``type_of(label)`` gives (type, how sure), as the lexicon and the sources know it."""

    #: How many sentences back a pronoun may look.
    REACH = 2

    def __init__(self, type_of: Callable[[str], Tuple[str, str]], is_name: Callable[[str], bool]) -> None:
        self._type_of, self._is_name = type_of, is_name

    def resolve(self, sentences: Sequence[Tuple[int, List[Proposition], List[Tuple[int, Phrase]]]], tokens: Sequence[Token],
                places: Sequence[Tuple[int, int, int]] = ()) -> List[Reference]:
        """``sentences``: (segment, propositions, relatives) in order. Pronouns of the propositions are replaced.
        ``places``: (segment, first word, last word) of every sentence."""
        out: List[Reference] = []
        named: List[_Named] = []
        for segment, propositions, relatives in sentences:
            for at, phrase in relatives:
                t = tokens[at]
                out.append(Reference(t.norm, RELATIVE, (t.start, t.end), self._text(phrase, tokens), self._span(phrase, tokens), reason="il nome che precede il pronome"))
            near = [m for m in named if segment - m.segment <= self.REACH]
            seen: Dict[int, Optional[Phrase]] = {}
            here: List[_Named] = []                                # what the same sentence has named so far
            for p in propositions:
                p.subject = self._pronoun(p.subject, p, [*named, *here], segment, places, tokens, out, seen)
                p.object = self._pronoun(p.object, p, [*named, *here], segment, places, tokens, out, seen)
                for x in (p.subject, p.object, *(x for _, x in p.arguments)):
                    if x is not None and not x.pronoun and x.refers_to is None:
                        self._remember(here, x, segment, "", tokens)
                known = {f"«{t.norm.lower()}» è un pronome": x.label for x in (p.subject, p.object) if x is not None and x.refers_to is not None for t in tokens[x.first:x.last + 1]}
                p.problems = tuple((code, next((f"{k}: sta per «{name}»? Lo conferma una persona" for k, name in known.items() if why.lower().startswith(k)), why)
                                    if code == "UNRESOLVED_REFERENCE" else why) for code, why in p.problems)
                if p.subject is None:
                    self._implicit(p, propositions, near, tokens, out)
            for p in propositions:
                if p.subject is not None:
                    self._nominal(p.subject, near, tokens, out)
            for p in propositions:
                described = p.verb in ("essere", "be")
                for role, phrase in (("subject", p.subject), ("object", None if described else p.object)):
                    if phrase is not None and not phrase.pronoun and not phrase.implicit and phrase.refers_to is None:
                        self._remember(named, phrase, segment, role, tokens)
        return out

    # ── one reference at a time ───────────────────────────────────────────────────
    def _pronoun(self, phrase: Optional[Phrase], p: Proposition, named: Sequence[_Named], segment: int, places: Sequence[Tuple[int, int, int]], t: Sequence[Token],
                 out: List[Reference], seen: Dict[int, Optional[Phrase]]) -> Optional[Phrase]:
        """One name only of the same sentence, or else of the one before, may agree: subjects, objects and all the others."""
        if phrase is None or not phrase.pronoun:
            return phrase
        if phrase.first in seen:
            return seen[phrase.first]
        low = phrase.label.lower()
        latter = low in _LAST_NAMED
        if low not in _PRONOUNS and low not in _TAKEN and low not in _POINTING and not latter:
            return phrase                                          # "chi", "nessuno": they name nobody
        gender, number = _PRONOUNS.get(low) or _TAKEN.get(low) or (t[phrase.head].gender, t[phrase.head].number)
        r = Reference(phrase.label, PRONOUN, self._span(phrase, t))
        fits: List[_Named] = []
        for at, first, last in [x for x in reversed(places) if segment - self.REACH <= x[0] <= segment] if low not in _POINTING else ():
            here = [m for m in self._names(named, at, first, min(last, phrase.first - 1), t) if m.phrase.label != (p.subject.label if p.subject is not None and low in _TAKEN else "")]
            fits = [max(here, key=lambda m: m.phrase.first)] if latter and here else [m for m in here if self._agrees(m, gender, number)]
            if fits:
                break
        found = self._settle(r, fits, t, "concorda in genere e numero ed è l'unico possibile" if not latter else "l'ultimo nominato")
        if low in _POINTING:
            r.reason = "può riferirsi a tutta la frase precedente: non si sostituisce con un nome"
        out.append(r)
        seen[phrase.first] = replace(found.phrase, refers_to=found.phrase.head, first=phrase.first, last=phrase.last, head=phrase.head) if found else phrase
        return seen[phrase.first]

    def _names(self, named: Sequence[_Named], segment: int, first: int, last: int, t: Sequence[Token]) -> List[_Named]:
        """Every noun of a sentence, whatever its place; what a thing is said to be is not another thing."""
        out: List[_Named] = []
        for x in t[first:last + 1]:
            if x.pos not in ("NOUN", "PROPN") or x.i < last and t[x.i + 1].pos in ("NOUN", "PROPN"):
                continue                                           # the first word of "network card"
            whole = next((m for m in named if m.segment == segment and m.phrase.first <= x.i <= m.phrase.last and x.i >= m.phrase.head and not any(
                y.pos == "ADP" for y in t[m.phrase.head:x.i])), None)
            m = whole or _Named(Phrase(x.i, x.i, x.i, x.norm), segment, "other", "" if x.pos == "PROPN" else x.gender, x.number or "s")
            before = next((y for y in reversed(t[first:x.i]) if y.pos not in ("DET", "ADJ", "ADV", "NUM", "NOUN")), None)
            if not (before is not None and before.lemma in ("essere", "be")):
                out.append(m)
        return out

    def _implicit(self, p: Proposition, same: Sequence[Proposition], near: Sequence[_Named], t: Sequence[Token], out: List[Reference]) -> None:
        """"È stato creato nel 1991": in Italian the subject may be left out."""
        verb = next((x for x in t if x.start == p.verb_span[0]), None)
        if verb is None or verb.language != "it" or p.voice not in ("active",) or p.status in ("INSTRUCTION", "QUESTION") or p.mood == "imp":
            return
        head = next((x for x in t[verb.i:] if x.end == p.verb_span[1]), verb)
        person = next((x.person for x in t[verb.i:head.i + 1] if x.person), "")
        number = next((x.number for x in t[verb.i:head.i + 1] if x.person), "")
        if person != "3" or p.object is not None and p.verb == "essere" and t[p.object.head].pos == "ADJ":
            return                                                 # "ho chiuso…", "è necessario…"
        r = Reference("(sottinteso)", IMPLICIT, p.verb_span)
        after = [q for q in same if p.clause in ("subordinate", "condition") and q.clause == "main" and q.subject is not None and not q.subject.pronoun and q.span[0] > p.span[0]]
        if after:
            r.kind = FORWARD
            subject = after[0].subject
            assert subject is not None
            fits = [_Named(subject, p.segment, "subject", "", t[subject.head].number)]
        else:
            last = max((m.segment for m in near), default=-1)
            fits = [m for m in near if m.segment == last and m.role == "subject"]
        fits = [m for m in fits if self._agrees(m, "", number)]
        found = self._settle(r, fits, t, "il soggetto della frase vicina, che concorda con il verbo")
        out.append(r)
        if found:
            p.subject = replace(found.phrase, implicit=True, refers_to=found.phrase.head)
            p.explicit = False

    def _nominal(self, phrase: Phrase, near: Sequence[_Named], t: Sequence[Token], out: List[Reference]) -> None:
        """"Il software consente…" after a sentence that names one program."""
        head = t[phrase.head]
        if phrase.determiner not in _DEFINITE or phrase.refers_to is not None or head.pos != "NOUN" or phrase.head != phrase.last or self._is_name(phrase.label):
            return
        kind, _ = self._type_of(phrase.label)
        if kind == "OTHER":
            return
        if any(m.phrase.label.lower() == phrase.label.lower() for m in near):
            return                                                 # already spoken of by this very word
        fits = {}
        for m in near:
            mine, sure = self._type_of(m.phrase.label)
            if (t[m.phrase.head].pos == "PROPN" or self._is_name(m.phrase.label)) and sure != "unknown" and kind in ancestors(mine):
                fits[m.phrase.label] = m
        if len(fits) != 1:
            return
        m = next(iter(fits.values()))
        r = Reference(t[phrase.first].norm + " " + phrase.label if t[phrase.first].i != phrase.head and not phrase.label.startswith(t[phrase.first].norm) else phrase.label,
                      NOMINAL, self._span(phrase, t), self._text(m.phrase, t), self._span(m.phrase, t),
                      [m.phrase.label], reason=f"l'unico nome vicino della stessa categoria ({kind})")
        phrase.refers_to = m.phrase.head
        out.append(r)

    # ── helpers ──────────────────────────────────────────────────────────────────
    def _settle(self, r: Reference, fits: Sequence[_Named], t: Sequence[Token], why: str) -> Optional[_Named]:
        labels = list(dict.fromkeys(m.phrase.label for m in fits))
        r.candidates = labels
        if len(labels) == 1:
            r.antecedent, r.antecedent_span, r.reason = self._text(fits[0].phrase, t), self._span(fits[0].phrase, t), why
            return fits[0]
        r.state = UNRESOLVED_REFERENCE
        r.reason = f"{len(labels)} antecedenti possibili: nessuno è certo" if labels else "nessun antecedente vicino che concordi"
        return None

    @staticmethod
    def _agrees(m: _Named, gender: str, number: str) -> bool:
        return not (gender and m.gender and gender != m.gender or number and m.number and number != m.number)

    @staticmethod
    def _remember(named: List[_Named], phrase: Phrase, segment: int, role: str, t: Sequence[Token]) -> None:
        head = t[phrase.head]
        if head.pos not in ("NOUN", "PROPN", "X") or any(m.phrase.first == phrase.first and m.segment == segment for m in named):
            return
        named.append(_Named(phrase, segment, role, "" if head.pos == "PROPN" else head.gender, head.number or "s"))

    @staticmethod
    def _span(phrase: Phrase, t: Sequence[Token]) -> Tuple[int, int]:
        return t[phrase.first].start, t[phrase.last].end

    @staticmethod
    def _text(phrase: Phrase, t: Sequence[Token]) -> str:
        return phrase.label


def explained_acronyms(text: str) -> List[Tuple[str, str, Tuple[int, int]]]:
    """(sigla, forma estesa, posizione) of "Central Processing Unit (CPU)" and "CPU (Central Processing Unit)"."""
    out = []
    for m in _PARENTHESIS.finditer(text):
        inside = m.group(1).strip()
        before = re.findall(r"[^\W_][\w'’-]*", text[max(0, m.start() - 120):m.start()])
        if re.fullmatch(r"[A-Z][A-Za-z0-9]{1,7}", inside) and sum(c.isupper() for c in inside) >= 2:
            long = _expansion(inside, before)
            if long:
                out.append((inside, long, m.span()))
        elif before and re.fullmatch(r"[A-Z][A-Za-z0-9]{1,7}", before[-1]) and sum(c.isupper() for c in before[-1]) >= 2:
            words = re.findall(r"[^\W_][\w'’-]*", inside)
            long = _expansion(before[-1], words)
            if long and long.split()[0] == words[0]:
                out.append((before[-1], long, m.span()))
    return out


def _expansion(acronym: str, words: Sequence[str]) -> str:
    """The words whose first letters make the acronym; small words may be skipped."""
    letters = [c.lower() for c in acronym if c.isalpha()]
    small = {"di", "del", "della", "dei", "e", "a", "per", "in", "of", "the", "and", "for", "to", "dell"}
    for start in range(len(words) - 1, -1, -1):
        span = list(words[start:])
        kept = [w for w in span if w.lower() not in small]
        if len(kept) == len(letters) and all(w[0].lower() == c for w, c in zip(kept, letters)) and span[0].lower() not in small:
            return " ".join(span)
        if len(kept) > len(letters):
            break
    return ""
