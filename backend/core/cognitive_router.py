from __future__ import annotations

import difflib
import hashlib
import logging
import os
import re
import threading
import time
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core import conversational_turns
from core.answer_stage_events import DONE as STAGE_DONE
from core.answer_stage_events import SKIPPED as STAGE_SKIPPED
from core.answer_stage_events import StageContext
from core.application.retrieval_stage import retrieve_memory
from core.causal_chain import COMPLETE as CHAIN_COMPLETE
from core.causal_chain import CONTRADICTION_LEAD, ChainResult, build_causal_chain, deduction_lead
from core.causal_reasoning.causal_engine import CausalEngine
from core.causal_reasoning.models import CausalReasoningTrace
from core.cognitive.abstention import (
    _LINGUISTIC_OPERATORS,
    _STOP_WORDS,
    _abstention_topic,
    _clean_topic_terms,
    _topic_words,
    prefer_nominal_topic,
)
from core.cognitive.auto_learning import AutoLearningEngine
from core.cognitive.cognitive_response_builder import CognitiveResponseBuilder
from core.cognitive.confidence_engine import ConfidenceEngine
from core.cognitive.consensus_layer import ConsensusLayer
from core.cognitive.dynamic_thresholds import DynamicThresholds
from core.cognitive.explainability import ExplainabilityEngine
from core.cognitive.knowledge_fusion import KnowledgeFusion
from core.cognitive.knowledge_gate import (
    GateResult,
    KnowledgeAvailabilityGate,
    KnowledgeSource,
)
from core.cognitive.query_normalizer import QueryNormalizer as CognitiveQueryNormalizer
from core.cognitive.response_modes import ResponseMode, ResponseModeSelector
from core.cognitive.self_knowledge import (
    SELF_EVOLUTION,
    SELF_EVOLUTION_MODE,
    SELF_REFLECTION_MODE,
    SelfKnowledgeLayer,
)
from core.cognitive.typing import (
    TEMPORARY_SOURCES as _EVIDENCE_SOURCE_NAMES,
)
from core.cognitive.typing import (
    CognitiveArtifactType,
    annotate,
)
from core.conflict_verdicts import effective_conflict
from core.domain_knowledge import DomainKnowledgeService
from core.error_handling import log_silent_error
from core.execution_trace import ExecutionTrace
from core.formal_protocol import ethics_refusal_result, ethics_refuses
from core.knowledge_composer import KnowledgeComposer
from core.knowledge_explanation import ABSTENTION_LEAD
from core.knowledge_grounding.grounding_engine import GroundingEngine
from core.knowledge_grounding.models import GroundingResult
from core.knowledge_intent_classifier import (
    KnowledgeIntentCategory,
    KnowledgeIntentClassifier,
    _is_mechanism_question,
    comparison_terms,
    related_terms,
    resolve_bare_concept,
    resolve_question_entity,
    same_word_or_number_variant,
)
from core.knowledge_relevance.models import RelevanceIntent, RelevantKnowledgeResult
from core.knowledge_relevance.relevance_filter import RelevanceFilter
from core.knowledge_retrieval_trace import KnowledgeRetrievalTrace
from core.linguistic.gate import read_question
from core.outcome_evidence_evaluator import assess as _assess_outcome_evidence
from core.pipeline.phases import (
    CAP_ADVISORY_FAILED,
    CAP_EVIDENCE_FAILED,
    EVIDENCE_PHASES,
)
from core.pipeline.phases import (
    confidence_cap as _registry_confidence_cap,
)
from core.pipeline.phases import (
    outcomes_from_trace as phase_outcomes,
)
from core.pipeline.request_context import current_request_context
from core.procedural_memory import ANSWER_PROCEDURE_CATEGORY
from core.query_normalizer import QueryNormalizer
from core.question_wordings import restated
from core.quote_fit import fits, head_and_context, lacks_a_number
from core.relation_verbalizer import (
    NO_DEFINITION_LEAD,
    NOT_CONFIRMED_LEAD,
    WH_ABSENT_LEAD,
    WH_NO_DATE_LEAD,
    is_affirmed,
    is_anaphoric_subject,
    is_placeholder_definition,
    no_definition_lead,
    normalize_relation,
    passage_is_about,
    phrase_for,
    relations_sentence,
    verbalises_relation,
    verbalize_conclusion,
    wh_absence_lead,
    wh_answer_lead,
    yes_no_lead,
)
from core.relevance.models import KnowledgeGap, RetrievalValidationReport
from core.source_definitions import (
    PART_OF,
    answering_sentences,
    careful,
    defines,
    definition_term,
    explains,
    is_question,
    mechanism_term,
    purpose_term,
    quoted_definition,
    quoted_example,
    quoted_purpose,
    reworded_sentences,
    statements_about,
    unanswered_words,
)
from core.strategy_comparison import (
    StrategyComparison,
    StrategyOutcome,
)
from core.strategy_evidence_adapter import adapt as _adapt_strategy_evidence
from core.synthesis_orchestrator import CONVERSATIONAL_ORIGIN
from core.utils import safe_confidence
from core.what_if import COMPLETE as WHAT_IF_COMPLETE
from core.what_if import WhatIfResult, build_what_if, parse_what_if
from models.query_intent import IntentResult, IntentType, NormalizedQuery

log = logging.getLogger("aeon")

DOMAIN_KNOWLEDGE_MODE = "domain_knowledge"
KNOWLEDGE_COMPOSITION_MODE = "knowledge_composition"


def _outcome_premises(output: Any) -> Optional[List[str]]:
    if output is None:
        return None
    prem = getattr(output, "premises", None)
    if prem:
        return list(prem)
    inferences = getattr(output, "inferences", None) or []
    if inferences and getattr(inferences[0], "premises", None):
        return list(inferences[0].premises)
    return None


def _outcome_source_ids(output: Any) -> Optional[List[str]]:
    if output is None:
        return None
    inferences = getattr(output, "inferences", None) or []
    if inferences:
        return list(getattr(inferences[0], "source_ids", None) or [])
    return None


def _outcome_supporting_evidence(output: Any) -> Optional[List[str]]:
    if output is None:
        return None
    se = getattr(output, "supporting_evidence", None) or []
    if not se and hasattr(output, "inferences"):
        se = getattr(output, "inferences", None) or []
    return [str(e)[:120] for e in (se or [])[:5]] or None


def kg_backed_coherence_floor(breakdown: Any, kg_nodes: List[Any],
                              mem_items: List[Any],
                              geometric_combine) -> Any:
    """KG-backed coherence adapter (pure, testable).

    When the response is grounded on consolidated Knowledge Graph nodes
    (resolved concepts) with no episodic memory items, the confidence must be
    coherent with KG coverage: node retrieval, documentary source quality and
    KG evidence are the drivers, not the (empty) episodic profile. This only
    RAISES THE FLOOR to ``kg_level * 0.6``; it never inflates confidence above
    what the gate ceiling already allowed. Mutates and returns ``breakdown``
    (identical contract to the previous inline block).
    """
    if kg_nodes and not mem_items:
        kg_level = float(np.clip(
            max(breakdown.kg_evidence, 0.45), 0.0, 1.0))
        if breakdown.overall < kg_level * 0.6:
            breakdown.semantic_similarity = max(
                breakdown.semantic_similarity, kg_level)
            breakdown.retrieval_quality = max(
                breakdown.retrieval_quality, kg_level)
            breakdown.source_quality = max(breakdown.source_quality, 0.5)
            breakdown.source_count = max(breakdown.source_count, 1.0)
            breakdown.component_scores = {
                **breakdown.component_scores,
                "semantic_similarity": breakdown.semantic_similarity,
                "retrieval_quality": breakdown.retrieval_quality,
                "source_count": breakdown.source_count,
                "source_quality": breakdown.source_quality,
            }
            breakdown.overall = geometric_combine(
                breakdown.component_scores)
    return breakdown


# The phase contract has ONE authority (``core.pipeline.phases``). These names
# are kept as aliases because the router, the tests and the public payload use
# them, but nothing here restates the classification: a phase added to the
# registry is classified everywhere at once.
EVIDENCE_CRITICAL_PHASES = EVIDENCE_PHASES

#: Ceiling applied when an evidence phase failed: below 0.40, the threshold
#: ResponseModeSelector uses for MEDIUM. An answer built without its evidence
#: cannot be labelled medium or high.
DEGRADED_EVIDENCE_CAP = CAP_EVIDENCE_FAILED

#: Ceiling applied when only advisory phases failed (metacognition, identity,
#: reflection, what-if): the evidence is intact, the verification is not.
DEGRADED_ADVISORY_CAP = CAP_ADVISORY_FAILED


def failed_pipeline_phases(trace: Optional[Dict[str, Any]]) -> List[str]:
    """Modules whose step failed but the pipeline kept going (fail-open).

    Reads the trace the router already writes, so no phase has to remember to
    report itself twice. Order and dedup follow the execution order, which is
    what a reader of ``degraded_phases`` expects.
    """
    if not trace:
        return []
    phases: List[str] = []
    for step in trace.get("pipeline", []) or []:
        if not isinstance(step, dict):
            continue
        if step.get("status") != "failed":
            continue
        module = step.get("module")
        if module and module not in phases:
            phases.append(module)
    return phases


def degradation_confidence_cap(phases: List[str]) -> float:
    """The confidence ceiling a degraded pipeline may claim.

    Delegates to the phase registry so there is one cap table in the codebase.
    """
    return _registry_confidence_cap(phases)


def sync_breakdown_overall(breakdown: Optional[Dict[str, Any]],
                           confidence: float) -> Optional[Dict[str, Any]]:
    """Make the published breakdown report the confidence actually claimed.

    Two places can move ``confidence`` after the breakdown was serialised:
    the abstention override (a "I don't know" cannot keep a 0.72 label) and
    the degradation cap re-applied at the end. Without this sync the payload
    says 0.72 in ``confidence_breakdown["overall"]`` while the top-level
    ``confidence`` says 0.39: the answer contradicts itself about its own
    certainty.
    """
    if not isinstance(breakdown, dict):
        return breakdown
    breakdown["overall"] = round(float(confidence), 4)
    return breakdown


def apply_degradation_cap(confidence: float, doubt: float,
                          cap: float) -> Tuple[float, float]:
    """Cap a (confidence, doubt) pair without breaking their complement.

    Capping confidence alone leaves the doubt computed before the cap, so the
    pair stops summing to 1: 0.35 confidenza beside 0.05 dubbio reads as more
    certain than either number says. When the cap binds, doubt is re-derived.
    When it does not bind (or there is no cap) the pair is returned untouched,
    which is what keeps a healthy run bit-identical.
    """
    if cap >= 1.0 or confidence <= cap:
        return confidence, doubt
    capped = max(0.0, min(cap, 1.0))
    return capped, 1.0 - capped


def _outcome_knowledge_gaps(output: Any) -> Optional[List[str]]:
    if output is None:
        return None
    gaps = getattr(output, "knowledge_gaps", None) or []
    return [str(g)[:120] for g in (gaps or [])[:5]] or None


class _ComposedAnswer:
    """Minimal producer output for DOMAIN_COMPOSITION.

    Exposes exactly the two attributes the reasoning pipeline reads from a
    produced output: ``conclusion`` (the composed text; used by
    ``_reasoning_conclusion_text``/``_produced_confidence``) and ``confidence``
    (the producer's own confidence). No fabricated fields.
    """

    def __init__(self, conclusion: str, confidence: float):
        self.conclusion = conclusion
        self.confidence = confidence


def _produced_confidence(output: Any, fallback: float = 0.0) -> float:
    """M1 — the producer's real runtime confidence for its own output.

    Used by the answer builders where a semantic conclusion exists, replacing
    the old hardcoded 0.7 constant so the RE outcome confidence is the actual
    confidence the producer emitted (mean inference confidence for a
    ReasoningTrace, `confidence` for a ReasoningOutput), NOT an arbitrary
    constant. When no recognized signal exists the given fallback is used and
    documented as such (never a fictional constant).
    """
    if output is None:
        return fallback
    if hasattr(output, "overall_confidence"):
        value = output.overall_confidence
    elif hasattr(output, "confidence"):
        value = output.confidence
    else:
        return fallback
    try:
        c = float(value or 0.0)
    except (TypeError, ValueError):
        return fallback
    return c if 0.0 <= c <= 1.0 else fallback


def _lossless_output_blob(output: Any) -> Optional[Dict[str, Any]]:
    """Lossless serialization of the reasoning output produced at runtime.

    Persists the exact values already computed (premises, conclusion,
    supporting evidence, knowledge gaps, trace/inference structure) without
    reinterpretation. No new metrics are derived here.
    """
    if output is None:
        return None
    kind = type(output).__name__
    if hasattr(output, "reasoning_type") and hasattr(output, "supporting_evidence"):
        return {
            "kind": kind,
            "reasoning_type": getattr(output, "reasoning_type", ""),
            "premises": list(getattr(output, "premises", None) or []),
            "conclusion": getattr(output, "conclusion", "") or "",
            "confidence": getattr(output, "confidence", 0.0),
            "supporting_evidence": list(getattr(output, "supporting_evidence", None) or []),
            "knowledge_gaps": list(getattr(output, "knowledge_gaps", None) or []),
            "evidence_units": list(getattr(output, "evidence_units", None) or []),
        }
    if hasattr(output, "inferences"):
        inferences = getattr(output, "inferences", None) or []
        return {
            "kind": kind,
            "id": getattr(output, "id", "")[:8],
            "query": getattr(output, "query", "") or "",
            "conclusion": (getattr(output, "final_conclusion", None) or "") or "",
            "confidence": getattr(output, "overall_confidence", 0.0),
            "inference_available": getattr(output, "inference_available", False),
            "status": getattr(output, "status", ""),
            "duration": getattr(output, "duration", 0.0),
            "timestamp": getattr(output, "timestamp", 0.0),
            "inferences": [
                {
                    "id": getattr(inf, "id", "")[:8],
                    "conclusion": getattr(inf, "conclusion", "") or "",
                    "reasoning_type": getattr(inf, "reasoning_type", ""),
                    "premises": list(getattr(inf, "premises", None) or []),
                    "confidence": getattr(inf, "confidence", 0.0),
                    "justification_level": getattr(inf, "justification_level", ""),
                    "source_ids": list(getattr(inf, "source_ids", None) or []),
                    "explanation": getattr(inf, "explanation", "") or "",
                    "timestamp": getattr(inf, "timestamp", 0.0),
                }
                for inf in inferences
            ],
            "evidence_units": [
                {
                    "text": getattr(i, "conclusion", "")[:100],
                    "confidence": round(float(getattr(i, "confidence", 0.0) or 0.0), 4),
                    "type": getattr(i, "reasoning_type", ""),
                    "level": getattr(i, "justification_level", ""),
                }
                for i in inferences
            ],
        }
    return {"kind": kind, "conclusion": str(output)}


def _capitalize(text: str) -> str:
    text = text.strip()
    if not text:
        return text
    return text[0].upper() + text[1:]


def _flatten_sentences(text: str) -> List[str]:
    text = (text or "").strip()
    if not text:
        return []
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def _looks_like_codeish(text: str) -> bool:
    return any(tok in text for tok in ("def ", "import ", "class ", "->", "("))


def _dedupe_preserve(items: List[str]) -> List[str]:
    seen = set()
    out = []
    for it in items:
        key = it.lower().strip()
        if key not in seen:
            seen.add(key)
            out.append(it)
    return out


_NON_SEMANTIC_TOKENS = {
    "è", "é", "un", "una", "uno", "il", "lo", "la", "i", "gli", "le",
    "di", "che", "per", "con", "nel", "nella", "nei", "nelle", "in",
    "da", "e", "o", "a", "su", "al", "ai", "degli", "delle", "della",
    "dei", "del", "allo", "nello", "allo", "sul", "sulla", "sono",
}


def _join_sentences(sentences: List[str]) -> List[str]:
    joined = []
    for s in sentences:
        s = s.strip()
        if s and not re.search(r"[.!?…\"')]$", s):
            s += "."
        if s:
            joined.append(s)
    return joined


def _opening_for(topic: str) -> str:
    first = topic[0].lower() if topic else ""
    if first in ("a", "e", "i", "o", "u"):
        return f"Ti spiego {topic}:"
    return f"Ti spiego {topic}:"


#: Declared when the semantic resolver answered about a concept the query did
#: NOT name (a near-miss term resolved to its nearest canonical neighbour).
#: The answer states the neighbour's facts; without this clause it would look
#: as if the asked term had been found. Presentation-only: it changes no
#: resolution, no threshold and no knowledge.
RESOLUTION_NOT_NAMED_NOTE = (
    "Nessuna corrispondenza esatta nel grafo per i termini della domanda: "
    "riporto il concetto più vicino, «{topic}»."
)


def _extracted_class() -> Optional[str]:
    """The census class that proves a relation extracted; None if unavailable.

    None matches no relation, so a failed import can only make an answer claim
    less, never more.
    """
    try:
        from core import evidence_census
        return evidence_census.EXTRACTED
    except Exception:
        return None


def _topic_named_in_query(topic: str, query: str) -> bool:
    """True when every content token of *topic* occurs in *query*.

    Token-based on purpose, not substring: ``python`` inside ``pythonista`` is
    **not** a naming, and a topic that is only a semantic neighbour of what was
    asked must be disclosed rather than silently substituted. When the topic
    carries no content token there is nothing to name, so no disclosure is due.
    """
    topic_tokens = set(re.findall(r"[a-zà-ù]+", topic.lower())) - _NON_SEMANTIC_TOKENS
    if not topic_tokens:
        return True
    query_tokens = set(re.findall(r"[a-zà-ù]+", query.lower()))
    return all(
        token in query_tokens
        or any(same_word_or_number_variant(token, have) for have in query_tokens)
        for token in topic_tokens
    )


_USED_KIND = re.compile(r"^\W*(?:che|quale|quali)\s+(?P<kind>[^\W\d_]{4,}(?:\s+[^\W\d_]+)?)\s+(?:usa|usano|utilizza|utilizzano)\b", re.I)


#: "quale azienda ha creato Java?" asks for a kind too.
_MADE_BY_KIND = re.compile(_USED_KIND.pattern.replace("(?:usa|", "(?:ha|hanno|usa|"), re.I)


_WHICH_KIND = re.compile(r"^\W*(?:(?:in|con|a|di|da|per)\s+)?(?:qual[ei]?|che)\s+(?!è\b|sono\b)([^\W\d_]{4,})", re.I)


def _speaks_of_the_kind(query: str, answer: str) -> bool:
    """"Strumento ha come esempio …" does not say which instrument Mozart played."""
    kind = _WHICH_KIND.match(query)
    if not kind or answer.startswith(ABSTENTION_LEAD):
        return False
    rest = unanswered_words(query, kind.group(1), "")
    return bool(rest) and unanswered_words(query, kind.group(1), answer) == rest


def _is_a_loose_page(query: str, answer: str) -> bool:
    """A page near the question that is not about it: sharing its words is not enough."""
    return (answer.startswith("**Conclusione principale:**") and is_question(query)
            and not passage_is_about(query, answer.replace("**Conclusione principale:**", "").strip()))


def _beside_the_point(query: str, answer: str, lead: bool = False) -> bool:
    """No sentence of the answer gives what is asked: "Computer contiene 7 elementi"
    for "quanti computer ci sono nel mondo?". Never when the checks are off.

    ``lead``: the graph states the relation asked for, in words of its own; a
    number that is asked for must be there all the same.
    """
    if not careful() or answer.startswith((ABSTENTION_LEAD, CONTRADICTION_LEAD, "Sì", "No,")):
        return False
    said = re.sub(r"\(font[ei]:[^«»]*", " ", answer)  # the titles of the sources answer nothing
    if lead:
        return lacks_a_number(restated(query), said)
    return len(said.split()) > 3 and not any(
        fits(restated(query), s) for s in re.split(r"[«»\n]|(?<=[.!?])\s", said) if s.strip())


def _is_only_the_head(topic: str, query: str) -> bool:
    """"Numero" for "cos'è un numero primo?": the first word is another thing.

    The last word is not: "la città di Roma" is about Roma.
    """
    asked = re.findall(r"[a-zà-ù0-9]+", (definition_term(query) or mechanism_term(query)).lower())
    named = re.findall(r"[a-zà-ù0-9]+", topic.lower())
    placed = head_and_context(definition_term(query)) if careful() else None
    if placed and named == re.findall(r"[a-zà-ù0-9]+", placed[1].lower()):
        return True  # nor is "Python" what "cos'è una funzione in Python?" asks
    part = PART_OF.match(definition_term(query)) if careful() else None
    if part and part[2].islower() and named == re.findall(r"[a-zà-ù0-9]+", part[2]):
        return True  # "la linea del tempo" is not "tempo"
    if careful() and not asked and re.search(r"\bun(?:[oa]?\s+|['’])[^\W\d_]+\s+" + re.escape(topic) + r"\b", query, re.I):
        return True  # "un attributo HTML" is not HTML
    return (0 < len(named) < len(asked)
            and all(same_word_or_number_variant(a, b) for a, b in zip(named, asked)))


def _restore_truncated_terms(terms: List[str], query: str) -> List[str]:
    """Undo a tokeniser that stopped at an accented letter ("Perch" for "Perché").

    A term that is not a word of the query but is the start of exactly one word
    is that word cut short. Every other term is left as it is.
    """
    words = re.findall(r"[^\W\d_]+", query)
    lowered = {w.lower() for w in words}
    restored = []
    for term in terms:
        text = str(term)
        full = [w for w in words if w.lower().startswith(text.lower()) and len(w) > len(text)]
        unique = {w.lower() for w in full}
        needs_repair = " " not in text and text.lower() not in lowered and len(unique) == 1
        restored.append(full[0] if needs_repair else text)
    return restored


def _topic_near_query(topic: str, query: str) -> bool:
    """True when the query spells at least half of the topic's content tokens.

    A token counts when it occurs in the query or is a close spelling of a query
    word ("Pyton"). An embedding neighbour with no such overlap ("oggi piove" ->
    "Ciò che oggi si sta affermando") is a different subject: reporting it,
    even with a disclosure, does not answer what was asked.
    """
    topic_tokens = set(re.findall(r"[a-zà-ù]+", topic.lower())) - _NON_SEMANTIC_TOKENS
    if not topic_tokens:
        return True
    query_tokens = set(re.findall(r"[a-zà-ù]+", query.lower())) - _NON_SEMANTIC_TOKENS
    near = sum(
        1 for token in topic_tokens
        if token in query_tokens or difflib.get_close_matches(token, query_tokens, n=1, cutoff=0.85)
    )
    return near * 2 >= len(topic_tokens)


#: Beyond this many, unstated relations are counted: their names are mostly
#: fragments ("very reliable operating system") that inform no reader.
DECLARED_RELATIONS_NAMED = 3


def _declared_relations(relations: List[Dict[str, Any]], one: str, many: str) -> str:
    """Sentence declaring relations that are registered but not stated."""
    phrases = [f"con {r['target']}" for r in relations if r.get("target")]
    if not phrases:
        return ""
    if len(phrases) == 1:
        return f"È registrata anche una relazione {phrases[0]}, {one}."
    if len(phrases) > DECLARED_RELATIONS_NAMED:
        return f"Sono registrate anche {len(phrases)} relazioni, {many}."
    joined = ", ".join(phrases[:-1]) + f" e {phrases[-1]}"
    return f"Sono registrate anche relazioni {joined}, {many}."


SOURCE_QUOTE = "Una fonte che ho letto lo spiega così: «{sentence}» (fonte: file:{origin})."
SOURCES_SAY = "Ecco cosa dicono le fonti che ho letto:"
ALSO_READ = "Ho letto anche:"
SOURCE_EXAMPLE = ("Nelle fonti che ho letto trovo però un esempio: «{sentence}» "
                  "(fonte: file:{origin}).")
_HOW_TO = re.compile(r"^\W*(?:come\s+(?:si|posso|faccio)|how\s+(?:to|do|can))\b", re.IGNORECASE)
_WHY = re.compile(r"^\W*(?:e\s+)?(?:perch[éèe]'?|come\s+mai|why)\b", re.IGNORECASE)
NO_MECHANISM_LEAD = "Non ho una spiegazione di come funziona {topic}."
_ABOUT_AEONS_OWN = re.compile(r"\b(?:tuo|tua|tuoi|tue)\b", re.IGNORECASE)
# Just above an abstention: a source says it, the graph has not verified it.
SOURCE_QUOTE_CONFIDENCE = 0.4


def _of_this_question(name: str, default: Any) -> property:
    """A value of the question this thread is answering. As with the stages, it cannot
    live on the router, which serves several questions at once."""
    def here(router: Any) -> threading.local:
        return vars(router).setdefault("_question", threading.local())

    return property(lambda router: getattr(here(router), name, default),
                    lambda router, value: setattr(here(router), name, value))


class CognitiveRouter:
    """Single decision point for all cognitive queries.

    Pipeline:
    Language → Intent → QueryNormalization → EntityResolution → ConceptExtraction
    → Sufficiency → Memory → KG → Reasoning/Simulation → AnswerPlanning → Reflection → CRE
    """

    _last_lead = _of_this_question("last_lead", "")
    _lead_answers = _of_this_question("lead_answers", False)
    _last_conflict = _of_this_question("last_conflict", False)
    _resolved_kg_nodes = _of_this_question("resolved_kg_nodes", ())

    def __init__(self, language_cognition=None, concept_formation=None,
                 sufficiency_engine=None, memory=None, knowledge_graph=None,
                 ontology=None, reasoning_engine=None, reasoning_module=None,
                 simulation_module=None, reflection_engine=None,
                 creative_synthesis=None, cognitive_response_engine=None,
                 engine=None, evaluator=None, event_bus=None,
                 intent_classifier=None, query_normalizer=None,
                 relevance_filter=None, grounding_engine=None,
                 causal_engine=None, semantic_relevance_validator=None,
                 memory_of_change=None, thought_engine=None, acos=None,
                 observatory=None, self_model=None, world_model=None,
                 knowledge_summarizer=None,
                 cognitive_evolution_observatory=None,
                 knowledge_intent_classifier=None,
                 domain_knowledge_service=None,
                 knowledge_composer=None,
                 procedural_memory=None,
                 knowledge_object_store=None,
                 competence_engine=None,
                 knowledge_coverage_service=None,
                   reasoning_memory=None,
                   semantic_query_understanding=None,
                   gap_store=None,
                   candidate_store=None,
                   knowledge_query_service=None,
                   strategy_exploration_policy=None,
                   strategy_exploration_budget=None,
                   strategy_comparison_store=None):
        self._lang = language_cognition
        self._concepts = concept_formation
        self._sufficiency = sufficiency_engine
        self._memory = memory
        self._kg = knowledge_graph
        self._candidate_store = candidate_store
        from core.knowledge_query_service import KnowledgeQueryService
        self._knowledge_query_service = (
            knowledge_query_service
            or KnowledgeQueryService(
                knowledge_graph=knowledge_graph,
                candidate_store=candidate_store,
            )
        )
        # Optional read-only resolver for retained source text (RC-8/FASE B).
        # Injected post-hoc from state_manager; ``None`` until then.
        self._source_resolver: Any = None
        self._definition_sources: Any = None
        self._ontology = ontology
        self._reasoning_engine = reasoning_engine
        self._reasoning_module = reasoning_module
        self._simulation = simulation_module
        self._reflection = reflection_engine
        self._creativity = creative_synthesis
        self._cre = cognitive_response_engine
        self._engine = engine
        self._evaluator = evaluator
        self._event_bus = event_bus
        self._stages = StageContext()
        self._cognitive_evolution_observatory = cognitive_evolution_observatory
        self._intent_classifier = intent_classifier
        self._normalizer = query_normalizer
        self._relevance_filter = relevance_filter or RelevanceFilter()
        self._grounding_engine = grounding_engine or GroundingEngine()
        self._causal_engine = causal_engine or CausalEngine(
            ontology=ontology, knowledge_graph=knowledge_graph)
        self._semantic_relevance_validator = semantic_relevance_validator
        self._trace = ExecutionTrace()
        self._retrieval_trace = KnowledgeRetrievalTrace()
        self._srv_report: Optional[RetrievalValidationReport] = None
        self._srv_gap: Optional[KnowledgeGap] = None

        # ── New cognitive framework ──
        self._confidence_engine = ConfidenceEngine()
        self._response_mode_selector = ResponseModeSelector()
        self._consensus_layer = ConsensusLayer()
        self._knowledge_fusion = KnowledgeFusion()
        self._explainability = ExplainabilityEngine()
        self._auto_learning = AutoLearningEngine(
            memory=memory, event_bus=event_bus,
        )
        self._dynamic_thresholds = DynamicThresholds()
        self._response_builder = CognitiveResponseBuilder()

        # ── Self-knowledge & calibration ──
        embed_fn = None
        if self._engine is not None and hasattr(self._engine, "embed_text"):
            embed_fn = self._engine.embed_text

        # ── Knowledge domain & composition ──
        self._procedural_memory = procedural_memory

        # ── Knowledge Object v6.0 (spec s.2/s.7/s.12) ──
        if knowledge_object_store is None:
            from core.knowledge_object import KnowledgeObjectStore
            knowledge_object_store = KnowledgeObjectStore()
        self._knowledge_object_store = knowledge_object_store
        if competence_engine is None:
            from core.competence_engine import CompetenceEngine
            competence_engine = CompetenceEngine()
        self._competence_engine = competence_engine
        self._knowledge_coverage_service = knowledge_coverage_service
        if knowledge_coverage_service is None:
            from core.knowledge_coverage import KnowledgeCoverageService
            self._knowledge_coverage_service = KnowledgeCoverageService()
        self._knowledge_intent_classifier = knowledge_intent_classifier or KnowledgeIntentClassifier()
        from core.domain_answer_validator import DomainAnswerValidator
        self._domain_answer_validator = DomainAnswerValidator()
        if domain_knowledge_service is None:
            domain_knowledge_service = DomainKnowledgeService(
                concept_formation=concept_formation,
                knowledge_graph=knowledge_graph,
                memory=memory,
                procedural_memory=procedural_memory,
                embed_fn=embed_fn,
            )
        self._domain_knowledge_service = domain_knowledge_service
        if self._knowledge_coverage_service is not None:
            self._knowledge_coverage_service._domain_service = domain_knowledge_service
            self._knowledge_coverage_service._memory = self._memory
            self._knowledge_coverage_service._kg = self._kg
            self._knowledge_coverage_service._concepts = self._concepts
        self._knowledge_composer = knowledge_composer or KnowledgeComposer(
            domain_service=domain_knowledge_service,
        )

        # ── Semantic memory & learning layer (graph as primary memory) ──
        from core.reasoning_memory import ReasoningMemory
        from core.semantic_learning_layer import SemanticLearningLayer
        from core.semantic_memory import SemanticMemorySystem
        self._reasoning_memory = reasoning_memory or ReasoningMemory()
        self._semantic_memory = SemanticMemorySystem(
            knowledge_graph=self._kg,
            memory=self._memory,
            ontology=self._ontology,
            reasoning_memory=self._reasoning_memory,
        )
        self._semantic_learning = SemanticLearningLayer(
            knowledge_graph=self._kg,
            ontology=self._ontology,
            embed_fn=embed_fn,
            reasoning_memory=self._reasoning_memory,
        )

        if knowledge_summarizer is None:
            from core.cognitive.knowledge_summarizer import KnowledgeSummarizer
            knowledge_summarizer = KnowledgeSummarizer(
                memory=self._memory,
                concept_formation=self._concepts,
                memory_of_change=memory_of_change,
                thought_engine=thought_engine,
                knowledge_graph=self._kg,
                engine=self._engine,
                language_cognition=self._lang,
                embed_fn=embed_fn,
                evaluator=self._evaluator,
            )
        self._knowledge_summarizer = knowledge_summarizer
        self._self_knowledge = SelfKnowledgeLayer(
            memory=self._memory,
            concept_formation=self._concepts,
            memory_of_change=memory_of_change,
            thought_engine=thought_engine,
            acos=acos,
            engine=self._engine,
            knowledge_graph=self._kg,
            language_cognition=self._lang,
            self_model=self_model,
            world_model=world_model,
            observatory=observatory,
            embed_fn=embed_fn,
            summarizer=knowledge_summarizer,
            evolution_observatory=cognitive_evolution_observatory,
            knowledge_object_store=self._knowledge_object_store,
            domain_knowledge_service=self._domain_knowledge_service,
            competence_engine=self._competence_engine,
            candidate_store=self._candidate_store,
        )
        self._cognitive_normalizer = CognitiveQueryNormalizer()
        self._knowledge_gate = KnowledgeAvailabilityGate()

        # ── Semantic Query Understanding & Knowledge Gap Store ──
        from core.knowledge_gap_store import KnowledgeGapStore
        from core.semantic_query_understanding import SemanticQueryUnderstanding
        self._squ = semantic_query_understanding or SemanticQueryUnderstanding(
            knowledge_graph=self._kg, ontology=self._ontology,
        )
        self._gap_store = gap_store or KnowledgeGapStore()
        self._last_resolution = None
        self._adaptation = None
        self._reasoning_policy = None
        self._behavioral = None
        self._strategy_exploration_policy = strategy_exploration_policy
        self._strategy_exploration_budget = strategy_exploration_budget
        self._strategy_comparison_store = strategy_comparison_store

    def set_candidate_store(self, store: Any = None) -> None:
        """Wire the live CandidateKnowledgeStore into the router post-hoc
        (the store is created after the router in state_manager boot).

        Re-binding it keeps the self-knowledge report and the
        knowledge-query service reading the SAME store the KAE writes to,
        so candidate/validated counters reflect real candidates instead of
        an inert empty store."""
        self._candidate_store = store
        from core.knowledge_query_service import KnowledgeQueryService
        resolver = getattr(self, "_source_resolver", None)
        self._knowledge_query_service = KnowledgeQueryService(
            knowledge_graph=self._kg,
            candidate_store=store,
        )
        if self._self_knowledge is not None:
            self._self_knowledge.candidate_store = store
            self._self_knowledge.source_resolver = resolver

    def set_definition_sources(self, provider: Any = None) -> None:
        """Provider of the source records that were read; asked at each question."""
        self._definition_sources = provider

    def _source_quote(self, query: str) -> Optional[Tuple[str, str, str]]:
        """(term, sentence, source) when a source read defines what is asked."""
        term = definition_term(query)
        if not term or self._definition_sources is None:
            return None
        try:
            sources = list(self._definition_sources())
            found = (quoted_purpose(purpose_term(query), sources) if purpose_term(query) else None
                     ) or quoted_definition(term, sources)
        except Exception as exc:
            self._note_component_failure("cognitive_router", "source_definitions", exc)
            return None
        return (term, *found) if found else None

    def _sentences_on(self, node: Any, limit: int, lead: str = "") -> str:
        """Whole sentences the graph's relations on ``node`` were read from."""
        view = self._semantic_memory.get(str(getattr(node, "label", "") or ""))
        said = statements_about(str(node.label), view.relations or [], limit)
        documents = [d for d in dict.fromkeys(str(d) for d in view.documents or [] if d)][:3]
        origin = f" (fonti: {', '.join(documents)})" if documents else ""
        return f"{lead or SOURCES_SAY} {' '.join(f'«{x}»' for x in said)}{origin}" if said else ""

    def _only_fragments(self, node: Any) -> bool:
        """Every relation was extracted from prose, and none of those sentences can be quoted.

        Generated relations and table records keep their own declaration.
        """
        relations = self._semantic_memory.get(str(node.label)).relations or []
        return bool(relations) and all(
            r.get("evidence_class") == "extracted" and "[record:" not in str(r.get("evidence") or "")
            for r in relations)

    @staticmethod
    def _nothing_to_quote(node: Any) -> str:
        return f"{ABSTENTION_LEAD} Il grafo non contiene informazioni verificate su {node.label}."

    def _is_the_kind_asked(self, query: str, lead: str, relations: List[Dict[str, Any]]) -> bool:
        """"Che linguaggio usa X?": what X uses answers only if it is a "linguaggio"."""
        asked = (_MADE_BY_KIND if careful() else _USED_KIND).match(query)
        if asked is None:
            return True
        kind = asked.group("kind").lower()[:-1]
        if kind in lead.lower():
            return True
        return any(kind in str(r.get("target") or "").lower()
                   for used in relations if str(used.get("target") or "") in lead
                   for r in self._semantic_memory.get(str(used.get("target") or "")).relations or []
                   if str(r.get("relation_type") or "").lower() == "is_a" and r.get("direction") == "out")

    def _sentences_that_answer(self, query: str, topic: str = "") -> Optional[Dict[str, Any]]:
        """An answer made of source sentences holding all the words asked about."""
        if self._definition_sources is None or definition_term(query):
            return None
        found = answering_sentences(query, self._definition_sources(), topic=topic)
        return self._quoted_answer(query, found) if found else None

    def _quoted_answer(self, query: str, found: List[Tuple[str, str]]) -> Dict[str, Any]:
        quoted = " ".join(f"«{sentence}» (fonte: file:{origin})." for sentence, origin in found)
        result = self._source_quote_result((query.strip(" ?"), *found[0]), query)
        return {**result, "answer": f"{SOURCES_SAY} {quoted}", "entities": [], "concepts": [],
                "unresolved_terms": []}

    def _evidence_that_answers(self, query: str, node: Any) -> str:
        """The sentences the node's own relations were read from, when they hold what is asked."""
        view = self._semantic_memory.get(str(node.label))
        evidence = [SimpleNamespace(text=str(e)) for r in view.relations or []
                    if r.get("evidence_class") == "extracted" for e in r.get("evidences") or []]
        documents = [d for d in dict.fromkeys(str(d) for d in view.documents or [] if d)][:3]
        found = answering_sentences(query, [SimpleNamespace(units=evidence, origin="")],
                                    topic=str(node.label), opening=False)
        if not found:
            return ""
        origin = f" (fonti: {', '.join(documents)})" if documents else ""
        return f"{SOURCES_SAY} {' '.join(f'«{s}»' for s, _ in found)}{origin}"

    def _relation_between(self, first: str, second: str) -> Optional[Dict[str, Any]]:
        """"Che rapporto c'è tra X e Y?": the sentence, or the table row, linking the two."""
        if self._kg is None:
            return None
        cited = self._sentences_that_answer(f"che rapporto c'è tra {first} e {second}?")
        if cited is not None:
            return cited
        read, rows = [], []
        for topic, other in ((first, second), (second, first)):
            node = self._kg.find_node(topic)
            if node is None:
                continue
            for r in self._semantic_memory.get(str(node.label)).relations or []:
                if (r.get("direction") == "out" and r.get("evidence_class") == "extracted"
                        and str(r.get("target") or "").lower() == other.lower()):
                    quoted = statements_about(str(node.label), [r])
                    read += [f"«{x}»" for x in quoted]
                    if not quoted and "[record:" in str(r.get("evidence") or ""):
                        rows.append(f"{node.label} {phrase_for(r['relation_type'], 'out')} {r['target']}.")
        if not read and not rows:
            return None
        text = " ".join(dict.fromkeys(read or rows))  # a sentence says it better than a table row
        node = self._kg.find_node(first) or self._kg.find_node(second)
        origin = next(iter(self._semantic_memory.get(str(node.label)).documents or []), "")
        result = self._source_quote_result((f"{first} e {second}", text, str(origin).removeprefix("file:")), "")
        return {**result, "answer": f"{text} (fonte: {origin})" if origin else text,
                "entities": [], "concepts": [], "unresolved_terms": []}

    def _answer_in_the_sources_words(self, node: Any, quote: Optional[Tuple[str, str, str]],
                                     undefined: bool) -> str:
        """What the sources say of a node, in whole sentences; "" when nothing fits."""
        label = str(getattr(node, "label", "") or "")
        view = self._semantic_memory.get(label)
        said = [x for x in statements_about(label, view.relations or [])
                # Beside a definition, only what is about the topic itself.
                if quote is None or (x != quote[1] and x.lower().find(label.lower()) in range(5))]
        if quote is None and not said:
            return ""
        sentences = " ".join(f"«{x}»" for x in said)
        documents = [d for d in dict.fromkeys(str(d) for d in view.documents or [] if d)][:3]
        origin = f" (fonti: {', '.join(documents)})" if documents else ""
        if quote is not None:
            first = SOURCE_QUOTE.format(sentence=quote[1], origin=quote[2])
            return first + (f" {ALSO_READ} {sentences}{origin}" if said else "")
        lead = SOURCES_SAY
        if not re.match(
                r"^\W*(?:\w+\s+|[LlUu]n?['’])?" + re.escape(label) + r"\s+(?:è|sono|is|are)\b",
                said[0], re.IGNORECASE):
            if not undefined:
                return ""  # defined by a table, which has no sentence to quote
            lead = f"{NO_DEFINITION_LEAD.format(topic=label)} {SOURCES_SAY}"
        return f"{lead} {sentences}{origin}"

    def _source_example(self, term: str) -> Optional[Tuple[str, str, str]]:
        """(term, sentence, source) naming one instance of an undefined term."""
        if self._definition_sources is None:
            return None
        found = quoted_example(term, self._definition_sources())
        return (term, *found) if found else None

    def _source_quote_result(self, quote: Tuple[str, str, str], query: str,
                             lead: str = "") -> Dict[str, Any]:
        """An answer made only of a sentence quoted from a source."""
        term, sentence, origin = quote
        self._stages.emit("confidenza", STAGE_DONE)
        self._resolved_kg_nodes = []
        return {
            "answer": (f"Il grafo non contiene ancora una definizione di {term}. "
                       f"{(lead or SOURCE_QUOTE).format(sentence=sentence, origin=origin)}"),
            "confidence": SOURCE_QUOTE_CONFIDENCE,
            "response_mode": ResponseMode.MEDIUM_CONFIDENCE.value,
            "response_mode_explanation": "Frase citata da una fonte letta, non conoscenza verificata.",
            "knowledge_status": "source_quote",
            "source_trace": [{"source": f"file:{origin}", "relevance": 1.0}],
            "reasoning_path": ["Fonti lette: frase di definizione citata"],
            "reasoning_status": "source_quote",
            "entities": [term],
            "concepts": [term],
            "intent": KnowledgeIntentCategory.EXPLANATION_QUERY.value,
            "graph_knowledge": False,
            "resolved_concepts": [],
            "unresolved_terms": [term],
            "evidence": [{"source": f"file:{origin}", "source_type": "document",
                          "confidence": SOURCE_QUOTE_CONFIDENCE, "content": sentence[:200]}],
            "external_sources": 1,
            "context": self._build_consultation_context([], query),
        }

    def set_source_resolver(self, resolver: Any = None) -> None:
        """Inject the read-only resolver that returns the retained text of a
        documentary origin (RC-8 / FASE B).

        It is a callable, never a snapshot of ``FileParser.files``: the parser
        is replaced on restore/reset, so the injected resolver asks the current
        provider each time. ``None`` is a valid value and restores the honest
        limitation (no positive verification available).
        """
        self._source_resolver = resolver
        if self._self_knowledge is not None:
            self._self_knowledge.source_resolver = resolver

    def set_quality(self, engine: Any = None) -> None:
        """The quality engine that writes the learning report."""
        if self._self_knowledge is not None:
            self._self_knowledge.quality = engine

    def set_adaptation_store(self, store: Any = None) -> None:
        """Wire the read-only CognitiveAdaptation overlay used to modulate
        retrieval priority from real reuse evidence. The store never writes
        the Knowledge Graph."""
        self._adaptation = store

    def set_reasoning_policy(self, policy: Any = None) -> None:
        """Wire the ReasoningPolicyStore used to reorder the real reasoning
        strategies from learned outcomes. Without experience the order stays
        the DEFAULT (current behavior) — I-BEH-1."""
        self._reasoning_policy = policy

    def set_behavioral_engine(self, engine: Any = None) -> None:
        """Wire the BehavioralAdaptationEngine that records meta decisions and
        emits `behavior.changed` only on real decision differences."""
        self._behavioral = engine

    def set_strategy_exploration_policy(self, policy: Any = None) -> None:
        """Wire the StrategyExplorationPolicy used to authorize alternative
        strategy execution. Does not modify plan, policy, or response."""
        self._strategy_exploration_policy = policy

    def set_strategy_exploration_budget(self, budget: Any = None) -> None:
        """Wire the StrategyExplorationBudget used to limit exploration
        frequency. Thread-safe."""
        self._strategy_exploration_budget = budget

    def set_strategy_comparison_store(self, store: Any = None) -> None:
        """Wire the StrategyComparisonStore used to persist comparison evidence."""
        self._strategy_comparison_store = store

    def _adapt_retrieval(self, nodes: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Apply the adapted retrieval signal (real evidence only) to the
        resolved KG nodes. Read-only enrichment; the KG itself is untouched."""
        if self._adaptation is None or not hasattr(self._adaptation, "apply_retrieval_priority"):
            return nodes
        try:
            return [self._adaptation.apply_retrieval_priority(n) for n in nodes]
        except Exception:
            return nodes

    @property
    def trace(self) -> ExecutionTrace:
        return self._trace

    @property
    def retrieval_trace(self) -> KnowledgeRetrievalTrace:
        return self._retrieval_trace

    def process(self, query: str, embedding: np.ndarray,
                question_type: str = "general",
                memory_items: Optional[List] = None,
                conversation_context: Optional[str] = None,
                **kwargs) -> Dict[str, Any]:
        """Execute the full cognitive pipeline for a query.

        Returns a dict with answer, confidence_breakdown, pipeline_trace, etc.
        """
        query = read_question(query)
        trace_id = self._trace.begin(query)
        audit_id = ""
        self._stages.begin(self._event_bus, query)
        result: Dict[str, Any] = {
            "answer": "",
            "confidence_breakdown": {
                "source": 0.0,
                "evidence": 0.0,
                "coherence": 0.0,
                "reasoning": 0.0,
            },
            "knowledge_status": "unknown",
            "source_trace": [],
            "reasoning_path": [],
            "reasoning_status": "",
            "related_concepts": [],
            "uncertainties": [],
            "pipeline_trace": None,
            "response_id": "",
        }

        # ═══════════ PHASE −1: Formal transition P30 ∘ … ∘ P1 (ethics gate) ═══════════
        transition = self._formal_transition(query)
        if transition is not None:
            result["formal_protocol"] = transition
            if ethics_refuses(query, transition):
                result.update(ethics_refusal_result(transition))
                self._trace.step(trace_id, "ethics", "blocked",
                                 {"warnings": transition["ethics"]["warnings"]})
                self._trace.end(trace_id)
                self._stages.emit("comprensione", STAGE_DONE, "ethics_blocked")
                self._stages.emit("verifica", STAGE_DONE, "ethics_blocked")
                self._stages.emit("composizione", STAGE_DONE)
                result["pipeline_trace"] = self._trace.get_trace(trace_id)
                result["stage_trail"] = self._stages.trail()
                self._mark_degradation(result, trace_id)
                self._remember_procedure(result)
                return result

        # ═══════════ PHASE 0: Everyday chat turns ═══════════
        _turn = conversational_turns.classify_turn(query)
        if _turn is not None and _turn.kind == conversational_turns.REWRITE:
            query = _turn.argument
            if self._engine is not None:
                embedding = self._engine.embed_text(query)
        elif _turn is not None:
            result.update(self._conversational_result(_turn))
            self._trace.step(trace_id, "conversational_turn", "completed", {"kind": _turn.kind})
            self._trace.end(trace_id)
            self._stages.emit("comprensione", STAGE_DONE, "chat_turn")
            self._stages.emit("composizione", STAGE_DONE)
            result["pipeline_trace"] = self._trace.get_trace(trace_id)
            result["stage_trail"] = self._stages.trail()
            self._mark_degradation(result, trace_id)
            self._remember_procedure(result)
            return result

        # ═══════════ PHASE 1: Language Understanding ═══════════
        _t_start = time.time()
        try:
            lang_result = self._run_language(query, embedding)
            self._trace.step(trace_id, "language_engine", "completed",
                             {"concepts": lang_result.get("concepts", [])[:3]})
        except Exception as e:
            self._trace.fail(trace_id, "language_engine", str(e))
            lang_result = {}
        _regions = getattr(self, "region_registry", None)
        if _regions is not None:
            _regions.activate("perception", (time.time() - _t_start) * 1000.0)

        # ═══════════ PHASE 1b: Domain Knowledge Check ═══════════
        # Runs BEFORE self-knowledge so "cosa conosci di Python?" is a
        # DOMAIN_QUERY, not a SELF_LEARNING/self-knowledge report.
        is_domain_query, domain_result = self._check_domain_knowledge(query)
        # A what-if names a concept, but asks what would follow from a change to
        # it: describing the concept is not the answer. It goes through the full
        # pipeline, where the simulation phase answers it (or abstains).
        if is_domain_query and domain_result is not None and parse_what_if(query) is not None:
            is_domain_query = False
        if is_domain_query and domain_result is not None:
            if self._cre:
                try:
                    cr = self._cre.build(
                        question=query,
                        answer=domain_result.get("answer", ""),
                        confidence=float(domain_result.get("confidence", 0.0) or 0.0),
                        doubt=1.0 - float(domain_result.get("confidence", 0.0) or 0.0),
                        structured=None,
                        evaluator_output=None,
                        engine_state={},
                        memory_state={},
                        ontology_state={},
                        identity_state={},
                        progression=None,
                        autonomy=None,
                        reasoning_output=None,
                        simulation_result=None,
                        curiosity_questions=[],
                        neuron_count=0,
                        connection_count=0,
                        concept_count=0,
                        relation_count=0,
                        reflection_result=None,
                    )
                    domain_result["response_id"] = cr.response_id
                except Exception as exc:
                    # response_id is identity decoration: the answer is intact
                    # without it, so the claim does not move.
                    self._note_component_failure(
                        "cognitive_response_builder", "domain_knowledge", exc)
            result.update(domain_result)
            self._trace.step(trace_id, "domain_knowledge", "completed",
                             {"domain": (result.get("entities") or [None])[0],
                              "mode": result.get("response_mode")})
            self._trace.end(trace_id)
            self._stages.emit("composizione", STAGE_DONE)
            # The domain path is an early exit, not a different observability
            # contract: it must publish the same trace/stage trail as the full
            # pipeline, otherwise the only path that answered looks untraced.
            result["pipeline_trace"] = self._trace.get_trace(trace_id)
            result["stage_trail"] = self._stages.trail()
            self._mark_degradation(result, trace_id)
            self._remember_procedure(result)
            return result

        # ═══════════ PHASE 1c: Self-Knowledge Check ═══════════
        is_self_query, self_response = self._check_self_knowledge(query)
        if is_self_query and self_response is not None:
            self_mode = (
                SELF_EVOLUTION_MODE
                if self_response.category == SELF_EVOLUTION
                else SELF_REFLECTION_MODE
            )
            if self._cre:
                try:
                    cr = self._cre.build(
                        question=query,
                        answer=self_response.answer,
                        confidence=float(self_response.confidence or 0.0),
                        doubt=1.0 - float(self_response.confidence or 0.0),
                        structured=None,
                        evaluator_output=None,
                        engine_state={},
                        memory_state={},
                        ontology_state={},
                        identity_state={},
                        progression=None,
                        autonomy=None,
                        reasoning_output=None,
                        simulation_result=None,
                        curiosity_questions=list(getattr(self_response, "curiosity_questions", []) or []),
                        neuron_count=0,
                        connection_count=0,
                        concept_count=0,
                        relation_count=0,
                        reflection_result=None,
                    )
                    result["response_id"] = cr.response_id
                except Exception as exc:
                    self._note_component_failure(
                        "cognitive_response_builder", "self_reflection", exc)
            result["answer"] = self_response.answer
            result["confidence"] = self_response.confidence
            result["response_mode"] = self_mode
            result["response_mode_explanation"] = "Query relativa allo stato interno del sistema"
            result["entities"] = []
            result["concepts"] = []
            result["knowledge_status"] = "self_knowledge"
            result["source_trace"] = [{"source": "self_knowledge", "relevance": 1.0}]
            result["reasoning_path"] = ["Self-knowledge layer consultato"]
            result["reasoning_status"] = "self_knowledge"
            result["cognitive_synthesis"] = self_response.to_dict()
            result["intent"] = self_response.category
            result["curiosity_questions"] = list(self_response.curiosity_questions)
            result["confidence_breakdown"] = {
                "source": round(self_response.confidence, 4),
                "evidence": 0.0,
                "coherence": 0.0,
                "reasoning": 0.0,
                "overall": round(self_response.confidence, 4),
            }
            result["self_model_confidence"] = round(float(self_response.self_model_confidence), 3)
            result["knowledge_confidence"] = round(float(self_response.knowledge_confidence), 3)
            result["external_sources"] = int(self_response.external_sources)
            result["reasoning_required"] = bool(self_response.reasoning_required)
            result["related_concepts"] = self._self_response_concepts(self_response)
            result["self_reflection"] = {
                "mode": self_mode,
                "category": self_response.category,
                "self_model_confidence": result["self_model_confidence"],
                "knowledge_confidence": result["knowledge_confidence"],
                "external_sources": result["external_sources"],
                "reasoning_required": result["reasoning_required"],
            }
            self._trace.step(trace_id, "self_reflection", "completed",
                             {"category": self_response.category,
                              "mode": self_mode,
                              "external_layers_skipped": [
                                  "external_retrieval", "web_search",
                                  "knowledge_insufficiency_gate",
                                  "generic_reasoning"]})
            self._trace.end(trace_id)
            self._stages.emit("comprensione", STAGE_DONE, "self_knowledge")
            self._stages.emit("composizione", STAGE_DONE)
            result["pipeline_trace"] = self._trace.get_trace(trace_id)
            result["stage_trail"] = self._stages.trail()
            self._mark_degradation(result, trace_id)
            self._remember_procedure(result)
            return result

        # ═══════════ PHASE 2: Intent Classification ═══════════
        intent_result = IntentResult(intent=IntentType.GENERAL)
        try:
            if self._intent_classifier:
                intent_result = self._intent_classifier.analyze(query)
                intent_result.entities = _restore_truncated_terms(intent_result.entities, query)
                intent_result.concepts = _restore_truncated_terms(intent_result.concepts, query)
            self._trace.step(trace_id, "intent_classifier", "completed",
                             {"intent": intent_result.intent.value,
                              "entities": intent_result.entities[:3]})
        except Exception as e:
            self._trace.fail(trace_id, "intent_classifier", str(e))

        # ═══════════ PHASE 3: Query Normalization ═══════════
        normalized: Optional[NormalizedQuery] = None
        try:
            normalizer = self._normalizer or QueryNormalizer(
                ontology=self._ontology, knowledge_graph=self._kg)
            normalized = normalizer.normalize(query, intent_result)
            audit_id = self._retrieval_trace.begin(query, normalized)
            self._retrieval_trace.step(audit_id, "query_normalizer",
                                       input_data=query,
                                       output_data=f"entities={normalized.entities}, excluded={normalized.excluded_terms}",
                                       details={"entities": normalized.entities, "search_terms": normalized.search_terms})
            self._trace.step(trace_id, "query_normalizer", "completed",
                             {"entities": normalized.entities[:3],
                              "excluded": normalized.excluded_terms[:3]})
        except Exception as e:
            self._trace.fail(trace_id, "query_normalizer", str(e))

        # ═══════════ PHASE 4: Entity Resolution ═══════════
        entities: List[str] = []
        try:
            entities = self._run_entity_resolution(normalized)
            self._retrieval_trace.step(audit_id, "entity_resolution",
                                       input_data=str(normalized.entities if normalized else []),
                                       output_data=f"resolved={entities}",
                                       items_found=len(entities))
            self._trace.step(trace_id, "entity_resolution", "completed",
                             {"entities": entities[:5]})
        except Exception as e:
            self._trace.fail(trace_id, "entity_resolution", str(e))
            entities = normalized.entities if normalized else []

        _regions = getattr(self, "region_registry", None)
        if _regions is not None:
            _regions.activate("entity_recognition", (time.time() - _t_start) * 1000.0)

        # ═══════════ PHASE 5: Concept Extraction ═══════════
        try:
            concepts = self._run_concept_extraction(query, lang_result, intent_result, normalized)
            self._retrieval_trace.step(audit_id, "concept_extraction",
                                       input_data=query,
                                       output_data=f"concepts={concepts}",
                                       items_found=len(concepts))
            self._trace.step(trace_id, "concept_extraction", "completed",
                             {"concepts": concepts[:5]})
        except Exception as e:
            self._trace.fail(trace_id, "concept_extraction", str(e))
            concepts = (normalized.search_terms if normalized else [])[:20] or entities[:20]

        _regions = getattr(self, "region_registry", None)
        if _regions is not None:
            _regions.activate("semantic_learning", (time.time() - _t_start) * 1000.0)

        # ═══════════ PHASE 5.5: Semantic Query Understanding ═══════════
        # Query -> Concept Resolution -> Entity Linking. The Knowledge Graph
        # is queried exclusively on canonical resolved concepts, never on
        # the raw query string; unresolved terms become Knowledge Gaps,
        # never new concepts (query path is strictly read-only).
        try:
            resolution = self._squ.resolve(
                query=query,
                entities=entities,
                concepts=concepts,
            )
            self._last_resolution = resolution
            self._trace.step(trace_id, "semantic_query_understanding", "completed",
                             {"resolved": resolution.canonical_concepts[:5],
                              "unresolved": resolution.unresolved_terms[:5]})
        except Exception as e:
            self._trace.fail(trace_id, "semantic_query_understanding", str(e))
            resolution = None
        resolved_concepts: List[str] = (
            resolution.canonical_concepts if resolution is not None else []
        )
        unresolved_terms: List[str] = (
            list(resolution.unresolved_terms) if resolution is not None else []
        )

        self._stages.emit("comprensione", STAGE_DONE, f"concepts={len(concepts)}")

        # ═══════════ PHASE 6: Knowledge Sufficiency ═══════════
        try:
            sufficiency = self._run_sufficiency(query, embedding, concepts, normalized)
            self._retrieval_trace.step(audit_id, "knowledge_sufficiency",
                                       input_data=str(concepts[:5]),
                                       output_data=sufficiency.get("recommended_action", ""),
                                       items_found=len(sufficiency.get("candidate_knowledge_found", [])),
                                       confidence=sufficiency.get("confidence", 0),
                                       details={"knowledge_available": sufficiency.get("knowledge_available", False),
                                                "missing": sufficiency.get("missing_information", [])})
            self._trace.step(trace_id, "knowledge_sufficiency", "completed",
                             {"confidence": sufficiency.get("confidence", 0),
                              "available": sufficiency.get("knowledge_available", False)})
        except Exception as e:
            self._trace.fail(trace_id, "knowledge_sufficiency", str(e))
            sufficiency = {"knowledge_available": False, "confidence": 0.0,
                           "missing_information": []}

        # ═══════════ PHASE 7: Memory Retrieval ═══════════
        mem_items = memory_items or []
        if intent_result.requires_memory:
            try:
                mem_items = self._run_memory_retrieval(
                    embedding, entities, concepts, normalized, query=query)
                self._retrieval_trace.step(audit_id, "memory_retrieval",
                                           input_data=f"entities={entities}, concepts={concepts[:3]}",
                                           output_data=f"items={len(mem_items)}",
                                           items_found=len(mem_items))
                self._trace.step(trace_id, "memory_retrieval", "completed",
                                 {"items_found": len(mem_items)})
            except Exception as e:
                self._trace.fail(trace_id, "memory_retrieval", str(e))

        # ═══════════ PHASE 8: Knowledge Graph ═══════════
        kg_result: Dict[str, Any] = {"nodes": [], "edges": []}
        try:
            kg_result = self._run_knowledge_graph(
                entities, resolved_concepts or concepts)
            self._retrieval_trace.step(audit_id, "knowledge_graph",
                                       input_data=str((resolved_concepts or entities)[:3]),
                                       output_data=f"nodes={len(kg_result.get('nodes', []))}, edges={len(kg_result.get('edges', []))}",
                                       items_found=len(kg_result.get("nodes", [])))
            self._trace.step(trace_id, "knowledge_graph", "completed",
                             {"nodes": len(kg_result.get("nodes", [])),
                              "edges": len(kg_result.get("edges", []))})
        except Exception as e:
            self._trace.fail(trace_id, "knowledge_graph", str(e))

        self._stages.emit(
            "retrieval", STAGE_DONE,
            f"memory={len(mem_items)} nodes={len(kg_result.get('nodes', []))}")

        # ═══════════ PHASE 8.5: Causal multi-hop over extracted relations ═══════════
        causal_chain = self._run_causal_chain(query)
        if causal_chain is not None and causal_chain.status == CHAIN_COMPLETE:
            self._stages.emit("multihop", STAGE_DONE, f"hops={causal_chain.hops}")
        elif causal_chain is not None:
            self._stages.emit("multihop", STAGE_SKIPPED, "chain_incomplete")
        else:
            self._stages.emit("multihop", STAGE_SKIPPED)

        # ═══════════ PHASE 9: Knowledge Relevance Filter ═══════════
        relevance_result: Optional[RelevantKnowledgeResult] = None
        try:
            relevance_result = self._run_relevance_filter(
                query, mem_items, intent_result)
            if relevance_result and relevance_result.has_selected:
                mem_items = relevance_result.selected_items
            self._trace.step(trace_id, "knowledge_relevance_filter", "completed",
                             {"selected": len(relevance_result.selected_items if relevance_result else []),
                              "rejected": len(relevance_result.rejected_items if relevance_result else []),
                              "noise_ratio": relevance_result.noise_ratio if relevance_result else 0.0})
        except Exception as e:
            self._trace.fail(trace_id, "knowledge_relevance_filter", str(e))

        # ═══════════ PHASE 9.5: Semantic Relevance Validation ═══════════
        srv_report: Optional[RetrievalValidationReport] = None
        srv_gap: Optional[KnowledgeGap] = None
        try:
            concepts_for_srv = (normalized.search_terms if normalized else []) or concepts
            srv_report, srv_gap = self._run_semantic_relevance_validation(
                query=query,
                resolved_concepts=concepts_for_srv,
                retrieved_chunks=mem_items,
            )
            if srv_report:
                self._srv_report = srv_report
                self._srv_gap = srv_gap
                validated = self._map_validated_chunks(mem_items, srv_report)
                if validated:
                    mem_items = validated
                elif srv_report.validated_documents:
                    mem_items = srv_report.validated_documents
                elif srv_report.rejected_documents:
                    mem_items = []
            self._trace.step(trace_id, "semantic_relevance_validation", "completed",
                             {"accepted": len(srv_report.validated_documents) if srv_report else 0,
                              "rejected": len(srv_report.rejected_documents) if srv_report else 0,
                              "avg_score": srv_report.average_score if srv_report else 0.0,
                              "action": srv_report.recommended_action if srv_report else "unknown"})
        except Exception as e:
            self._trace.fail(trace_id, "semantic_relevance_validation", str(e))

        _regions = getattr(self, "region_registry", None)
        if _regions is not None:
            _regions.activate("validation", (time.time() - _t_start) * 1000.0)

        # ═══════════ PHASE 10: Knowledge Grounding ═══════════
        grounding_result: Optional[GroundingResult] = None
        try:
            grounding_result = self._run_knowledge_grounding(
                query, mem_items)
            if grounding_result and grounding_result.has_accepted:
                mem_items = grounding_result.accepted_items
            self._trace.step(trace_id, "knowledge_grounding", "completed",
                             {"accepted": len(grounding_result.accepted_items if grounding_result else []),
                              "rejected": len(grounding_result.rejected_items if grounding_result else []),
                              "hallucination_risk": grounding_result.hallucination_risk if grounding_result else 0.0})
        except Exception as e:
            self._trace.fail(trace_id, "knowledge_grounding", str(e))

        self._stages.emit("verifica", STAGE_DONE, f"accepted={len(mem_items)}")

        # ═══════════ PHASE 11: Causal Reasoning ═══════════
        causal_trace: Optional[CausalReasoningTrace] = None
        is_causal = (intent_result.intent == IntentType.CAUSAL_REASONING
                     or self._causal_engine.is_causal_query(query))
        if is_causal:
            try:
                causal_entities = entities if isinstance(entities, list) else []
                causal_trace = self._run_causal_reasoning(
                    query=query, mem_items=mem_items,
                    entities=causal_entities,
                    grounding_result=grounding_result,
                )
                self._trace.step(trace_id, "causal_reasoning",
                                 causal_trace.status,
                                 {"domain": causal_trace.domain,
                                  "confidence": causal_trace.confidence,
                                  "chain_depth": len(causal_trace.causal_chain),
                                  "verification": causal_trace.verification.value})
            except Exception as e:
                self._trace.fail(trace_id, "causal_reasoning", str(e))

        # ═══════════ PHASE 12: Reasoning / Simulation ═══════════
        reasoning_output = None
        reasoning_path: List[str] = []
        reasoning_status = "NOT_REQUIRED"
        _reasoning_confidence = 0.0
        cognitive_reasoning: Dict[str, Any] = {}
        domain = _plan_context_key(query, concepts, resolved_concepts, kg_result)
        plan = self._reasoning_plan(domain)
        result["reasoning_plan"] = plan

        if intent_result.requires_reasoning and (
            sufficiency.get("knowledge_available", False)
            or bool(kg_result.get("nodes"))
            or bool(resolved_concepts)
        ):
            try:
                reasoning_output, reasoning_path, plan = self._run_reasoning(
                    query, embedding, concepts, mem_items, kg_result,
                    resolved_concepts=resolved_concepts)
                result["reasoning_plan"] = plan
                _regions = getattr(self, "region_registry", None)
                if _regions is not None:
                    _regions.activate("reasoning", (time.time() - _t_start) * 1000.0)
                conclusion = ""
                if reasoning_output is not None:
                    conclusion = str(getattr(reasoning_output, 'conclusion', '') or '')
                if conclusion and len(conclusion.strip()) > 10:
                    reasoning_status = "completed"
                    _reasoning_confidence = _produced_confidence(reasoning_output, 0.7)
                else:
                    reasoning_status = "no_output"
                    _reasoning_confidence = 0.0
                cognitive_reasoning = self._build_cognitive_reasoning(
                    query=query,
                    resolved_concepts=resolved_concepts,
                    unresolved_terms=unresolved_terms,
                    kg_result=kg_result,
                    reasoning_output=reasoning_output,
                    reasoning_status=reasoning_status,
                )
                self._trace.step(trace_id, "reasoning", reasoning_status,
                                 {"path_length": len(reasoning_path)})
            except Exception as e:
                reasoning_status = "failed"
                self._trace.fail(trace_id, "reasoning", str(e))
        else:
            reason = (f"intent={intent_result.intent.value}"
                      if not intent_result.requires_reasoning
                      else "insufficient_knowledge")
            reasoning_status = "NOT_REQUIRED"
            cognitive_reasoning = self._build_cognitive_reasoning(
                query=query,
                resolved_concepts=resolved_concepts,
                unresolved_terms=unresolved_terms,
                kg_result=kg_result,
                reasoning_output=None,
                reasoning_status=reasoning_status,
            )
            self._trace.step(trace_id, "reasoning", "skipped",
                             {"reason": reason})

        # ═══════════ PHASE 13: Simulation ═══════════
        simulation_result = None
        if intent_result.requires_simulation:
            try:
                simulation_result = self._run_simulation(query, embedding)
                self._trace.step(trace_id, "simulation", "completed",
                                 {"result": str(simulation_result)[:100] if simulation_result else "none"})
            except Exception as e:
                self._trace.fail(trace_id, "simulation", str(e))
        what_if = self._run_what_if(query, simulation_result)
        if what_if is not None:
            self._trace.step(trace_id, "what_if", what_if.status,
                             {"subject": what_if.subject, "consequences": len(what_if.consequences)})

        # ═══════════ PHASE 14: Answer Planning ═══════════
        answer, confidence, doubt = self._build_answer(
            query, embedding, concepts, entities, mem_items, reasoning_output,
            sufficiency, lang_result, kg_result, question_type, intent_result, normalized,
            resolved_concepts=resolved_concepts,
            unresolved_terms=unresolved_terms,
        )

        query_id = f"q_{trace_id}"
        self._maybe_explore_alternative(
            query=query,
            query_id=query_id,
            reasoning_output=reasoning_output,
            plan=plan,
            confidence=confidence,
            doubt=doubt,
            concepts=concepts,
            mem_items=mem_items,
            kg_result=kg_result,
        )

        # ═══════════ PHASE 14: Reflection ═══════════
        reflection_result = {}
        try:
            reflection_result = self._run_reflection(
                query, embedding, answer, confidence, doubt,
                reasoning_output, mem_items, sufficiency)
            allowed = reflection_result.get("answer_allowed", True)
            self._trace.step(trace_id, "reflection", "completed",
                             {"approved": allowed,
                              "state": reflection_result.get("knowledge_state", "unknown")})
        except Exception as e:
            self._trace.fail(trace_id, "reflection", str(e))
            reflection_result = {"answer_allowed": True,
                                 "knowledge_state": "unknown",
                                 "warnings": []}

        # ═══════════ Final response assembly ═══════════
        k_status = self._compute_knowledge_status(
            sufficiency, mem_items, confidence, reflection_result)

        # ── NEW: Consensus Layer ──
        consensus_result = self._consensus_layer.evaluate(
            activated_neuron_ids=getattr(self._engine, '_last_activated_ids', []),
            engine=self._engine,
            query_embedding=embedding,
        )

        # ── NEW: Knowledge Fusion ──
        kg_nodes = kg_result.get("nodes", []) if kg_result else []
        kg_edges = kg_result.get("edges", []) if kg_result else []
        fused_knowledge = self._knowledge_fusion.fuse(
            query_embedding=embedding,
            memory_items=mem_items,
            kg_nodes=kg_nodes,
            kg_edges=kg_edges,
            reasoning_output=reasoning_output,
            grounded_items=grounding_result.accepted_items if grounding_result and grounding_result.has_accepted else None,
            concepts=concepts,
        )

        # ── NEW: Multi-factor confidence via ConfidenceEngine ──
        start_time = time.time() - (float(result.get("response_latency", 0)) / 1000.0
                                     if "response_latency" in result else 0.0)
        activated_ids = getattr(self._engine, '_last_activated_ids', [])

        # ── Knowledge Availability Gate ──
        gate_result = self._knowledge_gate.evaluate(
            memory_items=mem_items,
            is_self_query=is_self_query,
            self_knowledge_response=self_response,
            reasoning_available=reasoning_output is not None,
        )

        # ── NEW: KG-aware gate adapter ──
        # Consolidated Knowledge Graph nodes are evidence: a response
        # grounded on resolved graph nodes must not be capped at the
        # no-evidence ceiling (coverage ≠ certainty, but KG support
        # raises the ceiling like a documentary source).
        if (kg_nodes and not gate_result.has_evidence
                and getattr(gate_result, "source_type", None) is not None
                and gate_result.source_type.value == "none"):
            gate_result = GateResult(
                has_evidence=True,
                has_self_knowledge=False,
                source_type=KnowledgeSource.MEMORY,
                memory_item_count=gate_result.memory_item_count,
                confidence_ceiling=0.65,
                skip_external_memory=False,
                reasoning=(
                    f"Knowledge Graph support ({len(kg_nodes)} node(s) resolved): "
                    "consolidated evidence available, ceiling raised"
                ),
            )

        # ── Degradation ceiling (fail-open, but loud) ──
        # The pipeline keeps answering when a phase explodes. Before this
        # contract it did so while computing confidence as if that phase had
        # produced its output, so a degraded answer could be labelled
        # medium/high. A failed evidence phase now tightens the gate ceiling
        # itself: everything downstream (breakdown, consensus boost, mode
        # selection) inherits the cap instead of disagreeing with it.
        degraded_phases = failed_pipeline_phases(self._trace.get_trace(trace_id))
        degradation_cap = degradation_confidence_cap(degraded_phases)
        if degradation_cap < gate_result.confidence_ceiling:
            gate_result.confidence_ceiling = degradation_cap

        breakdown = self._confidence_engine.compute(
            query_embedding=embedding,
            memory_items=mem_items,
            activated_neuron_ids=activated_ids,
            engine=self._engine,
            kg_nodes=kg_nodes,
            concepts=concepts,
            resolved_concepts=resolved_concepts,
            reasoning_output=reasoning_output,
            sufficiency=sufficiency,
            knowledge_status=k_status,
            confidence_ceiling=gate_result.confidence_ceiling,
            # REASONING is a recognized gate knowledge source (ceiling 0.45):
            # a pure deductive chain must not be drowned by the no-knowledge
            # cap (0.15). The gate's own reasoning already decided availability.
            knowledge_available=(
                gate_result.has_evidence
                or is_self_query
                or gate_result.source_type == KnowledgeSource.REASONING
            ),
        )

        # ── KG-backed coherence adapter (extracted, pure & testable) ──
        # When the response is grounded on consolidated Knowledge Graph
        # nodes with no episodic memory items, the confidence must be
        # coherent with KG coverage. Only raises the floor; never above
        # what the gate ceiling already allowed.
        breakdown = kg_backed_coherence_floor(
            breakdown, kg_nodes, mem_items,
            self._confidence_engine._geometric_combine)

        # Apply consensus boost
        breakdown.overall = float(np.clip(
            breakdown.overall + consensus_result.confidence_boost, 0.01, 0.99
        ))

        # Re-enforce confidence ceiling after boost (consensus must not bypass the gate)
        breakdown.overall = min(breakdown.overall, gate_result.confidence_ceiling)
        breakdown.overall = float(np.clip(breakdown.overall, 0.01, 0.99))

        # ── Single confidence aggregation point ──
        # Every contribution is folded into the breakdown BEFORE the mode is
        # selected, so the mode and the published breakdown describe the same
        # numbers. Before this, the supplemental components were merged after
        # the decision and the payload could narrate a breakdown the selector
        # never saw.
        supplemental = {}
        try:
            supplemental = self._compute_confidence_breakdown(
                sufficiency, mem_items, reasoning_output, lang_result,
                reasoning_status,
            )
            breakdown.component_scores.update(supplemental)
        except Exception as e:
            # The engine's breakdown stays authoritative; only the extra
            # components are missing from the payload.
            self._note_component_failure(
                "confidence_breakdown", "confidence", e, fallback_used=True)

        # ── NEW: Dynamic thresholds ──
        _dynamic_thresh = self._dynamic_thresholds.get_thresholds(
            n_sources=len(mem_items),
            retrieval_quality=breakdown.retrieval_quality,
            domain_complexity=intent_result.complexity if intent_result else 0.5,
            question_novelty=breakdown.novelty_factor,
        )

        # ── NEW: Response Mode selection ──
        mode_result = self._response_mode_selector.select(
            breakdown=breakdown,
            memory_items=mem_items,
            reasoning_output=reasoning_output,
            has_knowledge=sufficiency.get("knowledge_available", False),
        )
        self._dynamic_thresholds.record_interaction(breakdown.overall)

        # ── OLD: "insufficient knowledge" override → REPLACED ──
        # Previously: if no knowledge + no mem_items → force "unable to process"
        # Now: ResponseMode handles all cases gracefully
        # Only override if TRULY nothing exists (no memory, no KG, no reasoning)
        if (not sufficiency.get("knowledge_available", False)
                and not mem_items
                and not reasoning_output
                and breakdown.overall < 0.05):
            if not answer or len(answer) < 20:
                missing = self._get_meaningful_missing(sufficiency, entities, concepts)
                answer = self._build_graceful_no_knowledge_answer(
                    missing, entities, mode_result, query=query)
                k_status = "observation"
                confidence = breakdown.overall
                doubt = 1.0 - confidence

        # Even in NO_KNOWLEDGE mode, never answer from raw document chunks:
        # the Knowledge Graph is the only knowledge source (spec section 9).
        if (not answer or len(answer) < 20) and mode_result.mode == ResponseMode.NO_KNOWLEDGE:
            if fused_knowledge.fused_answer_fragments:
                answer = self._build_from_fragments(fused_knowledge, mode_result)
            else:
                topic = self._infer_topic(query) if not (entities or concepts) else \
                    _abstention_topic(query, entities, concepts)
                missing = self._get_meaningful_missing(sufficiency, entities, concepts)
                # Segnali parziali: memoria o candidati in attesa di validazione
                # → stato "preliminare", non "nessuna conoscenza".
                partial_signals = bool(mem_items)
                if topic:
                    answer = self._build_clean_insufficient_answer(
                        [topic], [topic], partial_signals=partial_signals, query=query)
                elif missing:
                    answer = self._build_clean_insufficient_answer(
                        missing, entities, partial_signals=partial_signals, query=query)
                else:
                    answer = self._build_graceful_no_knowledge_answer(
                        [], entities, mode_result, query=query)

        # Override confidence/doubt with new breakdown
        confidence = breakdown.overall
        doubt = 1.0 - confidence
        self._stages.emit("confidenza", STAGE_DONE)

        cb = breakdown.to_dict()
        if supplemental:
            cb.update(supplemental)

        # ── Evidence (documentary) vs Context (consultation) ──
        evidence_list = self._build_documentary_evidence(
            resolved_concepts, kg_result)
        context_list = self._build_consultation_context(
            mem_items, query, normalized)

        # An answer that abstains cannot carry a high or medium confidence
        # mode: "Non lo so" labelled high_confidence 0.72 contradicts itself.
        # The score measured the retrieved memory, not the answer given.
        response_mode = mode_result.mode.value
        mode_explanation = mode_result.explanation
        # Nor can one that reports a neighbour of the thing it was asked to define.
        neighbour = definition_term(query) and str(answer or "").startswith(
            RESOLUTION_NOT_NAMED_NOTE.split("«")[0])
        if ((str(answer or "").startswith(ABSTENTION_LEAD) or neighbour)
                and mode_result.mode in (ResponseMode.HIGH_CONFIDENCE,
                                         ResponseMode.MEDIUM_CONFIDENCE)):
            response_mode = ResponseMode.LOW_CONFIDENCE.value
            mode_explanation = (
                "Risposta di astensione: la memoria recuperata non contiene "
                "conoscenza consolidata pertinente alla domanda.")
            confidence = min(confidence, ABSTENTION_CONFIDENCE_CAP)
            doubt = 1.0 - confidence

        result.update({
            "answer": answer,
            "confidence_breakdown": cb,
            "confidence": round(confidence, 4),
            "doubt": round(doubt, 4),
            "knowledge_status": k_status,
            "response_mode": response_mode,
            "response_mode_explanation": mode_explanation,
            "consensus": consensus_result.to_dict(),
            "fused_knowledge": fused_knowledge.to_dict(),
            "source_trace": self._build_source_trace(mem_items, query_plan=normalized.query_plan if normalized else None),
            "evidence": evidence_list,
            "context": context_list,
            "reasoning_path": reasoning_path,
            "reasoning_status": reasoning_status,
            "reasoning_conclusion": (
                str(getattr(reasoning_output, 'conclusion', ''))[:300]
                if reasoning_output is not None else None
            ),
            "cognitive_reasoning": cognitive_reasoning,
            "resolved_concepts": resolved_concepts,
            "unresolved_terms": unresolved_terms,
            "related_concepts": resolved_concepts or [c for c in (normalized.concepts if normalized else concepts)
                                                       if str(c).lower() not in _LINGUISTIC_OPERATORS][:10],
            "entities": entities[:5],
            "abstention_topic": _abstention_topic(query, entities, concepts),
            "uncertainties": sufficiency.get("missing_information", []) + reflection_result.get("warnings", []),
            "intent": intent_result.intent.value if intent_result else "GENERAL",
            "complexity": intent_result.complexity if intent_result else 0.0,
            "relevance_filter": relevance_result.to_dict() if relevance_result else None,
            "semantic_relevance_validation": srv_report.to_dict() if srv_report else None,
            "knowledge_gap": srv_gap.to_dict() if srv_gap else None,
            "knowledge_grounding": grounding_result.to_dict() if grounding_result else None,
            "causal_reasoning": causal_trace.to_dict() if causal_trace else None,
        })

        # ── KG provenance canonicalization (P1 contract): the /ask main
        # ── pipeline answers domain_knowledge queries through the answer
        # ── builders; attach the canonical KG provenance so the envelope
        # ── exposes the same real external_sources / provenance as the
        # ── early-return domain branch.
        if result.get("response_mode") == "domain_knowledge" or any(
            isinstance(ev, dict) and ev.get("memory") == "knowledge_graph"
            for ev in evidence_list
        ):
            self._attach_kg_provenance(result, resolved_concepts, query)

        # ── NEW: Explainability ──
        knowledge_gaps = []
        if srv_gap:
            knowledge_gaps.append(srv_gap.reason if hasattr(srv_gap, 'reason') else str(srv_gap))
        knowledge_gaps.extend(sufficiency.get("missing_information", []))

        # ── Normalize knowledge gaps ──
        normalized_gaps = self._cognitive_normalizer.normalize_for_gap_detection(
            query, available_concepts=concepts,
        )
        for gap in normalized_gaps:
            if gap not in knowledge_gaps and len(gap) > 3:
                knowledge_gaps.append(gap)

        explanation_meta = self._explainability.build(
            breakdown=breakdown,
            mode_result=mode_result,
            memory_items=mem_items,
            reasoning_output=reasoning_output,
            knowledge_gaps=knowledge_gaps,
            start_time=start_time,
        )
        result["explanation"] = explanation_meta.to_dict()

        # ── CognitiveResponseBuilder (evidence → inference → narrative) ──
        # Evidence gate: the narrative may replace the router answer only
        # when it is grounded on consolidated evidence (validated documents,
        # KG nodes, consolidated knowledge). Temporary/learning signals
        # (hypotheses, patterns, ephemeral memory) never become the visible
        # answer, and never appear in the narrative's evidence.
        consolidated_items = self._consolidated_evidence_items(mem_items)
        try:
            cognitive_synthesis = self._response_builder.build(
                query=query,
                embedding=embedding,
                memory_items=consolidated_items,
                raw_answer=answer,
                reasoning_output=reasoning_output,
                kg_result=kg_result,
                entities=entities,
                concepts=concepts,
                consensus_result=consensus_result,
                fused_knowledge=fused_knowledge,
                confidence_breakdown=breakdown,
                response_mode_result=mode_result,
                causal_reasoning=causal_trace,
                activated_neuron_ids=getattr(self._engine, '_last_activated_ids', []),
                engine=self._engine,
                sufficiency=sufficiency,
                language_analysis=lang_result,
            )
            # Replace raw answer with cognitive narrative — only when the
            # narrative is evidence-grounded (consolidated sources only:
            # hypotheses/patterns/ephemeral memory never produce a
            # narrative, and never appear in its evidence). A narrative
            # whose evidence synthesis was emptied (e.g. the pertinence
            # ranking rejected every item) reports zero evidence and must
            # NOT discard an already-meaningful reasoning-based answer:
            # deferring to an "no pertinent info" response would replace a
            # real conclusion with a fabricated denial.
            if (cognitive_synthesis.narrative and len(cognitive_synthesis.narrative) > 15
                    and consolidated_items
                    and cognitive_synthesis.evidence_count > 0
                    # Loosely related passages never turn "Non lo so" into a
                    # "Conclusione principale": one must be about the topic.
                    # Asked what a thing is, only a definition of it will do.
                    and (defines(definition_term(query), cognitive_synthesis.narrative)
                         if definition_term(query) else
                         not str(answer or "").startswith(ABSTENTION_LEAD) and not mechanism_term(query)
                         or passage_is_about(query, cognitive_synthesis.narrative))):
                answer = cognitive_synthesis.narrative
                result["answer"] = answer
            result["cognitive_synthesis"] = cognitive_synthesis.to_dict()
        except Exception as e:
            self._note_component_failure(
                "cognitive_response_builder", "composizione", e, fallback_used=True)

        if causal_chain is not None:
            answer, confidence = self._apply_causal_chain(
                causal_chain, result, answer, confidence, query)
            doubt = 1.0 - confidence
        if what_if is not None:
            answer, confidence = self._apply_what_if(what_if, result, query, confidence)
            doubt = 1.0 - confidence

        if (_WHY.match(query) and what_if is None and not explains(query, str(answer or ""))
                and (causal_chain is None or causal_chain.status != CHAIN_COMPLETE)):
            # Facts recomposed around the topic do not say why.
            answer = self._no_explanation(causal_chain)
            confidence = min(confidence, ABSTENTION_CONFIDENCE_CAP)
            doubt = 1.0 - confidence
            result.update(answer=answer, confidence=round(confidence, 4), doubt=round(doubt, 4),
                          response_mode=ResponseMode.LOW_CONFIDENCE.value)

        if (_HOW_TO.match(query) and what_if is None and not str(answer or "").startswith(ABSTENTION_LEAD)
                and unanswered_words(query, "", str(answer or ""))):
            answer = f"{ABSTENTION_LEAD} Nelle fonti che ho letto non trovo come si fa."
            confidence = min(confidence, ABSTENTION_CONFIDENCE_CAP)
            doubt = 1.0 - confidence
            result.update(answer=answer, confidence=round(confidence, 4), doubt=round(doubt, 4),
                          response_mode=ResponseMode.LOW_CONFIDENCE.value)

        if (mechanism_term(query) and what_if is None and not str(answer or "").startswith(ABSTENTION_LEAD)
                and not (passage_is_about(query, str(answer or ""))
                         and all(w in answer.lower() for w in mechanism_term(query).lower().split() if len(w) > 3))):
            # "Elettronica richiede …" does not say how the "posta elettronica" works.
            answer = f"{ABSTENTION_LEAD} Nelle fonti che ho letto non trovo come funziona «{mechanism_term(query)}»."
            confidence = min(confidence, ABSTENTION_CONFIDENCE_CAP)
            doubt = 1.0 - confidence
            result.update(answer=answer, confidence=round(confidence, 4), doubt=round(doubt, 4),
                          response_mode=ResponseMode.LOW_CONFIDENCE.value)

        beside = (is_question(query) and not definition_term(query)
                  and (str(answer or "").startswith(RESOLUTION_NOT_NAMED_NOTE.split("«")[0])
                       or _speaks_of_the_kind(query, str(answer or ""))))
        if careful() and not beside:
            beside = (_beside_the_point(query, str(answer or ""), self._lead_answers)
                      or str(answer or "").startswith(RESOLUTION_NOT_NAMED_NOTE.split("«")[0])
                      and head_and_context(definition_term(query)) is not None)
        if what_if is None and not _WHY.match(query) and (beside or _is_a_loose_page(query, str(answer or ""))):
            # A page near the question is not its answer ("quanti giorni ha un anno?").
            answer = f"{ABSTENTION_LEAD} Nelle fonti che ho letto non trovo la risposta."
            confidence = min(confidence, ABSTENTION_CONFIDENCE_CAP)
            doubt = 1.0 - confidence
            result.update(answer=answer, confidence=round(confidence, 4), doubt=round(doubt, 4),
                          response_mode=ResponseMode.LOW_CONFIDENCE.value)

        # 13. Generate CognitiveResponse via CRE
        response_id = ""
        if self._cre:
            try:
                cr = self._cre.build(
                    question=query,
                    answer=answer,
                    confidence=confidence,
                    doubt=doubt,
                    structured=None,
                    evaluator_output=None,
                    engine_state={},
                    memory_state={},
                    ontology_state={},
                    identity_state={},
                    progression=None,
                    autonomy=None,
                    reasoning_output=reasoning_output,
                    simulation_result=simulation_result,
                    curiosity_questions=[],
                    neuron_count=0,
                    connection_count=0,
                    concept_count=len(concepts),
                    relation_count=0,
                    reflection_result=reflection_result,
                )
                response_id = cr.response_id
            except Exception as e:
                self._note_component_failure(
                    "cognitive_response_builder", "response_id", e, fallback_used=True)

        result["response_id"] = response_id

        # ── Degradation is part of the answer, not a log line ──
        # A caller must be able to see that the pipeline answered without one
        # of its phases, and why the confidence is capped. Absent phases never
        # appear here: the router's fail-open path is a failure of THIS
        # process, not of the knowledge.
        self._mark_degradation(result, trace_id)

        # ── NEW: Explicit certainty rationale ──
        # When memory/context coverage is high but no consolidated knowledge
        # supports the response, the low certainty must be explicitly
        # motivated instead of appearing as an unexplained "unknown".
        result["certainty_rationale"] = self._build_certainty_rationale(
            k_status=k_status,
            confidence=breakdown.overall,
            mem_items=mem_items,
            sufficiency=sufficiency,
            kg_nodes=kg_nodes,
            resolved_concepts=resolved_concepts,
        )

        # NaN-safe guard on all confidence values before returning
        for key in ("answer", "knowledge_status", "intent", "reasoning_status"):
            if key not in result:
                result[key] = "" if key in ("answer",) else "unknown"
        cb = result.get("confidence_breakdown", {})
        for k in list(cb.keys()):
            val = cb.get(k)
            if isinstance(val, dict):
                for sk in list(val.keys()):
                    val[sk] = safe_confidence(val.get(sk, 0.0))
            elif isinstance(val, (int, float)):
                cb[k] = safe_confidence(val)
        result["confidence_breakdown"] = cb

        # Ensure top-level confidence/doubt are safe. The degradation cap is
        # re-applied here because the causal-chain and what-if steps above can
        # raise confidence after mode selection; the cap was decided before
        # them and they must not bypass it.
        _conf, _doubt = apply_degradation_cap(
            float(result.get("confidence", 0.5)),
            float(result.get("doubt", 0.5)),
            degradation_cap,
        )
        result["confidence"] = safe_confidence(_conf)
        result["doubt"] = safe_confidence(_doubt)
        # The payload's breakdown must report the number the pipeline claims.
        result["confidence_breakdown"] = sync_breakdown_overall(
            result.get("confidence_breakdown"), result["confidence"]
        )

        pipeline_summary = {
            "modules_executed": len(self._trace.get_trace(trace_id).get("pipeline", []))
            if self._trace.get_trace(trace_id) else 0,
            "knowledge_available": sufficiency.get("knowledge_available", False),
            "reasoning_performed": reasoning_output is not None,
            "reasoning_status": reasoning_status,
            "reflection_approved": reflection_result.get("answer_allowed", False),
        }
        self._trace.end(trace_id, "completed", summary=pipeline_summary)
        result["pipeline_trace"] = self._trace.get_trace(trace_id)
        self._retrieval_trace.end(audit_id)
        result["audit"] = {
            "trace_id": audit_id,
            "diagnosis": self._retrieval_trace.diagnose_failure(audit_id),
        }
        _regions = getattr(self, "region_registry", None)
        if _regions is not None:
            _regions.activate("decision")
            _regions.activate("response_generation")

        # ── Knowledge Gap registration (query path is read-only) ──
        # Unresolved terms become persistent Knowledge Gaps, never concepts.
        registered_gaps: List[str] = []
        try:
            mode = result.get("response_mode", "")
            if (unresolved_terms and self._kg is not None
                    and mode not in ("self_reflection", "self_evolution", "domain_knowledge")):
                for term in unresolved_terms[:5]:
                    gap = self._gap_store.register(
                        term,
                        related_to=resolved_concepts[0] if resolved_concepts else None,
                        query=query,
                    )
                    if gap is not None:
                        registered_gaps.append(gap.gap_id)
                result["registered_knowledge_gaps"] = registered_gaps
            else:
                result["registered_knowledge_gaps"] = []
        except Exception as exc:
            # A gap that could not be registered is lost governance, not lost
            # evidence: the answer stands, the event is kept.
            self._note_component_failure(
                "knowledge_gap_registry", "composizione", exc, fallback_used=True)
            result["registered_knowledge_gaps"] = []
        self._stages.emit("composizione", STAGE_DONE)
        # Same observability contract as the early exits: the pipeline trace
        # says which modules ran, the stage trail says which stages were done or
        # skipped. Publishing only one of the two made callers branch on the
        # path instead of reading a uniform result.
        result["stage_trail"] = self._stages.trail()
        self._remember_procedure(result)
        return result

    # ── Formal protocol ──

    def _note_component_failure(self, component: str, phase: str, exc: BaseException,
                                *, fallback_used: bool = False,
                                policy: str = "warn_only") -> None:
        """Report a non-evidence component failure: loud, but not a degradation.

        A failed response id, narrative or gap registration does not change
        what the answer asserts, so it must not cap confidence. It must still
        leave a structured event, which is what this guarantees.
        """
        ctx = current_request_context()
        if ctx is not None:
            ctx.record_degradation(
                phase=phase,
                component=component,
                exception_type=type(exc).__name__,
                failure_policy=policy,
                fallback_used=fallback_used,
                confidence_impact=0.0,
                recovered=True,
                degraded=False,
            )
        log_silent_error(component, phase, exc=exc)

    def _degradation_fields(self, trace_id: str) -> Dict[str, Any]:
        """The pipeline's own failures, published on every return path.

        One formatting authority for the four early exits and the full
        pipeline: a consumer reads the same keys whichever branch answered.
        """
        failed = failed_pipeline_phases(self._trace.get_trace(trace_id))
        cap = degradation_confidence_cap(failed)
        return {
            "degraded": bool(failed),
            "degraded_phases": failed,
            "degradation_cap": cap,
            "degradation_reason": (
                "Fasi non eseguite: " + ", ".join(failed) if failed else ""
            ),
        }

    def _mark_degradation(self, result: Dict[str, Any], trace_id: str) -> None:
        """Publish degradation and, if it bounds, cap the claimed confidence.

        The cap is enforced where confidence is computed (the full pipeline).
        This helper closes the same hole on the early exits: if a phase ever
        failed before them, the payload must not advertise ``degradation_cap``
        beside a confidence above it. No-op while nothing failed.
        """
        fields = self._degradation_fields(trace_id)
        result.update(fields)
        cap = fields["degradation_cap"]
        if cap < 1.0 and "confidence" in result:
            result["confidence"], result["doubt"] = apply_degradation_cap(
                float(result["confidence"]), float(result.get("doubt", 0.0)), cap
            )
        # Publish the full 21-phase classification (executed / skipped by
        # condition / skipped for a missing dependency / failed) to the
        # request ledger, derived from the trace the router already writes.
        ctx = current_request_context()
        if ctx is not None:
            trace = self._trace.get_trace(trace_id) or {}
            steps = [s for s in (trace.get("pipeline") or []) if isinstance(s, dict)]
            for _name, _outcome in phase_outcomes(steps).items():
                ctx.record_phase(_name, _outcome)
            # Wall time per phase, derived from the timestamps the trace
            # already carries: the report asks how long each phase took, not
            # only whether it ran. A phase lasts from its own step to the next
            # one; the last lasts until the trace closed.
            _prev_ts = float(trace.get("timestamp") or 0.0)
            _prev_name = None
            for _step in steps:
                _ts = float(_step.get("timestamp") or _prev_ts)
                if _prev_name:
                    ctx.record_phase_duration(_prev_name, max(0.0, (_ts - _prev_ts) * 1000.0))
                _prev_name, _prev_ts = _step.get("module"), _ts
            if _prev_name:
                _end = _prev_ts
                if trace.get("duration") is not None:
                    _end = float(trace.get("timestamp") or _prev_ts) + float(trace["duration"])
                else:
                    _end = time.time()
                ctx.record_phase_duration(_prev_name, max(0.0, (_end - _prev_ts) * 1000.0))

    def _formal_transition(self, query: str) -> Optional[Dict[str, Any]]:
        protocol = getattr(self, "_formal_protocol", None)
        if protocol is None:
            return None
        try:
            return protocol.step(query)
        except Exception as exc:
            log_silent_error("cognitive_router", "formal_protocol", exc=exc)
            return None

    # ── Procedural memory ──

    def _remember_procedure(self, result: Dict[str, Any]) -> None:
        """Record how this answer was produced in procedural memory.

        The procedure is the sequence of stages that really ran for this kind of
        answer (one procedure per distinct sequence), and each answer is one
        execution: a success when it answered, a failure when it abstained.
        These procedures describe AEON's own way of answering; retrieval for
        domain answers skips them (``ANSWER_PROCEDURE_CATEGORY``).
        """
        memory = getattr(self, "_procedural_memory", None)
        if memory is None or not hasattr(memory, "add_procedure"):
            return
        try:
            trail = self._stages.trail()
            if not trail:
                return
            mode = str(result.get("response_mode") or "unknown")
            ran = [stage for stage, status in trail if status == STAGE_DONE]
            name = f"rispondere ({mode}): " + " → ".join(ran)
            steps = [{"description": f"{stage} ({status})", "order": i}
                     for i, (stage, status) in enumerate(trail)]
            pid = memory.add_procedure(
                name=name,
                description=f"Stadi eseguiti per una risposta '{mode}'",
                category=ANSWER_PROCEDURE_CATEGORY,
                steps=steps,
                tags=["answer", mode],
                source="cognitive_router",
            )
            answered = mode not in (ResponseMode.NO_KNOWLEDGE.value, ResponseMode.LOW_CONFIDENCE.value)
            memory.record_execution(pid, success=answered, steps_completed=len(ran),
                                    context={"response_mode": mode})
        except Exception as exc:
            log_silent_error("cognitive_router", "procedural_memory", exc=exc)

    # ── Causal multi-hop ──

    @staticmethod
    def _no_explanation(chain: Optional[ChainResult]) -> str:
        if chain is not None:  # what is missing, without the facts that do not explain it
            return chain.answer().split("\n\nRelazioni note su")[0]
        return f"{ABSTENTION_LEAD} Nelle fonti che ho letto non trovo una spiegazione."

    def _run_causal_chain(self, query: str) -> Optional[ChainResult]:
        try:
            return build_causal_chain(query, self._kg)
        except Exception as exc:
            log_silent_error("cognitive_router", "causal_chain", exc=exc)
            return None

    def _run_what_if(self, query: str, simulation_result: Any) -> Optional[WhatIfResult]:
        try:
            return build_what_if(query, self._kg, simulation_result)
        except Exception as exc:
            log_silent_error("cognitive_router", "what_if", exc=exc)
            return None

    def _apply_what_if(self, what_if: WhatIfResult, result: Dict[str, Any],
                       query: str, confidence: float) -> Tuple[str, float]:
        """State the simulated consequences as the answer, or abstain.

        The memory simulator's reading is attached as data; the graph walk alone
        decides what is said, with the strength of its weakest step.
        """
        result["answer"] = what_if.answer()
        result["what_if"] = what_if.to_dict()
        result["resolved_concepts"] = [what_if.subject]
        if what_if.status != WHAT_IF_COMPLETE:
            result["response_mode"] = ResponseMode.NO_KNOWLEDGE.value
            confidence = min(confidence, 0.2)
        else:
            steps = [" → ".join(s.sentence() for s in c.steps) for c in what_if.consequences]
            result["response_mode"] = DOMAIN_KNOWLEDGE_MODE
            result["response_mode_explanation"] = "Simulazione sulle relazioni causali estratte dal grafo"
            result["knowledge_status"] = "domain_knowledge"
            result["reasoning_path"] = [
                f"what_if[{i}]: {s}" for i, s in enumerate(steps, start=1)
            ] + list(result.get("reasoning_path") or [])
            result["source_trace"] = [{"source": "knowledge_graph", "relevance": 1.0}]
            result["evidence"] = self._build_documentary_evidence([what_if.subject], None)
            self._attach_kg_provenance(result, [what_if.subject], query)
            confidence = what_if.confidence() or confidence
        result["confidence"] = round(confidence, 4)
        result["doubt"] = round(1.0 - confidence, 4)
        return result["answer"], confidence

    def _apply_causal_chain(self, chain: ChainResult, result: Dict[str, Any],
                            answer: str, confidence: float,
                            query: str) -> Tuple[str, float]:
        """State the chain as the answer. Returns ``(answer, confidence)``.

        A complete chain answers from the graph, with the strength of its weakest
        step. An incomplete one replaces the answer only when that answer does not
        already address the property, so a real conclusion is never discarded;
        the reasoning that ran for this question is untouched either way.
        """
        if chain.status != CHAIN_COMPLETE:
            words = re.findall(r"[a-zà-ù]+", chain.property_text.lower())
            current = set(re.findall(r"[a-zà-ù]+", str(answer).lower()))
            if any(w in current for w in words if w not in _NON_SEMANTIC_TOKENS):
                return answer, confidence
            if result.get("response_mode") == ResponseMode.NO_KNOWLEDGE.value:
                result["response_mode"] = ResponseMode.LOW_CONFIDENCE.value
            result["answer"] = chain.answer()
            result["causal_chain"] = {"status": chain.status, "hops": 0}
            return result["answer"], confidence

        steps = [step.sentence() for step in chain.steps]
        result["answer"] = chain.answer()
        result["causal_chain"] = {"status": chain.status, "hops": chain.hops, "steps": steps}
        result["response_mode"] = DOMAIN_KNOWLEDGE_MODE
        result["response_mode_explanation"] = "Catena di relazioni con evidenza estratta dal grafo"
        result["knowledge_status"] = "domain_knowledge"
        result["reasoning_path"] = [
            f"causal_chain[{i}]: {s}" for i, s in enumerate(steps, start=1)
        ] + list(result.get("reasoning_path") or [])
        result["source_trace"] = [{"source": "knowledge_graph", "relevance": 1.0}]
        result["resolved_concepts"] = [chain.subject]
        result["evidence"] = self._build_documentary_evidence([chain.subject], None)
        self._attach_kg_provenance(result, [chain.subject], query)
        confidence = chain.confidence() or confidence
        result["confidence"] = round(confidence, 4)
        result["doubt"] = round(1.0 - confidence, 4)
        return result["answer"], confidence

    # ── Pipeline steps ──

    @staticmethod
    def _self_response_concepts(self_response: Any) -> List[str]:
        """Extract real concept labels from a self-knowledge response so the
        response composer can render them without any internal ID."""
        labels: List[str] = []
        try:
            cs = getattr(self_response, "to_dict", lambda: {})()
            for obj in (cs.get("memory_objects", {}) or {}).values():
                for item in (obj.get("items") or [])[:12]:
                    label = str(item.get("label", ""))
                    if label and label not in labels:
                        labels.append(label)
            ks = (cs.get("state_snapshot", {}) or {}).get("knowledge_summary", {})
            for c in (ks.get("new_concepts") or [])[:12]:
                label = str(c.get("label", ""))
                if label and label not in labels:
                    labels.append(label)
        except Exception as e:
            log_silent_error("cognitive_router.self_labels", "pipeline", exc=e)
        return labels[:12]

    def _conversational_result(self, turn: "conversational_turns.Turn") -> Dict[str, Any]:
        """Fields of a reply to a chat turn: no retrieval and no reasoning ran."""
        nodes = edges = 0
        if self._kg is not None:
            nodes = len(getattr(self._kg, "nodes", None) or ())
            edges = len(getattr(self._kg, "edges", None) or ())
        is_self = turn.kind in conversational_turns.SELF_KINDS
        return {
            "answer": (conversational_turns.inventory_reply(self._kg, turn.argument)
                       if turn.kind == conversational_turns.INVENTORY
                       else conversational_turns.compose_reply(turn, nodes, edges)),
            "confidence": 1.0,
            "response_mode": "self_reflection" if is_self else "conversational",
            "response_mode_explanation": "Turno di conversazione, nessuna conoscenza consultata",
            "entities": [],
            "concepts": [],
            "knowledge_status": "conversational",
            "reasoning_path": ["Turno di conversazione riconosciuto"],
            "reasoning_status": "NOT_REQUIRED",
            "intent": turn.kind,
            "curiosity_questions": [],
            "external_sources": 0,
            "reasoning_required": False,
            # Producer declaration, read by the synthesis orchestrator: this
            # reply consulted nothing (same contract as the KG provenance).
            "provenance": {"origin": CONVERSATIONAL_ORIGIN, "kind": turn.kind},
        }

    def _check_self_knowledge(self, query: str) -> tuple:
        """Check if the query is about AEON's own state."""
        try:
            category = self._self_knowledge.classify_self_query(query)
            if category is None:
                return False, None

            # Build runtime_state from available subsystems (_runtime_state doesn't exist)
            runtime_state = {"phase": "cold", "uptime_seconds": 0, "sleep_mode": "active"}

            if self._engine:
                total_neurons = len(self._engine.neurons)
                active = getattr(self._engine, '_last_activated_ids', [])
                n_connections = sum(
                    len(n.connections) for n in self._engine.neurons.values()
                    if hasattr(n, 'connections')
                )
                runtime_state["neurons"] = {
                    "total": total_neurons,
                    "active": len(active),
                    "sleeping": max(0, total_neurons - len(active)),
                }
                runtime_state["network"] = {"total": n_connections}
                runtime_state["vocab"] = {"size": len(getattr(self._engine, 'vocab', {}))}
                runtime_state["language"] = {"vocab_size": len(getattr(self._engine, 'vocab', {}))}
                runtime_state["concepts"] = {
                    "total": len(getattr(self._engine, 'vocab', {})),
                    "evolved": 0,
                    "emergent": 0,
                }

            if self._memory:
                mem_count = 0
                if hasattr(self._memory, 'ephemeral') and hasattr(self._memory.ephemeral, 'items'):
                    if isinstance(self._memory.ephemeral.items, list):
                        mem_count += len(self._memory.ephemeral.items)
                if hasattr(self._memory, 'consolidated') and hasattr(self._memory.consolidated, 'items'):
                    if isinstance(self._memory.consolidated.items, dict):
                        mem_count += len(self._memory.consolidated.items)
                if mem_count > 0:
                    runtime_state["concepts"] = {
                        "total": runtime_state.get("concepts", {}).get("total", 0) + mem_count,
                        "evolved": min(mem_count, runtime_state.get("concepts", {}).get("evolved", 0) + mem_count // 2),
                        "emergent": mem_count // 4,
                    }

            if self._kg:
                try:
                    kg_nodes = len(self._kg.nodes) if hasattr(self._kg, 'nodes') else 0
                except TypeError:
                    kg_nodes = 0
                if kg_nodes > 0:
                    runtime_state["knowledge_graph"] = {"nodes": kg_nodes}

            observatory_state = None
            meta_network_state = None
            self_model_state = None
            meta_cognitive_state = None

            response = self._self_knowledge.answer(
                query=query,
                runtime_state=runtime_state,
                observatory_state=observatory_state,
                meta_network_state=meta_network_state,
                self_model_state=self_model_state,
                meta_cognitive_state=meta_cognitive_state,
            )

            if response is not None:
                return True, response
            return False, None
        except Exception as e:
            log_silent_error("cognitive_router.self_knowledge_answer", "pipeline", exc=e)
            return False, None

    # ── Domain Knowledge Check (before self-knowledge, DOMAIN_QUERY wins) ──

    def _has_validated_knowledge(self, domain: str, profile) -> bool:
        """KnowledgeState Gate (FASE 3): un KnowledgeObject nasce solo se esiste
        conoscenza acquisita/verificata (KG verified + provenance), mai dalla
        sola familiarità/memoria non validata.

        Read-only: usa KnowledgeStateBuilder (adapter) e non scrive nulla.
        """
        try:
            state = self._build_knowledge_state(domain, profile)
            return state.acquisition > 0 or state.consolidation > 0
        except Exception as e:
            # Fail-open only for genuine infra errors; the default path of the
            # caller keeps building the report/answer, but no KnowledgeObject
            # is created unless this method explicitly returns True.
            log_silent_error("cognitive_router.knowledge_gate", "pipeline", exc=e)
            return False

    def _build_knowledge_state(self, domain: str, profile):
        """Build a read-only KnowledgeState for a domain (adapter).

        Used only to distinguish the user-facing response across the three
        acquisition states (no knowledge / acquired-not-validated / verified).
        Never writes, never lowers any gate, never uses profile.consolidation
        as proof of verified knowledge.
        """
        try:
            from core.knowledge_state import KnowledgeStateBuilder

            return KnowledgeStateBuilder.build(
                domain,
                profile=profile,
                candidate_store=None,
                knowledge_graph=self._kg,
            )
        except Exception:
            return None

    def _domain_diagnostic_answer(self, view) -> str:
        """Render a user-facing diagnostic from a KnowledgeView (read-only).

        All read consumers of domain knowledge must go through this single
        source of truth. The message reflects exactly one status per domain
        (UNKNOWN → CONSOLIDATED) and is generated from the current status:
          - SEMANTIC_SIGNAL   -> riconosco il concetto, nessuna conoscenza
          - CANDIDATE_AVAILABLE -> candidati non ancora validati
          - VALIDATED         -> fatti validati in attesa del KG
          - ACQUIRED          -> conoscenza acquisita (non consolidata)
          - CONSOLIDATED      -> conoscenza consolidata nel KG
        Never reads profile.consolidation / object.consolidation.
        """
        try:
            s = view.status_value
            name = view.domain or "questo dominio"
            signal_present = "presente" if (view.signal_count or 0) > 0 else "assente"
            def pct(x):
                return f"{int(round(float(x) * 100))}%"
            detail = "\n".join([
                "Dettaglio:",
                "",
                "Stato:",
                s,
                "",
                "Segnale semantico:",
                signal_present,
                "",
                "Candidati:",
                str(view.candidate_count or 0),
                "",
                "Validati:",
                str(view.validated_count or 0),
                "",
                "Nodi Knowledge Graph:",
                str(view.node_count or 0),
                "",
                "Relazioni Knowledge Graph:",
                str(view.relation_count or 0),
                "",
                "Acquisizione:",
                pct(view.acquisition or 0),
                "",
                "Consolidamento:",
                pct(view.consolidation or 0),
                "",
                "Motivazione:",
                "",
                f'"{view.reason}"',
            ])
            if s == "UNKNOWN":
                return (
                    f"Conoscenza su {name}: non ho ancora acquisito "
                    "informazioni verificabili."
                )
            if s == "CONSOLIDATED":
                return (
                    f"Possiedo conoscenza consolidata su {name}.\n\n"
                    + detail
                )
            if s == "ACQUIRED":
                return (
                    f"Possiedo conoscenza acquisita su {name}.\n\n"
                    + detail
                )
            if s == "VALIDATED":
                return (
                    f"Esistono fatti validati su {name} in attesa di "
                    "acquisizione nel Knowledge Graph.\n\n"
                    + detail
                )
            if s == "CANDIDATE_AVAILABLE":
                return (
                    f"Ho acquisito informazioni su {name}, non ancora "
                    "validate.\n\n"
                    + detail
                )
            # SEMANTIC_SIGNAL
            return (
                f"Non ho ancora acquisito conoscenza verificata su {name}.\n\n"
                + detail
            )
        except Exception:
            return f"Non ho ancora acquisito informazioni su {getattr(view, 'domain', 'questo dominio')}."

    def _both_defined(self, terms: Tuple[str, str]) -> Optional[Dict[str, Any]]:
        """Two definitions side by side, when the sources define both terms."""
        quotes = [self._source_quote(f"cos'è {t}?") for t in terms]
        if None in quotes:
            return None
        parts = [f"Su {t}: «{q[1]}» (fonte: file:{q[2]})." for t, q in zip(terms, quotes)]
        result = self._source_quote_result((" e ".join(terms), *quotes[0][1:]), "")
        return {**result, "answer": "\n\n".join(["Ecco come le fonti che ho letto spiegano ciascuno.", *parts]),
                "entities": list(terms), "concepts": list(terms), "unresolved_terms": []}

    def _comparison_answer(self, terms: Tuple[str, str]
                           ) -> Optional[Tuple[Tuple[str, float, float], str]]:
        """What the graph knows of each compared term, and the first known one.

        No source compares the two, so AEON states both descriptions side by
        side, quoting a book for the one the graph lacks; when it knows only one, it says so instead of answering about it
        as if the question were settled. None when it knows neither.
        """
        known = {t: a for t in terms if (a := self._graph_concept_answer(t)) is not None
                 and not a[0].startswith(ABSTENTION_LEAD)}
        if not known:
            return None
        first = next(iter(known))
        quotes = {t: f"Su {t}: «{q[1]}» (fonte: file:{q[2]})." for t in terms
                  if t not in known and (q := self._source_quote(f"cos'è {t}?"))}
        confidence = min([a[1] for a in known.values()] + [SOURCE_QUOTE_CONFIDENCE] * bool(quotes))
        missing = [t for t in terms if t not in known and t not in quotes]
        if missing:
            confidence = min(confidence, ABSTENTION_CONFIDENCE_CAP)
            lead = (f"Non posso confrontare {terms[0]} e {terms[1]}: non ho conoscenza "
                    f"verificata su {missing[0]}. Di {first} so questo.")
        else:
            lead = f"Nessuna fonte confronta direttamente {terms[0]} e {terms[1]}. Di ciascuno so questo."
        text = "\n\n".join([lead] + [
            quotes.get(t) or self._sentences_on(self._kg.find_node(t), 3, f"Su {t}:") or known[t][0]
            for t in terms if t not in missing])
        return (text, confidence, 1.0 - confidence), first

    def _check_domain_knowledge(self, query: str) -> tuple:
        """The domain answer; where there is none, a sentence that says it in other words."""
        query = restated(query) if careful() else query
        self._lead_answers = False
        found, result = self._domain_result(query)
        if found and _beside_the_point(query, str((result or {}).get("answer") or ""), self._lead_answers):
            found, result = False, None
        if (found and not str((result or {}).get("answer") or "").startswith(ABSTENTION_LEAD)
                or self._definition_sources is None or self._self_knowledge.classify_self_query(query)):
            return found, result
        encoder = getattr(self._engine, "_st_model", None) is not None
        said = reworded_sentences(query, self._definition_sources(),
                                  similar=self._engine.similarities if encoder else None)
        if said:
            return True, self._quoted_answer(query, said)
        return found, result

    def _domain_result(self, query: str) -> tuple:
        """Handle queries about a specific domain ("cosa conosci di Python?").

        Returns (is_domain_query, result_dict) where result_dict is a
        fully-formed router result for DOMAIN_KNOWLEDGE_MODE /
        KNOWLEDGE_COMPOSITION_MODE.
        """
        try:
            if _ABOUT_AEONS_OWN.search(query) and self._self_knowledge.classify_self_query(query):
                return False, None  # "com'è fatta la tua rete neurale?"
            intent = self._knowledge_intent_classifier.classify(query)
            pair = related_terms(query)
            chain = self._run_causal_chain(query) if _WHY.match(query) else None
            direct = (self._relation_between(*pair) if pair is not None
                      else self._sentences_that_answer(query)
                      if _WHY.match(query) and (chain is None or chain.status != CHAIN_COMPLETE) else None)
            if direct is not None:
                self._stages.emit("comprensione", STAGE_DONE, "domain")
                self._stages.emit("retrieval", STAGE_DONE, "source_quote")
                return True, direct
            asked = definition_term(query)
            how = mechanism_term(query)
            exact = self._kg.find_node(asked or how) if self._kg and (asked or how) else None
            if (exact is None and self._kg and " " in asked and asked.split()[-1].isupper()
                    and not (careful() and head_and_context(asked))):
                exact = self._kg.find_node(asked.split()[-1])  # "il protocollo IP" is IP
            if exact is not None:
                intent.domain = str(exact.label)
                intent.category = KnowledgeIntentCategory.EXPLANATION_QUERY
                intent.confidence = max(float(intent.confidence or 0.0), 0.5)
            elif asked:
                quote = self._source_quote(query)
                if quote is not None:
                    self._stages.emit("comprensione", STAGE_DONE, "domain")
                    self._stages.emit("retrieval", STAGE_DONE, "source_quote")
                    return True, self._source_quote_result(quote, query)
                example = self._source_example(asked)
                if example is not None:
                    self._stages.emit("comprensione", STAGE_DONE, "domain")
                    self._stages.emit("retrieval", STAGE_DONE, "source_quote")
                    return True, self._source_quote_result(example, query, SOURCE_EXAMPLE)
            elif how and self._definition_sources is not None:
                sources = list(self._definition_sources())
                quote = quoted_purpose(how, sources) or quoted_definition(how, sources)
                if quote is not None:
                    self._stages.emit("comprensione", STAGE_DONE, "domain")
                    self._stages.emit("retrieval", STAGE_DONE, "source_quote")
                    said = SOURCE_QUOTE.format(sentence=quote[0], origin=quote[1])
                    return True, {**self._source_quote_result((how, *quote), query),
                                  "answer": f"{NO_MECHANISM_LEAD.format(topic=how)} {said}"}
            compared = comparison_terms(query)
            side_by_side = self._both_defined(compared) if compared else None
            if side_by_side is not None:
                self._stages.emit("comprensione", STAGE_DONE, "domain")
                self._stages.emit("retrieval", STAGE_DONE, "source_quote")
                return True, side_by_side
            comparison = self._comparison_answer(compared) if compared else None
            if comparison is not None:
                intent.domain = comparison[1]
                intent.category = KnowledgeIntentCategory.EXPLANATION_QUERY
                intent.confidence = max(float(intent.confidence or 0.0), 0.5)
            if intent.confidence < 0.3 or not intent.domain:
                # A bare concept name ("python", "Ultimate Raspberry") is a
                # natural way to ask about a concept but carries no
                # interrogative. Resolve it ONLY when the whole query is a
                # short noun phrase that matches an existing KG node with
                # content — never fuzzy, never inferred.
                bare = resolve_bare_concept(query, self._kg)
                if not bare:
                    # A wh-question ("Chi ha dipinto la Gioconda?") carries an
                    # interrogative but no modelled domain. Resolve the entity
                    # the question is ABOUT only when its label/alias occurs
                    # verbatim (token-bounded) in the question and the node has
                    # content — never fuzzy, never inferred, ambiguity refused.
                    bare = resolve_question_entity(query, self._kg)
                    if bare and careful() and re.search(r"\b(?:più|meno)\s+" + re.escape(bare) + r"\b", query, re.I):
                        bare = ""  # "quale pianeta è il più grande?" is not about "grande"
                if not bare:
                    cited = (None if self._self_knowledge.classify_self_query(query)
                             else self._sentences_that_answer(query))
                    if cited is None:
                        return False, None
                    self._stages.emit("comprensione", STAGE_DONE, "domain")
                    self._stages.emit("retrieval", STAGE_DONE, "source_quote")
                    return True, cited
                intent.domain = bare
                intent.category = KnowledgeIntentCategory.EXPLANATION_QUERY
                intent.confidence = max(float(intent.confidence or 0.0), 0.5)

            self._stages.emit("comprensione", STAGE_DONE, "domain")
            known_in_graph = (
                self._kg is not None
                and self._kg.find_node(intent.domain) is not None
            )
            if not known_in_graph and comparison is None:
                # The graph does not know the subject, a book may still answer.
                cited = self._sentences_that_answer(query)
                if cited is not None:
                    self._stages.emit("retrieval", STAGE_DONE, "source_quote")
                    return True, cited
            if intent.category == KnowledgeIntentCategory.DOMAIN_QUERY or (
                intent.category == KnowledgeIntentCategory.EXPLANATION_QUERY
                and known_in_graph
            ):
                profile = self._domain_knowledge_service.search_domain(intent.domain)
                node = self._kg.find_node(intent.domain) if self._kg else None
                if node is not None and _is_only_the_head(str(node.label), query):
                    return False, None  # "Protocollo" says nothing about "protocollo ARP"
                self._stages.emit(
                    "retrieval", STAGE_DONE, f"nodes={1 if node is not None else 0}")
                # Knowledge Reuse observability: the domain-knowledge path
                # resolves the consolidated KG concept directly; surface it so
                # the read-path hook can emit real knowledge.used events.
                if node is not None:
                    self._resolved_kg_nodes = self._adapt_retrieval([{
                        "concept_id": getattr(node, "id", "") or "",
                        "label": getattr(node, "label", getattr(node, "name", "")),
                        "confidence": getattr(node, "confidence", 0.0),
                        "sources": list(getattr(node, "sources", []) or []),
                        "uses": getattr(node, "conversation_uses", 0),
                        "access_count": getattr(node, "access_count", 0),
                        "node_type": getattr(node, "node_type", "concept"),
                    }])
                else:
                    self._resolved_kg_nodes = []
                if profile.sources and self._has_validated_knowledge(
                    intent.domain, profile
                ):
                    self._domain_knowledge_service.build_knowledge_object(
                        intent.domain, self._knowledge_object_store, profile
                    )
                report = self._domain_knowledge_service.domain_report(
                    intent.domain, profile
                )
                evolution = self._domain_knowledge_service.evolution_link(
                    intent.domain, self._cognitive_evolution_observatory
                )
                if evolution and evolution.get("report"):
                    report += "\n\n## Evoluzione di " + intent.domain + " nella mia memoria\n" + evolution["report"]
                validation = self._domain_answer_validator.validate(
                    query, report, intent.domain, profile.related_concepts
                )
                self._stages.emit("verifica", STAGE_DONE, "domain_validator")
                answer = report
                graph_answer = None
                if node is not None:
                    graph_answer = (comparison[0] if comparison is not None
                                    else self._graph_concept_answer(intent.domain, query))
                    if comparison is None and graph_answer is None:
                        self._last_lead, self._lead_answers, self._last_conflict = "", False, False
                    if asked and comparison is None and not self._last_conflict:
                        quote = self._source_quote(query)
                        abstains = graph_answer is None or graph_answer[0].startswith(ABSTENTION_LEAD)
                        if quote is not None and abstains:
                            return True, self._source_quote_result(quote, query)
                        view = self._semantic_memory.get(str(node.label))
                        undefined = abstains or bool(no_definition_lead(
                            str(node.label), [normalize_relation(r, str(node.label))
                                              for r in view.relations or []], "cos'è?"))
                        said = self._answer_in_the_sources_words(node, quote, undefined)
                        if not said and undefined and self._only_fragments(node):
                            said, abstains = self._nothing_to_quote(node), True
                        if said:
                            confidence = (ABSTENTION_CONFIDENCE_CAP if said.startswith(ABSTENTION_LEAD)
                                          else SOURCE_QUOTE_CONFIDENCE if abstains else graph_answer[1])
                            graph_answer = (said, confidence, 1.0 - confidence)
                    elif comparison is None and not how and not self._lead_answers:
                        read = self._evidence_that_answers(query, node)
                        cited = None if read else self._sentences_that_answer(query, str(node.label))
                        if cited is not None:
                            return True, cited
                        said = read or self._sentences_on(node, 4)
                        if read:
                            self._last_lead = ""
                        elif unanswered_words(query, str(node.label),
                                            f"{graph_answer[0] if graph_answer else ''} {said}"
                                            .replace(self._last_lead or "\0", "")):
                            reason = self._last_lead or WH_ABSENT_LEAD.format(topic=node.label)
                            said, graph_answer = f"{ABSTENTION_LEAD} {reason}", None
                            self._last_lead = ""
                        if not said and self._only_fragments(node):
                            said, graph_answer = self._nothing_to_quote(node), None
                            self._last_lead = ""
                        if said:
                            abstains = graph_answer is None or graph_answer[0].startswith(ABSTENTION_LEAD)
                            confidence = (ABSTENTION_CONFIDENCE_CAP if said.startswith(ABSTENTION_LEAD)
                                          else SOURCE_QUOTE_CONFIDENCE if abstains else graph_answer[1])
                            graph_answer = (f"{self._last_lead} {said}".strip(), confidence, 1.0 - confidence)
                    if how and comparison is None and graph_answer is not None:
                        if graph_answer[0].startswith(ABSTENTION_LEAD):
                            return False, None
                        known = self._sentences_on(node, 4) or f"Quello che so: {graph_answer[0]}"
                        graph_answer = (f"{NO_MECHANISM_LEAD.format(topic=intent.domain)} {known}",
                                        *graph_answer[1:])
                    if comparison is not None:
                        answer = graph_answer[0]
                    elif graph_answer is not None and graph_answer[0].startswith(ABSTENTION_LEAD):
                        answer = graph_answer[0]
                    elif graph_answer is not None:
                        # The node label, not the query term ("python").
                        heading = str(getattr(node, "label", "") or intent.domain)
                        answer = f"# Conoscenza su {heading}\n\n" + graph_answer[0]
                if node is None:
                    # Single source of truth for read diagnostics, never
                    # profile.consolidation as a decision factor.
                    view = self._knowledge_query_service.query(
                        intent.domain, profile=profile
                    )
                    answer = self._domain_diagnostic_answer(view)
                elif not validation["valid"] and graph_answer is None:
                    answer = (
                        "Non posso fornire una risposta pertinente: " +
                        validation["reason"]
                    )
                self_memory = None
                if node is not None:
                    view = self._semantic_memory.get(intent.domain)
                    self_memory = view.to_dict()
                    # Read-only response path: no reasoning/consolidation
                    # writes here (separation of learning and response).
                    # Usage counters are telemetry and are updated by the
                    # Knowledge Acquisition Engine during consolidation.
                self._stages.emit("confidenza", STAGE_DONE)
                result = {
                    "answer": answer,
                    "confidence": (
                        graph_answer[1] if graph_answer is not None
                        else max(0.3, profile.confidence)
                    ),
                    "response_mode": (
                        ResponseMode.LOW_CONFIDENCE.value
                        if answer.startswith(ABSTENTION_LEAD) else DOMAIN_KNOWLEDGE_MODE
                    ),
                    "response_mode_explanation": (
                        "Risposta di astensione: il grafo non contiene conoscenza "
                        "verificata su quanto chiesto."
                        if answer.startswith(ABSTENTION_LEAD)
                        else "Query relativa alla conoscenza di un dominio specifico"
                    ),
                    "knowledge_status": "domain_knowledge",
                    "source_trace": (
                        [{"source": "knowledge_graph", "relevance": 1.0}]
                        if graph_answer is not None
                        else [{"source": "domain_knowledge", "relevance": 1.0}]
                    ),
                    "reasoning_path": [
                        "DomainKnowledgeService: profilazione conoscenza per dominio",
                        "KnowledgeGraph: nodo di dominio come memoria primaria",
                    ] + (
                        ["strategy_primary: DOMAIN_COMPOSITION"]
                        if node is not None else []
                    ),
                    "reasoning_status": "domain_knowledge",
                    "entities": [intent.domain],
                    "concepts": [intent.domain] + profile.related_concepts[:5],
                    "intent": intent.category.value,
                    "domain_knowledge": profile.to_dict(),
                    "related_concepts": profile.related_concepts,
                    "knowledge_level": profile.level,
                    "domain_validation": validation,
                    "domain_evolution": evolution,
                    "self_memory": self_memory,
                    "graph_knowledge": node is not None,
                    "resolved_concepts": [intent.domain] if node is not None else [],
                    "unresolved_terms": [] if node is not None else [intent.domain],
                    "evidence": (
                        self._build_documentary_evidence(
                            [intent.domain], None)
                        if node is not None else []
                    ),
                    "external_sources": (
                        self._count_kg_sources(view)
                        if (node is not None and view is not None) else 0
                    ),
                    "confidence_breakdown": (
                        self._kg_confidence_breakdown(view)
                        if (node is not None and view is not None) else None
                    ),
                    "provenance": (
                        self._build_kg_provenance(intent.domain, view, graph_answer)
                        if (node is not None and view is not None) else None
                    ),
                    "context": self._build_consultation_context([], query),
                }
                return True, result

            if intent.category == KnowledgeIntentCategory.CREATION_QUERY:
                profile = self._domain_knowledge_service.search_domain(intent.domain)
                if profile.sources and self._has_validated_knowledge(
                    intent.domain, profile
                ):
                    self._domain_knowledge_service.build_knowledge_object(
                        intent.domain, self._knowledge_object_store, profile
                    )
                capability = self._knowledge_composer.capability_check(
                    intent.domain, profile
                )
                artifact = self._knowledge_composer.compose_course(intent.domain)
                text = artifact.to_text()
                if artifact.modules and capability.get("available"):
                    text = (
                        self._knowledge_composer.capability_answer(
                            intent.domain, profile
                        )
                        + "\n\n"
                        + text
                    )
                validation = self._domain_answer_validator.validate(
                    query, text, intent.domain, artifact.sources
                )
                if not validation["valid"]:
                    text = (
                        "Non posso comporre il corso richiesto: " +
                        validation["reason"]
                    )
                result = {
                    "answer": text,
                    "confidence": max(0.3, artifact.confidence),
                    "response_mode": KNOWLEDGE_COMPOSITION_MODE,
                    "response_mode_explanation": (
                        "Query di composizione: corso strutturato da conoscenza reale"
                    ),
                    "knowledge_status": "knowledge_composition",
                    "source_trace": [{"source": "knowledge_composer", "relevance": 1.0}],
                    "reasoning_path": [
                        "KnowledgeComposer: strutturazione corso base→avanzato",
                        "CompetenceEngine: verifica soglia consolidamento",
                    ],
                    "reasoning_status": "knowledge_composition",
                    "entities": [intent.domain],
                    "concepts": [intent.domain] + artifact.modules[0].concepts[:5]
                    if artifact.modules else [intent.domain],
                    "intent": intent.category.value,
                    "knowledge_artifact": artifact.to_dict(),
                    "domain_validation": validation,
                    "capability": capability,
                }
                return True, result

            return False, None
        except Exception as e:
            log.warning(f"Domain knowledge check failed: {e}")
            return False, None

    def _run_language(self, query: str, embedding: np.ndarray) -> Dict[str, Any]:
        result: Dict[str, Any] = {"understood": False, "concepts": []}
        if self._lang:
            try:
                understanding = self._lang.understand(query, embedding)
                if understanding:
                    result["understood"] = True
                    # Le chiavi strutturali dell'understanding ("tokens",
                    # "concepts", "entities", ...) NON sono concepts: il
                    # producer non contribuisce nulla (comportamento effettivo
                    # di HEAD, dove `list(set(...)[:10])` sollevava TypeError
                    # e veniva inghiottito dall'except lasciando concepts=[]).
            except Exception as e:
                log.debug(f"language understanding error: {e}", exc_info=True)
        return result

    def _run_entity_resolution(self, normalized: Optional[NormalizedQuery]) -> List[str]:
        entities: List[str] = []
        excluded_set: set = set()
        if normalized and normalized.excluded_terms:
            excluded_set = {e.lower() for e in normalized.excluded_terms}
        if normalized and normalized.entities:
            for e in normalized.entities:
                el = e.lower()
                if el not in excluded_set and el not in _LINGUISTIC_OPERATORS:
                    entities.append(e)
        if self._ontology and entities:
            for e in entities[:5]:
                try:
                    if hasattr(self._ontology, 'resolve_entity'):
                        resolved = self._ontology.resolve_entity(e)
                        if resolved and str(resolved) != e:
                            entities.append(str(resolved))
                except Exception as exc:
                    log_silent_error("cognitive_router", "internal", exc=exc)
        return list(dict.fromkeys(entities))[:10]

    def _run_concept_extraction(self, query: str, lang_result: Dict[str, Any],
                                intent_result: Optional[IntentResult] = None,
                                normalized: Optional[NormalizedQuery] = None) -> List[str]:
        concepts: List[str] = []
        excluded_lower = set(w.lower() for w in (normalized.excluded_terms if normalized else []))
        excluded_lower.update(_LINGUISTIC_OPERATORS)
        if normalized:
            for c in normalized.concepts:
                if c.lower() not in excluded_lower:
                    concepts.append(c)
            for s in normalized.search_terms:
                if s.lower() not in excluded_lower:
                    concepts.append(s)
        if lang_result.get("concepts"):
            for c in lang_result["concepts"]:
                cl = c.lower()
                if cl not in excluded_lower and cl not in [x.lower() for x in concepts]:
                    concepts.append(c)
        if intent_result:
            for e in intent_result.entities:
                if e.lower() not in excluded_lower and e not in concepts:
                    concepts.append(e)
            for c in intent_result.concepts:
                if c.lower() not in excluded_lower and c not in concepts:
                    concepts.append(c)
        # Raw query fallback: only words NOT in excluded terms
        for word in query.lower().split():
            clean = word.strip(".,!?;:()[]{}\"'")
            if len(clean) > 2 and clean not in excluded_lower and clean not in _STOP_WORDS:
                if clean not in concepts:
                    concepts.append(clean)
        return list(dict.fromkeys(concepts))[:20]

    def _run_sufficiency(self, query: str, embedding: np.ndarray,
                         concepts: List[str],
                         normalized: Optional[NormalizedQuery] = None) -> Dict[str, Any]:
        if self._sufficiency:
            return self._sufficiency.evaluate(query, embedding, normalized_query=normalized)
        return {"knowledge_available": False, "confidence": 0.0,
                "missing_information": concepts[:5]}

    def _run_memory_retrieval(self, embedding: np.ndarray,
                              entities: List[str], concepts: List[str],
                              normalized: Optional[NormalizedQuery] = None,
                              existing_items: Optional[List] = None,
                              query: Optional[str] = None) -> List:
        items = list(existing_items) if existing_items else []
        label_matches: List = []
        if self._memory:
            try:
                _ctx = current_request_context()
                if _ctx is not None:
                    mem = _ctx.retrieve(
                        "cognitive_router.memory_retrieval", embedding, 10,
                        lambda: retrieve_memory(
                            self._memory, embedding, 10, query),
                        store=self._memory,
                    )
                else:
                    mem = retrieve_memory(self._memory, embedding, 10, query)
                for m in mem:
                    if m not in items:
                        items.append(m)
                # Entity-based matching (label matches get priority)
                search_terms = (normalized.search_terms if normalized else []) or entities or concepts
                for term in search_terms[:5]:
                    try:
                        if hasattr(self._memory, 'search_by_label'):
                            matched = self._memory.search_by_label(term)
                            if matched:
                                for m in (matched if isinstance(matched, list) else [matched]):
                                    if m not in items and m not in label_matches:
                                        label_matches.append(m)
                    except Exception as exc:
                        log_silent_error("cognitive_router", "internal", exc=exc)
                # Semantic ranking by relevance score
                query_plan = normalized.query_plan if normalized else None
                all_candidates = list(dict.fromkeys(label_matches + items))
                scored = [(self._score_item_relevance(m, entities, concepts, query_plan), m)
                          for m in all_candidates]
                scored.sort(reverse=True, key=lambda x: x[0])
                items = [m for _, m in scored]
                # Ontology-based relation expansion
                if self._ontology:
                    for entity in entities[:3]:
                        try:
                            if hasattr(self._ontology, 'get_relations'):
                                rels = self._ontology.get_relations(entity)
                                if rels:
                                    for r in rels[:3]:
                                        target = getattr(r, 'target', getattr(r, 'concept', None))
                                        if target:
                                            label = str(target)
                                            if hasattr(self._memory, 'search_by_label'):
                                                matched = self._memory.search_by_label(label)
                                                if matched:
                                                    for m in (matched if isinstance(matched, list) else [matched]):
                                                        if m not in items:
                                                            items.append(m)
                        except Exception as exc:
                            log_silent_error("cognitive_router", "internal", exc=exc)
            except Exception as e:
                log.debug(f"memory retrieval error: {e}", exc_info=True)
        return items

    def _score_item_relevance(self, item, entities: List[str],
                               concepts: List[str],
                               query_plan) -> float:
        """Score a memory item's relevance using semantic priority ranking.

        Priority order:
        1. Entity match     (weight 1.0)
        2. Topic match      (weight 0.8)
        3. Relation match   (weight 0.6)
        4. Confidence       (weight 0.4)
        5. Embedding sim    (weight 0.2)
        """
        score = 0.0
        content_lower = (getattr(item, 'content', '') or '').lower()
        item_conf = safe_confidence(getattr(item, 'confidence', 0.0))

        # 1. Entity match (highest priority)
        for e in entities:
            if e.lower() in content_lower:
                score += 1.0
                break

        # 2. Topic / concept match
        for c in concepts[:5]:
            if c.lower() in content_lower:
                score += 0.8
                break

        # 3. Relation match (if query_plan has a target_type)
        if query_plan:
            tt = getattr(query_plan, 'target_type', '')
            if tt and tt.lower() in content_lower:
                score += 0.6

        # 4. Confidence of item
        score += item_conf * 0.4

        # 5. entity_type match on KnowledgeItem
        item_type = getattr(item, 'entity_type', '')
        if query_plan and item_type:
            tt = getattr(query_plan, 'target_type', '')
            if tt and item_type.lower() == tt.lower():
                score += 0.5

        return score

    def _run_relevance_filter(self, query: str, mem_items: List,
                               intent_result: Optional[IntentResult]) -> RelevantKnowledgeResult:
        """Run the Knowledge Relevance Filter on retrieved items."""
        if not self._relevance_filter or not mem_items:
            return RelevantKnowledgeResult(
                selected_items=mem_items,
                rejected_items=[],
                query_intent=RelevanceIntent.UNKNOWN,
                noise_ratio=0.0,
                avg_relevance=1.0,
            )
        q_intent = RelevanceIntent.UNKNOWN
        if intent_result:
            intent_val = intent_result.intent.value if intent_result else "GENERAL"
            q_intent = self._map_intent_to_relevance(intent_val)

        return self._relevance_filter.filter(
            query=query,
            items=mem_items,
            intent=q_intent,
        )

    def _run_semantic_relevance_validation(
        self, query: str, resolved_concepts: List[str],
        retrieved_chunks: List,
    ) -> Tuple[Optional[RetrievalValidationReport], Optional[KnowledgeGap]]:
        if not self._semantic_relevance_validator or not retrieved_chunks:
            return None, None
        return self._semantic_relevance_validator.validate(
            query=query,
            resolved_concepts=resolved_concepts,
            retrieved_chunks=retrieved_chunks,
        )

    def _map_validated_chunks(
        self, chunks: List, report: Optional[RetrievalValidationReport]
    ) -> List:
        """Map SRV-validated documents back to the original retrieved chunks.

        SemanticRelevanceResult only stores content[:500], so we match on the
        content prefix to preserve full chunk objects (.content, .embedding,
        .confidence, .source) for the downstream pipeline.
        """
        if not report or not report.validated_documents:
            return []
        accepted_contents = {
            str(r.document_content).strip().lower()
            for r in report.validated_documents
        }
        mapped = []
        for chunk in chunks:
            content = str(getattr(chunk, 'content', '') or '')
            if not content:
                continue
            prefix = content[:500].strip().lower()
            if prefix in accepted_contents or any(
                accepted in content.lower() for accepted in accepted_contents
            ):
                mapped.append(chunk)
        return mapped

    def _run_knowledge_grounding(self, query: str, mem_items: List) -> GroundingResult:
        """Run the Knowledge Grounding Layer on retrieved items."""
        if not self._grounding_engine or not mem_items:
            return GroundingResult(
                accepted_items=mem_items,
                rejected_items=[],
                grounding_confidence=1.0,
            )
        return self._grounding_engine.ground(query=query, items=mem_items)

    def _run_causal_reasoning(self, query: str,
                               mem_items: List,
                               entities: Optional[List[str]] = None,
                               grounding_result: Optional[GroundingResult] = None
                               ) -> CausalReasoningTrace:
        """Run the Causal Reasoning Engine. Returns a trace even on failure."""
        if not self._causal_engine:
            return CausalReasoningTrace(query=query, status="causal_engine_unavailable")
        return self._causal_engine.reason(
            query=query,
            knowledge_items=mem_items,
            entities=entities,
            grounding_result=grounding_result,
        )

    def _map_intent_to_relevance(self, intent_str: str) -> RelevanceIntent:
        """Map the existing AEON IntentType to a RelevanceIntent."""
        mapping = {
            "KNOWLEDGE_EXPLANATION": RelevanceIntent.EXPLANATION,
            "KNOWLEDGE_LIST": RelevanceIntent.LIST,
            "KNOWLEDGE_COUNT": RelevanceIntent.COUNT,
            "KNOWLEDGE_INVENTORY": RelevanceIntent.GENERAL,
            "FACT_LOOKUP": RelevanceIntent.DEFINITION,
            "COMPARISON": RelevanceIntent.COMPARISON,
            "CAUSAL_REASONING": RelevanceIntent.REASONING,
            "DEDUCTION": RelevanceIntent.REASONING,
            "SIMULATION": RelevanceIntent.CREATIVE,
            "HYPOTHESIS_GENERATION": RelevanceIntent.REASONING,
            "LEARNING_REQUEST": RelevanceIntent.LEARNING,
            "GENERAL": RelevanceIntent.GENERAL,
        }
        return mapping.get(intent_str, RelevanceIntent.UNKNOWN)

    def _last_kg_nodes(self) -> List[Dict[str, Any]]:
        """Structured view of the consolidated Knowledge Graph concepts that
        were actually resolved during the last query (read-only provenance for
        knowledge.used events). Empty when no consolidated knowledge matched."""
        return list(getattr(self, "_resolved_kg_nodes", []) or [])

    def _run_knowledge_graph(self, entities: List[str], concepts: List[str]) -> Dict[str, Any]:
        result: Dict[str, Any] = {"nodes": [], "edges": [], "relations": []}
        resolved_nodes: List[Dict[str, Any]] = []
        kg = self._kg
        if kg:
            try:
                all_terms = list(dict.fromkeys([t for t in entities + concepts if t]))
                node_ids: List[str] = []
                for term in all_terms:
                    node = None
                    if hasattr(kg, 'find_node'):
                        try:
                            node = kg.find_node(term)
                        except Exception:
                            node = None
                    if node is None and hasattr(kg, 'nodes'):
                        node = next(
                            (n for n in kg.nodes.values()
                             if term.lower() in (getattr(n, 'label', '') or '').lower()),
                            None,
                        )
                    if node is not None:
                        label = getattr(node, 'label', getattr(node, 'name', ''))
                        if label and label not in result["nodes"]:
                            result["nodes"].append(label)
                            node_ids.append(getattr(node, 'id', '') or '')
                            resolved_nodes.append({
                                "concept_id": getattr(node, "id", "") or "",
                                "label": label,
                                "confidence": getattr(node, "confidence", 0.0),
                                "sources": list(getattr(node, "sources", []) or []),
                                "uses": getattr(node, "conversation_uses", 0),
                                "access_count": getattr(node, "access_count", 0),
                                "node_type": getattr(node, "node_type", "concept"),
                            })
                if hasattr(kg, 'get_neighbors'):
                    for nid in node_ids[:5]:
                        neighbors = kg.get_neighbors(nid, max_depth=1)
                        for info in (neighbors or {}).values():
                            neighbor = info.get("node", {})
                            label = neighbor.get("label", "") if isinstance(neighbor, dict) else getattr(neighbor, "label", "")
                            if label and label not in result["edges"]:
                                result["edges"].append(label)
                            # Preserve the structured premise.  Labels alone
                            # cannot support proof-backed multi-hop inference.
                            if isinstance(info, dict) and info.get("relation_type"):
                                result["relations"].append(dict(info))
                            for premise in (info.get("relations") or info.get("edges") or []) if isinstance(info, dict) else []:
                                if isinstance(premise, dict):
                                    result["relations"].append(dict(premise))
                # Some graph implementations expose the canonical edge list
                # directly. Keep it structured and read-only for reasoning.
                for edge in getattr(kg, "edges", []) or []:
                    if hasattr(edge, "to_dict"):
                        premise = edge.to_dict()
                        source = kg.nodes.get(getattr(edge, "source_id", ""))
                        target = kg.nodes.get(getattr(edge, "target_id", ""))
                        if source and target:
                            premise.update({
                                "subject": getattr(source, "label", ""),
                                "predicate": getattr(edge, "relation_type", ""),
                                "object": getattr(target, "label", ""),
                            })
                            result["relations"].append(premise)
            except Exception as e:
                log.debug(f"knowledge graph error: {e}", exc_info=True)
        self._resolved_kg_nodes = self._adapt_retrieval(resolved_nodes)
        return result

    def _reasoning_plan(self, domain: str) -> Dict[str, Any]:
        """Real reasoning-strategy order for a domain, learned from evidence.

        Returns the DEFAULT order when no experience exists (identical
        behavior to today). When evidence reorders the strategies, the plan
        records it and (through the behavioral engine) emits `behavior.changed`
        — a real decision difference, never a fabricated event.
        """
        from core.behavioral_adaptation import (
            DEFAULT_STRATEGY_ORDER,
        )
        default = list(DEFAULT_STRATEGY_ORDER)
        chosen = list(default)
        changed = False
        why = "no experience — default strategy order"
        evidence: List[Dict[str, Any]] = []
        if self._reasoning_policy is not None and hasattr(
                self._reasoning_policy, "preferred_order"):
            chosen = list(self._reasoning_policy.preferred_order(domain))
            changed = chosen != default
            if changed:
                evidence = [{
                    "context": domain,
                    "strategy": s,
                    "preference": self._reasoning_policy.strategy_preference(domain, s),
                } for s in chosen[:4]]
                why = ("learned reasoning-strategy preference reordered "
                       "the real execution order")
        plan = {
            "domain": domain,
            "default": default,
            "chosen": chosen,
            "changed": changed,
            "why": why,
            "evidence": evidence,
        }
        if changed and self._behavioral is not None and hasattr(
                self._behavioral, "record_behavior_change"):
            try:
                self._behavioral.record_behavior_change(
                    domain, strategy=chosen[0] if chosen else "",
                    default_order=default, chosen_order=chosen,
                    evidence=evidence, why=why)
            except Exception:
                log.debug("reasoning plan: behavior change record failed",
                          exc_info=True)
        if self._reasoning_policy is not None and hasattr(
                self._reasoning_policy, "decision_record"):
            try:
                self._reasoning_policy.decision_record(
                    domain, default_order=default, chosen_order=chosen,
                    why=why, evidence=evidence, behavior_changed=changed)
            except Exception:
                log.debug("reasoning plan: decision record failed", exc_info=True)
        return plan

    def _run_reasoning(self, query: str, embedding: np.ndarray,
                       concepts: List[str], mem_items: List,
                       kg_result: Dict[str, Any],
                       resolved_concepts: Optional[List[str]] = None) -> Tuple[Optional[Any], List[str], Dict[str, Any]]:
        reasoning_path: List[str] = []
        reasoning_output = None
        plan: Dict[str, Any] = {}

        # BEHAVIORAL ADAPTATION: choose the real reasoning strategy order from
        # learned outcomes (REASONING_ENGINE / MEMORY_DEDUCTION /
        # DOMAIN_COMPOSITION produce output; the rest are traced). Without
        # experience the order is the default.
        domain = _plan_context_key(query, concepts, resolved_concepts or [], kg_result)
        plan = self._reasoning_plan(domain)
        output_strategies = [
            s for s in plan["chosen"]
            if s in ("REASONING_ENGINE", "MEMORY_DEDUCTION", "DOMAIN_COMPOSITION")
        ]

        # PRIMARY-ONLY ATTRIBUTION: executable output strategies run in the
        # learned order and every ATTEMPT is recorded in the real path (so a
        # strategy's execution stays observable), but only the FIRST strategy
        # that produces a semantic conclusion is the PRIMARY — the one credited
        # with the measured outcome. A later strategy never overrides the
        # primary, and MEMORY_DEDUCTION-first means the generic engine does not
        # run at all (I-BEH T4).
        # RESPONSIVENESS TOPIC: the entity the query is about. A generic-engine
        # conclusion is credited only if it addresses what the query asks beyond
        # this topic (see _reasoning_trace_is_responsive).
        topic = (resolved_concepts or concepts or [None])[0]
        primary_strategy = ""
        rejected_attempts: List[Dict[str, Any]] = []
        for strategy in output_strategies:
            if strategy == "REASONING_ENGINE":
                # MEMORY_DEDUCTION already produced the primary conclusion: the
                # generic engine must not run (I-BEH T4: after a real reorder the
                # newly-first strategy runs and the previous one no longer does).
                if primary_strategy == "MEMORY_DEDUCTION":
                    continue
                if not self._reasoning_engine:
                    continue
                try:
                    trace = self._reasoning_engine.reason(
                        query, concepts,
                        ontology=self._ontology,
                        knowledge_graph=self._kg,
                    )
                    if trace is not None:
                        if hasattr(trace, 'conclusion'):
                            reasoning_path.append(f"reasoning_engine: {str(trace.conclusion)[:100]}")
                        if (reasoning_output is None
                                and self._reasoning_trace_is_responsive(trace, query, topic)):
                            reasoning_output = trace
                            primary_strategy = "REASONING_ENGINE"
                        elif (reasoning_output is None
                                and self._reasoning_conclusion_text(trace)):
                            # The generic engine produced a conclusion but it does
                            # NOT address what the query asks beyond its topic: the
                            # attempt is real and is exposed so the outcome layer
                            # can record the honest (failed) attempt instead of
                            # crediting the strategy with a responsive peer's
                            # success. Never fabricated — the confidence is the
                            # trace's own produced value.
                            rejected_attempts.append({
                                "strategy": "REASONING_ENGINE",
                                "confidence": self._strategy_output_confidence(trace),
                            })
                except Exception as e:
                    log.debug(f"reasoning engine error: {e}", exc_info=True)
            elif strategy == "MEMORY_DEDUCTION" and self._reasoning_module and mem_items:
                try:
                    premises = [(getattr(i, 'content', '') or '')[:100] for i in mem_items[:3]]
                    if premises:
                        res = self._reasoning_module.deduce(premises, query)
                        if res is not None:
                            reasoning_path.append(f"reasoning_module_deduce: {str(res)[:100]}")
                            if reasoning_output is None and self._reasoning_conclusion_text(res):
                                reasoning_output = res
                                primary_strategy = "MEMORY_DEDUCTION"
                except Exception as e:
                    log.debug(f"reasoning module error: {e}", exc_info=True)
            elif strategy == "DOMAIN_COMPOSITION":
                # ADR "Qualifying Adaptation Evidence" (Option A). DC is a real
                # producer: it composes the answer from the Knowledge Graph. It
                # is eligible to LEAD only when the learned order promoted it to
                # the front (SELECTED == ENGAGED): when it is first, the legacy
                # default order would have produced no primary output here, so
                # the reorder genuinely changes which producer answers. It never
                # overrides an already-produced output and never fires when it
                # was not promoted, leaving the default order's behavior intact.
                if reasoning_output is not None:
                    continue
                if not output_strategies or output_strategies[0] != "DOMAIN_COMPOSITION":
                    continue
                composed = self._domain_composition_output(query, topic)
                if composed is not None:
                    reasoning_path.append(
                        f"domain_composition: {str(composed.conclusion)[:100]}")
                    reasoning_output = composed
                    primary_strategy = "DOMAIN_COMPOSITION"
        if primary_strategy:
            reasoning_path.append(f"strategy_primary: {primary_strategy}")
        # The real S0 producer, exposed so downstream comparison/exploration
        # never reconstructs it by filtering a hardcoded eligible set (which
        # would mislabel the producer and fabricate an unbacked outcome).
        plan["primary_strategy"] = primary_strategy

        for c in concepts[:5]:
            if self._ontology:
                try:
                    rels = self._ontology.get_relations(c)
                    if rels:
                        for r in rels[:2]:
                            rtype = getattr(r, 'relation_type', 'related')
                            reasoning_path.append(f"ontology:{c} -{rtype}-> ...")
                except Exception as exc:
                    log_silent_error("cognitive_router", "internal", exc=exc)

        plan["exploration"] = {
            "executed": False,
            "strategy": "",
            "status": "not_attempted",
            "event_id": "",
        }

        if (reasoning_output is not None
                and self._strategy_exploration_policy is not None
                and hasattr(self._strategy_exploration_policy, "authorize")):
            try:
                alternative_strategies = [
                    s for s in output_strategies
                    if s != (output_strategies[0] if output_strategies else "")
                ]
                if alternative_strategies:
                    conf = None
                    if hasattr(reasoning_output, 'inferences'):
                        for inf in reasoning_output.inferences:
                            if hasattr(inf, 'confidence'):
                                conf = inf.confidence
                                break
                    decision = self._strategy_exploration_policy.authorize(
                        context=domain,
                        strategy_s0=output_strategies[0] if output_strategies else "",
                        alternatives=alternative_strategies,
                        confidence=conf or 0.5,
                        doubt=0.0,
                        error=0.0,
                        reasoning_quality=0.5,
                    )
                    if decision.authorized:
                        candidate = decision.candidate_strategy
                        s1_output = None
                        s1_path: List[str] = []
                        if candidate == "MEMORY_DEDUCTION" and self._reasoning_module and mem_items:
                            try:
                                premises = [
                                    (getattr(i, 'content', '') or '')[:100]
                                    for i in mem_items[:3]
                                ]
                                if premises:
                                    s1_output = self._reasoning_module.deduce(premises, query)
                                    if s1_output is not None:
                                        s1_path.append(
                                            f"exploration_reasoning_module_deduce: "
                                            f"{str(s1_output)[:100]}")
                            except Exception as exc:
                                log.debug("exploration S1 error: %s", exc)
                                s1_output = None
                        elif candidate == "REASONING_ENGINE" and self._reasoning_engine:
                            try:
                                s1_trace = self._reasoning_engine.reason(
                                    query, concepts,
                                    ontology=self._ontology,
                                    knowledge_graph=self._kg,
                                )
                                if (s1_trace is not None
                                        and self._reasoning_trace_is_responsive(
                                            s1_trace, query, topic)):
                                    s1_output = s1_trace
                                    s1_path.append(
                                        f"exploration_reasoning_engine: "
                                        f"{str(getattr(s1_trace, 'conclusion', ''))[:100]}")
                            except Exception as exc:
                                log.debug("exploration S1 error: %s", exc)
                                s1_output = None

                        if s1_output is not None:
                            import uuid
                            e1_id = str(uuid.uuid4())[:12]
                            plan["exploration"] = {
                                "executed": True,
                                "strategy": candidate,
                                "status": "completed",
                                "event_id": e1_id,
                                "primary_event_id": "",
                                "comparison_id": "",
                                "verdict": "",
                                "reason": decision.reason,
                            }
            except Exception as exc:
                log.debug("exploration pipeline error: %s", exc)

        plan["rejected_attempts"] = rejected_attempts
        self._record_rejected_reasoning_attempts(domain, query, rejected_attempts)
        return reasoning_output, reasoning_path, plan

    def _domain_composition_output(self, query: str,
                                   topic: Optional[str]) -> Optional[Any]:
        """Produce the KG-composed answer for ``topic`` (DOMAIN_COMPOSITION).

        Real producer, no fabrication: it reuses the domain knowledge service
        to compose the answer from knowledge already consolidated in the KG.
        Returns None when there is no consolidated knowledge to compose (so the
        producer is never credited with an empty output), never invents content,
        and never mutates the KG.
        """
        if self._domain_knowledge_service is None or self._kg is None:
            return None
        if not topic:
            return None
        # a concept profile does not answer "why" or "how": yield to the
        # default order instead of leading with a non-responsive composition
        if _is_mechanism_question(query):
            return None
        try:
            node = self._kg.find_node(topic)
        except Exception:
            node = None
        if node is None:
            return None
        try:
            profile = self._domain_knowledge_service.search_domain(topic)
        except Exception as exc:
            log.debug("domain composition search failed: %s", exc)
            return None
        sources = list(getattr(profile, "sources", None) or [])
        if not sources:
            return None
        try:
            report = self._domain_knowledge_service.domain_report(topic, profile)
        except Exception as exc:
            log.debug("domain composition report failed: %s", exc)
            return None
        text = (report or "").strip()
        if len(text) <= 10:
            return None
        confidence = min(0.9, 0.5 + 0.1 * len(sources))
        return _ComposedAnswer(text, round(confidence, 4))

    def _run_simulation(self, query: str, embedding: np.ndarray) -> Optional[Any]:
        if self._simulation:
            try:
                if hasattr(self._simulation, 'simulate'):
                    # simulate(hypothesis, context) takes context *strings*;
                    # the query embedding is not a context.
                    _ctx = current_request_context()
                    if _ctx is not None:
                        return _ctx.simulate(
                            "cognitive_router.simulation", query, {},
                            lambda: self._simulation.simulate(query),
                            engine=self._simulation,
                        )
                    return self._simulation.simulate(query)
                return self._simulation(query, embedding)
            except Exception as e:
                log.debug(f"simulation error: {e}", exc_info=True)
        return None

    def _build_answer(self, query: str, embedding: np.ndarray,
                      concepts: List[str], entities: List[str],
                      mem_items: List, reasoning_output: Any,
                      sufficiency: Dict[str, Any],
                      lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                      question_type: str,
                      intent_result: Optional[IntentResult] = None,
                      normalized: Optional[NormalizedQuery] = None,
                      resolved_concepts: Optional[List[str]] = None,
                      unresolved_terms: Optional[List[str]] = None) -> Tuple[str, float, float]:
        """Build answer from all available sources, using normalized terms."""
        intent = intent_result.intent if intent_result else IntentType.GENERAL

        # Knowledge Query Engine: when the query is about a single concept,
        # answer from the Knowledge Graph (never from raw document chunks).
        if intent in (IntentType.KNOWLEDGE_EXPLANATION, IntentType.FACT_LOOKUP):
            topic = (resolved_concepts or [None])[0] or _abstention_topic(query, entities, concepts)
            if not topic:
                topic = self._infer_topic(query)
            if topic:
                graph_ans = self._graph_concept_answer(topic, query)
                if graph_ans is not None:
                    return graph_ans
                return (
                    self._build_clean_insufficient_answer(
                        unresolved_terms or [topic], entities,
                        resolved_concepts=resolved_concepts,
                        unresolved_terms=unresolved_terms,
                        query=query,
                    ),
                    0.1, 0.9,
                )

        # Handler map: every IntentType has a dedicated builder
        handlers = {
            IntentType.KNOWLEDGE_EXPLANATION: self._build_explanation_answer,
            IntentType.KNOWLEDGE_LIST: self._build_list_answer,
            IntentType.KNOWLEDGE_COUNT: self._build_count_answer,
            IntentType.KNOWLEDGE_INVENTORY: self._build_inventory_answer,
            IntentType.FACT_LOOKUP: self._build_fact_lookup_answer,
            IntentType.COMPARISON: self._build_comparison_answer,
            IntentType.CAUSAL_REASONING: self._build_causal_answer,
            IntentType.DEDUCTION: self._build_deduction_answer,
            IntentType.SIMULATION: self._build_simulation_answer,
            IntentType.HYPOTHESIS_GENERATION: self._build_hypothesis_answer,
            IntentType.LEARNING_REQUEST: self._build_learning_answer,
        }

        handler = handlers.get(intent)
        if handler:
            return handler(query, embedding, concepts, entities, mem_items,
                           reasoning_output, sufficiency, lang_result, kg_result,
                           question_type, intent_result, normalized)

        return self._build_general_answer(query, embedding, concepts, entities, mem_items,
                                          reasoning_output, sufficiency, lang_result, kg_result,
                                          question_type, intent_result, normalized,
                                          resolved_concepts=resolved_concepts,
                                          unresolved_terms=unresolved_terms)

    def _self_knowledge_scope(self, query: str, entities: List[str]) -> Optional[str]:
        """Detects questions about AEON's own knowledge store.

        Returns "concepts", "entities" or "knowledge"; None when the query is
        about an external subject (entities present) or unrelated. Only
        triggers so that count/list of internal knowledge read the concept
        store instead of raw memory items.
        """
        if entities:
            return None
        q = query.lower()
        if "concett" in q or "concept" in q:
            return "concepts"
        if "entit" in q:
            return "entities"
        if any(w in q for w in (
            "cosa sai", "cose sai", "cosa conosci", "cose conosci",
            "cosa so", "cose che conosco", "conoscenze", "hai imparato",
            "argomenti", "temi", "sai",
        )):
            return "knowledge"
        return None

    def _self_knowledge_labels(self, scope: str) -> List[str]:
        labels: List[str] = []
        if scope == "entities" and self._ontology is not None:
            nodes = getattr(self._ontology, "nodes", {})
            for node in nodes.values():
                name = getattr(node, "name", "") or ""
                kind = getattr(node, "node_type", "") or ""
                if name and (not kind or kind == "entity"):
                    labels.append(str(name))
            return sorted(set(labels))[:20]
        store = getattr(self._concepts, "concepts", None) if self._concepts else None
        if not store:
            return labels
        for c in sorted(store.values(), key=lambda c: c.confidence, reverse=True):
            label = getattr(c, "label", "") or getattr(c, "linguistic_name", "") or ""
            if label:
                labels.append(str(label))
        return labels[:20]

    def _count_self_knowledge(self, scope: str) -> Optional[Tuple[str, float, float]]:
        labels = self._self_knowledge_labels(scope)
        total = len(labels)
        if total == 0:
            return "Non ho ancora formato conoscenze su questo.", 0.3, 0.7
        conf = min(0.6, 0.4 + 0.02 * total)
        label = "entità" if scope == "entities" else "concetti"
        return f"Ho {total} {label}.", conf, 1.0 - conf

    def _build_list_answer(self, query: str, embedding: np.ndarray,
                           concepts: List[str], entities: List[str],
                           mem_items: List, reasoning_output: Any,
                           sufficiency: Dict[str, Any],
                           lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                           question_type: str,
                           intent_result: Optional[IntentResult] = None,
                           normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        target = entities[0].capitalize() if entities else "questo argomento"
        scope = self._self_knowledge_scope(query, entities)
        if scope:
            labels = self._self_knowledge_labels(scope)
            if labels:
                conf = min(0.8, 0.5 + 0.02 * len(labels))
                title = "Ecco le entità che conosco:" if scope == "entities" else "Ecco i concetti che ho formato:"
                return title + "\n" + "\n".join(f"- {l}" for l in labels), conf, 1.0 - conf
            return "Non ho ancora formato concetti.", 0.3, 0.7
        if not mem_items:
            return f"Non ho trovato elementi specifici su {target}.", 0.2, 0.8
        items = []
        seen = set()
        for m in mem_items:
            content = (getattr(m, 'content', '') or '').strip()
            if content and len(content) > 5 and content not in seen:
                items.append(content)
                seen.add(content)
        if not items:
            return f"Non ho trovato elementi specifici su {target}.", 0.2, 0.8
        if len(items) == 1:
            return items[0], 0.7, 0.1
        list_item = max(items, key=lambda x: x.count(",") + x.count(":") if len(x) < 300 else 0)
        if list_item and list_item.count(",") >= 3:
            return list_item, 0.7, 0.1
        numbered = "\n".join(f"{i+1}. {item}" for i, item in enumerate(items[:10]))
        return f"Ecco gli elementi su {target}:\n{numbered}", 0.7, 0.1

    def _build_count_answer(self, query: str, embedding: np.ndarray,
                            concepts: List[str], entities: List[str],
                            mem_items: List, reasoning_output: Any,
                            sufficiency: Dict[str, Any],
                            lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                            question_type: str,
                            intent_result: Optional[IntentResult] = None,
                            normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        target = entities[0].capitalize() if entities else ""
        query_plan = normalized.query_plan if normalized else None

        # ── STEP 0: Questions about AEON's own knowledge → concept store ──
        scope = self._self_knowledge_scope(query, entities)
        if scope:
            count_result = self._count_self_knowledge(scope)
            if count_result:
                return count_result

        # ── STEP 0: a source states the number ──
        stated = conversational_turns.stated_count(query, self._kg)
        if stated:
            return stated, 0.6, 0.4

        # ── STEP 1: Try explicit fact retrieval ──
        fact_result = self._find_explicit_count_fact(
            query, entities, concepts, mem_items, query_plan)
        if fact_result:
            return fact_result

        # ── STEP 2: Knowledge Graph structured query ──
        kg_count_result = self._count_from_knowledge_graph(
            entities, concepts, query_plan)
        if kg_count_result:
            return kg_count_result

        # ── STEP 3: Fallback to filtered memory content ──
        subject = getattr(query_plan, 'subject', '') if query_plan else ''
        target_type = getattr(query_plan, 'target_type', '') if query_plan else ''

        items = []
        seen = set()
        for m in mem_items:
            content = (getattr(m, 'content', '') or '').strip()
            if content and len(content) > 5 and content not in seen:
                items.append(content)
                seen.add(content)

        # Filter by target_type if known
        if target_type:
            filtered = [c for c in items if target_type.lower() in c.lower()]
            if filtered:
                items = filtered

        list_items = [i for i in items if i.count(",") >= 2]
        if list_items and not target_type:
            best = max(list_items, key=lambda x: x.count(","))
            count = best.count(",") + 1
            conf = min(0.5, 0.3 + 0.02 * count)
            entity_label = subject.capitalize() if subject else target
            return f"{entity_label} contiene {count} elementi." if entity_label else f"Sono stati trovati {count} elementi.", conf, 1.0 - conf

        count = len(items)
        if count == 0:
            entity_label = subject.capitalize() if subject else target
            if entity_label:
                return (f"Non ho trovato elementi da contare su {entity_label}."), 0.2, 0.8
            return "Non ho trovato elementi.", 0.2, 0.8
        conf = min(0.5, 0.3 + 0.02 * count)
        entity_label = subject.capitalize() if subject else target
        return f"{entity_label} contiene {count} elementi." if entity_label else f"Sono stati trovati {count} elementi.", conf, 1.0 - conf

    def _find_explicit_count_fact(self, query: str, entities: List[str],
                                   concepts: List[str], mem_items: List,
                                   query_plan) -> Optional[Tuple[str, float, float]]:
        """Search for an explicit factual statement containing a count.

        Looks for patterns like:
          "Il sistema solare contiene otto pianeti"
          "There are 8 planets in the solar system"
        """
        target_type = getattr(query_plan, 'target_type', '') if query_plan else ''
        subject = getattr(query_plan, 'subject', '') if query_plan else ''

        # Italian/English number words
        number_words = {
            "zero": 0, "uno": 1, "una": 1, "un": 1, "due": 2, "tre": 3,
            "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8,
            "nove": 9, "dieci": 10, "undici": 11, "dodici": 12,
            "one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4,
            "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
            "ten": 10, "eleven": 11, "twelve": 12,
        }
        digit_pattern = re.compile(r'\b(\d+)\b')

        for item in mem_items:
            content = getattr(item, 'content', '') or ''
            _source = getattr(item, 'source', '') or ''
            item_conf = safe_confidence(getattr(item, 'confidence', 0.0), 0.5)
            content_lower = content.lower()

            # Relevance check: subject or target_type must appear
            if subject and subject.lower() not in content_lower:
                if target_type and target_type.lower() not in content_lower:
                    continue

            # Try to find a number (digit or word)
            number = None
            digit_match = digit_pattern.search(content)
            if digit_match:
                try:
                    number = int(digit_match.group(1))
                except ValueError:
                    pass
            else:
                counting_verbs = (
                    r'\b(ha|hanno|contiene|contengono|ci\s+sono|c[íì]\s+sono|'
                    r'has|have|contains|contain|there\s+are|there\s+is|'
                    r'con|with|composto\s+da|formato\s+da)\b'
                )
                has_counting_verb = re.search(counting_verbs, content_lower)
                for word, val in number_words.items():
                    if len(word) <= 1 and val == 1:
                        continue
                    if word in ("un", "uno") and val == 1:
                        continue
                    if word == "una" and val == 1 and not has_counting_verb:
                        continue
                    pattern = r'\b' + word + r'\b'
                    if re.search(pattern, content_lower):
                        number = val
                        break

            if number is not None and number > 0:
                # Build a rich answer
                name_map = {
                    "pianeta": "pianeti",
                    "planet": "planets",
                    "satellite": "satelliti",
                    "stella": "stelle",
                    "star": "stars",
                    "moon": "lune",
                    "luna": "lune",
                }
                plural_type = name_map.get(target_type, target_type + "i" if target_type else "")
                if not plural_type:
                    plural_type = target_type

                entity_label = subject.capitalize() if subject else entities[0].capitalize() if entities else ""
                if entity_label:
                    answer = f"{entity_label} contiene {number} {plural_type if plural_type else 'elementi'}."
                else:
                    answer = f"Sono {number} {plural_type if plural_type else 'elementi'}."

                conf = min(0.95, item_conf + 0.2)
                return answer, conf, 1.0 - conf

        return None

    def _count_from_knowledge_graph(self, entities: List[str],
                                     concepts: List[str],
                                     query_plan) -> Optional[Tuple[str, float, float]]:
        """Query the Knowledge Graph for typed count results."""
        kg = self._kg
        if not kg:
            return None

        subject = getattr(query_plan, 'subject', '') if query_plan else ''
        relation = getattr(query_plan, 'relation', '') if query_plan else ''
        target_type = getattr(query_plan, 'target_type', '') if query_plan else ''

        if not subject:
            return None

        try:
            if hasattr(kg, 'get_related'):
                related = kg.get_related(subject=subject, relation=relation,
                                         target_type=target_type)
                if related:
                    count = len(related)
                    names = [r.get("node", {}).get("label", "") for r in related
                             if r.get("node", {}).get("label", "")]
                    names = [n for n in names if n]

                    if names:
                        name_list = ", ".join(names[:8])
                        if count > 8:
                            name_list += f" e altri {count - 8}"
                        answer = f"{subject.capitalize()} contiene {count} {target_type if target_type else 'elementi'}: {name_list}."
                    else:
                        answer = f"{subject.capitalize()} contiene {count} {target_type if target_type else 'elementi'}."
                    return answer, 0.95, 0.05

            # Fallback: search nodes by type and check relation
            if hasattr(kg, 'find_nodes_by_type') and target_type:
                _typed_nodes = kg.find_nodes_by_type(target_type)
                if subject and hasattr(kg, 'find_node'):
                    subject_node = kg.find_node(subject)
                    if subject_node and hasattr(kg, 'get_neighbors'):
                        neighbors = kg.get_neighbors(subject_node.id)
                        typed_related = [
                            n for nid, n in neighbors.items()
                            if n.get("node", {}).get("type", "") == target_type
                        ]
                        count = len(typed_related)
                        if count > 0:
                            answer = f"{subject.capitalize()} contiene {count} {target_type if target_type else 'elementi'}."
                            return answer, 0.90, 0.10
        except Exception as e:
            log.debug(f"KG count error for '{subject}': {e}", exc_info=True)

        return None

    def _build_inventory_answer(self, query: str, embedding: np.ndarray,
                                concepts: List[str], entities: List[str],
                                mem_items: List, reasoning_output: Any,
                                sufficiency: Dict[str, Any],
                                lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                question_type: str,
                                intent_result: Optional[IntentResult] = None,
                                normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        """Build a knowledge inventory from memory and KG."""
        domains = set()
        known_entities = set()
        sources = set()
        for m in mem_items:
            content = (getattr(m, 'content', '') or '').strip()
            source = getattr(m, 'source', '') or ''
            if source:
                sources.add(source)
            # Extract potential domain labels from content
            if content and len(content) > 3:
                words = content.split()
                if len(words) <= 5:
                    known_entities.add(content)
                elif ":" in content:
                    domain = content.split(":")[0].strip()
                    if domain:
                        domains.add(domain)

        kg_nodes = kg_result.get("nodes", [])
        for node in kg_nodes:
            label = node.get("label", node.get("id", ""))
            if label:
                known_entities.add(label)

        if not domains and not known_entities:
            return "Non ho ancora conoscenze memorizzate. Chiedimi qualcosa o insegnami nuovi concetti.", 0.3, 0.7

        parts = []
        if domains:
            parts.append("Domini: " + ", ".join(sorted(domains)[:10]))
        if known_entities:
            parts.append("Entità: " + ", ".join(sorted(known_entities)[:15]))
        if sources:
            parts.append("Fonti: " + ", ".join(sorted(sources)[:5]))

        answer = "Ecco cosa conosco:\n" + "\n".join(parts)
        conf = min(0.95, 0.5 + 0.05 * len(known_entities))
        return answer, conf, max(0.05, 1.0 - conf)

    def _build_fact_lookup_answer(self, query: str, embedding: np.ndarray,
                                   concepts: List[str], entities: List[str],
                                   mem_items: List, reasoning_output: Any,
                                   sufficiency: Dict[str, Any],
                                   lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                   question_type: str,
                                   intent_result: Optional[IntentResult] = None,
                                   normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        if reasoning_output is not None:
            conclusion = getattr(reasoning_output, 'conclusion', None) or str(reasoning_output)
            if conclusion and len(conclusion) > 10:
                return str(conclusion), _produced_confidence(reasoning_output, 0.7), 0.1
        topic = _abstention_topic(query, entities, concepts)
        if topic:
            graph_ans = self._graph_concept_answer(topic, query)
            if graph_ans is not None:
                return graph_ans
            return self._build_clean_insufficient_answer([topic], [topic]), 0.1, 0.9
        missing = self._get_meaningful_missing(sufficiency, entities, concepts)
        return self._build_clean_insufficient_answer(missing, entities), 0.1, 0.9

    def _build_comparison_answer(self, query: str, embedding: np.ndarray,
                                  concepts: List[str], entities: List[str],
                                  mem_items: List, reasoning_output: Any,
                                  sufficiency: Dict[str, Any],
                                  lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                  question_type: str,
                                  intent_result: Optional[IntentResult] = None,
                                  normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        if reasoning_output is not None:
            conclusion = getattr(reasoning_output, 'conclusion', None) or str(reasoning_output)
            if conclusion and len(conclusion) > 10:
                return str(conclusion), _produced_confidence(reasoning_output, 0.7), 0.1
        if entities:
            a, b = entities[0], entities[1] if len(entities) > 1 else ""
            ans_a = self._graph_concept_answer(a, query)
            ans_b = self._graph_concept_answer(b, query) if b else None
            if ans_a is not None or ans_b is not None:
                lines = []
                if ans_a is not None:
                    lines.append(f"**{a.capitalize()}**\n{ans_a[0]}")
                if ans_b is not None:
                    lines.append(f"**{b.capitalize()}**\n{ans_b[0]}")
                missing = [t for t in (a, b) if t and not
                           (self._kg and self._kg.find_node(t))]
                if missing:
                    lines.append(
                        f"Non ho ancora appreso conoscenze su {', '.join(missing)}.")
                conf = max(0.3, ans_a[1] if ans_a is not None else ans_b[1])
                return "Confronto:\n" + "\n\n".join(lines), conf, 1.0 - conf
        missing = self._get_meaningful_missing(sufficiency, entities, concepts)
        return self._build_clean_insufficient_answer(missing, entities), 0.1, 0.9

    def _reasoning_conclusion_text(self, reasoning_output: Any) -> str:
        """Extract a real reasoning conclusion.

        Never returns the object repr: a ReasoningTrace without a
        conclusion is not an answer, so a "perché X?" query without
        sufficient relational knowledge falls back to the Knowledge
        Graph explanation instead of dumping the trace object."""
        if reasoning_output is None:
            return ""
        conclusion = getattr(reasoning_output, "conclusion", None)
        if isinstance(conclusion, str) and len(conclusion.strip()) > 10:
            return conclusion.strip()
        if isinstance(reasoning_output, str) and len(reasoning_output.strip()) > 10:
            return reasoning_output.strip()
        return ""

    def _answer_conclusion_text(self, reasoning_output: Any) -> str:
        """The conclusion as an answer: predicates verbalised, not identifiers.

        The symbolic form stays available to the pipeline; only the text a user
        reads is rendered in Italian ("Norvalia fa parte di Europa", not
        "Norvalia part_of Europa").
        """
        return verbalize_conclusion(self._reasoning_conclusion_text(reasoning_output))

    def _reasoning_trace_is_responsive(self, trace: Any, query: str,
                                       topic: Optional[str]) -> bool:
        """Is this REASONING_ENGINE conclusion a genuine semantic output for
        THIS query?

        The generic ReasoningEngine is query-agnostic in its selection: it
        enumerates every edge of the topic and credits the highest-confidence
        inference (`reasoning_engine.py:118-125`), so a bare taxonomic echo such
        "<topic> is_a <unrelated>" is credited as the answer to "why/what does
        <topic> do?" — irrelevant to what the query actually asks. MEMORY_DEDUCTION
        already enforces query relevance in `deduce()` (`reasoning_module.py:54`),
        which leaves the engine with no pressure to stay on-topic.

        This applies the SAME deterministic principle to the generic engine: the
        conclusion must share a content token with the query that is NOT part of
        the topic already named. Reuses `_meaningful_tokens` (local, no LLM), so
        it is byte-deterministic. A query that asks nothing beyond the topic
        ("Ultimate Raspberry") keeps the legacy behaviour (always responsive) —
        an empty focus tokenizes to nothing and cannot be a negative signal.
        """
        text = self._reasoning_conclusion_text(trace)
        if not text:
            return False
        from core.reasoning_module import _meaningful_tokens

        focus = _meaningful_tokens(query) - _meaningful_tokens(topic or "")
        if not focus:
            return True
        return bool(_meaningful_tokens(text) & focus)

    def _strategy_output_confidence(self, output: Any) -> float:
        """Extract the strategy's real, runtime-produced confidence.

        Alternative-strategy outputs carry confidence produced by their own
        execution:
          - ReasoningTrace   → overall_confidence (mean of inference confidences)
          - ReasoningOutput  → confidence (derived from matched premises)
        If no recognized confidence signal exists, 0.0 is used and documented
        as "no confidence signal" (never an arbitrary value like 0.5).
        """
        if output is None:
            return 0.0
        if hasattr(output, "overall_confidence"):
            value = output.overall_confidence
        elif hasattr(output, "confidence"):
            value = output.confidence
        else:
            return 0.0
        try:
            return float(value or 0.0)
        except (TypeError, ValueError):
            return 0.0

    def _record_rejected_reasoning_attempts(self, domain: str, query: str,
                                            attempts: List[Dict[str, Any]]) -> None:
        """Record each rejected reasoning attempt as a REAL failed outcome.

        An executable strategy that produced a conclusion which does not
        address what the query asks beyond its topic is a genuine failed
        attempt: it is recorded on the reasoning-policy store as a failure
        (quality from the canonical failure formula, the trace's own produced
        confidence as the measured value) so the store's ledger reflects the
        real execution instead of crediting the strategy with a responsive
        peer's success. No reuse event is fabricated; the provenance
        (event_id/source_id) is derived from the real attempt. Never raises
        into the reasoning path.
        """
        policy = getattr(self, "_reasoning_policy", None)
        if policy is None or not attempts:
            return
        try:
            from core.behavioral_adaptation import outcome_quality
        except Exception:  # pragma: no cover - import guard
            return
        for attempt in attempts:
            strategy = str((attempt or {}).get("strategy") or "")
            if not strategy:
                continue
            conf = (attempt or {}).get("confidence")
            try:
                sig = f"rej:{domain}|{strategy}|{query}".encode("utf-8")
                event_id = "rej_" + hashlib.sha1(sig).hexdigest()[:16]
                quality = outcome_quality("failure", None, conf, evidence_strength=1.0)
                policy.record_outcome(
                    domain, strategy,
                    sign="failure", quality=quality,
                    event_id=event_id, source_id=str(domain or ""),
                )
            except Exception as exc:
                log.debug("record rejected reasoning attempt failed: %s", exc)

    def _build_causal_answer(self, query: str, embedding: np.ndarray,
                              concepts: List[str], entities: List[str],
                              mem_items: List, reasoning_output: Any,
                              sufficiency: Dict[str, Any],
                              lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                              question_type: str,
                              intent_result: Optional[IntentResult] = None,
                              normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        if reasoning_output is not None:
            conclusion = self._answer_conclusion_text(reasoning_output)
            if conclusion:
                return conclusion, _produced_confidence(reasoning_output, 0.7), 0.1
        topic = _abstention_topic(query, entities, concepts)
        if topic:
            graph_ans = self._graph_concept_answer(topic, query)
            if graph_ans is not None:
                return graph_ans
            return self._build_clean_insufficient_answer([topic], [topic]), 0.1, 0.9
        missing = self._get_meaningful_missing(sufficiency, entities, concepts)
        return self._build_clean_insufficient_answer(missing, entities), 0.1, 0.9

    def _build_deduction_answer(self, query: str, embedding: np.ndarray,
                                 concepts: List[str], entities: List[str],
                                 mem_items: List, reasoning_output: Any,
                                 sufficiency: Dict[str, Any],
                                 lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                 question_type: str,
                                 intent_result: Optional[IntentResult] = None,
                                 normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        if reasoning_output is not None:
            conclusion = self._answer_conclusion_text(reasoning_output)
            if conclusion:
                return conclusion, _produced_confidence(reasoning_output, 0.7), 0.1
        topic = entities[0] if entities else concepts[0] if concepts else "this"
        return f"Per deduzione logica, partendo dalle premesse disponibili su {topic}, la conclusione più probabile è...", 0.5, 0.3

    def _build_simulation_answer(self, query: str, embedding: np.ndarray,
                                  concepts: List[str], entities: List[str],
                                  mem_items: List, reasoning_output: Any,
                                  sufficiency: Dict[str, Any],
                                  lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                  question_type: str,
                                  intent_result: Optional[IntentResult] = None,
                                  normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        # The graph-backed simulation (core.what_if) replaces this answer when the
        # premise names a known concept. Otherwise there is nothing to simulate
        # from, and saying so is the answer: no generic outcome is invented.
        topic = _abstention_topic(query, entities, concepts)
        about = f" su {topic}" if topic else ""
        answer = (
            f"{ABSTENTION_LEAD}\n\n"
            f"Simulazione non possibile: non trovo nel grafo un concetto noto{about} "
            "da cui seguire relazioni causali o di dipendenza."
        )
        return answer, 0.15, 0.85

    def _build_hypothesis_answer(self, query: str, embedding: np.ndarray,
                                  concepts: List[str], entities: List[str],
                                  mem_items: List, reasoning_output: Any,
                                  sufficiency: Dict[str, Any],
                                  lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                  question_type: str,
                                  intent_result: Optional[IntentResult] = None,
                                  normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        if reasoning_output is not None:
            conclusion = self._answer_conclusion_text(reasoning_output)
            if conclusion and len(conclusion) > 10:
                return str(conclusion), 0.7, 0.1
        topic = entities[0] if entities else concepts[0] if concepts else "this"
        return f"Possibile ipotesi su {topic}: sulla base delle informazioni disponibili, si può formulare l'ipotesi che...", 0.4, 0.4

    def _build_learning_answer(self, query: str, embedding: np.ndarray,
                                concepts: List[str], entities: List[str],
                                mem_items: List, reasoning_output: Any,
                                sufficiency: Dict[str, Any],
                                lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                question_type: str,
                                intent_result: Optional[IntentResult] = None,
                                normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        topic = _abstention_topic(query, entities, concepts)
        if topic:
            return f"Ho memorizzato le informazioni su {topic}. Posso utilizzarle per rispondere a domande future.", 0.8, 0.05
        return "Ho appreso la nuova informazione. Puoi chiedermi qualcosa in proposito.", 0.8, 0.05

    def _build_explanation_answer(self, query: str, embedding: np.ndarray,
                                   concepts: List[str], entities: List[str],
                                   mem_items: List, reasoning_output: Any,
                                   sufficiency: Dict[str, Any],
                                   lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                                   question_type: str,
                                   intent_result: Optional[IntentResult] = None,
                                   normalized: Optional[NormalizedQuery] = None) -> Tuple[str, float, float]:
        if reasoning_output is not None:
            conclusion = self._answer_conclusion_text(reasoning_output)
            if conclusion:
                return conclusion, 0.7, 0.1
        topic = _abstention_topic(query, entities, concepts)
        if topic:
            graph_ans = self._graph_concept_answer(topic, query)
            if graph_ans is not None:
                return graph_ans
            return self._build_clean_insufficient_answer([topic], [topic]), 0.1, 0.9
        if sufficiency.get("knowledge_available", False) and (concepts or entities):
            topic = entities[0] if entities else concepts[0]
            return f"Ecco cosa so su {topic}: ...", 0.4, 0.3
        missing = self._get_meaningful_missing(sufficiency, entities, concepts)
        return self._build_clean_insufficient_answer(missing, entities), 0.1, 0.9

    def _build_general_answer(self, query: str, embedding: np.ndarray,
                               concepts: List[str], entities: List[str],
                               mem_items: List, reasoning_output: Any,
                               sufficiency: Dict[str, Any],
                               lang_result: Dict[str, Any], kg_result: Dict[str, Any],
                               question_type: str,
                               intent_result: Optional[IntentResult] = None,
                               normalized: Optional[NormalizedQuery] = None,
                               resolved_concepts: Optional[List[str]] = None,
                               unresolved_terms: Optional[List[str]] = None) -> Tuple[str, float, float]:
        if reasoning_output is not None:
            conclusion = self._answer_conclusion_text(reasoning_output)
            if conclusion:
                return conclusion, 0.7, 0.1
        topic = (resolved_concepts or [None])[0] or _abstention_topic(query, entities, concepts)
        if topic:
            graph_ans = self._graph_concept_answer(topic, query)
            if graph_ans is not None:
                return graph_ans
            return (
                self._build_clean_insufficient_answer(
                    unresolved_terms or [topic], entities,
                    resolved_concepts=resolved_concepts,
                    unresolved_terms=unresolved_terms,
                    query=query,
                ),
                0.1, 0.9,
            )
        if sufficiency.get("knowledge_available", False) and (concepts or entities):
            topic = entities[0] if entities else concepts[0]
            return f"Based on available knowledge, {topic} is a concept in the knowledge base.", 0.4, 0.3
        missing = self._get_meaningful_missing(sufficiency, entities, concepts)
        return self._build_clean_insufficient_answer(
            missing, entities,
            resolved_concepts=resolved_concepts,
            unresolved_terms=unresolved_terms,
            query=query,
        ), 0.1, 0.9

    def _infer_topic(self, query: str) -> str:
        """Extract the likely concept topic from a bare "cos'è X?" query."""
        q = query.strip().strip("?¿!.")
        if not q:
            return ""
        q = re.sub(
            r"^(cos'?\s*è|che\s+cos'?\s*è|cosa\s+(?:è|e'|e)\s+|che\s+cosa\s+è\s+|"
            r"what\s+is\s+|what's\s+|what\s+are\s+|explain\s+|spiegami\s+|"
            r"spiega\s+|mi\s+spieghi\s+|descrivi\s+|definisci\s+)",
            "", q, flags=re.I,
        )
        q = q.strip()
        if not q:
            return ""
        tokens = [t for t in q.split() if len(t) > 2]
        if not tokens:
            return q
        stop = {"della", "delle", "degli", "del", "dello", "che", "per", "come",
                "cosa", "quale", "quali", "con", "senza", "anche", "nel", "nella"}
        meaningful = [t for t in tokens if t.lower() not in stop]
        candidate = meaningful[-1] if meaningful else tokens[-1]
        return candidate.strip(".,;:!?")

    def _attach_kg_provenance(self, result: Dict[str, Any],
                              resolved_concepts: Optional[List[str]],
                              query: str) -> None:
        topic = (resolved_concepts or [None])[0]
        if not topic or self._semantic_memory is None:
            return
        try:
            view = self._semantic_memory.get(topic)
            if not getattr(view, "exists", False):
                return
        except Exception:
            return
        graph_answer = self._graph_concept_answer(topic, query)
        result["external_sources"] = self._count_kg_sources(view)
        result["provenance"] = self._build_kg_provenance(topic, view, graph_answer)

    def _conflict_clause(self, topic: str, relations: List[Dict[str, Any]]) -> str:
        """Declare a conflict the certified semantics still demonstrates.

        Only candidates in the ``conflicting`` state whose verdict is effective
        today count: a compatible or superseded legacy verdict declares nothing.
        Both claims are quoted so the reader sees what disagrees.
        """
        store = getattr(self, "_candidate_store", None)
        if store is None or not hasattr(store, "list_by_state"):
            return ""
        wanted = str(topic or "").strip().casefold()
        clauses: List[str] = []
        for candidate in store.list_by_state("conflicting", limit=2000):
            if str(candidate.subject).strip().casefold() != wanted:
                continue
            if not effective_conflict(candidate):
                continue
            phrase = phrase_for(candidate.predicate, "out")
            held = [
                str(r.get("target")) for r in relations
                if r.get("relation_type") == candidate.predicate and r.get("direction") == "out"
            ]
            claims = list(dict.fromkeys(held + [str(candidate.object)]))
            clauses.append(
                f"Attenzione, le fonti sono in conflitto: {candidate.subject} "
                f"{phrase} {' oppure '.join(claims)} (fonte in contrasto: {candidate.source})."
            )
        return " ".join(sorted(clauses))

    def _graph_concept_answer(self, topic: str,
                              query: str = "") -> Optional[Tuple[str, float, float]]:
        """Knowledge Query Engine: answer from the Knowledge Graph only.

        Composes definition, relations, facts, inferences, examples, code,
        reasonings and procedures from the SelfMemoryView. Hypotheses are
        never included. Each section carries its own sources. Returns None
        when the concept does not exist in the graph (the caller must not
        invent knowledge).
        """
        if not topic or self._kg is None or self._semantic_memory is None:
            return None
        node = self._kg.find_node(topic)
        if node is None:
            return None
        view = self._semantic_memory.get(topic)
        if not view.exists:
            return None
        # The answer names the concept with its canonical label: the query term
        # is lowercase ("python") and inserting it verbatim produced "Inoltre
        # python …" (report 2026-12-13). The view is still resolved by the query
        # term; only the wording uses the graph's label.
        label = str(getattr(node, "label", "") or topic)
        if _is_only_the_head(label, query):
            return None
        # The wording follows the evidence, not the stored predicate:
        # ``normalize_relation`` fixes the legacy passive "X is used for Y" that
        # was extracted as the reversed ``X uses Y``, and an anaphoric source
        # ("il libro") is not a concept the answer can name.
        relations = [normalize_relation(r, label) for r in (view.relations or [])]
        relations = [r for r in relations if not is_anaphoric_subject(r, label)]
        has_substance = any([
            view.definition,
            view.known_facts,
            view.relations,
            view.derived_knowledge,
            view.code_examples,
            view.examples,
            view.reasonings,
            view.procedures,
        ])
        if not has_substance:
            return None

        def _fmt_sources(source_list):
            """Registered provenance of the node, as a trailing clause.

            ``view.documents`` holds the node's registered source strings
            (e.g. ``file:UR field manual.pdf``); ``sources_detail`` may hold
            dicts. Both shapes are accepted so the clause never crashes and
            never prints an empty "(fonti: )". Returning "" means "no
            registered provenance" — the caller then omits the clause
            entirely rather than claiming one.
            """
            names: List[str] = []
            for s in source_list or []:
                if not s:
                    continue
                if isinstance(s, str):
                    names.append(s.strip())
                elif isinstance(s, dict):
                    n = s.get("source") or s.get("url") or s.get("author")
                    if n:
                        names.append(str(n).strip())
            names = [n for n in dict.fromkeys(names) if n]
            if not names:
                return ""
            return f" (fonti: {', '.join(names)})"

        _desc = (view.definition or "").strip()
        # "Concetto: Python" is a writer's placeholder, not a definition. It is
        # dropped here (historical rows stay untouched); when no real sentence
        # exists the answer states only what the graph actually supports.
        if is_placeholder_definition(_desc, label):
            _desc = ""

        def _content_tokens(text: str):
            return set(re.findall(r"[a-zà-ù]+", text.lower())) - _NON_SEMANTIC_TOKENS

        sentences = _flatten_sentences(_desc)
        def_text_lower = _desc.lower()
        if view.known_facts:
            seen_all = {s.lower().strip() for s in sentences}
            for f in view.known_facts[:12]:
                for s in _flatten_sentences(f["content"]):
                    key = s.lower().strip()
                    if key in seen_all:
                        continue
                    toks = _content_tokens(s)
                    if toks:
                        covered = sum(1 for t in toks if t in def_text_lower)
                        if covered / len(toks) >= 0.75:
                            continue
                    seen_all.add(key)
                    sentences.append(s)
        _extracted = _extracted_class()
        _conflict = self._conflict_clause(label, relations)
        _lead = (_conflict
                 or yes_no_lead(label, relations, query, _extracted, careful=careful())
                 or wh_answer_lead(label, relations, query, _extracted, careful=careful())
                 or wh_absence_lead(label, relations, query)
                or ("" if _desc else no_definition_lead(label, relations, query)))
        if _lead == NOT_CONFIRMED_LEAD or _lead.startswith("Sì:"):
            # No direct edge, but extracted edges may chain the two (syllogism),
            # or a stated disjointness may contradict the direct "Sì".
            _deduced = deduction_lead(query, self._kg)
            if _deduced.startswith(CONTRADICTION_LEAD) or _lead == NOT_CONFIRMED_LEAD:
                _lead = _deduced or _lead
        # A lead stating an absence asserts nothing about the topic.
        _absence_lead = _lead in (NOT_CONFIRMED_LEAD, WH_ABSENT_LEAD.format(topic=label),
                                  NO_DEFINITION_LEAD.format(topic=label))
        # Read by the caller: whether the graph itself answers what was asked.
        self._last_lead = "" if _lead == NO_DEFINITION_LEAD.format(topic=label) else _lead
        self._lead_answers = (bool(_lead) and not _absence_lead
                              and _lead != WH_NO_DATE_LEAD.format(topic=label))
        if self._lead_answers and not self._is_the_kind_asked(query, _lead, relations):
            self._last_lead, self._lead_answers = "", False
        self._last_conflict = bool(_conflict)
        _declared: List[str] = []
        if relations:
            # The evidence class travels with each relation (RC-8 / FASE F).
            # A relation is stated plainly only when the single census
            # classifier found NO generated-template trace for it — and, for
            # ``is_a``, only when the source sentence really says "subject is
            # target". "Python è il linguaggio principale per programmare
            # Ultimate Raspberry" is not "Python is Ultimate Raspberry": that
            # edge is declared as unsupported instead of being asserted through
            # the generic phrase. If the census cannot be imported nothing
            # matches, so every relation is declared: the failure direction is
            # always "claim less", never "claim more".
            backed: List[Dict[str, Any]] = []
            unsupported: List[Dict[str, Any]] = []
            unbacked: List[Dict[str, Any]] = []
            for r in relations:
                if r.get("evidence_class") != _extracted:
                    unbacked.append(r)
                elif not is_affirmed(r, label):
                    unsupported.append(r)
                else:
                    backed.append(r)
            if backed:
                # A relation the lead already stated is not repeated: the wh
                # answer opened with "Python è linguaggio di programmazione"
                # and the relation sentence said it again (report 2026-12-13).
                fresh = [
                    r for r in backed
                    if not (_lead and ((r.get("relation_type") == "is_a"
                                        and r.get("direction") != "in"
                                        and str(r.get("target") or "").lower() in _lead.lower())
                                       or verbalises_relation(
                        _lead, str(r.get("relation_type") or ""),
                        r.get("direction"), str(r.get("target") or ""))
                        # stated from the other end: "Tokyo è la capitale di Giappone"
                        or (r.get("direction") == "in" and verbalises_relation(
                            _lead, str(r.get("relation_type") or ""), "out", label)
                            and str(r.get("target") or "").lower() in _lead.lower())))
                ]
                _rel_sentence = relations_sentence(label, fresh, query)
                if _rel_sentence and not (sentences or _desc or _lead):
                    # Nothing comes before it: "Inoltre" would open the answer.
                    _rel_sentence = _rel_sentence.removeprefix("Inoltre ")
                elif _rel_sentence and _absence_lead and not (sentences or _desc):
                    # After "il grafo non contiene" a fact is a contrast, not an addition.
                    _rel_sentence = "Registra però che " + _rel_sentence.removeprefix("Inoltre ")
                if _rel_sentence:
                    sentences.append(_rel_sentence)
            # One declared relation is announced in the singular, the clause
            # after the targets, without a second "inoltre" (report 2026-12-17).
            if unbacked:
                _declared.extend(s for s in [_declared_relations(
                    unbacked,
                    "ma senza una frase estratta a supporto e quindi non verificata",
                    "ma senza una frase estratta a supporto e quindi non verificate")] if s)
            if unsupported:
                _declared.extend(s for s in [_declared_relations(
                    unsupported,
                    "ma la frase della fonte non la afferma",
                    "ma la frase della fonte non le afferma")] if s)
            sentences.extend(_declared)
        if view.derived_knowledge:
            for d in view.derived_knowledge[:4]:
                for s in _flatten_sentences(d["content"]):
                    sentences.append(s)

        extra = []
        for e in (view.examples or [])[:3]:
            if _looks_like_codeish(e):
                extra.append(f"Riporto un esempio:\n```\n{e[:300]}\n```")
        if extra:
            sentences.append(" ".join(extra))

        body = " ".join(_join_sentences(_dedupe_preserve(sentences)))
        # Nothing asserted (only declared relations, or a statement of absence):
        # the answer is an abstention and must read as one (report 2026-12-19).
        _asserted = (bool(_desc) or any(s not in _declared for s in sentences)
                     or (bool(_lead) and not _absence_lead))
        _abstain = not _asserted and (bool(_declared) or _absence_lead)
        if _abstain and _lead in ("", NO_DEFINITION_LEAD.format(topic=label)):
            _lead = f"Il grafo non contiene informazioni verificate su {label}."
        # Provenance of the knowledge being cited. Omitted when the node has no
        # registered source: the answer never invents one. The evidence CLASS of
        # each relation is declared above (extracted vs unverified), so a reader
        # can tell what is quoted from a document and what is not.
        # ``getattr``: a view without the field has no registered provenance,
        # which is exactly the "omit the clause" case.
        prov = _fmt_sources(getattr(view, "documents", None))
        if _desc:
            intro = f"{_opening_for(label)} {_capitalize(body)}{prov}"
            if _lead:
                intro = f"{_lead} {intro}"
        else:
            # No real definition (the row only carried the historical
            # "Concetto: X" placeholder): do not announce an explanation that
            # does not exist. The answer is the direct lead plus what the graph
            # actually supports.
            pieces = [piece for piece in (_lead, _capitalize(body)) if piece]
            if _abstain:
                prov = ""  # sources of unverified relations do not back an abstention
            intro = (" ".join(pieces) + prov if pieces
                     else f"Non ho una definizione registrata per {label}.{prov}")
        # A topic the query did not name was resolved from a semantic neighbour
        # (RC-8 / FASE F). Declare it: the answer must never look as if the
        # asked term itself had been found. Only added for a non-empty query
        # whose content tokens do not cover the topic, so answers for
        # exactly-named concepts stay byte-identical.
        if query and not _topic_named_in_query(topic, query):
            if not _topic_near_query(topic, query):
                return None
            intro = f"{RESOLUTION_NOT_NAMED_NOTE.format(topic=topic)} {intro}"

        conf = max(0.3, min(0.95, view.overall_confidence or view.consolidation / 100.0))
        if _abstain:
            intro = f"{ABSTENTION_LEAD} {intro}"
            conf = min(conf, ABSTENTION_CONFIDENCE_CAP)
        return intro, conf, 1.0 - conf

    def _count_kg_sources(self, view: Any) -> int:
        """Count distinct consolidated sources backing the KG concept.

        Uses only real, document-like source fields on the SelfMemoryView;
        never ephemeral/hypothesis data. Returns 0 when no real sources exist.
        """
        names: set = set()
        for s in getattr(view, "sources_detail", None) or []:
            if isinstance(s, dict):
                name = s.get("source") or s.get("url") or s.get("author")
                if name:
                    names.add(str(name))
        for facts in (getattr(view, "known_facts", None) or []):
            if isinstance(facts, dict):
                name = facts.get("source") or facts.get("url")
                if name:
                    names.add(str(name))
        for d in (getattr(view, "derived_knowledge", None) or []):
            if isinstance(d, dict):
                name = d.get("source") or d.get("url")
                if name:
                    names.add(str(name))
        for doc in (getattr(view, "documents", None) or []):
            if doc:
                names.add(str(doc))
        return len(names)

    def _kg_confidence_breakdown(self, view: Any) -> Dict[str, float]:
        """Real confidence breakdown derived from the KG node's own signals.

        Distinct axes: source, evidence, coherence and reasoning; each maps to
        a real SelfMemoryView field, never a hardcoded constant.
        """
        source = 0.0
        sc = getattr(view, "source_confidence", None)
        if sc is not None:
            source = float(sc)
        evidence = 0.0
        oc = getattr(view, "overall_confidence", None)
        if oc is not None:
            evidence = float(oc)
        elif getattr(view, "consolidation", None) is not None:
            evidence = float(view.consolidation) / 100.0
        coeff = (source + evidence) / 2.0 if (source or evidence) else 0.0
        reasoning = 0.0
        ic = getattr(view, "inference_confidence", None)
        if ic is not None:
            reasoning = float(ic)
        return {
            "source": round(source, 4),
            "evidence": round(evidence, 4),
            "coherence": round(coeff, 4),
            "reasoning": round(reasoning, 4),
        }

    def _build_kg_provenance(
        self, domain: str, view: Any, graph_answer: Optional[Tuple[str, float, float]]
    ) -> Dict[str, Any]:
        """Canonical provenance for a Knowledge Graph answer.

        Producer: cognitive_router. Everything here descends from the real KG
        node (SelfMemoryView), not from the orchestrator's memory-only view.
        """
        cf = 0.0
        if graph_answer is not None and len(graph_answer) > 1:
            cf = safe_confidence(graph_answer[1])
        try:
            evidence = self._build_documentary_evidence([domain], None)
        except Exception:
            evidence = []
        return {
            "origin": "knowledge_graph",
            "concept": domain,
            "graph_knowledge": True,
            "confidence": cf,
            "sources": self._count_kg_sources(view),
            "consolidated": bool(getattr(view, "verified", False)),
            "evidence": evidence,
            "confidence_breakdown": self._kg_confidence_breakdown(view),
        }

    def _get_meaningful_missing(self, sufficiency: Dict[str, Any],
                                entities: List[str], concepts: List[str]) -> List[str]:
        """Return missing terms excluding linguistic operators."""
        raw = sufficiency.get("missing_information", concepts)
        return [t for t in raw if t.lower() not in _LINGUISTIC_OPERATORS and len(t) > 2]

    def _build_clean_insufficient_answer(self, missing: List[str], entities: List[str],
                                         resolved_concepts: Optional[List[str]] = None,
                                         unresolved_terms: Optional[List[str]] = None,
                                         partial_signals: bool = False,
                                         query: str = "") -> str:
        """Distinguish Missing Knowledge from Unknown Knowledge.

        - Domain known (canonical concept resolved) but relation/term
          unknown: 'Conosco il concetto X, ma ...'
        - Domain unknown: nothing resolved at all.
        - Partial signals present (memory items / candidates in progress):
          the state is 'preliminary', not 'no knowledge'.
        """
        # A concept the question does not name is a retrieval neighbour, not
        # something asked about: claiming to know it would answer another question.
        known = [c for c in (resolved_concepts or []) if c
                 and (not query or _topic_near_query(str(c), query))]
        # A term sharing words with a known concept is a fragment of it
        # ("raspberry usa" beside "Ultimate Raspberry"), not something unknown.
        known_words = {w for c in known for w in _topic_words(c)}
        unknown = [u for u in _clean_topic_terms(list(unresolved_terms or []), query)
                   if not set(_topic_words(u)) & known_words]
        payload = (unknown or _clean_topic_terms(list(missing or []), query)
                   or _clean_topic_terms(list(entities or []), query))
        payload = [t for t in payload if not set(_topic_words(t)) <= known_words]
        payload = [t for t in prefer_nominal_topic(payload, list(entities or []), query)
                   if not set(_topic_words(t)) <= known_words]

        if known and payload:
            known_str = ", ".join(known[:3])
            unknown_str = ", ".join(payload[:3])
            return (
                f"{ABSTENTION_LEAD} "
                f"Conosco il concetto {known_str}, ma non possiedo ancora "
                f"conoscenza consolidata relativa a {unknown_str} né relazioni "
                f"validate tra {known_str} e {unknown_str}."
            )
        if known and not payload:
            known_str = ", ".join(known[:3])
            return (
                f"{ABSTENTION_LEAD} "
                f"Conosco il concetto {known_str}, ma la conoscenza consolidata "
                f"disponibile non è sufficiente per rispondere alla richiesta."
            )
        if payload:
            concepts_str = ", ".join(payload[:3])
            if partial_signals:
                return (
                    f"{ABSTENTION_LEAD} "
                    f"La conoscenza su {concepts_str} è ancora preliminare: "
                    f"esistono segnali parziali (memoria o candidati in attesa "
                    f"di validazione) ma nessuna conoscenza consolidata "
                    f"sufficiente per rispondere con certezza."
                )
            return (
                f"{ABSTENTION_LEAD} "
                f"Non possiedo ancora conoscenza consolidata su {concepts_str}."
            )
        return (
            f"{ABSTENTION_LEAD} "
            "Non possiedo ancora conoscenza sufficiente per rispondere."
        )

    def _build_graceful_no_knowledge_answer(
        self, missing: List[str], entities: List[str],
        mode_result: Any, query: str = "",
    ) -> str:
        """Build a graceful answer when no knowledge exists, using ResponseMode context."""
        payload = (_clean_topic_terms(list(entities or []), query)
                   or _clean_topic_terms(list(missing or []), query))
        payload = prefer_nominal_topic(payload, list(entities or []), query)
        topic = ", ".join(payload[:3]) if payload else "questo argomento"
        return f"{ABSTENTION_LEAD} Non possiedo ancora conoscenza consolidata su {topic}."

    def _build_from_fragments(self, fused_knowledge: Any, mode_result: Any) -> str:
        """Build answer from fused knowledge fragments when direct answer generation fails."""
        fragments = fused_knowledge.fused_answer_fragments if hasattr(fused_knowledge, 'fused_answer_fragments') else []
        evidence = fused_knowledge.evidence if hasattr(fused_knowledge, 'evidence') else []

        if not fragments and not evidence:
            return ""

        parts = []
        if fragments:
            parts.append(fragments[0][:300])

        if evidence:
            top_evidence = evidence[0]
            content = getattr(top_evidence, 'content', '')
            if content and content not in parts[0] if parts else True:
                parts.append(content[:200])

        return " ".join(parts)[:500] if parts else ""

    def _run_reflection(self, query: str, embedding: np.ndarray,
                        answer: str, confidence: float, doubt: float,
                        reasoning_output: Any, mem_items: List,
                        sufficiency: Dict[str, Any]) -> Dict[str, Any]:
        if self._reflection:
            return self._reflection.reflect(
                question=query,
                embedding=embedding,
                candidate_answer=answer,
                confidence=confidence,
                doubt=doubt,
                reasoning_output=reasoning_output,
                memory_items=mem_items,
            )
        return {"answer_allowed": True, "knowledge_state": "unknown",
                "warnings": []}

    def _compute_confidence_breakdown(
        self, sufficiency: Dict[str, Any], mem_items: List,
        reasoning_output: Any, lang_result: Dict[str, Any],
        reasoning_status: str = "",
    ) -> Dict[str, float]:
        source_conf = safe_confidence(sufficiency.get("confidence", 0.0))
        confs = [safe_confidence(getattr(i, 'confidence', 0.5)) for i in mem_items]
        evidence_conf = float(np.mean(confs)) if confs else 0.0
        coherence_conf = safe_confidence((source_conf + evidence_conf) / 2) if mem_items else source_conf
        reasoning_conf = 0.0
        if reasoning_output is not None:
            rc = safe_confidence(getattr(reasoning_output, 'confidence', None))
            if rc is not None:
                reasoning_conf = rc

        return {
            "source": round(source_conf, 4),
            "evidence": round(evidence_conf, 4),
            "coherence": round(coherence_conf, 4),
            "reasoning": round(reasoning_conf, 4),
        }

    def _build_source_trace(self, mem_items: List, query_plan=None) -> List[Dict]:
        """Build a detailed source trace with confidence per item.

        Returns a list of dicts with source, fact, and confidence.
        """
        trace: List[Dict] = []
        for item in mem_items[:5]:
            content = getattr(item, 'content', '') or ''
            source = getattr(item, 'source', '') or ''
            conf = safe_confidence(getattr(item, 'confidence', 0.0))
            trace.append(annotate(
                {
                    "source": source,
                    "fact": content[:200] if content else "",
                    "confidence": conf,
                },
                CognitiveArtifactType.RETRIEVAL_CONTEXT,
                producer="cognitive_router",
                memory="retrieval",
                validation_level="",
                confidence=conf,
                provenance=source,
            ))
        return trace

    def _build_documentary_evidence(self, resolved_concepts: List[str],
                                    kg_result: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Evidence = verifiable origin of consolidated knowledge.

        Only document-like sources qualify (documents, books, articles,
        PEPs, manuals, repositories, datasets, official documentation).
        Temporary data (ephemeral memory, hypotheses, web cache,
        conversations) never appears here.
        """
        evidence: List[Dict[str, Any]] = []
        seen: set = set()
        try:
            if self._squ is not None:
                for label in (resolved_concepts or [])[:5]:
                    for item in self._squ.concept_evidence(label, limit=4):
                        name = item.get("source", "")
                        if not name or name.lower() in seen:
                            continue
                        seen.add(name.lower())
                        annotate(
                            item,
                            CognitiveArtifactType.VALIDATED_KNOWLEDGE,
                            producer="semantic_query_understanding",
                            memory="knowledge_graph",
                            validation_level="validated",
                            confidence=item.get("confidence"),
                            provenance=name,
                        )
                        evidence.append(item)
                        if len(evidence) >= 8:
                            return evidence
        except Exception:
            log.debug("documentary evidence build failed", exc_info=True)
        if not evidence:
            # Fallback: a validated Knowledge Graph node without detailed
            # sources is still consolidated evidence (node + provenance).
            for label in (resolved_concepts or [])[:5]:
                node = self._kg.find_node(label) if self._kg else None
                if node is None:
                    continue
                src_name = str(getattr(node, "source", "") or "").strip()
                if not src_name:
                    src_name = "knowledge_graph"
                if src_name.lower() in seen:
                    continue
                seen.add(src_name.lower())
                content = str(getattr(node, "description", "") or "").strip() or label
                evidence.append(annotate(
                    {
                        "source": src_name,
                        "source_type": "knowledge_graph",
                        "confidence": round(
                            float(getattr(node, "confidence", 0.5)), 3),
                        "content": content[:200],
                    },
                    CognitiveArtifactType.VALIDATED_KNOWLEDGE,
                    producer="semantic_query_understanding",
                    memory="knowledge_graph",
                    validation_level="validated",
                    confidence=getattr(node, "confidence", 0.5),
                    provenance=src_name,
                ))
                if len(evidence) >= 8:
                    return evidence
        return evidence

    def _consolidated_evidence_items(self, mem_items: List) -> List:
        """Evidence gate: only consolidated sources (validated documents,
        knowledge graph, consolidated knowledge) qualify as narrative
        evidence. Temporary/learning signals (hypotheses, patterns,
        ephemeral memory, curiosity, previous queries) are excluded."""
        if not mem_items:
            return []
        kept: List = []
        for item in mem_items:
            source = str(getattr(item, "source", "") or "")
            if not source or source.lower() in _EVIDENCE_SOURCE_NAMES:
                continue
            kept.append(item)
        return kept

    def _build_consultation_context(self, mem_items: List,
                                    query: str = "",
                                    normalized: Optional[NormalizedQuery] = None) -> List[Dict[str, Any]]:
        """Context = elements used during consultation: query terms,
        episodic/temporary memory, cache, conversation state. Context
        supports reasoning but is never evidence."""
        context: List[Dict[str, Any]] = []
        if query:
            context.append(annotate(
                {"type": "query", "content": query[:120]},
                CognitiveArtifactType.RETRIEVAL_CONTEXT,
                producer="cognitive_router",
                memory="query",
                validation_level="",
            ))
        if normalized is not None:
            for term in (getattr(normalized, "search_terms", None) or [])[:5]:
                context.append(annotate(
                    {"type": "query_term", "content": str(term)[:80]},
                    CognitiveArtifactType.RETRIEVAL_CONTEXT,
                    producer="query_normalizer",
                    memory="query",
                    validation_level="",
                ))
        for item in (mem_items or [])[:5]:
            source = str(getattr(item, "source", "") or "")
            if not source or source.lower() in _EVIDENCE_SOURCE_NAMES:
                continue
            context.append(annotate(
                {
                    "type": "temporary_memory",
                    "source": source,
                    "content": (str(getattr(item, "content", "")) or "")[:150],
                },
                CognitiveArtifactType.EPISODIC_MEMORY,
                producer="evolutionary_memory",
                memory="episodic",
                validation_level="",
                confidence=getattr(item, "confidence", 0.0),
                provenance=source,
            ))
        return context[:10]

    def _build_cognitive_reasoning(self, query: str,
                                   resolved_concepts: List[str],
                                   unresolved_terms: List[str],
                                   kg_result: Dict[str, Any],
                                   reasoning_output: Any = None,
                                   reasoning_status: str = "NOT_REQUIRED") -> Dict[str, Any]:
        """Reasoning as an understandable cognitive process: premises,
        inference, conclusion. Never debug messages."""
        premises: List[str] = []
        inference: str = ""
        conclusion: str = ""

        for label in (resolved_concepts or [])[:3]:
            node = None
            try:
                node = self._kg.find_node(label) if self._kg else None
            except Exception:
                node = None
            if node is None:
                continue
            description = (str(getattr(node, "description", "")) or "").strip()
            if description:
                premises.append(f"{label} è un concetto consolidato: {description[:140]}")
            facts = getattr(node, "facts", None) or []
            for fact in facts[:2]:
                content = str(getattr(fact, "content", "") or "").strip()
                if content:
                    premises.append(f"{label}: {content[:140]}")
        if not premises and resolved_concepts:
            premises.append(
                f"{', '.join(resolved_concepts[:3])} è presente nella memoria semantica consolidata."
            )
        if unresolved_terms:
            premises.append(
                f"La query riguarda {', '.join(unresolved_terms[:3])}."
            )

        if reasoning_output is not None:
            rule = "inferenza deduttiva dalle premesse estratte dalla memoria consolidata"
            conclusion = str(getattr(reasoning_output, "conclusion", "") or "")
            inference = (
                "Il ragionamento ha prodotto una conclusione basata sulle "
                "premesse estratte dalla memoria consolidata."
            )
        elif resolved_concepts and unresolved_terms:
            rule = "composizione parziale: dominio noto con relazione mancante verso i termini"
            known = ", ".join(resolved_concepts[:3])
            unknown = ", ".join(unresolved_terms[:3])
            inference = (
                f"La richiesta riguarda un dominio conosciuto ({known}), "
                f"ma la relazione con {unknown} non è presente nella memoria consolidata."
            )
            conclusion = (
                f"Le informazioni richieste su {unknown} non sono presenti nella "
                f"memoria consolidata; è stato registrato un Knowledge Gap per "
                f"acquisizione futura."
            )
        elif resolved_concepts:
            rule = "riconoscimento del dominio dalle premesse consolidate"
            known = ", ".join(resolved_concepts[:3])
            inference = (
                f"La richiesta riguarda un dominio conosciuto ({known})."
            )
            conclusion = (
                "La conoscenza consolidata disponibile non è sufficiente per "
                "una risposta completa."
            )
        elif unresolved_terms:
            rule = "riconoscimento di termini non risolti"
            unknown = ", ".join(unresolved_terms[:3])
            inference = (
                "La richiesta riguarda termini che non risolvono ad alcun "
                "concetto consolidato."
            )
            conclusion = (
                f"Non è presente conoscenza consolidata relativa a {unknown}; "
                f"è stato registrato un Knowledge Gap per acquisizione futura."
            )
        else:
            rule = "assenza di concetti risolti"
            inference = (
                "La richiesta non ha prodotto riferimenti a concetti consolidati."
            )
            conclusion = (
                "Non è possibile formulare un giudizio di conoscenza senza "
                "concetti risolti nella memoria semantica."
            )

        return annotate(
            {
                "premises": premises[:6],
                "rule": rule,
                "inference": inference,
                "conclusion": conclusion[:400],
                "status": reasoning_status,
            },
            CognitiveArtifactType.REASONING_TRACE,
            producer="reasoning_engine",
            memory="none",
            validation_level="",
            confidence=getattr(reasoning_output, "confidence", 0.0)
            if reasoning_output is not None else 0.0,
            provenance="",
        )

    def _compute_knowledge_status(
        self, sufficiency: Dict[str, Any], mem_items: List,
        confidence: float, reflection_result: Dict[str, Any],
    ) -> str:
        k_status = reflection_result.get("knowledge_state", "unknown")
        safe_conf = safe_confidence(confidence)
        if sufficiency.get("knowledge_available", False) and safe_conf >= 0.7:
            k_status = "validated"
        elif safe_conf >= 0.4:
            k_status = "hypothesis"
        else:
            k_status = "observation"
        return k_status

    def _build_certainty_rationale(
        self, k_status: str, confidence: float,
        mem_items: List, sufficiency: Dict[str, Any],
        kg_nodes: List, resolved_concepts: List[str],
    ) -> Optional[str]:
        """Explicit motivation when certainty is low despite coverage.

        High memory/context coverage with low consolidated support must
        never surface as an unexplained low/unknown certainty."""
        if k_status == "validated":
            return None
        has_signals = bool(mem_items) or bool(kg_nodes) or bool(resolved_concepts)
        if not has_signals:
            return None
        n_consolidated = len(self._consolidated_evidence_items(mem_items))
        if k_status == "observation":
            if not kg_nodes and not resolved_concepts and n_consolidated == 0:
                return (
                    f"La copertura della memoria e completa "
                    f"({len(mem_items)} elementi consultati), ma nessuna fonte "
                    "consolidata (nodi del Knowledge Graph o documenti validati) "
                    "supporta la risposta: la certezza resta bassa senza "
                    "conoscenza verificata."
                )
            return (
                "La certezza e osservativa: gli elementi consultati non "
                "raggiungono la soglia di consolidamento richiesta."
            )
        if k_status == "hypothesis":
            return (
                "La certezza e ipotetica: le evidenze disponibili non "
                "raggiungono la soglia di validazione consolidata."
            )
        return None

    def get_state(self) -> Dict[str, Any]:
        return {"ready": True, "total_traces": len(self._trace.get_all_traces())}

    def _run_alternative_strategy(self, strategy: str, query: str, concepts: List[str],
                                   mem_items: List, kg_result: Dict[str, Any]) -> Optional[Any]:
        if strategy == "REASONING_ENGINE" and self._reasoning_engine:
            try:
                trace = self._reasoning_engine.reason(
                    query, concepts,
                    ontology=self._ontology,
                    knowledge_graph=self._kg,
                )
                if trace is not None and self._reasoning_conclusion_text(trace):
                    return trace
            except Exception as exc:
                log_silent_error("cognitive_router", "alternative_strategy.re", exc=exc)
        elif strategy == "MEMORY_DEDUCTION" and self._reasoning_module and mem_items:
            try:
                premises = [(getattr(i, 'content', '') or '')[:100] for i in mem_items[:3]]
                if premises:
                    res = self._reasoning_module.deduce(premises, query)
                    if res is not None and self._reasoning_conclusion_text(res):
                        return res
            except Exception as exc:
                log_silent_error("cognitive_router", "alternative_strategy.md", exc=exc)
        return None

    def _maybe_explore_alternative(self, query: str, query_id: str,
                                   reasoning_output: Any, plan: Dict[str, Any],
                                   confidence: float, doubt: float,
                                   concepts: List[str], mem_items: List,
                                   kg_result: Dict[str, Any]) -> Dict[str, Any]:
        if reasoning_output is None:
            return {"executed": False, "reason": "no_s0_outcome"}
        # The comparison base must be the strategy that ACTUALLY produced S0.
        # This path's eligible set is (REASONING_ENGINE, MEMORY_DEDUCTION); when
        # the real primary is DOMAIN_COMPOSITION (Option A) reconstructing S0
        # from that filter would mislabel the producer as REASONING_ENGINE and
        # fabricate a comparison whose verdict credits an unbacked policy
        # outcome. There is no honest base to compare: skip.
        real_primary = str(plan.get("primary_strategy") or "")
        if real_primary and real_primary not in ("REASONING_ENGINE", "MEMORY_DEDUCTION"):
            plan["exploration"] = {
                "executed": False,
                "strategy": "",
                "status": "skipped",
                "reason": "s0_producer_not_in_comparison_base",
                "event_id": "",
            }
            return plan["exploration"]
        if self._strategy_exploration_policy is None or self._strategy_exploration_budget is None:
            return {"executed": False, "reason": "components_unavailable"}
        if self._strategy_comparison_store is None:
            return {"executed": False, "reason": "comparison_store_unavailable"}

        chosen = plan.get("chosen", [])
        output_strategies = [s for s in chosen if s in ("REASONING_ENGINE", "MEMORY_DEDUCTION")]
        if len(output_strategies) < 2:
            return {"executed": False, "reason": "no_alternative"}

        s0 = output_strategies[0]
        alternatives = output_strategies[1:]
        if not alternatives:
            return {"executed": False, "reason": "no_alternative"}

        s0_conclusion = self._reasoning_conclusion_text(reasoning_output) or ""
        # FASE 41 (G-3): quality is the REAL evidence-backed score produced by
        # the runtime (M1/M3 on the shared scale), not an output verbosity proxy.
        s0_ad = _adapt_strategy_evidence(reasoning_output, query, concepts)
        s0_quality = float(_assess_outcome_evidence(s0_ad).get("score") or 0.0)
        error = max(0.0, 1.0 - confidence)
        reasoning_quality = s0_quality

        policy_evidence: Dict[str, Any] = {}
        if self._reasoning_policy is not None and hasattr(self._reasoning_policy, "get_strategy_evidence"):
            try:
                policy_evidence = self._reasoning_policy.get_strategy_evidence(plan.get("domain", "general")) or {}
            except Exception:
                policy_evidence = {}

        exploration_history: Dict[str, Any] = {}
        decision = self._strategy_exploration_policy.authorize(
            context=plan.get("domain", "general"),
            strategy_s0=s0,
            alternatives=alternatives,
            confidence=confidence,
            doubt=doubt,
            error=error,
            reasoning_quality=reasoning_quality,
            policy_evidence=policy_evidence,
            exploration_history=exploration_history,
        )

        if not decision.authorized:
            plan["exploration"] = {
                "executed": False,
                "strategy": "",
                "status": "denied",
                "reason": decision.reason,
                "event_id": "",
            }
            return plan["exploration"]

        candidate = decision.candidate_strategy or alternatives[0]
        # S5 — contraction coupling (opt-in, default OFF): when
        # AEON_CONTRACTION_EXPLORATION_HOLD=1 and the behavioral
        # anti-oscillation barrier is holding this context (a reorder was
        # refused), freeze exploration through the budget so the two dynamics
        # contract together instead of re-testing the oscillation. Off by
        # default: default runtime behavior is unchanged.
        if os.environ.get("AEON_CONTRACTION_EXPLORATION_HOLD", "") == "1":
            rp = getattr(self, "_reasoning_policy", None)
            if rp is not None and hasattr(rp, "contraction_hold"):
                try:
                    if rp.contraction_hold(plan.get("domain", "general")) > 0:
                        self._strategy_exploration_budget.hold_contraction(
                            plan.get("domain", "general"))
                except Exception:
                    log.debug("contraction coupling skipped", exc_info=True)
        allowed, budget_reason = self._strategy_exploration_budget.authorize(candidate, plan.get("domain", "general"))
        if not allowed:
            plan["exploration"] = {
                "executed": False,
                "strategy": candidate,
                "status": "denied",
                "reason": f"budget:{budget_reason}",
                "event_id": "",
            }
            return plan["exploration"]

        s1_output = self._run_alternative_strategy(candidate, query, concepts, mem_items, kg_result)
        if s1_output is None:
            plan["exploration"] = {
                "executed": False,
                "strategy": candidate,
                "status": "failed",
                "reason": "s1_no_output",
                "event_id": "",
            }
            return plan["exploration"]

        s1_conclusion = self._reasoning_conclusion_text(s1_output) or ""
        s1_ad = _adapt_strategy_evidence(s1_output, query, concepts)
        # FASE 41 (G-3): same evidence-backed score as s0, on the same scale.
        s1_quality = float(_assess_outcome_evidence(s1_ad).get("score") or 0.0)
        s1_confidence = self._strategy_output_confidence(s1_output)

        s0_event_id = f"evt_s0_{query_id}"
        s1_event_id = f"evt_s1_{query_id}_{candidate}"

        s0_outcome = StrategyOutcome(
            event_id=s0_event_id,
            strategy=s0,
            reasoning_path=[],
            outcome=s0_conclusion,
            confidence_before=confidence,
            confidence_after=confidence,
            error_before=error,
            error_after=error,
            doubt_before=doubt,
            doubt_after=doubt,
            quality=s0_quality,
            premises=_outcome_premises(reasoning_output),
            supporting_evidence=s0_ad["supporting_evidence"],
            knowledge_gaps=s0_ad["knowledge_gaps"],
            source_ids=_outcome_source_ids(reasoning_output),
            structured_output=_lossless_output_blob(reasoning_output),
            strategy_confidence=s0_ad["strategy_confidence"],
            entity_match_certainty=s0_ad["entity_match_certainty"],
            relation_match_certainty=s0_ad["relation_match_certainty"],
            evidence_units=s0_ad["evidence_units"],
        )
        s1_outcome = StrategyOutcome(
            event_id=s1_event_id,
            strategy=candidate,
            reasoning_path=[],
            outcome=s1_conclusion,
            confidence_before=s1_confidence,
            confidence_after=s1_confidence,
            error_before=error,
            error_after=error,
            doubt_before=doubt,
            doubt_after=doubt,
            quality=s1_quality,
            premises=_outcome_premises(s1_output),
            supporting_evidence=s1_ad["supporting_evidence"],
            knowledge_gaps=s1_ad["knowledge_gaps"],
            source_ids=_outcome_source_ids(s1_output),
            structured_output=_lossless_output_blob(s1_output),
            strategy_confidence=s1_ad["strategy_confidence"],
            entity_match_certainty=s1_ad["entity_match_certainty"],
            relation_match_certainty=s1_ad["relation_match_certainty"],
            evidence_units=s1_ad["evidence_units"],
        )

        comparison = StrategyComparison(
            query_id=query_id,
            primary=s0_outcome,
            alternative=s1_outcome,
            reason=decision.reason,
            query=query,
            context=plan.get("domain"),
        )
        self._strategy_comparison_store.add(comparison)

        self._strategy_exploration_budget.consume(candidate, plan.get("domain", "general"))

        plan["exploration"] = {
            "executed": True,
            "strategy": candidate,
            "status": "completed",
            "reason": decision.reason,
            "event_id": s1_event_id,
            "comparison_id": comparison.comparison_id,
            "verdict": comparison.verdict,
        }
        return plan["exploration"]


# Upper bound of the confidence an abstaining answer may report: below the
# MEDIUM threshold (0.40) of ResponseModeSelector.
ABSTENTION_CONFIDENCE_CAP = 0.39

def _plan_context_key(query: str, concepts: List[str],
                      resolved_concepts: List[str],
                      kg_result: Dict[str, Any]) -> str:
    """Semantic policy key (the plan domain / policy-learning context).

    Prefers a REAL knowledge-graph resolved concept label (the query subject),
    then the semantic resolution's canonical concepts, then the language
    concepts; the last resort is the historic query-prefix fallback. The same
    key is used by the planner (`_reasoning_plan`), the exploration gates, and
    the outcome-learning bridge, so learned preferences always land under the
    key that re-planning reads.
    """
    def _clean(tok: str) -> str:
        t = str(tok or "").strip().lower()
        return t if (
            len(t) >= 3
            and t not in _STOP_WORDS
            and not t.isdigit()
        ) else ""

    kg_labels = [str(n) for n in (kg_result.get("nodes") or []) if n]
    for cand in (kg_labels + list(resolved_concepts or []) + list(concepts or [])):
        key = _clean(cand)
        if key:
            return key
    return (query[:40].strip().lower() or "general")

# Temporary/consultation sources that must never appear as evidence.
# Shared definition lives in core/cognitive/typing.py (imported above).
