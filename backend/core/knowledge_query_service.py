"""KnowledgeQueryService — single read-only source of truth for knowledge.

This is the ONLY point from which consumers read the state of acquired
knowledge. It is a pure adapter over the sanctioned stores:

    KnowledgeGraph   (verified/consolidated facts)
    CandidateStore   (in-flight candidates)
    KnowledgeStateBuilder (derives familiarity/validation/acquisition/
                           consolidation read-only from the stores above)

It NEVER writes, NEVER bypasses the pipeline, and NEVER uses
KnowledgeProfile.consolidation, KnowledgeObject.consolidation or
SemanticMemory as a decision criterion. SemanticMemory may only ever be used
by callers as diagnostic support, never to decide a status.

Every domain resolves to exactly one KnowledgeStatus.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class KnowledgeStatus(Enum):
    UNKNOWN = "UNKNOWN"
    SEMANTIC_SIGNAL = "SEMANTIC_SIGNAL"
    CANDIDATE_AVAILABLE = "CANDIDATE_AVAILABLE"
    VALIDATED = "VALIDATED"
    ACQUIRED = "ACQUIRED"
    CONSOLIDATED = "CONSOLIDATED"


@dataclass
class KnowledgeView:
    """Uniform read model returned to every consumer."""

    domain: str
    signal_count: int = 0
    candidate_count: int = 0
    validated_count: int = 0
    acquired_count: int = 0
    consolidated_count: int = 0
    node_count: int = 0
    relation_count: int = 0
    familiarity: float = 0.0
    acquisition: float = 0.0
    validation: float = 0.0
    consolidation: float = 0.0
    competence: Dict[str, Any] = field(default_factory=dict)
    reason: str = ""
    status: KnowledgeStatus = KnowledgeStatus.UNKNOWN

    @property
    def status_value(self) -> str:
        return self.status.value

    def to_dict(self) -> Dict[str, Any]:
        return {
            "domain": self.domain,
            "signal_count": int(self.signal_count),
            "candidate_count": int(self.candidate_count),
            "validated_count": int(self.validated_count),
            "acquired_count": int(self.acquired_count),
            "consolidated_count": int(self.consolidated_count),
            "node_count": int(self.node_count),
            "relation_count": int(self.relation_count),
            "familiarity": round(float(self.familiarity), 4),
            "acquisition": round(float(self.acquisition), 4),
            "validation": round(float(self.validation), 4),
            "consolidation": round(float(self.consolidation), 4),
            "competence": dict(self.competence),
            "reason": self.reason,
            "status": self.status.value,
        }


_STATUS_BY_PRIORITY = (
    (KnowledgeStatus.CONSOLIDATED, "consolidation > 0"),
    (KnowledgeStatus.ACQUIRED, "acquisition > 0"),
    (KnowledgeStatus.VALIDATED, "validated_count > 0"),
    (KnowledgeStatus.CANDIDATE_AVAILABLE, "candidate_count > 0"),
    (KnowledgeStatus.SEMANTIC_SIGNAL, "signal_count > 0"),
    (KnowledgeStatus.UNKNOWN, "no signal"),
)


def _norm(text: str) -> str:
    return " ".join((text or "").lower().split()).strip()


class KnowledgeQueryService:
    """Read-only adapter exposing a single KnowledgeView per domain."""

    def __init__(
        self,
        knowledge_graph: Optional[Any] = None,
        candidate_store: Optional[Any] = None,
        profile_factory: Optional[Any] = None,
    ):
        self._kg = knowledge_graph
        self._candidates = candidate_store
        # optional callable(domain) -> profile only used for semantic-signal
        # concept discovery; its consolidation value is NEVER read.
        self._profile_factory = profile_factory

    # ── public API ────────────────────────────────────────────────

    def query(self, domain: str, profile: Optional[Any] = None) -> KnowledgeView:
        """Return the single authoritative view for a domain."""
        domain = _norm(domain)
        state = self._build_state(domain, profile)

        graphs = self._graph_counts(domain)
        candidate_counts = self._candidate_counts(domain)

        signal = self._signal_count(domain, profile, graphs, candidate_counts)
        consolidated = graphs["consolidated"] or (
            1 if state.consolidation > 0 else 0
        )
        acquired = graphs["acquired"] or (1 if state.acquisition > 0 else 0)
        status, reason = self._decide_status(
            state, signal, candidate_counts, graphs
        )

        return KnowledgeView(
            domain=domain,
            signal_count=signal,
            candidate_count=candidate_counts["candidate"],
            validated_count=candidate_counts["validated"],
            acquired_count=acquired,
            consolidated_count=consolidated,
            node_count=graphs["nodes"],
            relation_count=graphs["relations"],
            familiarity=state.familiarity,
            acquisition=state.acquisition,
            validation=state.validation,
            consolidation=state.consolidation,
            competence=state.competence,
            reason=reason,
            status=status,
        )

    # ── state building ────────────────────────────────────────────

    def _build_state(self, domain: str, profile: Optional[Any]):
        try:
            from core.knowledge_state import KnowledgeStateBuilder

            return KnowledgeStateBuilder.build(
                domain,
                profile=profile,
                candidate_store=self._candidates,
                knowledge_graph=self._kg,
            )
        except Exception:
            from core.knowledge_state import KnowledgeState

            return KnowledgeState(domain=domain)

    # ── read-only counts ──────────────────────────────────────────

    def _graph_counts(self, domain: str) -> Dict[str, int]:
        """Read-only KG structure around the domain (never writes)."""
        out = {"nodes": 0, "verified": 0, "relations": 0, "acquired": 0,
               "consolidated": 0}
        try:
            kg = self._kg
            if kg is None:
                return out
            nodes = getattr(kg, "nodes", None) or {}
            label_index = getattr(kg, "_node_index", None) or {}
            nid = label_index.get(domain)
            node_ids = set()
            if nid is not None:
                node = nodes.get(nid)
                if node is not None:
                    node_ids.add(nid)
            # semantic signals: any node directly related to the domain
            for cand_id, node in nodes.items():
                label = _norm(getattr(node, "label", ""))
                if label == domain or (domain and domain in label):
                    node_ids.add(cand_id)
            out["nodes"] = len(node_ids)
            verified = sum(
                1 for cid in node_ids
                if getattr(nodes.get(cid), "verified", False)
            )
            verified_ids = {
                cid for cid in node_ids
                if getattr(nodes.get(cid), "verified", False)
            }
            out["verified"] = verified
            # consolidated is domain-scoped: only verified nodes of THIS domain
            # may count (never global graph consolidation).
            out["consolidated"] = verified
            # acquired is domain-scoped: non-verified domain nodes that still
            # carry provenance/relations (learned, not yet consolidated).
            out["acquired"] = sum(
                1 for cid in node_ids if cid not in verified_ids
                and (
                    getattr(nodes.get(cid), "sources", None)
                    or getattr(nodes.get(cid), "access_count", 0) > 0
                )
            )
            # relations: any edge touching a domain node (read-only).
            try:
                edges = getattr(kg, "edges", None) or []
                out["relations"] = sum(
                    1 for e in edges
                    if (
                        getattr(e, "source_id", None) in node_ids
                        or getattr(e, "target_id", None) in node_ids
                    )
                )
            except Exception:
                out["relations"] = 0
        except Exception:
            pass
        return out

    def _candidate_counts(self, domain: str) -> Dict[str, int]:
        out = {"candidate": 0, "validated": 0}
        try:
            store = self._candidates
            if store is None:
                return out
            for c in store.all():
                if domain and domain not in _norm(getattr(c, "subject", "")) \
                        and domain not in _norm(getattr(c, "object", "")):
                    continue
                st = getattr(c, "state", "") or ""
                if st == "validated":
                    out["validated"] += 1
                else:
                    out["candidate"] += 1
        except Exception:
            pass
        return out

    def aggregate(self) -> Dict[str, Any]:
        """Read-only global acquisition overview (whole graph + candidate
        store). Used by the 'COSA HO APPRESO' report so that the consolidated
        axis reflects the Knowledge Graph alone — never SemanticMemory or
        KnowledgeObject.consolidation.

        Coherence is enforced here so a consumer can never show consolidated
        counts without validated/acquisition backing them:
            validated_count == 0  -> consolidated_count == 0
            acquired_count  == 0  -> consolidated_count == 0
        """
        out: Dict[str, Any] = {
            "signal": 0, "candidate": 0, "validated": 0,
            "acquired": 0, "consolidated": 0,
            "labels": {
                "signal": [], "candidate": [], "validated": [],
                "acquired": [], "consolidated": [],
            },
        }
        try:
            store = self._candidates
            if store is not None:
                for c in store.all():
                    label = (
                        getattr(c, "subject", "") or
                        getattr(c, "statement", "") or
                        str(c.id)
                    )
                    if (getattr(c, "state", "") or "") == "validated":
                        out["validated"] += 1
                        out["labels"]["validated"].append(label)
                    else:
                        out["candidate"] += 1
                        out["labels"]["candidate"].append(label)
        except Exception:
            pass
        try:
            kg = self._kg
            if kg is not None:
                nodes = getattr(kg, "nodes", None) or {}
                for nid in getattr(kg, "_order", None) or list(nodes.keys()):
                    node = nodes.get(nid)
                    if node is None:
                        continue
                    label = getattr(node, "label", "") or ""
                    if not label:
                        continue
                    verified = bool(getattr(node, "verified", False))
                    has_provenance = bool(
                        getattr(node, "sources", None)
                        or getattr(node, "access_count", 0) > 0
                    )
                    if verified:
                        out["consolidated"] += 1
                        out["labels"]["consolidated"].append(label)
                    elif has_provenance:
                        out["acquired"] += 1
                        out["labels"]["acquired"].append(label)
                    else:
                        out["signal"] += 1
                        out["labels"]["signal"].append(label)
        except Exception:
            pass
        # Coherence: never report consolidation without validated/acquisition.
        if out["validated"] == 0 or out["acquired"] == 0:
            out["consolidated"] = 0
            out["labels"]["consolidated"] = []
        return out

    def _signal_count(self, domain, profile, graphs, candidates) -> int:
        """Recognised signals: graph nodes + profile.related_concepts +
        candidates. Never uses profile.consolidation."""
        n = graphs["nodes"]
        if profile is not None:
            n += len(getattr(profile, "related_concepts", None) or [])
        n += candidates["candidate"] + candidates["validated"]
        return n

    # ── status decision (single, deterministic) ───────────────────

    def _decide_status(self, state, signal, candidates, graphs):
        # Decisions are domain-scoped: the global KnowledgeState numbers may
        # reflect the whole graph, so they never gate a single-domain status.
        if graphs["consolidated"] > 0:
            return KnowledgeStatus.CONSOLIDATED, self._reason_consolidated(graphs, candidates)
        if graphs["acquired"] > 0:
            return KnowledgeStatus.ACQUIRED, self._reason_acquired(graphs, candidates)
        if candidates["validated"] > 0:
            return KnowledgeStatus.VALIDATED, self._reason_validated(candidates, graphs)
        if candidates["candidate"] > 0:
            return KnowledgeStatus.CANDIDATE_AVAILABLE, self._reason_candidate(candidates)
        if signal > 0:
            return KnowledgeStatus.SEMANTIC_SIGNAL, self._reason_signal(graphs)
        return KnowledgeStatus.UNKNOWN, "Nessun segnale rilevato per il dominio."

    # ── diagnostic reasons ────────────────────────────────────────

    def _reason_signal(self, graphs):
        return (
            "Il sistema riconosce il concetto, ma non sono presenti "
            "informazioni che hanno superato estrazione e validazione."
        )

    def _reason_candidate(self, candidates):
        return (
            "Esistono informazioni candidate non ancora validate.\n"
            "Esistono candidati in attesa di validazione."
        )

    def _reason_validated(self, candidates, graphs):
        return (
            "Esistono fatti validati in attesa di acquisizione nel "
            "Knowledge Graph."
        )

    def _reason_acquired(self, graphs, candidates):
        return (
            "La conoscenza è stata acquisita, ma non ancora consolidata "
            "nel Knowledge Graph."
        )

    def _reason_consolidated(self, graphs, candidates):
        return (
            "La conoscenza è stata acquisita e consolidata nel Knowledge "
            "Graph."
        )