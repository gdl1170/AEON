"""Narrative Builder: deterministic template-based text generation.

Produces structured cognitive Italian responses from SynthesizedEvidence.
New format:
  Conclusione principale: ...
  Motivazione: ... (evidence items)
  Certezza: ...
  Limiti: ...
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from core.relation_verbalizer import verbalize_conclusion

from .evidence_graph import CertaintyLevel
from .evidence_ranking import NO_RELEVANT_MSG
from .evidence_synthesizer import SynthesizedEvidence


@dataclass
class NarrativeResult:
    narrative: str
    sections: int
    certainty_distribution: Dict[str, int] = field(default_factory=dict)
    has_conflicts: bool = False
    evidence_count: int = 0
    structured: Dict[str, Any] = field(default_factory=dict)


class NarrativeBuilder:

    OPENING_TEMPLATES = {
        CertaintyLevel.CONFIRMED: [
            "Le informazioni disponibili confermano che {claim}.",
            "Esistono {n} fonti concordanti che confermano: {claim}.",
            "Dalle evidenze raccolte risulta che {claim}.",
        ],
        CertaintyLevel.PROBABLE: [
            "Le evidenze suggeriscono che {claim}.",
            "Sulla base delle informazioni disponibili, {claim}.",
            "Le fonti indicano che {claim}.",
        ],
        CertaintyLevel.POSSIBLE: [
            "E possibile che {claim}.",
            "Alcune indicazioni suggeriscono che {claim}.",
            "Vi sono elementi a supporto di: {claim}.",
        ],
        CertaintyLevel.UNCERTAIN: [
            "Vi sono segnali deboli che indicano {claim}, ma con incertezza significativa.",
            "Non e possibile affermare con certezza, ma esistono indizi su: {claim}.",
        ],
        CertaintyLevel.UNKNOWN: [
            "Non sono disponibili informazioni sufficienti su questo argomento.",
            "Le conoscenze attuali non coprono adeguatamente questo dominio.",
        ],
    }

    CONFLICT_TEMPLATES = {
        "strong_precedence": (
            "Esiste una discrepanza tra le fonti. "
            "La fonte '{source_a}' indica che {claim_a} (confidenza: {conf_a:.0%}), "
            "mentre la fonte '{source_b}' suggerisce che {claim_b} (confidenza: {conf_b:.0%}). "
            "La prima risulta piu affidabile."
        ),
        "weak_precedence": (
            "Le fonti presentano valutazioni leggermente differenti: "
            "'{source_a}' ({conf_a:.0%}) vs '{source_b}' ({conf_b:.0%}). "
            "La fonte con maggiore confidenza e stata privilegiata."
        ),
        "authority_precedence": (
            "Dopo analisi delle fonti, la discrepanza e stata risolta "
            "privilegiando la fonte con maggiore autorita."
        ),
        "unresolved": (
            "Le fonti presentano informazioni contraddittorie che non e possibile "
            "risolvere con le attuali evidenze: {source_a} ({conf_a:.0%}) vs {source_b} ({conf_b:.0%})."
        ),
    }

    CERTAINTY_LABELS = {
        CertaintyLevel.CONFIRMED: "CONFERMATA",
        CertaintyLevel.PROBABLE: "PROBABILE",
        CertaintyLevel.POSSIBLE: "POSSIBILE",
        CertaintyLevel.UNCERTAIN: "INCERTA",
        CertaintyLevel.UNKNOWN: "SCONOSCIUTA",
    }

    CERTAINTY_DESCRIPTIONS = {
        CertaintyLevel.CONFIRMED: "Risulta confermata da多方 fonti indipendenti e coerenti.",
        CertaintyLevel.PROBABLE: "Supportata dalla maggior parte delle evidenze disponibili.",
        CertaintyLevel.POSSIBLE: "Supportata da alcune evidenze, ma non definitivamente.",
        CertaintyLevel.UNCERTAIN: "Le evidenze sono deboli o insufficienti.",
        CertaintyLevel.UNKNOWN: "Non ci sono informazioni sufficienti per valutare.",
    }

    def build(
        self,
        synthesis: SynthesizedEvidence,
        response_mode: Any = None,
        confidence: float = 0.5,
        doubt: float = 0.5,
        query: str = "",
        quality_breakdown: Any = None,
        metacognitive: Any = None,
        hypotheses: Optional[List[Any]] = None,
        evolution_summary: Optional[Dict[str, Any]] = None,
        retrieved_irrelevant: bool = False,
    ) -> NarrativeResult:
        parts = []
        has_conflicts = False
        structured: Dict[str, Any] = {}

        topic = self._extract_topic(query)

        # === CONCLUSIONE PRINCIPALE ===
        conclusion_text = ""
        if synthesis.primary_claims:
            primary = synthesis.primary_claims[0]
            conclusion_text = self._compose_claim_text(primary)
            certainty_label = self.CERTAINTY_LABELS.get(primary.certainty, "SCONOSCIUTA")
        elif retrieved_irrelevant:
            # Evidenze recuperate ma nessuna sufficientemente pertinente:
            # non si seleziona una conclusione irrilevante.
            conclusion_text = NO_RELEVANT_MSG
            certainty_label = "SCONOSCIUTA"
        else:
            conclusion_text = f"Non ho informazioni sufficienti su {topic}."
            certainty_label = "SCONOSCIUTA"

        parts.append(f"**Conclusione principale:**\n{conclusion_text}")
        structured["conclusion"] = conclusion_text

        # === MOTIVAZIONE ===
        motivations = []
        if synthesis.primary_claims:
            for i, claim in enumerate(synthesis.primary_claims[:4]):
                motivations.append(f"- Evidenza {i+1}: {self._compose_claim_text(claim)[:120]} (fiducia: {claim.confidence:.0%})")

        for inf in synthesis.derived_claims[:2]:
            motivations.append(
                f"- Inferenza logica ({inf.inference_type}): {inf.conclusion[:120]} "
                f"(basata su {inf.basis_count} evidenze)"
            )

        if not motivations:
            motivations.append("- Nessuna evidenza disponibile per supportare una conclusione")

        parts.append("**Motivazione:**\n" + "\n".join(motivations))
        structured["motivations"] = motivations

        # === LIVELLO CERTAZZA ===
        cert_value = confidence
        cert_pct = f"{cert_value:.0%}"
        certainty_desc = self.CERTAINTY_DESCRIPTIONS.get(
            synthesis.primary_claims[0].certainty if synthesis.primary_claims else CertaintyLevel.UNKNOWN,
            "Valutazione non disponibile"
        )
        parts.append(f"**Certezza:** {certainty_label} ({cert_pct})")
        parts.append(f"  {certainty_desc}")
        structured["certainty"] = {"label": certainty_label, "value": cert_pct, "description": certainty_desc}

        # === EVIDENZE ===
        evidence_lines = []
        all_sources = set()
        for claim in synthesis.primary_claims:
            all_sources.update(claim.sources)

        evidence_lines.append(f"Totale evidenze: {synthesis.total_evidence}")
        if all_sources:
            evidence_lines.append(f"Fonti: {', '.join(sorted(all_sources)[:5])}")

        neuron_agreement = 0.0
        if hasattr(synthesis, "metadata") and "neuron_agreement" in synthesis.metadata:
            neuron_agreement = synthesis.metadata["neuron_agreement"]
        if neuron_agreement > 0:
            evidence_lines.append(f"Accordo neurale: {neuron_agreement:.0%}")

        if evidence_lines:
            parts.append("**Evidenze:**\n" + "\n".join(f"- {e}" for e in evidence_lines))

        # === INFERENZE ===
        if synthesis.derived_claims:
            inf_lines = []
            for inf in synthesis.derived_claims[:3]:
                inf_lines.append(f"- {inf.conclusion[:150]} (tipo: {inf.inference_type}, basata su {inf.basis_count} evidenze)")
            parts.append("**Inferenze:**\n" + "\n".join(inf_lines))
            structured["inferences"] = [inf.conclusion for inf in synthesis.derived_claims]

        # === IPOTESI ===
        if hypotheses:
            hyp_lines = []
            for hyp in hypotheses[:3]:
                hyp_lines.append(f"- {hyp.statement[:150]} (confidenza: {hyp.confidence:.0%})")
            parts.append("**Ipotesi generate:**\n" + "\n".join(hyp_lines))
            structured["hypotheses"] = [{"statement": h.statement, "confidence": h.confidence} for h in hypotheses]

        # === CONFLITTI ===
        for conflict in synthesis.conflicts[:2]:
            has_conflicts = True
            template = self.CONFLICT_TEMPLATES.get(conflict.resolution, "")
            if template:
                parts.append(template.format(
                    source_a=conflict.source_a,
                    source_b=conflict.source_b,
                    claim_a=conflict.claim_a[:100],
                    claim_b=conflict.claim_b[:100],
                    conf_a=conflict.confidence_a,
                    conf_b=conflict.confidence_b,
                ))

        # === VALUTAZIONE QUALITA ===
        if quality_breakdown:
            qb = quality_breakdown
            quality_level = "alta" if qb.overall >= 0.7 else "media" if qb.overall >= 0.4 else "bassa"
            parts.append(
                f"**Qualita dell'inferenza:** {quality_level} ({qb.overall:.0%})\n"
                f"  - Evidenze: {qb.evidence_count_score:.0%} | "
                f"Indipendenza fonti: {qb.source_independence_score:.0%} | "
                f"Accordo neurale: {qb.neuron_agreement_score:.0%}\n"
                f"  - Profondita: {qb.inference_depth_score:.0%} | "
                f"Copertura concetti: {qb.concept_coverage_score:.0%}"
            )
            structured["quality"] = qb.to_dict()

        # === VALUTAZIONE METACOGNITIVA ===
        if metacognitive:
            mc = metacognitive
            if mc.recommended_actions:
                parts.append("**Raccomandazioni:**\n" + "\n".join(f"- {a}" for a in mc.recommended_actions[:3]))
            if mc.confidence_delta > 0.05:
                parts.append(f"**Potenziale di miglioramento:** +{mc.confidence_delta:.0%}")
            structured["metacognitive"] = mc.to_dict()

        # === LIMITI ===
        limits = []
        if synthesis.knowledge_gaps:
            meaningful_gaps = [g for g in synthesis.knowledge_gaps if len(g) > 4]
            if meaningful_gaps:
                limits.append(f"Mancano informazioni su: {', '.join(meaningful_gaps[:3])}")
        if confidence < 0.4:
            limits.append("La confidenza complessiva e bassa - le conclusioni sono preliminari")
        if has_conflicts:
            limits.append("Sono presenti conflitti tra le fonti")
        if not limits:
            limits.append("Nessun limite significativo rilevato")

        parts.append("**Limiti:**\n" + "\n".join(f"- {l}" for l in limits))
        structured["limits"] = limits

        # === EVOLUZIONE DELLA CONOSCENZA ===
        if evolution_summary and evolution_summary.get("total_events", 0) > 0:
            ev = evolution_summary
            parts.append(
                f"**Stato della conoscenza:** {ev['total_events']} eventi di evoluzione "
                f"({ev.get('by_type', {})})"
            )

        narrative = "\n\n".join(p for p in parts if p)
        narrative = self._post_process(narrative, confidence)

        return NarrativeResult(
            narrative=narrative,
            sections=len([p for p in parts if p]),
            certainty_distribution=self._certainty_distribution(synthesis),
            has_conflicts=has_conflicts,
            evidence_count=synthesis.total_evidence,
            structured=structured,
        )

    def _compose_claim_text(self, claim) -> str:
        content = claim.content
        if content.startswith("Q:") and "A:" in content:
            parts = content.split("A:", 1)
            if len(parts) > 1:
                content = parts[1].strip()
        if "---" in content:
            content = content.split("---")[0].strip()
        if "*Rete neurale:" in content or "*Neural network:" in content:
            content = content.split("*")[0].strip()
        if len(content) > 250:
            content = content[:247] + "..."
        content = content.strip()
        # A stored triple ("Ragni has otto zampe") has no final punctuation;
        # a quoted English sentence does and is left as written.
        return content if content.endswith((".", "!", "?", "…")) else verbalize_conclusion(content)

    def _extract_topic(self, query: str) -> str:
        words = query.split()
        stopwords = {
            "cosa", "come", "quando", "dove", "perche", "chi", "quali", "qual",
            "sai", "puoi", "dimmi", "spiega", "racconta", "conosci", "informazioni",
            "parlami", "raccontami", "spiegami", "descrivi", "dimmi", "parla",
            "the", "what", "how", "when", "where", "why", "who", "which", "tell",
            "do", "you", "know", "about", "can", "about", "di", "del", "della",
            "un", "una", "il", "lo", "la", "le", "i", "gli", "quanti", "quante",
            "e", "ee", "ha", "hai", "sono", "che", "non", "su", "per", "con",
        }
        meaningful = [w.strip("?!.") for w in words if w.lower().rstrip("?!.") not in stopwords]
        if meaningful:
            return " ".join(meaningful[:4]).rstrip("?!.") or "questo argomento"
        return "questo argomento"

    def _post_process(self, text: str, confidence: float) -> str:
        if not text:
            return "Non ho informazioni sufficienti per rispondere a questa domanda."
        max_len = 1200 if confidence >= 0.6 else 800 if confidence >= 0.3 else 500
        if len(text) > max_len:
            text = text[:max_len].rsplit(".", 1)[0] + "."
        return text.strip()

    @staticmethod
    def _certainty_distribution(synthesis: SynthesizedEvidence) -> Dict[str, int]:
        dist: Dict[str, int] = {}
        for claim in synthesis.primary_claims:
            label = claim.certainty.value
            dist[label] = dist.get(label, 0) + 1
        for claim in synthesis.derived_claims:
            if claim.confidence >= 0.6:
                dist["probable"] = dist.get("probable", 0) + 1
            elif claim.confidence >= 0.35:
                dist["possible"] = dist.get("possible", 0) + 1
            else:
                dist["uncertain"] = dist.get("uncertain", 0) + 1
        return dist
