"""The answer gate inside AEON: it gathers what the gate needs, applies the outcome and keeps the reports.

It writes neither the graph nor the memory. The last reports are kept in memory only.
"""
from __future__ import annotations

import re
import threading
from collections import Counter, OrderedDict
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from core.error_handling import log_silent_error
from core.integrity.claims import CITED, QUOTE, Library, words
from core.integrity.dimensions import dimensions
from core.integrity.gate import (
    BLOCKED,
    CHECKS,
    FAIL,
    NOT_APPLICABLE,
    PASS,
    QUALIFIED,
    VERIFIED,
    VERSION,
    Material,
    Report,
    enabled,
    judge,
)

#: Reports kept for the panel and for "why did you say this?".
KEPT = 200


class IntegrityService:
    def __init__(self, graph: Callable[[], Any], candidates: Callable[[], Any], documents: Callable[[], Any], names: Callable[[], Sequence[str]] = tuple,
                 says: Callable[[Mapping[str, Any]], bool] = lambda r: True) -> None:
        """``says``: do the checks on the grammar and the meaning accept this relation? ``documents``: the index of the retained texts (``core.quality.sources``); ``names``: the uploaded files as they are called."""
        self._says = says
        self._names = lambda: {n: n for n in names()}
        self._graph, self._candidates, self._documents = graph, candidates, documents
        self._library: Tuple[Any, Library] = (None, Library({}))
        self._reports: "OrderedDict[str, Report]" = OrderedDict()
        self._records: Dict[str, Dict[str, Any]] = {}
        self._counts: Counter = Counter()
        self._lock = threading.Lock()
        self._census: Optional[Dict[str, Any]] = None

    # ── one answer ────────────────────────────────────────────────────────────
    def review(self, result: Dict[str, Any], question: str, record: Any = None) -> Optional[Report]:
        """Check the finished answer and correct it in place. A gate that breaks says so: it never passes an answer."""
        if not enabled():
            return None
        try:
            report = judge(self.material(result, question))
        except Exception as e:  # noqa: BLE001 — the answer must still arrive, marked as not checked
            log_silent_error("integrity", "answer_gate", exc=e)
            self._count("failed")
            composition = result.get("composition")
            if composition:
                composition["validation"] = {"valid": False, "checks": {}, "failure_reasons": ["il controllo finale della risposta non è riuscito"]}
            return None
        self._apply(report, result, record)
        self._keep(str(result.get("cre_response_id") or f"{report.at:.6f}"), report)
        return report

    def material(self, result: Mapping[str, Any], question: str) -> Material:
        answer, index = str(result.get("answer") or ""), self._documents()
        if self._library[0] is not index:
            self._library = (index, Library(getattr(index, "texts", {}) or {}, self._names()))
        concepts = [str(c) for c in result.get("resolved_concepts") or () if str(c)]
        topic = next((c for c in concepts if set(words(c)) & set(words(question))), "")
        relations = self.relations([c for c in concepts if set(words(c)) & set(words(answer))], _outside_quotes(answer))
        return Material(question, answer, str(result.get("response_mode") or ""), float(result.get("confidence") or 0.0), self._library[1], topic, concepts, relations,
                        self._conflicts(topic, answer), index.is_exercise, lambda r: bool(r.get("affirmed")) and self._says(r))

    def relations(self, concepts: Sequence[str], text: Optional[str] = None) -> List[Dict[str, Any]]:
        """The relations of these concepts as their own sentence states them; with ``text``, only those it names."""
        from core.relation_verbalizer import is_affirmed, normalize_relation, phrase_for

        graph = self._graph()
        low = None if text is None else " " + " ".join(re.findall(r"[^\W_]+", text.casefold())) + " "
        out, seen = [], set()
        for concept in dict.fromkeys(concepts):
            node = graph.find_node(concept) if graph is not None else None
            for edge in graph.get_edges(node.id) if node is not None else ():
                if edge.id in seen or getattr(edge, "obsolete", False):
                    continue
                a, b = graph.nodes.get(edge.source_id), graph.nodes.get(edge.target_id)
                if a is None or b is None or low is not None and not all(f" {' '.join(re.findall(r'[^\W_]+', n.label.casefold()))} " in low for n in (a, b)):
                    continue
                seen.add(edge.id)
                evidence = [str(e) for e in getattr(edge, "evidence", None) or () if str(e).strip()]
                told = normalize_relation({"relation_type": str(edge.relation_type), "direction": "out", "target": b.label, "evidence": evidence[0] if evidence else "",
                                           "evidences": evidence}, a.label)
                predicate, turned = str(told.get("relation_type") or edge.relation_type), told.get("direction") == "in"
                out.append({"id": edge.id, "subject": b.label if turned else a.label, "predicate": predicate, "phrase": phrase_for(predicate, "out"), "object": a.label if turned else b.label,
                            "evidence": evidence, "source": str(getattr(edge, "source", "") or ""), "affirmed": bool(evidence) and is_affirmed(told, a.label)})
        return out

    def _conflicts(self, topic: str, answer: str) -> List[Tuple[str, str]]:
        """Conflicts still open on what the answer says."""
        store = self._candidates()
        if not topic or store is None or not hasattr(store, "list_by_state"):
            return []
        from core.conflict_verdicts import effective_conflict
        from core.relation_verbalizer import phrase_for

        said = set(words(answer))
        return [("", f"{c.subject} {phrase_for(c.predicate, 'out')} {c.object}") for c in store.list_by_state("conflicting", limit=2000)
                if c.subject.casefold() == topic.casefold() and set(words(c.object)) & said and effective_conflict(c)]

    def _apply(self, report: Report, result: Dict[str, Any], record: Any) -> None:
        if "cognitive_synthesis" in result:
            result["cognitive_synthesis"] = None                       # drawn from passages nobody checked for this answer
        if report.outcome == NOT_APPLICABLE:
            if hasattr(result.get("structured"), "evidence"):
                result["structured"].evidence = []
            if result.get("reasoning_conclusion"):
                result["reasoning_conclusion"] = None              # a page of a book, not a conclusion about AEON
            composition = result.get("composition")
            if composition and composition.get("validation"):
                composition["validation"].update(checks={}, failure_reasons=[], valid=True)
                composition["sources"] = []
            return
        topic = next((c for c in result.get("resolved_concepts") or () if set(words(c)) & set(words(report.query))), "")
        stated: List[Dict[str, Any]] = []
        if topic:
            stated = [r for r in self.relations([topic]) if r["affirmed"] and r["subject"].casefold() == str(topic).casefold() and self._says(r)]
            report.dimensions["knowledge"] = dimensions(stated, sum(1 for c in report.claims if c.supported and c.relation_ok is None and set(words(topic)) & set(words(c.text))))
        result["answer"], result["confidence"] = report.answer, report.confidence
        if report.outcome == BLOCKED and result.get("response_mode") not in ("no_knowledge", "low_confidence"):
            result["response_mode"] = result["knowledge_status"] = "no_knowledge"
        why = [f"{c.check_id}: {c.reason}" for c in report.checks if c.result == FAIL]
        steps = [f"{s['type']}: {s['operation']} → {s['result']}" for s in report.trace]
        if "reasoning_conclusion" in result:
            deduced = [c.text for c in report.claims if c.kind == "DEDUCED_FACT" and c.supported]
            result["reasoning_conclusion"] = deduced[0] if deduced else None
        sources = [{"name": s["name"], "source_type": "document", "reliability": None, "excerpt": s["excerpt"], "id": s["source_id"]} for s in report.sources]
        structured = result.get("structured")
        if structured is not None and hasattr(structured, "evidence"):
            from models.state import EvidenceItem
            structured.answer, structured.confidence_score = report.answer, report.confidence
            structured.evidence = [EvidenceItem("document", s["excerpt"], report.confidence, "sostiene: " + ", ".join(s["claims"]), s["name"]) for s in report.sources]
        composition = result.get("composition")
        if composition:
            composition.update(summary=report.answer, raw_answer=report.answer, reasoning_explanation=steps,
                               sources=[_like(composition.get("sources"), s, report.confidence) for s in sources],
                               validation={"valid": report.outcome != BLOCKED, "checks": report.shown(), "failure_reasons": why},
                               confidence_explanation=f"Esito: {OUTCOMES[report.outcome]}. {next(c.reason for c in report.checks if c.check_id == 'CONFIDENCE_COHERENCE').capitalize()}.")
            composition["known_information"] = [k for k in composition.get("known_information") or () if set(words(k.get("fact", ""))) & set(words(report.answer))] if report.claims else []
        if isinstance(result.get("domain_knowledge"), dict):
            result["domain_knowledge"] = _profile(result["domain_knowledge"], report, stated)
        plan = result.get("argumentation")
        if plan:
            _clean_plan(plan, report)
        if "external_sources" in result:
            result["external_sources"] = len({s["source_id"] for s in report.sources})
        if record is not None:
            _write_record(record, report)

    def _keep(self, ident: str, report: Report) -> None:
        with self._lock:
            self._reports[ident] = report
            while len(self._reports) > KEPT:
                self._reports.popitem(last=False)
            c = self._counts
            c["answers"] += 1
            c[report.outcome] += 1
            c["claims"] += len(report.claims) + len(report.removed)
            c["supported"] += sum(x.supported for x in report.claims)
            c["removed"] += len(report.removed)
            for check in report.first_checks:
                c[f"{check.check_id}:{check.result}"] += 1

    def _count(self, name: str) -> None:
        with self._lock:
            self._counts[name] += 1

    # ── what the panel shows ─────────────────────────────────────────────────────
    def report(self, ident: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            found = self._reports.get(ident)
        return found.to_dict() if found else None

    def overview(self) -> Dict[str, Any]:
        """Counts since AEON started, each with what it is counted over."""
        with self._lock:
            c, last = Counter(self._counts), list(self._reports.items())[-20:]
        judged = c[VERIFIED] + c[QUALIFIED] + c[BLOCKED]
        share = lambda n, of, what: {"count": n, "over": of, "population": what}      # noqa: E731
        return {
            "version": VERSION, "answers": c["answers"], "not_applicable": c[NOT_APPLICABLE], "failed": c["failed"],
            "outcomes": {k: share(c[k], judged, "risposte che affermano o cercano conoscenza") for k in (VERIFIED, QUALIFIED, BLOCKED)},
            "claims": {"supported": share(c["supported"], c["claims"], "affermazioni nelle risposte"), "removed": share(c["removed"], c["claims"], "affermazioni nelle risposte")},
            "checks": {k: {"passed": share(c[f"{k}:{PASS}"], sum(c[f"{k}:{x}"] for x in ("PASS", "FAIL", "WARNING", "INSUFFICIENT_EVIDENCE")), "risposte in cui il controllo si può fare"),
                           "failed": c[f"{k}:{FAIL}"], "warnings": c[f"{k}:WARNING"], "critical": CHECKS[k][1]} for k in CHECKS},
            "last": [{"id": i, "question": r.query, "outcome": r.outcome, "claims": len(r.claims), "supported": sum(x.supported for x in r.claims), "removed": len(r.removed), "at": r.at}
                     for i, r in reversed(last)],
        }

    def census(self) -> Dict[str, Any]:
        """What the kept knowledge would need, for a person to review. Nothing is changed."""
        from core.integrity.census import census

        return census(self._graph(), self._documents())


OUTCOMES = {VERIFIED: "risposta verificata", QUALIFIED: "risposta con limiti dichiarati", BLOCKED: "risposta non sostenuta", NOT_APPLICABLE: "controllo non applicabile"}


STEPS = {"OBSERVATION": "Osservazione", "RETRIEVAL": "Ricerca", "EXTRACTION": "Estrazione", "INTERPRETATION": "Interpretazione", "DEDUCTION": "Deduzione",
         "VERIFICATION": "Verifica", "CONTRADICTION_CHECK": "Ricerca di contraddizioni"}


def _outside_quotes(answer: str) -> str:
    return CITED.sub(" ", QUOTE.sub(" ", answer))


def _like(before: Any, source: Mapping[str, Any], confidence: float) -> Dict[str, Any]:
    """A source in the shape the composition already uses."""
    keys = set((before or [{}])[0]) or {"name", "source_type", "content", "confidence"}
    values = {"name": source["name"], "source_type": "document", "content": source["excerpt"], "excerpt": source["excerpt"], "confidence": confidence, "reason": "sostiene la risposta"}
    return {k: values.get(k, "") for k in keys}


def _profile(profile: Mapping[str, Any], report: Report, stated: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """The card on the topic, without raw pages: the sentences used, the relations their own sentence says, what is missing."""
    known = report.dimensions.get("knowledge") or {}
    return {**profile, "examples": [], "confidence": report.confidence,
            "related_concepts": list(dict.fromkeys(r["object"] for r in stated)), "related_extracted": list(dict.fromkeys(r["object"] for r in stated)),
            "relations": [{"source": r["subject"], "relation": r["predicate"], "target": r["object"]} for r in stated],
            "sources": [{"type": "documento", "content": s["excerpt"], "confidence": report.confidence, "source": s["name"]} for s in report.sources],
            "source_documents": [{"title": n, "source": n} for n in dict.fromkeys(s["name"] for s in report.sources)],
            "limits": [f"Conoscenza {kind}: {d['missing']}" for kind, d in known.items() if not d["known"]] or list(profile.get("limits") or [])}


def _clean_plan(plan: Dict[str, Any], report: Report) -> None:
    """The argument keeps only what the checked answer says."""
    held = [c.text for c in report.claims if c.supported]
    for key in ("premises", "inferences", "evidence", "claims", "sub_claims", "counterarguments"):
        if isinstance(plan.get(key), list):
            plan[key] = [x for x in plan[key] if any(h in str(x) or str(x) in h for h in held)]
    for key in ("main_claim", "conclusion"):
        if key in plan:
            plan[key] = held[0] if held else ""


def _write_record(record: Any, report: Report) -> None:
    """The record behind the chat ("Ragionamento", "Fonti") tells the same story as the answer."""
    from models.state import EvidenceDetail, KnowledgeState, ReasoningStep, SourceInfo

    record.answer, record.confidence_score = report.answer, report.confidence
    record.reasoning_steps = [ReasoningStep(s["n"], STEPS[s["type"]], f"{s['premise']} — {s['operation']}", s["result"], report.confidence) for s in report.trace]
    record.sources = [SourceInfo(s["name"], "document", 0.0, report.confidence, s["excerpt"], "sostiene la risposta") for s in report.sources]
    record.evidence_details = [EvidenceDetail(s["name"], [], report.confidence, 0.0, s["excerpt"]) for s in report.sources]
    state = {VERIFIED: ("confirmed", "Risposta verificata"), QUALIFIED: ("incomplete", "Risposta con limiti"), BLOCKED: ("incomplete", "Conoscenza insufficiente")}[report.outcome]
    held = sum(c.supported for c in report.claims)
    record.knowledge_state = KnowledgeState(*state, f"{held} affermazioni su {len(report.claims)} sostenute da una frase letta" if report.claims else "nessuna affermazione sostenuta da una fonte")
    record.source_trace = [s["name"] for s in report.sources]
    record.reasoning_path = [f"{s['type']}: {s['result']}" for s in report.trace]
