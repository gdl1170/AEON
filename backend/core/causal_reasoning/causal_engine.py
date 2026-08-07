from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

from .causal_graph import CausalGraphBuilder
from .causal_inference import CausalInferenceEngine
from .causal_validator import CausalValidator
from .domain_alignment import DomainAlignmentEngine
from .mechanism_builder import MechanismBuilder
from .models import (
    CausalExplanation,
    CausalGraph,
    CausalReasoningTrace,
    DomainResult,
)

log = logging.getLogger("aeon")

_CAUSAL_QUERY_SIGNALS = [
    "cosa causa", "cosa provoca", "cosa produce",
    "perché", "perche",
    "qual è la causa", "quali sono le cause",
    "cosa porta a", "cosa determina",
    "cosa succede se", "cosa accade se",
    "what causes", "why does", "why is",
    "what leads to", "what triggers",
    "what happens if", "what is the cause",
    "what are the causes", "what results in",
    "qual è il meccanismo", "come funziona il meccanismo",
]


class CausalEngine:
    """Orchestrates the causal reasoning pipeline.

    Pipeline:
        query → DomainAlignment → CausalGraphBuilder → CausalInferenceEngine
             → CausalValidator → CausalExplanation
    """

    def __init__(self,
                 domain_aligner: Optional[DomainAlignmentEngine] = None,
                 graph_builder: Optional[CausalGraphBuilder] = None,
                 inference_engine: Optional[CausalInferenceEngine] = None,
                 mechanism_builder: Optional[MechanismBuilder] = None,
                 validator: Optional[CausalValidator] = None,
                 ontology: Optional[Any] = None,
                 knowledge_graph: Optional[Any] = None,
                 world_model: Optional[Any] = None):
        self._domain_aligner = domain_aligner or DomainAlignmentEngine(
            ontology=ontology, world_model=world_model)
        self._graph_builder = graph_builder or CausalGraphBuilder(
            ontology=ontology, knowledge_graph=knowledge_graph)
        self._inference_engine = inference_engine or CausalInferenceEngine(
            ontology=ontology, knowledge_graph=knowledge_graph)
        self._mechanism_builder = mechanism_builder or MechanismBuilder(
            ontology=ontology, world_model=world_model)
        self._validator = validator or CausalValidator()
        self._ontology = ontology
        self._knowledge_graph = knowledge_graph
        self._world_model = world_model

    @staticmethod
    def is_causal_query(query: str) -> bool:
        """Quick heuristic check if a query asks for causal reasoning."""
        q_lower = query.lower().strip()
        for signal in _CAUSAL_QUERY_SIGNALS:
            if signal in q_lower:
                return True
        return False

    def reason(self, query: str,
               knowledge_items: Optional[List[Any]] = None,
               entities: Optional[List[str]] = None,
               grounding_result: Any = None,
               context: Optional[Dict[str, Any]] = None
               ) -> CausalReasoningTrace:
        """Run the full causal reasoning pipeline."""
        start = time.time()

        # Step 1: Domain alignment
        domain_result = self._domain_aligner.align_domain(
            query, entities=entities, context=context)

        # Step 2: Filter items through grounding if available
        items = knowledge_items or []
        if grounding_result is not None:
            accepted = getattr(grounding_result, 'accepted_items', None)
            if accepted is not None:
                items = list(accepted)
            rejected = getattr(grounding_result, 'rejected_items', [])
        else:
            rejected = []

        rejected_texts = []
        for r in rejected:
            c = getattr(r, 'content', '') or getattr(r, 'item', None)
            if hasattr(c, 'content'):
                c = c.content
            if isinstance(c, str):
                rejected_texts.append(c[:80])
            elif isinstance(r, str):
                rejected_texts.append(r[:80])

        # Step 3: Build causal graph from knowledge items
        causal_graph = self._graph_builder.build_causal_graph(
            items, query=query, domain=domain_result.domain)

        # Step 4: Infer causal chain
        effect = self._extract_effect_from_query(query)
        trace = self._inference_engine.infer_cause(
            effect=effect,
            causal_graph=causal_graph if causal_graph.edges else None,
            domain=domain_result.domain,
            query=query,
        )
        trace.domain = domain_result.domain

        # Step 5: Validate
        trace = self._validator.validate_chain(
            trace, domain_result=domain_result,
            rejected_knowledge=rejected_texts)

        elapsed = time.time() - start
        trace.duration_ms = round(elapsed * 1000, 1)

        if trace.conclusion is None and trace.status == "insufficient_causal_evidence":
            log.info(
                f"Causal: insufficient evidence for '{query}' "
                f"(domain={domain_result.domain}, "
                f"items={len(items)}, rejected={len(rejected_texts)})"
            )

        return trace

    def _extract_effect_from_query(self, query: str) -> str:
        """Extract the effect/concept from the query."""
        q_lower = query.lower().strip()

        patterns = [
            (r"cosa causa\s+(.+?)\??\s*$", "causa"),
            (r"cosa provoca\s+(.+?)\??\s*$", "provoca"),
            (r"cosa produce\s+(.+?)\??\s*$", "produce"),
            (r"perch[èée]\s+(.+?)\??\s*$", "perch"),
            (r"qual[ea]\s+(è|sono)\s+(la|le)\s+caus[ae]\s+(di|de[lgi])\s+(.+?)\??\s*$", "causa_di"),
            (r"what causes\s+(.+?)\??\s*$", "what_causes"),
            (r"why (does|is|are|do)\s+(.+?)\??\s*$", "why"),
            (r"what (is|are) the cause[s]?\s+(of|for)\s+(.+?)\??\s*$", "cause_of"),
            (r"what leads to\s+(.+?)\??\s*$", "leads_to"),
            (r"qual è il meccanismo (di|dietro)\s+(.+?)\??\s*$", "meccanismo"),
            (r"what happens if\s+(.+?)\??\s*$", "happens_if"),
            (r"cosa succede se\s+(.+?)\??\s*$", "succede_se"),
        ]

        import re as _re
        for pattern, label in patterns:
            m = _re.search(pattern, q_lower)
            if m:
                raw = m.group(m.lastindex or 1).strip()
                if label in ("why", "succede_se", "happens_if"):
                    raw = m.group(m.lastindex or 1).strip()
                return self._normalize_effect(raw)

        # Fallback: use the last noun phrase
        words = [w for w in q_lower.split() if len(w) > 3]
        if words:
            return words[-1].capitalize()
        return q_lower.capitalize()

    def _normalize_effect(self, raw: str) -> str:
        """Normalize extracted effect to a clean concept for graph lookup."""
        raw = raw.strip().lower()
        stop_prefixes = [
            "il ", "lo ", "la ", "i ", "gli ", "le ", "un ", "uno ", "una ",
            "the ", "a ", "an ", "del ", "dello ", "della ", "dei ", "degli ",
        ]
        for p in stop_prefixes:
            if raw.startswith(p):
                raw = raw[len(p):]
                break
        raw = raw.strip().strip(".,!?;:")
        if "quando" in raw:
            raw = raw.split("quando")[0].strip()
        if raw.endswith("?"):
            raw = raw[:-1].strip()
        return raw.capitalize()

    def build_explanation(self, query: str, trace: CausalReasoningTrace,
                          domain_result: DomainResult,
                          rejected_texts: Optional[List[str]] = None
                          ) -> CausalExplanation:
        """Build a human-readable causal explanation."""
        return CausalExplanation(
            question=query,
            domain_identified=domain_result.domain,
            evidence_used=trace.premises,
            causal_chain=trace.causal_chain,
            rejected_knowledge=rejected_texts or [],
            confidence=trace.confidence,
            uncertainty=(
                "Low confidence" if trace.confidence < 0.5
                else "Some uncertainty" if trace.confidence < 0.8
                else "High confidence"
            ),
        )
