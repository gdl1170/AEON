"""CognitiveQualityEngine: how good the knowledge of AEON is, and why.

It brings together the graph, the candidates, the retained documents, the
memory and the evaluation, and answers ten questions separately for every
relation (``ASPECTS``). Nothing here writes the graph: a doubt becomes an entry
to review, a correction goes through the acquisition engine as a new candidate,
and the old version stays where it is.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections import Counter
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from core.candidate_knowledge import source_reliability
from core.evidence_census import EXTRACTED as READ_FROM_SOURCE
from core.evidence_census import GENERATED, classify_evidence, edge_evidence_class, retained_documents
from core.quality import lifecycle as lc
from core.quality.conflicts import OPEN, OUTDATED, ConflictDetectionEngine, Statement, statement_text
from core.quality.evidence import (
    ADMISSION,
    EXACT,
    INDEPENDENT,
    NORMALIZED,
    NOT_FOUND,
    OBSERVATIONS,
    UNVERIFIABLE,
    EvidenceManager,
    classify_observation,
    classify_source,
    evidence_id,
)
from core.quality.ledger import CONFIRMED, CORRECTED, IN_REVIEW, REJECTED, REOPENED, QualityLedger
from core.quality.metrics import CognitiveMetricsEngine, knowledge_metrics
from core.quality.relations import (
    CHECKS,
    INCOMPLETE,
    REVIEW,
    RULES_VERSION,
    VALID,
    WRONG,
    RelationReport,
    RelationValidationEngine,
)
from core.quality.sources import SourceIndex
from core.quality.taxonomy import (
    GENERIC_PREDICATES,
    NODE_TYPES,
    NodeClass,
    canonical_relation,
    classify,
    share_only_a_word,
)
from core.relation_verbalizer import _name_key, _statements, is_affirmed, normalize_relation
from core.relevance.domain_alignment import DomainAlignment
from core.relevance.retrieval_validator import domain_label

ENGINE_VERSION = "quality/1"

#: The ten questions, each with the field that answers it. No single score replaces them.
ASPECTS = {
    "extraction": "A. Validità dell'estrazione",
    "evidence": "B. Qualità dell'evidenza",
    "semantics": "C. Correttezza semantica",
    "context": "D. Coerenza con il contesto",
    "source": "E. Affidabilità della fonte",
    "independence": "F. Indipendenza delle conferme",
    "coherence": "G. Coerenza con le conoscenze esistenti",
    "relation": "H. Affidabilità della relazione",
    "consolidation": "I. Qualità del consolidamento",
    "contradictions": "J. Presenza di contraddizioni",
}

CRITICAL, HIGH, MEDIUM, LOW = "CRITICAL", "HIGH", "MEDIUM", "LOW"
SEVERITIES = (CRITICAL, HIGH, MEDIUM, LOW)
#: What still waits for a person, and what a person has decided.
STATUS_GROUPS = {"open": ("to_review", IN_REVIEW, REOPENED), "decided": (CONFIRMED, REJECTED, CORRECTED)}
#: category -> (severity, name)
ANOMALIES: Dict[str, Tuple[str, str]] = {
    "from_exercise": (CRITICAL, "letta in un esercizio, che può essere falso di proposito"),
    "broken_relation": (CRITICAL, "un estremo della relazione non è nel grafo"),
    "wrong_relation": (HIGH, "la frase della fonte sembra dire altro"),
    "generated_evidence": (HIGH, "sostenuta solo da una descrizione scritta da AEON"),
    "not_in_source": (HIGH, "la frase non è nel documento indicato"),
    "false_confirmation": (HIGH, "conferme contate come indipendenti ma prese dallo stesso testo"),
    "conflict": (HIGH, "in conflitto con un'altra affermazione"),
    "waiting": (MEDIUM, "nuova e dubbia: non entra nel grafo finché una persona non decide"),
    "incomplete_relation": (MEDIUM, "soggetto, relazione o oggetto incompleto"),
    "missing_evidence": (MEDIUM, "nessuna frase registrata a sostegno"),
    "repeated_relation": (MEDIUM, "la stessa relazione è registrata due volte"),
    "duplicate_document": (MEDIUM, "stesso libro caricato con due nomi"),
    "fragment_concept": (MEDIUM, "il nome del concetto è un pezzo di frase"),
    "to_review": (LOW, "la frase lascia un dubbio"),
    "unverifiable_evidence": (LOW, "il testo della fonte non è conservato: non verificabile, non falsa"),
    "candidate_not_validated": (LOW, "il candidato che l'ha fatta entrare non risulta validato"),
    "duplicate_concept": (LOW, "forse è lo stesso concetto, scritto in un altro modo"),
    "generic_link": (LOW, "collegati solo da una parola in comune"),
    "outdated_information": (LOW, "vera quando la frase è stata scritta"),
    "validated_without_relation": (LOW, "candidato validato che non è mai diventato una relazione"),
    "concept_without_evidence": (LOW, "nessuna frase dice qualcosa di questo concetto"),
}

EVALUATION_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "evaluation.json")


def _get(obj: Any, name: str, default: Any = None) -> Any:
    return obj.get(name, default) if isinstance(obj, Mapping) else getattr(obj, name, default)


def _anomaly_id(category: str, item: str) -> str:
    return "an_" + hashlib.sha256(f"{category}\x1f{item}".encode()).hexdigest()[:12]


class CognitiveQualityEngine:
    """Every argument is a function that returns the current object: AEON
    replaces its graph and its stores when a state is restored."""

    def __init__(self, graph: Callable[[], Any], store: Callable[[], Any] = lambda: None,
                 documents: Callable[[], Any] = lambda: None, *, read_sources: Callable[[], Any] = lambda: (),
                 ontology: Callable[[], Any] = lambda: None,
                 memory: Callable[[], Any] = lambda: None, thoughts: Callable[[], Any] = lambda: None,
                 acquisition: Callable[[], Any] = lambda: None, ledger: Optional[QualityLedger] = None,
                 reading: Callable[[str], Mapping[str, Any]] = lambda ident: {},
                 plain: Callable[[str, str, str, str], bool] = lambda subject, predicate, obj, sentence: False) -> None:
        """``reading(candidate)``: how ALIE read its sentence, when it did ("reason", "proposal"). ``plain``: does ALIE read this very relation there?"""
        self._graph, self._store, self._documents, self._read_sources = graph, store, documents, read_sources
        self._ontology, self._memory, self._thoughts, self._acquisition = ontology, memory, thoughts, acquisition
        self.ledger, self._reading, self._plain = ledger or QualityLedger(), reading, plain
        self._lock = threading.RLock()
        self._index: Tuple[Any, Optional[SourceIndex]] = (None, None)
        self._joined: Dict[str, Tuple[Any, str]] = {}
        self._stated: Tuple[Any, Dict[str, List[Tuple[str, str]]]] = (None, {})
        self._during_census: Optional[Tuple[SourceIndex, Dict[str, List[Tuple[str, str]]]]] = None
        self._reports: Dict[Any, RelationReport] = {}
        self._confirmations: Dict[Any, Tuple[Tuple[str, str], ...]] = {}
        self._census: Tuple[Any, Dict[str, Any]] = (None, {})
        self._census_at = 0.0

    # ── sources, types and the checks on one relation ────────────────────────

    def sources(self) -> SourceIndex:
        """The index of the retained documents, rebuilt only when they change."""
        with self._lock:
            by_text: Dict[int, str] = {}
            texts = {}
            for name, text in retained_documents(self._documents()).items():
                if by_text.setdefault(id(text), name) == name:  # one name per upload
                    texts[name] = text
            for record in self._read_sources() or ():  # texts read without an upload
                origin, units = str(record.origin or "").strip().lower(), record.units
                if origin and origin not in by_text.values() and units:
                    key = (id(record), len(units))
                    if self._joined.get(origin, (None, ""))[0] != key:
                        self._joined[origin] = (key, "\n".join(u.text for u in units))
                    texts[origin] = self._joined[origin][1]
            key = tuple(sorted((k, len(v), id(v)) for k, v in texts.items()))
            if self._index[0] != key or self._index[1] is None:
                self._index = (key, SourceIndex(texts))
            return self._index[1]

    def _edges(self) -> List[Any]:
        return list(_get(self._graph(), "edges") or [])

    def _nodes(self) -> Dict[str, Any]:
        return dict(_get(self._graph(), "nodes") or {})

    def _view(self) -> Tuple[SourceIndex, Dict[str, List[Tuple[str, str]]]]:
        """The documents and the classes to judge with; fixed while a census runs."""
        if self._during_census is not None:
            return self._during_census
        index = self.sources()
        return index, self._classes(index)

    def _classes(self, index: SourceIndex) -> Dict[str, List[Tuple[str, str]]]:
        """label -> [(class, sentence)] of the checked "X is a Y" of the graph."""
        edges = self._edges()
        key = (id(self._graph()), len(edges), sum(bool(_get(e, "obsolete")) for e in edges), id(index))
        if self._stated[0] != key:
            nodes, stated = self._nodes(), {}
            checker = RelationValidationEngine(is_exercise=index.is_exercise, is_name=index.is_name, is_read=_is_read, is_plain=self._plain)
            for e in edges:
                if e.relation_type != "is_a" or _get(e, "obsolete") or edge_evidence_class(e)[0] != READ_FROM_SOURCE:
                    continue
                subject, obj = _label(nodes, e.source_id), _label(nodes, e.target_id)
                if self._check(checker, "untyped", subject, "is_a", obj, e.evidence).verdict == VALID:
                    stated.setdefault(subject.casefold(), []).append((obj, str(e.evidence[0])))
            self._stated = (key, stated)
        return self._stated[1]

    def _check(self, checker: RelationValidationEngine, key: Any, subject: str, predicate: str, obj: str,
               evidence: Sequence[Any], generated: bool = False) -> RelationReport:
        memo = (key, subject, predicate, obj, tuple(map(str, evidence)), generated, id(self._index[1]))
        if memo not in self._reports:
            if len(self._reports) > 60000:
                self._reports.clear()
            self._reports[memo] = checker.validate(subject, predicate, obj, evidence, generated=generated)
        return self._reports[memo]

    def type_of(self, label: str) -> NodeClass:
        with self._lock:
            index, stated = self._view()
            return classify(label, stated.get(label.casefold(), ()), index.named, index.is_name)

    def assess(self, subject: str, predicate: str, obj: str, evidence: Sequence[Any],
               generated: bool = False) -> RelationReport:
        """The ten checks on one relation, without looking at conflicts."""
        with self._lock:
            index, _ = self._view()
            types = {x: self.type_of(x) for x in (subject, obj)}
            checker = RelationValidationEngine(type_of=types.get, is_exercise=index.is_exercise,
                                               is_name=index.is_name, is_read=_is_read, is_plain=self._plain)
            key = tuple((t.type, t.certainty) for t in types.values())
            return self._check(checker, key, subject, predicate, obj, evidence, generated)

    def assess_candidate(self, candidate: Any) -> RelationReport:
        """The verdict used before a candidate becomes knowledge."""
        with self._lock:
            decided = self.ledger.decision(str(_get(candidate, "id", "")))
            evidence = _get(candidate, "evidence") or []
            report = self.assess(_get(candidate, "subject", ""), _get(candidate, "predicate", ""),
                                 _get(candidate, "object", ""), evidence,
                                 generated=classify_evidence(evidence)[0] == GENERATED)
            if decided and decided["decision"] == CONFIRMED:
                return RelationReport(report.subject, report.predicate, report.object, VALID)
            return report

    def confirmations(self, subject: str, predicate: str, obj: str, source: str, sentence: str) -> List[Tuple[str, str]]:
        """Other documents that say the same thing in their own words."""
        with self._lock:
            index, _ = self._view()
            key = (subject, predicate, obj, source, id(index))
            if key not in self._confirmations:
                found: List[Tuple[str, str]] = []
                here = index.group_of(source)
                for origin, other in index.sentences_with(subject, obj, besides=here):
                    if any(origin == o for o, _ in found) or index.is_exercise(other):
                        continue
                    if (classify_observation(source, sentence, f"file:{origin}", other, index.groups) == INDEPENDENT
                            and _says(other, subject, predicate, obj)
                            and self.assess(subject, predicate, obj, [other]).verdict == VALID):
                        found.append((origin, other))
                if len(self._confirmations) > 20000:
                    self._confirmations.clear()
                self._confirmations[key] = tuple(found)
            return list(self._confirmations[key])

    # ── the census ───────────────────────────────────────────────────────────

    def revision(self) -> Tuple[Any, Any]:
        """(what was decided, what is known): each part changes with its content."""
        nodes, edges = self._nodes(), self._edges()
        store = self._store()
        candidates = store.all() if store is not None else []
        states = Counter(c.state for c in candidates)
        return (
            (tuple(sorted((k, v["at"]) for k, v in self.ledger.decisions().items())),
             tuple(sorted((k, v["state"]) for k, v in self.ledger.conflicts().items()))),
            (id(self._graph()), len(nodes), len(edges), sum(bool(_get(e, "obsolete")) for e in edges),
             sum(len(e.evidence or ()) for e in edges), tuple(sorted(states.items())),
             sum(c.source_hits for c in candidates), id(self.sources())))

    def census(self, max_age: float = 0.0) -> Dict[str, Any]:
        """Everything about every relation and concept, computed once per change.

        ``max_age``: while books are being read the graph changes every few
        seconds; a panel can take a census a little older instead of a new one.
        """
        with self._lock:
            revision = self.revision()
            before = self._census[0]
            recent = before is not None and before[0] == revision[0] and time.time() - self._census_at < max_age
            if before != revision and not recent:
                self._during_census = self._view()
                try:
                    self._census = (revision, self._take_census(self._during_census[0]))
                    self._census_at = time.time()
                finally:
                    self._during_census = None
            return self._census[1]

    def _take_census(self, index: SourceIndex) -> Dict[str, Any]:
        nodes, decisions = self._nodes(), self.ledger.decisions()
        store = self._store()
        candidates = {c.id: c for c in (store.all() if store is not None else [])}
        relations = [self._relation(e, nodes, index, candidates) for e in self._edges()]
        detected = ConflictDetectionEngine(self._ontology()).detect([
            Statement(r["id"], r["subject"], r["predicate"], r["object"], r["source"], r["evidence"], r["document"])
            for r in relations if not r["obsolete"] and r["read_from_source"] and r["verdict"] in (VALID, REVIEW)])
        kept = self.ledger.conflicts()
        conflicts = [{**c.to_dict(), "state": kept.get(c.id, {}).get("state", "DETECTED"),
                      "history": kept.get(c.id, {}).get("history", [])} for c in detected]
        current = {c["id"] for c in conflicts}
        conflicts += [c for cid, c in kept.items() if cid not in current]
        weighing: Dict[str, List[Dict[str, Any]]] = {}
        for c in conflicts:
            if c["id"] in current and c["state"] in OPEN and c["kind"] != OUTDATED:
                for item in c["items"]:
                    weighing.setdefault(item, []).append(c)
        for r in relations:
            self._finish_relation(r, weighing.get(r["id"], []), decisions.get(r["id"]))
        concepts = self._concepts(nodes, relations, weighing, decisions, index)
        anomalies = self._anomalies(relations, concepts, conflicts, current, candidates, index, decisions)
        counts = self._counts(relations, concepts, conflicts, current)
        return {"relations": {r["id"]: r for r in relations}, "concepts": {c["id"]: c for c in concepts},
                "conflicts": conflicts, "detected": [c.to_dict() for c in detected],
                "anomalies": anomalies, "counts": counts,
                "metrics": [m.to_dict() for m in knowledge_metrics(counts)],
                "observations": self._observations(candidates.values(), relations, index)}

    def _relation(self, e: Any, nodes: Mapping[str, Any], index: SourceIndex,
                  candidates: Mapping[str, Any]) -> Dict[str, Any]:
        subject, obj = _label(nodes, e.source_id), _label(nodes, e.target_id)
        evidence = [x for x in (e.evidence or []) if str(x or "").strip()]
        kind = edge_evidence_class(e)[0]
        sentence = str(evidence[0]) if evidence else ""
        record = sentence.startswith("[record:")
        report = self.assess(subject, e.relation_type, obj, evidence, generated=kind == GENERATED)
        found = EXACT if record else index.verify(sentence, e.source) if kind == READ_FROM_SOURCE else UNVERIFIABLE
        others = (self.confirmations(subject, e.relation_type, obj, str(e.source), sentence)
                  if report.verdict == VALID and kind == READ_FROM_SOURCE and not record else [])
        rule = next((str(r)[len("validated:"):] for r in (e.rules or []) if str(r).startswith("validated:")), "")
        obsolete = ""
        if _get(e, "obsolete"):
            lineage = (_get(e, "metadata") or {}).get("lineage") or [{}]
            obsolete = str(lineage[-1].get("reason") or "superata")
        return {
            "id": str(e.id), "kind": "relation", "subject": subject, "predicate": e.relation_type, "object": obj,
            "subject_id": e.source_id, "object_id": e.target_id,
            "canonical": canonical_relation(subject, e.relation_type, obj, self.type_of(subject)),
            "source": str(e.source or ""), "document": index.group_of(e.source), "evidence": sentence,
            "evidence_id": evidence_id(e.source, sentence) if sentence else "", "evidence_class": kind,
            "read_from_source": kind == READ_FROM_SOURCE, "record": record, "in_document": found,
            "candidate": rule, "in_store": rule in candidates, "created_at": float(_get(e, "created_at") or 0.0),
            "obsolete": obsolete, "confirmed_by": [{"document": o, "sentence": s} for o, s in others],
            "report": report, "verdict": report.verdict,
        }

    def _finish_relation(self, r: Dict[str, Any], conflicts: Sequence[Mapping[str, Any]],
                         decision: Optional[Mapping[str, Any]]) -> None:
        report: RelationReport = r.pop("report")
        wrong = next((f.reason for f in report.findings if f.verdict == WRONG), "")
        decided = (decision or {}).get("decision", "")
        checks = report.checks()
        if not r["record"] and r["read_from_source"]:
            checks["source"] = {EXACT: "passed", NORMALIZED: "passed", NOT_FOUND: "failed"}.get(
                r["in_document"], "not_checked")
        checks["contradictions"] = "failed" if conflicts else "passed"
        facts = lc.Facts(
            created_at=r["created_at"], evidence=r["evidence_id"], source=r["source"],
            sentence=r["read_from_source"], in_context=checks["context"] == "passed",
            verified=r["in_document"] in (EXACT, NORMALIZED), meaning_ok=report.verdict == VALID,
            independent_sources=1 + len(r["confirmed_by"]) if r["read_from_source"] else 0,
            confirmed=decided == CONFIRMED, conflicts=tuple(c["reason"] for c in conflicts),
            contradicted_by_source=wrong if r["read_from_source"] else "",
            retired=r["obsolete"] or ({REJECTED: "respinta da una persona",
                                       CORRECTED: "sostituita da una versione corretta"}.get(decided, "")))
        path = lc.path(facts, time.time())
        r.update({
            "state": path[-1].state, "path": [t.to_dict() for t in path], "checks": checks,
            "findings": [{"check": f.check, "code": f.code, "verdict": f.verdict, "reason": f.reason}
                         for f in report.findings],
            "proposal": dict(report.proposal) if report.proposal else None, "rules_version": RULES_VERSION,
            "conflicts": [c["id"] for c in conflicts], "review": dict(decision) if decision else None,
        })
        r["aspects"] = self._aspects(r)

    @staticmethod
    def _aspects(r: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
        """The ten questions, each with its own answer and the reason."""
        checks, ref = r["checks"], classify_source(r["source"])

        def of(*names: str) -> str:
            found = {checks[n] for n in names}
            return "failed" if "failed" in found else "not_checked" if found == {"not_checked"} else "passed"

        weight = source_reliability(r["source"]) if ref.documentary else None
        independent = 1 + len(r["confirmed_by"]) if r["read_from_source"] else 0
        return {
            "extraction": {"outcome": of("subject", "object", "predicate", "direction"),
                           "why": "soggetto, relazione, oggetto e verso letti nella frase"},
            "evidence": {"outcome": "passed" if r["in_document"] in (EXACT, NORMALIZED) else
                         "failed" if r["in_document"] == NOT_FOUND or not r["read_from_source"] else "not_checked",
                         "why": {EXACT: "frase identica nel documento", NORMALIZED: "frase nel documento, a meno di a capo e maiuscole",
                                 NOT_FOUND: "frase non trovata nel documento"}.get(
                                     r["in_document"], "testo della fonte non conservato" if r["read_from_source"]
                                     else "nessuna frase di una fonte")},
            "semantics": {"outcome": of("types", "coherence"), "why": "tipi dei due termini e legame nella frase"},
            "context": {"outcome": of("context"), "why": "la frase afferma, non chiede né suppone"},
            "source": {"outcome": "passed" if ref.documentary else "failed", "value": weight,
                       "why": "peso assegnato al tipo di fonte, non misurato sul singolo documento"},
            "independence": {"outcome": "passed" if independent >= 2 else "not_checked" if not independent else "failed",
                             "value": independent, "why": "documenti diversi che la dicono con parole proprie"},
            "coherence": {"outcome": of("types", "contradictions"), "why": "tipi e altre affermazioni del grafo"},
            "relation": {"outcome": "passed" if r["verdict"] == VALID else "failed", "why": "nessun controllo fallito"},
            "consolidation": {"outcome": "passed" if r["state"] == lc.CONSOLIDATED else "failed", "value": r["state"],
                              "why": lc.MEANING[r["state"]]},
            "contradictions": {"outcome": checks["contradictions"], "why": "conflitti aperti con altre affermazioni"},
        }

    def _concepts(self, nodes: Mapping[str, Any], relations: Sequence[Mapping[str, Any]],
                  weighing: Mapping[str, Sequence[Mapping[str, Any]]], decisions: Mapping[str, Mapping[str, Any]],
                  index: SourceIndex) -> List[Dict[str, Any]]:
        named: Dict[str, List[Mapping[str, Any]]] = {}
        about: Dict[str, List[Mapping[str, Any]]] = {}
        for r in relations:
            if r["read_from_source"] and not r["obsolete"]:
                for end in (r["subject_id"], r["object_id"]):
                    named.setdefault(end, []).append(r)
                if r["verdict"] == VALID and r["in_document"] in (EXACT, NORMALIZED):
                    about.setdefault(r["subject_id"], []).append(r)
        checker = RelationValidationEngine()
        out = []
        for nid, node in nodes.items():
            label, own = str(_get(node, "label", "")), about.get(nid, [])
            kind = self.type_of(label)
            problems = checker.label(label)
            # A sentence cut at the end of a line is the last choice as a definition.
            defined = min((r for r in own if r["predicate"] in ("is_a", "same_as")),
                          key=lambda r: r["evidence"].rstrip().endswith("-"), default=None)
            conflicts = {c["reason"] for r in named.get(nid, []) if r["subject_id"] == nid
                         for c in weighing.get(r["id"], ())}
            decided = (decisions.get(nid) or {}).get("decision", "")
            documents = {r["document"] for r in own} | {c["document"] for r in own for c in r["confirmed_by"]}
            first = defined or (own[0] if own else named.get(nid, [{}])[0])
            facts = lc.Facts(
                created_at=float(_get(node, "created_at") or 0.0), evidence=first.get("evidence_id", ""),
                source=first.get("source", "") or str(_get(node, "source", "") or ""), sentence=nid in named,
                in_context=kind.type != "OTHER" or bool(own), verified=bool(own), meaning_ok=defined is not None,
                independent_sources=len(documents), acquirable=not problems, confirmed=decided == CONFIRMED,
                conflicts=tuple(sorted(conflicts)), retired="respinto da una persona" if decided == REJECTED else "")
            path = lc.path(facts, time.time())
            out.append({
                "id": str(nid), "kind": "concept", "label": label, "type": kind.type,
                "type_label": NODE_TYPES[kind.type][1], "certainty": kind.certainty, "subcategory": kind.subcategory,
                "state": path[-1].state, "path": [t.to_dict() for t in path],
                "own_evidence": bool(own), "relation_evidence": nid in named,
                "documents": sorted(documents), "definition": defined["evidence"] if defined else "",
                "definition_source": defined["source"] if defined else "",
                "admission": _admission(node), "problems": [f.reason for f in problems],
                "review": dict(decisions[nid]) if nid in decisions else None,
            })
        return out

    def _anomalies(self, relations: Sequence[Mapping[str, Any]], concepts: Sequence[Mapping[str, Any]],
                   conflicts: Sequence[Mapping[str, Any]], current: Any, candidates: Mapping[str, Any],
                   index: SourceIndex, decisions: Mapping[str, Mapping[str, Any]]) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []

        def add(category: str, item: str, text: str, reason: str, evidence: str = "", source: str = "",
                proposal: Any = None, module: str = "relation checks", severity: str = "") -> None:
            identity = _anomaly_id(category, item)
            decided = decisions.get(identity) or decisions.get(item) or {}
            out.append({"id": identity, "category": category, "name": ANOMALIES[category][1],
                        "severity": severity or ANOMALIES[category][0], "item": item, "text": text, "reason": reason,
                        "evidence": evidence, "source": source, "module": module, "proposal": proposal and {
                            **proposal, "text": statement_text(proposal["subject"], proposal["predicate"], proposal["object"])},
                        "status": decided.get("decision", "to_review"), "review": decided or None,
                        "rules_version": ENGINE_VERSION})

        linked = {r["candidate"] for r in relations if r["candidate"]}
        known, seen = {c["id"] for c in concepts}, set()
        for r in relations:
            if r["obsolete"]:
                continue
            text = statement_text(r["subject"], r["predicate"], r["object"])
            worst = {f["verdict"] for f in r["findings"]}
            reasons = "; ".join(dict.fromkeys(f["reason"] for f in r["findings"]))
            args = {"evidence": r["evidence"], "source": r["source"]}
            if r["evidence_class"] == GENERATED:
                add("generated_evidence", r["id"], text, ANOMALIES["generated_evidence"][1], module="evidence check", **args)
            elif not r["read_from_source"]:
                add("missing_evidence", r["id"], text, ANOMALIES["missing_evidence"][1], module="evidence check", **args)
            elif any(f["code"] == "exercise" for f in r["findings"]):
                add("from_exercise", r["id"], text, reasons, **args)
            elif WRONG in worst:
                add("wrong_relation", r["id"], text, reasons, proposal=r["proposal"], **args)
            elif INCOMPLETE in worst:
                add("incomplete_relation", r["id"], text, reasons, proposal=r["proposal"], **args)
            elif REVIEW in worst:
                add("to_review", r["id"], text, reasons, **args)
            if r["read_from_source"] and r["in_document"] == NOT_FOUND:
                add("not_in_source", r["id"], text, ANOMALIES["not_in_source"][1], module="evidence check", **args)
            elif r["read_from_source"] and r["in_document"] == UNVERIFIABLE:
                add("unverifiable_evidence", r["id"], text, ANOMALIES["unverifiable_evidence"][1],
                    module="evidence check", **args)
            if r["canonical"]["predicate"] in GENERIC_PREDICATES and share_only_a_word(r["subject"], r["object"]):
                add("generic_link", r["id"], text, ANOMALIES["generic_link"][1], module="taxonomy", **args)
            if not {str(r["subject_id"]), str(r["object_id"])} <= known:
                add("broken_relation", r["id"], text, ANOMALIES["broken_relation"][1], module="graph integrity", **args)
            triple = (r["subject_id"], r["predicate"], r["object_id"])
            if triple in seen:
                add("repeated_relation", r["id"], text, ANOMALIES["repeated_relation"][1], module="graph integrity", **args)
            seen.add(triple)
            candidate = candidates.get(r["candidate"])
            if candidates and (candidate is None or candidate.state != "validated"):
                add("candidate_not_validated", r["id"], text,
                    "entrata senza una regola di validazione" if not r["candidate"] else
                    f"il candidato {r['candidate']} non è più conservato" if candidate is None else
                    f"il candidato {r['candidate']} ora è «{candidate.state}»", module="candidate store", **args)
            if int(_get(candidate, "independent_sources", 1) or 1) > 1 and not r["confirmed_by"]:
                add("false_confirmation", r["id"], text, f"{candidate.independent_sources} fonti dichiarate, "
                    "nessun secondo documento indipendente trovato", module="corroboration check", **args)
        for c in conflicts:
            if c["id"] in current and c["state"] in OPEN:
                add("outdated_information" if c["kind"] == OUTDATED else "conflict", c["id"], " / ".join(c["claims"]),
                    c["reason"], source=", ".join(sorted(set(c["sources"]))), module="conflict detection",
                    severity=LOW if c["kind"] == OUTDATED else HIGH)
        for c in concepts:
            if c["problems"]:
                add("fragment_concept", c["id"], c["label"], "; ".join(c["problems"]), module="concept check",
                    source=c["admission"]["label"])
            elif c["state"] == lc.OBSERVED:
                add("concept_without_evidence", c["id"], c["label"], ANOMALIES["concept_without_evidence"][1],
                    module="concept check", source=c["admission"]["label"])
        names: Dict[Tuple[str, ...], List[Mapping[str, Any]]] = {}
        for c in concepts:
            names.setdefault(_name_key(c["label"]), []).append(c)
        for key, same in names.items():
            first, *others = sorted(same, key=lambda c: (len(c["label"]), c["label"], c["id"]))
            for c in others if key else ():
                add("duplicate_concept", c["id"], c["label"], f"stesso nome di «{first['label']}»: li unisce solo una persona",
                    module="concept check", source=c["admission"]["label"])
        for cid, candidate in candidates.items():
            if candidate.state == "validated" and cid not in linked:
                add("validated_without_relation", cid, statement_text(candidate.subject, candidate.predicate, candidate.object),
                    ANOMALIES["validated_without_relation"][1], evidence=str((candidate.evidence or [""])[0]),
                    source=candidate.source, module="candidate store")
            elif candidate.state == "pending":
                report, read = self.assess_candidate(candidate), self._reading(cid)
                why = [*(f.reason for f in report.findings), *([read["reason"]] if read.get("reason") else [])]
                add("waiting", cid, statement_text(candidate.subject, candidate.predicate, candidate.object),
                    "; ".join(dict.fromkeys(why)) or "aspetta la convalida",
                    evidence=str((candidate.evidence or [""])[0]), source=candidate.source, proposal=report.proposal or read.get("proposal"),
                    module="candidate store")
        for origin, first in index.groups.items():
            if origin != first:
                add("duplicate_document", origin, origin, f"stesso testo di «{first}»: conta come una sola fonte",
                    module="source index")
        order = {s: i for i, s in enumerate(SEVERITIES)}
        return sorted(out, key=lambda a: (order[a["severity"]], a["category"], a["text"].casefold(), a["id"]))

    @staticmethod
    def _counts(relations: Sequence[Mapping[str, Any]], concepts: Sequence[Mapping[str, Any]],
                conflicts: Sequence[Mapping[str, Any]], current: Any) -> Dict[str, Any]:
        active = [r for r in relations if not r["obsolete"]]
        read = [r for r in active if r["read_from_source"]]
        return {
            "relations": {
                "total": len(relations), "active": len(active), "checked": len(read),
                "valid": sum(r["verdict"] == VALID for r in read),
                "by_verdict": {v: sum(r["verdict"] == v for r in read) for v in (VALID, REVIEW, INCOMPLETE, WRONG)},
                "by_state": {s: sum(r["state"] == s for r in relations) for s in lc.STATES},
                "found_in_source": sum(r["in_document"] in (EXACT, NORMALIZED) for r in read),
                "evidence": dict(Counter(r["in_document"] if r["read_from_source"] else
                                         "generated" if r["evidence_class"] == GENERATED else "missing" for r in active)),
                "corroborated": sum(bool(r["confirmed_by"]) for r in read if r["verdict"] == VALID),
                "in_conflict": sum(bool(r["conflicts"]) for r in relations),
                "checks": {c: dict(Counter(r["checks"][c] for r in read)) for c in CHECKS},
                "by_source": dict(Counter(classify_source(r["source"]).kind for r in active)),
                "by_predicate": dict(Counter(r["canonical"]["predicate"] for r in active).most_common()),
            },
            "nodes": {
                "total": len(concepts), "by_state": {s: sum(c["state"] == s for c in concepts) for s in lc.STATES},
                "own_evidence": sum(c["own_evidence"] for c in concepts),
                "relation_evidence_only": sum(c["relation_evidence"] and not c["own_evidence"] for c in concepts),
                "no_evidence": sum(not c["relation_evidence"] for c in concepts),
                "by_type": dict(Counter(c["type"] for c in concepts).most_common()),
                "by_certainty": dict(Counter(c["certainty"] for c in concepts)),
                "by_admission": dict(Counter(c["admission"]["kind"] for c in concepts)),
            },
            "conflicts": {"open": sum(c["id"] in current and c["state"] in OPEN for c in conflicts),
                          "by_state": dict(Counter(c["state"] for c in conflicts)),
                          "by_kind": dict(Counter(c["kind"] for c in conflicts if c["id"] in current))},
        }

    @staticmethod
    def _observations(candidates: Any, relations: Sequence[Mapping[str, Any]], index: SourceIndex) -> Dict[str, Any]:
        """What the repeated encounters are worth. Repeating raises nothing."""
        kinds: Counter = Counter({k: 0 for k in OBSERVATIONS})
        unrecorded = repeated = 0
        for c in candidates:
            provenance = list(c.provenance or [])
            text = str((c.evidence or [""])[0])
            for p in provenance[1:]:
                kinds[classify_observation(c.source, text, _get(p, "source", ""), str(_get(p, "excerpt", "") or ""),
                                           index.groups, conflicting=c.state == "conflicting")] += 1
            extra = max(0, int(c.source_hits or 1) - 1)
            repeated += extra > 0
            unrecorded += max(0, extra - max(0, len(provenance) - 1))
        kinds[INDEPENDENT] += sum(len(r["confirmed_by"]) for r in relations)
        copies = [o for o, first in index.groups.items() if o != first]
        return {"by_class": dict(kinds), "candidates_met_again": repeated, "without_a_recorded_source": unrecorded,
                "copied_documents": copies,
                "rule": "solo un altro documento che lo dice con parole proprie conta come conferma"}

    # ── what the panel and the API read ──────────────────────────────────────

    def overview(self, items: int = 25, max_age: float = 0.0) -> Dict[str, Any]:
        census = self.census(max_age)
        counts, anomalies = census["counts"], census["anomalies"]
        to_review = [a for a in anomalies if a["status"] in STATUS_GROUPS["open"]]
        index = self.sources()
        return {
            "versions": {"engine": ENGINE_VERSION, "relations": RULES_VERSION, "states": lc.LIFECYCLE_VERSION},
            "ledger_error": self.ledger.error or None, "taken_at": self._census_at,
            "general": {"concepts": counts["nodes"]["total"], "relations": counts["relations"]["total"],
                        "active_relations": counts["relations"]["active"], "documents": len(set(index.groups.values())),
                        "copied_documents": len(index.groups) - len(set(index.groups.values())),
                        "note": "concetti e relazioni sono insiemi diversi e non si sommano"},
            "concepts": counts["nodes"], "relations": counts["relations"], "conflicts": counts["conflicts"],
            "observations": census["observations"], "metrics": census["metrics"],
            "abilities": self.abilities(), "components": self.components(),
            "review": {"open": len(to_review),
                       "by_severity": {s: sum(a["severity"] == s for a in to_review) for s in SEVERITIES},
                       "by_category": [{"category": c, "name": ANOMALIES[c][1], "severity": ANOMALIES[c][0], "count": n}
                                       for c, n in sorted(Counter(a["category"] for a in to_review).items(),
                                                          key=lambda x: (SEVERITIES.index(ANOMALIES[x[0]][0]), -x[1]))],
                       "first": to_review[:items]},
            "trend": self.ledger.snapshots(), "states": lc.MEANING, "aspects": ASPECTS,
            "types": {t: label for t, (_, label) in NODE_TYPES.items()},
        }

    def anomalies(self, severity: str = "", category: str = "", status: str = "", limit: int = 50,
                  offset: int = 0) -> Dict[str, Any]:
        found = [a for a in self.census()["anomalies"]
                 if (not severity or a["severity"] == severity) and (not category or a["category"] == category)
                 and (not status or a["status"] in STATUS_GROUPS.get(status, (status,)))]
        return {"total": len(found), "items": found[offset:offset + limit]}

    def item(self, item_id: str) -> Optional[Dict[str, Any]]:
        census = self.census()
        found = census["relations"].get(item_id) or census["concepts"].get(item_id)
        if found is None:
            return None
        manager = EvidenceManager(self.sources().texts)
        if found["kind"] == "relation":
            store = self._store()
            edge = next((e for e in self._edges() if str(e.id) == item_id), None)
            evidence = manager.of_relation(edge, store.get(found["candidate"]) if store is not None else None)
        else:
            definition = (found["definition"], found["definition_source"]) if found["definition"] else None
            evidence = manager.of_node(self._nodes().get(item_id), definition)
        return {**found, "evidence_records": [e.to_dict() for e in evidence], "history": self.ledger.history(item_id)}

    def concept(self, label: str) -> Optional[Dict[str, Any]]:
        """What is known about a concept, or what is missing. Never invented."""
        nodes = self._nodes()
        node = next((n for n in nodes.values() if str(n.label).casefold() == label.strip().casefold()), None)
        if node is None:
            return None
        census = self.census()
        card = census["concepts"][str(node.id)]
        mine = [r for r in census["relations"].values()
                if not r["obsolete"] and node.id in (r["subject_id"], r["object_id"])]
        good = [r for r in mine if r["verdict"] == VALID and r["read_from_source"]]
        uses = [r for r in good if r["subject_id"] == node.id and r["canonical"]["predicate"] in (
            "USED_FOR", "ENABLES", "IMPROVES", "PROTECTS", "CONTROLS", "PRODUCES")]
        missing = [name for name, there in (("definizione", card["definition"]), ("categoria", card["type"] != "OTHER"),
                                            ("funzione", uses), ("relazioni controllate", good)) if not there]
        return {
            "label": card["label"], "id": card["id"], "state": card["state"], "state_meaning": lc.MEANING[card["state"]],
            "definition": {"text": card["definition"], "source": card["definition_source"],
                           "wording": "parole della fonte"} if card["definition"] else None,
            "category": {"type": card["type_label"], "certainty": card["certainty"], "as_worded": card["subcategory"],
                         "domain": domain_label(DomainAlignment().classify(
                             " ".join([card["label"], *(r["evidence"] for r in mine)]))[0]),
                         "domain_certainty": "provisional"},
            "function": [{"text": r["evidence"], "source": r["source"]} for r in uses[:3]],
            "context": card["documents"] or sorted({r["document"] for r in mine}),
            "relations": [_short(r) for r in good[:12]],
            "to_review": [_short(r) for r in mine if r["verdict"] != VALID][:12],
            "ambiguity": sorted({c["reason"] for c in census["conflicts"]
                                 if c["state"] in OPEN and set(c["items"]) & {r["id"] for r in mine}}),
            "missing": missing, "problems": card["problems"],
        }

    def abilities(self) -> List[Dict[str, Any]]:
        """The last evaluation; the coherence of the graph is measured now."""
        try:
            with open(EVALUATION_FILE, encoding="utf-8") as fh:
                evaluation = json.load(fh)
        except (OSError, ValueError):
            evaluation = {}
        read = [r for r in self._census[1].get("relations", {}).values() if r["read_from_source"] and not r["obsolete"]]
        if read:
            linked = sum(all(r["checks"][c] != "failed" for c in ("types", "coherence", "contradictions")) for r in read)
            evaluation = {**evaluation, "abilities": {**evaluation.get("abilities", {}), "graph_coherence": {
                "right": linked, "total": len(read), "kind": "automatic", "date": "ora",
                "how": "relazioni i cui due termini sono legati dalla frase, di tipo compatibile e senza conflitti aperti",
                "limits": "il controllo riconosce solo gli errori che le regole descrivono"}}}
        return CognitiveMetricsEngine(evaluation).abilities()

    def components(self) -> List[Dict[str, Any]]:
        """What each part of AEON holds, and what of it may count as knowledge."""
        census, store, memory, thoughts = self.census(), self._store(), self._memory(), self._thoughts()
        nodes, relations = census["counts"]["nodes"], census["counts"]["relations"]
        held = len(_get(_get(memory, "consolidated"), "items") or ()) + len(_get(_get(memory, "ephemeral"), "items") or ())
        ideas = [t for t in (_get(thoughts, "thoughts") or []) if not _get(t, "resolved", False)]
        made = sum(c["admission"]["label"] == "concept_learning_engine" for c in census["concepts"].values())
        unlinked = sum(a["category"] == "validated_without_relation" for a in census["anomalies"])
        return [
            {"name": "KnowledgeGraph", "holds": f"{nodes['total']} concetti, {relations['total']} relazioni",
             "counts_as_knowledge": f"{relations['valid']} relazioni che reggono ai controlli"},
            {"name": "CandidateStore", "holds": f"{len(store.all()) if store is not None else 0} candidati",
             "counts_as_knowledge": f"nessuno finché non diventa una relazione ({unlinked} validati non lo sono diventati)"},
            {"name": "EvolutionaryMemory", "holds": f"{held} passaggi letti", "counts_as_knowledge": "no: è memoria"},
            {"name": "InternalThoughtEngine", "holds": f"{len(ideas)} pensieri aperti", "counts_as_knowledge": "no: sono ipotesi"},
            {"name": "ConceptLearningEngine", "holds": f"{made} concetti ammessi", "counts_as_knowledge": "solo se una frase di una fonte ne parla"},
            {"name": "DescriptionGenerator", "holds": f"{relations['evidence'].get('generated', 0)} relazioni sostenute da testo generato",
             "counts_as_knowledge": "no: una descrizione generata non è una prova"},
        ]

    # ── decisions ────────────────────────────────────────────────────────────

    def record(self, at: Optional[float] = None) -> Dict[str, Any]:
        """Write to the ledger what changed since the last time."""
        census = self.census()
        states = {**{i: r["path"][-1] for i, r in census["relations"].items()},
                  **{i: c["path"][-1] for i, c in census["concepts"].items()}}
        shot = {"metrics": {m["id"]: [m["numerator"], m["denominator"]] for m in census["metrics"]},
                "concepts": census["counts"]["nodes"]["by_state"], "relations": census["counts"]["relations"]["by_state"]}
        return self.ledger.record(states, census["detected"], shot, at)

    def review(self, item_id: str, decision: str, by: str, note: str = "") -> Dict[str, Any]:
        """A person confirms, rejects or reopens a relation, a concept or an anomaly.

        A new relation that was waiting enters through the acquisition engine,
        or is set aside; the others only change state.
        """
        census = self.census()
        item = census["relations"].get(item_id) or census["concepts"].get(item_id)
        if item is None:
            item = next((a for a in census["anomalies"] if item_id in (a["id"], a["item"])), None)
        if item is None:
            raise KeyError(item_id)
        if item.get("category") != "waiting":
            return self.ledger.review(item_id, decision, by, note, _text_of(item))
        done = self.ledger.review(item["item"], decision, by, note, item["text"])
        return {**done, "state": self._settle(item["item"], decision, "respinta da una persona")}

    def _settle(self, candidate_id: str, decision: str, reason: str) -> str:
        acquisition, store = self._acquisition(), self._store()
        if decision == CONFIRMED and acquisition is not None:
            return acquisition.validate_candidate(candidate_id)
        if decision == REJECTED:
            store.update_state(candidate_id, "rejected", reason=reason)
        return store.get(candidate_id).state

    def correct(self, item_id: str, by: str, note: str = "") -> Dict[str, Any]:
        """Submit the correction proved by the sentence; the old version stays, marked as replaced."""
        census = self.census()
        waiting = next((a for a in census["anomalies"] if a["category"] == "waiting" and a["item"] == item_id), None)
        relation = census["relations"].get(item_id) or waiting
        if relation is None:
            raise KeyError(item_id)
        proposal, acquisition = relation["proposal"], self._acquisition()
        if not proposal:
            raise ValueError("no correction is proved by the sentence")
        report = self.assess(proposal["subject"], proposal["predicate"], proposal["object"], [relation["evidence"]])
        if report.verdict != VALID:
            raise ValueError("the corrected relation does not pass the checks: " + "; ".join(f.reason for f in report.findings))
        if acquisition is None:
            raise RuntimeError("the acquisition engine is not available")
        from core.knowledge_extraction import build_provenance

        candidate = acquisition.submit_candidate(
            subject=proposal["subject"], predicate=proposal["predicate"], object=proposal["object"],
            source=relation["source"], extraction_confidence=0.9, evidence=[relation["evidence"]],
            context=relation["evidence"],
            provenance=[build_provenance(source=relation["source"], excerpt=relation["evidence"])])
        state = acquisition.validate_candidate(candidate.id) if candidate is not None else "refused"
        if state != "validated":
            return {"corrected": False, "state": state, "proposal": proposal}
        self.ledger.review(item_id, CORRECTED, by, note or f"candidato {candidate.id}", _text_of(relation))
        if waiting:
            self._settle(item_id, REJECTED, f"sostituita dal candidato {candidate.id}")
        return {"corrected": True, "state": state, "candidate": candidate.id, "proposal": proposal}


def _is_read(subject: str, predicate: str, obj: str, evidence: Sequence[str]) -> bool:
    relation = {"relation_type": predicate, "direction": "out", "target": obj, "evidence": evidence[0],
                "evidences": list(evidence)}
    now = normalize_relation(relation, subject)
    return is_affirmed(now, subject) and now["relation_type"] == predicate


def _says(sentence: str, subject: str, predicate: str, obj: str) -> bool:
    """Does AEON read the same relation in this sentence, on its own?

    Holding both words is not saying it: "carica un sistema operativo e le
    applicazioni" does not confirm that applications depend on the system.
    """
    here, there = _name_key(subject), _name_key(obj)
    return any(p == predicate and _name_key(s) == here and _name_key(o)[:len(there)] == there
               for s, p, o in _statements(sentence))


def _label(nodes: Mapping[str, Any], node_id: str) -> str:
    return str(_get(nodes.get(node_id), "label", "") or "")


def _text_of(item: Mapping[str, Any]) -> str:
    return (item.get("text") or item.get("label")
            or statement_text(item["subject"], item["predicate"], item["object"]))


def _short(r: Mapping[str, Any]) -> Dict[str, Any]:
    return {"id": r["id"], "text": statement_text(r["subject"], r["predicate"], r["object"]), "relation": r["canonical"]["predicate"], "subject": r["canonical"]["subject"],
            "object": r["canonical"]["object"], "state": r["state"], "evidence": r["evidence"], "source": r["source"],
            "reasons": [f["reason"] for f in r["findings"]]}


def _admission(node: Any) -> Dict[str, str]:
    ref = classify_source(_get(node, "source", ""))
    return {"role": ADMISSION, "kind": ref.kind, "label": ref.label}
