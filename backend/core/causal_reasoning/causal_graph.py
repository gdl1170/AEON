from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from .models import CausalGraph, CausalRelation

log = logging.getLogger("aeon")

_CAUSAL_PATTERNS: List[str] = [
    r"\b(causa|provoca|produce|genera|porta\s+a|conduce\s*a|"
    r"determina|scatena|innesca|origina|favorisce|influenza|"
    r"riduce|aumenta|blocca|attiva|crea|forma|trasforma)\b",
    r"\b(dovuto\s+a|a\s+causa\s+di|grazie\s+a|per\s+effetto\s+di|"
    r"come\s+conseguenza\s+di|a\s+seguito\s+di)\b",
    r"\b(causes|leads\s+to|results\s+in|produces|triggers|"
    r"generates|creates|reduces|increases|blocks|activates|"
    r"influences|affects)\b",
    r"\b(due\s+to|because\s+of|as\s+a\s+result\s+of|"
    r"as\s+a\s+consequence\s+of)\b",
]

_TRANSITION_WORDS = [
    "which", "that", "this", "then", "thus", "therefore",
    "che", "cui", "questo", "poi", "quindi", "perciò",
]


class CausalGraphBuilder:
    """Builds a causal knowledge graph from text items.

    Extracts Cause → Mechanism → Effect triples from knowledge item
    content using causal language patterns.
    """

    def __init__(self, ontology: Optional[Any] = None,
                 knowledge_graph: Optional[Any] = None):
        self._ontology = ontology
        self._knowledge_graph = knowledge_graph

    def build_causal_graph(self, knowledge_items: List[Any],
                           query: str = "",
                           domain: str = "general") -> CausalGraph:
        """Transform text knowledge items into a causal graph."""
        graph = CausalGraph()

        for item in knowledge_items:
            content = getattr(item, 'content', '') or ''
            source = getattr(item, 'source', '') or ''
            confidence = getattr(item, 'confidence', 0.5) or 0.5

            relations = self._extract_relations(content, source, confidence, domain)
            for rel in relations:
                graph.add_relation(rel)

        return graph

    def _extract_relations(self, content: str, source: str,
                            confidence: float,
                            domain: str) -> List[CausalRelation]:
        relations: List[CausalRelation] = []
        sentences = re.split(r'[.!?]+', content)

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            rel = self._parse_causal_sentence(sentence, source, confidence, domain)
            if rel:
                relations.append(rel)

        return relations

    def _parse_causal_sentence(self, sentence: str, source: str,
                                confidence: float,
                                domain: str) -> Optional[CausalRelation]:
        lower = sentence.lower()
        best_match: Optional[Tuple[str, str, str, float]] = None

        for pattern in _CAUSAL_PATTERNS:
            m = re.search(pattern, lower)
            if m:
                signal = m.group(0)
                cause_part = sentence[:m.start()].strip().strip(",").strip()
                effect_part = sentence[m.end():].strip().strip(",").strip()

                if not cause_part or not effect_part:
                    continue

                mechanism = self._infer_mechanism(signal, cause_part, effect_part)
                adj_conf = min(1.0, confidence * 1.1)
                if not best_match or adj_conf > best_match[3]:
                    best_match = (cause_part, mechanism, effect_part, adj_conf)

        if best_match:
            return CausalRelation(
                cause=best_match[0].capitalize(),
                mechanism=best_match[1],
                effect=best_match[2].capitalize(),
                confidence=round(best_match[3], 2),
                evidence=sentence,
                source=source,
                domain=domain,
            )

        if "->" in sentence or "→" in sentence:
            parts = re.split(r"\s*(->|→)\s*", sentence)
            clean = [p.strip() for p in parts if p.strip() and p.strip() not in ("->", "→")]
            if len(clean) >= 2:
                cause = clean[0]
                effect = clean[-1]
                mid = clean[1:-1]
                mechanism = " → ".join(mid) if mid else self._infer_mechanism("", cause, effect)
                return CausalRelation(
                    cause=cause.capitalize(),
                    mechanism=mechanism,
                    effect=effect.capitalize(),
                    confidence=round(confidence * 0.8, 2),
                    evidence=sentence,
                    source=source,
                    domain=domain,
                )

        return None

    def _infer_mechanism(self, signal: str, cause: str, effect: str) -> str:
        signal_lower = signal.lower().strip()
        cause_lower = cause.lower().strip()
        effect_lower = effect.lower().strip()

        mechanism_map = {
            "causa": f"{cause_lower} produce {effect_lower}",
            "provoca": f"{cause_lower} scatena {effect_lower}",
            "produce": f"{cause_lower} genera {effect_lower}",
            "genera": f"{cause_lower} produce {effect_lower}",
            "porta a": f"{cause_lower} transizione verso {effect_lower}",
            "conduce a": f"{cause_lower} transizione verso {effect_lower}",
            "determina": f"{cause_lower} determina {effect_lower}",
            "riduce": f"{cause_lower} riduce {effect_lower}",
            "aumenta": f"{cause_lower} aumenta {effect_lower}",
            "attiva": f"{cause_lower} attiva {effect_lower}",
            "blocca": f"{cause_lower} blocca {effect_lower}",
            "crea": f"{cause_lower} crea {effect_lower}",
            "causes": f"{cause_lower} produces {effect_lower}",
            "leads to": f"{cause_lower} transitions to {effect_lower}",
            "results in": f"{cause_lower} results in {effect_lower}",
            "produces": f"{cause_lower} produces {effect_lower}",
            "triggers": f"{cause_lower} triggers {effect_lower}",
            "reduces": f"{cause_lower} reduces {effect_lower}",
            "increases": f"{cause_lower} increases {effect_lower}",
            "activates": f"{cause_lower} activates {effect_lower}",
            "blocks": f"{cause_lower} blocks {effect_lower}",
            "dovuto a": f"{effect_lower} causato da {cause_lower}",
            "a causa di": f"{effect_lower} causato da {cause_lower}",
            "due to": f"{effect_lower} caused by {cause_lower}",
            "because of": f"{effect_lower} caused by {cause_lower}",
        }

        return mechanism_map.get(signal_lower, f"{cause_lower} → {effect_lower}")
