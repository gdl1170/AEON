"""The words and their meanings: SemanticLexicon, SynonymEngine, LexicalNormalizationEngine.

A meaning ("sense") has its own identity: *Access* the program and *access* the
way in are two senses that share a spelling. Two terms are synonyms only when a
person listed them under the same sense; looking alike is never a reason. The
verified entries live in ``data/lexicon.json``; what AEON meets later is added by
``registry`` as a candidate and enters here only after a person confirms it.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Callable, Dict, FrozenSet, Iterable, List, Optional, Sequence, Tuple

from core.linguistic.morphology import DATA, MorphologyEngine

# how a term stands to its meaning
EXACT_SYNONYM, CONTEXTUAL_SYNONYM, LEXICAL_VARIANT = "EXACT_SYNONYM", "CONTEXTUAL_SYNONYM", "LEXICAL_VARIANT"
MORPHOLOGICAL_VARIANT, ABBREVIATION, ACRONYM = "MORPHOLOGICAL_VARIANT", "ABBREVIATION", "ACRONYM"
TECHNICAL_EQUIVALENT, ALIAS = "TECHNICAL_EQUIVALENT", "ALIAS"
# how two different meanings stand to each other
RELATED_TERM, HYPERNYM, HYPONYM, PART_OF, HAS_PART = "RELATED_TERM", "HYPERNYM", "HYPONYM", "PART_OF", "HAS_PART"
UNRELATED = "UNRELATED"
RELATION_TEXTS = {
    EXACT_SYNONYM: "sinonimo esatto", CONTEXTUAL_SYNONYM: "sinonimo solo in certi contesti", LEXICAL_VARIANT: "variante di scrittura",
    MORPHOLOGICAL_VARIANT: "altra forma della stessa parola", ABBREVIATION: "abbreviazione", ACRONYM: "sigla",
    TECHNICAL_EQUIVALENT: "stesso termine in un'altra lingua", ALIAS: "altro nome", RELATED_TERM: "termine collegato, non sinonimo",
    HYPERNYM: "termine più ampio, non sinonimo", HYPONYM: "termine più specifico, non sinonimo", PART_OF: "parte, non sinonimo",
    HAS_PART: "intero, non sinonimo", UNRELATED: "nessun legame noto",
}
SAME_MEANING = frozenset((EXACT_SYNONYM, LEXICAL_VARIANT, MORPHOLOGICAL_VARIANT, ABBREVIATION, ACRONYM, TECHNICAL_EQUIVALENT, ALIAS))
_WORD = re.compile(r"[^\W_][\w+#.]*(?:[-/][\w+#.]+)*[+#]*")


@dataclass(frozen=True)
class Sense:
    id: str
    label: str                                   # canonical form
    type: str                                    # semantic category, as in core.quality.taxonomy
    domain: str
    definition: str
    terms: Dict[str, Tuple[Tuple[str, str], ...]]  # language -> (term, how it stands to the meaning)
    links: Tuple[Tuple[str, str], ...] = ()
    cues: FrozenSet[str] = frozenset()
    name: bool = False                           # a proper name: one member of a class
    source: str = ""
    state: str = "LEXICAL_VERIFIED"

    def kind(self, term: str, language: str = "") -> str:
        low = term.lower()
        for code, terms in self.terms.items():
            if not language or code == language:
                for text, kind in terms:
                    if text.lower() == low:
                        return kind
        return ""

    def to_dict(self) -> Dict[str, Any]:
        return {"id": self.id, "label": self.label, "type": self.type, "domain": self.domain, "definition": self.definition,
                "terms": {k: [{"term": t, "relation": r, "relation_text": RELATION_TEXTS[r]} for t, r in v] for k, v in self.terms.items()},
                "links": [{"relation": r, "sense": s} for r, s in self.links], "cues": sorted(self.cues), "name": self.name,
                "source": self.source, "state": self.state}


@dataclass(frozen=True)
class Match:
    sense: Sense
    kind: str
    language: str
    term: str                                    # the entry it was found under


def read_sense(d: Dict[str, Any], source: str) -> Sense:
    return Sense(d["id"], d["label"], d["type"], d["domain"], d["definition"],
                 {k: tuple((t, r) for t, r in v) for k, v in d["terms"].items()}, tuple((r, s) for r, s in d.get("links", ())),
                 frozenset(d.get("cues", ())), bool(d.get("name")), d.get("source", source), d.get("state", "LEXICAL_VERIFIED"))


@lru_cache(maxsize=1)
def _base() -> Tuple[int, Tuple[Sense, ...]]:
    with open(os.path.join(DATA, "lexicon.json"), encoding="utf-8") as fh:
        data = json.load(fh)
    return data["version"], tuple(read_sense(d, data["source"]) for d in data["senses"])


#: Kinds of things known by their name: after "il programma", "Norvik" is the thing. "La pirateria Norvik" is not.
_WITH_NAMES = frozenset("""programma software applicazione app browser linguaggio libreria framework protocollo sistema distribuzione driver robot dispositivo servizio sito piattaforma gioco
videogioco fiume torrente città isola pianeta satellite azienda società ditta marca poeta poetessa scrittore scrittrice pittore pittrice scienziato scienziata matematico fisico filosofo inventore
astronomo re regina imperatore router modem antivirus editor farmaco vaccino medicinale console drone telefono smartphone tablet computer stampante processore microcontrollore romanzo film program application language library protocol system distribution device service site platform game river city island planet company poet writer painter scientist
mathematician physicist philosopher inventor king queen drug vaccine phone printer processor microcontroller novel movie""".split())


class SemanticLexicon:
    """Finds the meanings of a term. ``extra`` are the entries a person verified later."""

    def __init__(self, morphology: Optional[MorphologyEngine] = None, extra: Iterable[Sense] = ()) -> None:
        self.morphology = morphology or MorphologyEngine()
        number, senses = _base()
        self.senses: Dict[str, Sense] = {s.id: s for s in senses}
        added = list(extra)
        for s in added:
            self.senses[s.id] = s
        self.version = f"lexicon/{number}" + (f"+{len(added)}" if added else "")
        self._index: Dict[str, List[Match]] = {}
        self._names: Dict[str, List[Match]] = {}
        self._base_of = lru_cache(maxsize=50_000)(self._base_form)    # every group of words of every sentence asks for it
        self.longest = 1
        for s in self.senses.values():
            for language, terms in s.terms.items():
                for term, kind in terms:
                    match = Match(s, kind, language, term)
                    # an acronym has no other form: the basic one of "AI" would be the preposition "a"
                    for key in {term.lower(), term.lower() if kind in (ACRONYM, ABBREVIATION) else self.key(term, language)}:
                        self._index.setdefault(key, []).append(match)
                    self.longest = max(self.longest, len(term.split()))
                    if s.name:
                        self._names.setdefault(term, []).append(match)

    def key(self, term: str, language: str) -> str:
        """The term with every word in its basic form: "fogli elettronici" -> "foglio elettronico"."""
        return " ".join([self._base_of(word, language) for word in _WORD.findall(term.replace("’", "'").replace("'", "' "))])

    def _base_form(self, word: str, language: str) -> str:
        readings = [r for r in self.morphology.readings(word, language) if r.pos in ("NOUN", "ADJ", "ADP", "DET", "PROPN") and r.source != "guess"]
        noun = next((r for r in readings if r.pos == "NOUN"), readings[0] if readings else None)
        return noun.lemma.lower() if noun else word.lower()

    def find(self, term: str, language: str = "") -> List[Match]:
        """Every meaning listed for the term, the most direct first."""
        term = " ".join(term.split())
        found = list(self._index.get(term.lower(), ()))
        for code in (language,) if language else ("it", "en"):
            found += self._index.get(self.key(term, code), ())    # "Windows" is also the plural of "window"
        if not found and term[-1:] == "s" and term[:-1].isupper():
            return self.find(term[:-1], language)                  # "CPUs"
        same = [m for m in found if not language or m.language == language] or found
        if any(m.term == term for m in same) and all(m.kind in (ACRONYM, ABBREVIATION) for m in same):
            same = [m for m in same if m.term == term]             # "ml" is not "ML"
        low = term == term.lower()
        out, seen = [], set()
        for m in same:
            # "mela" is not Apple: a name is written with its capital
            if m.sense.name and low and m.term != term:
                continue
            if m.sense.id not in seen:
                seen.add(m.sense.id)
                out.append(m)
        return out

    def find_class(self, label: str) -> List[Match]:
        """The meanings of a class: "programma di foglio elettronico" is the foglio elettronico, which is a program."""
        found = self.find(label)
        head, joint, rest = next(((a, j, b) for j in (" di ", " per ", " of ", " for ") for a, _, b in [label.partition(j)] if b), (label, "", ""))
        if found or not joint:
            return found
        heads = {m.sense.id for m in self.find(head)}
        return [m for m in self.find(rest) if heads & {s.id for s in self.wider(m.sense.id)}]

    def name_in(self, label: str) -> str:
        """The name in "protocollo HTTP", "robot Vantor"; "" when the noun is something else: a "programma Python" is not Python."""
        words = label.split()
        at = next((i for i, w in enumerate(words) if w[:1].isupper()), 0)
        if not at or not all(w[:1].isupper() or w[:1].isdigit() for w in words[at:]):
            return ""
        noun, name = " ".join(words[:at]), " ".join(words[at:])
        if words[at - 1] in ("di", "of") and at > 1 and words[at - 2].lower() in ("città", "isola", "paese", "comune", "borgo", "villaggio", "city", "island", "town", "village"):
            return name                                              # "la città di Roma"
        if any(r.source == "closed" for code in ("it", "en") for r in self.morphology.readings(words[at - 1], code)):
            return ""                                                # "kernel di Linux", "sotto la PHP License"
        known = [m.sense for m in self.find(name)]
        if not known:                                                # "porta USB" is a kind of door, not USB; "monte Bianco" and "menu Modifica" are the whole name
            return "" if name.isupper() or _WITH_NAMES.isdisjoint(w.lower() for w in words[:at]) or any(self.morphology.known(words[at].lower(), code) for code in ("it", "en")) else name
        kinds = {m.sense.id for m in self.find(noun)}
        return name if any(kinds & {s.id, *(w.id for w in self.wider(s.id))} for s in known) else ""

    def is_name(self, word: str) -> bool:
        return word in self._names

    def type_of(self, label: str) -> Tuple[str, str]:
        """(type, how sure) when every meaning of the label agrees."""
        kinds = {m.sense.type for m in self.find(label)}
        return (kinds.pop(), "named") if len(kinds) == 1 else ("OTHER", "unknown")

    def linked(self, sense_id: str, relation: str) -> List[Sense]:
        sense = self.senses.get(sense_id)
        return [self.senses[x] for r, x in sense.links if r == relation and x in self.senses] if sense else []

    def wider(self, sense_id: str) -> List[Sense]:
        """Every broader meaning: Excel -> programma di foglio elettronico -> applicazione…"""
        out: List[Sense] = []
        todo = [sense_id]
        while todo:
            for s in self.linked(todo.pop(0), HYPERNYM):
                if s not in out:
                    out.append(s)
                    todo.append(s.id)
        return out


class SynonymEngine:
    """Do two terms mean the same? With the reason, and never by likeness."""

    def __init__(self, lexicon: SemanticLexicon) -> None:
        self.lexicon = lexicon

    def synonyms(self, term: str, language: str = "") -> List[Dict[str, Any]]:
        """The other terms of each meaning. Several meanings give several groups."""
        out = []
        for m in self.lexicon.find(term, language):
            others = [{"term": t, "language": code, "relation": k, "relation_text": RELATION_TEXTS[k]}
                      for code, terms in m.sense.terms.items() for t, k in terms if t.lower() != term.lower()]
            out.append({"sense": m.sense.id, "canonical": m.sense.label, "domain": m.sense.domain, "definition": m.sense.definition,
                        "relation": m.kind, "terms": others, "source": m.sense.source, "state": m.sense.state})
        return out

    def relation(self, a: str, b: str, language: str = "") -> Dict[str, Any]:
        """How ``a`` stands to ``b``."""
        def answer(kind: str, reason: str, sense: str = "") -> Dict[str, Any]:
            return {"a": a, "b": b, "relation": kind, "relation_text": RELATION_TEXTS[kind], "same_meaning": kind in SAME_MEANING,
                    "sense": sense, "reason": reason}

        left, right = self.lexicon.find(a, language), self.lexicon.find(b, language)
        if a.lower() != b.lower() and any(self.lexicon.key(a, code) == self.lexicon.key(b, code) for code in ((language,) if language else ("it", "en"))):
            return answer(MORPHOLOGICAL_VARIANT, "le due forme hanno la stessa forma base", left[0].sense.id if left else "")
        for x in left:
            for y in right:
                if x.sense.id != y.sense.id:
                    continue
                both = next(((ka, kb) for code in x.sense.terms for ka, kb in [(x.sense.kind(x.term, code), x.sense.kind(y.term, code))] if ka and kb), None)
                kinds = set(both or (x.kind, y.kind))
                if CONTEXTUAL_SYNONYM in kinds and a.lower() != b.lower():
                    return answer(CONTEXTUAL_SYNONYM, f"possono indicare entrambi «{x.sense.label}», ma uno dei due ha anche altri usi", x.sense.id)
                if both is None:
                    return answer(TECHNICAL_EQUIVALENT, f"termini di lingue diverse per «{x.sense.label}»", x.sense.id)
                kind = next((k for k in (ACRONYM, ABBREVIATION, LEXICAL_VARIANT, ALIAS, TECHNICAL_EQUIVALENT) if k in kinds), EXACT_SYNONYM)
                return answer(kind, f"la stessa voce del lessico: «{x.sense.label}»", x.sense.id)
        for x in left:
            for y in right:
                found = self._link(x.sense, y.sense)
                if found:
                    return answer(found, f"«{x.sense.label}» e «{y.sense.label}» sono due significati diversi e collegati", x.sense.id)
        shared = set(_WORD.findall(a.lower())) & set(_WORD.findall(b.lower()))
        return answer(UNRELATED, f"hanno in comune solo la parola «{sorted(shared)[0]}»: scriversi in modo simile non vuol dire significare la stessa cosa"
                      if shared else "il lessico non conosce legami fra i due termini")

    def _link(self, a: Sense, b: Sense) -> str:
        if b in self.lexicon.wider(a.id):
            return HYPERNYM
        if a in self.lexicon.wider(b.id):
            return HYPONYM
        for relation, back in ((PART_OF, HAS_PART), (HAS_PART, PART_OF), (RELATED_TERM, RELATED_TERM)):
            if b in self.lexicon.linked(a.id, relation) or a in self.lexicon.linked(b.id, back):
                return relation
        return ""


@dataclass
class NormalizedTerm:
    """What a term is called in the lexicon. The original is always kept."""

    original: str
    canonical: str
    relation: str = ""
    sense: str = ""
    reason: str = ""
    ambiguous: List[str] = field(default_factory=list)


class LexicalNormalizationEngine:
    def __init__(self, lexicon: SemanticLexicon) -> None:
        self.lexicon = lexicon

    def normalize(self, term: str, language: str = "", sense: str = "") -> NormalizedTerm:
        """The canonical form, when the meaning is one or has been chosen by the context."""
        found = self.lexicon.find(term, language)
        if sense:
            found = [m for m in found if m.sense.id == sense] or found
        if not found:
            return NormalizedTerm(term, term, reason="termine non presente nel lessico")
        if len(found) > 1:
            return NormalizedTerm(term, term, reason=f"{len(found)} significati possibili: decide il contesto", ambiguous=[m.sense.id for m in found])
        m = found[0]
        if m.kind == CONTEXTUAL_SYNONYM and not sense:
            return NormalizedTerm(term, term, m.kind, m.sense.id, f"può indicare «{m.sense.label}», ma non sempre")
        same = m.term.lower() == m.sense.label.lower()
        return NormalizedTerm(term, m.sense.label, m.kind, m.sense.id, "è già la forma del lessico" if same else f"{RELATION_TEXTS[m.kind]} di «{m.sense.label}»")


def longest_terms(words: Sequence[str], lemmas: Sequence[str], find: Callable[[str], List[Match]], longest: int) -> List[Tuple[int, int, List[Match]]]:
    """(first, last, meanings) of the terms in a sentence, the longest at every position."""
    out, i = [], 0
    while i < len(words):
        for size in range(min(longest, len(words) - i), 0, -1):
            if not all(any(c.isalnum() for c in w) for w in words[i:i + size]):
                continue                                          # a term does not cross a comma
            text = " ".join(words[i:i + size]).replace("' ", "'")
            found = find(text) or (find(" ".join(lemmas[i:i + size])) if size > 1 or lemmas[i] != words[i] else [])
            if found:
                out.append((i, i + size - 1, found))
                i += size
                break
        else:
            i += 1
    return out
