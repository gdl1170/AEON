"""Knowledge Explanation — stato cognitivo della risposta.

Rappresentazione esplicita dello stato di conoscenza di AEON per una data
domanda, basata sul Cognitive State Model (6 livelli obbligatori):

    unknown → semantic_signal → information → candidate → validated → consolidated

Regola fondamentale: uno stato superiore richiede realmente il completamento
dello stato precedente. Un concetto attivato NON è conoscenza (Caso 1), le
informazioni recuperate NON sono conoscenza preliminare (Caso 2), un documento
caricato senza candidati né fatti è solo "informazione recuperata" e AEON deve
dichiararlo esplicitamente (Caso 3).

Il modulo genera inoltre, in linguaggio naturale:
  - lo stato reale ("Stato"), con la dichiarazione di non conoscenza;
  - le evidenze (candidati, fatti validati, informazioni recuperate, fonti);
  - la motivazione del rifiuto ("Non rispondo perché ...");
  - l'azione necessaria ("Per consolidare ...").

È un modulo di sola lettura: non tocca KnowledgeAcquisitionEngine,
CandidateKnowledgeStore, Knowledge Graph né il ciclo cognitivo.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from core.cognitive_state_model import (
    LEVEL_ACQUIRED_STATEMENTS,
    LEVEL_DESCRIPTIONS,
    KnowledgeLevel,
    build_confidence_vector,
    determine_knowledge_level,
    level_has_knowledge,
    state_label,
    state_value,
)
from core.conflict_verdicts import classify_candidate
from core.error_handling import log_silent_error

# Legacy alias: mappa gli stati precedenti del modello a 4 stati. Mantenuta
# per compatibilità con codice/test che riferiscono i vecchi nomi.
LEGACY_STATE_ALIASES: Dict[str, str] = {
    "absent": "unknown",
    "preliminary": "candidate",
    "consolidated": "consolidated",
    "conflict": "conflict",
}


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.lower().strip()


def _tokens(text: str) -> List[str]:
    return [
        t for t in re.findall(r"[a-zà-ü']{3,}", _norm(text))
        if t not in _STOPWORDS
    ]


_STOPWORDS = {
    "cosa", "che", "come", "quando", "dove", "quale", "quali", "cos", "per",
    "con", "una", "uno", "un", "il", "lo", "la", "i", "gli", "le", "del",
    "della", "dei", "delle", "degli", "di", "da", "in", "e", "ed", "o", "a",
    "ad", "su", "tra", "fra", "mi", "ti", "si", "se", "non", "più", "qual",
    "quanto", "quanti", "quante", "questo", "questa", "questi", "queste",
    "the", "and", "for", "with", "that", "this", "is", "are",
}

# Stati di conoscenza (Cognitive State Model a 6 livelli + conflitto).
class KnowledgeState(str, Enum):
    UNKNOWN = "unknown"
    SEMANTIC_SIGNAL = "semantic_signal"
    INFORMATION = "information"
    CANDIDATE = "candidate"
    VALIDATED = "validated"
    CONSOLIDATED = "consolidated"
    CONFLICT = "conflict"


# Motivi del blocco (perché AEON non risponde).
REASON_NONE = ""
REASON_ABSENT = "nessuna_conoscenza"
REASON_SIGNAL_ONLY = "solo_segnale_semantico"
REASON_INFORMATION_ONLY = "solo_informazioni_recuperate"
REASON_SINGLE_SOURCE = "una_sola_fonte"
REASON_CONFLICT = "fonti_in_conflitto"
REASON_LOW_CONFIDENCE = "confidenza_insufficiente"
REASON_PENDING_VALIDATION = "validazione_incompleta"
REASON_LEARNING = "concetto_in_apprendimento"
REASON_INCOMPLETE = "conoscenza_incompleta"

REASON_LABELS: Dict[str, str] = {
    REASON_ABSENT: (
        "Nessun dato disponibile: non esistono fatti, candidati o "
        "informazioni correlate."
    ),
    REASON_SIGNAL_ONLY: (
        "Sono presenti solo segnali semantici (concetti riconosciuti), ma "
        "nessuna informazione o conoscenza acquisita."
    ),
    REASON_INFORMATION_ONLY: (
        "Ho recuperato informazioni correlate (file, web, memoria), ma "
        "nessun candidato o fatto validato: non sono ancora state trasformate "
        "in conoscenza acquisita."
    ),
    REASON_SINGLE_SOURCE: (
        "È disponibile una sola fonte: non è sufficiente per consolidare "
        "un fatto e rispondere in modo affidabile."
    ),
    REASON_CONFLICT: (
        "Le informazioni disponibili sono in conflitto tra loro: "
        "impossibile scegliere una versione affidabile."
    ),
    REASON_LOW_CONFIDENCE: (
        "La confidenza complessiva è sotto la soglia di risposta."
    ),
    REASON_PENDING_VALIDATION: (
        "I candidati individuati sono ancora in attesa di validazione."
    ),
    REASON_LEARNING: (
        "Il concetto è ancora in apprendimento: esistono segnali parziali "
        "ma nessun fatto consolidato."
    ),
    REASON_INCOMPLETE: (
        "Il concetto è noto ma manca l'informazione specifica richiesta "
        "(fatto o relazione non ancora consolidato)."
    ),
}


# ── Dichiarazioni coerenti: conflitto ≠ attesa di validazione ────────────────
# `LEVEL_DESCRIPTIONS` / `LEVEL_ACQUIRED_STATEMENTS` (cognitive_state_model)
# dipendono dal solo LIVELLO. In due situazioni reali quella dipendenza produce
# un'affermazione che i dati non sostengono, e quindi una contraddizione fra
# stato, decisione e testo:
#   - conflitto: il livello (es. candidate) descriverebbe un'attesa di
#     validazione che non esiste;
#   - livello candidate senza alcun candidato `pending` (es. tutti `rejected`).
# Queste varianti sono le uniche formulazioni ammesse in quei casi: un candidato
# rifiutato non è un conflitto e non è un'attesa.
# The opening of every honest abstention. A conflict is the one exception: there
# the evidence exists and disagrees, so it is declared instead.
ABSTENTION_LEAD = (
    "Non lo so. Non ho evidenze sufficienti nel mio grafo per rispondere, "
    "e non invento."
)

CONFLICT_STATE_DESCRIPTION = (
    "Le informazioni disponibili sono in conflitto tra loro: nessuna versione "
    "è stata confermata."
)
CONFLICT_ACQUIRED_STATEMENT = (
    "Le informazioni disponibili sono in conflitto tra loro: la conoscenza non "
    "è acquisita finché il conflitto non è risolto."
)
NO_PENDING_CANDIDATES_STATEMENT = (
    "I candidati individuati sono già stati valutati e nessuno risulta "
    "pendente: la conoscenza non è ancora acquisita."
)
# Descrizione di livello per lo stesso caso: il livello `candidate` afferma
# un'attesa di validazione solo se esistono candidati `pending`.
NO_PENDING_CANDIDATES_DESCRIPTION = (
    "Esistono candidati già valutati e nessuno risulta pendente."
)


def state_description(status: KnowledgeStatus) -> str:
    """Descrizione dello stato, coerente con i dati reali.

    Precedenze: conflitto reale → conflitto; livello `candidate` → attesa di
    validazione SOLO con candidati `pending`; altrimenti il livello.
    """
    if status.state == KnowledgeState.CONFLICT.value:
        return CONFLICT_STATE_DESCRIPTION
    if int(status.level) == KnowledgeLevel.CANDIDATE.value and not status.pending_candidates:
        return NO_PENDING_CANDIDATES_DESCRIPTION
    return LEVEL_DESCRIPTIONS.get(status.level, "")


def acquisition_statement(status: KnowledgeStatus) -> str:
    """Dichiarazione "non ancora conoscenza", mai in contraddizione coi dati.

    Precedenze (l'unica sequenza ammessa):
      1. conflitto reale → si parla del conflitto, mai di un'attesa;
      2. livello candidate senza candidati `pending` → nessuna attesa dichiarata;
      3. altrimenti la dichiarazione del livello (contratto invariato).
    """
    if status.state == KnowledgeState.CONFLICT.value:
        return CONFLICT_ACQUIRED_STATEMENT
    if int(status.level) == KnowledgeLevel.CANDIDATE.value and not status.pending_candidates:
        return NO_PENDING_CANDIDATES_STATEMENT
    return LEVEL_ACQUIRED_STATEMENTS.get(status.level, "")


CONSOLIDATION_STEPS: Dict[str, List[str]] = {
    KnowledgeState.UNKNOWN.value: [
        "Fornire contenuti o documenti che descrivano il concetto.",
        "Consultare almeno una fonte autorevole e ripetere la domanda.",
    ],
    KnowledgeState.SEMANTIC_SIGNAL.value: [
        "Fornire documenti o contenuti sul concetto riconosciuto.",
        "Le informazioni devono superare l'estrazione e la validazione.",
    ],
    KnowledgeState.INFORMATION.value: [
        "I documenti recuperati non sono ancora conoscenza: estrarre i "
        "candidati dai contenuti e attenderne la validazione.",
        "Fornire fonti indipendenti aggiuntive sul concetto.",
    ],
    KnowledgeState.CANDIDATE.value: [
        "Fornire fonti indipendenti aggiuntive sul concetto.",
        "Attendere la validazione dei candidati in attesa.",
        "Ripetere la domanda dopo la validazione.",
    ],
    KnowledgeState.VALIDATED.value: [
        "Cercare la relazione o il fatto specifico richiesto.",
        "Approfondire con fonti dedicate all'aspetto mancante.",
    ],
    KnowledgeState.CONSOLIDATED.value: [
        "La conoscenza di base è consolidata: cercare la relazione o il "
        "fatto specifico richiesto.",
        "Approfondire con fonti dedicate all'aspetto mancante.",
    ],
    KnowledgeState.CONFLICT.value: [
        "Risolvere le contraddizioni tra le fonti.",
        "Consolidare la versione confermata da più fonti indipendenti.",
        "Escludere le informazioni obsolete o non verificate.",
    ],
}


@dataclass
class Indicator:
    """Un indicatore con il suo significato, spiegazione e rilevanza."""

    key: str
    label: str
    value: float
    meaning: str
    how_computed: str
    why: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "value": round(float(self.value), 3),
            "meaning": self.meaning,
            "how_computed": self.how_computed,
            "why": self.why,
        }


@dataclass
class KnowledgeStatus:
    state: str = KnowledgeState.UNKNOWN.value
    level: int = KnowledgeLevel.UNKNOWN.value
    concepts: List[str] = field(default_factory=list)
    activated_concepts: int = 0
    consolidated_facts: int = 0
    relations: int = 0
    candidates: int = 0
    pending_candidates: int = 0
    conflicting_candidates: int = 0
    # Sub-population of `conflicting_candidates`: verdicts recorded before the
    # R6/R7 conflict semantics that the certified detector does NOT reproduce.
    # They stay in the lifecycle count (the state partition must reconcile with
    # the CandidateStore) but they are not a conflict and must not decide an
    # abstention.
    superseded_conflict_candidates: int = 0
    # Candidati respinti in validazione: conteggio SEPARATO da
    # `conflicting_candidates`. Un candidato `rejected` non è un conflitto: è
    # stato valutato e scartato. Confonderli produce falsi "Conoscenza in
    # conflitto" e una decisione di astensione non giustificata.
    rejected_candidates: int = 0
    validated_facts: int = 0
    hypotheses: int = 0
    sources: int = 0
    source_list: List[str] = field(default_factory=list)
    retrieved_items: int = 0
    memory_hits: int = 0
    provenance: List[Dict[str, Any]] = field(default_factory=list)
    confidence: float = 0.0
    confidence_vector: Dict[str, float] = field(default_factory=dict)
    decision: str = "cannot_answer"
    block_reason: str = REASON_NONE
    block_reason_text: str = ""
    consolidation_steps: List[str] = field(default_factory=list)
    indicators: List[Indicator] = field(default_factory=list)
    explanation: str = ""
    facts: List[str] = field(default_factory=list)
    candidate_summary: List[str] = field(default_factory=list)
    relation_summary: List[str] = field(default_factory=list)
    # Set when the router refused on ethical grounds (formal protocol P3): the
    # refusal is the answer, not a knowledge gap, so it is never rewritten
    # into "Non lo so".
    refusal_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        state_label_ = state_label(
            KnowledgeLevel(self.level), in_conflict=(self.state == KnowledgeState.CONFLICT.value)
        )
        return {
            "state": self.state,
            "level": self.level,
            "state_label": state_label_,
            "state_description": state_description(self),
            "knowledge_acquisition": acquisition_statement(self),
            "concepts": self.concepts[:8],
            "activated_concepts": self.activated_concepts,
            "consolidated_facts": self.consolidated_facts,
            "relations": self.relations,
            "candidates": self.candidates,
            "pending_candidates": self.pending_candidates,
            "conflicting_candidates": self.conflicting_candidates,
            "superseded_conflict_candidates": self.superseded_conflict_candidates,
            "rejected_candidates": self.rejected_candidates,
            "validated_facts": self.validated_facts,
            "hypotheses": self.hypotheses,
            "sources": self.sources,
            "source_list": self.source_list[:10],
            "retrieved_items": self.retrieved_items,
            "memory_hits": self.memory_hits,
            "provenance": self.provenance[:10],
            "confidence": round(float(self.confidence), 3),
            "confidence_vector": self.confidence_vector,
            "decision": self.decision,
            "block_reason": self.block_reason,
            "block_reason_text": self.block_reason_text,
            "consolidation_steps": self.consolidation_steps,
            "indicators": [i.to_dict() for i in self.indicators],
            "explanation": self.explanation,
            "facts": self.facts[:6],
            "candidate_summary": self.candidate_summary[:8],
            "relation_summary": self.relation_summary[:8],
        }


def _references(concepts: List[str], text: str) -> bool:
    if not concepts or not text:
        return False
    toks = _tokens(text)
    if not toks:
        return False
    for c in concepts:
        ct = _tokens(c)
        if not ct:
            continue
        if all(t in toks for t in ct):
            return True
    return False


# ── Rilevamento stato ────────────────────────────────────────────────────────

def _topic_first(concepts: List[str], topic: Any) -> List[str]:
    """Concepts with the question's topic first; the first one titles an abstention.

    The router names the topic from the query ("Cosa produce la fotosintesi?"
    -> "fotosintesi"). It leads only when made of the question's concepts, so
    a topic can reorder or join them ("Andrea" + "Camilleri") but never add a
    subject. Counting is done before, on the concepts unchanged.
    """
    topic = str(topic or "").strip()
    if not topic or not concepts:
        return list(concepts)
    words = set(_tokens(topic))
    pool = {t for c in concepts for t in _tokens(c)}
    if not words or not words <= pool:
        return list(concepts)
    return [topic] + [c for c in concepts if str(c).strip().lower() != topic.lower()]


def detect_knowledge_state(
    router_result: Optional[Dict[str, Any]] = None,
    acquisition: Any = None,
    kg: Any = None,
    memory_items: Optional[List[Any]] = None,
    concepts: Optional[List[str]] = None,
    policy: Optional[Dict[str, Any]] = None,
    document_provenance: Any = None,
) -> KnowledgeStatus:
    """Determina lo stato di conoscenza per i concetti della domanda.

    È di sola lettura: consulta candidate store, knowledge graph, memoria e
    registro di provenienza documentale senza mai modificarli.

    `policy` (opzionale) parametrizza le soglie del motivo di blocco.
    `document_provenance` (opzionale) è il DocumentProvenanceRegistry: le sue
    occorrenze per i concetti della domanda diventano "informazioni recuperate"
    con fonte dichiarata (file_upload/...), mai conoscenza.
    """
    router_result = router_result or {}
    concepts = [c for c in (concepts or []) if str(c).strip()]
    concept_tokens = set()
    for c in concepts:
        concept_tokens.update(_tokens(c))

    resolved = [str(c) for c in (router_result.get("resolved_concepts") or []) if c]
    entities = [str(e) for e in (router_result.get("entities") or []) if e]
    related = [str(c) for c in (router_result.get("related_concepts") or []) if c]
    if not concepts:
        concepts = list(dict.fromkeys(resolved + entities + related))[:8]

    # 0) Concetti attivati/riconosciuti (SEGNALE SEMANTICO, non conoscenza).
    activated_concepts = len(concepts)

    # 1) Fatti consolidati nel Knowledge Graph (solo lettura).
    facts: List[str] = []
    relations: List[str] = []
    try:
        if kg is not None:
            for fact in kg.get_facts()[:400]:
                text = " ".join(
                    str(fact.get(k, "")) for k in ("subject", "predicate", "object")
                )
                if _references(concepts, text) and text not in facts:
                    facts.append(str(fact.get("content", text))[:200])
            _nodes = getattr(kg, "nodes", None) or {}

            def _label(node_id: str) -> str:
                node = _nodes.get(node_id) if isinstance(_nodes, dict) else None
                return str(getattr(node, "label", "") or "") if node is not None else ""

            for edge in getattr(kg, "edges", []) or []:
                try:
                    # GraphEdge espone source_id/target_id (id di nodo); i
                    # label si risolvono tramite i nodi del grafo.
                    src = _label(getattr(edge, "source_id", "") or "")
                    dst = _label(getattr(edge, "target_id", "") or "")
                    if _references(concepts, f"{src} {dst}"):
                        rel_text = f"{src} — {getattr(edge, 'relation_type', '')} — {dst}"
                        relations.append(rel_text)
                        # Edge scritto dal percorso autorizzato (KAE): la
                        # regola "validated:<candidate_id>" è la prova che la
                        # catena Extraction→Validation→KAE→KG è completa, quindi
                        # il fatto è CONSOLIDATO, non solo validato.
                        rules = getattr(edge, "rules", None) or []
                        if any(isinstance(r, str) and r.startswith("validated:")
                               for r in rules):
                            facts.append(rel_text[:200])
                except Exception:
                    continue
    except Exception as exc:
        log_silent_error("knowledge_explanation", "internal", exc=exc)
    consolidated_facts = len(facts)

    # 2) Candidati (solo lettura).
    candidates = 0
    pending_candidates = 0
    conflicting_candidates = 0
    superseded_conflict_candidates = 0
    rejected_candidates = 0
    validated_facts = 0
    candidate_summary: List[str] = []
    try:
        if acquisition is not None:
            store = getattr(acquisition, "candidates", None) or acquisition
            all_cands = store.all() if hasattr(store, "all") else []
            for c in all_cands[:500]:
                text = " ".join([str(getattr(c, "subject", "")),
                                 str(getattr(c, "predicate", "")),
                                 str(getattr(c, "object", ""))])
                if not _references(concepts, text):
                    continue
                candidates += 1
                state = str(getattr(c, "state", "") or "")
                if state == "pending":
                    pending_candidates += 1
                elif state == "validated":
                    validated_facts += 1
                elif state == "conflicting":
                    # A persisted "conflicting" state is a HISTORICAL verdict.
                    # Only a conflict the certified detector still demonstrates
                    # may decide an abstention; a pre-R6/R7 verdict that it does
                    # not reproduce is counted separately and disclosed.
                    verdict = classify_candidate(c, ontology=kg)
                    if verdict["effective"]:
                        conflicting_candidates += 1
                    else:
                        superseded_conflict_candidates += 1
                elif state == "rejected":
                    # Respinta in validazione ≠ conflitto: conteggio separato.
                    rejected_candidates += 1
                if len(candidate_summary) < 8:
                    candidate_summary.append(
                        f"{getattr(c, 'subject', '')} {getattr(c, 'predicate', '')} "
                        f"{getattr(c, 'object', '')} [{state or 'pending'}]"
                    )
    except Exception as exc:
        log_silent_error("knowledge_explanation", "internal", exc=exc)

    # 3) Segnali / memoria (informazioni recuperate, non conoscenza).
    memory_hits = 0
    hypotheses = 0
    try:
        for m in (memory_items or [])[:20]:
            content = str(getattr(m, "content", "") or "")
            if _references(concepts, content):
                memory_hits += 1
            if "hypothes" in getattr(m, "source", "").lower():
                hypotheses += 1
    except Exception as exc:
        log_silent_error("knowledge_explanation", "internal", exc=exc)

    # 4) Fonti documentali / provenienza (Caso 3: file caricati visibili).
    evidence = router_result.get("evidence") or []
    evidence_sources = sorted({
        str(e.get("source")) for e in evidence
        if isinstance(e, dict) and e.get("source")
    })
    provenance_records: List[Dict[str, Any]] = []
    provenance_sources: List[str] = []
    try:
        if document_provenance is not None and hasattr(document_provenance, "sources_for_concepts"):
            for rec in document_provenance.sources_for_concepts(concepts):
                d = rec.to_dict() if hasattr(rec, "to_dict") else dict(rec)
                provenance_records.append(d)
                src = str(d.get("source", "") or "").strip()
                if src:
                    provenance_sources.append(f"file_upload/{src}")
    except Exception as exc:
        log_silent_error("knowledge_explanation", "internal", exc=exc)

    source_list = sorted(set(evidence_sources + provenance_sources))
    sources = len(source_list)
    retrieved_items = memory_hits + len(evidence) + len(provenance_records)

    confidence = _safe_float(router_result.get("confidence"), 0.0)

    # 5) Determinazione dello stato (Cognitive State Model, 6 livelli).
    level, in_conflict = determine_knowledge_level(
        activated_concepts=activated_concepts,
        retrieved_items=retrieved_items,
        candidates=candidates,
        validated_facts=validated_facts,
        consolidated_facts=consolidated_facts,
    )
    if conflicting_candidates > 0:
        in_conflict = True
    if in_conflict:
        state = KnowledgeState.CONFLICT.value
    else:
        state = state_value(level)

    # 6) Confidence Vector (separazione comprendere/rispondere).
    explanation = router_result.get("explanation") or {}
    confidence_vector = build_confidence_vector(
        semantic_confidence=_safe_float(explanation.get("semantic_similarity"),
                                        _safe_float(router_result.get("confidence"))),
        retrieved_items=retrieved_items,
        retrieved_quality=_safe_float(explanation.get("semantic_similarity")),
        candidates=candidates,
        pending_candidates=pending_candidates,
        validated_facts=validated_facts,
        consolidated_facts=consolidated_facts,
        reasoning_confidence=_safe_float(router_result.get("confidence")),
        source_reliability=_safe_float(explanation.get("source_reliability")),
    )

    decision = "can_answer" if level_has_knowledge(level) and not in_conflict else "cannot_answer"

    status = KnowledgeStatus(
        state=state,
        level=int(level),
        concepts=_topic_first(concepts, router_result.get("abstention_topic")),
        activated_concepts=activated_concepts,
        consolidated_facts=consolidated_facts,
        relations=len(relations),
        candidates=candidates,
        pending_candidates=pending_candidates,
        conflicting_candidates=conflicting_candidates,
        superseded_conflict_candidates=superseded_conflict_candidates,
        rejected_candidates=rejected_candidates,
        validated_facts=validated_facts,
        hypotheses=hypotheses,
        sources=sources,
        source_list=source_list,
        retrieved_items=retrieved_items,
        memory_hits=memory_hits,
        provenance=provenance_records,
        confidence=confidence,
        confidence_vector=confidence_vector.to_dict(),
        decision=decision,
        facts=facts,
        candidate_summary=candidate_summary,
        relation_summary=relations,
    )

    status.block_reason, status.block_reason_text = build_block_reason(status, policy)
    status.consolidation_steps = build_consolidation_steps(status)
    status.indicators = build_indicators(router_result)
    status.explanation = build_explanation(status)
    refusal = router_result.get("refusal")
    if isinstance(refusal, dict) and router_result.get("answer"):
        status.refusal_text = str(router_result["answer"])
        status.decision = "refused"
        status.block_reason_text = "Richiesta bloccata dalla fase etica (P3)"
    return status


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        f = float(value)
        if f != f or f in (float("inf"), float("-inf")):
            return default
        return max(0.0, min(1.0, f))
    except (TypeError, ValueError):
        return default


# ── Motivo del blocco ────────────────────────────────────────────────────────

def build_block_reason(status: KnowledgeStatus,
                       policy: Optional[Dict[str, Any]] = None) -> tuple:
    """Motivo di blocco della risposta.

    Le soglie sono parametrizzabili tramite `policy` (MCRL): senza policy
    vengono usati i valori deterministici di default. Non modifica mai lo
    stato dei dati.
    """
    policy = policy or {}
    low_conf_threshold = float(policy.get("low_confidence_threshold", 0.4) or 0.4)
    single_source_max = int(policy.get("single_source_threshold", 1.0) or 1.0)
    if status.state == KnowledgeState.CONFLICT.value:
        return REASON_CONFLICT, REASON_LABELS[REASON_CONFLICT]
    if status.state == KnowledgeState.UNKNOWN.value:
        return REASON_ABSENT, REASON_LABELS[REASON_ABSENT]
    if status.state == KnowledgeState.SEMANTIC_SIGNAL.value:
        return REASON_SIGNAL_ONLY, REASON_LABELS[REASON_SIGNAL_ONLY]
    if status.state == KnowledgeState.INFORMATION.value:
        return REASON_INFORMATION_ONLY, REASON_LABELS[REASON_INFORMATION_ONLY]
    if status.state == KnowledgeState.CANDIDATE.value:
        if status.conflicting_candidates > 0:
            return REASON_CONFLICT, REASON_LABELS[REASON_CONFLICT]
        if status.pending_candidates > 0 and status.candidates == status.pending_candidates:
            return REASON_PENDING_VALIDATION, REASON_LABELS[REASON_PENDING_VALIDATION]
        if 1 <= status.sources <= single_source_max:
            return REASON_SINGLE_SOURCE, REASON_LABELS[REASON_SINGLE_SOURCE]
        if status.confidence < low_conf_threshold:
            return REASON_LOW_CONFIDENCE, REASON_LABELS[REASON_LOW_CONFIDENCE]
        return REASON_LEARNING, REASON_LABELS[REASON_LEARNING]
    # validated / consolidated → conoscenza disponibile: nessun blocco.
    return REASON_NONE, REASON_NONE


def build_consolidation_steps(status: KnowledgeStatus) -> List[str]:
    steps = list(CONSOLIDATION_STEPS.get(status.state, []))
    # Con zero candidati `pending` le azioni "attendere la validazione dei
    # candidati in attesa" e "ripetere la domanda dopo la validazione"
    # presuppongono una validazione in corso che non esiste (es. candidati tutti
    # respinti): sostituite con l'azione realmente utile.
    if status.state == KnowledgeState.CANDIDATE.value and not status.pending_candidates:
        steps = [
            s for s in steps
            if "Attendere la validazione" not in s
            and "Ripetere la domanda dopo la validazione" not in s
        ]
        steps.append(
            "Nessun candidato risulta pendente: fornire fonti indipendenti "
            "con contenuto verificabile sul concetto."
        )
    return steps


# ── Indicatori interpretabili ────────────────────────────────────────────────

_INDICATOR_DEFS: Dict[str, Dict[str, str]] = {
    "overall": {
        "label": "Confidenza complessiva",
        "meaning": "Giudizio sintetico sulla affidabilità della risposta.",
        "how_computed": "Combinazione geometrica pesata di similarità, "
                       "copertura, fonti e accordo neurale.",
        "why": "Sotto la soglia di risposta AEON non può rispondere con "
               "affidabilità, anche se alcuni segnali sono alti.",
    },
    "semantic_similarity": {
        "label": "Similarità semantica",
        "meaning": "Quanto i contenuti recuperati somigliano alla domanda.",
        "how_computed": "Coseno tra l'embedding della domanda e quelli dei "
                       "contenuti in memoria.",
        "why": "Una similarità media indica un match parziale: frammenti "
               "correlati, non conoscenza definita.",
    },
    "memory_coverage": {
        "label": "Copertura memoria",
        "meaning": "Quanto la domanda è coperta da elementi recuperati in "
                   "memoria.",
        "how_computed": "Rapporto tra contesto coperto ed elementi presenti "
                       "in memoria.",
        "why": "Una copertura alta significa solo che sono stati recuperati "
               "elementi correlati: NON implica conoscenza consolidata o "
               "fatti validati.",
    },
    "neuron_agreement": {
        "label": "Accordo neurale",
        "meaning": "Coerenza interna dell'interpretazione della domanda.",
        "how_computed": "Similarità media tra gli stati dei neuroni attivati "
                       "e l'embedding della domanda.",
        "why": "Misura l'interpretazione, non la veridicità: un accordo alto "
               "non garantisce che esista conoscenza consolidata.",
    },
    "knowledge_sources": {
        "label": "Fonti consultate",
        "meaning": "Numero di elementi recuperati durante la consultazione.",
        "how_computed": "Conteggio dei contenuti utilizzati nel retrieval.",
        "why": "Un numero basso di fonti (o una sola) rende il fatto non "
               "consolidabile.",
    },
}

_INDICATOR_LABELS = {
    "semantic_similarity": "Similarità semantica",
    "memory_coverage": "Copertura memoria",
    "neuron_agreement": "Accordo neurale",
    "knowledge_sources": "Fonti consultate",
    "overall": "Confidenza complessiva",
}


def build_indicators(router_result: Optional[Dict[str, Any]]) -> List[Indicator]:
    router_result = router_result or {}
    explanation = router_result.get("explanation") or {}
    breakdown = router_result.get("confidence_breakdown") or {}

    values: Dict[str, float] = {
        "overall": _safe_float(router_result.get("confidence"),
                               _safe_float(breakdown.get("overall"))),
        "semantic_similarity": _safe_float(explanation.get("semantic_similarity")),
        "memory_coverage": _safe_float(explanation.get("memory_coverage")),
        "neuron_agreement": _safe_float(explanation.get("neuron_agreement")),
        "knowledge_sources": float(int(explanation.get("knowledge_sources", 0) or 0)),
    }

    out: List[Indicator] = []
    for key, value in values.items():
        # A retrieval measure the path never computed is absent, not 0%:
        # the graph answer showed "Fonti consultate: 0" next to four sources.
        if key != "overall" and key not in explanation:
            continue
        if key == "knowledge_sources":
            indicator_value = value
            meaning = _INDICATOR_DEFS[key]["meaning"]
            how = _INDICATOR_DEFS[key]["how_computed"]
            why = _INDICATOR_DEFS[key]["why"]
        else:
            indicator_value = float(value)
            meaning = _INDICATOR_DEFS[key]["meaning"]
            how = _INDICATOR_DEFS[key]["how_computed"]
            why = _INDICATOR_DEFS[key]["why"]
        out.append(Indicator(
            key=key,
            label=_INDICATOR_LABELS.get(key, key),
            value=indicator_value,
            meaning=meaning,
            how_computed=how,
            why=why,
        ))
    return out


# ── Testo narrativo ──────────────────────────────────────────────────────────

def build_explanation(status: KnowledgeStatus) -> str:
    # La descrizione di testa non può affermare un'attesa di validazione quando
    # lo stato è un conflitto reale: usa la variante coerente.
    parts = [state_description(status)]
    if status.state == KnowledgeState.CONSOLIDATED.value:
        parts.append(
            f"{status.consolidated_facts} fatto/i consolidato/i, "
            f"{status.relations} relazione/i, {status.sources} fonte/i."
        )
    elif status.state == KnowledgeState.CANDIDATE.value:
        # L'attesa di validazione è un fatto, non un'etichetta del livello:
        # si dichiara solo se esistono realmente candidati `pending`.
        if status.pending_candidates:
            parts.append(
                f"{status.candidates} candidato/i (di cui "
                f"{status.pending_candidates} in attesa di validazione), "
                f"{status.validated_facts} validato/i, "
                f"{status.retrieved_items} elemento/i recuperato/i."
            )
        else:
            parts.append(
                f"{status.candidates} candidato/i, nessuno pendente, "
                f"{status.validated_facts} validato/i, "
                f"{status.retrieved_items} elemento/i recuperato/i."
            )
    elif status.state == KnowledgeState.INFORMATION.value:
        parts.append(
            f"{status.retrieved_items} informazione/i recuperata/e da "
            f"{status.sources} fonte/i, ma nessun candidato o fatto validato."
        )
    elif status.state == KnowledgeState.SEMANTIC_SIGNAL.value:
        parts.append(
            f"{status.activated_concepts} concetto/i riconosciuto/i, nessuna "
            f"informazione né conoscenza acquisita."
        )
    elif status.state == KnowledgeState.UNKNOWN.value:
        parts.append("Nessun dato disponibile.")
    elif status.state == KnowledgeState.CONFLICT.value:
        parts.append(
            f"{status.conflicting_candidates} informazione/i in conflitto "
            f"rilevate tra i candidati."
        )
    return " ".join(parts)


def build_refusal_answer(
    status: KnowledgeStatus,
    topic: str = "",
) -> str:
    """Risposta esplicativa quando AEON non può rispondere in modo
    affidabile: descrive lo stato reale, le evidenze, il perché del rifiuto e
    l'azione necessaria.

    Formato (spec §8):

        Stato: <label>.
        <dichiarazione di non conoscenza>

        Evidenze:
        Candidati: N
        Fatti validati: N
        Informazioni recuperate: N
        Fonti: ...

        Motivazione:
        Non rispondo perché: ...

        Azione necessaria:
        Per consolidare: ...
    """
    if status.refusal_text:
        return status.refusal_text
    topic = topic or (status.concepts[0] if status.concepts else "")
    in_conflict = status.state == KnowledgeState.CONFLICT.value
    label = state_label(KnowledgeLevel(status.level), in_conflict=in_conflict)
    # Mai un'attesa di validazione sotto conflitto o senza candidati `pending`.
    acquired = acquisition_statement(status)

    lines = [] if in_conflict else [ABSTENTION_LEAD, ""]
    lines.append(f"Stato della conoscenza su {topic}: {label}.")
    if acquired:
        lines.append(acquired)

    evidence_lines = ["", "Evidenze:"]
    evidence_lines.append(f"Candidati: {status.candidates}")
    # Scomposizione dichiarata solo quando esiste: il totale da solo lascia
    # credere che un candidato respinto o in conflitto sia in attesa.
    if status.conflicting_candidates:
        evidence_lines.append(
            f"Candidati in conflitto: {status.conflicting_candidates}"
        )
    if status.superseded_conflict_candidates:
        evidence_lines.append(
            "Candidati con verdetto di conflitto storico superato: "
            f"{status.superseded_conflict_candidates} "
            "(registrati prima della semantica R6/R7; il detector certificato "
            "non li riproduce, quindi non contano come conflitto)"
        )
    if status.rejected_candidates:
        evidence_lines.append(
            f"Candidati rifiutati in validazione: {status.rejected_candidates}"
        )
    evidence_lines.append(f"Fatti validati: {status.validated_facts}")
    evidence_lines.append(f"Informazioni recuperate: {status.retrieved_items}")
    if status.source_list:
        evidence_lines.append(f"Fonti: {', '.join(status.source_list[:10])}")
    elif status.sources > 0:
        evidence_lines.append(f"Fonti: {status.sources}")

    motivation_lines = ["", "Motivazione:"]
    if status.block_reason_text:
        motivation_lines.append(f"Non rispondo perché: {status.block_reason_text}")
    else:
        motivation_lines.append("Non rispondo perché: la conoscenza disponibile "
                                "non supera la soglia richiesta.")

    action_lines = ["", "Azione necessaria:"]
    if status.consolidation_steps:
        action_lines.append("Per consolidare: " + "; ".join(status.consolidation_steps))
    else:
        action_lines.append("Per consolidare: acquisire fonti pertinenti, "
                            "creare candidati, validare.")

    return "\n".join(lines + evidence_lines + motivation_lines + action_lines)


# ── Audit del recupero: diagnosi strutturata ────────────────────────────────

# Il layer successivo mancante per ogni stato del Cognitive State Model.
# La catena completa è:
#   source → information → cognitive_object → candidate → validation →
#   knowledge(validated) → knowledge_graph(consolidated) → knowledge_state →
#   memory → cognitive_retrieval
# missing_layer indica SEMPRE il primo anello della catena non raggiunto:
# mai "consolidated" quando esiste solo informazione, e mai "information"
# quando non esiste alcun dato.
_MISSING_LAYER_BY_STATE: Dict[str, str] = {
    KnowledgeState.UNKNOWN.value: "information",
    KnowledgeState.SEMANTIC_SIGNAL.value: "information",
    KnowledgeState.INFORMATION.value: "candidate",
    KnowledgeState.CANDIDATE.value: "validation",
    KnowledgeState.VALIDATED.value: "knowledge_graph",
    KnowledgeState.CONSOLIDATED.value: "none",
    KnowledgeState.CONFLICT.value: "conflict_resolution",
}


def compute_recovery_diagnosis(
    status: KnowledgeStatus,
    query: str = "",
    inference_available: bool = False,
) -> Dict[str, Any]:
    """Diagnosi strutturata del recupero per una query.

    È di sola lettura: deriva ogni campo da un ``KnowledgeStatus`` già
    calcolato (vedi ``detect_knowledge_state``) e non tocca alcuna fonte.

    Non confonde MAI "nessuna conoscenza consolidata" con "nessuna
    informazione disponibile": i due stati producono campi e layer mancanti
    diversi (``missing_layer="information"`` vs ``missing_layer="candidate"``).
    """
    information_found = bool(
        status.retrieved_items > 0
        or status.memory_hits > 0
        or status.sources > 0
        or bool(status.provenance)
    )
    return {
        "query": query,
        "information_found": information_found,
        "cognitive_objects": int(status.activated_concepts),
        "candidates": int(status.candidates),
        "validated": int(status.validated_facts),
        "relations": int(status.relations),
        "provenance": [p for p in status.provenance[:10]],
        "knowledge_state": status.state,
        "consolidated": int(status.consolidated_facts),
        "inference_available": bool(inference_available),
        "answer_confidence": round(float(status.confidence), 3),
        "missing_layer": _MISSING_LAYER_BY_STATE.get(status.state, "information"),
        "decision": status.decision,
        "block_reason": status.block_reason,
        "block_reason_text": status.block_reason_text,
        "consolidation_steps": list(status.consolidation_steps),
    }
