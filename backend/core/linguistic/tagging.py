"""Which reading of every word holds in its sentence.

The readings come from the morphology. The choice weighs what can follow what
(``data/transitions.json``, counted on AEON's own documents), how articles,
nouns, adjectives and participles agree, and how often a form was met as a noun
or as a verb. The same sentence always gets the same answer.
"""
from __future__ import annotations

import json
import math
import os
from functools import lru_cache
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from core.linguistic import english, italian
from core.linguistic.contracts import Reading, Token
from core.linguistic.morphology import DATA, MorphologyEngine
from core.linguistic.text import Piece

TAGGING_VERSION = "tagging/2"
_CLITICS = frozenset("mi ti si ci vi lo gli ne".split())
_RELATIVES = frozenset("che cui who whom which whose".split())
_NEGATIONS = frozenset(("non", "not"))
_WANT_SUBJUNCTIVE = frozenset("che se benché sebbene affinché affinchè qualora purché nonostante prima finché".split())
_OBJECTS = frozenset(("lo", "la", "li", "le"))                     # "lo stampa": printing it, not a print
_ARTICLES = frozenset("il lo la l' i gli le un uno una un' quel quello quella quell' the a an".split())
_ADJOINED = frozenset("relate base associate connect compare design intend locate dedicate link attach limit oppose entitle call".split())
_SAYING = frozenset("think believe say state claim know show suggest assume mean ensure note argue suppose hope find explain indicate".split())
_BARE = frozenset("di a da in su per con senza".split())            # "cartello di uscita": no participle follows a preposition
_HAVING = frozenset(("have", "has", "had"))
_HELPING = frozenset(("help", "helps", "helped"))
_HAVING_IT = frozenset("ho hai ha abbiamo avete hanno aveva avevano avevo avrà avranno abbia abbiano avere aver avendo".split())
_ORDINALS = frozenset("first second third fourth fifth sixth last".split())
_BEING = frozenset("is are was were be been è sono era erano sia essere".split())
_NAME_PARTICLES = frozenset("van von der den ten de bin al ben le la y".split())
IT_AUX = italian.AUXILIARIES | frozenset(italian.MODALS)
#: Pairs of classes never seen together still get this much.
_UNSEEN = -7.0
START, END = "<", ">"


@lru_cache(maxsize=1)
def _tables() -> Dict[str, Any]:
    try:
        with open(os.path.join(DATA, "transitions.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return {"transitions": {}, "shares": {}}


def word_class(r: Reading, language: str) -> str:
    """The class used to say what can follow what."""
    if r.pos in ("VERB", "AUX"):
        base = "AUX" if r.pos == "AUX" or language == "it" and r.lemma in IT_AUX else "V"
        if r.mood == "part":
            return base + "PART"
        return base + {"inf": "INF", "ger": "GER", "imp": "IMP"}.get(r.mood, "FIN")
    if r.pos == "ADP" and r.number:
        return "ADPDET"
    if r.pos == "PRON":
        return "REL" if r.lemma in _RELATIVES else "CLIT" if r.lemma in _CLITICS else "PRON"
    if r.lemma in _NEGATIONS:
        return "NEG"
    if r.pos == "PUNCT":
        return "COMMA" if r.lemma in (",", ";", ":") else "MARK"
    return r.pos


def _agree(a: Reading, b: Reading) -> Optional[bool]:
    """Do two words agree in gender and number? ``None`` when they say nothing."""
    if not (a.gender and b.gender) and not (a.number and b.number):
        return None
    return not (a.gender and b.gender and a.gender != b.gender or a.number and b.number and a.number != b.number)


_BEFORE_NOUN = ("DET", "ADPDET", "NUM", "ADJ")


def agreement(a: Reading, ca: str, b: Reading, cb: str, language: str) -> float:
    if ca in _BEFORE_NOUN and cb in ("NOUN", "ADJ", "VPART", "DET"):
        fits = _agree(a, b)
        return 0.0 if fits is None else 0.8 if fits else -4.0 if ca in ("DET", "ADPDET") else -2.0
    if language != "it":
        if ca == "AUXFIN" and a.lemma == "be" and cb == "NOUN" and b.source == "guess" and b.number != "p":
            return -1.5
        if ca in ("NOUN", "PRON", "PROPN") and cb in ("VFIN", "AUXFIN") and a.number and b.number:
            return 0.3 if a.number == b.number else -0.8
        if ca == "NOUN" and a.number == "p" and cb == "NOUN":
            return -1.2                                # "the provider handles maintenance": a plural seldom opens a compound
        return 0.0
    if ca == "NOUN" and cb in ("ADJ", "VPART"):
        fits = _agree(a, b)
        return 0.0 if fits is None else 1.2 if fits and cb == "ADJ" else 0.6 if fits else -2.5
    if ca == "AUXFIN" and a.lemma == "essere" and cb == "NOUN" and b.number == "s":
        return -1.5                                    # "è nota": without an article it is rather an adjective
    if ca in ("AUXFIN", "AUXPART") and a.lemma == "essere" and cb in ("VPART", "ADJ", "AUXPART") and a.number and b.number:
        return 0.3 if a.number == b.number else -2.5
    if ca in ("NOUN", "PROPN", "PRON") and cb in ("VFIN", "AUXFIN") and b.person:
        number = a.number or ("s" if ca == "PROPN" else "")
        if b.person != "3":
            return -1.2
        return 0.0 if not number else 0.3 if number == b.number else -0.8
    return 0.0


#: What a name joined to it becomes: "Linux-based virtual machines", "a Java-like syntax".
_MADE_ADJECTIVE = frozenset("based like oriented specific compatible driven enabled aware free friendly style only related powered hosted".split())


class Tagger:
    """``is_name(word)`` tells whether the lexicon or the sources know a word as a name."""

    def __init__(self, morphology: MorphologyEngine, is_name: Optional[Callable[[str], bool]] = None,
                 tables: Optional[Dict[str, Any]] = None) -> None:
        self.morphology = morphology
        self._is_name = is_name or (lambda word: False)
        tables = tables or _tables()
        self._next = {lang: {tuple(k.split(" ")): v for k, v in t.items()} for lang, t in tables["transitions"].items()}
        self._shares = tables["shares"]

    # candidates ------------------------------------------------------------------
    def candidates(self, pieces: Sequence[Piece], i: int, language: str, foreign: str = "") -> List[Tuple[Reading, str, float]]:
        form = pieces[i].norm
        if form[:1].isupper() and not form.isupper():
            foreign = ""                               # a name is not translated
        readings = list(self.morphology.readings(form, foreign or language))
        if foreign and foreign != language:
            # A foreign word inside a sentence is a name of something, seldom a verb.
            nouns = [r for r in readings if r.pos in ("NOUN", "ADJ")] or [Reading(form.lower(), "NOUN", source="guess", weight=0.4)]
            readings = [r._replace(gender="", number="" if language == "it" else r.number) for r in nouns]
        before = pieces[i - 1].norm.lower() if i else ""
        # "la chiude", "lo distribuisce", "le inviano": a third person is not a noun, and what comes before it is a pronoun
        acted = language == "it" and form.endswith(("a", "e", "ano", "ono")) and all(r.mood not in ("inf", "part") for r in readings)
        if readings and not acted and all(r.pos == "VERB" for r in readings) and form[:1].islower() and (
                before in _ARTICLES and (language, before) != ("it", "a") or language == "it" and before in _BARE and all(r.mood == "part" for r in readings) or language == "it" and before not in ("a", "da", "di", "in", "su") and any(r.pos == "ADP" and r.number for r in self.morphology.readings(before, "it"))):
            verb = readings[0]                         # "l'inoltro", "i risvolti", "the parsing": a verb made into a noun
            readings.append(Reading(verb.lemma if verb.mood == "inf" else form.lower(), "NOUN", verb.gender or {"o": "m", "a": "f"}.get(form[-1:], ""),
                                    verb.number if verb.mood == "part" else "s", source="paradigm", weight=0.7))
        if language == "en" and i + 1 < len(pieces) and pieces[i + 1].norm in ("to", "on", "by", "with", "for", "in", "as") and before not in _BEING:
            if any(r.lemma in _ADJOINED and r.mood == "part" for r in readings):
                readings = [r for r in readings if r.mood != "ind"]     # "traffic related to…", "a system based on…"
        after = pieces[i + 1].norm.lower() if i + 1 < len(pieces) else ""
        if language == "it" and form.lower() in ("dato", "visto", "posto") and after == "che":
            readings = [Reading(form.lower(), "SCONJ", source="closed")]             # "affidabile dato che consente…"
        if language == "en" and form.lower() == "case" and before == "in" and after not in ("of", ",", "."):
            readings = [Reading("if", "SCONJ", source="closed")]                     # "keep a copy in case a storm causes a failure"
        if language == "it" and before in _HAVING_IT and form.islower() and any(r.mood == "part" for r in readings) and all(r.source == "guess" for r in readings):
            readings = [r for r in readings if r.mood == "part"]                     # "ha srotolato 40 metri": a verb the dictionary does not have
        acts = [r for r in readings if r.pos == "VERB" and r.mood == "inf"]
        if language == "en" and form.islower() and before == "to" and after == "that" and acts:
            readings = acts                                                          # "to signal that a website is…"
        if language == "en" and before in _HELPING and acts and not any(r.pos == "NOUN" for r in readings):
            readings = acts                                                          # "the filter helps prevent errors"
        two = pieces[i - 2].norm.lower() if i > 1 else ""
        if language == "en" and form.islower() and before in ("that", "which", "who") and acts and any(r.pos == "NOUN" and r.number == "p" for r in self.morphology.readings(two, language)):
            readings = [r for r in readings if r.pos != "NOUN"]                      # "foundations that guide projects"
        if language == "en" and before in _HAVING and form.islower() and any(r.mood == "part" for r in readings):
            readings = [r for r in readings if r.mood not in ("ind", "inf")]     # "have found": not "to found"
        if before in _BEING and form.islower() and readings and all(r.source == "guess" and r.pos == "NOUN" for r in readings):
            readings.append(Reading(form, "ADJ", source="guess", weight=0.6))    # "is nonexistent"
        out = [(r, word_class(r, language), self._prior(form, r, language)) for r in readings]
        if form[:1].isalpha() and form != form.lower():
            out = self._capital(pieces, i, form, out, language)
        return out or [(Reading(form, "X", source="guess"), "X", 0.0)]

    def _prior(self, form: str, r: Reading, language: str) -> float:
        score = math.log(max(r.weight, 0.01))
        if r.pos in ("NOUN", "VERB", "ADJ", "ADV", "AUX"):
            shares = self._shares.get(language, {}).get(form.lower())
            if shares:
                key = {"NOUN": "N", "VERB": "V", "AUX": "V", "ADJ": "A", "ADV": "R"}[r.pos]
                score += math.log(max(shares.get(key, 0), 3) / 100.0)
        if r.pos in ("VERB", "AUX"):
            if r.person in ("1", "2") and language == "it":
                score -= 3.0 if r.person == "1" and r.number == "s" else 1.5     # a book seldom says "io detto", "io uso"
            if r.mood == "sub":
                score -= 0.8
            elif r.mood == "imp":
                score -= 1.2
            elif r.mood == "part" and language == "it":
                score -= 0.7
            elif language == "en" and r.mood == "ind" and r.tense == "past" and form.endswith("ed"):
                score -= 0.8                           # "supports extended features": a book speaks in the present
        return score

    def _capital(self, pieces: Sequence[Piece], i: int, form: str, out: List[Tuple[Reading, str, float]],
                 language: str) -> List[Tuple[Reading, str, float]]:
        first = i == 0 or i < 3 and not any(p.norm[:1].isalpha() for p in pieces[:i]) or pieces[i - 1].norm in (":", "•", "—", "–")
        if language == "en" and form.rpartition("-")[2] in _MADE_ADJECTIVE:
            return [(Reading(form, "ADJ", source="paradigm"), "ADJ", 0.0)]
        acronym = sum(c.isupper() for c in form) > 1 and form.rstrip("s").isupper()     # not "Is", not "L'"
        known = [c for c in out if c[0].source not in ("guess", "prefix")]
        closed = [c for c in known if c[0].source == "closed" or c[0].pos == "AUX"]
        nextcap = i + 1 < len(pieces) and pieces[i + 1].norm[:1].isupper()
        name = Reading(form, "PROPN", source="lexicon" if self._is_name(form) else "guess")
        if acronym:
            lemma = form[:-1] if form.endswith("s") and form[:-1].isupper() else form
            plain = [(r._replace(lemma=lemma), c, 0.0) for r, c, _ in out if r.pos == "NOUN"][:1] or [(Reading(lemma, "NOUN", source="guess"), "NOUN", 0.0)]
            return plain + [(name._replace(lemma=form), "PROPN", 0.0)] + (closed if len(form) < 3 else [])
        if not known or not form[1:].islower() and len(form.rstrip("'")) > 1:   # Mozilla, LibreOffice, macOS; not "L'"
            return [(name, "PROPN", 0.0)]
        if first:
            verb = any(r.pos in ("VERB", "AUX") and r.person in ("1", "2") for r, _, _ in out)
            nextverb = i + 1 < len(pieces) and any(r.pos in ("VERB", "AUX") for r in self.morphology.readings(pieces[i + 1].norm, language))
            cost = (1.0 if nextverb else -0.5) if self._is_name(form) else -1.5 if nextcap and not closed and not verb else -6.0
            return out + [(name, "PROPN", cost)]
        if closed and not self._is_name(form):
            return out + [(name, "PROPN", -8.0 if form.lower() in _ARTICLES else -3.0)]
        return [(name, "PROPN", 0.0)] + [(r, c, s - 5.0) for r, c, s in out]

    #: What a clause without a finite verb costs.
    NO_VERB = -5.0

    @staticmethod
    def _owed(owed: int, r: Reading, cls: str) -> int:
        if cls in ("VFIN", "AUXFIN", "VIMP", "AUXIMP"):
            return max(owed - 1, 0)
        if cls == "REL" or cls == "SCONJ" and r.lemma not in ("than", "as", "come", "anziché"):
            return min(owed + 1, 2)
        return owed

    # choice ------------------------------------------------------------------------
    def tag(self, pieces: Sequence[Piece], language: str, foreign: Optional[Dict[int, str]] = None, offset: int = 0) -> List[Token]:
        foreign = foreign or {}
        table = self._next.get(language, {})
        columns = [self.candidates(pieces, i, language, foreign.get(i, "")) for i in range(len(pieces))]
        tokens: List[Token] = []
        if not columns:
            return tokens
        # A sentence, and every clause a conjunction or "che" opens in it, owes a
        # finite verb: ``owed`` counts them, up to two.
        hoped = next((n for n, p in enumerate(pieces) if p.norm.lower() in _WANT_SUBJUNCTIVE), len(pieces))
        owes = 1 if pieces[-1].norm[:1] in (".", "?", "!", "…") or len(pieces) > 9 else 0
        best: List[List[Dict[int, Tuple[float, int, int]]]] = []
        for i, column in enumerate(columns):
            row: List[Dict[int, Tuple[float, int, int]]] = []
            for reading, cls, prior in column:
                cell: Dict[int, Tuple[float, int, int]] = {}
                if i == 0:
                    if language == "en" and reading.mood == "ind" and reading.tense == "past":
                        prior -= 5.0                   # "Encrypted websites…": nobody opens a sentence with a past tense
                    cell[self._owed(owes, reading, cls)] = (prior + table.get((START, cls), _UNSEEN), -1, 0)
                else:
                    if reading.mood == "sub" and i > hoped:
                        prior += 2.0                   # "si ipotizza che Windows supporti…"
                    for j, (previous, pcls, _) in enumerate(columns[i - 1]):
                        step = table.get((pcls, cls), _UNSEEN) + agreement(previous, pcls, reading, cls, language) + prior
                        for owed, (score, _, _) in best[i - 1][j].items():
                            now = self._owed(owed, reading, cls)
                            total = score + step
                            if now not in cell or total > cell[now][0]:
                                cell[now] = (total, j, owed)
                row.append(cell)
            best.append(row)
        final = [(score + table.get((c[1], END), _UNSEEN) + self.NO_VERB * owed, -k, -owed)
                 for k, (cell, c) in enumerate(zip(best[-1], columns[-1])) for owed, (score, _, _) in cell.items()]
        _, k, owed = max(final)
        k, owed = -k, -owed
        chosen = []
        for i in range(len(columns) - 1, -1, -1):
            chosen.append((i, k))
            _, k, owed = best[i][k][owed]
        for i, k in reversed(chosen):
            reading = columns[i][k][0]
            scores = sorted((max(v[0] for v in cell.values()) for cell in best[i]), reverse=True)
            others = tuple(dict.fromkeys((r.lemma, r.pos) for n, (r, _, _) in enumerate(columns[i]) if n != k and (r.lemma, r.pos) != (reading.lemma, reading.pos)))
            tokens.append(Token(offset + i, pieces[i].text, pieces[i].start, pieces[i].end, pieces[i].norm, foreign.get(i, language),
                                reading.pos, reading.lemma, reading.gender, reading.number, reading.person, reading.mood, reading.tense,
                                reading.source, confidence=round(scores[0] - scores[1], 2) if len(scores) > 1 else 9.0, alternatives=others[:4]))
        self._settle(tokens, language)
        return tokens

    def _settle(self, tokens: List[Token], language: str) -> None:
        """What depends on more than the word before: auxiliaries, "che", partitives."""
        for a, t, b in zip(tokens, tokens[1:], tokens[2:]):
            if a.pos == b.pos == "PROPN" and (t.norm in _NAME_PARTICLES or language == "it" and t.norm in ("and", "of", "the", "for", "&")):
                t.pos, t.lemma = "PROPN", t.norm                          # Guido van Rossum, Romeo and Juliet
        if language == "en":
            self._led(tokens)
        if language == "en" and len(tokens) > 3 and tokens[-1].norm == "?":
            self._asked(tokens)
        for n, t in enumerate(tokens):
            following = [u for u in tokens[n + 1:n + 6]]
            if t.pos == "ADJ" and (t.source == "guess" or any(r.pos == "NOUN" and r.source != "guess" for r in self.morphology.readings(t.norm, language))) and n and (tokens[n - 1].pos == "DET" or tokens[n - 1].pos == "ADP" and tokens[n - 1].number or tokens[n - 1].pos == "VERB") and not (
                    following and following[0].pos in ("NOUN", "PROPN", "ADJ", "NUM", "VERB")):
                t.pos = "NOUN"                             # alone after its article: "le telemetrie", "una variabile"
            if t.pos in ("VERB", "AUX"):
                self._auxiliary(t, n, tokens, following, language)
            if language == "it":
                self._italian(t, n, tokens, following)
            else:
                self._english(t, n, tokens, following)

    def _led(self, tokens: List[Token]) -> None:
        """"may not support it": after a modal comes a verb. "Experts think that…": "that" opens what they think."""
        for n, t in enumerate(tokens[:-1]):
            k = n + 1
            while k < len(tokens) - 1 and tokens[k].pos in ("ADV", "PART") and tokens[k].lemma != "to":
                k += 1
            u = tokens[k]
            verb = next((r for r in self.morphology.readings(u.norm, "en") if r.pos == "VERB" and r.mood == "inf"), None)
            if t.lemma in english.MODALS and t.pos in ("AUX", "VERB") and u.pos in ("NOUN", "ADJ") and verb and tokens[k + 1 if k + 1 < len(tokens) else k].pos in ("DET", "PROPN", "NOUN", "ADJ", "ADP", "PRON", "PUNCT"):
                u.pos, u.lemma, u.mood, u.tense, u.person, u.number, t.pos = "VERB", verb.lemma, "inf", "pres", "", "", "AUX"
            if t.pos == "VERB" and t.lemma in _SAYING and tokens[n + 1].norm == "that" and tokens[n + 1].pos == "DET" and any(x.pos in ("VERB", "AUX") and x.mood == "ind" for x in tokens[n + 2:]):
                tokens[n + 1].pos = "SCONJ"

    def _asked(self, tokens: List[Token]) -> None:
        """"Does Windows support it?": after "does" and the subject comes a verb, not a noun."""
        at = next((n for n, t in enumerate(tokens[:3]) if t.lemma in ("do",) or t.lemma in english.MODALS), None)
        if at is None or any(t.pos == "VERB" for t in tokens[at + 1:]):
            return
        for n in range(at + 2, len(tokens) - 1):
            t = tokens[n]
            verb = next((r for r in self.morphology.readings(t.norm, "en") if r.pos == "VERB" and r.mood == "inf"), None)
            if verb and tokens[n - 1].pos in ("NOUN", "PROPN", "PRON") and tokens[n + 1].pos in ("DET", "PRON", "ADP", "PUNCT", "NOUN", "PROPN", "ADJ", "NUM"):
                t.pos, t.lemma, t.mood, t.tense, t.person, t.number = "VERB", verb.lemma, "inf", "pres", "", ""
                return

    @staticmethod
    def _next_verb(following: Sequence[Token]) -> Optional[Token]:
        for u in following:
            if u.pos in ("VERB", "AUX"):
                return u
            if u.pos not in ("ADV", "PART") and not (u.pos == "PRON" and u.lemma in _CLITICS):
                return None
        return None

    def _auxiliary(self, t: Token, n: int, tokens: List[Token], following: Sequence[Token], language: str) -> None:
        verb = self._next_verb(following)
        if language == "it":
            if t.lemma == "stare" and t.mood == "part" and any(u.lemma == "essere" for u in tokens[max(0, n - 2):n]):
                t.lemma = "essere"
            if t.lemma == "essere":
                there = n and tokens[n - 1].norm.lower() in ("ci", "c'", "vi", "v'")
                t.pos = "VERB" if there and not (verb and verb.mood == "part") else "AUX"
            elif t.lemma == "avere":
                t.pos = "AUX" if verb and verb.mood == "part" and t.mood != "part" else "VERB"
            elif t.lemma in italian.MODALS:
                t.pos = "AUX" if verb and verb.mood == "inf" else "VERB"
            elif t.lemma == "venire" and following and following[0].pos == "ADJ" and any(r.mood == "part" for r in self.morphology.readings(following[0].norm, "it")):
                part = next(r for r in self.morphology.readings(following[0].norm, "it") if r.mood == "part")
                following[0].pos, following[0].lemma, following[0].mood, following[0].tense, t.pos = "VERB", part.lemma, "part", "past", "AUX"
            elif t.lemma in ("venire", "andare"):
                t.pos = "AUX" if verb and verb.mood == "part" and following and following[0] is verb and verb.lemma not in italian.WITH_ESSERE else "VERB"
            elif t.lemma == "stare":
                t.pos = "AUX" if verb and verb.mood == "ger" else "VERB"
            return
        if t.lemma == "be":
            t.pos = "VERB" if n and tokens[n - 1].norm.lower() == "there" else "AUX"
        elif t.lemma == "have" and t.mood != "ger":
            t.pos = "AUX" if verb and verb.mood == "part" else "VERB"
        elif t.lemma == "do":
            question = n == 0 or tokens[n - 1].pos in ("ADV", "PRON", "SCONJ") and tokens[n - 1].norm.lower() in ("how", "what", "why", "where", "when", "which")
            inverted = question and any(u.pos == "VERB" and (u.mood == "inf" or u.number == "p") for u in following)
            t.pos = "AUX" if verb or inverted else "VERB"
            if verb and verb.mood == "ind" and verb.tense == "pres" or t.pos == "AUX" and verb:
                verb.mood, verb.person, verb.number = "inf", "", ""

    @staticmethod
    def _after_to(before: Sequence[Token]) -> bool:
        """Does "and" join this verb to an infinitive said before?"""
        k = len(before) - 1
        while k >= 0 and before[k].pos == "ADV":
            k -= 1
        if k < 1 or before[k].pos != "CCONJ":
            return False
        for u in reversed(before[max(0, k - 8):k]):
            if u.pos in ("VERB", "AUX"):
                return u.mood == "inf"
            if u.pos in ("PUNCT", "SCONJ"):
                return False
        return False

    def _italian(self, t: Token, n: int, tokens: List[Token], following: Sequence[Token]) -> None:
        before = tokens[n - 1] if n else None
        low = t.norm.lower()
        if t.pos == "ADJ" and following and following[0].lemma == "da" and before is not None:
            participle = next((r for r in self.morphology.readings(low, "it") if r.mood == "part"), None)
            if participle and (before.lemma in ("essere", "venire") or before.pos in ("CCONJ", "ADV", "NOUN", "PROPN")):
                t.pos, t.lemma, t.mood, t.tense = "VERB", participle.lemma, "part", "past"
        if t.pos == "NOUN" and before is not None and before.pos == "NOUN" and following and following[0].pos == "ADP" and following[0].lemma in ("in", "da", "con", "per"):
            participle = next((r for r in self.morphology.readings(low, "it") if r.mood == "part" and r.source != "guess"), None)
            if participle and (participle.gender, participle.number) == (before.gender, before.number):
                t.pos, t.lemma, t.mood, t.tense = "VERB", participle.lemma, "part", "past"     # "applicazioni scritte in Java"
        if t.pos == "NOUN" and before is not None and before.lemma in ("e", "o") and n > 1 and tokens[n - 2].pos == "ADJ" and not (
                following and following[0].pos in ("VERB", "AUX", "ADJ") and not (n > 3 and tokens[n - 3].pos == "NOUN" and tokens[n - 4].pos == "DET")):      # "i sistemi idraulici e pneumatici generano": a second noun would have its article
            quality = next((r for r in self.morphology.readings(low, "it") if r.pos == "ADJ" and r.source != "guess" and (not r.number or r.number == tokens[n - 2].number)), None)
            if quality:                                  # "più efficiente e veloce"
                t.pos, t.lemma, t.gender, t.number = "ADJ", quality.lemma, quality.gender, quality.number
        if t.pos == "NOUN" and before is not None and before.lemma == "avere" and following and following[0].pos == "DET":
            participle = next((r for r in self.morphology.readings(low, "it") if r.mood == "part" and r.source != "guess"), None)
            if participle:                               # "ha percorso un arco"
                t.pos, t.lemma, t.mood, t.tense, before.pos = "VERB", participle.lemma, "part", "past", "AUX"
        if t.pos == "NOUN" and before is not None and before.pos == "NOUN" and before.number == t.number and low != "stato":
            participle = next((r for r in self.morphology.readings(low, "it") if r.mood == "part" and r.source != "guess" and r.gender == before.gender and r.number == t.number), None)
            if participle:                               # "molti dei sistemi impiegati": used, not employees
                t.pos, t.lemma, t.mood, t.tense = "VERB", participle.lemma, "part", "past"
        if t.pos == "NOUN" and n > 1 and before is not None and before.lemma == "e" and tokens[n - 2].pos == "VERB" and tokens[n - 2].mood == "ind" and following and following[0].pos == "DET":
            action = next((r for r in self.morphology.readings(low, "it") if r.pos == "VERB" and r.mood == "ind" and r.source != "guess" and r.person == tokens[n - 2].person and r.number == tokens[n - 2].number), None)
            if action:                                   # "controlla e sistema il contatore"
                t.pos, t.lemma, t.mood, t.tense, t.person, t.gender = "VERB", action.lemma, "ind", action.tense, action.person, ""
        if low in _OBJECTS and t.pos == "DET" and before is not None and before.pos == "CCONJ" and following and following[0].pos == "NOUN":
            told = next((u for u in reversed(tokens[:n]) if u.pos in ("VERB", "AUX") and u.mood == "ind"), None)
            thing = next((u for u in reversed(tokens[:n - 1]) if u.pos in ("NOUN", "PROPN")), None)
            action = next((r for r in self.morphology.readings(following[0].norm.lower(), "it") if r.pos == "VERB" and r.mood == "ind" and told is not None
                           and (r.person, r.number, r.tense) == (told.person, told.number, told.tense)), None)
            ends = len(following) < 2 or following[1].pos in ("PUNCT", "ADV", "CCONJ", "SCONJ") or following[1].pos == "ADP" and following[1].lemma != "di"
            if action and thing is not None and thing.number in ("", t.number) and thing.gender in ("", t.gender) and ends:      # "apre il file e lo stampa"
                t.pos, t.lemma, v = "PRON", "lo", following[0]
                v.pos, v.lemma, v.mood, v.tense, v.person, v.number, v.gender = "VERB", action.lemma, "ind", action.tense, action.person, action.number, ""
        if low == "verso" and t.pos != "ADP" and following and following[0].pos in ("DET", "PROPN", "PRON") and (before is None or before.pos not in ("DET", "ADJ", "NUM")):
            t.pos, t.lemma, t.gender, t.number = "ADP", "verso", "", ""      # "dal rifugio A verso il rifugio B"
        if low in ("dentro", "sotto", "sopra", "dietro") and t.pos == "ADV" and following and (following[0].pos in ("DET", "NOUN", "PROPN") or following[0].norm in ("“", "«", '"')):
            t.pos = "ADP"
        said = next((u for u in reversed(tokens[:n]) if u.pos != "ADV"), None)
        if t.pos in ("NOUN", "DET") and said is not None and said.pos == "AUX" and said.lemma == "essere":
            participle = next((r for r in self.morphology.readings(low, "it") if r.mood == "part" and r.source != "guess"), None)
            if low == "proprio":
                t.pos = "ADV"
            elif participle and t.pos == "NOUN":        # "l'elemento è contenuto", "mi sono resa conto"
                t.pos, t.lemma, t.mood, t.tense, t.gender, t.number = "VERB", participle.lemma, "part", "past", participle.gender, participle.number
        elif t.pos == "NOUN" and before is not None and before.pos in ("NOUN", "PROPN") and following and following[0].lemma == "da":
            participle = next((r for r in self.morphology.readings(low, "it") if r.mood == "part" and r.source != "guess"), None)
            if participle and (not before.number or not participle.number or before.number == participle.number):   # "nomi formati da due parole"
                t.pos, t.lemma, t.mood, t.tense, t.gender, t.number = "VERB", participle.lemma, "part", "past", participle.gender, participle.number
        elif low == "sono" and t.pos == "AUX" and before is not None and before.norm.lower() in ("mi", "io"):
            t.person, t.number = "1", "s"
        if low == "che":
            head = next((u for u in reversed(tokens[:n]) if u.pos != "PUNCT"), None)
            after = following[0] if following else None
            if head is None:
                return
            if head.pos in ("NOUN", "PROPN", "PRON", "ADJ", "NUM") or head.pos == "VERB" and head.mood == "part" and head.gender:
                said = tokens[n - 2] if n > 1 else None       # "è necessario che…" introduces a clause, "istruzioni in binario che…" does not
                judged = head.pos == "ADJ" and (said is None or said.pos in ("AUX", "VERB", "ADV", "PUNCT"))
                verb_next = after is not None and (after.pos in ("VERB", "AUX", "ADV") or after.pos == "PRON" and after.lemma in _CLITICS | {"si"})
                t.pos, t.lemma = ("PRON", "che") if verb_next or not judged else ("SCONJ", "che")
                if head.norm.lower() in ("modo", "fatto", "maniera", "condizione", "caso", "idea", "possibile", "necessario", "vero", "importante",
                                         "probabile", "evidente", "chiaro", "ovvio", "noto", "certo", "sicuro"):
                    t.pos = "SCONJ"
            elif head.pos in ("VERB", "AUX", "ADV", "SCONJ"):
                t.pos = "SCONJ"
        elif low in ("del", "dello", "della", "dei", "degli", "delle") and before is not None:
            # "contiene dei programmi" is a partitive, "l'invio dei programmi" is not
            partitive = before.pos in ("VERB", "ADP", "CCONJ") and before.mood != "part" or before.pos == "PUNCT" and before.norm == ":"
            t.pos = "DET" if partitive and t.number == "p" else "ADP"
            t.lemma = "di"
        elif low in ("sia",) and t.pos == "CCONJ" and not any(u.norm.lower() in ("sia", "che") for u in tokens[n + 1:]) and not any(
                u.norm.lower() == "sia" for u in tokens[:n]):
            t.pos, t.lemma, t.mood, t.tense, t.person, t.number = "AUX", "essere", "sub", "pres", "3", "s"

    def _english(self, t: Token, n: int, tokens: List[Token], following: Sequence[Token]) -> None:
        low = t.norm.lower()
        before = tokens[n - 1] if n else None
        after = following[0] if following else None
        if low == "second" and t.pos == "NOUN" and after is not None and (after.pos in ("NOUN", "ADJ") or after.pos == "CCONJ" and len(following) > 1 and following[1].lemma in _ORDINALS):
            t.pos = "ADJ"
        if t.pos == "VERB" and t.mood == "ind" and t.tense == "past" and before is not None and before.pos == "ADV":
            helper = next((u for u in reversed(tokens[:n]) if u.pos != "ADV"), t)
            if helper.lemma in ("be", "have") and any(r.mood == "part" for r in self.morphology.readings(low, "en")):
                t.mood, t.person, t.number, helper.pos = "part", "", "", "AUX"      # "is also used", "has recently changed"
        if low == "'s" and before is not None and before.norm.lower() == "let" and not (n > 1 and after is not None and after.pos == "PROPN"):      # "Let's Encrypt" is a name
            t.pos, t.lemma = "PRON", "us"
        if low == "to":
            t.pos = "PART" if after is not None and after.pos in ("VERB", "AUX") and after.mood in ("inf", "ind") else "ADP"
            if t.pos == "PART" and after is not None and after.pos in ("VERB", "AUX"):
                after.mood, after.person, after.number = "inf", "", ""
        elif t.pos in ("NOUN", "ADJ") and t.norm.islower() and before is not None and before.lemma == "to" and after is not None and after.norm.lower() in ("the", "a", "an"):
            t.pos, t.lemma, t.mood, t.tense, t.number, before.pos = "VERB", low, "inf", "pres", "", "PART"      # "to center the first div"
        elif low == "subject" and after is not None and after.norm.lower() == "to" and next((u for u in reversed(tokens[:n]) if u.pos != "ADV"), t).lemma == "be":
            t.pos = "ADJ"                                 # "changes are still subject to the copyleft"
        elif t.pos == "VERB" and t.tense == "past" and t.lemma in ("call", "name", "term", "label") and before is not None and before.pos in ("NOUN", "PROPN") and after is not None and (
                after.pos in ("NOUN", "PROPN", "X") or after.norm in ("“", '"')) and any(u.pos in ("VERB", "AUX") for u in tokens[:n]):
            t.mood = "part"                               # "uses an engine called Gecko"
        elif low == "which" and before is not None and (before.pos in ("ADP", "NOUN", "PROPN") or before.norm == ","):
            t.pos = "PRON"
        elif t.pos == "VERB" and t.mood == "ger" and before is not None and (after is not None and (
                before.pos == "DET" and after.pos in ("ADP", "PUNCT", "CCONJ") or before.pos in ("NOUN", "ADJ", "PUNCT", "CCONJ") and before.norm != "," and after.pos == "AUX"
                or n == 0 and after.pos == "AUX") or before.pos == "NOUN" and (after is None or after.pos in ("PUNCT", "CCONJ")) and n > 1 and tokens[n - 2].pos in ("ADP", "VERB", "CCONJ", "PUNCT")):
            t.pos, t.lemma, t.mood, t.tense, t.number = "NOUN", low, "", "", "s"      # "the passing of…", "packet filtering is…", "for river fishing."
        elif low == "that" and before is not None:
            if before.pos in ("NOUN", "PROPN") or before.norm.lower() in ("everything", "something", "anything", "nothing", "all", "one", "those"):
                t.pos = "PRON" if after is not None and after.pos in ("VERB", "AUX", "ADV", "PRON", "DET", "NOUN", "PROPN") else t.pos
                if before.norm.lower() in ("fact", "idea", "assumption", "hypothesis", "belief", "claim"):
                    t.pos = "SCONJ"
            elif before.pos in ("VERB", "AUX", "ADJ", "ADV") and after is not None and after.pos not in ("NOUN", "PUNCT"):
                t.pos = "SCONJ"
        elif n == 0 and t.pos == "VERB" and t.tense == "past" and low.endswith("ed") and after is not None and after.pos == "NOUN":
            t.pos, t.lemma, t.mood, t.tense = "ADJ", low, "", ""      # "Hosted services require…"
        elif t.pos == "VERB" and t.mood == "ind" and t.tense == "past" and after is not None and after.pos == "NOUN" and before is not None and (
                before.pos in ("ADP", "DET", "ADJ") or before.pos == "CCONJ" and n > 1 and tokens[n - 2].pos == "ADJ"
                or before.norm.lower().endswith("ly") and n > 1 and tokens[n - 2].pos in ("ADP", "DET")):      # "through poorly locked doors"
            if any(r.mood == "part" for r in self.morphology.readings(low, "en")):
                t.mood = "part"                         # "transparent and shielded transactions"
        elif t.pos == "VERB" and t.mood == "ind" and t.tense == "pres" and t.number == "p" and self._after_to(tokens[:n]):
            t.mood, t.person, t.number = "inf", "", ""     # "to wash and quickly dry the plates"
        elif t.pos == "VERB" and before is not None and before.pos == "AUX" and before.lemma in english.MODALS and t.mood == "ind":
            t.mood, t.person, t.number = "inf", "", ""
        elif t.pos == "VERB" and t.mood == "ind" and t.tense == "past" and after is not None and after.pos == "ADP" and before is not None and before.pos in (
                "NOUN", "PROPN", "ADJ"):
            # "a language developed by…", "the files stored in…": the sentence already has its verb
            told = next((u for u in reversed(tokens[:n]) if u.pos in ("VERB", "AUX", "CCONJ", "SCONJ") or u.norm in (",", ";") or u.lemma in _RELATIVES), None)
            participle = any(r.mood == "part" for r in self.morphology.readings(low, "en"))
            if participle and (after.lemma == "by" or told is not None and told.pos in ("VERB", "AUX") and told.mood in ("ind", "")):
                t.mood = "part"
