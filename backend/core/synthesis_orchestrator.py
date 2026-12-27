from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

import numpy as np

from core.cognitive_engine import CognitiveEngine
from core.evolutionary_memory import EvolutionaryMemory
from core.file_parser import FileParser
from core.knowledge_explanation import ABSTENTION_LEAD
from models.state import EvidenceItem, QuestionAnalysis, StructuredResponse

log = logging.getLogger("aeon")

# Minimum average confidence of top internal memory matches above which
# external document/web retrieval is skipped (spec v6.0 s.13).
INTERNAL_KNOWLEDGE_MIN_STRENGTH = 0.5

# The closed set of doubt-reason kinds. A reason is a kind plus a human
# detail; consumers may branch on the kind, never parse the detail.
DOUBT_REASON_KINDS = (
    "no_knowledge",
    "capability_unavailable",
    "retrieval_failed",
    "low_confidence",
    "classifier_uncertain",
)

# A request that asks *how to build/plan* something asks for an operational
# capability, not for a definition. Closed class, planning verbs only: the
# taxonomy labels the abstention, it never changes the answer or the route.
# "come si progetta una startup", "come pianificare un lancio", "avvia
# un'impresa", "progetta un piano" are operational; "che cos'è un progetto"
# is not, because the noun is not a verb form.
_ABSENT_CAPABILITY_PATTERNS = (
    re.compile(
        r"\bcome\s+(?:si\s+)?(?:progett|pianific|avvi|lanci|gestion|redig)\w*",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:^|[.!?]\s*)(?:progetta|pianifica|avvia|redigi)\b",
        re.IGNORECASE,
    ),
)


def asks_for_absent_capability(question: str) -> bool:
    """True when the request asks for build/plan work AEON cannot execute."""
    text = str(question or "")
    return any(pattern.search(text) for pattern in _ABSENT_CAPABILITY_PATTERNS)


def classify_doubt_reasons(
    *,
    answer: str,
    question: str = "",
    confidence: float = 0.0,
    doubt: float = 0.0,
    evidence: Optional[List[Any]] = None,
    knowledge_gaps: Optional[List[str]] = None,
    response_mode: str = "",
    knowledge_status: str = "",
    degraded_phases: Optional[List[str]] = None,
    matched_pattern: str = "",
    route_reason: str = "",
) -> List[Dict[str, str]]:
    """Map the doubts already computed by the pipeline to a closed kind set.

    No new thresholds: ``doubt > 0.5`` and ``confidence < 0.4`` are the ones
    ``SynthesisOrchestrator._compute_doubt_reasons`` already uses. The list is
    deterministic, one entry per kind, in the order of ``DOUBT_REASON_KINDS``.
    """
    reasons: List[Dict[str, str]] = []
    seen = set()
    gaps = [g for g in (knowledge_gaps or []) if str(g or "").strip()]
    evidence = evidence or []
    phases = [p for p in (degraded_phases or []) if str(p or "").strip()]
    abstained = str(answer or "").lstrip().startswith(ABSTENTION_LEAD)
    capability_missing = (
        str(response_mode or "") == "capability_unavailable"
        or str(knowledge_status or "") == "capability_unavailable"
    )

    def add(kind: str, detail: str) -> None:
        if kind in seen:
            return
        seen.add(kind)
        reasons.append({"kind": kind, "detail": detail})

    if capability_missing:
        add(
            "capability_unavailable",
            "La richiesta richiede una capacità operativa che AEON non "
            "possiede; nessun artefatto è stato prodotto."
            + (f" {str(route_reason).strip()}" if str(route_reason).strip() else ""),
        )
    elif abstained and asks_for_absent_capability(question):
        add(
            "capability_unavailable",
            "La richiesta chiede di progettare/pianificare un artefatto: AEON "
            "non dispone di un motore di pianificazione operativa.",
        )
    if abstained:
        detail = "Nessuna conoscenza consolidata pertinente alla domanda."
        if gaps:
            detail = f"Nessuna conoscenza consolidata pertinente: {gaps[0][:160]}"
        add("no_knowledge", detail)
    if phases:
        add("retrieval_failed", "Fasi di retrieval degradate: " + ", ".join(phases[:4]) + ".")
    if doubt > 0.5:
        add("low_confidence", f"Dubbio elevato ({doubt:.2f}) — risposta incerta")
    elif confidence < 0.4:
        add(
            "low_confidence",
            "Confidenza bassa — nessuna prova sufficiente a sostenere la "
            "risposta.",
        )
    if str(matched_pattern or "") == "knowledge:default" or (
        "nessuna categoria specifica" in str(route_reason or "").lower()
    ):
        add(
            "classifier_uncertain",
            "Il classificatore non ha riconosciuto una categoria specifica: "
            "la richiesta è stata trattata come conoscenza generica.",
        )
    return reasons



def render_argumentation(plan: Any, answer: str, engine_confidence: float) -> str:
    """Render an ArgumentationPlan into natural-language argumentation
    appended to the answer text.

    Pure renderer: transforms the structured plan into readable prose
    without adding any content that is not present in the plan.  A plan
    with level NONE produces no change.
    """
    if plan is None:
        return answer
    level = getattr(plan, "argumentation_level", None)
    if not level or level == "none":
        return answer

    evidence = getattr(plan, "supporting_evidence", None) or []
    premises = getattr(plan, "premises", None) or []
    inferences = getattr(plan, "inferences", None) or []
    limitations = getattr(plan, "limitations", None) or []
    conclusion = getattr(plan, "conclusion", None) or ""
    reasoning_type = getattr(plan, "reasoning_type", None) or ""
    claims = getattr(plan, "supporting_claims", None) or []

    if not (evidence or premises or inferences):
        return answer

    parts: List[str] = []

    if conclusion:
        parts.append(f"Argomentazione — conclusione: {conclusion}")
    elif claims:
        parts.append(f"Argomentazione - argomenti: {'; '.join(claims[:3])}")
    else:
        parts.append("Argomentazione:")

    if level in ("standard", "detailed", "full_trace") and premises:
        premise_lines = []
        for p in premises[:4]:
            text = p.text.strip()
            if not text:
                continue
            status = getattr(p, "epistemic_status", "unknown")
            if len(premise_lines) < 3:
                premise_lines.append(f"• {text}" + (f" ({status})" if status != "supported" else ""))
        if premise_lines:
            parts.append("Premesse:")
            parts.extend(premise_lines)

    if level in ("detailed", "full_trace") and inferences:
        inf_lines = []
        for i in inferences[:3]:
            desc = (getattr(i, "description", "") or "").strip()
            rtype = getattr(i, "reasoning_type", "") or ""
            if desc and len(desc) > 5:
                label = f" ({rtype})" if rtype and rtype.lower() != "deductive" else ""
                inf_lines.append(f"• {desc}{label}")
        if inf_lines:
            parts.append("Inferenze:")
            parts.extend(inf_lines)

    if evidence and level in ("standard", "detailed", "full_trace"):
        sources: List[str] = []
        for e in evidence[:3]:
            name = getattr(e, "source_name", "") or ""
            content = getattr(e, "content", "") or ""
            if name:
                sources.append(name)
            elif content:
                sources.append(content[:80])
        if sources:
            parts.append(f"Evidenze su cui si basa: {'; '.join(dict.fromkeys(sources))}")

    if reasoning_type:
        parts.append(f"Tipo di ragionamento: {reasoning_type}")

    if limitations and level in ("detailed", "full_trace"):
        parts.append("Limiti: " + "; ".join(limitations[:3]))

    if not parts:
        return answer

    rendered = "\n\n".join(parts)
    return f"{answer}\n\n{rendered}"


# Producer-declared origin of a reply to a chat turn (greeting, thanks,
# identity, help). The router answers these without retrieval or reasoning, so
# no evidence may be attached and no knowledge path may be claimed for them.
CONVERSATIONAL_ORIGIN = "conversational_turn"
CONVERSATIONAL_PATH = "conversational_turn"


class SynthesisOrchestrator:
    def __init__(self, engine: CognitiveEngine, memory: EvolutionaryMemory, file_parser: FileParser):
        self.engine = engine
        self.memory = memory
        self.file_parser = file_parser

    def synthesize(
        self,
        question: QuestionAnalysis,
        engine_answer: str,
        engine_confidence: float,
        engine_doubt: float,
        web_results: Optional[List[Dict]] = None,
        kg_provenance: Optional[Dict] = None,
        argumentation_plan: Any = None,
        doubt_context: Optional[Dict[str, Any]] = None,
    ) -> StructuredResponse:
        if kg_provenance and kg_provenance.get("origin") == CONVERSATIONAL_ORIGIN:
            # The producer declared a chat turn: nothing was consulted to write
            # the reply, so retrieving memory for the question here would attach
            # evidence the answer never used and derive a path it never took.
            return StructuredResponse(
                answer=engine_answer,
                evidence=[],
                confidence_score=engine_confidence,
                doubt_reasons=[],
                knowledge_gaps=[],
                processing_path=CONVERSATIONAL_PATH,
                doubt_reasons_detailed=[],
            )

        memory_items = self._retrieve_relevant_memory(question.embedding, top_k=10)

        # Spec v6.0 s.13: no blind retrieval. Document/web retrieval enters
        # ONLY when internal knowledge is missing or insufficient.
        internal_strength = self._internal_knowledge_strength(memory_items)
        if internal_strength >= INTERNAL_KNOWLEDGE_MIN_STRENGTH:
            web_evidence: List[Dict] = []
            file_evidence: List[Dict] = []
        else:
            web_evidence = self._process_web_results(web_results, question.embedding)
            file_evidence = self._retrieve_file_knowledge(question.embedding)

        all_evidence = self._rank_and_fuse(memory_items + web_evidence + file_evidence, question.embedding)
        deduped = self._deduplicate(all_evidence)

        kg_as_origin = bool(
            kg_provenance and kg_provenance.get("origin") == "knowledge_graph"
        )
        if kg_as_origin:
            kg_concept = kg_provenance.get("concept") or "knowledge_graph"
            cfg = kg_provenance.get("confidence")
            try:
                kg_conf = float(cfg) if cfg is not None else float(engine_confidence)
            except (TypeError, ValueError):
                kg_conf = float(engine_confidence)
            kg_entry = {
                "source_type": "knowledge_graph",
                "content": (
                    f"Conoscenza consolidata dal Knowledge Graph sul concetto "
                    f"{kg_concept} (nodo di dominio)."
                ),
                "confidence": kg_conf,
                "reason": f"risposta derivata dal nodo KG {kg_concept}",
                "source_name": f"knowledge_graph:{kg_concept}",
            }
            deduped = [kg_entry] + [
                e for e in deduped if e.get("source_type") != "knowledge_graph"
            ]

        evidence_list = [
            EvidenceItem(
                source_type=e["source_type"],
                content=e["content"],
                confidence=float(e["confidence"]),
                reason=e["reason"],
                source_name=e["source_name"],
            )
            for e in deduped
        ]

        primary_answer = self._build_primary_answer(engine_answer, evidence_list, engine_confidence)
        primary_answer = render_argumentation(argumentation_plan, primary_answer, engine_confidence)

        doubt_reasons = self._compute_doubt_reasons(
            engine_doubt, engine_confidence, evidence_list, kg_origin=kg_as_origin)
        knowledge_gaps = self._identify_knowledge_gaps(question, evidence_list)
        context = doubt_context or {}
        doubt_reasons_detailed = classify_doubt_reasons(
            answer=engine_answer,
            question=question.content,
            confidence=engine_confidence,
            doubt=engine_doubt,
            evidence=evidence_list,
            knowledge_gaps=knowledge_gaps,
            response_mode=context.get("response_mode", ""),
            knowledge_status=context.get("knowledge_status", ""),
            degraded_phases=context.get("degraded_phases") or [],
            matched_pattern=context.get("matched_pattern", ""),
            route_reason=context.get("route_reason", ""),
        )

        processing_path = self._determine_processing_path(evidence_list, web_results)
        if kg_as_origin:
            processing_path = "knowledge_graph"

        return StructuredResponse(
            answer=primary_answer,
            evidence=evidence_list,
            confidence_score=engine_confidence,
            doubt_reasons=doubt_reasons,
            knowledge_gaps=knowledge_gaps,
            processing_path=processing_path,
            doubt_reasons_detailed=doubt_reasons_detailed,
        )

    def _internal_knowledge_strength(self, memory_items: List[Dict]) -> float:
        """Average confidence of the top internal memory matches (0-1)."""
        if not memory_items:
            return 0.0
        top = memory_items[:5]
        return float(np.mean([i.get("confidence", 0.0) for i in top]))

    def _retrieve_relevant_memory(self, embedding: np.ndarray, top_k: int = 10) -> List[Dict]:
        items: List[Dict] = []
        emb_norm = np.linalg.norm(embedding)
        ephemeral = self.memory.ephemeral.search(embedding, top_k=top_k // 2)
        consolidated = self.memory.consolidated.search(embedding, top_k=top_k // 2)

        for item in ephemeral:
            sim = float(np.dot(embedding, item.embedding) / (
                emb_norm * np.linalg.norm(item.embedding) + 1e-8
            ))
            score = sim * item.confidence * (1.0 + 0.1 * min(item.access_count, 10))
            content = _extract_answer_part(item.content)
            if content and len(content) > 5:
                items.append({
                    "source_type": "memory_ephemeral",
                    "content": content,
                    "embedding": item.embedding,
                    "confidence": float(item.confidence) * 0.9,
                    "score": float(score),
                    "reason": f"memoria a breve termine, accessi: {item.access_count}",
                    "source_name": item.source or "memoria_ephemeral",
                })

        for item in consolidated:
            sim = float(np.dot(embedding, item.embedding) / (
                emb_norm * np.linalg.norm(item.embedding) + 1e-8
            ))
            score = sim * item.confidence * (1.0 + 0.15 * min(item.access_count, 10))
            content = _extract_answer_part(item.content)
            if content and len(content) > 5:
                items.append({
                    "source_type": "memory_consolidated",
                    "content": content,
                    "embedding": item.embedding,
                    "confidence": float(item.confidence),
                    "score": float(score),
                    "reason": (
                        f"memoria a lungo termine{' verificata' if item.verified else ''}, "
                        f"accessi: {item.access_count}"
                    ),
                    "source_name": item.source or "memoria_consolidata",
                })

        return items

    def _process_web_results(self, web_results: Optional[List[Dict]], embedding: np.ndarray) -> List[Dict]:
        items: List[Dict] = []
        if not web_results:
            return items
        for result in web_results:
            articles = result.get("articles", [])
            country = result.get("country", "US")
            for article in articles:
                text = f"{article.get('title', '')}: {article.get('snippet', '')}"
                if not text.strip():
                    continue
                items.append({
                    "source_type": "web",
                    "content": text[:500],
                    "confidence": float(result.get("confidence", 0.5)),
                    "score": float(result.get("confidence", 0.5)) * 0.8,
                    "reason": f"scansione web ({country})",
                    "source_name": article.get("source", "web"),
                })
        return items

    def _retrieve_file_knowledge(self, embedding: np.ndarray) -> List[Dict]:
        items: List[Dict] = []
        emb_norm = np.linalg.norm(embedding)
        total_checked = 0
        for fid, info in self.file_parser.files.items():
            if total_checked >= 150:
                break
            for i in range(len(info.chunks)):
                if total_checked >= 150:
                    break
                total_checked += 1
                chunk_emb = info.get_embedding(self.engine.embed_text, i)
                chunk_norm = np.linalg.norm(chunk_emb)
                if chunk_norm < 1e-8:
                    continue
                sim = float(np.dot(embedding, chunk_emb) / (
                    emb_norm * chunk_norm + 1e-8
                ))
                if sim > 0.3:
                    items.append({
                        "source_type": "file",
                        "content": info.chunks[i][:300],
                        "embedding": chunk_emb,
                        "confidence": float(min(0.9, sim)),
                        "score": float(sim * 0.9),
                        "reason": f"documento caricato: {info.original_name}",
                        "source_name": info.original_name,
                    })
        return items

    def _rank_and_fuse(self, items: List[Dict], embedding: np.ndarray) -> List[Dict]:
        emb_norm = np.linalg.norm(embedding)
        for item in items:
            item_emb = item.get("embedding")
            if item_emb is None:
                item_emb = self.engine.embed_text(item["content"])
            sim = float(np.dot(embedding, item_emb) / (
                emb_norm * np.linalg.norm(item_emb) + 1e-8
            ))
            item["relevance"] = float(sim * item["confidence"])
            item["score"] = float(item.get("score", 0) * 0.5 + sim * item["confidence"] * 0.5)

        items.sort(key=lambda x: -x["score"])
        return items[:15]

    def _deduplicate(self, items: List[Dict]) -> List[Dict]:
        seen_texts = set()
        deduped = []
        for item in items:
            key = item["content"][:80].lower()
            if key in seen_texts:
                continue
            seen_texts.add(key)
            deduped.append(item)
        return deduped

    def _build_primary_answer(self, engine_answer: str, evidence: List[EvidenceItem],
                              confidence: float) -> str:
        if not evidence:
            return engine_answer

        # Check if engine answer is too short and could benefit from evidence
        answer_words = len(engine_answer.split())
        is_short = answer_words < 15
        is_fallback = any(p in engine_answer.lower() for p in [
            "non ho informazioni", "don't have information",
            "carica file", "upload files",
        ])

        # Enrich short/fallback answers with top evidence
        if (is_short or is_fallback) and evidence:
            high_conf_evidence = [e for e in evidence if e.confidence > 0.5][:3]
            if high_conf_evidence:
                enrichment_parts = []
                for e in high_conf_evidence:
                    content = e.content.strip()
                    if content and len(content) > 10:
                        # Capitalize first letter
                        content = content[0].upper() + content[1:] if len(content) > 1 else content
                        if not content.endswith(('.', '!', '?')):
                            content += '.'
                        enrichment_parts.append(f"• {content}")

                if enrichment_parts:
                    if is_fallback:
                        # Replace fallback entirely with evidence
                        engine_answer = "\n".join(enrichment_parts)
                    else:
                        # Append evidence to short answer
                        engine_answer += "\n\n" + "\n".join(enrichment_parts)

        # Add source references only for medium/low confidence (markdown compatible)
        top_sources = [e for e in evidence if e.confidence > 0.6][:3]
        if top_sources and confidence <= 0.8:
            source_names = set(e.source_name[:30] for e in top_sources)
            source_refs = ", ".join(source_names)
            if confidence > 0.5:
                engine_answer += f"\n\n*Fonti: {source_refs}*"
            else:
                engine_answer += f"\n\n> ⚠️ *Confidenza bassa — verifica con fonti esterne. Fonti: {source_refs}*"

        return engine_answer

    def _compute_doubt_reasons(self, doubt: float, confidence: float,
                               evidence: List[EvidenceItem],
                               kg_origin: bool = False) -> List[str]:
        reasons = []
        if doubt > 0.5:
            reasons.append(f"Dubbio elevato ({doubt:.2f}) — risposta incerta")
        if confidence < 0.4:
            reasons.append("Confidenza neurale bassa — pochi neuroni attivati correttamente")
        # A knowledge-graph answer rests on its registered provenance and on
        # the evidence class it declares for every relation. The synthetic KG
        # evidence item carries the ANSWER's confidence, not a source score,
        # and the auxiliary memory recalls are not what the answer stands on:
        # counting them produced "Nessuna fonte con confidenza alta
        # disponibile" right next to "(fonti: …)" (report 2026-12-13).
        if not kg_origin:
            if len(evidence) < 2:
                reasons.append("Poche fonti consultate per supportare la risposta")
            high_conf = [e for e in evidence if e.confidence > 0.7]
            if not high_conf and evidence:
                reasons.append("Nessuna fonte con confidenza alta disponibile")
        if not reasons and not kg_origin:
            reasons.append("Parametri nei limiti accettabili")
        return reasons[:3]

    def _identify_knowledge_gaps(self, question: QuestionAnalysis,
                                 evidence: List[EvidenceItem]) -> List[str]:
        gaps = []
        if not evidence:
            gaps.append(f"Nessuna informazione trovata su: {question.content[:80]}")
        elif all(e.confidence < 0.5 for e in evidence):
            gaps.append("Informazioni disponibili ma con confidenza insufficiente")
        topics_words = [w for w in question.content.lower().split() if len(w) > 5]
        topic_found = False
        for word in topics_words:
            for e in evidence:
                if word in e.content.lower():
                    topic_found = True
                    break
        if not topic_found and topics_words:
            pass
        return gaps[:3]

    def _determine_processing_path(self, evidence: List[EvidenceItem],
                                   web_results: Optional[List[Dict]]) -> str:
        types = set(e.source_type for e in evidence)
        has_web = web_results is not None and len(web_results) > 0
        has_files = "file" in types
        has_memory = "memory_consolidated" in types or "memory_ephemeral" in types

        if has_web and has_files:
            return "all"
        elif has_web:
            return "web+memory"
        elif has_files:
            return "file+memory"
        elif has_memory:
            return "memory_only"
        return "neural_only"


def _extract_answer_part(content: str) -> str:
    if content.startswith("Q:") and "A:" in content:
        parts = content.split("A:", 1)
        if len(parts) > 1:
            text = parts[1].strip()
            for prefix in ["Based on my sources:", "I'm analyzing this through my neural network:",
                           "I found relevant information:", "Ho trovato queste informazioni",
                           "Ecco cosa ho trovato", "In base alle mie conoscenze",
                           "Sulla base dei miei dati", "Rispondo alla tua domanda"]:
                if text.startswith(prefix):
                    text = text[len(prefix):].strip()
                    break
            return text
    return content
