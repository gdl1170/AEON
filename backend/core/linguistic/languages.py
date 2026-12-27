"""LanguageDetectionEngine: which language a piece of text is written in.

The evidence is the small words of each language ("il", "che", "the", "of") and
the words its lexicon knows. A new language is a new ``LanguageProfile``. The
languages marked ``analysed=False`` are recognised only so that nobody applies
Italian or English grammar to them.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, FrozenSet, List, Optional, Sequence, Tuple

LANGUAGE_VERSION = "languages/1"
UNDETERMINED = "und"
_WORD = re.compile(r"[^\W\d_]+(?:['’](?=[^\W\d_]))?")


@dataclass(frozen=True)
class LanguageProfile:
    code: str
    name: str
    function_words: FrozenSet[str]
    analysed: bool = False
    letters: str = ""                                # letters the other languages do not use: "français" is not Italian


def _w(text: str) -> FrozenSet[str]:
    return frozenset(text.split())


PROFILES: Dict[str, LanguageProfile] = {}


def register_language(profile: LanguageProfile) -> None:
    PROFILES[profile.code] = profile


register_language(LanguageProfile("it", "italiano", _w("""il lo la i gli le un uno una di del dello della dei degli delle a al allo alla ai agli
alle da dal dallo dalla dai dagli dalle in nel nello nella nei negli nelle con su sul sulla sui sugli sulle per tra fra e ed o che chi cui
non si è sono era erano ha hanno essere viene vengono può possono deve devono come quando se più anche questo questa questi queste quello
quella ogni alcuni alcune perché quindi ma ci ne loro suo sua suoi sue tutti tutte ad quali quale dove cosa sia stato stata l' un' dell'
all' dall' nell' sull' d' c' dov' cos' ho hai abbiamo mi ti lui lei noi molto poco sempre già così"""), True))
register_language(LanguageProfile("en", "inglese", _w("""the a an of and or to in on at by for from with is are was were be been being it its this that these those
which who whose not no as if when where while will would can could may might must should has have had do does did they their there you your he
she his her we our i my but than then also into about between more most some any each every such other only so how what why because does
doesn don isn"""), True))
register_language(LanguageProfile("fr", "francese", _w("""le la les un une des du de et est sont dans pour par sur avec qui que ne pas ce cette ces aux au il elle ils elles
nous vous leur mais ou où être avoir était plus comme se sa son ses très aussi d' l' n' s' qu' c' j'"""), letters="çœêâîôûëï"))
register_language(LanguageProfile("es", "spagnolo", _w("""el la los las un una unos unas de del y es son en para por con que no se su sus al como más pero o este esta estos
estas está están fue ser muy también hay cuando donde porque lo le les entre sin sobre"""), letters="ñ¿¡"))
register_language(LanguageProfile("de", "tedesco", _w("""der die das den dem des ein eine einen einem einer und ist sind war in zu von mit für auf nicht sich auch als an
es werden wird hat haben bei nach aus oder aber wenn dass kann über nur noch wie zum zur im am vom"""), letters="äöüß"))


@dataclass(frozen=True)
class LanguageGuess:
    language: str
    confidence: float           # share of the evidence that points to it
    evidence: Tuple[str, ...] = ()
    reason: str = ""
    scores: Tuple[Tuple[str, float], ...] = ()

    @property
    def certain(self) -> bool:
        return self.language != UNDETERMINED


class LanguageDetectionEngine:
    """``knows(word, language)`` asks the lexicon whether a word belongs to a language."""

    #: Smallest share of the evidence, against the second language, that names one.
    ENOUGH = 0.6
    #: A small word of a language says more than a word its lexicon knows.
    KNOWN_WORD = 0.6

    def __init__(self, knows: Optional[Any] = None) -> None:
        self._knows = knows or (lambda word, language: False)

    def detect(self, text: str, expected: str = "") -> LanguageGuess:
        return self.detect_words([w.replace("’", "'") for w in _WORD.findall(text)], expected)

    def detect_words(self, words: Sequence[str], expected: str = "") -> LanguageGuess:
        """``expected`` is the language of the document: it settles a tie, never the opposite."""
        guess = self._weigh(words, expected)
        if guess.certain:
            return guess
        common = [w for n, w in enumerate(words) if not n or not w[:1].isupper()]     # "Il British Museum è a Londra": a name has no language
        again = self._weigh(common, expected) if len(common) < len(words) else guess
        return again if again.certain else guess

    def _weigh(self, words: Sequence[str], expected: str) -> LanguageGuess:
        scores: Counter = Counter()
        small: Dict[str, set] = {}                     # the small words of each language: a sentence borrows nouns, not these
        own: Counter = Counter()                       # what only one language has: "organizza", "cartelle"
        seen: Dict[str, List[str]] = {}
        for word in words:
            low = word.lower()
            if not low[:1].isalpha():
                continue
            weights = {p.code: 1.0 if low in p.function_words else self.KNOWN_WORD for p in PROFILES.values()
                       if low in p.function_words or p.analysed and len(low) > 2 and self._knows(low, p.code) or set(low) & set(p.letters)}
            if word == "i":
                weights.pop("en", None)                # English writes its "I" with a capital
            for code, weight in weights.items():
                if weight == 1.0:
                    small.setdefault(code, set()).add(low)
            if len(weights) == 1:
                own.update(weights)
            for code, weight in weights.items():       # a word of several languages says little of each
                scores[code] += weight / len(weights)
                seen.setdefault(code, []).append(low)
        if scores.get(expected):
            scores[expected] += 0.5
        ranked = tuple(sorted(((c, round(v, 2)) for c, v in scores.items()), key=lambda x: (-x[1], x[0])))
        if not ranked:
            return LanguageGuess(UNDETERMINED, 0.0, (), "nessuna parola riconosciuta", ())
        best, score = ranked[0]
        share = score / (score + (ranked[1][1] if len(ranked) > 1 else 0.0) + 0.25)
        words_seen = tuple(dict.fromkeys(seen[best]))[:8]
        ahead = own[best] - max((v for c, v in own.items() if c != best), default=0.0)
        every = set().union(*small.values()) if small else set()
        alone = bool(every) and small.get(best) == every and all(found != every for code, found in small.items() if code != best)
        if score < 1.0 and ahead < self.KNOWN_WORD or share < self.ENOUGH and not (share >= 0.5 and (ahead >= self.KNOWN_WORD or alone)):
            return LanguageGuess(UNDETERMINED, round(share, 3), words_seen, "indizi insufficienti o contrastanti", ranked)
        return LanguageGuess(best, round(share, 3), words_seen, f"{len(seen[best])} parole su {len(words)} riconosciute", ranked)

    def foreign_words(self, words: Sequence[str], language: str) -> Dict[int, str]:
        """Positions of the words of another analysed language inside a sentence."""
        others = [p.code for p in PROFILES.values() if p.analysed and p.code != language]
        found: Dict[int, str] = {}
        for i, word in enumerate(words):
            low = word.lower()
            if len(low) < 3 or low in PROFILES[language].function_words or self._knows(low, language):
                continue
            for code in others:
                if self._knows(low, code):
                    found[i] = code
                    break
        # "Central Processing Unit": a short function word between two foreign ones is foreign too
        for i, word in enumerate(words):
            if i not in found and i - 1 in found and i + 1 in found and word.lower() in PROFILES[found[i - 1]].function_words:
                found[i] = found[i - 1]
        return found
