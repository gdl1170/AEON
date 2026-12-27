"""F3 — Guided Consolidation / Obsolescence decision engine (read-only).

This module decides WHAT a candidate means for consolidated knowledge,
never writes anything. Every mutation is applied exclusively by the KAE
inside ``authorized_write()`` (see ``guided_consolidation`` /
``guided_obsolete`` in the Knowledge Acquisition Engine).

Decisions are guided by the full proven chain:

    validated  +  provenance  +  contradiction_classified
                +  confidence_interpreted  +  kg_authorized
                +  knowledge_state_gate

A high confidence ALONE can never consolidate (confidence is interpreted,
not trusted). A conflict is NEVER auto-overwritten: the F1 classification
decides the action (CORRECT/UPDATE/EXTEND/OBSOLETE/CONFIRM/IRRELEVANT), and
only a GuidedConsolidation (KAE, authorized_write) can apply it.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

# F3 — consolidation contract (mirror of the canonical knowledge contract).
CONSOLIDATION_CONTRACT: Dict[str, Dict[str, str]] = {
    "consolidate": {
        "definition": (
            "write a validated candidate into the KG as an active edge, "
            "only when the full chain (validated + provenance + contradiction "
            "classified + confidence interpreted + KG authorized + knowledge "
            "state gate) is proven"
        ),
        "requires": "KAE authorized_write -> safe_add_edge",
    },
    "correct": {
        "definition": (
            "a validated candidate supersedes an existing consolidated edge; "
            "the old edge is marked obsolete with lineage, never deleted"
        ),
        "requires": "mark_edge_obsolete (authorized_write) + new edge",
    },
    "update": {
        "definition": (
            "a validated candidate replaces the object of an existing "
            "consolidated edge; old edge obsolete with lineage"
        ),
        "requires": "mark_edge_obsolete (authorized_write) + new edge",
    },
    "extend": {
        "definition": (
            "a validated candidate adds a new edge without touching existing "
            "consolidated knowledge (both facts coexist)"
        ),
        "requires": "new edge only (no obsolescence)",
    },
    "obsolete": {
        "definition": (
            "a validated candidate (e.g. temporal supersession) marks an "
            "existing consolidated edge obsolete; no new edge required"
        ),
        "requires": "mark_edge_obsolete (authorized_write)",
    },
    "confirm": {
        "definition": (
            "a candidate corroborates already-consolidated knowledge; "
            "idempotent, no KG mutation when the edge already exists"
        ),
        "requires": "no mutation (edge already present)",
    },
    "irrelevant": {
        "definition": "the candidate does not affect consolidated knowledge",
        "requires": "no mutation",
    },
    "blocked": {
        "definition": (
            "no action allowed: candidate missing / not validated / rejected / "
            "pending / confidence alone / or contradiction without a safe action"
        ),
        "requires": "no mutation; reason recorded",
    },
}

# F1 §16 classifications mapped to consolidation actions.
CLASSIFICATION_TO_ACTION: Dict[str, str] = {
    "confirm": "confirm",
    "contradict": "blocked",
    "extend": "extend",
    "correct": "correct",
    "obsolete": "obsolete",
    "update": "update",
    "irrelevant": "irrelevant",
}


@dataclass
class ConsolidationDecision:
    """Read-only decision produced by the guided consolidation controller.

    Never writes anywhere; it is a pure snapshot consumed by the KAE to
    apply (or refuse) a mutation inside ``authorized_write``.
    """

    candidate_id: str
    action: str = "blocked"
    reason: str = ""
    chain_proof: Dict[str, bool] = field(default_factory=dict)
    blocked_reason: Optional[str] = None
    obsolete_edge_id: Optional[str] = None
    superseded_edge_id: Optional[str] = None
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "action": self.action,
            "reason": self.reason,
            "chain_proof": dict(self.chain_proof),
            "blocked_reason": self.blocked_reason,
            "obsolete_edge_id": self.obsolete_edge_id,
            "superseded_edge_id": self.superseded_edge_id,
            "timestamp": round(float(self.timestamp), 3),
        }


class GuidedConsolidation:
    """Read-only decision controller for consolidation/obsolescence (F3)."""

    # ── chain proof ──

    @staticmethod
    def chain_proof(
        *,
        validated: bool = False,
        has_provenance: bool = False,
        contradiction_classified: bool = False,
        confidence_interpreted: bool = False,
        kg_authorized: bool = False,
        knowledge_state_gate: bool = False,
    ) -> Dict[str, bool]:
        return {
            "validated": bool(validated),
            "provenance": bool(has_provenance),
            "contradiction_classified": bool(contradiction_classified),
            "confidence_interpreted": bool(confidence_interpreted),
            "kg_authorized": bool(kg_authorized),
            "knowledge_state_gate": bool(knowledge_state_gate),
        }

    @staticmethod
    def chain_proven(proof: Dict[str, bool]) -> bool:
        return all(bool(proof.get(k, False)) for k in (
            "validated", "provenance", "contradiction_classified",
            "confidence_interpreted", "kg_authorized", "knowledge_state_gate",
        ))

    # ── decision ──

    @classmethod
    def decide(
        cls,
        candidate_id: str,
        *,
        state: str = "missing",
        has_provenance: bool = False,
        contradiction_classification: Optional[str] = None,
        confidence_interpreted: bool = False,
        kg_authorized: bool = False,
        knowledge_state_gate: bool = False,
        edge_exists: bool = False,
        obsolete_edge_id: Optional[str] = None,
        superseded_edge_id: Optional[str] = None,
    ) -> ConsolidationDecision:
        """Compute the guided decision for one candidate (read-only).

        Confidence is never an input here: it is interpreted upstream by the
        KAE (``confidence_interpreted`` reflects that interpretation). A high
        confidence can never turn a blocked candidate into a consolidated one.

        The chain link ``validated`` is proven for a validated candidate OR
        for a conflicting candidate whose contradiction has been classified
        by the KAE validation path (the classification is itself a validation
        outcome and carries provenance).
        """
        classified = contradiction_classification is not None
        if state == "conflicting":
            proof = cls.chain_proof(
                validated=classified,
                has_provenance=has_provenance,
                contradiction_classified=classified,
                confidence_interpreted=confidence_interpreted,
                kg_authorized=kg_authorized,
                knowledge_state_gate=knowledge_state_gate,
            )
        else:
            proof = cls.chain_proof(
                validated=(state == "validated"),
                has_provenance=has_provenance,
                contradiction_classified=True,
                confidence_interpreted=confidence_interpreted,
                kg_authorized=kg_authorized,
                knowledge_state_gate=knowledge_state_gate,
            )

        if state == "missing":
            return ConsolidationDecision(
                candidate_id=candidate_id, action="blocked",
                reason="candidate not found",
                chain_proof=proof,
                blocked_reason="missing",
            )
        if state == "rejected":
            return ConsolidationDecision(
                candidate_id=candidate_id, action="blocked",
                reason="candidate rejected by validation pipeline",
                chain_proof=proof,
                blocked_reason="rejected",
            )
        if state == "pending":
            return ConsolidationDecision(
                candidate_id=candidate_id, action="blocked",
                reason="candidate not validated; confidence alone never consolidates",
                chain_proof=proof,
                blocked_reason="pending",
            )

        if state == "conflicting":
            if not cls.chain_proven(proof):
                return ConsolidationDecision(
                    candidate_id=candidate_id, action="blocked",
                    reason="conflict without full proven chain",
                    chain_proof=proof,
                    blocked_reason="conflict_unproven",
                    obsolete_edge_id=obsolete_edge_id,
                    superseded_edge_id=superseded_edge_id,
                )
            action = CLASSIFICATION_TO_ACTION.get(
                contradiction_classification or "", "blocked"
            )
            if action == "blocked":
                return ConsolidationDecision(
                    candidate_id=candidate_id, action="blocked",
                    reason=(
                        "contradiction without a safe consolidation action "
                        "(CONTRADICT is never auto-overwritten)"
                    ),
                    chain_proof=proof,
                    blocked_reason="contradict",
                    obsolete_edge_id=obsolete_edge_id,
                    superseded_edge_id=superseded_edge_id,
                )
            return ConsolidationDecision(
                candidate_id=candidate_id, action=action,
                reason=f"conflict classified {contradiction_classification}",
                chain_proof=proof,
                obsolete_edge_id=obsolete_edge_id,
                superseded_edge_id=superseded_edge_id,
            )

        # validated
        if not cls.chain_proven(proof):
            return ConsolidationDecision(
                candidate_id=candidate_id, action="blocked",
                reason="validated but full chain not proven",
                chain_proof=proof,
                blocked_reason="chain_unproven",
            )
        if edge_exists:
            return ConsolidationDecision(
                candidate_id=candidate_id, action="confirm",
                reason="edge already consolidated (idempotent)",
                chain_proof=proof,
                superseded_edge_id=superseded_edge_id,
            )
        return ConsolidationDecision(
            candidate_id=candidate_id, action="consolidate",
            reason="validated with full proven chain",
            chain_proof=proof,
            superseded_edge_id=superseded_edge_id,
        )

    # ── helpers (read-only) ──

    @staticmethod
    def find_edge_for_candidate(kg: Any, candidate: Any) -> Optional[str]:
        """Find the consolidated edge id produced for a candidate.

        The KAE tags every consolidated edge with ``rules: ['validated:<id>']``
        (see ``_consolidate``), so the edge is located without inventing new
        index structures. Read-only.
        """
        if kg is None or candidate is None:
            return None
        tag = f"validated:{candidate.id}"
        for edge in getattr(kg, "edges", None) or []:
            if tag in (getattr(edge, "rules", None) or []):
                return str(getattr(edge, "id", ""))
        return None

    @staticmethod
    def find_conflicting_edge(kg: Any, candidate: Any) -> Optional[str]:
        """Find a consolidated edge conflicting with the candidate.

        Mirrors ``_structured_conflicts`` (same subject + predicate, different
        object). Returns the edge id of the first active conflict. Read-only.
        """
        if kg is None or candidate is None:
            return None
        node = None
        try:
            node = kg.find_node(candidate.subject)
        except Exception:
            node = None
        if node is None:
            return None
        for edge in getattr(kg, "edges", None) or []:
            if str(getattr(edge, "source_id", "")) != node.id:
                continue
            if str(getattr(edge, "relation_type", "")) != candidate.predicate:
                continue
            if getattr(edge, "obsolete", False):
                continue
            target_label = ""
            tgt = (getattr(kg, "nodes", None) or {}).get(
                getattr(edge, "target_id", ""), None
            )
            if tgt is not None:
                target_label = str(getattr(tgt, "label", "") or "")
            if target_label.strip().lower() != candidate.object.strip().lower():
                return str(getattr(edge, "id", ""))
        return None
