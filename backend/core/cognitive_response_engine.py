"""Cognitive Response Engine — builds full cognitive response objects from AEON state."""

import hashlib
import re
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from models.state import (
    CognitiveEvidenceReport,
    CognitiveResponse,
    CognitiveVersion,
    ContradictionEntry,
    EvidenceDetail,
    KnowledgeEvolution,
    KnowledgeProduced,
    KnowledgeState,
    KnowledgeUsed,
    ReasoningStep,
    SourceInfo,
)

_MAX_USED_RELATIONS = 8
_MAX_HOPS = 3
_KG_SOURCE_TYPE = "knowledge_graph"
_KG_SOURCE_PREFIX = "knowledge_graph:"

STATE_CONFIRMED = "confirmed"
STATE_HYPOTHESIS = "hypothesis"
STATE_INCOMPLETE = "incomplete"
STATE_CONTRADICTORY = "contradictory"
STATE_CONVERSATIONAL = "conversational"


@dataclass
class _UsedRelation:
    source: str
    predicate: str
    target: str
    evidence_class: str
    confidence: float
    evidence: List[str] = field(default_factory=list)
    origin: str = ""


@dataclass
class _AnswerGraphReading:
    """What the graph contributed to THIS answer, read once per build."""

    concept: str = ""
    node: Any = None
    relations: List[_UsedRelation] = field(default_factory=list)
    conflicts: List[Tuple[str, str]] = field(default_factory=list)
    conversational: bool = False

    @property
    def extracted(self) -> List[_UsedRelation]:
        return [r for r in self.relations if r.evidence_class == _extracted_class()]

    @property
    def answered_from_graph(self) -> bool:
        return self.node is not None


def _extracted_class() -> str:
    from core.evidence_census import EXTRACTED
    return EXTRACTED


def _extracted_summary(count: int) -> str:
    return f"{count} relazione con evidenza estratta" if count == 1 else f"{count} relazioni con evidenza estratta"


# Same evidence rules as the answer (report 2026-12-17): an is_a whose sentence
# does not say "subject is target" is not stated, and a passive "is used for" is
# not shown as an active "usa".
def _as_stated(rel: _UsedRelation) -> Dict[str, Any]:
    from core.relation_verbalizer import normalize_relation
    return normalize_relation(
        {"relation_type": rel.predicate, "direction": "out", "target": rel.target,
         "evidence": rel.evidence[0] if rel.evidence else "",
         "evidences": list(rel.evidence)}, rel.source)


def _unaffirmed(rel: _UsedRelation) -> bool:
    from core.relation_verbalizer import is_affirmed
    return not is_affirmed(_as_stated(rel), rel.source)


def _folded(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().casefold()


def _live_knowledge() -> Tuple[Any, Any]:
    """The running state's graph and candidate store, never constructing one."""
    module = sys.modules.get("core.state_manager")
    state = getattr(module, "_STATE", None) if module else None
    if state is None:
        return None, None
    return getattr(state, "knowledge_graph", None), getattr(state, "candidate_store", None)


class CognitiveResponseEngine:
    """Builds a complete CognitiveResponse from the live AEON state after each ask."""

    def __init__(self, knowledge_provider: Optional[Callable[[], Tuple[Any, Any]]] = None):
        self._responses: Dict[str, CognitiveResponse] = {}
        self._knowledge_provider = knowledge_provider or _live_knowledge

    def build(
        self,
        question: str,
        answer: str,
        confidence: float,
        doubt: float,
        structured,
        evaluator_output,
        engine_state: dict,
        memory_state: dict,
        ontology_state: dict,
        identity_state: dict,
        progression,
        autonomy,
        reasoning_output,
        simulation_result,
        curiosity_questions: list,
        neuron_count: int,
        connection_count: int,
        concept_count: int,
        relation_count: int,
        reflection_result: Optional[dict] = None,
    ) -> CognitiveResponse:
        response_id = hashlib.md5(f"{question}{time.time()}".encode()).hexdigest()[:12]

        reading = self._read_graph(question, answer, structured)

        conf_level = self._confidence_level(confidence)
        exec_summary = self._build_executive_summary(answer, confidence, doubt, structured)

        knowledge_state = self._build_knowledge_state(reading)

        sources = self._build_sources(structured, reading)

        evidence_details = self._build_evidence_details(sources)

        reasoning_steps = self._build_reasoning_steps(question, answer, structured, reasoning_output, reading)

        knowledge_used = KnowledgeUsed(
            num_concepts=1 if reading.answered_from_graph else 0,
            num_relations=len(reading.relations),
            num_sources=len(sources),
            num_documents=0,
            num_inferences=len(reasoning_steps),
        )

        knowledge_produced = KnowledgeProduced(
            memory_updated=bool(evaluator_output and evaluator_output.doubt > 0.3),
        )

        knowledge_evolution = KnowledgeEvolution(
            memory_changed=True,
            ontology_changed=False,
            world_model_changed=True,
            capabilities_changed=False,
            identity_changed=bool(identity_state and identity_state.get("stability", 1.0) < 0.99),
            before=f"neurons={neuron_count}, conns={connection_count}",
            after=f"neurons={engine_state.get('neuron_count', neuron_count)}, conns={engine_state.get('connection_count', connection_count)}",
        )

        missing = self._build_missing_information(structured, reading)

        contradictions = self._build_contradictions(structured, reading)

        cognitive_version = CognitiveVersion(
            state_id=f"S({engine_state.get('total_questions', 0)})",
            knowledge_version=f"K({concept_count})",
            ontology_version=f"O({ontology_state.get('version', 0)})",
            memory_version=f"M({memory_state.get('item_count', 0)})",
            timestamp=time.time(),
        )

        cer = self._build_cer(confidence, structured, reasoning_steps, reading, len(sources), doubt)

        # Enhanced fields from reflection
        k_status = {STATE_CONFIRMED: "validated", STATE_HYPOTHESIS: "hypothesis"}.get(
            knowledge_state.status, "observation")
        if reflection_result:
            k_status = reflection_result.get("knowledge_state", k_status)
            if reflection_result.get("warnings"):
                k_status = "hypothesis" if k_status == "validated" else k_status

        source_trace = [s.name for s in sources] if sources else []
        reasoning_path = [f"{s.rule}: {s.inference}" for s in reasoning_steps] if reasoning_steps else []

        related_concepts = []
        if structured:
            related_concepts = list(dict.fromkeys(
                [r.target for r in reading.relations] + [r.source for r in reading.relations]
            ))[:5]

        memory_impact = "knowledge_already_consolidated"
        if knowledge_produced and knowledge_produced.memory_updated:
            memory_impact = "memory_updated"
        if knowledge_produced and (knowledge_produced.new_concepts > 0 or knowledge_produced.new_entities > 0):
            memory_impact = "new_knowledge_created"

        cr = CognitiveResponse(
            response_id=response_id,
            question=question,
            answer=answer,
            executive_summary=exec_summary,
            confidence_score=round(confidence, 4),
            confidence_level=conf_level,
            confidence_motivation=self._confidence_motivation(doubt, structured, sources),
            knowledge_state=knowledge_state,
            sources=sources,
            evidence_details=evidence_details,
            reasoning_steps=reasoning_steps,
            knowledge_used=knowledge_used,
            knowledge_produced=knowledge_produced,
            knowledge_evolution=knowledge_evolution,
            missing_information=missing,
            contradictions=contradictions,
            cognitive_version=cognitive_version,
            cer=cer,
            timestamp=time.time(),
            # Enhanced fields
            knowledge_status=k_status,
            source_trace=source_trace,
            reasoning_path=reasoning_path,
            uncertainties=missing[:3] if missing else [],
            related_concepts=related_concepts,
            memory_impact=memory_impact,
        )

        self._responses[response_id] = cr
        return cr

    def get_response(self, response_id: str) -> Optional[CognitiveResponse]:
        return self._responses.get(response_id)

    def get_all_response_ids(self) -> List[str]:
        return list(self._responses.keys())

    def get_recent(self, n: int = 10) -> List[CognitiveResponse]:
        return list(self._responses.values())[-n:]

    # ── internal builders ──

    def _confidence_level(self, confidence: float) -> str:
        if confidence >= 0.9:
            return "\u2605\u2605\u2605\u2605\u2605 Molto alta"
        if confidence >= 0.75:
            return "\u2605\u2605\u2605\u2605 Alta"
        if confidence >= 0.5:
            return "\u2605\u2605\u2605 Media"
        if confidence >= 0.25:
            return "\u2605\u2605 Bassa"
        return "\u2605 Molto bassa"

    def _confidence_motivation(self, doubt: float, structured, sources: List[SourceInfo]) -> str:
        parts = []
        if len(sources) >= 3:
            parts.append("più fonti a supporto")
        elif len(sources) == 1:
            parts.append("una sola fonte disponibile")
        elif not sources:
            parts.append("nessuna fonte a supporto")
        if doubt > 0.4:
            parts.append("dubbio elevato")
        if structured and structured.knowledge_gaps:
            parts.append("lacune dichiarate")
        return "; ".join(parts)

    def _build_executive_summary(self, answer: str, confidence: float, doubt: float, structured) -> str:
        short = answer[:200].strip() + ("..." if len(answer) > 200 else "")
        if structured and structured.doubt_reasons:
            limitations = "; ".join(structured.doubt_reasons[:2])
            return f"{short} | Confidenza: {confidence:.0%} | Limitazioni: {limitations}"
        return f"{short} | Confidenza: {confidence:.0%}"

    # The state describes the graph behind this answer, not how confident the
    # numbers look: a low-confidence answer can rest on a validated edge, and a
    # confident greeting asserts no knowledge at all.
    def _build_knowledge_state(self, reading: _AnswerGraphReading) -> KnowledgeState:
        if reading.conversational:
            return KnowledgeState(STATE_CONVERSATIONAL, "Conversazione",
                                  "Questo turno non afferma conoscenza")
        if not reading.answered_from_graph:
            return KnowledgeState(STATE_INCOMPLETE, "Conoscenza incompleta",
                                  "La risposta non viene dal grafo: non c'è conoscenza validata su questa domanda")
        if reading.conflicts:
            return KnowledgeState(STATE_CONTRADICTORY, "Conoscenza in conflitto",
                                  f"Le fonti su {reading.concept} sono in conflitto")
        if reading.extracted:
            stated = sum(1 for rel in reading.extracted if not _unaffirmed(rel))
            if stated:
                return KnowledgeState(STATE_CONFIRMED, "Conoscenza confermata",
                                      _extracted_summary(stated))
            return KnowledgeState(STATE_HYPOTHESIS, "Conoscenza non verificata",
                                  "Le frasi delle fonti non affermano le relazioni "
                                  f"registrate su {reading.concept}")
        if getattr(reading.node, "verified", False):
            return KnowledgeState(STATE_CONFIRMED, "Conoscenza confermata",
                                  f"{reading.concept} è un nodo verificato del grafo")
        return KnowledgeState(STATE_HYPOTHESIS, "Conoscenza non verificata",
                              f"{reading.concept} è nel grafo, ma senza una frase estratta a supporto")

    def _read_graph(self, question: str, answer: str, structured) -> _AnswerGraphReading:
        reading = _AnswerGraphReading()
        try:
            from core.conversational_turns import REWRITE, classify_turn
            turn = classify_turn(question)
            reading.conversational = turn is not None and turn.kind != REWRITE
        except Exception:
            reading.conversational = False
        if reading.conversational or not structured:
            return reading
        concept = ""
        for ev in structured.evidence:
            name = str(ev.source_name or "")
            if ev.source_type == _KG_SOURCE_TYPE and name.startswith(_KG_SOURCE_PREFIX):
                concept = name[len(_KG_SOURCE_PREFIX):]
                break
        if not concept:
            return reading
        kg, store = self._knowledge_provider()
        node = kg.find_node(concept) if kg is not None and hasattr(kg, "find_node") else None
        if node is None:
            return reading
        reading.node = node
        reading.concept = str(getattr(node, "label", concept))
        reading.relations = self._used_relations(kg, node, answer)
        reading.conflicts = self._effective_conflicts(store, reading)
        return reading

    def _used_relations(self, kg: Any, root: Any, answer: str) -> List[_UsedRelation]:
        """Edges the answer states: reachable from the concept, endpoint named in it."""
        from core.evidence_census import edge_evidence_class

        text = _folded(answer)

        def named(label: Any) -> bool:
            return re.search(rf"(?<!\w){re.escape(_folded(label))}(?!\w)", text) is not None

        nodes = getattr(kg, "nodes", {}) or {}
        used: List[_UsedRelation] = []
        seen_edges = set()
        visited = {root.id}
        frontier = [root]
        for _ in range(_MAX_HOPS):
            next_frontier = []
            for node in frontier:
                for edge in kg.get_edges(node.id):
                    if edge.id in seen_edges or getattr(edge, "obsolete", False):
                        continue
                    other_id = edge.target_id if edge.source_id == node.id else edge.source_id
                    other = nodes.get(other_id)
                    if other is None or not named(other.label):
                        continue
                    source = nodes.get(edge.source_id)
                    target = nodes.get(edge.target_id)
                    if source is None or target is None:
                        continue
                    seen_edges.add(edge.id)
                    used.append(_UsedRelation(
                        source=str(source.label),
                        predicate=str(edge.relation_type),
                        target=str(target.label),
                        evidence_class=edge_evidence_class(edge)[0],
                        confidence=float(getattr(edge, "confidence", 0.0) or 0.0),
                        evidence=[str(e) for e in (getattr(edge, "evidence", None) or []) if str(e).strip()],
                        origin=str(getattr(edge, "source", "") or ""),
                    ))
                    if other_id not in visited:
                        visited.add(other_id)
                        next_frontier.append(other)
                    if len(used) >= _MAX_USED_RELATIONS:
                        return used
            frontier = next_frontier
        return used

    def _effective_conflicts(self, store: Any, reading: _AnswerGraphReading) -> List[Tuple[str, str]]:
        """Conflicts the certified semantics still demonstrates for this concept."""
        if store is None or not hasattr(store, "list_by_state"):
            return []
        from core.conflict_verdicts import effective_conflict
        from core.relation_verbalizer import phrase_for

        wanted = _folded(reading.concept)
        conflicts: List[Tuple[str, str]] = []
        for candidate in store.list_by_state("conflicting", limit=2000):
            if _folded(candidate.subject) != wanted or not effective_conflict(candidate):
                continue
            phrase = phrase_for(candidate.predicate, "out")
            held = [r.target for r in reading.relations
                    if r.predicate == candidate.predicate and _folded(r.source) == wanted]
            claim_a = f"{candidate.subject} {phrase} {held[0]}" if held else ""
            claim_b = f"{candidate.subject} {phrase} {candidate.object} (fonte: {candidate.source})"
            conflicts.append((claim_a, claim_b))
        return sorted(conflicts)

    def _build_sources(self, structured, reading: _AnswerGraphReading) -> List[SourceInfo]:
        if reading.conversational or not structured:
            return []
        if not reading.answered_from_graph:
            return [SourceInfo(
                name=ev.source_name or ev.source_type,
                source_type=ev.source_type,
                reliability=round(ev.confidence, 3),
                relevance=round(ev.confidence, 3),
                excerpt=ev.content[:200],
                selection_reason=ev.reason,
            ) for ev in structured.evidence]
        # Answered from the graph: the sources are what backs its relations.
        # Excerpts retrieved alongside were not used, and generated prose is
        # not evidence.
        sources: List[SourceInfo] = []
        seen = set()
        for rel in reading.extracted:
            for sentence in rel.evidence[:1]:
                key = (rel.origin, sentence)
                if key in seen:
                    continue
                seen.add(key)
                sources.append(SourceInfo(
                    name=rel.origin or _KG_SOURCE_TYPE,
                    source_type="extracted",
                    reliability=round(rel.confidence, 3),
                    relevance=round(rel.confidence, 3),
                    excerpt=sentence[:200],
                    selection_reason=f"{rel.source} {rel.predicate} {rel.target}",
                ))
        if not sources:
            confidence = round(float(getattr(reading.node, "confidence", 0.0) or 0.0), 3)
            for origin in getattr(reading.node, "sources", None) or []:
                sources.append(SourceInfo(
                    name=str(origin),
                    source_type="provenance",
                    reliability=confidence,
                    relevance=confidence,
                    selection_reason=f"provenienza del nodo {reading.concept}",
                ))
        return sources

    def _build_evidence_details(self, sources: List[SourceInfo]) -> List[EvidenceDetail]:
        return [EvidenceDetail(
            origin=s.source_type,
            concepts=[],
            weight=s.relevance,
            reliability=s.reliability,
            source=s.name,
        ) for s in sources]

    def _build_reasoning_steps(self, question: str, answer: str, structured, reasoning_output,
                               reading: _AnswerGraphReading) -> List[ReasoningStep]:
        """Only what happened for this answer. Nothing here is a template."""
        from core.relation_verbalizer import GENERIC_PHRASE, phrase_for

        def phrase(rel: _UsedRelation) -> str:
            if _unaffirmed(rel):
                return GENERIC_PHRASE
            stated = _as_stated(rel)
            return phrase_for(stated["relation_type"], stated["direction"])

        if reading.conversational:
            return []
        steps: List[ReasoningStep] = []

        def add(rule: str, source: str, inference: str, confidence: float) -> None:
            steps.append(ReasoningStep(step=len(steps) + 1, rule=rule, input=source,
                                       inference=inference, confidence=round(float(confidence), 4)))

        if reading.answered_from_graph:
            add("comprensione", question, f"Concetto trovato nel grafo: {reading.concept}",
                float(getattr(reading.node, "confidence", 0.0) or 0.0))
            for rel in reading.relations:
                backed = rel.evidence_class == _extracted_class()
                label = ("senza frase estratta" if not backed
                         else "la frase della fonte non la afferma" if _unaffirmed(rel)
                         else "evidenza estratta")
                add("relazione", label, f"{rel.source} → {phrase(rel)} → {rel.target}",
                    rel.confidence)
        else:
            add("ricerca", question, "Nessuna conoscenza del grafo usata per questa risposta", 0.0)
            retrieved = len(structured.evidence) if structured else 0
            if retrieved:
                add("recupero", "documenti e memoria",
                    f"{retrieved} estratti recuperati: non sono conoscenza validata", 0.0)

        conclusion = str(getattr(reasoning_output, "conclusion", "") or "").strip()
        if len(conclusion) > 10 and _folded(conclusion) in _folded(answer):
            add("inferenza", str(getattr(reasoning_output, "reasoning_type", "") or "ragionamento"),
                conclusion[:200], float(getattr(reasoning_output, "confidence", 0.0) or 0.0))

        if reading.relations:
            extracted = reading.extracted
            not_affirmed = sum(1 for r in extracted if _unaffirmed(r))
            stated = len(extracted) - not_affirmed
            unverified = len(reading.relations) - len(extracted)
            summary = _extracted_summary(stated)
            if not_affirmed:
                summary += (f", {not_affirmed} non affermata dalla fonte" if not_affirmed == 1
                            else f", {not_affirmed} non affermate dalla fonte")
            if unverified:
                summary += (f", {unverified} non verificata" if unverified == 1
                            else f", {unverified} non verificate")
            add("verifica", "grafo", summary, stated / len(reading.relations))
        return steps

    def _build_missing_information(self, structured, reading: _AnswerGraphReading) -> List[str]:
        if reading.conversational or not structured:
            return []
        return list(structured.knowledge_gaps[:5]) if structured.knowledge_gaps else []

    def _build_contradictions(self, structured, reading: _AnswerGraphReading) -> List[ContradictionEntry]:
        if reading.conversational:
            return []
        entries = [ContradictionEntry(statement_a=a, statement_b=b, severity="high", detected_at=time.time())
                   for a, b in reading.conflicts]
        for reason in (structured.doubt_reasons if structured else None) or []:
            if "contradd" in reason.lower() or "conflict" in reason.lower():
                entries.append(ContradictionEntry(
                    statement_a=reason,
                    severity="medium",
                    detected_at=time.time(),
                ))
        return entries

    def _build_cer(self, confidence: float, structured, reasoning_steps: list,
                   reading: _AnswerGraphReading, num_sources: int, doubt: float) -> CognitiveEvidenceReport:
        if confidence >= 0.9:
            reliability = "Molto alta"
        elif confidence >= 0.75:
            reliability = "Alta"
        elif confidence >= 0.5:
            reliability = "Media"
        elif confidence >= 0.25:
            reliability = "Bassa"
        else:
            reliability = "Molto bassa"

        return CognitiveEvidenceReport(
            reliability=reliability,
            num_sources=num_sources,
            num_evidence=num_sources,
            num_concepts=1 if reading.answered_from_graph else 0,
            num_relations=len(reading.relations),
            num_inferences=len(reasoning_steps),
            quality=round(confidence * (1 - doubt), 4),
            coverage=round(1.0 - (len(structured.knowledge_gaps) * 0.1 if structured else 0), 4),
            uncertainty_areas=structured.doubt_reasons if structured else [],
        )
