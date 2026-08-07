from __future__ import annotations
from typing import Optional
from ..models.cognitive_object import CognitiveObject
from ..models.cognitive_state import CognitiveState
from .knowledge_awareness import KnowledgeAwareness, AwarenessReport
from .knowledge_gap import KnowledgeGap


class KnowledgeQueryEngine:

    def __init__(self, awareness: KnowledgeAwareness):
        self.awareness = awareness

    def query(self, question: str) -> dict:
        q_lower = question.lower()

        if any(w in q_lower for w in ["che cosa conosci", "cosa sai", "what do you know", "what know"]):
            return self._handle_what_known()

        if any(w in q_lower for w in ["cosa non conosci", "cosa non sai", "what don't you know", "limiti"]):
            return self._handle_what_not_known()

        if any(w in q_lower for w in ["quanto conosci", "confidenza", "how confident", "confidence"]):
            return self._handle_confidence()

        if any(w in q_lower for w in ["lacune", "gaps", "cosa imparare", "what learn"]):
            return self._handle_gaps()

        if any(w in q_lower for w in ["dominio", "domain", "che argomenti"]):
            return self._handle_domains()

        if any(w in q_lower for w in ["chi sei", "who are you", "what are you", "self"]):
            return self._handle_self()

        if any(w in q_lower for w in ["comprensione", "understand", "capisci"]):
            return self._handle_understanding()

        if any(w in q_lower for w in ["solo conosco", "only know", "know but not"]):
            return self._handle_only_know()

        if any(w in q_lower for w in ["credenze", "belief", "hypothesis", "ipotesi"]):
            return self._handle_beliefs()

        report = self.awareness.what_do_i_know()
        return {
            "type": "general",
            "response": report.summary,
            "report": report,
        }

    def _handle_understanding(self) -> dict:
        text = self.awareness.what_do_i_understand()
        return {
            "type": "understanding",
            "response": text,
        }

    def _handle_only_know(self) -> dict:
        items = self.awareness.what_do_i_only_know()
        lines = ["Conoscenze senza comprensione profonda:\n"]
        for item in items[:8]:
            lines.append(f"- {item['label']} (liv.{item['understanding_level']})")
        if not items:
            lines.append("Nessuna — tutta la conoscenza è compresa.")
        return {
            "type": "only_know",
            "response": "\n".join(lines),
            "items": items,
        }

    def _handle_beliefs(self) -> dict:
        bs = self.awareness.belief_state
        stats_text = (
            f"Credenze totali: {bs.stats()['total']}\n"
            f"Ipotesi: {bs.stats()['hypotheses']}\n"
            f"Supportate: {bs.stats()['by_status'].get('supported', 0)}\n"
            f"Rifiutate: {bs.stats()['by_status'].get('rejected', 0)}\n"
            f"Confidenza media: {bs.stats()['avg_confidence']:.2f}"
        )
        return {
            "type": "beliefs",
            "response": stats_text,
            "stats": bs.stats(),
        }

    def _handle_what_known(self) -> dict:
        report = self.awareness.what_do_i_know()
        return {
            "type": "what_known",
            "response": report.format(),
            "report": report,
            "consolidated_count": len(report.consolidated),
            "partial_count": len(report.partial),
            "uncertain_count": len(report.uncertain),
            "domains": report.domains,
        }

    def _handle_what_not_known(self) -> dict:
        gaps = self.awareness.what_do_i_not_know()
        response_lines = ["Lacune di conoscenza identificate:\n"]
        for gap in gaps[:10]:
            response_lines.append(f"- [{gap.importance:.1f}] {gap.description}")
        if not gaps:
            response_lines.append("Nessuna lacuna significativa identificata.")
        return {
            "type": "what_not_known",
            "response": "\n".join(response_lines),
            "gaps": [g.to_dict() for g in gaps],
            "gap_count": len(gaps),
        }

    def _handle_confidence(self) -> dict:
        conf = self.awareness.knowledge_confidence()
        return {
            "type": "confidence",
            "response": (
                f"Confidenza media: {conf['mean']:.2f}\n"
                f"Minima: {conf['min']:.2f}, Massima: {conf['max']:.2f}\n"
                f"Distribuzione: {conf['distribution']}"
            ),
            "confidence": conf,
        }

    def _handle_gaps(self) -> dict:
        gaps = self.awareness.what_do_i_not_know()
        urgent = sorted(gaps, key=lambda g: g.urgency + g.importance, reverse=True)
        response_lines = ["Lacune prioritarie:\n"]
        for gap in urgent[:5]:
            response_lines.append(
                f"- {gap.description} (importanza={gap.importance:.1f}, urgenza={gap.urgency:.1f})"
            )
            response_lines.append(f"  → {gap.suggested_action}")
        return {
            "type": "gaps",
            "response": "\n".join(response_lines),
            "urgent_gaps": [g.to_dict() for g in urgent[:5]],
        }

    def _handle_domains(self) -> dict:
        report = self.awareness.what_do_i_know()
        lines = ["Domini conosciuti:\n"]
        if report.profile:
            for dom, count in sorted(report.profile.by_domain.items(),
                                     key=lambda x: x[1], reverse=True):
                lines.append(f"- {dom}: {count} oggetti")
        return {
            "type": "domains",
            "response": "\n".join(lines),
            "domains": report.profile.by_domain if report.profile else {},
        }

    def _handle_self(self) -> dict:
        report = self.awareness.what_do_i_know()
        sk = report.self_knowledge
        lines = [
            f"Sono {sk.identity_label}",
            f"Stabilità identità: {sk.identity_stability:.2f}",
            f"Capacità: {', '.join(sk.capabilities)}",
            f"Limitazioni: {', '.join(sk.limitations)}",
            f"Esperienze totali: {sk.learning_history_count}",
        ]
        return {
            "type": "self",
            "response": "\n".join(lines),
            "self_knowledge": sk.to_dict() if sk else {},
        }
