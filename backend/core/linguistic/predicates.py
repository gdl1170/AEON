"""PredicateNormalizationEngine: one relation, whatever words say it.

"Microsoft ha sviluppato Excel" and "Excel è stato sviluppato da Microsoft" are
the same relation, Excel DEVELOPED_BY Microsoft. The vocabulary lives in
``data/predicates.json``: name, definition, direction, inverse, allowed types and
the expressions that state it. An expression that also needs something of its
arguments ("creare" is DEVELOPED_BY only when a named maker does it) says so with
a condition. What the vocabulary does not hold stays without a predicate: it is
never forced into the nearest one.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from core.linguistic.contracts import FACT, IMPLICIT, NEGATED, OPINION, ProposedRelation, Proposition, Token
from core.linguistic.grammar import AMOUNTS
from core.linguistic.morphology import DATA
from core.quality.taxonomy import ancestors

VOICES = {"active": "", "passive": "p", "reflexive": "r"}


@lru_cache(maxsize=1)
def vocabulary() -> Dict[str, Any]:
    with open(os.path.join(DATA, "predicates.json"), encoding="utf-8") as fh:
        return json.load(fh)


@dataclass(frozen=True)
class Expression:
    """"basare su/p >": the verb, how it is used, which way it points."""

    words: str
    voice: str            # "" active, p passive, r reflexive, c copula
    sign: str             # > same order, < swapped, @ between object and complement
    condition: str
    predicate: str
    language: str


def read_expression(text: str, predicate: str, language: str) -> Expression:
    words, _, condition = text.partition("?")
    parts = words.split()
    sign = parts.pop()
    if sign not in "<>@" or not parts:
        raise ValueError(f"{predicate}: espressione non valida «{text}»")
    last, _, voice = parts[-1].partition("/")
    return Expression(" ".join(parts[:-1] + [last]), voice, sign, condition.strip(), predicate, language)


#: "Il kernel è una parte del sistema": the noun after "è" says the relation.
_RELATIONAL_NOUNS: Dict[str, Tuple[str, str]] = {
    **dict.fromkeys(("componente", "parte", "elemento", "pezzo", "porzione", "component", "part", "element", "piece", "portion"), ("PART_OF", ">")),
    **dict.fromkeys(("capitale", "capoluogo", "capital"), ("CAPITAL_OF", ">")),
    **dict.fromkeys(("sinonimo", "synonym"), ("SAME_AS", ">")),
    **dict.fromkeys(("creatore", "autore", "autrice", "inventore", "fondatore", "ideatore", "progettista", "creator", "author", "inventor",
                     "founder", "designer"), ("DEVELOPED_BY", "<")),
    **dict.fromkeys(("causa", "cause"), ("CAUSES", ">")),
}
#: Classes that say nothing without what follows them.
EMPTY_CLASSES = frozenset("""quantità quantity amount measure misura insieme modo cosa elemento valore parte serie sequenza gruppo elenco tipo forma mezzo maniera raccolta combinazione numero
set way thing element value part series sequence group list type form means one collection combination number""".split())
#: "una regione dell'Italia", "la vetta più alta delle Alpi": a piece of the place that is named.
_TERRITORY = frozenset("""arcipelago isola penisola regione provincia città comune paese stato nazione continente catena massiccio valle pianura altopiano deserto mare
lago fiume monte montagna collina vulcano golfo baia stretto foresta parco distretto contea repubblica regno frazione quartiere sobborgo villaggio borgo vetta cima picco punta
archipelago island peninsula region province city town village country state nation continent range valley plain plateau desert sea lake river mountain hill volcano gulf
bay strait forest park district county neighborhood peak summit""".split())
#: Who invents something invents the kind, not one of them.
_INVENTS = frozenset("inventare ideare invent devise".split())
_DATA = frozenset("""dato informazione file valore record testo documento messaggio impostazione stato byte bit programma istruzione pagina immagine codice password chiave copia cronologia
risultato data information value text document message setting state status program instruction page image code key copy history result configuration configurazione""".split())
_SAME = frozenset(("stesso", "same"))
#: What a thing does once, when the sentence is a story in the past.
_MOMENTARY = frozenset(("CROSSES", "LOCATED_IN", "USES", "READS", "WRITES", "CONNECTS_TO", "HAS_PROPERTY", "CONTAINS", "CONTROLS"))
_TITLES = frozenset("signor signore signora signorina sig sig. mr mrs ms miss mister mr. mrs. ms.".split())
_PARTICLES = frozenset("van von de di del della da d' der den la le & e and".split())
#: Classes too wide to say something without what follows: "una tecnica che permette ai cuochi di…".
VAGUE_CLASSES = frozenset("""strumento tecnica metodo sistema strategia processo oggetto meccanismo fenomeno caratteristica fattore approccio concetto classe struttura formato componente
class structure format component tool technique method system strategy process object mechanism phenomenon feature factor approach concept
ambiente contesto situazione settore ambito campo environment context situation area field""".split())
#: "è un tipo di poligono": the class is what follows.
_WRAPPERS = frozenset("tipo specie forma varietà genere esempio categoria classe type kind sort form example variety".split())


#: How a program written in a language is run.
_EXECUTION = frozenset("interpretato compilato interpreted compiled".split())
_LANGUAGES = frozenset("linguaggio language".split())
#: What people think of a thing, not what it is.
_PRAISE = frozenset("""popolare diffuso famoso noto importante potente principale semplice facile bello ottimo eccellente popular widespread famous important powerful main simple easy
great excellent common well-known""".split())
#: "among students": who thinks it.
_AMONG = frozenset("tra fra among amongst".split())


class PredicateNormalizationEngine:
    """``type_of(label)`` gives (type, how sure); ``is_name(label)`` tells names from nouns."""

    #: Words up to which a name keeps what narrows it.
    WHOLE = 8

    def __init__(self, type_of: Optional[Callable[[str], Tuple[str, str]]] = None,
                 is_name: Optional[Callable[[str], bool]] = None, extra: Iterable[Tuple[str, str, str]] = ()) -> None:
        """``extra``: (expression, predicate, language) a person added to the vocabulary."""
        data, added = vocabulary(), list(extra)
        self.version = f"predicates/{data['version']}" + (f"+{len(added)}" if added else "")
        self.definitions: Dict[str, Dict[str, Any]] = {p["id"]: p for p in data["predicates"]}
        self._type_of = type_of or (lambda label: ("OTHER", "unknown"))
        self.is_name = is_name or (lambda label: False)
        self._by_words: Dict[Tuple[str, str], List[Expression]] = {}
        self.light: Dict[str, List[str]] = {}
        listed = [(text, p["id"], language) for p in data["predicates"] for language, texts in p["expressions"].items() for text in texts]
        for text, predicate, language in listed + added:
            e = read_expression(text, predicate, language)
            self._by_words.setdefault((e.words, e.voice), []).append(e)
            if e.words.count(" ") == 2:                              # "fare parte di"
                self.light.setdefault(e.words.rsplit(" ", 1)[0], []).append(e.words.rsplit(" ", 1)[1])

    def governs(self, verb: str, preposition: str, voice: str = "") -> bool:
        """Does the vocabulary know this verb with this preposition?"""
        return (f"{verb} {preposition}", voice) in self._by_words

    def expressions(self, words: str, voice: str = "") -> List[Expression]:
        return self._by_words.get((words, voice), [])

    # ── from a proposition to a relation ───────────────────────────────────────────
    def normalize(self, p: Proposition, tokens: Sequence[Token]) -> List[ProposedRelation]:
        copula = p.verb.split(" ")[0] in ("essere", "be")
        found: List[ProposedRelation] = []
        if copula and p.object is not None and " " not in p.verb:
            p, extra = self._qualities(p, tokens)
            found += self._copula(p, tokens)
            if found and found[0].predicate in ("INSTANCE_OF", "IS_A"):
                return [r for r in found[:1] + extra + self._implied(p, tokens) if r.subject and r.object]
        elif copula and p.object is not None:
            found += self._copula(p, tokens)
            if found and found[0].predicate in ("INSTANCE_OF", "IS_A"):
                return [r for r in found[:1] + self._implied(p, tokens) if r.subject and r.object]
        voice = "c" if copula else VOICES.get(p.voice, "")
        if voice == "p" and " " not in p.verb:
            voice = ""                                               # the agent is already the subject
        for e in self.expressions(p.verb, voice) or (self.expressions(p.verb, "") if voice == "r" and p.subject is not None else []):
            if e.sign != "@" and not (copula and " " not in e.words) and not (voice == "r" and not e.voice and e.sign == "<") and self._holds(e, p, tokens):      # "il percorso si sviluppa…" makes nothing
                r = self._relation(p, e.predicate, e.sign, e, tokens)
                verb, _, rest = r.object.partition(" ")
                if e.predicate == "USED_FOR" and verb in ("programmare", "program", "programming") and rest:      # "è usato per programmare la scheda"
                    r = self._relation(p, "USED_TO_PROGRAM", e.sign, e, tokens, _bare(rest))
                found.append(r)
        for preposition, phrase in p.arguments:
            for e in self.expressions(f"{p.verb} {preposition}", "p" if p.voice == "passive" else ""):
                if e.sign == "@" and p.object is not None:
                    found.append(self._build(p, e.predicate, p.object.label, phrase.label, e.words, tokens))
        return [r for r in found if r.subject and r.object][:1]      # half a relation is not proposed: ``errors`` reports it

    def _copula(self, p: Proposition, tokens: Sequence[Token]) -> List[ProposedRelation]:
        assert p.object is not None
        if " " in p.verb:
            return []
        head = next((t for t in tokens if t.i == p.object.head), None)
        never = p.subject is not None and p.subject.determiner in ("nessuno", "no") and p.status == NEGATED
        beside = [t for t in tokens if head is not None and head.lemma in ("vicino", "close") and head.pos == "ADJ" and head.i < t.i <= p.object.last]
        if len(beside) > 1 and beside[0].lemma in ("a", "to"):       # "è vicino a Napoli"
            from core.linguistic.grammar import label_of
            return [self._relation(p, "NEAR", ">", None, tokens, label_of(beside[1:]))]
        if head is None or head.pos not in ("NOUN", "PROPN", "X") and not (never and head.pos == "ADJ"):
            return []                                                # an adjective says a property
        if head.lemma in ("volta", "time") and any(t.pos == "NUM" for t in tokens if p.object.first <= t.i < p.object.head):
            return []                                                # "sono tre volte più pesanti delle altre"
        of = complement_of(p.object, tokens)
        if any(t.lemma in _SAME and p.object.first <= t.i < p.object.head for t in tokens):      # "lo stesso prodotto di Y", "the same thing as Y"
            other = of or next((phrase.label for k, phrase in p.arguments if k in ("as", "di")), "")
            return [self._relation(p, "SAME_AS", ">", None, tokens, other)] if other else []
        noun = _RELATIONAL_NOUNS.get(head.lemma)
        after = [t for t in tokens if p.object.head < t.i <= p.object.last]
        at = next((n for n, t in enumerate(after[:-1]) if t.pos == "ADP"), None)
        stuff = noun is not None and noun[0] == "PART_OF" and at is not None and not after[at].number and after[at + 1].pos in ("NOUN", "ADJ") and (
            head.lemma == "piece" or head.language == "it" and p.object.determiner)      # "a piece of software", "un componente di raffreddamento": what it is, not of what
        if noun and of and not stuff:
            return [self._relation(p, noun[0], noun[1], None, tokens, of)]
        plain = next((t.lemma in ("di", "of") for t in tokens if t.i == p.object.head + 1), False)
        target = of if head.lemma in _WRAPPERS | {"piece"} and of and plain else p.object.label
        opening = next((t for t in tokens if t.i == p.object.first), None)
        if opening is not None and opening.pos == "NUM" and " " in target:
            target = target.split(" ", 1)[1]                         # "Java e Python sono due linguaggi": each of them is one
        name = p.subject is not None and self._named(p.subject.label, p.subject.head, tokens)
        if never and not name:
            r = self._relation(p, "DISJOINT_WITH", ">", None, tokens, target)      # "Nessun pesce è un mammifero": it holds for the two classes
            r.status, r.negated = FACT, False
            return [r]
        return [self._relation(p, "INSTANCE_OF" if name else "IS_A", ">", None, tokens, target)]

    def _qualities(self, p: Proposition, tokens: Sequence[Token]) -> Tuple[Proposition, List[ProposedRelation]]:
        """What "è un linguaggio …" adds to the class: how it runs, what it programs, what people think of it."""
        from core.linguistic.grammar import label_of

        assert p.object is not None
        o, subject = p.object, p.subject.label if p.subject else ""
        inside = [t for t in tokens if o.first <= t.i <= o.last]
        at = next((n for n, t in enumerate(inside) if t.i == o.head), 0)
        extra: List[ProposedRelation] = []
        language = inside[at].lemma in _LANGUAGES if inside else False
        rest = [t for t in tokens if t.i > o.head]
        rest = rest[:next((n for n, t in enumerate(rest) if t.pos in ("PUNCT", "CCONJ", "SCONJ", "PRON", "AUX")), len(rest))]
        purpose = next((n for n in range(len(rest) - 2) if rest[n].lemma in ("per", "for") and rest[n + 1].lemma in ("programmare", "program", "programming")), -1)
        if language:
            extra += [self._build(p, "HAS_EXECUTION_MODEL", subject, t.norm, p.verb, tokens, "essere") for t in inside if t.norm.lower() in _EXECUTION][:1]
        if language and purpose >= 0:
            extra.append(self._build(p, "USED_TO_PROGRAM", subject, label_of(rest[purpose + 2:]), p.verb, tokens, "essere"))
            kind = "programming language" if inside[at].language == "en" else "linguaggio di programmazione"
            return replace(p, object=replace(o, last=o.head, label=kind)), extra
        start = next((n for n, t in enumerate(inside[:at + 1]) if t.pos not in ("DET", "ADV") and t.lemma.lower() not in _PRAISE), 0) if o.determiner in ("uno", "a") else 0
        praise = [t for t in inside[:start] if t.lemma.lower() in _PRAISE]
        end = next((n for n, t in enumerate(inside) if n > at and t.pos == "ADP" and t.lemma in _AMONG), len(inside)) if praise else len(inside)
        if not praise:
            return p, extra
        said = self._build(p, "HAS_PROPERTY", subject, " ".join(t.norm for t in inside[:start] if t.pos != "DET"), p.verb, tokens, "essere")
        said.status, said.reason = OPINION, "è un giudizio riportato dalla fonte, non un fatto misurato"
        kept = inside[start:end]
        return replace(p, object=replace(o, first=kept[0].i, last=kept[-1].i, label=label_of(kept))), extra + [said]

    def _implied(self, p: Proposition, tokens: Sequence[Token]) -> List[ProposedRelation]:
        """"La Toscana è una regione dell'Italia centrale" also says, without saying it, that it is a part of Italy."""
        assert p.object is not None
        inside = [t for t in tokens if p.object is not None and p.object.first <= t.i <= p.object.last]
        head = next((t for t in inside if t.i == p.object.head), None)
        at = next((n for n, t in enumerate(inside[:-1]) if t.pos == "ADP" and t.lemma in ("di", "of") and inside[n + 1].pos in ("PROPN", "DET")), None)
        if head is None or head.lemma not in _TERRITORY or at is None or p.status not in (FACT, IMPLICIT):
            return []
        named = []
        for t in inside[at + 1:]:
            if t.pos == "PROPN":
                named.append(t.norm)
            elif named or t.pos != "DET":
                break
        if not named:
            return []
        r = self._build(p, "PART_OF", p.subject.label if p.subject else "", " ".join(named), p.verb, tokens, "implicita")
        r.status, r.explicit = IMPLICIT, False
        r.issues = [i for i in r.issues if i["code"] != "NARROWED"]
        r.reason = f"«{head.lemma}» di un luogo ne è una parte: la frase lo lascia capire"
        return [r]

    def _relation(self, p: Proposition, predicate: str, sign: str, e: Optional[Expression], tokens: Sequence[Token], obj: str = "") -> ProposedRelation:
        left = p.subject.label if p.subject else ""
        right = obj or (p.object.label if p.object else "")
        if e is not None and p.object is not None and p.object_whole is None:
            head = next((t for t in tokens if t.i == p.object.head), None)
            of = complement_of(p.object, tokens) if head is not None and head.lemma in AMOUNTS and p.object.determiner in ("uno", "a", "") else ""
            right = of or right                                      # "supports a number of paper sizes"
        if sign == "<":
            left, right = right, left
        return self._build(p, predicate, left, right, e.words if e else p.verb, tokens, "espressione" if e else "essere" if not obj or obj == (p.object.label if p.object else "") else "nome")

    def _build(self, p: Proposition, predicate: str, left: str, right: str, words: str, tokens: Sequence[Token],
               way: str = "espressione") -> ProposedRelation:
        d = self.definitions[predicate]
        r = ProposedRelation(left, predicate, right, p.status, d["graph"], d["swapped"], p.id, span=p.span, explicit=p.explicit,
                             reason=f"«{words}» esprime {predicate}: {d['definition']}",
                             negated=p.negated, condition=p.condition, attributed_to=p.attributed_to, way=way)
        for role, value, allowed in (("soggetto", left, d["subject_types"]), ("oggetto", right, d["object_types"])):
            kind, sure = self._type_of(value) if value and allowed else ("OTHER", "unknown")
            if allowed and kind != "OTHER" and sure in ("stated", "named") and not set(ancestors(kind)) & set(allowed):
                r.issues.append({"code": "TYPE_MISMATCH", "message": f"{predicate} non ammette come {role} un elemento di tipo {kind}"})
        r.issues += [{"code": code, "message": message} for code, message in p.problems]
        made = p.object if predicate == "DEVELOPED_BY" and p.object is not None and p.object.label == left else None
        if made is not None and made.determiner in ("il", "the", "questo", "this") and " " not in left and p.verb not in _INVENTS and not self._named(left, made.head, tokens):
            r.issues.append({"code": "WHICH_ONE", "message": f"la frase non dice di quale «{left}» parla"})
        who = next((t for t in tokens if p.subject is not None and t.i == p.subject.head), None)
        if who is not None and p.voice == "active" and p.tense == "past" and p.aspect != "perfect" and who.pos == "NOUN" and predicate in _MOMENTARY:
            r.issues.append({"code": "ONCE", "message": "la frase racconta che cosa è successo una volta"})      # "il gatto si alzò e attraversò il prato"
        if any(t.lemma in _TITLES for t in tokens if p.subject is not None and p.subject.first <= t.i <= p.subject.last) and p.tense == "pres":
            r.issues.append({"code": "CHARACTER", "message": f"«{left}» sembra il personaggio di un esempio"})      # "Il signor Ugo ha molta sete"
        if p.subject is None and p.voice == "active" and left and p.object is not None and left == p.object.label:
            r.issues.append({"code": "NO_SUBJECT", "message": "la frase dice che cosa fare, non com'è"})
        r.subject_determiner, r.object_determiner = (next((x.determiner for x in (p.subject, p.object) if x is not None and x.label == value), "") for value in (left, right))
        for whole, value in ((p.subject_whole, p.subject), (p.object_whole, p.object)):
            if whole is None or value is None or value.label not in (left, right):
                continue
            inside = [t for t in tokens if value.last < t.i <= whole.last]
            if len(whole.label.split()) <= self.WHOLE and not any(t.pos in ("VERB", "AUX") and t.mood in ("ind", "sub", "cnd") for t in inside):
                if r.subject == value.label:                         # "un tipo chiamato tupla": short enough to be the name
                    r.subject = whole.label
                else:
                    r.object = whole.label
            elif value is p.object and value.determiner in ("", "uno", "a") and next((t.lemma for t in tokens if t.i == value.head), "") not in (EMPTY_CLASSES if " " in value.label else EMPTY_CLASSES | VAGUE_CLASSES):
                continue                                             # "a name which allows…" is a name: with "the" it would be that one only
            else:
                r.issues.append({"code": "NARROWED", "message": f"nella frase «{value.label}» è più preciso: «{whole.label}»"})
        return r

    # ── conditions ──────────────────────────────────────────────────────────────────
    def _named(self, label: str, head: int, tokens: Sequence[Token]) -> bool:
        token = next((t for t in tokens if t.i == head), None)
        return bool(token and token.pos == "PROPN") or self.is_name(label)

    def _holds(self, e: Expression, p: Proposition, tokens: Sequence[Token]) -> bool:
        if not e.condition:
            return True
        subject, obj = p.subject, p.object
        kind_s = self._type_of(subject.label)[0] if subject else "OTHER"
        kind_o = self._type_of(obj.label)[0] if obj else "OTHER"
        wide_o, wide_s = set(ancestors(kind_o)), set(ancestors(kind_s))
        made = next((t for t in tokens if obj is not None and t.i == obj.head), None)
        if e.condition == "maker" and made is not None and made.pos == "NOUN" and made.number != "p" and kind_o == "OTHER" and obj is not None and not obj.determiner:
            return False                                             # "Mario ha creato confusione"
        if e.condition == "maker":                                   # a person or a company, not Excel nor newLine()
            named = subject is not None and self._named(subject.label, subject.head, tokens)
            return subject is not None and ("ORGANIZATION" in wide_s or named and ("PERSON" in wide_s or kind_s == "OTHER" and all(
                w[:1].isupper() and w[1:].islower() or w in _PARTICLES for w in subject.label.split())))
        if e.condition == "named":
            return subject is not None and (self._named(subject.label, subject.head, tokens) or "ORGANIZATION" in wide_s)
        if e.condition == "class":                                   # "appartiene alla classe degli aracnidi", not "appartiene a Marta"
            return obj is not None and not self._named(obj.label, obj.head, tokens) and not {"PERSON", "ORGANIZATION"} & wide_o
        if e.condition == "name":
            return subject is not None and self._named(subject.label, subject.head, tokens)
        if e.condition == "need":                                    # "il browser richiede la pagina al server": it asks for it
            return not any(k in ("a", "tramite", "via", "mediante", "attraverso", "to", "through") for k, _ in p.arguments)
        if e.condition == "event":                                   # "a script is triggered by events": it starts, it is not an effect
            return not {"SOFTWARE", "HARDWARE", "TECHNOLOGY", "DOCUMENT"} & wide_o and not (made is not None and made.lemma in ("script", "action", "azione", "function", "funzione", "event", "evento"))
        if e.condition in ("data", "goods"):                         # "conserva i dati" writes them, "conserva gli alimenti" keeps them
            return obj is not None and (made is not None and made.lemma in _DATA) == (e.condition == "data")
        if e.condition == "language":
            return kind_o == "PROGRAMMING_LANGUAGE" or obj is not None and self._named(obj.label, obj.head, tokens) and not {"PLACE", "PERSON"} & wide_o
        if e.condition == "software":
            return bool({"SOFTWARE", "HARDWARE", "TECHNOLOGY"} & wide_o)
        if e.condition == "machine":                                 # "il computer esegue Linux", not "l'utente esegue il programma"
            return bool({"SOFTWARE", "TECHNOLOGY"} & wide_o) and bool({"HARDWARE", "SOFTWARE", "TECHNOLOGY"} & wide_s)
        if e.condition == "part":
            return bool({"HARDWARE"} & wide_o) and not {"PERSON", "ORGANIZATION"} & wide_s and subject is not None
        if e.condition == "thing":
            return obj is not None and not {"PERSON", "ORGANIZATION", "LIVING_THING"} & wide_s and "PERSON" not in wide_o
        if e.condition == "object":
            return obj is not None
        if e.condition == "there":                                   # "nacque a Pisa", not "nacque nel 1564" nor "il Po nasce in Piemonte"
            return p.tense in ("past", "impf") and obj is not None and "PERSON" not in wide_o and ("PLACE" in wide_o or self._named(obj.label, obj.head, tokens))
        if e.condition == "place":
            inside = [t for t in tokens if obj is not None and obj.head < t.i <= obj.last]
            of_a_place = len(inside) > 1 and inside[0].lemma in ("di", "of") and inside[1].pos == "PROPN"      # "il centro di Roma"
            return obj is not None and "PERSON" not in wide_o and bool({"PLACE", "ORGANIZATION"} & wide_o or of_a_place or self._named(obj.label, obj.head, tokens))
        if e.condition == "now":
            return p.tense == "pres"
        return False                                                 # "?never": only a person can tell


def _bare(label: str) -> str:
    """The name without its article: "la scheda Norvik"."""
    first, _, rest = label.partition(" ")
    return rest if rest and first.lower() in ("il", "lo", "la", "i", "gli", "le", "un", "uno", "una", "the", "a", "an") else label


def complement_of(phrase: Any, tokens: Sequence[Token]) -> str:
    """"componente del computer" -> "computer"; "" when the noun has no "di"."""
    from core.linguistic.grammar import label_of

    inside = [t for t in tokens if phrase.head < t.i <= phrase.last]
    for n, t in enumerate(inside):
        if t.pos == "ADP" and t.lemma in ("di", "of") and n + 1 < len(inside):
            return label_of(inside[n + 1:])
        if t.pos not in ("ADJ", "ADV"):
            break
    return ""
