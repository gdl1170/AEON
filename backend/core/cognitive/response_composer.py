from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from core.cognitive.typing import (
    TEMPORARY_SOURCES,
    CognitiveArtifactType,
    annotate,
)

_TEMPORARY_SOURCES = TEMPORARY_SOURCES

log = logging.getLogger("aeon")

REFUSAL_TEXT = (
    "Ho trovato informazioni correlate, ma non abbastanza coerenti "
    "per formulare una risposta affidabile."
)

SELF_REFLECTION = "self_reflection"

SELF_EVOLUTION_MODE = "self_evolution"

_SELF_REFLECTION_MODES = (SELF_REFLECTION, SELF_EVOLUTION_MODE, "self_knowledge")

# Modes where the answer is a complete knowledge artifact/report produced
# upstream (domain profile, composed course, explanation); the composer must
# NOT wrap, truncate or transform it.
_KNOWLEDGE_ARTIFACT_MODES = (
    "domain_knowledge",
    "knowledge_composition",
)

_INSUFFICIENT_MARKERS = (
    "non possiedo ancora conoscenza",
    "non ho ancora conoscenza",
    "sto ancora costruendo la mia conoscenza",
    "insufficient information",
    "non possiedo ancora conoscenza sufficiente",
    "i'm unable to process",
    "informazioni insufficienti",
)

_CONCEPT_STOPWORDS = {
    "il", "lo", "la", "i", "gli", "le", "del", "dello", "della", "dei",
    "degli", "delle", "un", "uno", "una", "con", "su", "per", "tra", "fra",
    "che", "cosa", "come", "quando", "dove", "the", "a", "an", "is", "are",
    "di", "da", "in", "e", "è", "non", "se", "mi", "ti", "si", "alle", "alla",
    "sulle", "sul", "dai", "dalle", "qual", "quali", "quale", "cos",
    "cosa?", "quanto", "quanti", "quante", "questo", "questa", "questi",
    "legato", "legata", "legati", "legate", "relativo", "relativa",
    "relativi", "relative", "riguardo", "riguarda", "riguardano", "cosa",
    "cose", "tipo", "tipi", "parte", "parti", "modo", "modi", "fatto",
    "fatti", "via", "volta", "volte",
}


def _clean_concept(name: str) -> Optional[str]:
    name = str(name).strip().strip("?.,;:!()[]{}\"'")
    if len(name) < 3:
        return None
    if name.lower() in _CONCEPT_STOPWORDS:
        return None
    if any(ord(c) > 127 and c.isalpha() is False and c not in "àèéìíòóùú" for c in name):
        if not any(c.isalpha() for c in name):
            return None
    return name


def _concept_tokens(name: str) -> List[str]:
    return [w for w in name.lower().split() if len(w) > 2 and w not in _CONCEPT_STOPWORDS]


def _safe_confidence(value: Any, default: float = 0.0) -> float:
    if value is None:
        return default
    try:
        f = float(value)
        if f != f or f == float("inf") or f == float("-inf"):
            return default
        return float(np.clip(f, 0.0, 1.0))
    except (TypeError, ValueError):
        return default


def _cosine(a: Any, b: Any) -> float:
    if a is None or b is None:
        return 0.0
    try:
        na = np.linalg.norm(a)
        nb = np.linalg.norm(b)
        if na < 1e-8 or nb < 1e-8:
            return 0.0
        return float(np.dot(a, b) / (na * nb))
    except Exception:
        return 0.0


@dataclass
class ConceptRef:
    name: str
    source: str = "query"

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "source": self.source}


@dataclass
class InfoRef:
    fact: str
    source: str = "unknown"
    confidence: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "fact": self.fact[:300],
            "source": self.source,
            "confidence": round(self.confidence, 3),
        }


@dataclass
class CognitiveLink:
    concept_a: str
    relation: str
    concept_b: str
    source: str = "ontology"
    confidence: float = 0.5

    def to_dict(self) -> Dict[str, Any]:
        return {
            "concept_a": self.concept_a,
            "relation": self.relation,
            "concept_b": self.concept_b,
            "source": self.source,
            "confidence": round(self.confidence, 3),
        }


@dataclass
class SourceRef:
    name: str
    source_type: str
    confidence: float
    excerpt: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "source_type": self.source_type,
            "confidence": round(self.confidence, 3),
            "excerpt": self.excerpt[:200],
        }


@dataclass
class ValidationReport:
    valid: bool
    checks: Dict[str, bool] = field(default_factory=dict)
    failure_reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "checks": self.checks,
            "failure_reasons": self.failure_reasons,
        }


@dataclass
class CognitiveComposition:
    response_type: str = "informative"
    summary: str = ""
    concepts_used: List[ConceptRef] = field(default_factory=list)
    known_information: List[InfoRef] = field(default_factory=list)
    cognitive_links: List[CognitiveLink] = field(default_factory=list)
    reasoning_explanation: List[str] = field(default_factory=list)
    confidence_explanation: str = ""
    limitations: List[str] = field(default_factory=list)
    sources: List[SourceRef] = field(default_factory=list)
    evidence: List[SourceRef] = field(default_factory=list)
    context: List[Dict[str, Any]] = field(default_factory=list)
    unresolved_concepts: List[str] = field(default_factory=list)
    cognitive_reasoning: Dict[str, Any] = field(default_factory=dict)
    related_questions: List[str] = field(default_factory=list)
    validation: ValidationReport = field(default_factory=lambda: ValidationReport(valid=True))
    raw_answer: str = ""
    learning_signals: List[Dict[str, Any]] = field(default_factory=list)
    knowledge_explanation: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "response_type": self.response_type,
            "summary": self.summary,
            "concepts_used": [c.to_dict() for c in self.concepts_used[:8]],
            "known_information": [i.to_dict() for i in self.known_information[:5]],
            "cognitive_links": [l.to_dict() for l in self.cognitive_links[:5]],
            "reasoning_explanation": self.reasoning_explanation[:6],
            "confidence_explanation": self.confidence_explanation,
            "limitations": self.limitations[:5],
            "sources": [s.to_dict() for s in self.sources[:6]],
            "evidence": [e.to_dict() for e in self.evidence[:6]],
            "context": self.context[:6],
            "unresolved_concepts": self.unresolved_concepts[:6],
            "cognitive_reasoning": self.cognitive_reasoning,
            "related_questions": self.related_questions[:3],
            "validation": self.validation.to_dict(),
            "raw_answer": self.raw_answer,
            "learning_signals": self.learning_signals[:6],
            "knowledge_explanation": self.knowledge_explanation,
        }


def _get(router_result: Dict[str, Any], key: str, default: Any = None) -> Any:
    return router_result.get(key, default)


def _build_context_section(router_result: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Context = elements used during consultation (query, episodic
    memory, cache, conversation state). Never evidence."""
    context = list(_get(router_result, "context", []) or [])
    if not context and _get(router_result, "source_trace"):
        for t in (_get(router_result, "source_trace", []) or [])[:5]:
            source = str(t.get("source", "")).lower()
            if source in _TEMPORARY_SOURCES:
                context.append({
                    "type": "temporary_memory",
                    "source": str(t.get("source", "")),
                    "content": str(t.get("fact", ""))[:150],
                })
    return context[:6]


def _detect_response_type(
    router_result: Dict[str, Any],
    question_type: str,
    reasoning_status: str,
    reasoning_conclusion: Optional[str],
) -> str:
    mode = str(_get(router_result, "response_mode", ""))
    intent = str(_get(router_result, "intent", "GENERAL"))
    answer = str(_get(router_result, "answer", ""))
    source_trace = _get(router_result, "source_trace", []) or []

    if mode in _SELF_REFLECTION_MODES:
        return SELF_REFLECTION
    if mode in _KNOWLEDGE_ARTIFACT_MODES:
        return "knowledge_artifact"

    causal = _get(router_result, "causal_reasoning")
    if causal and causal.get("status") == "completed":
        return "causal"
    if intent == "CAUSAL_REASONING":
        return "causal"

    if mode == "no_knowledge" or _is_insufficient(answer, source_trace):
        return "insufficient"

    has_conclusion = bool(reasoning_conclusion and len(str(reasoning_conclusion).strip()) > 10)
    reasoning_path = _get(router_result, "reasoning_path", []) or []
    if question_type in ("reasoning", "creativity") and (has_conclusion or reasoning_path):
        return "reasoning"

    if reasoning_status in ("completed", "no_output", "failed") and (has_conclusion or reasoning_path):
        return "reasoning"

    if question_type in ("knowledge", "language"):
        return "informative"

    if reasoning_path or _get(router_result, "cognitive_links") or _has_links(router_result):
        return "analysis"

    return "informative"


def _is_insufficient(answer: str, source_trace: List[Any]) -> bool:
    lower = answer.lower().strip()
    if not lower:
        return True
    if any(marker in lower for marker in _INSUFFICIENT_MARKERS):
        return True
    if "cosa ho appreso" in lower or "cosa ho imparato" in lower:
        return False
    if len(answer) < 20:
        return True
    if not source_trace:
        return len(answer) < 60
    return False


def _has_links(router_result: Dict[str, Any]) -> bool:
    reasoning_path = _get(router_result, "reasoning_path", []) or []
    return any("->" in str(p) for p in reasoning_path)


def _extract_links_from_path(reasoning_path: List[str]) -> List[CognitiveLink]:
    links: List[CognitiveLink] = []
    for entry in reasoning_path:
        text = str(entry)
        m = re.match(r"ontology:\s*([^-]+?)\s*-\s*([^->]+?)\s*->\s*(.+)", text)
        if m:
            links.append(CognitiveLink(
                concept_a=m.group(1).strip(),
                relation=m.group(2).strip(),
                concept_b=m.group(3).strip(),
                source="ontology",
                confidence=0.5,
            ))
            continue
        m = re.match(r"reasoning_engine:\s*(.+?)\s*-\s*([^->]+?)\s*->\s*(.+)", text)
        if m:
            links.append(CognitiveLink(
                concept_a=m.group(1).strip(),
                relation=m.group(2).strip(),
                concept_b=m.group(3).strip(),
                source="reasoning_engine",
                confidence=0.6,
            ))
    return links[:5]


def _summary_from_answer(answer: str, max_len: int = 360) -> str:
    if not answer:
        return ""
    first_para = answer.split("\n\n")[0].strip()
    if len(first_para) <= max_len:
        return first_para
    cut = first_para[:max_len]
    last_dot = cut.rfind(".")
    last_q = cut.rfind("?")
    last_sym = max(last_dot, last_q)
    if last_sym > max_len * 0.5:
        return cut[: last_sym + 1]
    return cut + "…"


def _naturalize_triple(triple: str) -> str:
    if not triple:
        return ""
    parts = triple.split()
    if len(parts) < 3:
        return triple
    relation = parts[1] if len(parts) >= 3 else ""
    if "_" in relation:
        relation = relation.replace("_", " ")
    verbs = {"is", "has", "requires", "needs", "causes", "depends", "uses", "produces", "supports", "enables"}
    if relation and relation.split()[0] not in verbs:
        relation = f"is {relation}"
    return f"{parts[0]} {relation} {parts[2]}."


def _build_confidence_explanation(
    router_result: Dict[str, Any], confidence: float, mode: str
) -> str:
    status = _get(router_result, "knowledge_status_info") or {}
    indicators = status.get("indicators") or []
    parts = [f"Confidenza complessiva: {confidence:.0%} (modalità: {mode or 'n/a'})."]
    if indicators:
        for ind in indicators[:5]:
            label = str(ind.get("label", ind.get("key", "")))
            value = ind.get("value", 0.0)
            meaning = str(ind.get("meaning", "") or "")
            why = str(ind.get("why", "") or "")
            if ind.get("key") == "knowledge_sources":
                parts.append(f"{label}: {int(value or 0)}. {meaning} {why}")
            else:
                parts.append(f"{label}: {float(value):.0%}. {meaning} {why}")
    else:
        explanation = _get(router_result, "explanation") or {}
        sim = _safe_confidence(explanation.get("semantic_similarity"))
        coverage = _safe_confidence(explanation.get("memory_coverage"))
        neurons = _safe_confidence(explanation.get("neuron_agreement"))
        sources = int(explanation.get("knowledge_sources", 0) or 0)
        parts.append(
            f"Similarità semantica col retrieval: {sim:.0%}; copertura memoria: {coverage:.0%}; "
            f"accordo neurale: {neurons:.0%}; fonti consultate: {sources}."
        )
    depth = str(_get(router_result, "explanation", {}).get("reasoning_depth") or "None")
    if depth != "None":
        parts.append(f"Profondità di ragionamento: {depth}.")
    return " ".join(parts)


def _build_summary(
    response_type: str,
    reasoning_conclusion: Optional[str],
    router_answer: str,
    concepts: List[str],
    valid: bool,
    answer_is_dump: bool = False,
) -> str:
    if not valid:
        return REFUSAL_TEXT
    if response_type == SELF_REFLECTION:
        return router_answer or "Sintesi cognitiva non disponibile."
    if response_type == "knowledge_artifact":
        return router_answer or "Conoscenza strutturata non disponibile."
    if response_type == "insufficient":
        return "Non possiedo ancora conoscenza sufficiente per rispondere."
    conclusion = reasoning_conclusion if reasoning_conclusion else None
    if conclusion and len(str(conclusion).strip()) > 10:
        naturalized = _naturalize_triple(str(conclusion).strip())
        if naturalized and naturalized != str(conclusion).strip():
            if router_answer and not answer_is_dump:
                return f"{_summary_from_answer(router_answer)} {naturalized}"
            return naturalized
        if not router_answer or answer_is_dump:
            return naturalized
    if not answer_is_dump:
        summary = _summary_from_answer(router_answer)
        if summary:
            return summary
    topic = ", ".join(concepts[:3]) if concepts else "questo argomento"
    if response_type == "causal":
        return f"Ho analizzato le possibili cause e le relazioni note relative a {topic}."
    if response_type == "reasoning":
        return f"Ho sviluppato un'elaborazione ragionata su {topic}."
    if response_type == "analysis":
        return f"Ho analizzato {topic} sulla base delle conoscenze disponibili."
    return f"Ecco le informazioni disponibili su {topic}."


def _answer_is_raw_dump(answer: str, known: List[InfoRef]) -> bool:
    if not answer or not known:
        return False
    answer_flat = " ".join(answer.split())[:300].lower()
    for info in known[:2]:
        fact = " ".join(info.fact.split())[:300].lower()
        if answer_flat and (answer_flat == fact or answer_flat[:200] == fact[:200]):
            return True
    return False


def _build_validation(
    router_result: Dict[str, Any],
    query: str,
    summary: str,
    concepts: List[str],
    reasoning_status: str,
    reasoning_conclusion: Optional[str],
    accepted_sources: int,
    embed_fn: Optional[Callable],
    policy: Optional[Dict[str, Any]] = None,
) -> ValidationReport:
    checks: Dict[str, bool] = {}
    failures: List[str] = []
    policy = policy or {}
    alignment_gate = float(policy.get("alignment_gate", 0.40) or 0.40)
    confidence_coherent_gate = float(policy.get("confidence_coherent_gate", 0.4) or 0.4)

    mode = str(_get(router_result, "response_mode", ""))
    is_self_reflection = mode in _SELF_REFLECTION_MODES
    if is_self_reflection:
        checks["self_knowledge_response"] = True
        checks["query_alignment"] = True
        checks["concept_relevance"] = bool(concepts)
        checks["source_relevance"] = True
        checks["reasoning_justifies"] = True
        checks["confidence_coherent"] = True
        checks["supported_only"] = True
        if not concepts:
            failures.append("nessun_concetto_attivato")
        return ValidationReport(
            valid=len(failures) == 0,
            checks=checks,
            failure_reasons=failures,
        )

    # A coherent refusal ("non conosco X", "conoscenza preliminare su X")
    # is aligned to the question when it references the queried concepts:
    # it must never be blocked by an embedding-similarity gate.
    is_refusal = (
        mode == "no_knowledge"
        or summary == REFUSAL_TEXT
        or any(marker in summary.lower() for marker in _INSUFFICIENT_MARKERS)
    )
    if is_refusal:
        # Il rifiuto è allineato se il concetto interrogato compare nel
        # riassunto OPPURE nella risposta grezza (es. "Stato della conoscenza
        # su Python: ..."): non deve essere bloccato da un gate di similarità.
        haystack = (
            f"{summary}\n{str(_get(router_result, 'answer', '') or '')}"
        ).lower()
        if concepts:
            checks["query_alignment"] = any(
                _concept_tokens(c) and all(
                    t in haystack for t in _concept_tokens(c)
                ) for c in concepts[:4]
            )
        else:
            checks["query_alignment"] = True
        if not checks["query_alignment"]:
            failures.append("risposta_non_allineata_alla_domanda")
        # Un rifiuto coerente ("non conosco X") non richiede fonti: il
        # motivo stesso è l'assenza di conoscenza consolidata.
        checks["source_relevance"] = True
    elif embed_fn is not None and summary and query:
        sim = _cosine(embed_fn(query), embed_fn(summary[:400]))
        checks["query_alignment"] = sim >= alignment_gate
        if not checks["query_alignment"]:
            failures.append("risposta_non_allineata_alla_domanda")
    else:
        checks["query_alignment"] = True

    srv = _get(router_result, "semantic_relevance_validation")
    srv_score = None
    if isinstance(srv, dict):
        try:
            srv_score = float(srv.get("average_score"))
        except (TypeError, ValueError):
            srv_score = None
    srv_bad = srv_score is not None and srv_score < 0.35

    relevance_filter = _get(router_result, "relevance_filter")
    rf_rejected_all = False
    if isinstance(relevance_filter, dict):
        rf_rejected_all = int(relevance_filter.get("selected_count", 0) or 0) == 0

    grounding = _get(router_result, "knowledge_grounding")
    grounding_rejected_all = False
    if isinstance(grounding, dict):
        grounding_rejected_all = int(grounding.get("accepted_count", -1) or -1) == 0

    if not is_refusal and (srv_bad or rf_rejected_all or grounding_rejected_all):
        checks["query_alignment"] = False
        checks["source_relevance"] = False
        if "risposta_non_allineata_alla_domanda" not in failures:
            failures.append("risposta_non_allineata_alla_domanda")
        if "fonti_non_pertinenti" not in failures:
            failures.append("fonti_non_pertinenti")

    checks["concept_relevance"] = bool(concepts)
    if not checks["concept_relevance"]:
        failures.append("nessun_concetto_attivato")

    if "source_relevance" not in checks:
        checks["source_relevance"] = accepted_sources > 0
    if not checks["source_relevance"] and "fonti_non_pertinenti" not in failures:
        failures.append("fonti_non_pertinenti")

    if reasoning_status == "completed":
        checks["reasoning_justifies"] = bool(
            reasoning_conclusion and len(str(reasoning_conclusion).strip()) > 10
        )
        if not checks["reasoning_justifies"]:
            failures.append("reasoning_senza_conclusione")
    else:
        checks["reasoning_justifies"] = True

    mode = str(_get(router_result, "response_mode", ""))
    confidence = _safe_confidence(_get(router_result, "confidence", 0.0))
    if mode == "no_knowledge":
        checks["confidence_coherent"] = confidence < confidence_coherent_gate
        if not checks["confidence_coherent"]:
            failures.append("confidenza_incoerente_col_modo")
    else:
        checks["confidence_coherent"] = True

    checks["supported_only"] = True

    return ValidationReport(
        valid=len(failures) == 0,
        checks=checks,
        failure_reasons=failures,
    )


def _count_accepted_sources(router_result: Dict[str, Any], structured: Any) -> int:
    srv = _get(router_result, "semantic_relevance_validation")
    if srv and isinstance(srv, dict):
        return int(srv.get("accepted_count", 0) or 0)
    grounding = _get(router_result, "knowledge_grounding")
    if grounding and isinstance(grounding, dict):
        return int(grounding.get("accepted", 0) or 0)
    source_trace = _get(router_result, "source_trace", []) or []
    if source_trace:
        return len(source_trace)
    if structured is not None:
        evidence = getattr(structured, "evidence", None)
        if evidence:
            return len(evidence)
    return 0


def _build_sections(
    router_result: Dict[str, Any],
    structured: Any,
    response_type: str,
    reasoning_status: str,
    reasoning_conclusion: Optional[str],
    curiosity_questions: List[str],
    query: str = "",
) -> Tuple[List[ConceptRef], List[InfoRef], List[CognitiveLink],
           List[str], List[str], List[SourceRef]]:
    known: List[InfoRef] = []
    sources: List[SourceRef] = []

    # Evidence = documentary sources of consolidated knowledge only.
    # Context (query, episodic memory, cache, conversation) is never a
    # source of knowledge and never appears in Sources.
    evidence_raw = _get(router_result, "evidence", None)
    if evidence_raw:
        for e in (evidence_raw or [])[:6]:
            name = str(e.get("source", "unknown"))
            conf = _safe_confidence(e.get("confidence"))
            sources.append(SourceRef(
                name=name, source_type="evidence", confidence=conf,
                excerpt=str(e.get("content", "")) or "",
            ))
    for t in (_get(router_result, "source_trace", []) or [])[:5]:
        fact = str(t.get("fact", ""))
        source = str(t.get("source", "unknown"))
        conf = _safe_confidence(t.get("confidence"))
        if not fact or len(fact) <= 3:
            continue
        if source.lower() in _TEMPORARY_SOURCES:
            continue
        known.append(InfoRef(fact=fact, source=source, confidence=conf))
        if len(sources) < 6:
            sources.append(SourceRef(
                name=source, source_type="evidence", confidence=conf, excerpt=fact,
            ))

    related_concepts = _get(router_result, "related_concepts", []) or []
    resolved_concepts = _get(router_result, "resolved_concepts", None) or []
    mode = str(_get(router_result, "response_mode", ""))
    is_self_reflection = mode in _SELF_REFLECTION_MODES

    grounding_texts: List[str] = [x.fact for x in known] + [query]
    srv = _get(router_result, "semantic_relevance_validation")
    if isinstance(srv, dict):
        for item in (srv.get("accepted") or []):
            content = item.get("content") if isinstance(item, dict) else getattr(item, "content", None)
            if content:
                grounding_texts.append(str(content))
    fused = _get(router_result, "fused_knowledge")
    if isinstance(fused, dict):
        for ev in (fused.get("evidence") or []):
            if isinstance(ev, dict) and ev.get("content"):
                grounding_texts.append(str(ev["content"]))
    known_text = " ".join(grounding_texts).lower()

    def _is_grounded(name: str) -> bool:
        if is_self_reflection:
            return True
        if not known_text:
            return True
        return any(t in known_text for t in _concept_tokens(name))

    singles: List[str] = []
    seen_singles: set = set()
    for c in related_concepts[:12]:
        cleaned = _clean_concept(c)
        if not cleaned or " " in cleaned:
            continue
        key = cleaned.lower()
        if key in seen_singles:
            continue
        if _is_grounded(cleaned):
            seen_singles.add(key)
            singles.append(cleaned)
        if len(singles) >= 6:
            break

    covered_words: set = set()
    for s in singles:
        covered_words.update(_concept_tokens(s))

    multi: List[str] = []
    for c in related_concepts[:12]:
        cleaned = _clean_concept(c)
        if not cleaned or " " not in cleaned:
            continue
        toks = _concept_tokens(cleaned)
        if not toks:
            continue
        if all(t in covered_words for t in toks):
            continue
        if _is_grounded(cleaned):
            multi.append(cleaned)

    concept_names = singles[:6] + multi[:2]

    # The activated concept must be the canonical node, never the raw
    # query string. Resolved concepts (canonical KG labels) win over any
    # entity/concept derived from the query.
    if resolved_concepts:
        canonical = [_clean_concept(c) for c in resolved_concepts[:8]
                     if _clean_concept(c)]
        if canonical:
            concept_names = canonical[:8]

    if not concept_names and _get(router_result, "entities"):
        for e in _get(router_result, "entities")[:8]:
            cleaned = _clean_concept(e)
            if cleaned and cleaned.lower() not in seen_singles:
                seen_singles.add(cleaned.lower())
                concept_names.append(cleaned)
        concept_names = concept_names[:8]

    concepts = [ConceptRef(name=n) for n in concept_names[:8]]

    if structured is not None:
        evidence = getattr(structured, "evidence", None) or []
        for e in evidence[:6]:
            content = getattr(e, "content", "") or ""
            name = getattr(e, "source_name", "") or "unknown"
            stype = getattr(e, "source_type", "") or "unknown"
            conf = _safe_confidence(getattr(e, "confidence", 0.0))
            sources.append(SourceRef(name=name, source_type=stype, confidence=conf, excerpt=content))

    reasoning_path = _get(router_result, "reasoning_path", []) or []
    links = _extract_links_from_path(reasoning_path)

    if response_type in ("causal", "analysis") and not links:
        causal = _get(router_result, "causal_reasoning") or {}
        chain = causal.get("causal_chain") or []
        for c in chain[:5]:
            if isinstance(c, dict):
                src = str(c.get("cause", c.get("source", "")))
                dst = str(c.get("effect", c.get("target", "")))
                if src and dst:
                    links.append(CognitiveLink(
                        concept_a=src,
                        relation="causa",
                        concept_b=dst,
                        source="causal_reasoning",
                        confidence=_safe_confidence(c.get("confidence"), 0.5),
                    ))

    reasoning_explanation: List[str] = []
    if reasoning_conclusion and len(str(reasoning_conclusion).strip()) > 10:
        reasoning_explanation.append(str(reasoning_conclusion).strip())
    reasoning_explanation.extend(
        str(p) for p in reasoning_path[:5] if str(p).strip()
    )
    if not reasoning_explanation and reasoning_status == "completed":
        reasoning_explanation.append("Elaborazione completata ma nessuna conclusione esplicita disponibile.")

    limitations: List[str] = []
    knowledge_gaps = _get(router_result, "knowledge_gaps", []) or []
    gaps = [str(g) for g in knowledge_gaps[:3] if str(g).strip()]
    uncertainties = [str(u) for u in (_get(router_result, "uncertainties", []) or [])[:3] if str(u).strip()]
    limitations.extend(gaps)
    limitations.extend(uncertainties)
    if not limitations:
        confidence = _safe_confidence(_get(router_result, "confidence", 0.0))
        if confidence < 0.4:
            limitations.append("Confidenza bassa: verificare con fonti esterne.")

    _related = [str(q)[:120] for q in (curiosity_questions or [])[:3] if str(q).strip()]

    return concepts, known, links, reasoning_explanation, limitations, sources


def _build_learning_signals(
    router_result: Dict[str, Any],
    curiosity_questions: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Learning Signals = patterns, hypotheses, curiosity, knowledge gaps.

    Always shown separately from evidence. Never treated as proof."""
    signals: List[Dict[str, Any]] = []

    for gap_id in (_get(router_result, "registered_knowledge_gaps", []) or [])[:3]:
        signals.append(annotate(
            {"type": "knowledge_gap", "gap_id": str(gap_id)},
            CognitiveArtifactType.LEARNING_SIGNAL,
            producer="knowledge_gap_store",
            memory="knowledge_gaps",
            validation_level="pending",
            provenance=str(gap_id),
        ))

    for q in (curiosity_questions or [])[:3]:
        text = str(q).strip()
        if text:
            signals.append(annotate(
                {"type": "curiosity", "content": text[:200]},
                CognitiveArtifactType.LEARNING_SIGNAL,
                producer="curiosity_engine",
                memory="ephemeral",
                validation_level="",
                provenance="curiosity_engine",
            ))

    for u in (_get(router_result, "unresolved_terms", []) or [])[:3]:
        signals.append(annotate(
            {"type": "unresolved_term", "content": str(u)[:120]},
            CognitiveArtifactType.LEARNING_SIGNAL,
            producer="semantic_query_understanding",
            memory="knowledge_gaps",
            validation_level="pending",
            provenance="query",
        ))

    return signals


def compose(
    router_result: Dict[str, Any],
    structured: Any = None,
    query: str = "",
    question_type: str = "knowledge",
    reasoning_conclusion: Optional[str] = None,
    curiosity_questions: Optional[List[str]] = None,
    embed_fn: Optional[Callable] = None,
    policy: Optional[Dict[str, Any]] = None,
) -> CognitiveComposition:
    """Compose a structured, transparent cognitive response.

    Pure, deterministic transformation. Never generates new knowledge:
    it orders, filters, summarizes and formats what the pipeline produced.

    `policy` (opzionale, MCRL Fase 2) parametrizza le soglie del Validation
    Layer (alignment_gate, confidence_coherent_gate); senza policy valgono
    i valori deterministici di default.
    """
    try:
        reasoning_status = str(_get(router_result, "reasoning_status", "NOT_REQUIRED"))
        response_type = _detect_response_type(
            router_result, question_type, reasoning_status, reasoning_conclusion
        )

        concepts, known, links, reasoning_explanation, limitations, sources = (
            _build_sections(
                router_result, structured, response_type,
                reasoning_status, reasoning_conclusion,
                list(curiosity_questions or []),
                query=query,
            )
        )

        accepted_sources = _count_accepted_sources(router_result, structured)

        confidence = _safe_confidence(_get(router_result, "confidence", 0.0))
        mode = str(_get(router_result, "response_mode", ""))
        is_self_reflection = mode in _SELF_REFLECTION_MODES
        is_artifact = mode in _KNOWLEDGE_ARTIFACT_MODES

        summary = _build_summary(
            response_type,
            reasoning_conclusion,
            str(_get(router_result, "answer", "")),
            [c.name for c in concepts],
            valid=True,
            answer_is_dump=_answer_is_raw_dump(
                str(_get(router_result, "answer", "")), known
            ),
        )

        validation = _build_validation(
            router_result, query, summary, [c.name for c in concepts],
            reasoning_status, reasoning_conclusion, accepted_sources, embed_fn,
            policy=policy,
        )

        if not validation.valid and not is_self_reflection and not is_artifact:
            response_type = "insufficient"
            summary = REFUSAL_TEXT
            limitations.insert(0, "Risposta bloccata dal Response Validation Layer.")
            limitations.extend(validation.failure_reasons)
            limitations = list(dict.fromkeys(limitations))[:5]

        # ── Knowledge Explanation: explicit cognitive state ──
        knowledge_explanation = dict(_get(router_result, "knowledge_status_info") or {})
        if not validation.valid and not is_self_reflection and not is_artifact:
            knowledge_explanation["blocked"] = True
            if not knowledge_explanation.get("block_reason"):
                knowledge_explanation["block_reason"] = "validazione_insufficiente"
                knowledge_explanation["block_reason_text"] = (
                    "La risposta non ha superato il Response Validation Layer."
                )
        if response_type == "insufficient":
            topic = ", ".join([c.name for c in concepts[:2]]) or "questo argomento"
            state_label = knowledge_explanation.get("state_label", "") or "insufficiente"
            block_text = knowledge_explanation.get("block_reason_text", "")
            if block_text:
                summary = (
                    f"Stato della conoscenza su {topic}: {state_label}. {block_text}"
                )
            if not knowledge_explanation.get("consolidation_steps"):
                knowledge_explanation["consolidation_steps"] = (
                    ["Fornire fonti indipendenti aggiuntive.",
                     "Attendere la validazione dei candidati in attesa.",
                     "Ripetere la domanda dopo la validazione."]
                )

        if is_self_reflection:
            sm_conf = _safe_confidence(_get(router_result, "self_model_confidence", confidence))
            k_conf = _safe_confidence(_get(router_result, "knowledge_confidence", 0.0))
            ext_sources = int(_get(router_result, "external_sources", 0) or 0)
            reasoning_required = bool(_get(router_result, "reasoning_required", False))
            confidence_explanation = (
                f"Confidenza introspettiva (self_model_confidence): {sm_conf:.0%}; "
                f"confidenza da fonti esterne (knowledge_confidence): {k_conf:.0%}; "
                f"fonti esterne consultate: {ext_sources}; "
                f"ragionamento richiesto: {'sì' if reasoning_required else 'no'}."
            )
        else:
            confidence_explanation = _build_confidence_explanation(
                router_result, confidence, mode
            )

        learning_signals = _build_learning_signals(
            router_result, curiosity_questions
        )

        return CognitiveComposition(
            response_type=response_type,
            summary=summary,
            concepts_used=concepts,
            known_information=known,
            cognitive_links=links,
            reasoning_explanation=reasoning_explanation,
            confidence_explanation=confidence_explanation,
            limitations=limitations,
            sources=sources,
            evidence=list(sources),
            context=_build_context_section(router_result),
            unresolved_concepts=[str(u) for u in
                                 (_get(router_result, "unresolved_terms", []) or [])[:6]],
            cognitive_reasoning=dict(_get(router_result, "cognitive_reasoning", {}) or {}),
            related_questions=[str(q)[:120] for q in (curiosity_questions or [])[:3] if str(q).strip()],
            validation=validation,
            raw_answer=str(_get(router_result, "answer", "")),
            learning_signals=learning_signals,
            knowledge_explanation=knowledge_explanation,
        )
    except Exception as e:
        log.warning(f"ResponseComposer failed, falling back: {e}")
        return CognitiveComposition(
            response_type="informative",
            summary=str(_get(router_result, "answer", "")),
            raw_answer=str(_get(router_result, "answer", "")),
        )
