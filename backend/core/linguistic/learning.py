"""LexicalLearningEngine: what a text teaches about words.

It looks for things a text says openly: a sigla explained in brackets, "detto
anche", a definition, another spelling of a known term, a verb the vocabulary has
no relation for. Each becomes a candidate with its sentence and its document. Two
words met in similar sentences are NOT a candidate: likeness of context proves
nothing. Nobody but a person makes a candidate part of the dictionary.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, Iterator, List, Optional, Tuple

from core.linguistic.contracts import CLEAR, FACT, Phrase, Token
from core.linguistic.engine import ALIE, Analysis
from core.linguistic.english import MODALS as EN_MODALS
from core.linguistic.grammar import NP, PP, REL
from core.linguistic.italian import MODALS
from core.linguistic.languages import PROFILES
from core.linguistic.lexicon import ACRONYM, ALIAS, LEXICAL_VARIANT
from core.linguistic.linking import plain
from core.linguistic.references import explained_acronyms
from core.linguistic.registry import LinguisticRegistry

#: "X, detto anche Y": the words that give a thing another name.
_NAMING = frozenset("detto chiamato denominato noto conosciuto soprannominato called known named termed nicknamed".split())
#: "also called": the two names stand for the same thing. Without it "un file chiamato X" only gives a file its name.
_ALSO = frozenset("anche pure altrimenti also otherwise alternatively".split())
_BETWEEN = _ALSO | frozenset("anche appunto così pure comunemente spesso talvolta come semplicemente normalmente also commonly often sometimes as simply usually".split())
#: Verbs that say nothing on their own.
_PLAIN = frozenset("essere avere fare venire andare prendere dare mettere be have do make get take go let".split()) | set(MODALS) | set(EN_MODALS)
_WORD = re.compile(r"[^\W\d_]{3,24}")
#: Relations whose sentence tells what a term is.
_DEFINING = ("IS_A", "INSTANCE_OF")


class LexicalLearningEngine:
    def __init__(self, registry: LinguisticRegistry) -> None:
        self.registry = registry

    def learn(self, alie: ALIE, a: Analysis, source: str) -> int:
        """Record what ``a`` says about words; the number of candidates met."""
        source = source.strip().lower()                              # one name per document, however it was written
        found = [*self._acronyms(alie, a), *self._other_names(alie, a), *self._definitions(alie, a), *self._spellings(alie, a), *self._verbs(alie, a)]
        for kind, term, language, data, more in found:
            self.registry.propose(kind, term, language, data, source=source, **more)
        unknown: Dict[str, List[str]] = {}
        for t in a.tokens:
            if t.source == "guess" and t.pos in ("NOUN", "VERB", "ADJ", "ADV") and t.language in ("it", "en") and _WORD.fullmatch(t.norm) and not t.norm.isupper():
                if not any(t.norm.lower() in p.function_words for p in PROFILES.values()):
                    unknown.setdefault(t.language, []).append(t.lemma.lower())
        for language, words in unknown.items():
            self.registry.observe(language, words, source)
        self.registry.count(totals(a))
        self.registry.read(source, a.quality["words"], language=a.language if a.language in PROFILES else "")
        return len(found)

    # ── what a text says of words ─────────────────────────────────────────────────
    def _acronyms(self, alie: ALIE, a: Analysis) -> Iterator[Tuple[str, str, str, Dict[str, Any], Dict[str, Any]]]:
        """"Central Processing Unit (CPU)"."""
        for s in a.segments:
            if s.language not in ("it", "en") or s.kind == "code":
                continue
            for short, long, _ in explained_acronyms(s.text):
                a.acronyms.append({"acronym": short, "expansion": long, "segment": s.i})
                known = alie.lexicon.find(short)
                if any(m.sense.kind(long) or m.sense.label.lower() == long.lower() for m in known):
                    continue
                meant = [m.sense for m in alie.lexicon.find(long)]
                data = {"other": long, "relation": ACRONYM, "sense": meant[0].id if len(meant) == 1 else ""}
                contrast = f"nel dizionario «{short}» sta per «{known[0].sense.label}»" if known and not meant else ""
                yield "SYNONYM_RELATION", short, s.language, data, {"sentence": s.text, "key": (long,), "contrast": contrast, "node": self._node(alie, long)}

    def _other_names(self, alie: ALIE, a: Analysis) -> Iterator[Tuple[str, str, str, Dict[str, Any], Dict[str, Any]]]:
        """"il World Wide Web, detto anche Web". Not "un file chiamato X", nor "il nodo che trasmette è chiamato X": there X names one of them."""
        told = {p.verb_span[0]: p for p in a.propositions if p.verb_span}
        for s in a.segments:
            units = a.units.get(s.i)
            if not units:
                continue
            t = a.tokens_of(s)
            for n, word in enumerate(t):
                if word.lemma not in _NAMING and not (word.mood == "part" and word.lemma in ("chiamare", "dire", "denominare", "conoscere", "call", "know", "name", "term")):
                    continue
                left = n - 1
                while left >= 0 and (t[left].norm in (",", "(") or t[left].pos in ("AUX", "ADV")):
                    left -= 1
                skipped = t[left + 1:n]
                also = any(x.norm.lower() in _ALSO for x in (*skipped, *t[n + 1:n + 3]))
                p = next((told[x.start] for x in (*skipped, word) if x.start in told), None) if any(x.pos == "AUX" for x in skipped) else None
                named = (p.object if p.voice == "passive" else p.subject) if p is not None else None
                if any(x.pos == "AUX" for x in skipped) and (p is None or p.status != FACT or p.tense != "pres" or named is None or any(u.kind == REL and u.first < n for u in units)):
                    continue
                right = n + 1
                while right < len(t) and (t[right].norm.lower() in _BETWEEN or t[right].norm in ("«", "“", '"')):
                    right += 1
                name, other = named or self._ends(units, t, left), self._starts(units, t, right)
                known = name is not None and (name.determiner in ("il", "the") or a.tokens[name.head].pos == "PROPN")
                if not also and not (known and (p is not None or any(x.norm in (",", "(") for x in skipped))):
                    continue
                if name is None or other is None or name.pronoun or other.pronoun or len(other.label.split()) > 4 or len(name.label.split()) > 5:
                    continue
                if alie.synonyms.relation(other.label, name.label)["same_meaning"]:
                    continue
                meant = [m.sense for m in alie.lexicon.find(name.label, s.language)]
                node = self._node(alie, name.label)
                kind = "ENTITY_ALIAS" if node else "SYNONYM_RELATION"
                yield kind, other.label, s.language, {"other": name.label, "relation": ALIAS, "sense": meant[0].id if len(meant) == 1 else ""}, {
                    "sentence": s.text, "key": (name.label,), "node": node}

    @staticmethod
    def _ends(units: Any, t: List[Token], at: int) -> Optional[Phrase]:
        if at < 0:
            return None
        return next((p for u in units if u.kind == NP for p in u.phrases if p.last == t[at].i), None)

    @staticmethod
    def _starts(units: Any, t: List[Token], at: int) -> Optional[Phrase]:
        if at >= len(t):
            return None
        return next((p for u in units if u.kind in (NP, PP) for p in u.phrases if p.first == t[at].i), None)

    def _definitions(self, alie: ALIE, a: Analysis) -> Iterator[Tuple[str, str, str, Dict[str, Any], Dict[str, Any]]]:
        """A term the dictionary lacks and the text defines; or one it holds with another meaning."""
        for v, r in zip(a.for_validation, a.relations):
            if v["decision"] != "READY" or r.predicate not in _DEFINING or len(r.subject.split()) > 4 or r.subject[:1].isdigit():
                continue
            language = next((s.language for s in a.segments if s.start <= r.span[0] < s.end), "")
            if language not in ("it", "en"):
                continue
            known = alie.lexicon.find(r.subject, language) or alie.lexicon.find(r.subject)
            p = next((p for p in a.propositions if p.id == r.proposition), None)
            head = a.tokens[p.object.head] if p is not None and p.object is not None else None
            if head is None or r.object_determiner in ("il", "the") or not r.object_determiner and head.number != "p" or "_" in r.object or head.pos != "NOUN" or head.lemma in ("frutto", "conseguenza", "result"):
                continue                                             # "è la sede di…", "è nota come…": it says which one, or how, not what a term means
            category, sure = alie.type_of(r.object)
            data = {"definition": f"{r.object}", "category": category if sure != "unknown" else "", "wider": "", "name": r.predicate == "INSTANCE_OF"}
            wider = alie.lexicon.find(r.object, language)
            if len(wider) == 1:
                data["wider"] = wider[0].sense.id
            more = {"sentence": r.evidence, "key": (r.object,), "node": self._node(alie, r.subject)}
            if not known:
                yield "LEXICAL_ENTRY", r.subject, language, data, more
            elif alie.errors.meaning(r.subject, r.predicate, r.object):
                yield "LEXICAL_SENSE", r.subject, language, data, {**more, "contrast": f"il dizionario lo definisce «{known[0].sense.definition}»"}

    def _spellings(self, alie: ALIE, a: Analysis) -> Iterator[Tuple[str, str, str, Dict[str, Any], Dict[str, Any]]]:
        """"e-mail" and "email": the same letters, written differently."""
        for e in a.entities:
            if e["sense"] or " " not in e["mention"] and "-" not in e["mention"]:
                continue
            joined = plain(e["mention"])
            match = next((m for language in ("it", "en") for m in alie.lexicon.find(joined, language)), None)
            if match is not None and match.term.lower() != e["mention"].lower():
                sentence = next((s.text for s in a.segments if s.start <= e["span"][0] < s.end), "")
                yield "LEXICAL_VARIANT", e["mention"], match.language, {"other": match.term, "relation": LEXICAL_VARIANT, "sense": match.sense.id}, {"sentence": sentence, "key": (match.term,)}

    def _verbs(self, alie: ALIE, a: Analysis) -> Iterator[Tuple[str, str, str, Dict[str, Any], Dict[str, Any]]]:
        """A verb that joins two names and that no relation of the vocabulary covers."""
        said = {r.proposition for r in a.relations}
        for p in a.propositions:
            if p.id in said or p.status != FACT or p.subject is None or p.object is None or p.subject.pronoun or p.object.pronoun or p.problems:
                continue
            head, verb = a.tokens[p.object.head], p.verb
            if verb.split(" ")[0] in _PLAIN or head.pos not in ("NOUN", "PROPN") or alie.predicates.expressions(verb):
                continue
            s = a.segments[p.segment]
            if s.kind != "sentence" or a.tokens[p.subject.head].source == "guess" and a.tokens[p.subject.head].pos != "PROPN":
                continue
            yield "PREDICATE_DEFINITION", verb, s.language, {"expression": f"{verb} >", "predicate": ""}, {"sentence": s.text}

    @staticmethod
    def _node(alie: ALIE, label: str) -> str:
        node = alie._node(label)
        return str(node.label) if node is not None else ""


def totals(a: Analysis) -> Dict[str, Dict[str, int]]:
    """What one analysis adds to the counts of the dashboard."""
    words = [t for t in a.tokens if t.pos not in ("PUNCT", "SYM")]
    return {
        "analyses": {"texts": 1, "words": len(words), "words_known": a.quality["words_known"], "sentences": a.quality["sentences"], "sentences_read": a.quality["sentences_read"],
                     "propositions": len(a.propositions), "relations": len(a.relations), "relations_ready": a.quality["relations_ready"]},
        "languages": Counter(s.language for s in a.segments if s.kind in ("sentence", "question", "list_item")),
        "segments": Counter(s.kind for s in a.segments),
        "statuses": Counter(p.status for p in a.propositions),
        "predicates": Counter(r.predicate for r in a.relations),
        "meanings": Counter(r.level or "ambiguo" for r in a.senses),
        "references": Counter(r.kind if r.state == CLEAR else "irrisolto" for r in a.references),
        "entities": Counter(e["link"]["result"] for e in a.entities),
        "problems": Counter(p["code"] for p in a.problems),
        "milliseconds": {k: round(v) for k, v in a.timings.items()},
    }
