"""GrammarEngine: from tagged words to phrases, verb groups and clauses.

It says how a sentence is built: which words go together, who is named before
and after each verb, whether the verb is active or passive, denied, possible or
due. What the sentence means is left to the semantic parser.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.linguistic import english, italian
from core.linguistic.contracts import (
    FUTURE,
    INTENTION,
    OBLIGATION,
    POSSIBILITY,
    Phrase,
    Token,
    VerbGroup,
)
from core.linguistic.morphology import MorphologyEngine
from core.linguistic.tagging import Tagger
from core.linguistic.text import Piece

GRAMMAR_VERSION = "grammar/2"
_ARTICLES = frozenset(("il", "uno", "the", "a"))
_CLITICS = frozenset("mi ti si ci vi lo gli ne".split())
_YEAR = re.compile(r"1[0-9]\d\d|20\d\d")
_ABOUT_ONE = frozenset("circa quasi oltre almeno about approximately nearly almost roughly around".split())
_ABOUT = frozenset((("at", "least"), ("at", "most"), ("up", "to"), ("more", "than"), ("less", "than"), ("fewer", "than"), ("più", "di"), ("meno", "di")))
_MEASURE = frozenset("più meno molto troppo così abbastanza very more most less least too so quite".split())
#: "a number of options", "una serie di server": the things are what follows.
AMOUNTS = frozenset("numero serie insieme varietà gran number series set variety range".split())
_NUMBERED = frozenset("""base numero porta capitolo versione figura tabella pagina punto livello classe articolo volume numero esercizio paragrafo unità modulo anno secolo
port chapter version figure table page point level class article volume number section step line type""".split())
#: Nouns that take a complement with their own preposition: "accesso al sistema".
_TAKES: Dict[str, frozenset] = {
    "a": frozenset("""accesso connessione collegamento introduzione risposta invito attacco riferimento ritorno passaggio adattamento resistenza
    accessibilità iscrizione appartenenza partecipazione attenzione diritto domanda alternativa soluzione aggiunta""".split()),
    "in": frozenset("errore cambiamento modifica presenza interesse aumento ingresso fiducia variazione change error increase difference bug mistake interest step".split()),
    "su": frozenset("libro informazione dato ricerca controllo articolo opinione effetto influenza impatto studio domanda".split()),
    "tra": frozenset("differenza rapporto relazione collegamento comunicazione scambio confronto conflitto distanza equilibrio".split()),
    "con": frozenset("rapporto contatto relazione comunicazione".split()),
    "da": frozenset("distanza differenza indipendenza protezione".split()),
    "to": frozenset("access connection introduction answer solution reference link response change alternative path approach key right".split()),
    "on": frozenset("information book restriction limit effect impact data article report control".split()),
    "between": frozenset("difference relation relationship link connection communication distance conflict exchange balance".split()),
    "with": frozenset("contact relationship problem".split()),
    "over": frozenset("control power authority advantage".split()),
    "from": frozenset("protection distance difference independence".split()),
    "for": frozenset("reason need support name tool standard request respect".split()),
    "about": frozenset("detail information datum data question fact".split()),
}
_OF = frozenset(("di", "of"))
#: Prepositions of several words, by lemma, and what they stand for.
_COMPOUND: Dict[Tuple[str, ...], str] = {tuple(k.split()): v for k, v in {
    "accord to": "according to", "due to": "due to", "because of": "because of", "instead of": "instead of", "such as": "such as",
    "in order to": "to", "by means of": "by", "in front of": "in front of", "out of": "out of", "along with": "with", "together with": "with",
    "prima di": "prima di", "dopo di": "dopo", "insieme a": "con", "grazie a": "grazie a", "oltre a": "oltre a", "fino a": "fino a",
    "rispetto a": "rispetto a", "vicino a": "vicino a", "invece di": "invece di", "davanti a": "davanti a", "a causa di": "a causa di",
    "da parte di": "da", "per mezzo di": "mediante", "a interno di": "in", "a esterno di": "fuori di", "in base a": "in base a",
    "a partire da": "a partire da", "a fine di": "per", "a scopo di": "per", "in modo da": "per", "in seguito a": "in seguito a", "in caso di": "in caso di",
    "attorno a": "intorno", "intorno a": "intorno", "a differenza di": "a differenza di", "a contrario di": "a differenza di", "a posto di": "invece di",
    "a seconda di": "a seconda di", "a favore di": "a favore di", "a fronte di": "a fronte di", "in presenza di": "in presenza di", "in assenza di": "in assenza di",
    "in contrast to": "unlike", "in addition to": "in addition to", "on behalf of": "on behalf of", "regardless of": "regardless of", "in spite of": "in spite of",
}.items()}
#: Adjectives that say nothing without what follows: "pari a 6,4 MHz", "compatibile con Windows".
_COMPLETED_BY: Dict[str, Tuple[str, ...]] = {
    **dict.fromkeys("pari simile uguale superiore inferiore relativo equivalente identico conforme adatto necessario utile favorevole dedicato destinato interno esterno vicino successivo precedente legato".split(), ("a", "per")),
    **dict.fromkeys("compatibile coerente".split(), ("con",)), **dict.fromkeys("privo ricco capace dotato tipico proprio responsabile pieno composto".split(), ("di",)),
    **dict.fromkeys("diverso indipendente distinto lontano".split(), ("da",)),
    **dict.fromkeys("similar equal equivalent identical related specific common close visible suitable available necessary relevant superior inferior".split(), ("to", "for")),
    **dict.fromkeys("compatible consistent".split(), ("with",)), **dict.fromkeys("capable full free aware typical independent".split(), ("of",)),
    "different": ("from",), "responsible": ("for",), "useful": ("for", "to"),
}
#: Verbs that only colour the one that follows.
_SEMI_MODALS: Tuple[Tuple[Tuple[str, ...], str], ...] = (
    (("have", "to"), OBLIGATION), (("need", "to"), OBLIGATION), (("be", "able", "to"), POSSIBILITY), (("be", "go", "to"), FUTURE), (("want", "to"), INTENTION),
    (("essere", "in", "grado", "di"), POSSIBILITY), (("essere", "capace", "di"), POSSIBILITY), (("stare", "per"), FUTURE),
    (("avere", "bisogno", "di"), OBLIGATION), (("cercare", "di"), INTENTION), (("tentare", "di"), INTENTION), (("try", "to"), INTENTION),
)
#: Adverbs of several words, as written.
_ADVERBIAL = frozenset(tuple(x.split()) for x in ("di solito", "in genere", "in generale", "per esempio", "ad esempio", "in particolare", "di fatto", "in realtà", "in pratica",
    "di norma", "a volte", "per lo più", "in parte", "di nuovo", "in effetti", "nel complesso", "al contrario", "in fondo", "di conseguenza", "in ogni caso", "nel frattempo",
    "de facto", "ad hoc", "ex novo", "in primis", "al momento", "per ora", "nello stesso tempo", "allo stesso tempo", "a sua volta", "a loro volta", "in futuro", "in passato",
    "at the moment", "at this point", "in the end", "in the meantime", "over time", "of course", "in fact", "in general", "for example", "for instance", "at times", "in particular", "as well", "in addition", "in practice", "by default", "at first", "in turn"))
#: Kinds of unit a sentence is cut into.
NP, PP, VG, ADJP, INF, REL, SUB, AND, COMMA, STOP, ADVERB, OPEN, CLOSE = (
    "NP", "PP", "VG", "ADJP", "INF", "REL", "SUB", "AND", "COMMA", "STOP", "ADV", "OPEN", "CLOSE")


@dataclass
class Unit:
    kind: str
    first: int
    last: int
    phrases: List[Phrase] = field(default_factory=list)   # more than one when coordinated
    verb: Optional[VerbGroup] = None
    preposition: str = ""
    marker: str = ""
    participle: bool = False      # a participle with its complement, no auxiliary
    gerund: bool = False

    @property
    def phrase(self) -> Optional[Phrase]:
        return self.phrases[0] if self.phrases else None


class GrammarEngine:
    """Tags words and builds the phrases and verb groups of a sentence."""

    def __init__(self, morphology: Optional[MorphologyEngine] = None, is_name: Any = None, governs: Any = None) -> None:
        """``governs(verb, preposition)``: the vocabulary knows the verb with that preposition."""
        self.morphology = morphology or MorphologyEngine()
        self.tagger = Tagger(self.morphology, is_name)
        self._governs = governs or (lambda verb, preposition: False)

    def tag(self, pieces: Sequence[Piece], language: str, foreign: Optional[Dict[int, str]] = None, offset: int = 0) -> List[Token]:
        return self.tagger.tag(pieces, language, foreign, offset)

    # ── phrases ────────────────────────────────────────────────────────────────
    def noun_phrase(self, t: Sequence[Token], i: int, language: str, predicate: bool = False, verb: str = "") -> Optional[Phrase]:
        """The noun phrase that starts at ``i``; ``predicate`` after "è", where every complement belongs to it.

        ``verb`` is the verb before it, which may want the complement for itself.
        """
        found = self._core(t, i, language)
        if found is None:
            return None
        head, last, determiner, pronoun = found
        first = i
        if not pronoun:
            last = self._complements(t, head, last, language, predicate, verb)
        phrase = Phrase(t[first].i, t[last].i, t[head].i, "", pronoun=pronoun, determiner=determiner)
        phrase.label = label_of([u for u in t[first:last + 1]])
        return phrase

    def _core(self, t: Sequence[Token], i: int, language: str) -> Optional[Tuple[int, int, str, bool]]:
        n, j = len(t), i
        determiner = ""
        if j + 3 < n and t[j].lemma in ("uno", "one") and t[j + 1].lemma in ("o", "or") and t[j + 2].lemma in ("più", "more"):
            determiner, j = "uno", j + 3                   # "una o più istruzioni"
        if j + 2 < n and (t[j].norm.lower(), t[j + 1].norm.lower()) in _ABOUT and t[j + 2].pos in ("NUM", "DET"):
            j += 2                                         # "at least one atom", "più di tre file"
        elif j + 1 < n and t[j].pos == "ADV" and t[j].lemma in _ABOUT_ONE and t[j + 1].pos == "NUM":
            j += 1                                         # "circa 1012 neuroni"
        if j < n and t[j].pos == "PRON" and t[j].lemma not in _CLITICS and t[j].lemma not in ("che", "cui"):
            if t[j].lemma in ("who", "which", "whom", "that") and t[j].pos == "PRON" and t[j].lemma != "that":
                return None
            return j, j, "", True
        while j < n and (t[j].pos == "DET" or t[j].pos == "PART" and t[j].lemma == "'s"):
            determiner = determiner or t[j].lemma
            j += 1
        start_mod = j
        if i and t[i - 1].pos == "ADP" and j + 1 < n and _YEAR.fullmatch(t[j].norm) and t[j + 1].pos == "PROPN":
            return j, j, determiner, False                 # "Nel 1991 Linus Torvalds pubblicò…": the year ends there
        while j < n and (t[j].pos in ("ADJ", "NUM") or t[j].norm.lower() in _MEASURE and j + 1 < n and t[j + 1].pos in ("ADJ", "NUM")
                         or language == "en" and j > start_mod and "-" in t[j].norm and j + 2 < n and (t[j + 1].norm == "," or t[j + 1].lemma in ("and", "or")) and _qualifies(t[j + 2])
                         and _noun_ahead(t, j + 2)
                         or t[j].pos == "VERB" and t[j].mood in ("part", "ger") and determiner and j + 1 < n and t[j + 1].pos in ("NOUN", "PROPN", "ADJ")
                         and (language == "en" or t[j].number == t[j + 1].number)):
            j += 1
            if language == "en" and j + 1 < n and (t[j].norm == "," or t[j].pos == "CCONJ" and t[j].lemma in ("and", "or")) and _qualifies(t[j - 1]) and _qualifies(t[j + 1]) and _noun_ahead(t, j + 1):
                j += 1                                     # "the basic, enumerated references", "a secure and encrypted connection"
        if j < n and t[j].pos in ("NOUN", "PROPN", "X", "SYM") and t[j].norm not in ("<", ">", "=", "|", "/", "+", "*", "%", "$", "&", "#", "@", "~", "^"):
            return self._head(t, j, language, determiner)
        if j > start_mod and determiner and t[j - 1].pos in ("ADJ", "NUM"):
            return j - 1, j - 1, determiner, False         # "il primo", "i più giovani"
        if j > start_mod and t[j - 1].pos == "NUM" and j - 1 == start_mod:
            return j - 1, j - 1, determiner, False
        if j == start_mod + 1 and i and t[i - 1].pos == "ADP" and t[j - 1].pos == "ADJ" and t[i - 1].lemma in ("in", "a"):
            return j - 1, j - 1, determiner, False         # "in binario", "a colori"
        if determiner and i < n and t[i].lemma not in _ARTICLES and j == i + 1 and t[i].pos == "DET":
            return i, i, "", True                          # "questo", "alcuni" on their own
        return None

    @staticmethod
    def _head(t: Sequence[Token], j: int, language: str, determiner: str) -> Tuple[int, int, str, bool]:
        n, head = len(t), j
        if language == "en":
            while j + 1 < n and (t[j + 1].pos in ("NOUN", "PROPN") or t[j + 1].pos == "PART" and t[j + 1].lemma == "'s"
                                 and j + 2 < n and t[j + 2].pos in ("NOUN", "PROPN", "ADJ")
                                 or t[j].lemma == "'s" and t[j + 1].pos == "ADJ"):
                j += 1
            head = j if t[j].pos in ("NOUN", "PROPN") else head
            if j + 1 < n and t[j + 1].pos == "NUM" and (t[j].pos == "PROPN" or t[j].lemma in _NUMBERED):
                j += 1
            return head, j, determiner, False
        noun = t[j]
        while j + 1 < n:
            u, after = t[j + 1], t[j + 2] if j + 2 < n else None
            if u.pos == "ADP" and u.norm in ("da", "de'", "van", "von") and noun.pos == "PROPN" and j == head and after is not None and after.pos == "PROPN" and not determiner:
                j += 2                                     # "Leonardo da Vinci"
            elif head and t[head - 1].pos == "DET" and noun.norm[:1].isupper() and j == head and (noun.pos == "NOUN" or any(pos == "NOUN" for _, pos in noun.alternatives)) and (
                    u.pos == "ADP" and u.lemma in ("a", "in", "su") and after is not None and after.pos == "PROPN"):
                j += 2                                     # "il Teatro alla Scala"
            elif t[j].number in ("", "s") and (noun.language != language or not noun.number) and head and t[head - 1].norm.lower() in ("il", "lo", "un", "uno") and u.pos == "NOUN" and u.number == "p":
                j += 1                                     # "il sleep mode": not the plural of "moda"
            elif u.pos == "PROPN" or u.pos == "NUM" and (t[j].pos == "PROPN" or noun.lemma in _NUMBERED or t[j].lemma in _NUMBERED or after is not None and after.pos in ("VERB", "AUX")):
                j += 1
            elif u.pos == "ADJ" and _fits(noun, u) or u.language == t[j].language != language and u.pos in ("NOUN", "ADJ"):
                j += 1                                     # "optical network terminator" in an Italian sentence
            elif (u.norm.lower() in ("più", "meno", "molto", "non", "abbastanza", "poco", "assai") or u.pos == "ADV" and u.norm.endswith("mente")) and after is not None and after.pos == "ADJ" and _fits(noun, after):
                j += 2
            elif j > head and u.lemma in ("e", "o") and u.pos == "CCONJ" and after is not None and after.pos == "ADJ" and _fits(noun, after) and not (
                    j + 3 < n and t[j + 3].pos in ("NOUN", "PROPN")):
                j += 2                                     # "un codice più efficiente e veloce", "le reti wireless e mobili"
            elif u.pos == "NOUN" and noun.pos == "NOUN" and (t[j].pos in ("NOUN", "PROPN") or u.lemma.isupper()) and (
                    u.lemma == "dato" and noun.number == "s" or u.source == "guess" or u.lemma.isupper() or not u.gender or u.number != "p" or not noun.gender or u.language != "it"):
                j += 1                                     # "scheda madre", "server web", "memoria RAM"
            elif u.pos == "VERB" and u.mood == "part" and u.number and _fits(noun, u) and not (
                    after is not None and (u.lemma in ("chiamare", "dire", "denominare", "definire") and after.pos in ("NOUN", "PROPN", "X") or after.pos == "ADP" and after.lemma in ("da", "in", "su", "per", "con", "a", "di", "come", "tra", "fra", "entro") or after.pos == "ADV")):
                j += 1                                     # "una rete cablata"
            elif u.norm in ("«", "“", '"', "'") and after is not None and after.pos in ("PROPN", "NOUN") and j + 3 < n and t[j + 3].norm in ("»", "”", '"', "'"):
                j += 3
            else:
                break
        return head, j, determiner, False

    def _complements(self, t: Sequence[Token], head: int, last: int, language: str, predicate: bool, verb: str = "") -> int:
        """Extend a noun with the complements that belong to it."""
        n = len(t)
        anchor = head
        if last + 2 < n and t[last + 1].norm in ("»", "”") and t[last + 2].pos == "ADP" and t[last + 2].lemma in _OF:
            last += 1                                      # "la «novità» dell'italiano"
        while last + 1 < n and t[last + 1].pos == "ADP" and not _adverbial(t, last + 1) and not self._compound(t, last + 1):
            prep = t[last + 1]
            inner = self._core(t, last + 2, language) if last + 2 < n else None
            if inner is None or inner[3] and prep.lemma not in _OF:
                break
            inner_head, inner_last, determiner, _ = inner
            if verb and not predicate and prep.lemma not in _OF and self._governs(verb, prep.lemma):
                break                                      # "collega il processore alla memoria": it goes with the verb
            bare = not determiner and not prep.number      # no article: "a stato solido", "per fogli elettronici"
            noun = t[anchor]
            belongs = (
                prep.lemma in _OF
                or t[last].pos == "ADJ" and prep.lemma in _COMPLETED_BY.get(t[last].lemma, ())
                or prep.lemma in ("tra", "between")        # "la convergenza tra informatica e telecomunicazioni"
                or noun.lemma in _TAKES.get(prep.lemma, ())
                or predicate and prep.lemma not in ("by", "come") and not (prep.lemma == "da" and t[inner_head].pos == "PROPN")
                or bare and language == "it" and prep.lemma in ("a", "da", "per", "senza") and t[inner_head].pos == "NOUN" and noun.pos == "NOUN"
                or bare and language == "en" and prep.lemma in ("for", "without") and t[inner_head].pos == "NOUN"
            )
            if not belongs:
                break
            last = inner_last
            anchor = inner_head
            if last + 1 < n and t[last + 1].pos == "ADJ" and not _fits(t[anchor], t[last + 1]) and t[head].lemma not in AMOUNTS:
                while last + 1 < n:                        # "la capacità di carico massima": the quality of the first noun
                    k = last + 2 if t[last + 1].lemma == "e" and t[last].pos == "ADJ" and last + 2 < n else last + 1
                    if t[k].pos != "ADJ" or not _fits(t[head], t[k]) or k > last + 1 and k + 1 < n and t[k + 1].pos in ("NOUN", "PROPN"):
                        break
                    last = k
            again = last + 2 < n and prep.lemma in _OF and t[last + 1].pos == "CCONJ" and (
                t[last + 2].pos == "ADP" and t[last + 2].lemma == prep.lemma or bare and language == "it" and head and t[head - 1].pos == "DET" and t[last].pos == "NOUN"
                and t[last + 2].pos == "NOUN" and t[last + 2].number == t[last].number == "s" and (last + 3 == n or t[last + 3].pos != "ADJ"))      # "un'interfaccia di registrazione e riproduzione"
            if predicate or again or prep.lemma in ("tra", "between"):      # "le chiavi del custode e del direttore"
                last = self._conjoined(t, last, prep, language)
        return last

    def _conjoined(self, t: Sequence[Token], last: int, prep: Token, language: str) -> int:
        """"composta da righe e colonne": the second noun goes with the first."""
        n = len(t)
        while last + 2 < n and (t[last + 1].pos == "CCONJ" and t[last + 1].lemma in ("e", "o", "and", "or")):
            j = last + 2
            if t[j].pos == "ADP" and t[j].lemma == prep.lemma:
                j += 1
            inner = self._core(t, j, language)
            if inner is not None and prep.number and j == last + 2 and inner[2] in _ARTICLES:
                break                                      # "regina delle scienze e la teoria…": inside the complement it would be "e della teoria"
            led = inner is not None and inner[1] + 1 < n and t[inner[1] + 1].pos in ("VERB", "AUX") and t[inner[1] + 1].mood != "part"
            if inner is None or inner[3] or led and j == last + 2 and prep.lemma not in ("tra", "between"):    # "il percorso tra A e B ha…"
                break
            last = inner[1]
        return last

    # ── verb groups ──────────────────────────────────────────────────────────────
    def verb_group(self, t: Sequence[Token], i: int, language: str) -> Optional[VerbGroup]:
        """The verb group that starts at ``i`` (its negation and pronouns included)."""
        n, j = len(t), i
        negated = reflexive = False
        while j < n and (t[j].lemma in ("non", "not", "never", "mai") and t[j].pos in ("ADV", "PART")
                         or t[j].pos == "PRON" and t[j].lemma in _CLITICS):
            negated = negated or t[j].lemma in ("non", "not", "never", "mai")
            reflexive = reflexive or t[j].lemma == "si"
            j += 1
        if j >= n or t[j].pos not in ("VERB", "AUX"):
            return None
        chain = [j]
        k = j
        while t[k].pos == "AUX":
            m = k + 1
            while m < n and (t[m].pos == "ADV" and t[m].lemma not in ("più", "meno", "molto", "così", "very", "more", "less") or t[m].pos == "PART"
                             and t[m].lemma != "'s" or t[m].pos == "PRON" and t[m].lemma in _CLITICS and language == "it"):
                negated = negated or t[m].lemma in ("non", "not", "never", "mai")
                m += 1
            if m < n and t[m].pos in ("VERB", "AUX") and (t[m].mood in ("part", "ger", "inf") or t[m].mood == "ind" and language == "en" and t[k].lemma != "be"):
                chain.append(m)
                k = m
                continue
            break
        end = k
        extra = ""
        for words, meaning in _SEMI_MODALS:
            if tuple(x.lemma for x in t[k:k + len(words)]) == words and k + len(words) < n:
                m = k + len(words)
                if t[m].pos in ("VERB", "AUX") and t[m].mood == "inf":      # "have to comply", "è in grado di elaborare"
                    chain, k, end, extra = [*chain, m], m, m, meaning
                    if t[m].pos == "AUX" and m + 1 < n and t[m + 1].pos == "VERB" and t[m + 1].mood == "part":
                        chain, k, end = [*chain, m + 1], m + 1, m + 1       # "want to be tracked"
                    break
        while end + 1 < n and t[k].pos == "AUX" and (t[end + 1].pos in ("ADV", "PART") and t[end + 1].lemma in ("not", "never", "mai")):
            end, negated = end + 1, True                   # "is not a language", "non è mai un errore"
        head = t[k]
        first = t[chain[0]]
        finite = first.mood in ("ind", "sub", "cnd", "imp", "") and not (first.mood == "" and first.pos == "VERB")
        lemmas = [t[c].lemma for c in chain]
        voice = "active"
        if len(chain) > 1 and head.mood == "part" and head.pos == "VERB":
            before = t[chain[-2]].lemma
            if before in ("essere", "venire", "andare", "be") and head.lemma not in italian.WITH_ESSERE or before == "be":
                voice = "passive"
        elif len(chain) == 1 and head.mood == "part":
            voice = "passive" if head.lemma not in italian.WITH_ESSERE else "active"
        if (reflexive or t[k].norm.endswith("si") and t[k].mood == "inf" and len(t[k].norm) > 5) and voice == "active":
            voice = "reflexive"
        modals = italian.MODALS if language == "it" else english.MODALS
        lemmas = [t[c].lemma for c in chain]
        modal = next((modals[x] for x, c in zip(lemmas, chain) if x in modals and c != chain[-1]), "") or extra
        tense, mood = first.tense or "pres", first.mood or "ind"
        aspect = ""
        if language == "it" and len(chain) > 1 and first.lemma in ("avere", "essere") and tense == "pres" and t[chain[1]].mood == "part" and (
                voice == "active" or t[chain[1]].lemma == "essere"):
            tense, aspect = "past", "perfect"
        elif language == "en" and first.lemma == "have" and len(chain) > 1:
            tense, aspect = "past", "perfect"
        if any(t[c].mood == "ger" for c in chain[1:]):
            aspect = "progressive"
        if modal == FUTURE:
            tense, modal = "fut", ""
        copula = head.pos == "AUX" and head.lemma in ("essere", "be")
        return VerbGroup(t[i].i, t[end].i, head.i, head.lemma, voice, copula, negated or first.norm.lower() == "cannot", modal, mood, tense,
                         first.person, first.number, finite, aspect)

    # ── the units of a sentence ────────────────────────────────────────────────────
    def units(self, t: Sequence[Token], language: str) -> List[Unit]:
        """Cut a tagged sentence into phrases, verb groups and joints."""
        base = t[0].i if t else 0
        out: List[Unit] = []
        i, n = 0, len(t)
        verb = ""
        while i < n:
            u = t[i]
            if u.lemma == "let" and i + 2 < n and t[i + 1].lemma == "us":
                group = self.verb_group(t, i + 2, language)
                if group is not None:                          # "Let's open the file": an order to ourselves
                    group.mood, group.finite = "imp", True
                    out.append(Unit(VG, i, group.last - base, verb=group))
                    i = group.last - base + 1
                    continue
            size = _adverbial(t, i)
            if size:
                out.append(Unit(ADVERB, i, i + size - 1, marker=" ".join(x.norm.lower() for x in t[i:i + size])))
                i += size
                continue
            compound = self._compound(t, i)
            if compound:
                i = self._prepositional(t, i, language, out, *compound)
                continue
            group = self.verb_group(t, i, language)
            if group is not None and language == "en" and group.finite:
                asked = self._question(t, group, out, language)
                if asked:
                    verb = asked.lemma
                    i = asked.last - base + 1
                    continue
            if group is not None:
                verb = group.lemma if group.voice == "active" else ""
                last = group.last - base
                unit = Unit(VG, i, last, verb=group)
                if not group.finite:
                    unit.kind = INF if group.mood == "inf" else VG
                    unit.participle, unit.gerund = group.mood == "part", group.mood == "ger"
                out.append(unit)
                i = last + 1
                if group.copula and i < n:
                    i = self._predicate(t, i, language, out)
                continue
            if u.pos == "PRON" and u.lemma in ("che", "cui", "which", "who", "whom", "that", "whose") and self._relative(t, i, out):
                owner = u.lemma == "whose" or u.lemma == "cui" and i and t[i - 1].pos == "DET"
                out.append(Unit(REL, i, i, marker="il cui" if owner else u.lemma))      # "il cui scopo è…": the clause speaks of the purpose
                i += 1
                continue
            if u.pos == "SCONJ" or u.pos == "ADV" and u.lemma in ("quando", "when") and i == 0:
                verb = ""
                out.append(Unit(SUB, i, i, marker=u.lemma))
                i += 1
                continue
            if u.pos == "CCONJ":
                out.append(Unit(AND, i, i, marker=u.lemma))
                i += 1
                continue
            if u.pos == "PUNCT" or u.pos == "SYM":
                kind = {",": COMMA, ";": STOP, ":": STOP, "(": OPEN, ")": CLOSE, "[": OPEN, "]": CLOSE, "–": COMMA, "—": COMMA}.get(u.norm, "")
                if kind:
                    out.append(Unit(kind, i, i, marker=u.norm))
                i += 1
                continue
            if (u.pos == "ADP" or u.pos == "PART" and u.lemma not in NEGATIVE) and i + 1 < n:
                i = self._prepositional(t, i, language, out)
                continue
            phrase = self.noun_phrase(t, i, language, verb=verb)
            if phrase is not None:
                out.append(Unit(NP, i, phrase.last - base, [phrase]))
                i = phrase.last - base + 1
                continue
            if u.pos == "ADJ":
                out.append(Unit(ADJP, i, i, [Phrase(u.i, u.i, u.i, u.norm)]))
            elif u.pos == "ADV" or u.pos == "PART" and u.lemma in NEGATIVE:
                out.append(Unit(ADVERB, i, i, marker=u.lemma))
            i += 1
        return _coordinate(out, t)

    def _question(self, t: Sequence[Token], group: VerbGroup, out: List[Unit], language: str) -> Optional[VerbGroup]:
        """"Does Windows support it?": the subject stands between the two verbs."""
        base = t[0].i
        head = t[group.head - base]
        if head.pos != "AUX" or any(x.kind in (NP, PP, VG) and not x.marker for x in out):
            return None
        subject = self.noun_phrase(t, group.last - base + 1, language)
        if subject is None:
            return None
        inner = self.verb_group(t, subject.last - base + 1, language) if subject.last - base + 1 < len(t) else None
        if inner is None or inner.finite:
            return None
        voice = "passive" if inner.mood == "part" and head.lemma == "be" else "active"
        out.append(Unit(NP, subject.first - base, subject.last - base, [subject]))
        asked = VerbGroup(inner.first, inner.last, inner.head, inner.lemma, voice, False, group.negated or inner.negated,
                          english.MODALS.get(head.lemma, "").replace(FUTURE, ""), "ind", "fut" if head.lemma == "will" else group.tense,
                          group.person, group.number, True, inner.aspect)
        out.append(Unit(VG, inner.first - base, inner.last - base, verb=asked))
        return asked

    @staticmethod
    def _compound(t: Sequence[Token], i: int) -> Optional[Tuple[int, str]]:
        """Length and meaning of a preposition of several words."""
        for size in (3, 2):
            meaning = _COMPOUND.get(tuple(u.lemma for u in t[i:i + size]))
            if meaning and i + size < len(t):
                return size, meaning
        return None

    @staticmethod
    def _relative(t: Sequence[Token], i: int, out: Sequence[Unit]) -> bool:
        if t[i].lemma in ("which", "who", "whom", "what") and not any(x.kind in (NP, PP, VG) for x in out):
            return False                                   # a question: "Who wrote it?"
        return any(x.kind in (NP, PP) for x in out)

    def _prepositional(self, t: Sequence[Token], i: int, language: str, out: List[Unit], size: int = 1, meaning: str = "") -> int:
        """"da Microsoft", "per organizzare i dati", "to protect the network"."""
        base = t[0].i
        prep, j = t[i], i + size
        if j + 1 < len(t) and t[j].norm in ("“", "«", '"'):
            j += 1                                         # "dentro «Italiano»"
        lemma = meaning or prep.lemma
        group = self.verb_group(t, j, language) if j < len(t) else None
        if group is not None and not group.finite and (group.mood != "part" or lemma == "to"):
            out.append(Unit(INF, i, group.last - base, verb=group, preposition=lemma, gerund=group.mood == "ger"))
            return group.last - base + 1
        phrase = self.noun_phrase(t, j, language) if j < len(t) else None
        if phrase is None and j < len(t) and t[j].pos == "PRON" and t[j].lemma in ("cui", "which", "whom", "whose"):
            out.append(Unit(REL, i, j, marker=t[j].lemma, preposition=lemma))
            return j + 1
        if phrase is None:
            return i + size
        phrase.preposition = lemma
        if not phrase.determiner and t[j - 1].number:
            phrase.determiner = "il"
        out.append(Unit(PP, i, phrase.last - base, [phrase], preposition=lemma))
        return phrase.last - base + 1

    def _predicate(self, t: Sequence[Token], i: int, language: str, out: List[Unit]) -> int:
        """What follows "è": a noun with all its complements, or an adjective with its own."""
        base, n = t[0].i, len(t)
        start = i
        if i < n and t[i].norm.lower() in ("where", "when", "how", "why", "what", "whether", "dove", "quando", "perché", "ciò", "come", "like", "as"):
            return start                                   # "which is where…", "è come…": it does not say what the thing is
        while i < n and t[i].pos == "ADV" and t[i].lemma not in _MEASURE and t[i].lemma not in ("come", "like", "as", "così"):
            i += 1
        if i + 2 < n and t[i].pos == "NUM" and t[i + 1].lemma in ("volta", "time") and (t[i + 2].norm.lower() in _MEASURE or t[i + 2].pos == "ADJ"):
            i += 2                                         # "100 volte più veloce"
        if i < n and (t[i].pos == "ADJ" or t[i].norm.lower() in _MEASURE) or i < n and t[i].pos == "VERB" and t[i].mood == "part":
            phrase = self.noun_phrase(t, i, language, True) if t[i].pos == "ADJ" and i + 1 < n and t[i + 1].pos in ("NOUN", "PROPN") else None
            if phrase is None:
                j = i
                while j < n and (t[j].pos == "ADJ" or t[j].norm.lower() in _MEASURE):
                    j += 1
                last = j - 1
                while last + 1 < n and t[last + 1].pos == "ADP":
                    inner = self._core(t, last + 2, language) if last + 2 < n else None
                    if inner is None:
                        break
                    last = self._complements(t, inner[0], inner[1], language, True)
                if j == i:
                    return start
                out.append(Unit(ADJP, i, last, [Phrase(t[i].i, t[last].i, t[j - 1].i, label_of(t[i:last + 1]))]))
                return last + 1
            out.append(Unit(NP, i, phrase.last - base, [phrase]))
            return phrase.last - base + 1
        if language == "en" and i + 1 < n and t[i].pos == "NOUN" and t[i].number != "p" and t[i + 1].pos == "ADJ" and (i + 2 == n or t[i + 2].pos in ("PUNCT", "CCONJ", "SCONJ", "ADP")):
            out.append(Unit(ADJP, i, i + 1, [Phrase(t[i].i, t[i + 1].i, t[i + 1].i, label_of(t[i:i + 2]))]))
            return i + 2                                   # "names are case sensitive"
        phrase = self.noun_phrase(t, i, language, True) if i < n else None
        if phrase is None:
            return start
        out.append(Unit(NP, i, phrase.last - base, [phrase]))
        return phrase.last - base + 1


def _qualifies(u: Token) -> bool:
    """An adjective, or a word that works as one before a noun: "encrypted", "closed-source"."""
    return u.pos in ("ADJ", "NUM") or u.mood == "part" or "-" in u.norm and u.pos == "NOUN"


def _noun_ahead(t: Sequence[Token], j: int) -> bool:
    while j < len(t) and (_qualifies(t[j]) or j + 1 < len(t) and (t[j].norm == "," or t[j].lemma in ("and", "or")) and _qualifies(t[j + 1])):
        j += 1
    return j < len(t) and t[j].pos in ("NOUN", "PROPN") or 0 < j <= len(t) and t[j - 1].pos == "NOUN"


def _adverbial(t: Sequence[Token], i: int) -> int:
    """How many words from ``i`` make an adverb: "di solito", "for example", "in modo selettivo"."""
    if i + 2 < len(t) and t[i].lemma == "in" and (t[i + 1].lemma in ("modo", "maniera") and t[i + 2].pos == "ADJ" or t[i + 2].lemma in ("way", "manner") and t[i + 1].pos == "ADJ"):
        return 3
    return next((size for size in (3, 2) if tuple(x.norm.lower() for x in t[i:i + size]) in _ADVERBIAL), 0)


def _fits(a: Token, b: Token) -> bool:
    return not (a.gender and b.gender and a.gender != b.gender or a.number and b.number and a.number != b.number)


#: What opens a phrase and is not part of the name: articles, "quale", "ogni", "nessuno" (the negation is kept apart).
_OPENERS = _ARTICLES | frozenset("di quale che nessuno ogni ciascuno tutto qualsiasi qualunque which what no each every all".split())


def label_of(tokens: Sequence[Token]) -> str:
    """The words of a phrase as a name: without the article that opens it."""
    words = [u for u in tokens]
    while len(words) > 1 and (words[0].pos == "DET" and words[0].lemma in _OPENERS or words[0] is not tokens[0] and tokens[0].lemma in ("uno", "a") and words[0].lemma in ("solo", "unico", "singolo", "single")):
        words = words[1:]
    out = ""
    for u in words:
        glue = not out or out.endswith("'") or u.norm in (",", ".", ")", "»", "”", "%") or out[-1:] in "(«“" or u.norm.startswith("'") or u.norm == "n't"
        out += ("" if glue else " ") + u.norm
    for opened, closed in (("«", "»"), ("“", "”")):
        if (opened in out) != (closed in out):
            out = out.replace(opened, "").replace(closed, "")
    if words and words[0] is tokens[0] and words[0].pos not in ("PROPN", "X") and words[0].norm[1:].islower() and not words[0].lemma[:1].isupper():
        out = out[:1].lower() + out[1:]                    # "Administrators must…": a capital only because it opens; "il Duomo" keeps its own
    return out


NEGATIVE = frozenset(("non", "not", "nemmeno", "neppure", "neanche", "né", "nor", "never", "mai"))


def _coordinate(units: List[Unit], t: Sequence[Token]) -> List[Unit]:
    """Join "testi, immagini e collegamenti" into one unit with three phrases."""
    out: List[Unit] = []
    i = 0
    seen_verb = False
    while i < len(units):
        u = units[i]
        seen_verb = seen_verb or u.kind == VG
        if u.kind in (NP, PP) and not u.phrase.pronoun:
            members, j = list(u.phrases), i
            pending: List[Phrase] = []
            k = i + 1
            while k + 1 < len(units) and units[k].kind in (COMMA, AND):
                step = k + 1
                last_link = units[k].kind == AND
                if units[k].kind == COMMA and units[step].kind == AND and step + 1 < len(units):
                    last_link, step = True, step + 1
                if last_link and units[step].kind == ADVERB and step + 1 < len(units) and units[step].marker not in NEGATIVE:
                    step += 1                                      # "la co-presenza e soprattutto la semisincronia"
                if any(x.kind == AND and x.marker in ("ma", "but", "però") for x in units[k:step]):
                    break                                          # "i dati, ma non il tempo": the second is not like the first
                item = units[step]
                same = item.kind == u.kind and (u.kind == NP or item.preposition == u.preposition) or u.kind == PP and item.kind == NP
                if not same or item.phrase.pronoun or units[k].marker in ("ma", "but", "però") or (item.kind == PP and u.kind == NP):
                    break
                pending += item.phrases
                if last_link:
                    after = units[step + 1] if step + 1 < len(units) else None
                    # "legge i dati e Marco scrive": the second noun is the subject of what follows
                    if after is not None and after.kind == VG and after.verb.finite and seen_verb:
                        break
                    members += pending
                    pending, j = [], step
                k = step + 1
            if len(members) > len(u.phrases):
                first = members[0]
                if t[0].language == "en" and t[first.head - t[0].i].pos == "NOUN" and t[first.head - t[0].i].number == "s" and not members[-1].determiner and (
                        first.determiner == "a" or not first.determiner and " " not in first.label and " " in members[-1].label):
                    first.within = members[-1].label                   # "company and university VPNs", "an image composition and editing program"
                inside = t[first.head - t[0].i + 1:first.last - t[0].i + 1]
                if first.determiner and any(x.pos == "ADP" and x.lemma in _OF for x in inside):
                    for p in members[1:]:                              # "the owners of Norvik and Orvex lamps": of whom, or what?
                        p.within = "" if p.determiner else first.label
                if u.kind == PP:
                    for p in members:
                        p.preposition = p.preposition or u.preposition
                u = Unit(u.kind, u.first, units[j].last, members, preposition=u.preposition)
                i = j
        out.append(u)
        i += 1
    return out
