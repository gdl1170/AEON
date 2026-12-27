"""ALIE inside AEON: one reader, its registry, and what the rest of the system asks.

It holds no knowledge of its own. The graph, the documents and the memory are asked
for each time, because AEON replaces them when a state is restored; the reader is
rebuilt only when a person changes the dictionary.
"""
from __future__ import annotations

import json
import os
import threading
import time
from collections import Counter
from dataclasses import replace
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from core.error_handling import log_silent_error
from core.linguistic.contracts import STATUSES, ProposedRelation
from core.linguistic.control import READY
from core.linguistic.engine import ALIE, Analysis
from core.linguistic.errors import CONFIRMED, ERRORS, GENERIC, REFUTED
from core.linguistic.learning import LexicalLearningEngine
from core.linguistic.migration import report
from core.linguistic.morphology import DATA, known_lemmas
from core.linguistic.registry import LinguisticRegistry
from core.quality.taxonomy import CANONICAL

#: What each verdict on a relation means for who must review it.
VERDICTS = {
    "confirmed": "la frase dice questa relazione", "refuted": "la frase dice altro", "incomplete": "la frase dice di più: un termine è tagliato",
    "generic": "la frase lega i due termini, ma la relazione non dice come", "not_found": "nella frase non si legge questa relazione",
    "unreadable": "la frase non si riesce a leggere",
}


class LinguisticService:
    def __init__(self, graph: Callable[[], Any], sources: Callable[[], Any], memory: Callable[[], Any] = lambda: None,
                 decided: Callable[[str], bool] = lambda ident: False, accepts: Callable[[str, str, str, str], bool] = lambda s, p, o, sentence: True,
                 registry: Optional[LinguisticRegistry] = None) -> None:
        """``decided(id)``: a person has already confirmed this candidate. ``accepts``: the checks of the quality engine on a relation and its sentence."""
        self._graph, self._sources, self._memory, self._decided, self._accepts = graph, sources, memory, decided, accepts
        self.registry = registry or LinguisticRegistry()
        self.learning = LexicalLearningEngine(self.registry)
        self._lock = threading.RLock()
        self._alie: Optional[ALIE] = None
        self._built = -1
        self._reporting = threading.Lock()
        self._report: Tuple[Any, Dict[str, Any]] = (None, {})
        self._study: Dict[str, Any] = {"running": False, "done": 0, "total": 0, "error": ""}

    @property
    def alie(self) -> ALIE:
        """The reader, with the dictionary, the graph and the documents of now."""
        graph, sources = self._graph(), self._sources()            # before the lock: the quality engine holds its own while it asks ALIE to read
        with self._lock:
            number = self.registry.version
            if self._alie is None or number != self._built:
                self._alie, self._built = ALIE(extra=self.registry.senses(), expressions=self.registry.expressions()), number
            self._alie.connect(graph, sources)
            self._alie.usual = self.registry.usual_language()
            return self._alie

    def analyse(self, text: str, title: str = "", domain: str = "", language: str = "") -> Analysis:
        return self.alie.process(text, {"title": title, "domain": domain}, language or None)

    # ── the relations others read ────────────────────────────────────────────────
    def judge(self, candidate: Any) -> Dict[str, Any]:
        """Does its sentence say this candidate? Every reading is kept in the registry."""
        ident = str(getattr(candidate, "id", ""))
        evidence = [str(x) for x in getattr(candidate, "evidence", None) or () if str(x).strip()]
        if self._decided(ident):
            return {"passes": True, "verdict": CONFIRMED, "reason": "confermata da una persona"}
        if evidence and evidence[0].startswith("[record:"):
            return {"passes": True, "verdict": CONFIRMED, "reason": "riga di una tabella: non è una frase da leggere"}
        if not evidence:
            return {"passes": False, "verdict": "unreadable", "reason": "nessuna frase da leggere"}
        alie = self.alie
        a = alie.process(evidence[0])
        v = alie.errors.check(candidate.subject, candidate.predicate, candidate.object, a)
        reasons = [p["detail"] or p["error"] for p in v.problems]
        decision = ""
        if v.reading is not None:
            control = alie.decision(a, v.reading)
            decision = control["decision"]
            reasons += control["reasons"]
        passes = v.verdict in (CONFIRMED, GENERIC) and decision == READY       # a vague relation is not a false one
        out = {"passes": passes, "verdict": v.verdict, "decision": decision, "reason": "; ".join(dict.fromkeys(reasons)) or VERDICTS[v.verdict],
               "reading": " | ".join((v.reading.subject, v.reading.predicate, v.reading.object, v.reading.status)) if v.reading else "", "proposal": None}
        if not passes and decision == READY and v.reading is not None and v.reading.graph_predicate:
            out["proposal"] = dict(zip(("subject", "predicate", "object"), _in_graph(alie, v.reading)))
        if ident:
            named = f"{candidate.subject} {candidate.object}".casefold()
            meant = [r for r in a.senses if r.term.casefold() in named]
            self._remember(ident, candidate, {**{k: out[k] for k in ("verdict", "decision", "reading", "reason", "proposal")}, "engine": alie.version,
                                              "meanings": {r.term: r.selected or r.state for r in meant}, "why": {r.term: r.reason for r in meant}})
        return out

    def last_reading(self, ident: str) -> Dict[str, Any]:
        """Why a candidate waits, and the relation its sentence says instead."""
        kept = self.registry.interpretations(ident)
        return {} if not kept or kept[-1]["verdict"] == CONFIRMED and kept[-1]["decision"] == READY else kept[-1]

    def _remember(self, ident: str, candidate: Any, reading: Mapping[str, Any]) -> None:
        """A relation read differently from before: both readings stay, and the memory of AEON is told why."""
        before = self.registry.interpret(ident, reading)
        history = getattr(self._memory(), "historical", None)
        if before is not None and history is not None:
            then = before.get("meanings", {})
            changed = [f"«{t}» prima: {then[t]}, ora: {now} ({reading['why'][t]})" for t, now in reading["meanings"].items() if then.get(t, now) != now]
            if not changed or before["verdict"] != reading["verdict"]:
                changed.insert(0, f"prima: {VERDICTS[before['verdict']]}; ora: {VERDICTS[reading['verdict']]} ({reading['reason']})")
            history.record("linguistic_reinterpretation", f"«{candidate.subject} {candidate.predicate} {candidate.object}» {'; '.join(changed)}", "core.linguistic", 0.1)

    # ── the relations ALIE reads ─────────────────────────────────────────────────
    def read_along(self, result: Any, source: str) -> Any:
        """Add to an extraction what ALIE reads plainly in the same text, and complete what was cut."""
        from core.knowledge_extraction import ExtractedRelation

        text = result.cleaned_text or "\n".join(result.paragraphs)
        if not text.strip():
            return result
        alie = self.alie
        a = alie.process(text)
        self.registry.begin(alie.version)
        self.learning.learn(alie, a, source or result.source or "testo")
        self.registry.save(self.registry.EVERY)
        relations, known = [], set()
        for r in result.relations:
            v = alie.check(r.subject, r.predicate, r.object, r.source_sentence) if r.source_sentence else None
            # the same two terms: whole and clean, and with the relation the sentence gives them
            if v is not None and v.reading is not None and v.reading.graph_predicate and self._ready(alie, v.reading, r.source_sentence):
                r = _completed(alie, r, v.reading)
            if _key(r.subject, r.predicate, r.object) not in known:
                known.add(_key(r.subject, r.predicate, r.object))
                relations.append(r)
        proposed: Counter = Counter()
        for v, r in zip(a.for_validation, a.relations):
            if v["decision"] != READY or not r.graph_predicate or _key(*_in_graph(alie, r)) in known:
                continue
            known.add(_key(*_in_graph(alie, r)))
            if r.confidence is None:
                proposed["non misurate"] += 1
            elif self._accepts(*_in_graph(alie, r), r.evidence):
                proposed["proposte"] += 1
                relations.append(ExtractedRelation(*_in_graph(alie, r), r.confidence, r.evidence[:200], r.evidence))
            else:                                                  # a doubt of its own is not worth the time of a person: it is only counted
                proposed["non accettate dalla qualità"] += 1
        self.registry.count({"proposals": proposed})
        return replace(result, relations=relations)

    @staticmethod
    def _ready(alie: ALIE, reading: ProposedRelation, sentence: str) -> bool:
        return alie.decision(alie.process(sentence), reading)["decision"] == READY

    def statements(self, sentence: str, read: Sequence[Tuple[str, str, str]] = ()) -> Tuple[Tuple[str, str, str], ...]:
        """What a sentence says: what the extractor ``read``, without what the grammar denies, and then what ALIE reads plainly."""
        alie = self.alie
        a = alie.process(sentence)
        kept = [r for r in read if alie.errors.check(*r, a).verdict != REFUTED]
        return tuple(dict.fromkeys([*kept, *_plain(alie, a)]))

    def plainly(self, subject: str, predicate: str, obj: str, sentence: str) -> bool:
        """Does ALIE read this very relation in the sentence, whole and as a fact?"""
        alie = self.alie
        return _key(subject, predicate, obj) in {_key(*r) for r in _plain(alie, alie.process(sentence))}

    # ── reading what is already kept ─────────────────────────────────────────────
    def report(self, limit: int = 200) -> Dict[str, Any]:
        """What ALIE finds in the graph as it is; made again only when the graph or the engine changes."""
        graph, alie = self._graph(), self.alie
        key = (id(graph), len(graph.nodes), len(graph.edges), alie.version, limit)
        with self._reporting:                                      # seconds of work: who reads or judges does not wait for it
            if self._report[0] != key:
                self._report = (key, report(alie, graph, limit))
            return self._report[1]

    def study_documents(self) -> bool:
        """Read the documents AEON keeps, to learn their words. In the background; it writes only the registry."""
        texts, version = getattr(self._sources(), "texts", None) or {}, self.alie.version
        with self._lock:
            if self._study["running"] or not texts:
                return False
            self.registry.begin(version)
            seen = self.registry.documents()
            todo = {f"file:{k}": v for k, v in texts.items() if f"file:{k}" not in seen}
            self._study = {"running": True, "done": 0, "total": len(todo), "error": ""}
        threading.Thread(target=self._read_all, args=(todo,), name="linguistic-study", daemon=True).start()
        return True

    def _read_all(self, texts: Mapping[str, str]) -> None:
        unread = 0
        try:
            for name, text in texts.items():
                for part in _parts(text):
                    try:
                        self.learning.learn(self.alie, self.alie.process(part, {"title": name}), name)
                    except Exception as exc:                       # the other pieces are still worth reading; the panel says how many were not
                        log_silent_error("linguistic", "study", exc=exc)
                        unread += 1
                        self._study["error"] = f"{unread} {'pezzo di testo non è stato letto' if unread == 1 else 'pezzi di testo non sono stati letti'} ({type(exc).__name__})"
                    time.sleep(0.005)                              # who is asking something comes first
                self._study["done"] += 1
                self.registry.save(self.registry.EVERY)
        finally:
            self.registry.save()
            self._study["running"] = False

    # ── what the panel shows ─────────────────────────────────────────────────────
    def overview(self) -> Dict[str, Any]:
        alie, totals = self.alie, self.registry.totals()
        records = self.registry.records()
        return {
            "version": alie.version, "study": dict(self._study), "documents": self.registry.documents(), "totals": totals,
            "error_names": ERRORS, "status_names": STATUSES, "evaluation": evaluation(), "performance": alie.performance(),
            "dictionary": {"lemmas": {code: len(set().union(*(known_lemmas(code, pos) for pos in ("NOUN", "VERB", "ADJ")))) for code in ("it", "en")}, "senses": len(alie.lexicon.senses), "terms": sum(len(v) for s in alie.lexicon.senses.values() for v in s.terms.values()),
                           "predicates": len(alie.predicates.definitions), "learned": {s: sum(r["state"] == s for r in records) for s in dict.fromkeys(r["state"] for r in records)}},
            "versions": self.registry.versions(), "unknown_words": self.registry.observations(least=3)[:40],
            "reread": len(self.registry.reread()), "problems": self.registry.problems(),
        }


def _in_graph(alie: ALIE, r: ProposedRelation) -> Tuple[str, str, str]:
    """The relation with the names and the direction the Knowledge Graph uses: "il linguaggio Python" is the node Python."""
    subject, obj = (alie.lexicon.name_in(x) or x for x in (r.subject, r.object))
    return (obj, r.graph_predicate, subject) if r.graph_swapped else (subject, r.graph_predicate, obj)


def _plain(alie: ALIE, a: Analysis) -> List[Tuple[str, str, str]]:
    """What the controller lets through, as the graph would write it."""
    return [_in_graph(alie, r) for v, r in zip(a.for_validation, a.relations) if v["decision"] == READY and r.graph_predicate]


def _completed(alie: ALIE, r: Any, reading: ProposedRelation) -> Any:
    """The relation ``r`` with its terms whole and clean; its name changes only when the sentence says another one."""
    subject, predicate, obj = _in_graph(alie, reading)
    (name, turned), (said, other) = (CANONICAL.get(p, (p, False)) for p in (r.predicate, predicate))
    if name != said:
        return replace(r, subject=subject, predicate=predicate, object=obj)
    return replace(r, subject=subject, object=obj) if turned == other else replace(r, subject=obj, object=subject)


def _key(subject: str, predicate: str, obj: str) -> tuple:
    return tuple(" ".join(x.casefold().split()) for x in (subject, predicate, obj))


def _parts(text: str, size: int = 4000) -> List[str]:
    """A long text in pieces that end with a paragraph or a sentence."""
    out, at = [], 0
    while at < len(text):
        end = min(at + size, len(text))
        if end < len(text):
            cut = max(text.rfind("\n\n", at + size // 2, end), text.rfind(". ", at + size // 2, end) + 1)
            end = cut if cut > at else end
        out.append(text[at:end])
        at = end
    return out


def evaluation() -> Dict[str, Any]:
    """What was measured on the sentences annotated by hand; empty when nobody has measured."""
    path = os.path.join(DATA, "evaluation.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)
