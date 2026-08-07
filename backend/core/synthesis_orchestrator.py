from __future__ import annotations

import logging
from typing import Dict, List, Optional

import numpy as np

from core.cognitive_engine import CognitiveEngine
from core.evolutionary_memory import EvolutionaryMemory
from core.file_parser import FileParser
from models.state import EvidenceItem, QuestionAnalysis, StructuredResponse

log = logging.getLogger("aeon")

# Minimum average confidence of top internal memory matches above which
# external document/web retrieval is skipped (spec v6.0 s.13).
INTERNAL_KNOWLEDGE_MIN_STRENGTH = 0.5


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
    ) -> StructuredResponse:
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

        doubt_reasons = self._compute_doubt_reasons(engine_doubt, engine_confidence, evidence_list)
        knowledge_gaps = self._identify_knowledge_gaps(question, evidence_list)

        processing_path = self._determine_processing_path(evidence_list, web_results)

        return StructuredResponse(
            answer=primary_answer,
            evidence=evidence_list,
            confidence_score=engine_confidence,
            doubt_reasons=doubt_reasons,
            knowledge_gaps=knowledge_gaps,
            processing_path=processing_path,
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
                               evidence: List[EvidenceItem]) -> List[str]:
        reasons = []
        if doubt > 0.5:
            reasons.append(f"Dubbio elevato ({doubt:.2f}) — risposta incerta")
        if confidence < 0.4:
            reasons.append("Confidenza neurale bassa — pochi neuroni attivati correttamente")
        if len(evidence) < 2:
            reasons.append("Poche fonti consultate per supportare la risposta")
        high_conf = [e for e in evidence if e.confidence > 0.7]
        if not high_conf and evidence:
            reasons.append("Nessuna fonte con confidenza alta disponibile")
        if not reasons:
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
