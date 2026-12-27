"""What "i due", "quest'ultimo" or "tale linguaggio" stand for, read in the sentences before.

A reference is resolved only when the text leaves one possibility. What is recovered is an
interpretation next to the original sentence: it never becomes a quotation.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from functools import lru_cache
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.integrity.noise import reader

DIRECT_QUOTE, DIRECT_EVIDENCE, CONTEXTUAL_EVIDENCE, INFERRED_INFORMATION, UNRESOLVED_CONTEXT = (
    "DIRECT_QUOTE", "DIRECT_EVIDENCE", "CONTEXTUAL_EVIDENCE", "INFERRED_INFORMATION", "UNRESOLVED_CONTEXT")

_PAIR = re.compile(r"\b(?:(?:tra|fra)\s+)?(?:i|le)\s+due\b|\bentramb[ie]\b|\b(?:between\s+)?the two\b", re.IGNORECASE)
_ONE = re.compile(r"\b(?P<first>(?:il|la|i|le)\s+prim[oaie]|the first|the former)\b|"
                  r"\b(?P<last>(?:il|la|i|le)\s+second[oaie]|the second|the latter)\b", re.IGNORECASE)
_POINTS = re.compile(r"\bquest['’]ultim[oaie]\b|"
                     r"\b(?:tal[ei]|quest[oaie]|quel(?:l[oaie])?|quei|quegli|this|these|such|that same)\s+(?P<noun>[^\W\d_]{4,})", re.IGNORECASE)
#: "questa sezione", "questo caso": the text speaks of itself.
_ITSELF = frozenset("""sezione capitolo libro paragrafo lezione unità esempio caso modo punto figura tabella tempo giorno anno volta motivo scopo proposito section chapter book example
case way point figure table time day year reason""".split())
_BROKEN = re.compile(r"(?<=[^\W\d_])[-\xad]\s+(?=[a-zà-ü])")
_BETWEEN = re.compile(r"\b(?:fra|tra|between)\s+([^,;:.]+?)\s+(?:e|ed|and)\s+([^,;:.()]+?)(?=\s*[.,;:()]|$)", re.IGNORECASE)
_POINTING = frozenset("questo questa questi queste quello quella quelli quelle these those".split())
#: How far back the text is read.
WINDOW = 900


@dataclass(frozen=True)
class Reference:
    expression: str
    kind: str                         # CONTEXTUAL_EVIDENCE or UNRESOLVED_CONTEXT
    stands_for: Tuple[str, ...]
    context: str                      # the sentence it was recovered from
    reason: str
    reliability: str                  # "alta" when only one reading is possible, "" when unresolved

    def to_dict(self) -> Dict[str, Any]:
        return {**asdict(self), "stands_for": list(self.stands_for)}


@dataclass(frozen=True)
class Place:
    """Where a sentence stands in its document."""

    position: int                     # characters from the beginning, spaces normalised
    before: Tuple[str, ...]
    after: Tuple[str, ...]
    section: str = ""


def plain(text: str) -> str:
    return _BROKEN.sub("", " ".join(text.split()))


@lru_cache(maxsize=64)
def _plain(text: str) -> str:
    return plain(text)


def _sentences(text: str) -> List[Tuple[str, str]]:
    return [(s.text, s.kind) for s in reader().process(text).segments]


def locate(sentence: str, document: str) -> Optional[Place]:
    text, wanted = _plain(document), plain(sentence).rstrip(" .;:,")
    at = text.find(wanted)
    if at < 0 or not wanted:
        return None
    before = _sentences(text[max(0, at - WINDOW):at])
    if at > WINDOW:
        before = before[1:]                                        # it begins in the middle
    after = _sentences(text[at + len(wanted):at + len(wanted) + 300].lstrip(" .;:,"))[:1]
    said = [t for t, kind in before if kind not in ("heading", "code", "exercise")]
    return Place(at, tuple(said[-2:]), tuple(t for t, _ in after), next((t for t, kind in reversed(before) if kind == "heading"), ""))


def _pairs(sentence: str) -> List[Tuple[str, str]]:
    """The two things a sentence puts side by side: "linguaggi compilati e linguaggi interpretati"."""
    a = reader().process(sentence)
    out = [(u.phrases[0].label, u.phrases[1].label) for units in a.units.values() for u in units if len(u.phrases) == 2 and not any(p.pronoun for p in u.phrases)]
    for units in a.units.values():
        for x, joint, y in zip(units, units[1:], units[2:]):
            if x.phrases and y.phrases and joint.kind == "AND" and len(x.phrases) == len(y.phrases) == 1 and not (x.phrases[0].pronoun or y.phrases[0].pronoun):
                out.append((x.phrases[0].label, y.phrases[0].label))
    for m in _BETWEEN.finditer(sentence):                          # "la differenza fra linguaggi compilati e linguaggi interpretati"
        if all(len(x.split()) < 6 for x in m.groups()):
            out.append((m.group(1), m.group(2)))
    return list(dict.fromkeys(out))


def references(sentence: str, before: Sequence[str]) -> List[Reference]:
    """Every expression that points outside the sentence, with what it stands for when the text says it."""
    out: List[Reference] = []
    tokens = reader().process(sentence).tokens

    def names_it(end: int) -> bool:
        """Does a noun follow, so that nothing is left out: "i due file", "il primo programma"?"""
        after = next((t for t in tokens if t.start >= end and t.pos != "ADV"), None)
        return after is not None and after.pos not in ("PUNCT", "VERB", "AUX", "ADP", "CCONJ", "SCONJ", "PRON")

    def pair_of(start: int) -> Tuple[Tuple[str, ...], str, str]:
        if re.search(r"\b(?:due|two)\s+[^\W\d_]", sentence[:start], re.IGNORECASE):
            return (), "", "la frase parla di due cose senza nominarle"
        for text in [sentence[:start], *reversed(list(before)[-2:])]:
            found = _pairs(text)
            if len(found) == 1:
                return found[0], text, "la frase nomina due cose sole"
            if found:
                return (), text, "la frase prima nomina più coppie: non è chiaro quale"
        return (), "", "le frasi prima non nominano due cose"

    for m in _PAIR.finditer(sentence):
        after = next((t for t in tokens if t.start >= m.end()), None)
        if names_it(m.end()) or m.group().lower().startswith("entramb") and after is not None and after.pos == "DET":
            continue
        both, where, why = pair_of(m.start())
        out.append(Reference(m.group(), CONTEXTUAL_EVIDENCE if both else UNRESOLVED_CONTEXT, both, where if both else "", why, "alta" if both else ""))
    for m in _ONE.finditer(sentence):
        if names_it(m.end()):
            continue
        # In the middle of a sentence "la prima" may order anything: only at its beginning does it point to the two before.
        both, where, why = pair_of(m.start()) if m.start() < 3 else ((), "", "non è chiaro di quali due cose si parla")
        one = both[:1] if m.group("first") else both[1:]
        out.append(Reference(m.group(), CONTEXTUAL_EVIDENCE if one else UNRESOLVED_CONTEXT, one, where if one else "", why, "alta" if one else ""))
    for m in _POINTS.finditer(sentence):
        noun = (m.group("noun") or "").lower()
        if noun and not any(t.start == m.start("noun") and t.pos in ("NOUN", "PROPN") for t in tokens):
            continue                                               # "questi sono…": a pronoun, read below
        if noun in _ITSELF or not noun and names_it(m.end()):
            continue
        name, where = _named(m.start(), sentence, noun, before)
        out.append(Reference(m.group(), CONTEXTUAL_EVIDENCE if name else UNRESOLVED_CONTEXT, (name,) if name else (), where,
                             f"l'unico nome prima che può essere {'un ' + noun if noun else 'indicato'}" if name else "le frasi prima non lo dicono in un modo solo",
                             "alta" if name else ""))
    for n, t in enumerate(tokens):
        after = tokens[n + 1] if n + 1 < len(tokens) else None
        if n and tokens[n - 1].norm.lower() in ("per", "con", "a", "in", "oltre"):      # "per questo", "con questo": the whole thought before
            continue
        if t.pos == "PRON" and t.norm.lower() in _POINTING and not any(r.expression.lower().startswith(t.norm.lower()) for r in out) and not (
                after is not None and after.pos == "ADP" or after is not None and after.lemma.lower() in ("che", "di", "who", "that", "of", "significa")):
            name, where = _named(t.start, sentence, "", before)
            out.append(Reference(t.norm, CONTEXTUAL_EVIDENCE if name else UNRESOLVED_CONTEXT, (name,) if name else (), where,
                                 "l'unico nome prima" if name else "le frasi prima non lo dicono in un modo solo", "alta" if name else ""))
    return out


def _named(start: int, sentence: str, noun: str, before: Sequence[str]) -> Tuple[str, str]:
    """The one name before that is said to be a ``noun``; without a noun, the only name there."""
    found: Dict[str, str] = {}
    for text in [sentence[:start], *reversed(list(before)[-2:])]:
        a = reader().process(text)
        if noun:
            names = [r.subject for r in a.relations if r.predicate in ("INSTANCE_OF", "IS_A") and r.object.lower().split()[:1] == [noun]]
        else:
            classes = {r.object for r in a.relations if r.predicate in ("INSTANCE_OF", "IS_A", "HAS_PROPERTY")}
            names = [x.label for p in a.propositions for x in (p.subject, p.object) if x is not None and not x.pronoun and x.label not in classes]
            if len(set(names)) == 1 and not names[0][:1].isupper():
                return "", ""                                      # "aprile", "tre sezioni": read by hand, these were wrong
        for name in names:
            found.setdefault(name, text)
        if found and (text is sentence or not noun):
            break                                                  # a pronoun looks at the nearest sentence only
    return next(iter(found.items())) if len(found) == 1 else ("", "")
