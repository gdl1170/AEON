"""SemanticErrorDetectionEngine: where a reading, or a stored relation, goes wrong.

``inspect`` lists the problems of an analysis; ``check`` compares a relation
somebody else read ("Excel created Microsoft") with what the sentence says and
with what the lexicon knows. It names the error and explains it. It corrects
nothing: a doubtful relation goes to a person.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from core.linguistic.contracts import ASSERTED, CONDITION, NEGATED, STATUSES, UNRESOLVED_REFERENCE, ProposedRelation
from core.linguistic.lexicon import HAS_PART, PART_OF, SAME_MEANING, Match, SemanticLexicon, SynonymEngine
from core.quality.taxonomy import CANONICAL, GENERIC_PREDICATES, disjoint

ERRORS_VERSION = "errors/2"
ERRORS: Dict[str, str] = {
    "IMPROPER_SYNONYM": "due termini diversi trattati come sinonimi",
    "UNRESOLVED_HOMONYM": "una parola con più significati, e il contesto non dice quale",
    "INVERTED_RELATION": "soggetto e oggetto scambiati",
    "INCOMPLETE_PREDICATE": "alla relazione manca il soggetto o l'oggetto",
    "INCOMPLETE_ARGUMENT": "il soggetto o l'oggetto è stato tagliato",
    "WRONG_PREDICATE": "la frase dice un'altra relazione",
    "CLASSIFICATION_ERROR": "classificazione in contrasto con il lessico",
    "CATEGORY_INSTANCE_CONFUSION": "una categoria scambiata per un singolo elemento, o il contrario",
    "PART_WHOLE_CONFUSION": "una parte scambiata per un tipo dell'intero",
    "PRODUCT_PRODUCER_CONFUSION": "un prodotto scambiato per chi lo produce",
    "COMPONENT_SYSTEM_CONFUSION": "un tipo di sistema scambiato per una sua parte",
    "NEGATION_IGNORED": "la frase nega ciò che la relazione afferma",
    "NOT_A_FACT": "la frase non lo afferma come un fatto",
    "PASSIVE_MISREAD": "frase passiva letta come attiva",
    "UNRESOLVED_PRONOUN": "un pronome che non si sa a chi si riferisca",
    "INCOMPLETE_TITLE": "un titolo o un testo senza verbo",
    "FRAGMENT_AS_DEFINITION": "un frammento letto come definizione",
    "EQUIVALENCE_BY_SIMILARITY": "due nomi uniti solo perché si somigliano",
}
CONFIRMED, REFUTED, INCOMPLETE, NOT_FOUND, UNREADABLE = "confirmed", "refuted", "incomplete", "not_found", "unreadable"
GENERIC = "generic"
#: Relations that say the same thing for the comparison.
_FAMILIES = ({"IS_A", "INSTANCE_OF", "BELONGS_TO_CATEGORY", "SAME_AS"}, {"HAS_PART", "CONTAINS", "HAS_PROPERTY"},
             {"REQUIRES", "DEPENDS_ON"}, {"USES", "RUNS_ON"}, {"SUPPORTS", "ENABLES"}, {"MANAGES", "CONTROLS"}, {"LOCATED_IN", "HELD_IN"}, {"BELONGS_TO", "WORKS_AT"},
             {"USED_FOR", "ENABLES"}, {"CAUSES", "PRODUCES", "CREATES"}, {"PROVIDES", "PRODUCES", "CREATES"})
#: The same fact told from the other side: "il file contiene i dati", "i dati fanno parte del file".
_MIRRORS = ({"PART_OF", "HAS_PART"}, {"PART_OF", "CONTAINS"}, {"PART_OF", "HAS_PROPERTY"}, {"PART_OF", "HOSTS"}, {"LOCATED_IN", "HOSTS"}, {"LOCATED_IN", "CONTAINS"},
            {"DEVELOPED_BY", "CREATES"}, {"DEVELOPED_BY", "PRODUCES"})
_SYMMETRIC = frozenset(("SAME_AS", "RELATED_TO", "CONNECTS_TO", "DISJOINT_WITH", "NEAR"))


def problem(code: str, where: str = "", detail: str = "", span: Tuple[int, int] = (0, 0)) -> Dict[str, Any]:
    return {"code": code, "error": ERRORS[code], "where": where, "detail": detail, "span": list(span)}


@dataclass
class Verdict:
    """What the sentence says of a relation that somebody else read."""

    verdict: str
    problems: List[Dict[str, Any]] = field(default_factory=list)
    reading: Optional[ProposedRelation] = None

    def to_dict(self) -> Dict[str, Any]:
        return {"verdict": self.verdict, "problems": self.problems, "reading": self.reading.to_dict() if self.reading else None}


class SemanticErrorDetectionEngine:
    def __init__(self, lexicon: SemanticLexicon, synonyms: SynonymEngine) -> None:
        self.lexicon, self.synonyms = lexicon, synonyms

    # ── an analysis ─────────────────────────────────────────────────────────────
    def inspect(self, analysis: Any) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for r in analysis.senses:
            if r.state != "CLEAR":
                out.append(problem("UNRESOLVED_HOMONYM", r.term, r.reason, r.span))
        for r in analysis.references:
            if r.state == UNRESOLVED_REFERENCE and r.kind != "implicit":
                out.append(problem("UNRESOLVED_PRONOUN", r.expression, r.reason, r.span))
        for s in analysis.segments:
            if s.kind in ("heading", "fragment"):
                out.append(problem("INCOMPLETE_TITLE", s.text[:80], "senza un verbo non si ricava nessuna relazione", (s.start, s.end)))
        meant = _meant(analysis)
        for r in analysis.relations:
            for p in self.meaning(r.subject, r.predicate, r.object, r.status, meant):
                out.append({**p, "where": f"{r.subject} {r.predicate} {r.object}", "span": list(r.span)})
        return out

    # ── what the lexicon knows ──────────────────────────────────────────────────────
    def meaning(self, subject: str, predicate: str, obj: str, status: str = "FACT", meant: Optional[Mapping[str, str]] = None) -> List[Dict[str, Any]]:
        """Contrasts between a relation and the meanings of its two terms. ``meant``: the meaning the context gave to a term."""
        if status not in ASSERTED:
            return []
        left, right = ([m for m in found if m.sense.id == (meant or {}).get(term)] or found
                       for term, found in ((subject, self.lexicon.find(subject)), (obj, self.lexicon.find_class(obj))))
        out: List[Dict[str, Any]] = []
        if predicate == "SAME_AS":
            how = self.synonyms.relation(subject, obj)
            if left and right and not how["same_meaning"]:
                out.append(problem("IMPROPER_SYNONYM", detail=how["reason"]))
            elif not (left and right) and "hanno in comune solo" in how["reason"]:
                out.append(problem("EQUIVALENCE_BY_SIMILARITY", detail=how["reason"]))
            return out
        if len(left) != 1 or len(right) != 1:
            return out                                             # several meanings: the lexicon alone cannot tell
        a, b = left[0].sense, right[0].sense
        if predicate in ("IS_A", "INSTANCE_OF", "BELONGS_TO_CATEGORY"):
            wider = self.lexicon.wider(a.id)
            if a.id == b.id or b in wider:
                return out
            if b in self.lexicon.linked(a.id, PART_OF) or a in self.lexicon.linked(b.id, HAS_PART):
                out.append(problem("PART_WHOLE_CONFUSION", detail=f"«{a.label}» è una parte di «{b.label}», non un suo tipo"))
            elif b.type in ("ORGANIZATION", "PERSON") and a.type not in ("ORGANIZATION", "PERSON"):
                out.append(problem("PRODUCT_PRODUCER_CONFUSION", detail=f"«{b.label}» è di tipo {b.type}: può produrre «{a.label}», non esserne la categoria"))
            elif b.name:
                out.append(problem("CATEGORY_INSTANCE_CONFUSION", detail=f"«{b.label}» è un nome, non una categoria"))
            elif disjoint(a.type, b.type) or wider and b.type == a.type:
                classes = ", ".join(s.label for s in wider[:2]) or a.type
                out.append(problem("CLASSIFICATION_ERROR", detail=f"nel lessico «{a.label}» rientra in «{classes}», non in «{b.label}»"))
        elif predicate == "PART_OF" and b in self.lexicon.wider(a.id):
            out.append(problem("COMPONENT_SYSTEM_CONFUSION", detail=f"«{a.label}» è un tipo di «{b.label}», non una sua parte"))
        return out

    # ── a relation read by somebody else ─────────────────────────────────────────────
    def check(self, subject: str, predicate: str, obj: str, analysis: Any) -> Verdict:
        """``predicate`` is the name the graph uses; ``analysis`` that of its sentence."""
        name, swapped = CANONICAL.get(str(predicate).lower(), (str(predicate).upper(), False))
        left, right = (obj, subject) if swapped else (subject, obj)
        contrasts = self.meaning(left, name, right, meant=_meant(analysis))
        a, b = self._words(left), self._words(right)
        best: Optional[Verdict] = None
        for r in analysis.relations:
            found = self._compare(a, b, name, r)
            if found is not None and (best is None or _RANK[found.verdict] < _RANK[best.verdict]):
                best = found
        if best is None or best.verdict == REFUTED and best.problems[0]["code"] == "WRONG_PREDICATE":
            told = self._from_propositions(a, b, name, analysis)
            best = told if best is None or told.verdict in (CONFIRMED, INCOMPLETE) else best
        if best.verdict == CONFIRMED and contrasts:
            return Verdict(REFUTED, contrasts, best.reading)
        best.problems = best.problems + contrasts
        return best

    def _words(self, label: str) -> Tuple[str, ...]:
        """The label word by word in its basic form, articles left out."""
        key = self.lexicon.key(label, "it").split()
        return tuple(w for w in key if w not in ("il", "uno", "the", "a", "di", "of", "lo", "la"))

    def _compare(self, a: Tuple[str, ...], b: Tuple[str, ...], name: str, r: ProposedRelation) -> Optional[Verdict]:
        x, y = self._words(r.subject), self._words(r.object)
        mirrored = {name, r.predicate} in _MIRRORS
        same = mirrored or _family(name, r.predicate)
        for p, q, turned in ((x, y, False), (y, x, True)):
            left, right = (_covers(stored, said) if _covers(stored, said) != "part" or stored != self._words(self.lexicon.name_in(label)) else "all"
                           for stored, said, label in ((a, p, r.object if turned else r.subject), (b, q, r.subject if turned else r.object)))
            if not left or not right:
                continue
            if turned != mirrored and r.predicate not in _SYMMETRIC and same:
                return Verdict(REFUTED, [problem("INVERTED_RELATION", detail=f"la frase dice «{r.subject}» {r.predicate} «{r.object}»", span=r.span)], r)
            vague = not same and name in GENERIC_PREDICATES
            if turned and not same and not vague:
                return Verdict(REFUTED, [problem("WRONG_PREDICATE", detail=f"la frase dice «{r.subject}» {r.predicate} «{r.object}»", span=r.span)], r)
            if r.status == NEGATED:
                return Verdict(REFUTED, [problem("NEGATION_IGNORED", detail=STATUSES[r.status], span=r.span)], r)
            if r.status not in ASSERTED or r.condition:
                return Verdict(REFUTED, [problem("NOT_A_FACT", detail=STATUSES[r.status if r.status not in ASSERTED else CONDITION], span=r.span)], r)
            if vague:
                return Verdict(GENERIC, [problem("WRONG_PREDICATE", detail=f"la frase dice {r.predicate}: la relazione dice solo che un legame c'è", span=r.span)], r)
            if not same:
                return Verdict(REFUTED, [problem("WRONG_PREDICATE", detail=f"la frase dice {r.predicate}, non {name}", span=r.span)], r)
            if left == "part" or right == "part":
                cut = r.subject if left == "part" else r.object
                return Verdict(INCOMPLETE, [problem("INCOMPLETE_ARGUMENT", detail=f"nella frase è «{cut}»", span=r.span)], r)
            return Verdict(CONFIRMED, [], r)
        return None

    def _from_propositions(self, a: Tuple[str, ...], b: Tuple[str, ...], name: str, analysis: Any) -> Verdict:
        """No relation of the vocabulary joins the two terms: what does the sentence say?"""
        if not analysis.propositions:
            kinds = {s.kind for s in analysis.segments}
            if kinds <= {"heading", "fragment", "list_item", "code"}:
                return Verdict(REFUTED, [problem("FRAGMENT_AS_DEFINITION", detail="il testo non ha un verbo: non afferma niente")])
            return Verdict(UNREADABLE)
        for p in analysis.propositions:
            if p.subject is None or p.object is None:
                continue
            x, y = self._words(p.subject.label), self._words(p.object.label)
            if _covers(a, x) and any(k == "a chi" and _covers(b, self._words(v.label)) for k, v in p.arguments):
                return Verdict(INCOMPLETE, [problem("INCOMPLETE_ARGUMENT", detail=f"la frase dice che permette di «{p.object.label}»", span=p.span)])
            plain = p.status in ASSERTED and not p.condition and _covers(a, x) == "all" and _covers(b, y) == "all"
            if plain and p.verb in ("essere", "be") and name == "IS_A":
                return Verdict(CONFIRMED)
            if plain and name in GENERIC_PREDICATES and " " not in p.verb:
                said = ProposedRelation(p.subject.label, name, p.object.label, p.status, proposition=p.id, span=p.span, explicit=p.explicit, attributed_to=p.attributed_to,
                                        issues=[{"code": code, "message": message} for code, message in p.problems])
                return Verdict(GENERIC, [problem("WRONG_PREDICATE", detail=f"la frase dice «{p.verb}»: la relazione dice solo che un legame c'è", span=p.span)], said)
            if _covers(a, x) and _covers(b, y) or _covers(a, y) and _covers(b, x):
                if p.status not in ASSERTED:
                    code = "NEGATION_IGNORED" if p.status == NEGATED else "NOT_A_FACT"
                    return Verdict(REFUTED, [problem(code, detail=STATUSES[p.status], span=p.span)])
                return Verdict(NOT_FOUND, [problem("WRONG_PREDICATE", detail=f"la frase usa il verbo «{p.verb}», che non esprime {name}", span=p.span)])
        return Verdict(NOT_FOUND)


def _meant(analysis: Any) -> Dict[str, str]:
    return {r.term: r.selected for r in analysis.senses if r.selected}


#: What follows these words says where, when or what for: it does not complete the name before.
_ADDS = frozenset("per con in su tra fra durante sotto sopra dentro e ed o for with in on at between during under over within from by and or as like".split())
_RANK = {CONFIRMED: 0, REFUTED: 1, INCOMPLETE: 2, GENERIC: 3, NOT_FOUND: 4, UNREADABLE: 5}


def _family(a: str, b: str) -> bool:
    return a == b or any(a in f and b in f for f in _FAMILIES)


def _covers(stored: Sequence[str], read: Sequence[str]) -> str:
    """"all" when the two labels are the same words, "part" when the stored one is cut short, "" otherwise."""
    if not stored or not read:
        return ""
    if tuple(stored) == tuple(read):
        return "all"
    n = len(stored)
    if tuple(read[:n]) == tuple(stored) and read[n:][:1] and read[n] in _ADDS:
        return "all"                                               # "personal data for marketing purposes": the name was already whole
    if any(tuple(read[i:i + n]) == tuple(stored) for i in range(len(read) - n + 1)):
        return "part"
    m = len(read)
    at = next((i for i in range(n - m + 1) if tuple(stored[i:i + m]) == tuple(read)), None)
    # "due guanti e Tommaso torna a casa": the stored name runs into the next statement
    return "" if at is None or stored[at + m:][:1] and stored[at + m] in ("e", "ed", "ma", "and", "but") and len(stored) - at - m > 2 else "all"


def chosen(matches: Sequence[Match], sense: str) -> Optional[Match]:
    return next((m for m in matches if m.sense.id == sense), None)


__all__ = ["ERRORS", "SAME_MEANING", "SemanticErrorDetectionEngine", "Verdict", "problem", "chosen"]
