from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

log = logging.getLogger("aeon")


@dataclass
class KnowledgeModule:
    """A single module of a composed knowledge artifact."""

    title: str
    content: List[str] = field(default_factory=list)
    concepts: List[str] = field(default_factory=list)
    level: str = "base"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "content": list(self.content),
            "concepts": list(self.concepts),
            "level": self.level,
        }


@dataclass
class KnowledgeArtifact:
    """Structured knowledge artifact composed from real stored knowledge."""

    kind: str  # "course" | "explanation" | "synthesis"
    domain: str
    title: str = ""
    summary: str = ""
    modules: List[KnowledgeModule] = field(default_factory=list)
    sources: List[Dict[str, Any]] = field(default_factory=list)
    confidence: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "domain": self.domain,
            "title": self.title,
            "summary": self.summary,
            "modules": [m.to_dict() for m in self.modules],
            "sources": list(self.sources),
            "confidence": round(float(self.confidence), 4),
        }

    def to_text(self) -> str:
        lines = [self.title, ""]
        if self.summary:
            lines.append(self.summary)
            lines.append("")
        for module in self.modules:
            lines.append(f"## {module.title}")
            for line in module.content:
                lines.append(f"- {line}")
            lines.append("")
        if self.sources:
            lines.append("### Fonti (solo conoscenza realmente memorizzata)")
            for s in self.sources[:8]:
                lines.append(f"- {s.get('content', '')} ({s.get('type', 'memoria')}, "
                             f"confidenza {s.get('confidence', 0):.2f})")
            lines.append("")
        return "\n".join(lines).rstrip()


class KnowledgeComposer:
    """Composes structured knowledge artifacts from the knowledge graph.

    Everything produced is derived from real stored knowledge
    (concepts, relations, memories, procedures). No generative LLM,
    no invented facts: if a concept is unknown it is simply omitted.

    Supported artifacts:
        - course:      structured learning path, ordered base → advanced
        - explanation: coherent explanation of a domain
        - synthesis:   compact summary of what is known
    """

    def __init__(self, domain_service=None, competence_engine=None,
                 candidate_store=None, knowledge_graph=None):
        from core.competence_engine import (
            COMPETENCE_EXPLAIN,
            COMPETENCE_TEACH,
            CompetenceEngine,
        )
        from core.domain_knowledge import DomainKnowledgeService
        self._domain = domain_service or DomainKnowledgeService()
        self._competence = competence_engine or CompetenceEngine()
        self._COMPETENCE_TEACH = COMPETENCE_TEACH
        self._COMPETENCE_EXPLAIN = COMPETENCE_EXPLAIN
        # Fonti read-only per il KnowledgeState gate (FASE 4C).
        self._candidate_store = candidate_store
        self._knowledge_graph = knowledge_graph
        self._knowledge_graph = knowledge_graph if knowledge_graph is not None \
            else getattr(self._domain, "_kg", None)

    # ── Public API ──

    def _knowledge_state(self, domain: str, profile=None):
        """KnowledgeState read-only per il gate (FASE 4C). Non scrive."""
        try:
            from core.knowledge_state import KnowledgeStateBuilder

            return KnowledgeStateBuilder.build(
                domain,
                profile=profile,
                candidate_store=self._candidate_store,
                knowledge_graph=self._knowledge_graph,
            )
        except Exception:
            return None

    @staticmethod
    def _state_ok(state) -> bool:
        """Regola di gating: conoscenza realmente acquisita + validata.

        NON usa mai KnowledgeProfile.consolidation.
        """
        if state is None:
            return False
        if not (state.acquisition > 0.0):
            return False
        if not (state.validation > 0.0):
            return False
        competence = state.competence
        if isinstance(competence, dict):
            if not any(competence.values()):
                return False
        elif not competence:
            return False
        # consolidamento verificato come prerequisito aggiuntivo
        return state.consolidation > 0.0

    def capability_check(self, domain: str, profile=None) -> Dict[str, Any]:
        """Spec v6.0 s.10 / FASE 4C: la capability deriva da KnowledgeState
        realmente acquisito e validato (KG verified + candidate validato).

        Il formato del risultato resta identico: cambia SOLO il criterio
        decisionale (`available`), che NON usa piu KnowledgeProfile.consolidation.
        """
        profile = profile or self._domain.search_domain(domain)
        teach = self._competence.can_do(domain, profile, self._COMPETENCE_TEACH)
        if not teach.get("available"):
            result = self._competence.can_do(domain, profile, self._COMPETENCE_EXPLAIN)
        else:
            result = dict(teach)
        state = self._knowledge_state(domain, profile)
        result["available"] = bool(self._state_ok(state))
        result["knowledge_state"] = state.to_dict() if state is not None else None
        result["consolidated_concepts"] = (profile.related_concepts or [])[:8]
        result["teaching_competence"] = teach
        return result

    def capability_answer(self, domain: str, profile=None) -> Optional[str]:
        """Human answer for 'puoi realizzare un corso X?': yes with the
        consolidated concepts and estimated level, or a refusal."""
        capability = self.capability_check(domain, profile)
        if capability.get("available"):
            concepts = capability.get("consolidated_concepts", [])
            concept_list = ", ".join(concepts[:6]) if concepts else "alcuni concetti"
            return (
                f"Sì. Posso realizzare un corso perché possiedo conoscenze "
                f"consolidate su: {concept_list}.\n"
                f"Livello stimato: {capability.get('level', 0.0):.0f}%"
            )
        level = capability.get("level", 0.0)
        threshold = capability.get("threshold", 60.0)
        return (
            f"No: la mia conoscenza su {domain} non è ancora abbastanza "
            f"consolidata per insegnarla ({level:.0f}% su una soglia di "
            f"{threshold:.0f}%). Continuo ad apprenderla prima di proporre un corso."
        )

    def compose(self, domain: str, kind: str = "course") -> KnowledgeArtifact:
        profile = self._domain.search_domain(domain)
        if not profile.sources:
            return KnowledgeArtifact(
                kind=kind,
                domain=domain,
                title=f"{kind} su {domain}",
                summary=(
                    f"Non ho conoscenza memorizzata su {domain}: "
                    "nessun corso può essere composto senza allucinare."
                ),
                confidence=0.0,
            )
        # FASE 4C: la composizione richiede conoscenza realmente acquisita
        # (KnowledgeState acquisition/validation), non solo memoria/familiarità.
        state = self._knowledge_state(domain, profile)
        if not self._state_ok(state):
            return KnowledgeArtifact(
                kind=kind,
                domain=domain,
                title=f"{kind} su {domain}",
                summary=(
                    f"Non possiedo ancora conoscenza verificata su {domain}: "
                    "Modulo non disponibile: la composizione richiede "
                    "conoscenza acquisita e validata."
                ),
                confidence=0.0,
            )
        if kind == "explanation":
            return self._compose_explanation(profile)
        if kind == "synthesis":
            return self._compose_synthesis(profile)
        return self._compose_course(profile)

    def compose_course(self, domain: str) -> KnowledgeArtifact:
        return self.compose(domain, kind="course")

    def compose_explanation(self, domain: str) -> KnowledgeArtifact:
        return self.compose(domain, kind="explanation")

    def compose_synthesis(self, domain: str) -> KnowledgeArtifact:
        return self.compose(domain, kind="synthesis")

    # ── Course composition (base → intermediate → advanced) ──

    def _compose_course(self, profile) -> KnowledgeArtifact:
        domain = profile.name
        known = self._known_items(profile)
        related = [c for c in profile.related_concepts if c.lower() != domain.lower()]

        # Order: direct domain knowledge first, then linked concepts
        base = self._pick(known, 5)
        intermediate = self._pick(related, 6)
        advanced = self._pick(profile.examples, 4)

        modules = []
        if base:
            modules.append(KnowledgeModule(
                title=f"Modulo 1 — Introduzione a {domain}",
                level="base",
                concepts=[domain] + [s.get("content", "")[:60] for s in base][:3],
                content=[
                    f"Cosa so di {domain}:",
                ] + [f"- {s.get('content', '')}" for s in base],
            ))
        if intermediate:
            modules.append(KnowledgeModule(
                title=f"Modulo 2 — Concetti collegati a {domain}",
                level="intermedio",
                concepts=related[:6],
                content=[
                    f"Conoscenza collegata disponibile su {domain}:",
                ] + [f"- {c}" for c in intermediate],
            ))
        if advanced:
            modules.append(KnowledgeModule(
                title=f"Modulo 3 — Esempi ed esperienze su {domain}",
                level="avanzato",
                concepts=[domain],
                content=[
                    f"Esempi concreti tratti dalla memoria su {domain}:",
                ] + [f"- {e}" for e in advanced],
            ))
        if not modules:
            modules.append(KnowledgeModule(
                title=f"Modulo 1 — Introduzione a {domain}",
                level="base",
                content=[f"Nessun elemento memorizzato su {domain}."],
            ))

        if len(modules) == 1 and profile.limits:
            modules.append(KnowledgeModule(
                title=f"Modulo 2 — Limiti attuali della conoscenza su {domain}",
                level="avanzato",
                content=[
                    "Conoscenza limitata a quanto realmente memorizzato.",
                ] + [f"- {lim}" for lim in profile.limits[:4]],
            ))

        # Renumber modules sequentially
        for i, module in enumerate(modules, start=1):
            module.title = re.sub(r"^Modulo \d+", f"Modulo {i}", module.title)

        confidence = profile.confidence
        return KnowledgeArtifact(
            kind="course",
            domain=domain,
            title=f"Corso su {domain} (composto dalla mia conoscenza)",
            summary=(
                f"Percorso composto esclusivamente dalla conoscenza che ho "
                f"realmente memorizzato su {domain}: {len(modules)} moduli, "
                f"confidenza {confidence * 100:.0f}%."
            ),
            modules=modules,
            sources=profile.sources,
            confidence=confidence,
        )

    # ── Explanation composition ──

    def _compose_explanation(self, profile) -> KnowledgeArtifact:
        domain = profile.name
        lines = []
        if profile.definition:
            lines.append(profile.definition)
        for s in self._known_items(profile):
            lines.append(s.get("content", ""))
        if not lines:
            lines = [f"Nessuna spiegazione possibile: non ho conoscenza memorizzata su {domain}."]

        modules = [KnowledgeModule(
            title=f"Spiegazione di {domain}",
            level="base",
            concepts=[domain] + profile.related_concepts[:3],
            content=lines[:8],
        )]
        if profile.limits:
            modules.append(KnowledgeModule(
                title=f"Limiti della spiegazione di {domain}",
                level="intermedio",
                content=[f"- {lim}" for lim in profile.limits[:4]],
            ))
        return KnowledgeArtifact(
            kind="explanation",
            domain=domain,
            title=f"Spiegazione di {domain} (dalla mia conoscenza)",
            summary=(
                f"Spiegazione composta da {len(profile.sources)} elementi "
                f"memorizzati su {domain}."
            ),
            modules=modules,
            sources=profile.sources,
            confidence=profile.confidence,
        )

    # ── Synthesis composition ──

    def _compose_synthesis(self, profile) -> KnowledgeArtifact:
        domain = profile.name
        modules = [KnowledgeModule(
            title=f"Sintesi della conoscenza su {domain}",
            level="base",
            concepts=profile.related_concepts[:5],
            content=[
                f"- Conoscenza totale memorizzata: {len(profile.sources)} elementi",
                f"- Livello raggiunto: {profile.level}",
                f"- Confidenza complessiva: {profile.confidence * 100:.1f}%",
                f"- Concetti collegati: {', '.join(profile.related_concepts[:5]) or 'nessuno'}",
            ],
        )]
        return KnowledgeArtifact(
            kind="synthesis",
            domain=domain,
            title=f"Sintesi di {domain}",
            summary=(
                f"Sintesi non generativa della conoscenza su {domain}, "
                f"derivata dai {len(profile.sources)} elementi memorizzati."
            ),
            modules=modules,
            sources=profile.sources,
            confidence=profile.confidence,
        )

    # ── Helpers ──

    @staticmethod
    def _known_items(profile) -> List[Dict[str, Any]]:
        return [s for s in profile.sources if s.get("confidence", 0) >= 0.4]

    @staticmethod
    def _pick(items: List[Any], n: int) -> List[Any]:
        return list(items[:n])
