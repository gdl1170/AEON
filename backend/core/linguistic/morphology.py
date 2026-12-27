"""MorphologyEngine: every way a word can be read on its own.

A form goes back to its lemma through its paradigm ("programmi" is the plural
of "programma" or a form of "programmare"), never by cutting a suffix. Which
reading holds is decided in context by the grammar engine. A word nobody has
listed gets a reading marked ``guess``: it is never presented as known.
"""
from __future__ import annotations

import os
import re
from functools import lru_cache
from typing import Callable, Dict, FrozenSet, Iterator, List, Optional, Tuple

from core.linguistic import english, italian
from core.linguistic.contracts import Reading

MORPHOLOGY_VERSION = "morphology/2"
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
_NUMBER = re.compile(r"[+-]?\d+(?:[.,:/]\d+)*[%°]?$|^[IVXLC]{2,}$")
_PLAIN_VOWELS = str.maketrans("àèéìòóù", "aeeioou")
_ACRONYM = re.compile(r"[A-ZÀ-Ü][A-ZÀ-Ü0-9&/+-]*[A-ZÀ-Ü0-9+]s?$")
#: What can stand before a known word and leave its paradigm as it is.
_PREFIXES = ("sotto", "sopra", "inter", "intra", "multi", "micro", "mini", "macro", "mega", "super", "iper", "ipo", "auto",
             "anti", "pre", "post", "ri", "co", "bi", "tri", "tele", "video", "foto", "radio", "semi", "contro", "extra", "neuro",
             "bio", "geo", "idro", "termo", "elettro", "crypto", "cyber", "un", "non", "re", "over", "under")


def _sections(name: str) -> Dict[str, List[str]]:
    out: Dict[str, List[str]] = {}
    current: List[str] = []
    with open(os.path.join(DATA, name), encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("["):
                current = out.setdefault(line.strip()[1:-1], [])
            elif not line.startswith("#"):
                current.extend(line.split())
    return out


@lru_cache(maxsize=1)
def _italian_forms() -> Dict[str, Tuple[Reading, ...]]:
    out: Dict[str, List[Reading]] = {}

    def add(form: str, reading: Reading) -> None:
        if reading not in out.setdefault(form, []):
            out[form].append(reading)

    words = _sections("words_it.txt")
    for section, listed in (("NOUN m", "m"), ("NOUN f", "f"), ("NOUN mf", "")):
        for entry in words[section]:
            gender = listed
            lemma, _, plural = entry.partition("/")
            plural = lemma if plural == "=" else plural or italian.plural_of(lemma, gender or "m")
            if plural == lemma:
                add(lemma, Reading(lemma, "NOUN", gender, "", source="lexicon"))
                continue
            if lemma.endswith("ista"):  # il giornalista, la giornalista, i giornalisti, le giornaliste
                gender, plural = "", lemma[:-1] + "i"
            add(lemma, Reading(lemma, "NOUN", gender, "s", source="lexicon"))
            # "l'uovo, le uova": the plural of these nouns is feminine
            add(plural, Reading(lemma, "NOUN", "f" if gender == "m" and plural.endswith("a") else gender, "p", source="lexicon"))
            if lemma.endswith("ista") or not gender and lemma.endswith("eta"):
                add(lemma[:-1] + "e", Reading(lemma, "NOUN", "f", "p", source="lexicon"))
    for entry in words["ADJ"]:
        lemma, _, plural = entry.partition("/")
        for form, gender, number in italian.adjective_forms(lemma, plural):
            add(form, Reading(lemma, "ADJ", gender, number, source="lexicon"))
    for verb in words["VERB"]:
        for form, mood, tense, person, gender, number in italian.conjugate(verb):
            add(form, Reading(verb, "VERB", gender, number, person, mood, tense, source="lexicon"))
    add("dev'", Reading("dovere", "VERB", number="s", person="3", mood="ind", tense="pres", source="lexicon"))
    for form, verb in italian.TRUNCATED.items():
        add(form, Reading(verb, "VERB", mood="inf", tense="pres", source="lexicon"))
    for form, readings in italian.closed_words().items():
        for reading in readings:
            add(form, reading)
    return {form: tuple(readings) for form, readings in out.items()}


@lru_cache(maxsize=1)
def _english_words() -> Dict[str, FrozenSet[str]]:
    words = {k: frozenset(v) for k, v in _sections("words_en.txt").items()}
    words["VERB"] |= english.irregular_verbs()
    return words


@lru_cache(maxsize=32)
def known_lemmas(language: str, pos: str) -> FrozenSet[str]:
    if language == "en":
        return _english_words().get(pos, frozenset())
    return frozenset(r.lemma for rs in _italian_forms().values() for r in rs if r.pos == pos)


def _english_readings(low: str) -> Iterator[Reading]:
    words = _english_words()
    closed = english.closed_words().get(low, ())
    yield from closed
    if any(r.pos not in ("ADP", "ADV", "ADJ", "NOUN", "INTJ") for r in closed) and low not in ("like", "need", "back", "second", "mine", "one", "plus", "minus"):
        return
    if low in words["VERB"]:
        yield Reading(low, "VERB", number="p", mood="ind", tense="pres", source="lexicon")
        yield Reading(low, "VERB", mood="inf", tense="pres", source="lexicon")
    irregular = english.irregular_forms().get(low, ())
    for lemma, mood, tense in irregular:
        yield Reading(lemma, "VERB", mood=mood, tense=tense, source="lexicon")
    for base, mood, tense, person in english.verb_bases(low):
        if base in words["VERB"] or base in ("have", "do", "be"):
            if mood == "past":
                if any(low == f for f in english.irregular_forms()) or base in _irregular_past():
                    continue
                yield Reading(base, "VERB", mood="ind", tense="past", source="paradigm")
                yield Reading(base, "VERB", mood="part", tense="past", source="paradigm")
            else:
                yield Reading(base, "VERB", number="s" if person else "", person=person, mood=mood, tense=tense, source="paradigm")
    if low in words["NOUN"]:
        yield Reading(low, "NOUN", number="" if low in ("data", "series", "species", "fish", "sheep") else "s", source="lexicon")
    for base, number in english.noun_bases(low):
        if base in words["NOUN"] and base != low:
            yield Reading(base, "NOUN", number=number, source="paradigm")
    if low in words["ADJ"]:
        yield Reading(low, "ADJ", source="lexicon")
    better = english.compared(low)
    if better:
        yield Reading(better, "ADJ", source="lexicon")
    else:
        for base in english.adjective_bases(low):
            if base in words["ADJ"]:
                yield Reading(base, "ADJ", source="paradigm")
                break
    if low in words["ADV"]:
        yield Reading(low, "ADV", source="lexicon")


@lru_cache(maxsize=1)
def _irregular_past() -> FrozenSet[str]:
    """Irregular verbs that have no form in -ed at all."""
    return english.irregular_verbs() - frozenset(("learn", "burn", "dream", "broadcast", "input"))


class MorphologyEngine:
    """Readings of a form, by language. ``count`` tells how often AEON met a word."""

    def __init__(self, count: Optional[Callable[[str], int]] = None) -> None:
        self._count = count or (lambda word: 0)
        self._cache: Dict[Tuple[str, str], Tuple[Reading, ...]] = {}

    def readings(self, form: str, language: str = "it") -> Tuple[Reading, ...]:
        key = (form, language)
        found = self._cache.get(key)
        if found is None:
            if len(self._cache) > 50_000:
                self._cache.clear()
            found = self._cache[key] = tuple(self._read(form, language))
        return found

    def forget(self) -> None:
        self._cache.clear()

    def known(self, form: str, language: str) -> bool:
        return any(r.source != "guess" for r in self.readings(form, language))

    # ---------------------------------------------------------------------------
    def _read(self, form: str, language: str) -> List[Reading]:
        if _NUMBER.match(form):
            return [Reading(form, "NUM", number="s" if form in ("1",) else "p", source="closed")]
        if not any(c.isalpha() for c in form):
            return [Reading(form, "PUNCT" if len(form) == 1 or not form.strip(".,;:!?-–—…«»“”\"'()[]{}") else "SYM", source="closed")]
        low = form.lower().replace("’", "'")
        if language == "en":
            out = list(dict.fromkeys(_english_readings(low)))
            if not out and "-" in low.strip("-"):
                out = self._compound(low, "en")
            return out or list(self._guess_english(form, low))
        out = list(_italian_forms().get(low, ()))
        if not out:                        # "princìpi", "àmbito": an accent printed inside the word only to help who reads
            out = list(_italian_forms().get(low[:-1].translate(_PLAIN_VOWELS) + low[-1], ()))
        if low.endswith("'") and not out:  # "perche'", "e'": the accent typed as an apostrophe
            for plain, accented in (("e'", "è"), ("e'", "é"), ("a'", "à"), ("o'", "ò"), ("u'", "ù"), ("i'", "ì")):
                if low.endswith(plain):
                    out += _italian_forms().get(low[:-2] + accented, ())
        for rest, _ in italian.with_enclitic(low):
            for r in _italian_forms().get(rest, ()):
                if r.pos == "VERB" and r.mood in ("inf", "ger", "imp", "part", "ind"):
                    out.append(r._replace(mood="imp" if r.mood == "ind" else r.mood, source="paradigm"))
        if not out and "-" in low.strip("-"):
            out = self._compound(low, "it")
        return list(dict.fromkeys(out)) or list(self._guess_italian(form, low))

    def _compound(self, low: str, language: str) -> List[Reading]:
        """"open-source", "client-server": the last part leads in English, the first in Italian, unless the last is a quality: "nord-orientale"."""
        parts = [p for p in low.split("-") if p]
        quality = len(parts) > 1 and any(r.pos == "ADJ" and r.source != "guess" for r in self.readings(parts[-1], language)) and not any(r.pos == "NOUN" for r in self.readings(parts[-1], language))
        head = parts[-1] if language == "en" or quality else parts[0]
        out = []
        for r in self.readings(head, language) if len(parts) > 1 else ():
            if r.pos in ("NOUN", "ADJ") or r.mood == "part":
                out.append(r._replace(lemma=low, pos="ADJ" if r.pos == "VERB" else r.pos, person="", mood="", tense="", source="paradigm"))
        return out[:3]

    def _prefixed(self, low: str, language: str) -> Iterator[Reading]:
        for prefix in _PREFIXES:
            rest = low[len(prefix):]
            if low.startswith(prefix) and len(rest) > 3:
                known = _italian_forms().get(rest, ()) if language == "it" else tuple(_english_readings(rest))
                for r in known:
                    if r.pos in ("NOUN", "ADJ", "VERB") and r.source != "closed":
                        yield r._replace(lemma=prefix + r.lemma, source="prefix")
                if known:
                    return

    def _guess_italian(self, form: str, low: str) -> Iterator[Reading]:
        w = 0.5
        if low.endswith("mente") and len(low) > 7:
            yield Reading(low, "ADV", source="paradigm")
            return
        for ending, gender, number in (("issimo", "m", "s"), ("issima", "f", "s"), ("issimi", "m", "p"), ("issime", "f", "p")):
            if low.endswith(ending) and len(low) > len(ending) + 2:
                stem = low[: -len(ending)]
                lemma = next((stem + e for e in ("o", "e", "co", "go") if any(
                    r.pos == "ADJ" for r in _italian_forms().get(stem + e, ()))), stem + "o")
                yield Reading(lemma, "ADJ", gender, number, source="paradigm")
                return
        prefixed = list(self._prefixed(low, "it"))
        if prefixed:
            yield from prefixed
            return
        if _ACRONYM.match(form) and len(form) > 1:
            yield Reading(form, "NOUN", source="guess", weight=w)
            return
        for ending, mood, conjugation in (("ando", "ger", "are"), ("endo", "ger", "ere")):
            if low.endswith(ending) and len(low) > 6:
                yield Reading(low[:-4] + conjugation, "VERB", mood=mood, tense="pres", source="guess", weight=w)
                return
        for vowel, conjugation in (("a", "are"), ("u", "ere"), ("i", "ire")):
            for ending, gender, number in (("to", "m", "s"), ("ta", "f", "s"), ("ti", "m", "p"), ("te", "f", "p")):
                if low.endswith(vowel + ending) and len(low) > 5:
                    yield Reading(low[:-3] + conjugation, "VERB", gender, number, mood="part", tense="past", source="guess", weight=0.3)
        if low.endswith(("are", "ere", "ire", "urre")) and len(low) > 5:
            yield Reading(low, "VERB", mood="inf", tense="pres", source="guess", weight=w)
        if low[-1] not in "aeiouàèéìòù":
            yield Reading(low, "NOUN", "", "", source="guess", weight=w)   # a loan word does not change
            return
        yield from self._guess_noun(low, w)

    def _guess_noun(self, low: str, w: float) -> Iterator[Reading]:
        options = [(low, "")] + list(italian.singulars_of(low))
        seen = [(self._count(lemma), lemma, gender) for lemma, gender in options if self._count(lemma) > 0]
        plural_looking = low.endswith("i")
        lemma, gender = low, ""
        if plural_looking or low.endswith("e"):
            others = [s for s in seen if s[1] != low]
            if others and max(others)[0] >= self._count(low) * 0.2:
                _, lemma, gender = max(others)
            elif plural_looking:
                lemma, gender = next(((low[: -len(p)] + s, g) for p, s, g in (
                    ("zioni", "zione", "f"), ("sioni", "sione", "f"), ("tori", "tore", "m"), ("ismi", "ismo", "m"), ("isti", "ista", ""),
                    ("grammi", "gramma", "m"), ("emi", "ema", "m"), ("enti", "ente", ""), ("anti", "ante", ""), ("ali", "ale", ""),
                    ("ili", "ile", ""), ("ari", "ario", "m"), ("ori", "ore", "m"), ("oni", "one", "m"), ("chi", "co", "m"),
                    ("ghi", "go", "m")) if low.endswith(p)), (low[:-1] + "o", "m"))
        for suffix, pos, suffix_gender in italian.SUFFIXES:
            if lemma.endswith(suffix) and len(lemma) > len(suffix) + 1:
                yield Reading(lemma, pos, suffix_gender or gender, "s" if lemma == low else "p", source="guess", weight=w)
                if pos == "NOUN":
                    return
        gender = gender or {"o": "m", "a": "f"}.get(lemma[-1], "")
        yield Reading(lemma, "NOUN", gender, "s" if lemma == low and not plural_looking else "p", source="guess", weight=w)
        if low[-1] in "oaie":
            base = (low[:-2] if low.endswith(("che", "chi", "ghe", "ghi")) else low[:-1]) + "o"
            yield Reading(base, "ADJ", {"o": "m", "i": "m", "a": "f", "e": "f"}[low[-1]], "s" if low[-1] in "oa" else "p", source="guess", weight=0.3)

    def _guess_english(self, form: str, low: str) -> Iterator[Reading]:
        prefixed = list(self._prefixed(low, "en"))
        if prefixed:
            yield from prefixed
            return
        if _ACRONYM.match(form) and len(form) > 1:
            plural = form.endswith("s") and form[:-1].isupper()
            yield Reading(form[:-1] if plural else form, "NOUN", number="p" if plural else "s", source="guess", weight=0.5)
            return
        for suffix, pos in english.SUFFIXES:
            if low.endswith(suffix) and len(low) > len(suffix) + 2:
                yield Reading(low, pos, number="s" if pos == "NOUN" else "", source="guess", weight=0.5)
        if low.endswith("ing") and len(low) > 5:
            base = self._seen_base(low, "ger")
            yield Reading(base, "VERB", mood="ger", tense="pres", source="guess", weight=0.4)
            yield Reading(low, "NOUN", number="s", source="guess", weight=0.3)
        elif low.endswith("ed") and len(low) > 4:
            base = self._seen_base(low, "past")
            yield Reading(base, "VERB", mood="part", tense="past", source="guess", weight=0.4)
            yield Reading(base, "VERB", mood="ind", tense="past", source="guess", weight=0.4)
        elif low.endswith("s") and not low.endswith(("ss", "us", "is")) and len(low) > 3:
            base = next((b for b, _ in english.noun_bases(low)), low)
            yield Reading(base, "NOUN", number="p", source="guess", weight=0.5)
        else:
            yield Reading(low, "NOUN", number="s", source="guess", weight=0.4)

    def _seen_base(self, low: str, mood: str) -> str:
        bases = [b for b, m, _, _ in english.verb_bases(low) if m == mood]
        return max(bases, key=self._count) if bases else low
