from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from .models import (
    CausalGraph,
    CausalReasoningStep,
    CausalReasoningTrace,
    CausalRelation,
    CausalVerification,
    DomainResult,
)

log = logging.getLogger("aeon")

_BUILTIN_CAUSAL_KNOWLEDGE: List[CausalRelation] = [
    # Earth Science
    CausalRelation(
        cause="Movimento delle placche tettoniche",
        mechanism="accumulo di stress crostale lungo i bordi di placca",
        effect="Accumulo di stress crostale",
        confidence=0.92,
        evidence="Le placche tettoniche in movimento generano stress nella crosta terrestre.",
        source="builtin",
        domain="earth_science",
    ),
    CausalRelation(
        cause="Accumulo di stress crostale",
        mechanism="superamento della resistenza meccanica della roccia",
        effect="Rottura della faglia",
        confidence=0.93,
        evidence="Quando lo stress accumulato supera la resistenza della roccia, la faglia si rompe.",
        source="builtin",
        domain="earth_science",
    ),
    CausalRelation(
        cause="Rottura della faglia",
        mechanism="rilascio improvviso di energia elastica accumulata",
        effect="Rilascio di energia sismica",
        confidence=0.94,
        evidence="La rottura lungo la faglia libera l'energia elastica immagazzinata.",
        source="builtin",
        domain="earth_science",
    ),
    CausalRelation(
        cause="Rilascio di energia sismica",
        mechanism="propagazione di onde sismiche attraverso la crosta terrestre",
        effect="Onde sismiche",
        confidence=0.95,
        evidence="L'energia rilasciata si propaga sotto forma di onde sismiche in tutte le direzioni.",
        source="builtin",
        domain="earth_science",
    ),
    CausalRelation(
        cause="Onde sismiche",
        mechanism="vibrazione del suolo che si manifesta come scossa tellurica",
        effect="Terremoto",
        confidence=0.96,
        evidence="Le onde sismiche propagatesi attraverso la crosta terrestre causano la scossa percepita come terremoto.",
        source="builtin",
        domain="earth_science",
    ),
    # Physics: Ice floating
    CausalRelation(
        cause="Minore densità del ghiaccio rispetto all'acqua liquida",
        mechanism="la struttura cristallina del ghiaccio occupa più volume a parità di massa, generando una spinta idrostatica maggiore del peso",
        effect="Galleggiamento del ghiaccio sull'acqua",
        confidence=0.95,
        evidence="Il ghiaccio ha densità inferiore all'acqua liquida (0.917 g/cm³ vs 1.000 g/cm³). Secondo il principio di Archimede, un corpo immerso riceve una spinta verso l'alto pari al peso del volume di fluido spostato.",
        source="builtin",
        domain="physics",
    ),
    CausalRelation(
        cause="Bassa temperatura dell'acqua",
        mechanism="le molecole d'acqua formano una struttura cristallina esagonale con maggiori spazi intermolecolari",
        effect="Minore densità del ghiaccio",
        confidence=0.93,
        evidence="A 0°C le molecole d'acqua si organizzano in un reticolo cristallino che occupa più volume.",
        source="builtin",
        domain="physics",
    ),
    # Physics: Sky blue
    CausalRelation(
        cause="Luce solare che attraversa l'atmosfera",
        mechanism="scattering Rayleigh: le molecole d'aria diffondono la luce blu molto più efficacemente della luce rossa perché la lunghezza d'onda del blu è più corta",
        effect="Colore blu del cielo",
        confidence=0.96,
        evidence="La luce solare interagisce con le molecole dell'atmosfera. La diffusione di Rayleigh è inversamente proporzionale alla quarta potenza della lunghezza d'onda. La luce blu (λ≈450nm) viene diffusa circa 16 volte più della luce rossa (λ≈650nm).",
        source="builtin",
        domain="physics",
    ),
    CausalRelation(
        cause="Luce solare con componenti spettrali",
        mechanism="interazione con molecole d'aria (N₂, O₂) che agiscono come dipoli oscillanti",
        effect="Scattering della luce blu",
        confidence=0.94,
        evidence="Le molecole dell'atmosfera diffondono la radiazione solare in modo selettivo per lunghezza d'onda.",
        source="builtin",
        domain="physics",
    ),
    # Technology: WiFi slowdown
    CausalRelation(
        cause="Aumento del numero di utenti connessi",
        mechanism="contesa per l'accesso al canale radio condiviso: più dispositivi competono per lo stesso mezzo trasmissivo",
        effect="Maggiore contesa del canale",
        confidence=0.94,
        evidence="In una rete WiFi, tutti i dispositivi condividono lo stesso canale radio. Quando molti dispositivi trasmettono simultaneamente, aumenta la probabilità di collisioni.",
        source="builtin",
        domain="technology",
    ),
    CausalRelation(
        cause="Maggiore contesa del canale",
        mechanism="il protocollo CSMA/CA rileva collisioni e ritrasmette, aumentando il traffico di controllo e il tempo di attesa",
        effect="Aumento di collisioni e ritrasmissioni",
        confidence=0.92,
        evidence="Il meccanismo di carrier sensing e backoff esponenziale causa ritardi quando il canale è congestionato.",
        source="builtin",
        domain="technology",
    ),
    CausalRelation(
        cause="Aumento di collisioni e ritrasmissioni",
        mechanism="sovraccarico del mezzo condiviso: ogni ritrasmissione consuma banda aggiuntiva, riducendo la capacità effettiva per ciascun utente",
        effect="Riduzione della banda disponibile per utente",
        confidence=0.93,
        evidence="Le ritrasmissioni occupano slot temporali che altrimenti sarebbero disponibili per nuovi dati.",
        source="builtin",
        domain="technology",
    ),
    CausalRelation(
        cause="Riduzione della banda disponibile per utente",
        mechanism="il throughput effettivo per dispositivo diminuisce all'aumentare del numero di nodi contendenti",
        effect="Rallentamento della rete WiFi",
        confidence=0.95,
        evidence="Con N utenti attivi, la banda per ciascuno è approssimativamente BandaTotale/N, ridotta ulteriormente dalle collisioni.",
        source="builtin",
        domain="technology",
    ),
]


class CausalInferenceEngine:
    """Builds causal chains from knowledge items and built-in causal knowledge.

    Given an effect (from the user query), traces upstream through
    the causal graph to produce a full causal chain.
    """

    def __init__(self, ontology: Optional[Any] = None,
                 knowledge_graph: Optional[Any] = None):
        self._ontology = ontology
        self._knowledge_graph = knowledge_graph

    def infer_cause(self, effect: str,
                    causal_graph: Optional[CausalGraph] = None,
                    domain: str = "general",
                    query: str = "") -> CausalReasoningTrace:
        """Trace causal chain for a given effect."""
        combined = CausalGraph()
        if causal_graph:
            for e in causal_graph.edges:
                combined.add_relation(e)

        for rel in _BUILTIN_CAUSAL_KNOWLEDGE:
            if domain != "unknown" and domain != "general" and rel.domain == domain:
                combined.add_relation(rel)

        effect_node = self._find_effect_node(effect, combined)
        if not effect_node:
            return CausalReasoningTrace(
                query=query,
                domain=domain,
                status="insufficient_causal_evidence",
                reason="No causal knowledge found for the given query",
                verification=CausalVerification.INSUFFICIENT,
            )

        upstream = self._trace_upstream(effect_node, combined)
        if not upstream:
            return CausalReasoningTrace(
                query=query,
                domain=domain,
                status="insufficient_causal_evidence",
                reason=f"Found effect '{effect_node}' but no causal chain upstream",
                verification=CausalVerification.INSUFFICIENT,
            )

        chain = self._build_chain(upstream)
        premises = []
        steps = []
        for rel in upstream:
            premises.append(f"{rel.cause} → {rel.effect}")
            steps.append(CausalReasoningStep(
                premise=f"{rel.cause} → {rel.effect}",
                inference=rel.mechanism,
                confidence=rel.confidence,
            ))

        root_cause = upstream[0].cause
        conclusion = self._build_conclusion(upstream, effect_node, query)

        chain_repr = [f"{root_cause}"]
        for i, rel in enumerate(upstream):
            if i == len(upstream) - 1:
                chain_repr.append(f"\n↓\n{rel.effect}")
            else:
                chain_repr.append(f"\n↓\n{upstream[i+1].cause}")

        avg_conf = sum(r.confidence for r in upstream) / max(len(upstream), 1)
        depth = len(upstream)

        return CausalReasoningTrace(
            query=query,
            domain=domain,
            premises=premises,
            intermediate_steps=steps,
            conclusion=conclusion,
            confidence=round(avg_conf, 2),
            verification=CausalVerification.CONFIRMED,
            status="causal_chain_complete",
            reason=f"Valid causal chain with {depth} steps (avg confidence {avg_conf:.2f})",
            causal_chain="".join(chain_repr).split("\n"),
        )

    def _find_effect_node(self, effect: str, graph: CausalGraph) -> Optional[str]:
        """Find a node in the graph that matches the effect description."""
        effect_lower = effect.lower().strip()
        candidates = []

        def normalize_word(w: str) -> str:
            w = w.rstrip("s")
            if w.endswith("i"):
                w = w[:-1] + "o"
            return w

        effect_words = {normalize_word(w) for w in effect_lower.split()
                        if len(w) > 2}
        effect_words.discard("il")
        effect_words.discard("lo")
        effect_words.discard("la")
        effect_words.discard("un")

        for node in graph.nodes:
            node_lower = node.lower()
            if effect_lower == node_lower:
                candidates.append((node, 1.0))
            elif len(effect_lower) > 3 and effect_lower in node_lower:
                candidates.append((node, 0.9))
            elif len(node_lower) > 3 and node_lower in effect_lower:
                candidates.append((node, 0.9))
            else:
                node_words = {normalize_word(w) for w in node_lower.split()
                              if len(w) > 2}
                common = effect_words & node_words
                if common:
                    score = len(common) / max(len(effect_words | node_words), 1)
                    if score >= 0.25:
                        candidates.append((node, score))

        candidates.sort(key=lambda x: -x[1])
        if candidates and candidates[0][1] >= 0.4:
            return candidates[0][0]
        return None

    def _trace_upstream(self, effect_node: str,
                        graph: CausalGraph) -> List[CausalRelation]:
        """Trace all causal relations upstream from an effect to root cause."""
        result: List[CausalRelation] = []
        current = effect_node
        visited: set = set()
        max_depth = 10

        for _ in range(max_depth):
            if current in visited:
                break
            visited.add(current)
            upstream = graph.find_upstream(current)
            if not upstream:
                break
            upstream.sort(key=lambda r: -r.confidence)
            best = upstream[0]
            result.insert(0, best)
            current = best.cause

        return result

    def _build_chain(self, relations: List[CausalRelation]) -> str:
        parts = []
        for i, rel in enumerate(relations):
            if i == 0:
                parts.append(rel.cause)
            prefix = "  ↓  " if parts else ""
            parts.append(f"{prefix}{rel.mechanism}")
            parts.append(f"  ↓  ")
            parts.append(rel.effect)
        return "\n".join(parts)

    def _build_conclusion(self, relations: List[CausalRelation],
                           effect: str, query: str) -> str:
        if not relations:
            return ""

        root = relations[0].cause
        mechanisms = " → ".join(r.mechanism for r in relations)

        return (f"{effect} è causato principalmente da {root.lower()}, "
                f"attraverso il meccanismo di {mechanisms}.")
