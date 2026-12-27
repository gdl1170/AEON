"""What the linguistic engines hand to each other, and what ALIE returns.

Plain data. Every position is a pair of offsets in the ORIGINAL text, so an
interpretation can always be traced to the exact words it comes from. An
interpretation is never evidence: ``core.quality`` decides what is reliable.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

SCHEMA = "linguistic-analysis/1"

# ── how a statement is made ──────────────────────────────────────────────────
FACT, PAST, IMPLICIT = "FACT", "PAST", "IMPLICIT"
NEGATED, POSSIBILITY, HYPOTHESIS, OBLIGATION = "NEGATED", "POSSIBILITY", "HYPOTHESIS", "OBLIGATION"
INTENTION, QUESTION, OPINION, CONDITION = "INTENTION", "QUESTION", "OPINION", "CONDITION"
INSTRUCTION, FUTURE = "INSTRUCTION", "FUTURE"
STATUSES = {
    FACT: "affermato come fatto", PAST: "affermato come valido nel passato",
    IMPLICIT: "detto senza verbo, con un inciso", NEGATED: "negato",
    POSSIBILITY: "possibile, non affermato", HYPOTHESIS: "ipotizzato",
    OBLIGATION: "obbligo o necessità", INTENTION: "intenzione", QUESTION: "domanda",
    OPINION: "opinione o affermazione attribuita a qualcuno", CONDITION: "condizione",
    INSTRUCTION: "istruzione a chi legge", FUTURE: "annunciato, non ancora avvenuto",
}
#: Only these may be proposed as knowledge.
ASSERTED = frozenset((FACT, IMPLICIT))

# ── what can go wrong with an interpretation ─────────────────────────────────
LOW_CONFIDENCE, AMBIGUOUS = "LOW_CONFIDENCE", "AMBIGUOUS"
INSUFFICIENT_CONTEXT, UNKNOWN_TERM = "INSUFFICIENT_CONTEXT", "UNKNOWN_TERM"
UNRESOLVED_REFERENCE, AMBIGUOUS_MEANING = "UNRESOLVED_REFERENCE", "AMBIGUOUS_MEANING"
CLEAR = "CLEAR"

#: Part-of-speech tags of Universal Dependencies, the open standard.
POS = ("NOUN", "PROPN", "VERB", "AUX", "ADJ", "ADV", "PRON", "DET", "ADP", "CCONJ", "SCONJ",
       "NUM", "PART", "INTJ", "SYM", "PUNCT", "X")


class Reading(NamedTuple):
    """One way to read a word on its own."""

    lemma: str
    pos: str
    gender: str = ""      # m, f or "" (either)
    number: str = ""      # s, p or ""
    person: str = ""      # 1, 2, 3
    mood: str = ""        # ind, sub, cnd, imp, inf, ger, part
    tense: str = ""       # pres, past, impf, fut
    weight: float = 1.0
    source: str = "rule"  # closed, lexicon, paradigm, rule, guess


@dataclass
class Token:
    i: int
    text: str
    start: int
    end: int
    norm: str
    language: str = ""
    pos: str = "X"
    lemma: str = ""
    gender: str = ""
    number: str = ""
    person: str = ""
    mood: str = ""
    tense: str = ""
    source: str = ""
    function: str = ""
    confidence: float = 0.0
    alternatives: Tuple[Tuple[str, str], ...] = ()
    clitic: str = ""

    def to_dict(self) -> Dict[str, Any]:
        out = {k: v for k, v in asdict(self).items() if v not in ("", (), None)}
        out["alternatives"] = [list(a) for a in self.alternatives]
        return out


@dataclass
class Phrase:
    """A group of words that work together: a name with what goes with it."""

    first: int                    # token index
    last: int                     # token index, included
    head: int
    label: str                    # as written, without the opening article
    preposition: str = ""         # lemma of the preposition that introduces it
    pronoun: bool = False
    determiner: str = ""
    refers_to: Optional[int] = None   # index of the phrase it stands for
    implicit: bool = False        # not written: understood from the verb
    within: str = ""              # "the owners of Norvik and Orvex lamps": the phrase it may belong to


@dataclass
class VerbGroup:
    first: int
    last: int
    head: int                     # the verb that carries the meaning
    lemma: str
    voice: str = "active"         # active, passive, impersonal, reflexive
    copula: bool = False
    negated: bool = False
    modal: str = ""               # POSSIBILITY, OBLIGATION, INTENTION or ""
    mood: str = "ind"
    tense: str = "pres"
    person: str = ""
    number: str = ""
    finite: bool = True
    aspect: str = ""              # progressive, perfect


@dataclass
class Proposition:
    """Who does what to whom, and how it is said."""

    id: str
    segment: int
    verb: str                     # lemma, with its preposition when it needs one
    subject: Optional[Phrase]
    object: Optional[Phrase]
    status: str = FACT
    negated: bool = False
    voice: str = "active"
    mood: str = "ind"
    tense: str = "pres"
    aspect: str = ""
    arguments: List[Tuple[str, Phrase]] = field(default_factory=list)
    condition: str = ""
    attributed_to: str = ""
    subject_whole: Optional[Phrase] = None   # "la bussola mostrata nell'immagine": the name with what narrows it
    object_whole: Optional[Phrase] = None
    problems: Tuple[Tuple[str, str], ...] = ()   # (code, reason) of what does not add up in the sentence
    explicit: bool = True
    clause: str = "main"          # main, relative, subordinate, apposition
    span: Tuple[int, int] = (0, 0)
    verb_span: Tuple[int, int] = (0, 0)


@dataclass
class ProposedRelation:
    """A relation in the controlled vocabulary. A proposal, never a fact."""

    subject: str
    predicate: str                # canonical name, "" when the vocabulary has none
    object: str
    status: str
    graph_predicate: str = ""     # the name the Knowledge Graph uses
    graph_swapped: bool = False
    proposition: str = ""
    evidence: str = ""
    span: Tuple[int, int] = (0, 0)
    explicit: bool = True
    confidence: Optional[float] = None   # how often this way of reading is right, None when not measured
    reason: str = ""
    negated: bool = False
    condition: str = ""           # "se il server è spento": it holds only then
    attributed_to: str = ""       # who says it, when it is not the text itself
    subject_determiner: str = ""  # "il", "uno": "un processo è…" defines, "il processo è…" may point at one
    object_determiner: str = ""
    subject_refers_to: str = ""   # the name a pronoun or "il software" stands for
    object_refers_to: str = ""
    way: str = ""                 # expression, copula, noun: how the predicate was found
    issues: List[Dict[str, str]] = field(default_factory=list)

    @property
    def asserted(self) -> bool:
        """Said as a plain fact, with nothing left open."""
        return self.status in ASSERTED and bool(self.predicate) and not self.condition and not self.issues

    def to_dict(self) -> Dict[str, Any]:
        return {**asdict(self), "span": list(self.span), "asserted": self.asserted}
