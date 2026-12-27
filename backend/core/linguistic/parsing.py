"""SemanticParsingEngine: who does what to whom, and how it is said.

It turns the phrases and verbs of a sentence into propositions, active or
passive alike, and tells a fact from a negation, a possibility, a condition, a
question, an order or an opinion. It reads what is written: a sentence without a
finite verb states nothing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import List, Optional, Sequence, Tuple

from core.linguistic.contracts import (
    CONDITION,
    FACT,
    FUTURE,
    HYPOTHESIS,
    IMPLICIT,
    INSTRUCTION,
    INTENTION,
    NEGATED,
    OBLIGATION,
    OPINION,
    PAST,
    POSSIBILITY,
    QUESTION,
    Phrase,
    Proposition,
    Token,
    VerbGroup,
)
from core.linguistic.grammar import (
    _COMPLETED_BY,
    _NUMBERED,
    ADJP,
    ADVERB,
    AND,
    CLOSE,
    COMMA,
    INF,
    NEGATIVE,
    NP,
    OPEN,
    PP,
    REL,
    STOP,
    SUB,
    VG,
    Unit,
    label_of,
)
from core.linguistic.predicates import EMPTY_CLASSES, VAGUE_CLASSES, PredicateNormalizationEngine
from core.linguistic.text import QUESTION as QUESTION_MARK

PARSING_VERSION = "parsing/2"
MAIN, RELATIVE, SUBORDINATE, REPORTED, REDUCED, GERUND = "main", "relative", "subordinate", "reported", "reduced", "gerund"
CONDITIONAL, APPOSITION = "condition", "apposition"


def _w(text: str) -> frozenset:
    return frozenset(text.split())


_WHEN = _w("quando when whenever")                                   # "when a script is triggered…" does not say that it always is
_RELATIVES = _w("che that which who")
_IF = _w("se qualora purché if unless whether") | _WHEN
_SO_THAT = _w("affinché affinchè lest")
_BELIEVES = _w("""credere pensare ritenere sostenere affermare dichiarare dire giudicare considerare sperare temere suggerire consigliare
believe think claim argue state say consider maintain suggest hope feel recommend declare""")
_SUPPOSES = _w("ipotizzare supporre presumere assumere immaginare sospettare assume suppose hypothesize presume suspect imagine")
_SEEMS = _w("sembrare parere possibile probabile improbabile seem appear possible likely unlikely probable")
_MUST = _w("necessario obbligatorio indispensabile opportuno bisognare occorrere necessary required mandatory essential")
_WANTS = _w("volere desiderare chiedere pretendere want wish ask demand require")
_PERHAPS = _w("forse probabilmente possibilmente eventualmente perhaps maybe possibly probably potentially")
_PRESUMABLY = _w("presumibilmente apparentemente ipoteticamente presumably apparently allegedly supposedly hypothetically")
_NO = _w("nessuno no neither none nor")
_EVERY = _w("tutto ogni ciascuno all every each")                    # "Non tutti i dispositivi supportano…"
_SAYS_WHO = _w("secondo stando") | {"according to"}
_BY = _w("da by")
#: States, not events: in the past they may no longer hold.
_STATES = _w("""essere avere supportare contenere includere comprendere possedere usare utilizzare richiedere necessitare dipendere appartenere
funzionare girare gestire permettere consentire servire significare risiedere consistere costituire basare rappresentare offrire fornire
costare vivere abitare esistere trovare
be have support contain include comprise own use require need depend belong run work manage allow enable permit serve mean lie reside consist
constitute represent offer provide cost live exist base locate""")
#: Verbs whose subject comes after them: "esistono due tipi di memoria".
_SUBJECT_AFTER = _w("""esistere nascere mancare bastare occorrere arrivare seguire apparire accadere succedere sorgere emergere restare rimanere
servire capitare avvenire exist""")
#: "allow somebody to do something", "consentire a qualcuno di fare qualcosa".
_LETS = _w("""allow enable permit let help cause force ask get teach encourage consentire permettere impedire chiedere vietare insegnare""")
#: Nouns that mean little without the action that follows them.
_WANTS_ACTION = _w("""responsabilità capacità possibilità compito scopo obiettivo modo maniera mezzo tempo bisogno necessità rischio vantaggio difficoltà diritto dovere permesso
opportunità intenzione decisione abitudine tentativo facoltà occasione strumento metodo sistema
way ability capability right role responsibility opportunity chance need time risk permission goal task attempt means method tool reason effort plan decision tendency power duty""")
#: Prepositions that tell where, whence or whereto, and so go with a verb without object.
_GOES_WITH = _w("a da in su con di per tra to from in on at with of into for between through around")


#: Nouns that ask which one: after "è" comes the answer, not a class.
_SPECIFIES = _w("""caratteristica aspetto vantaggio svantaggio problema scopo obiettivo compito motivo ragione differenza limite risultato conseguenza ruolo
feature aspect advantage disadvantage problem purpose goal aim task reason difference limitation result consequence role benefit""")
_SUPERLATIVE = _w("più meno migliore peggiore principale maggiore solo unico most least best worst main primary largest smallest only sole")
_ORDINALS = _w("primo secondo terzo quarto quinto sesto settimo ottavo nono decimo ultimo first second third fourth fifth sixth seventh eighth ninth tenth last")
_COMPARED = _w("more less fewer greater larger smaller better maggiore minore più meno migliore peggiore")
_ALIKE = _w("simile uguale analogo diverso similar alike different equal")
#: Words that do not say which ones: "alcuni linguaggi", "various purposes".
_SOME = _w("""alcuno certo diverso vario parecchio molto poco qualche numeroso some several various different many few certain most numerous""")
_OWNS = _w("avere possedere have possess own")
_ANYWHERE = _w("posizione punto luogo zona area spazio position point place zone spot")
_HOW_MANY_TIMES = _w("doppio triplo quadruplo metà double twice triple half")
_TIMES = _w("giorno settimana mese anno volta ora minuto secondo sera mattina notte momento day week month year time hour minute second night moment")
#: "in questo caso", "in our simple example": what is said holds there.
_HERE = _w("caso casi case cases esempio esempi example examples esercizio exercise scenario")
#: Nouns followed by a name: "il menu Modifica", "the Save button", "il signor Bianchi", "il monte Bianco".
_CALLED = _w("""menu scheda pulsante bottone comando funzione tasto voce finestra icona opzione campo classe metodo tabella foglio modulo variabile capitolo sezione figura
modello protocollo linguaggio programma progetto servizio sistema button command key function tab field window option icon class method table sheet model protocol language program project service system
signor signore signora signorina dottor dottore dottoressa professor professore professoressa ingegnere avvocato re regina papa san santo santa imperatore principe principessa conte duca generale
presidente ministro maestro fiume lago monte mare golfo isola via viale piazza corso ponte palazzo teatro museo castello villa chiesa stazione aeroporto porto regione provincia città comune stato
regno impero azienda società ditta gruppo marca casa famiglia squadra rivista giornale libro romanzo film king queen president saint lake mount river street company brand book novel movie""")
_MEASURED = re.compile(r"\d+(?:[.,]\d+)?\s?(?:ml|cl|dl|l|kg|hg|mg|g|km|cm|mm|m|€|euro|dollari|dollars|litri|grammi|metri|chilometri|chili)\b", re.I)
#: A label that opens with the number of a page or with a sign: "303 L'incolonnamento", "º TCP".
_ODD = re.compile(r"\d+(?:\.\d+)*\s+[A-ZÀ-Ü]|\d+[a-z]{2}|[ºª°]|[^\w«\"“/.]")


@dataclass
class _Clause:
    kind: str = MAIN
    marker: str = ""
    preposition: str = ""
    parent: Optional["_Clause"] = None
    antecedent: List[Phrase] = field(default_factory=list)
    subject: List[Phrase] = field(default_factory=list)
    object_relative: bool = False
    verb: Optional[Unit] = None
    before: List[Unit] = field(default_factory=list)
    after: List[Unit] = field(default_factory=list)
    appositions: List[Phrase] = field(default_factory=list)
    adverbs: List[str] = field(default_factory=list)
    denied: List[Unit] = field(default_factory=list)
    free: bool = True                         # False when it only says which one is meant: "applicazioni basate su microservizi"
    governor: Optional["_Clause"] = None
    condition: Optional["_Clause"] = None
    extended: Optional["_Clause"] = None      # "un programma che legge i comandi": the clause that completes the definition
    subject_only: Optional["_Clause"] = None  # "la bussola mostrata nell'immagine": the clause that narrows the subject
    object_only: Optional["_Clause"] = None
    ordered: bool = False
    passed: Optional[Phrase] = None           # a name met before the subject that nothing explains
    comma: bool = False                       # a comma stands between the subject and the verb
    rival: Optional[Phrase] = None            # another noun "che" may stand for
    pronoun: int = -1                         # position of the relative pronoun
    first: int = -1
    last: int = -1


@dataclass
class Parsed:
    """What one sentence says, and what its relative pronouns stand for."""

    propositions: List[Proposition] = field(default_factory=list)
    relatives: List[Tuple[int, Phrase]] = field(default_factory=list)   # token of "che", the phrase it stands for


class SemanticParsingEngine:
    #: Words up to which a class keeps the clause that completes it.
    WHOLE = 8

    def __init__(self, predicates: PredicateNormalizationEngine) -> None:
        self.predicates = predicates

    def parse(self, units: Sequence[Unit], tokens: Sequence[Token], language: str, segment: int = 0, kind: str = "sentence") -> Parsed:
        """The propositions of one sentence, in the order they are said."""
        units = _outside_parentheses(units)
        opening = next((u for u in units if u.kind != ADVERB), None)
        finite = any(u.kind == VG and u.verb and u.verb.finite for u in units)
        if opening is not None and not finite and opening.kind == INF and not opening.preposition and language == "it" and not opening.gerund:
            assert opening.verb is not None                       # "Premere il tasto Invio."
            units = [Unit(VG, u.first, u.last, verb=replace(opening.verb, mood="imp", finite=True)) if u is opening else u for u in units]
            finite = True
        if not finite:
            return Parsed()
        units = _whole_infinitives(units, tokens)
        units = _acting_subject(units, tokens)
        clauses = self._clauses(units, language)
        out: List[Proposition] = []
        for c in clauses:
            if c.verb is None or c.kind == GERUND:
                continue
            out += self._read(c, any(x.governor is c for x in clauses), tokens, language, kind)
        out += self._appositions(clauses, tokens)
        out.sort(key=lambda p: (p.verb_span or p.span, p.span))
        for n, p in enumerate(out):
            p.id, p.segment = f"p{segment}.{n + 1}", segment
        relatives = [(c.pronoun, c.antecedent[0]) for c in clauses if c.kind == RELATIVE and c.antecedent and c.pronoun >= 0]
        return Parsed(out, [(tokens[n].i, phrase) for n, phrase in relatives])

    # ── clauses ─────────────────────────────────────────────────────────────────
    def _clauses(self, units: Sequence[Unit], language: str) -> List[_Clause]:
        cur = _Clause()
        clauses = [cur]

        def new(**kw: object) -> _Clause:
            c = _Clause(**kw)                                      # type: ignore[arg-type]
            clauses.append(c)
            return c

        def beside(c: _Clause, **kw: object) -> _Clause:
            """A clause joined to ``c``: it shares what introduces it."""
            return new(**{**dict(kind=c.kind, marker=c.marker, preposition=c.preposition, parent=c.parent, antecedent=c.antecedent,
                                 governor=c.governor, adverbs=list(c.adverbs)), **kw})

        for n, u in enumerate(units):
            joint = _joint(units, n)
            if u.kind == ADVERB:
                cur.adverbs.append(u.marker)
                continue
            if u.kind in (COMMA, AND):
                if u.kind == COMMA:
                    if cur.kind in (REDUCED, GERUND) and cur.parent:
                        cur = cur.parent
                    elif cur.kind in (SUBORDINATE, CONDITIONAL, REPORTED) and cur.verb and cur.parent and cur.parent.verb is None:
                        cur = cur.parent
                continue
            if u.kind == STOP:
                said = cur.verb.verb if cur.verb is not None else None
                if cur.kind == REPORTED and said is None:
                    continue                                       # "sosteneva che: «La matematica è…»"
                quoted = u.marker == ":" and said is not None and said.lemma in _BELIEVES | _SUPPOSES
                cur = new(kind=REPORTED, marker=":", parent=cur, governor=cur) if quoted else new()
                continue
            if u.kind == REL:
                if cur.kind in (REDUCED, GERUND) and cur.parent and joint == COMMA:
                    cur = cur.parent
                if cur.kind == RELATIVE and joint == AND:
                    cur = beside(cur, marker=u.marker, preposition=u.preposition)
                else:
                    phrases, described = _antecedent(units, n, cur)
                    parent = cur
                    cur = new(kind=RELATIVE, marker=u.marker, preposition=u.preposition, parent=parent, antecedent=[] if u.marker == "il cui" else phrases)
                    if joint not in (COMMA, AND):
                        _narrow(parent, cur, described, phrases)
                        cur.free = described
                    elif joint == COMMA and not described:
                        cur.rival = _rival(units, n)
                cur.pronoun = u.last
            elif u.kind == SUB:
                if u.marker in ("che", "that"):
                    if cur.kind == REPORTED and joint == AND:
                        cur = beside(cur, subject=[])
                    else:
                        cur = new(kind=REPORTED, marker=u.marker, parent=cur, governor=cur if cur.verb else None)
                else:
                    parent = cur if cur.kind in (MAIN, REPORTED) or cur.parent is None else cur.parent
                    even = n > 0 and units[n - 1].kind == "ADV" and units[n - 1].marker.lower() in ("anche", "even")      # "anche se" grants something, it sets no condition
                    kind = CONDITIONAL if u.marker in _IF and not even else SUBORDINATE
                    cur = new(kind=kind, marker=u.marker, parent=parent)
                    if kind == CONDITIONAL and (u.marker not in _WHEN or parent.verb is None):      # at the end it may belong to the last words: "a mode, useful when…"
                        parent.condition = cur
            elif u.kind == VG and u.verb is not None and u.verb.finite:
                comma = joint == COMMA and cur.verb is None and n > 1 and units[n - 2].kind == NP and bool(cur.subject) and units[n - 2].phrases is cur.subject
                cur = self._finite(cur, u, joint, new, beside)
                cur.comma = comma
            elif u.kind == VG and u.gerund:
                cur = new(kind=GERUND, parent=cur, verb=u)
            elif u.kind == VG:
                cur = self._participle(cur, u, units, n, joint, new, beside)
            elif u.kind == NP and cur.verb is not None and n and units[n - 1].kind == ADVERB and units[n - 1].marker in NEGATIVE:
                cur.denied.append(u)                               # "ma non il tempo": it is not an object of the verb
            elif u.kind == NP:
                cur = self._noun(cur, u, units, n, joint, new, beside)
            elif u.kind in (PP, INF, ADJP):
                if u.kind == INF and cur.verb is None and cur.subject and n and units[n - 1].kind == NP and cur.subject_only is None:
                    cur.subject_only = _Clause(kind=REDUCED, first=u.first, last=u.last)      # "la scelta di agire…"
                (cur.after if cur.verb is not None else cur.before).append(u)
            cur.first = u.first if cur.first < 0 else cur.first
            cur.last = u.last
        return clauses

    @staticmethod
    def _open(c: _Clause) -> Optional[_Clause]:
        """The nearest clause around ``c`` that still waits for its verb."""
        p = c.parent
        while p is not None and p.verb is not None:
            p = p.parent
        return p

    def _finite(self, cur: _Clause, u: Unit, joint: str, new, beside) -> _Clause:
        assert u.verb is not None
        if cur.kind in (REDUCED, GERUND) and cur.parent:
            cur = cur.parent
        if cur.verb is None:
            cur.verb = u
            return cur
        outer = self._open(cur)
        if outer is not None and joint != AND and (outer.subject or cur.kind != RELATIVE):
            outer.verb = u
            return outer
        if joint in (AND, COMMA):
            c = beside(cur, subject=list(cur.subject), object_relative=cur.object_relative, verb=u, free=cur.free, subject_only=cur.subject_only)
            c.ordered = cur.ordered or not cur.subject and _orders(cur.verb)
            told = cur.verb.verb if cur.verb else None
            if told is not None and told.modal and not u.verb.modal and (not u.verb.person or u.verb.mood == "inf"):
                c.verb = replace(u, verb=replace(u.verb, modal=told.modal, negated=u.verb.negated))   # "should sanitize input, use queries"
            return c
        return new(verb=u)

    def _participle(self, cur: _Clause, u: Unit, units: Sequence[Unit], n: int, joint: str, new, beside) -> _Clause:
        assert u.verb is not None
        if joint == AND:
            told = cur if cur.verb is not None and cur.kind != REDUCED else cur.parent
            if told and told.verb and told.verb.verb and told.verb.verb.voice == "passive" and told.verb.verb.finite:
                g = told.verb.verb                                  # "è scritto da Anna e corretto da Paolo"
                joined = replace(g, first=u.verb.first, last=u.verb.last, head=u.verb.head, lemma=u.verb.lemma)
                return beside(told, subject=list(told.subject), verb=Unit(VG, u.first, u.last, verb=joined))
            if cur.kind == REDUCED:
                return beside(cur, subject=list(cur.subject), verb=u)
        phrases, described = _antecedent(units, n, cur)
        phrases = phrases[-1:]                                     # "tabelle e grafici creati da Excel": surely the last ones
        if described and cur.subject:
            phrases = cur.subject                                  # "Python è un linguaggio creato da…": Python
        aside = joint == COMMA and n > 1 and units[n - 1].kind == COMMA and units[n - 2].kind == NP and cur.verb is None and len(cur.subject) == 1
        c = new(kind=REDUCED, parent=cur, subject=phrases if n and units[n - 1].kind in (NP, PP, ADJP) or aside else [], verb=u)
        c.free = aside                                             # "Excel, sviluppato da Microsoft, è…"
        if joint == "":
            _narrow(cur, c, described, _antecedent(units, n, cur)[0])
            c.free = described
        return c

    def _noun(self, cur: _Clause, u: Unit, units: Sequence[Unit], n: int, joint: str, new, beside) -> _Clause:
        lead = _leads_verb(units, n)
        if cur.kind in (REDUCED, GERUND) and cur.parent and lead:
            cur = cur.parent
        if cur.verb is None:
            if cur.kind == RELATIVE and not cur.preposition and cur.antecedent and lead:
                cur.subject, cur.object_relative = u.phrases, True
            elif cur.subject and joint == COMMA and len(cur.subject) == 1 and units[n - 1].kind == COMMA and _describes(u, units, n):
                cur.appositions.append(u.phrases[0])
            else:
                cur.passed = cur.subject[-1] if cur.subject else None
                cur.subject = u.phrases
            return cur
        outer = self._open(cur)
        if lead and outer is not None and not outer.subject:
            outer.subject = u.phrases
            return outer
        if lead and not (outer is not None and outer.subject and joint not in (COMMA, AND)):
            if joint in (COMMA, AND):
                same = joint == AND and cur.kind in (CONDITIONAL, REPORTED)
                return beside(cur, subject=u.phrases) if same else new(subject=u.phrases)
            if cur.after or cur.kind in (SUBORDINATE, CONDITIONAL):
                return new(subject=u.phrases)
        cur.after.append(u)
        return cur

    @staticmethod
    def _completed(c: _Clause, t: Sequence[Token]) -> None:
        """"un modo per ottenere dati", "a role to play": the action belongs to the noun."""
        for n in range(len(c.after) - 1):
            u, v = c.after[n], c.after[n + 1]
            if u.kind == NP and v.kind == INF and len(u.phrases) == 1 and v.first == u.last + 1:
                p = u.phrases[0]
                defines = n == 0 and c.verb is not None and c.verb.verb is not None and c.verb.verb.copula
                if t[p.head - t[0].i].lemma in _WANTS_ACTION or defines:
                    c.after[n:n + 2] = [Unit(NP, u.first, v.last, [replace(p, last=t[v.last].i, label=label_of(t[p.first - t[0].i:v.last + 1]))])]
                return

    # ── from a clause to propositions ─────────────────────────────────────────────────
    def _read(self, c: _Clause, reported: bool, t: Sequence[Token], language: str, kind: str) -> List[Proposition]:
        assert c.verb is not None and c.verb.verb is not None
        g: VerbGroup = c.verb.verb
        if language == "it" and g.person in ("1", "2"):
            c.subject = []                                          # "come primo passo creiamo…": who speaks is not in the sentence
        subjects, objects, verb, arguments = self._roles(c, g, reported, t, language, kind)
        if verb is None:
            return []
        taken = next((x for x in t if g.first <= x.i < g.head and x.pos == "PRON" and x.lemma == "lo"), None) if g.voice == "active" and not objects and not g.copula else None
        if taken is not None:                                       # "…e lo salva"
            objects = [Phrase(taken.i, taken.i, taken.i, taken.norm, pronoun=True)]
        status, negated, attributed = self._status(c, g, subjects, kind, language)
        negated = negated or any(o is not None and o.determiner in ("nessuno", "no") for o in objects)
        if negated and status in (FACT, PAST, FUTURE, POSSIBILITY):
            status = NEGATED
        base = t[0].i
        condition = ""
        holder: Optional[_Clause] = c
        while holder is not None and holder.condition is None and holder.kind in (REPORTED, RELATIVE) and holder.parent is not None:
            holder = holder.parent
        case = next((p.label for u in c.before if u.kind == PP for p in u.phrases if _HERE & {p.label.lower().split()[-1], t[p.head - base].lemma}), "")
        if case and c.kind in (MAIN, REPORTED):
            condition = case                                       # "in questo caso il payload contiene…", "in the case of source code, …"
        if holder is not None and holder.condition is not None and holder.condition is not c and holder.condition.verb is not None:
            first, last = holder.condition.first, holder.condition.last
            condition = label_of(t[max(first, 0):last + 1])
        out = []
        for s in subjects or [None]:
            for o in objects or [None]:
                inside = [x for x in (s, o) if x is not None] + [p for _, p in arguments]
                first = min([g.first] + [x.first for x in inside]) - base
                last = max([g.last] + [x.last for x in inside]) - base
                out.append(Proposition("", 0, verb, s, o, status, negated, g.voice, g.mood, g.tense, g.aspect, list(arguments), condition, attributed,
                                       self._whole(s, c.subject_only, t), self._whole(o, c.object_only, t),
                                       self._doubts(c, g, subjects, objects, s, o, t), True, c.kind, (t[first].start, t[last].end), (t[g.first - base].start, t[g.last - base].end)))
        return out

    def _doubts(self, c: _Clause, g: VerbGroup, subjects: Sequence[Phrase], objects: Sequence[Optional[Phrase]], s: Optional[Phrase], o: Optional[Phrase], t: Sequence[Token]) -> Tuple[Tuple[str, str], ...]:
        out = []
        head = t[s.head - t[0].i] if s is not None else None
        if head is not None and len(subjects) == 1 and g.voice == "active" and g.number and head.pos == "NOUN" and head.number and head.number != g.number and head.source != "guess":
            out.append(("DISAGREEMENT", f"«{s.label if s else ''}» e il verbo non concordano: al soggetto manca una parte"))
        both = [x.lemma for x in t if subjects[0].last < x.i < subjects[1].first] if len(subjects) > 1 else []
        if both and g.number == "s" and g.person == "3" and not {"o", "or", "oppure", "nor"} & set(both):
            out.append(("DISAGREEMENT", "il verbo è al singolare: i nomi prima non sono tutti il soggetto"))      # "One of the aspects of file and device encryption is…"
        if c.rival is not None and c.antecedent and t[c.rival.head - t[0].i].number == t[c.antecedent[0].head - t[0].i].number:
            out.append(("UNRESOLVED_REFERENCE", f"«{t[c.pronoun].norm}» può riferirsi a «{c.antecedent[0].label}» o a «{c.rival.label}»"))
        if s is not None and c.kind != RELATIVE and c.passed is not None and t[c.passed.head - t[0].i].lemma not in _TIMES and any(s is x for x in c.subject) and not (
                {x.lemma.lower() for x in t if s.first <= x.i <= s.last and x.pos != "DET"} <= {w.lower() for x in t if x.i < s.first for w in (x.lemma, *(lemma for lemma, _ in x.alternatives))}):      # a title may repeat it: "Kanban Boards A Kanban board is…"
            out.append(("CUT", f"prima di «{s.label}» c'è «{c.passed.label}»: non è sicuro quale sia il soggetto"))      # "il sentiero dal rifugio A verso il rifugio B è preceduto…"
        if s is not None and c.comma:
            out.append(("CUT", f"fra «{s.label}» e il verbo c'è una virgola: al soggetto può mancare una parte"))
        if _inside_quotes(t, g.first):
            out.append(("QUOTED", "è fra virgolette: può essere una citazione o un esempio"))
        top = c
        while top.parent is not None:
            top = top.parent
        if c.kind in (REDUCED, RELATIVE) and head is not None and head.pos == "NOUN" and top.verb is not None and top.verb.verb is not None and top.verb.verb.tense in ("past", "impf") and top.verb.verb.aspect != "perfect":
            out.append(("ONCE", "la frase racconta che cosa è successo una volta"))      # "portava a una terrazza sostenuta da rami sottili"
        if len(subjects) > 1 and s is subjects[0] and " " not in s.label and not subjects[-1].determiner and any(x.lemma in ("di", "of") for x in t if subjects[-1].head < x.i <= subjects[-1].last):
            out.append(("SCOPE", f"«{s.label}» può dipendere da ciò che segue «{subjects[-1].label}»"))      # "the cleaning and repair of a gate"
        if not c.free and head is not None and head.pos != "PROPN" and not c.object_relative and s is not None and s.label == (c.antecedent or c.subject or [s])[0].label:
            out.append(("ONLY_SOME", f"la frase non parla di «{s.label}» in generale, ma solo di alcuni"))
        if not c.free and o is not None and g.voice == "passive" and any(o is x for x in c.subject) and t[o.head - t[0].i].pos != "PROPN":
            out.append(("ONLY_SOME", f"la frase non parla di «{o.label}» in generale, ma solo di alcuni"))
        after = t[o.last - t[0].i + 1] if o is not None and o.last - t[0].i + 1 < len(t) else None
        if after is not None and o is not None and (after.pos == "ADP" and after.lemma in ("di", "of") or after.pos in ("NUM", "SYM") or after.norm in ("(", "[") and o.last - o.first < 1 and len(o.label) < 4):
            out.append(("CUT", f"dopo «{o.label}» la frase continua: l'oggetto può essere incompleto"))
        then = t[o.last - t[0].i + 2] if o is not None and o.last - t[0].i + 2 < len(t) else None
        if after is not None and o is not None and after.pos == "ADP" and (then is None or then.pos == "PUNCT"):
            out.append(("CUT", f"dopo «{o.label}» la frase si interrompe"))      # "è un linguaggio per"
        if o is not None and after is not None and then is not None and o.determiner == "a" and after.pos == "CCONJ" and then.pos == "VERB" and then.mood == "ger":
            out.append(("CUT", f"«{o.label}» può avere in comune il nome che viene dopo"))      # "an image composition and editing program"
        closed = next((n for n, x in enumerate(t) if after is not None and x.i > after.i and x.norm == ")"), None) if after is not None and after.norm == "(" else None
        needs = after is not None and o is not None and t[o.last - t[0].i].pos == "ADJ" and after.pos == "ADP" and after.lemma in _COMPLETED_BY.get(t[o.last - t[0].i].lemma, ())      # "un ambiente favorevole per iniziare…"
        joined = after is not None and then is not None and o is not None and t[o.last - t[0].i].mood == "part" and after.pos == "CCONJ" and then.mood == "part"
        if o is not None and (needs or joined or closed is not None and closed + 1 < len(t) and t[closed + 1].lemma in ("di", "of")):
            out.append(("CUT", f"dopo «{o.label}» la frase continua: l'oggetto può essere incompleto"))      # "il risultato (l'output) dell'algoritmo", "calcolata e distribuita da…"
        if after is not None and then is not None and o is not None and (after.lemma == "to" and then.lemma == "be" and not g.copula or after.pos == "ADP" and then.pos == "PRON" and then.lemma not in ("che", "cui", "which", "whom")):
            out.append(("CUT", f"dopo «{o.label}» la frase continua: l'oggetto può essere incompleto"))      # "require data to be stored", "an alias to it"
        if g.copula and o is not None and o.determiner in ("uno", "a") and after is not None and after.norm == ",":
            rest = [x for x in t if x.i > after.i]
            if rest and rest[0].pos in ("NOUN", "ADJ") and len(rest) > 1 and rest[1].pos in ("NOUN", "VERB", "ADJ") and rest[0].language == "en":
                out.append(("CUT", f"«{o.label}» descrive il nome che viene dopo la virgola"))   # "a light, pocket sized lamp"
        if after is not None and o is not None and t[o.last - t[0].i].mood == "inf" and after.pos in ("VERB", "AUX") and after.mood in ("ger", "part"):
            out.append(("CUT", f"dopo «{o.label}» la frase continua: l'oggetto può essere incompleto"))      # "allows programs to continue running"
        if after is not None and after.norm == "-" and then is not None and then.pos in ("NOUN", "X", "PROPN", "VERB") and o is not None and o.determiner:
            out.append(("CUT", f"dopo «{o.label}» la frase continua: l'oggetto può essere incompleto"))      # "the option -exec"
        if after is not None and (after.pos == "SCONJ" and after.lemma in ("che", "that")
                                  or o is not None and after.pos == "PRON" and after.lemma in ("che", "that", "which", "who") and t[o.head - t[0].i].pos == "VERB"):
            out.append(("CUT", f"dopo «{o.label if o else ''}» la frase continua: l'oggetto può essere incompleto"))
        if g.copula and o is not None and t[o.head - t[0].i].lemma in VAGUE_CLASSES and " " not in o.label and (
                c.extended is not None and o.last - t[0].i < c.extended.first or after is not None and then is not None and after.pos == "ADV" and then.pos == "ADJ"):
            out.append(("VAGUE", f"«{o.label}» dice poco senza ciò che segue"))
        if g.copula and head is not None and head.lemma in ("esempio", "example"):
            out.append(("ENUMERATION", "la frase dà degli esempi, non dice che cosa sono"))
        if g.copula and (len(objects) > 2 or len(objects) > 1 and g.number == "p" and s is not None and s.determiner in ("il", "the")):
            out.append(("ENUMERATION", "la frase elenca quali sono, non dice che cosa sono"))
        if s is not None and c.kind == RELATIVE and c.marker == "il cui":
            out.append(("CUT", f"la frase dice di che cosa è «{s.label}» con «il cui»"))
        out += self._specified(c, g, s, o, t)
        for p in (self._whole(s, c.subject_only, t) or s, self._whole(o, c.object_only, t) or o):
            inside = [x for x in t if p is not None and p.first <= x.i <= p.last]
            follows = t[inside[-1].i - t[0].i + 1] if inside and inside[-1].i - t[0].i + 1 < len(t) else None
            if inside and (len(inside) > 1 and (inside[-1].pos in ("PRON", "DET", "ADP", "CCONJ", "AUX") or language_of(t) == "it" and follows is not None and follows.pos == "NOUN")
                           or len(inside) > 2 and inside[-1].mood == "inf" and follows is not None and follows.pos in ("DET", "NOUN", "ADJ", "NUM", "PROPN", "PRON")
                           or follows is not None and (follows.norm in ("+", "*", "=", "<", ">") or inside[-1].pos == "VERB" and inside[-1].mood in ("inf", "ger") and follows.pos in ("DET", "NOUN", "ADJ", "NUM", "PROPN"))
                           or follows is None and inside[-1].mood == "inf"
                           or p in (s, o) and inside[-1].pos == "VERB" and follows is not None and follows.pos != "PUNCT" and any(x.pos == "PRON" and x.lemma in _RELATIVES for x in inside)
                           or len(inside) > 1 and inside[-1].norm.lower().endswith(("ente", "ante", "enti", "anti")) and follows is not None and follows.pos == "DET"
                           or len(inside) > 1 and inside[-1].pos == "ADV" and follows is not None and follows.pos in ("VERB", "ADJ")
                           or follows is not None and follows.norm.lower() == "than"):
                out.append(("CUT", f"«{p.label if p else ''}» si interrompe a metà"))      # "usare i fogli in svariati | campi", "per trasportare | tutto il traffico"
            if any(self._glued(x, y) for x, y in zip(inside, inside[1:])):
                out.append(("CUT", f"in «{p.label if p else ''}» un titolo può essere attaccato alla frase"))
        if s is not None and s.first > t[0].i and t[s.first - t[0].i - 1].norm == "#":
            out.append(("CUT", f"«{s.label}» è un'etichetta dei social, non l'inizio della frase"))
        if s is not None and s.first > t[0].i and t[s.first - t[0].i - 1].norm in (")", "]", "-", "/", "<", ">", "\\") and not s.determiner and head is not None and head.pos == "NOUN":
            out.append(("CUT", f"il nome comincia prima di «{s.label}»"))      # "Subject Alternative Name (SAN) extension", "-format is a parameter"
        if g.copula and o is not None and o.determiner in ("uno", "a") and t[o.head - t[0].i].pos == "PROPN":
            out.append(("NOT_A_CLASS", f"«{o.label}» è scritto come un nome, non come una categoria"))      # "is now a Security Essentials"
        for p in (s, o):
            if p is None:
                continue
            x = t[p.head - t[0].i]
            if p.within:
                out.append(("SCOPE", f"«{p.label}» può dipendere da «{p.within}»"))
            if p.pronoun:
                out.append(("UNRESOLVED_REFERENCE", f"«{p.label}» è un pronome: non si sa a chi si riferisca"))
            elif x.pos == "NUM" or x.pos == "ADJ" and (p is s or not g.copula) or x.norm.lower() in ("one", "ones", "uno", "una") and next((y.lemma for y in t if y.i == p.head + 1 <= p.last), "") not in ("of", "di") or len(p.label) < 2 and not self.predicates.is_name(p.label) or len(p.label) < 3 and not p.label.isupper() and not (x.pos == "PROPN" and p.determiner) or not any(ch.isalpha() for ch in p.label) or _ODD.match(p.label):
                out.append(("NOT_A_NAME", f"«{p.label}» non è il nome di qualcosa"))      # "is the one chosen by the guests": which one?
        return tuple(out)

    def _glued(self, x: Token, y: Token) -> bool:
        """"Improved quality Frequent testing": a common word takes a capital only where a sentence begins."""
        if x.language == "en" and x.norm[:1].isupper() and self.predicates.is_name(y.norm) and not self.predicates.is_name(x.norm) and any(
                lemma != x.norm.lower() and pos == "NOUN" and x.norm.lower().endswith("s") for lemma, pos in x.alternatives):
            return True                                              # "Desktop Environments Linux has…": a plural does not qualify a name
        return x.pos in ("NOUN", "ADJ", "VERB", "ADV", "X") and x.norm.islower() and x.lemma not in _CALLED and y.norm[:1].isupper() and y.norm[1:].islower() and len(y.norm) > 3 and any(
            pos in ("NOUN", "VERB", "ADJ", "ADV") for _, pos in y.alternatives) and not self.predicates.is_name(y.norm)

    @staticmethod
    def _specified(c: _Clause, g: VerbGroup, s: Optional[Phrase], o: Optional[Phrase], t: Sequence[Token]) -> List[Tuple[str, str]]:
        """Sentences that say which one, or how much, and not what a thing is."""
        if s is None or o is None:
            return []
        base, out = t[0].i, []
        head, about = t[s.head - base], [x for x in t if s.first <= x.i <= s.last]
        which = "la frase dice qual è, non che cosa è"
        if head.lemma in ("esempio", "example") and g.lemma in ("includere", "comprendere", "include"):
            out.append(("ENUMERATION", "la frase dà degli esempi, non dice che cosa contengono"))
        named = [x for x in about if x.pos != "DET"]
        what = [x for x in t if o.first <= x.i <= o.last]
        if about[0].lemma in _SOME or s.first > base and t[s.first - base - 1].lemma in _SOME:
            out.append(("ONLY_SOME", f"«{s.label}»: la frase non dice quali"))
        if c.object_only is None and next((x for x in what if x.pos != "DET" or x.lemma in _SOME), what[0]).lemma in _SOME:
            out.append(("VAGUE", f"«{o.label}»: la frase non dice quali"))
        near = [x.norm.lower() for x in t if o.last < x.i <= o.last + 2]
        if not g.copula and (o.determiner not in ("il", "the") and any(x.norm.lower() in _COMPARED and y.pos == "ADJ" for x, y in zip(what, what[1:])) or o.determiner not in ("il", "the") and any(x.lemma in _COMPARED or x.norm.lower() in _COMPARED for n, x in enumerate(t) if max(g.last, o.first - 3) < x.i < o.head and not any(y.pos == "ADP" for y in t[n:o.first - base])) or near[:1] == ["in"] and near[1:] in (["più"], ["meno"])):
            out.append(("COMPARISON", f"«{o.label}» è un confronto: la frase non dice con che cosa"))      # "offers more granular control", "ha una riga in più"
        verb, first = [x for x in t if g.first <= x.i <= g.last], next((x for x in what if x.pos != "DET"), what[0])
        said = [x for x in verb if x.pos != "ADV"]
        if any(x.lemma == "be" and y.norm.lower() == "to" or x.lemma == "essere" and y.mood == "inf" for x, y in zip(said, said[1:])):
            out.append(("PURPOSE", f"la frase dice a che cosa serve o che cosa fare, non che «{s.label}» lo fa"))      # "the goal is to provide…"
        if g.copula and any(x.lemma in ("come", "like", "as") for x in t if g.last < x.i < o.first):
            out.append(("COMPARISON", f"«{o.label}» è un paragone"))      # "il cielo è come un mare"
        if g.copula and (first.lemma in _HOW_MANY_TIMES or first.pos == "NUM" and (first.norm[:1].isdigit() or g.number != "p")):
            out.append(("QUANTITY", f"«{o.label}» dice quanto, non che cosa è"))      # "è circa il doppio del normale", "is 16 bytes long"
        if first.lemma in _ANYWHERE and len(o.label.split()) == 1 and not g.copula:
            out.append(("VAGUE", f"«{o.label}» non dice quale"))      # "viene collocata in posizione (0, 0)"
        if g.copula and t[o.head - base].pos == "PROPN" and head.pos == "NOUN" and "p" in (head.number, g.number):
            out.append(("ENUMERATION", which))      # "i dolci più richiesti sono Norvik (al limone)…"
        names, things = ([{x.lemma.lower(), *(lemma.lower() for lemma, _ in x.alternatives)} for x in words if x.pos not in ("DET", "ADP", "PUNCT")] for words in (about, what))
        again = len(names) == len(things) and all(any(x & y for y in names) for x in things)
        if again or len(things) == 1 and not o.determiner and any(t[x.head - base].lemma.lower() in things[0] for x in c.subject if x is not o and (x is not s or " " in s.label)):
            out.append(("CUT", f"«{o.label}» ripete il soggetto: la frase è letta male o non dice niente"))      # "the red power cable and the red signal cable"
        if first.lemma in ("unico", "only", "sole"):
            out.append(("WHICH_ONE", f"«{o.label}»: la frase dice che è una sola, non quale"))      # "l'unica informazione che il nodo possiede"
        if what[-1].lemma in _ALIKE:
            out.append(("VAGUE", f"«{o.label}» non dice a che cosa somiglia"))      # "è un evento simile"
        if not g.copula and o.determiner in ("il", "the") and len(what) < 4 and next((x for x in what if x.pos != "DET"), what[0]).lemma in _ORDINALS and t[o.head - base].pos == "NOUN":
            out.append(("WHICH_ONE", f"«{o.label}» è uno di un elenco di quel testo"))      # "possiedono la prima proprietà"
        for x in (s, o):
            words = x.label.split()
            if len(words) == 2 and re.fullmatch(r"\d[a-z]?", words[1]) and words[0].islower() and t[x.head - base].pos == "NOUN" and t[x.head - base].lemma not in _NUMBERED:
                out.append(("WHICH_ONE", f"«{x.label}» è uno di un elenco di quel testo"))      # "l'indirizzo 1", "lo chassis 1"
        if g.lemma in _OWNS and t[o.head - base].lemma in _SPECIFIES | VAGUE_CLASSES and not any(x.pos == "ADP" for x in what):
            out.append(("VAGUE", f"«{o.label}»: la frase non dice quale"))      # "un motore ha un limite", "ha un meccanismo abbastanza elementare"
        if language_of(t) == "it" and g.lemma == "avere" and not o.determiner and t[o.head - base].pos == "NOUN" and t[o.head - base].number == "s":
            out.append(("LIGHT", f"«avere {o.label}» può essere un modo di dire"))      # "ha luogo", "ha origine", "ha forma (x, y)"
        if head.lemma in _SPECIFIES and not any(x.pos == "ADP" for x in about):
            out.append(("VAGUE", f"«{s.label}» non dice di che cosa"))      # "the main aspect concerns…"
        if len(named) == 2 and s.determiner and named[0].lemma in _ORDINALS and head.pos == "NOUN":
            out.append(("WHICH_ONE", f"«{s.label}» è uno di un elenco di quel testo"))      # "la terza icona"
        if s.label.startswith(o.label + " ") and o.label[:1].isupper():
            out.append(("CUT", f"in «{s.label}» un titolo può essere attaccato alla frase"))      # "Apple Computer Steve Jobs … fondano Apple Computer"
        if s.first > base and re.fullmatch(r"\d+(?:\.\d+)+", t[0].norm) and t[1].norm[:1].isupper() and c.kind == MAIN and not any(x.pos in ("VERB", "AUX") and x.mood in ("ind", "sub") for x in t if x.i < s.first):
            out.append(("CUT", f"la frase comincia con il numero di un paragrafo: il titolo può essere attaccato a «{s.label}»"))      # "6.4.1 Indirizzi e ARP Host e router hanno…"
        colon = next((n for n, x in enumerate(t[:6]) if x.norm == ":"), 0)
        if colon and s.first > t[colon].i and s.last != s.first and t[g.first - base - 1].norm == t[0].norm and t[0].norm[:1].isupper():
            out.append(("CUT", f"in «{s.label}» un titolo può essere attaccato alla frase"))      # "Alfa: guida per tutti Alfa è un programma"
        verb = t[g.first - base]
        if verb.norm[:1].isupper() and verb.i > base and t[verb.i - base - 1].norm[:1].isalpha() and not verb.norm.isupper():
            out.append(("CUT", f"«{verb.norm}» ha la maiuscola: la frase può cominciare lì, dopo un titolo"))      # "Creazione della tabella Crea una vista"
        opening = next((x for x in t if x.norm[:1].isalpha()), None)
        if opening is not None and opening.i == s.first and opening.norm.islower() and not s.determiner and head.pos == "NOUN" and head.source not in ("guess", "") and " " not in s.label:
            out.append(("CUT", f"la frase comincia con «{s.label}» senza maiuscola: può mancarne l'inizio"))      # "<meta> tag uses…"
        if g.copula:
            superlative = s.determiner in ("il", "the") and any(x.lemma in _SUPERLATIVE for x in about)
            last = t[o.head - base]
            first = next((x for x in t if o.first <= x.i <= o.last and x.pos != "DET"), last)
            if c.extended is not None and o.determiner in ("il", "the") and (first.lemma in _ORDINALS or first.lemma in _SUPERLATIVE) and c.extended.last > o.last - base:
                out.append(("CUT", f"«{o.label}» dice poco senza ciò che segue"))      # "the first dish served by the cook"
            complete = any(x.pos == "ADP" for x in what) or c.extended is not None or c.object_only is not None or o.last - base + 1 < len(t) and t[o.last - base + 1].pos in ("ADP", "PRON", "VERB")
            if superlative or head.lemma in _SPECIFIES and s.determiner or len(about) > 2 and about[0].lemma in ("uno", "one") and about[1].lemma in ("di", "of") or (
                    o.determiner in ("il", "the") and s.determiner and not complete and head.pos == "NOUN"):      # "A fundamental tool is the compiler", "il mezzo è il messaggio"
                out.append(("ENUMERATION", which))                 # "Un pregio notevole del forno è il fatto…", "The most useful parameters are…"
            elif head.pos == "NOUN" and head.number == "p" and (o.determiner in ("il", "the") and (last.number == "s" or not s.determiner and language_of(t) == "it")
                                                                 or language_of(t) == "en" and not o.determiner and last.number == "s" and last.source != "guess" and not any(x.pos in ("ADP", "NUM") for x in what)):
                out.append(("ENUMERATION", which))                 # "Montagne particolari sono i vulcani", "I parametri sono il fotogramma, la posizione…"
            if last.lemma in ("esempio", "example") and not any(x.pos == "ADP" for x in t if o.head < x.i <= o.last):
                out.append(("NOT_A_CLASS", f"«{o.label}» non dice di che cosa"))      # "web applications are common examples"
            if language_of(t) == "it" and o.determiner in ("", "tutto") and last.pos == "NOUN" and (last.source == "guess" or " " not in o.label and (last.language != "it" or "-" in o.label)):
                out.append(("NOT_A_CLASS", f"«{o.label}» può essere una qualità, non una categoria"))      # "i moderni switch sono full-duplex"
        if _MEASURED.match(o.label) and not g.copula:
            out.append(("QUANTITY", f"«{o.label}» è una misura: può valere solo in quel caso"))
        if g.lemma in ("allow", "enable", "permettere", "consentire") and c.object_only is not None and not o.within and t[o.head - base].pos == "NOUN":
            out.append(("CUT", f"la frase dice che cosa può fare «{o.label}»"))      # "allow people who show dedication to become…"
        return out

    @staticmethod
    def _whole(phrase: Optional[Phrase], narrowed: Optional[_Clause], t: Sequence[Token]) -> Optional[Phrase]:
        """The name with the clause that says which one is meant."""
        if phrase is None or narrowed is None or narrowed.last < 0 or phrase.first - t[0].i > narrowed.last:
            return None
        return replace(phrase, last=t[narrowed.last].i, label=label_of(t[phrase.first - t[0].i:narrowed.last + 1]))

    def _roles(self, c: _Clause, g: VerbGroup, reported: bool, t: Sequence[Token], language: str, kind: str):
        """Subjects, objects, the verb with what it needs, and the other complements.

        ``reported``: the verb introduces another clause ("Maria crede che…").
        """
        self._completed(c, t)
        subjects = list(c.antecedent) if c.kind == RELATIVE and not c.object_relative and not c.preposition else list(c.subject)
        after = [u for u in c.after]
        nouns = [u for u in after if u.kind == NP]
        arguments = [(u.preposition, p) for u in after if u.kind == PP for p in u.phrases]
        if c.kind == RELATIVE and c.preposition and c.antecedent:
            arguments.append((c.preposition, c.antecedent[0]))
        empty = subjects and all(p.pronoun and p.label.lower() in ("it", "there", "ci") for p in subjects)
        there = bool(subjects) and subjects[0].label.lower() == "there" or language == "it" and g.lemma == "essere" and not g.copula
        if there and nouns:
            return nouns[0].phrases, [], g.lemma, arguments
        if empty and (reported or any(u.kind == INF for u in after)) or reported and not subjects and c.kind != REPORTED:
            return [], [], None, []
        if g.copula and g.voice != "passive":
            return self._copula(c, g, subjects, after, arguments, t, kind)
        if g.voice == "passive":
            return self._passive(g, subjects, after, arguments)
        objects: List[Optional[Phrase]] = []
        if g.voice == "reflexive":
            for u in after:
                if u.kind in (PP, INF) and self.predicates.governs(g.lemma, u.preposition, "r") and (subjects or nouns):
                    return subjects or nouns[0].phrases, list(u.phrases), f"{g.lemma} {u.preposition}", []
            if nouns and not subjects:
                return [], list(nouns[0].phrases), g.lemma, arguments         # "si creano fogli di calcolo"
        if c.kind == RELATIVE and c.object_relative:
            return subjects, list(c.antecedent), g.lemma, arguments
        first = next((u for u in after if u.kind in (NP, PP, INF)), None)
        if first is None:
            return subjects, [], g.lemma, arguments
        whom = next((u for u in after if u.kind == (PP if language == "it" else NP) and u.preposition in ("a", "")), None) if g.lemma in _LETS else None
        done = next((u for u in after if u.kind == INF and u.preposition in ("di", "to", "")), None)
        if whom is not None and done is not None and whom.first < done.first:
            return subjects, list(done.phrases), g.lemma, [("a chi", p) for p in whom.phrases]    # "allows attackers to steal data"
        given = next((u for u in after if u.kind == PP and u.preposition == "with"), None) if g.lemma in ("provide", "supply", "equip") else None
        if given is not None and first.kind == NP:
            return subjects, list(given.phrases), g.lemma, [("a chi", p) for p in first.phrases]  # "provides users with the option"
        if first.kind == NP:
            objects = list(first.phrases)
            light = self._light(g, objects[0], after, t)
            if light:
                return subjects, light[1], light[0], []
            if not subjects and g.lemma in _SUBJECT_AFTER:
                return objects, [], g.lemma, arguments
            return subjects, objects, g.lemma, arguments
        what_for = next((u for u in after if u.kind == INF and u.preposition in ("per", "a")), None) if g.lemma == "servire" and first.kind == PP and first.preposition == "a" else None
        if what_for is not None:
            return subjects, list(what_for.phrases), "servire per", [("a chi", p) for p in first.phrases]      # "serve al robot per equilibrarsi"
        if first.kind == INF:
            words = f"{g.lemma} {first.preposition}".strip()
            keeps = first.preposition and first.preposition not in ("di", "to") or self.predicates.governs(g.lemma, first.preposition) and first.preposition != "di"
            return subjects, list(first.phrases), words if keeps else g.lemma, arguments
        direct = next((u for u in after if u.kind == NP and u.first == first.last + 1), None)
        if direct is not None:                                      # "portano al collo grandi collane"
            return subjects, list(direct.phrases), g.lemma, arguments
        if self.predicates.governs(g.lemma, first.preposition) or first.preposition in _GOES_WITH and first is after[0]:
            return subjects, list(first.phrases), f"{g.lemma} {first.preposition}", arguments[len(first.phrases):]
        return subjects, [], g.lemma, arguments

    def _light(self, g: VerbGroup, phrase: Phrase, after: Sequence[Unit], t: Sequence[Token]) -> Optional[Tuple[str, List[Optional[Phrase]]]]:
        """"fa parte di Microsoft Office": the noun belongs to the verb."""
        head = next((u for u in t if u.i == phrase.head), None)
        if head is None:
            return None
        key = f"{g.lemma} {head.lemma}"
        for preposition in self.predicates.light.get(key, ()):
            inside = [u for u in t if phrase.head < u.i <= phrase.last]
            if inside and inside[0].lemma == preposition and len(inside) > 1:
                rest = inside[1:]
                named = next((u for u in rest if u.pos in ("NOUN", "PROPN")), rest[-1])
                return f"{key} {preposition}", [Phrase(rest[0].i, rest[-1].i, named.i, label_of(rest))]
            for u in after:
                if u.kind == PP and u.preposition == preposition:
                    return f"{key} {preposition}", list(u.phrases)
        return None

    def _copula(self, c: _Clause, g: VerbGroup, subjects: List[Phrase], after: Sequence[Unit], arguments, t: Sequence[Token], kind: str):
        nouns = [u for u in after if u.kind == NP]
        first = next((u for u in after if u.kind in (NP, ADJP, PP)), None)
        if not subjects and nouns and (len(nouns) > 1 or kind == QUESTION_MARK and first is nouns[0] and any(u.kind == ADJP for u in after)):
            subjects = nouns[0].phrases                             # "Is Linux an operating system?"
            first = next((u for u in after if u.kind in (NP, ADJP, PP) and u is not nouns[0]), None)
        if first is None:
            return subjects, [], g.lemma, arguments
        if first.kind == PP:
            return subjects, list(first.phrases), f"{g.lemma} {first.preposition}", arguments[len(first.phrases):]
        objects = list(first.phrases)
        named = bool(subjects) and t[subjects[0].head - t[0].i].pos == "PROPN"
        if first.kind == NP and len(after) > 1 and after[1].kind == ADJP and c.object_only is None and language_of(t) == "en":
            self._after_noun(c, after, t)
        if c.extended is not None and first.kind == NP and len(objects) == 1 and c.extended.last >= objects[0].first - t[0].i > 0:
            o, base = objects[0], t[0].i
            whole = label_of(t[o.first - base:c.extended.last + 1])
            # "un programma" is a class even without the rest; "un insieme", "a value", "una tecnica" are not
            if len(whole.split()) <= self.WHOLE and (not named or t[o.head - base].lemma in VAGUE_CLASSES and " " not in o.label) or t[o.head - base].lemma in EMPTY_CLASSES or (
                    c.extended.first >= 0 and t[c.extended.first].lemma == "orientare"):      # "un linguaggio orientato agli oggetti" is a kind of language
                objects = [replace(o, last=t[c.extended.last].i, label=whole)]
        return subjects, objects, g.lemma, arguments

    @staticmethod
    def _after_noun(c: _Clause, after: Sequence[Unit], t: Sequence[Token]) -> None:
        """"an archive file similar to a tar file": the adjective after the noun, with its complement."""
        last = after[2].last if len(after) > 2 and after[2].kind == PP else after[1].last
        c.object_only = _Clause(kind=REDUCED, first=after[1].first, last=last)

    def _passive(self, g: VerbGroup, subjects: List[Phrase], after: Sequence[Unit], arguments):
        """The one who acts comes back as the subject."""
        for u in after:
            if u.preposition in ("come", "as") and u is not after[0]:
                continue                                            # "usato con altri protocolli, come SIP"
            if u.kind in (PP, INF) and self.predicates.governs(g.lemma, u.preposition, "p"):
                rest = [a for a in arguments if a[1] not in u.phrases]
                return subjects, list(u.phrases), f"{g.lemma} {u.preposition}", rest
        for u in after:
            if u.kind == PP and u.preposition in _BY:
                rest = [a for a in arguments if a[1] not in u.phrases]
                return list(u.phrases), subjects, g.lemma, rest
        return [], subjects, g.lemma, arguments

    # ── how it is said ──────────────────────────────────────────────────────────────
    def _status(self, c: _Clause, g: VerbGroup, subjects: Sequence[Phrase], kind: str, language: str) -> Tuple[str, bool, str]:
        some = any(x in NEGATIVE for x in c.adverbs) or any(u.kind == PP and u.preposition == "not" for u in c.before)
        negated = g.negated or some and any(p.determiner in _EVERY for p in subjects) or any(p.determiner in _NO or p.pronoun and p.label.lower() in ("nessuno", "nobody", "none", "nothing", "niente", "nulla")
                                   for p in subjects)
        holder: Optional[_Clause] = c
        attributed = ""
        said = [u for u in c.before if u.kind == PP and u.preposition in _SAYS_WHO]
        if said:
            attributed = said[0].phrases[0].label
        if kind == QUESTION_MARK and c.kind != RELATIVE or any(p.determiner in ("quale", "which", "what", "whose", "quanto") for p in subjects):
            return QUESTION, negated, attributed                    # also "finding out which door is the open door"
        while holder is not None:                                   # what introduces the clause decides for it
            if holder.kind == CONDITIONAL:
                return CONDITION, negated, attributed
            if holder.kind == REPORTED:
                status, who = self._reported_status(holder, g)
                if status != FACT:
                    return status, negated, who or attributed
            if holder.kind == RELATIVE and g.mood == "sub" and holder is c:
                return INTENTION, negated, attributed              # "una tabella che contenga…": as it should be, not as it is
            if holder.kind == SUBORDINATE and (holder.marker in _SO_THAT or holder.marker in ("perché", "perchè") and g.mood == "sub"):
                return INTENTION, negated, attributed
            holder = holder.parent if holder.kind in (RELATIVE, REDUCED, REPORTED, SUBORDINATE) else None
        if said:
            return OPINION, negated, attributed
        if g.modal:
            return {POSSIBILITY: POSSIBILITY, OBLIGATION: OBLIGATION, INTENTION: INTENTION}[g.modal], negated, attributed
        if not subjects and c.kind == MAIN and (c.ordered or _orders(c.verb) or c.condition is not None and g.finite and g.person == "3" and g.number == "s" and g.tense == "pres"
                                                and g.mood == "ind" and language == "it"):      # "Se è scarica, collega il caricatore"
            return INSTRUCTION, negated, attributed
        if g.mood in ("cnd", "sub") and c.kind == MAIN or g.mood == "cnd":
            return HYPOTHESIS, negated, attributed
        if set(c.adverbs) & _PERHAPS:
            return POSSIBILITY, negated, attributed
        if set(c.adverbs) & _PRESUMABLY:
            return HYPOTHESIS, negated, attributed
        if g.tense == "fut":
            return FUTURE, negated, attributed
        if g.finite and (g.tense == "impf" or g.tense == "past" and g.lemma in _STATES and g.person not in ("1", "2")):
            return PAST, negated, attributed
        return FACT, negated, attributed

    @staticmethod
    def _reported_status(c: _Clause, g: VerbGroup) -> Tuple[str, str]:
        by = c.governor
        if by is None or by.verb is None or by.verb.verb is None:
            return (HYPOTHESIS, "") if g.mood == "sub" else (FACT, "")
        words = {by.verb.verb.lemma} | {p.label.lower() for u in by.after if u.kind == ADJP for p in u.phrases}
        who = by.subject[0].label if by.subject and not by.subject[0].pronoun else ""
        for lemmas, status in ((_SUPPOSES, HYPOTHESIS), (_SEEMS, POSSIBILITY), (_MUST, OBLIGATION), (_BELIEVES, OPINION), (_WANTS, INTENTION)):
            if words & lemmas:
                return status, who
        return (HYPOTHESIS, who) if g.mood in ("sub", "cnd") else (FACT, who)

    # ── "Firefox, un browser libero, …" ───────────────────────────────────────────────
    def _appositions(self, clauses: Sequence[_Clause], t: Sequence[Token]) -> List[Proposition]:
        out, base = [], t[0].i
        for c in clauses:
            for phrase in c.appositions if c.subject else ():
                s = c.subject[0]
                out.append(Proposition("", 0, "be" if t[0].language == "en" else "essere", s, phrase, IMPLICIT, False, "active", "ind", "pres", "", [], "", "",
                                       None, None, (), False, APPOSITION, (t[s.first - base].start, t[phrase.last - base].end),
                                       (t[s.last - base].end, t[phrase.first - base].start)))
        return out


def language_of(t: Sequence[Token]) -> str:
    return t[0].language if t else ""


def _inside_quotes(t: Sequence[Token], at: int) -> bool:
    """Is the word at ``at`` between quotation marks?"""
    level, straight = 0, False
    for x in t:
        if x.i >= at:
            break
        level += (x.norm in ("“", "«")) - (x.norm in ("”", "»"))
        straight ^= x.norm == '"'
    return level > 0 or straight


# ── helpers on units ─────────────────────────────────────────────────────────────
def _joint(units: Sequence[Unit], n: int) -> str:
    k = n - 1
    while k >= 0 and units[k].kind == ADVERB:
        k -= 1
    if k < 0:
        return ""
    if units[k].kind == AND:
        return AND
    return units[k].kind if units[k].kind in (COMMA, STOP) else ""


def _orders(u: Optional[Unit]) -> bool:
    """An imperative: "Apri il file", "Open the file"."""
    g = u.verb if u else None
    return g is not None and (g.mood == "imp" or g.person == "2" and g.mood == "ind" or g.mood in ("inf", "ind") and g.tense == "pres" and g.finite
                              and not g.person and g.number in ("p", "") and not g.modal and g.lemma not in ("be", "have"))


def _leads_verb(units: Sequence[Unit], n: int) -> bool:
    """Is this noun phrase the subject of a finite verb that follows it?"""
    k = n + 1
    while k < len(units):
        u = units[k]
        if u.kind == VG and u.verb is not None and u.verb.finite:
            return True
        if u.kind in (ADVERB, PP) or u.kind == VG and u.participle:
            k += 1
            continue
        if u.kind == COMMA:                                        # "i file, come quelli di Windows, contengono…"
            end = next((x for x in range(k + 1, min(k + 7, len(units))) if units[x].kind == COMMA), 0)
            if end and all(x.kind in (NP, PP, ADJP, ADVERB, AND) or x.kind == VG and x.participle for x in units[k + 1:end]):
                k = end + 1
                continue
        return False
    return False


def _narrow(c: _Clause, by: _Clause, described: bool, phrases: Sequence[Phrase]) -> None:
    """A clause without a comma says which one is meant: it belongs to the name before it."""
    if described:
        c.extended = by
    elif c.verb is None and c.subject and phrases and phrases[-1].last == c.subject[-1].last:
        c.subject_only = by
    elif c.verb is not None and c.after and phrases and phrases[-1] in c.after[-1].phrases:
        c.object_only = by


def _describes(u: Unit, units: Sequence[Unit], n: int) -> bool:
    """"Firefox, un browser libero, è…": one phrase with its article between two commas, and then the verb. Anything longer is a list."""
    if len(u.phrases) != 1 or u.phrases[0].pronoun or u.phrases[0].determiner not in ("uno", "il", "a", "the") or n + 2 >= len(units):
        return False
    return units[n + 1].kind == COMMA and units[n + 2].kind == VG and bool(units[n + 2].verb and units[n + 2].verb.finite)


def _antecedent(units: Sequence[Unit], n: int, cur: _Clause) -> Tuple[List[Phrase], bool]:
    """The phrase before, and whether it is what "è" says of the subject."""
    for k in range(n - 1, -1, -1):
        u = units[k]
        if u.kind in (NP, PP) and u.phrases:
            described = bool(cur.verb and cur.verb.verb and cur.verb.verb.copula and cur.after and cur.after[0] is u and cur.subject)
            return (list(cur.subject) if described else [u.phrases[-1]] if u.kind == PP else list(u.phrases)), described
        if u.kind in (VG, SUB, STOP):
            break
    return [], False


def _rival(units: Sequence[Unit], n: int) -> Optional[Phrase]:
    """"un laboratorio dedicato alla ricerca, che ha realizzato…": the noun before the last complement."""
    behind = False
    for k in range(n - 1, -1, -1):
        u = units[k]
        if u.kind in (NP, PP) and u.phrases:
            if u.kind == NP:
                return u.phrases[-1] if behind else None
            behind = True
        elif u.kind in (SUB, STOP, REL) or u.kind == VG and u.verb is not None and u.verb.finite:
            return None
    return None


def _outside_parentheses(units: Sequence[Unit]) -> List[Unit]:
    out: List[Unit] = []
    depth = 0
    closes = sum(u.kind == CLOSE for u in units)
    for u in units:
        if u.kind == OPEN and closes:
            depth += 1
        elif u.kind == CLOSE:
            depth, closes = max(depth - 1, 0), closes - 1
        elif not depth and u.kind != OPEN:
            out.append(u)
    return out


def _acting_subject(units: Sequence[Unit], t: Sequence[Token]) -> List[Unit]:
    """"Handling information responsibly is…", "Capire i cicli è…": the action is the subject."""
    out = list(units)
    first = next((n for n, u in enumerate(out) if u.kind != ADVERB), 0)
    u = out[first] if out else None
    if u is None or u.verb is None or not (u.kind == VG and u.gerund or u.kind == INF and not u.preposition):
        return out
    k = first + 1
    while k < len(out) and out[k].kind in (NP, PP, ADJP, ADVERB, INF):
        k += 1
    if k < len(out) and out[k].kind == VG and out[k].verb is not None and out[k].verb.finite and out[k].verb.person in ("3", "") and (
            u.gerund and t[0].language == "en" or u.kind == INF):
        last = out[k - 1].last
        phrase = Phrase(t[u.first].i, t[last].i, u.verb.head, label_of(t[u.first:last + 1]))
        return out[:first] + [Unit(NP, u.first, last, [phrase])] + out[k:]
    return out


def _whole_infinitives(units: Sequence[Unit], t: Sequence[Token]) -> List[Unit]:
    """"di elaborare fogli elettronici" is one complement."""
    out: List[Unit] = []
    base, i = t[0].i, 0
    while i < len(units):
        u = units[i]
        if u.kind != INF or u.verb is None:
            out.append(u)
            i += 1
            continue
        last, j, noun = u.last, i + 1, False
        while j < len(units):
            v = units[j]
            if v.kind == NP and (noun or _leads_verb(units, j) and _joint(units, j) != ""):
                break
            if v.kind in (NP, PP, ADJP, ADVERB) or v.kind == INF and v.preposition:
                noun = noun or v.kind == NP
                last, j = v.last, j + 1
            elif v.kind == INF and u.verb.lemma in ("fare", "lasciare", "let", "make", "help") and v.first == last + 1:
                last, j = v.last, j + 1                            # "a far ripetere l'operazione"
            elif v.kind in (AND, COMMA) and j + 1 < len(units) and units[j + 1].kind == INF and units[j + 1].preposition in ("", u.preposition):
                last, j, noun = units[j + 1].last, j + 2, False
            else:
                break
        first = u.verb.first - base
        phrase = Phrase(t[first].i, t[last].i, u.verb.head, label_of(t[first:last + 1]))
        out.append(Unit(INF, u.first, last, [phrase], u.verb, u.preposition, gerund=u.gerund))
        i = j
    return out
