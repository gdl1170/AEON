"""Knowledge quality score (R10) and trust registry (R10, provenance).

R10: the quality of the acquired knowledge must NEVER be conflated with its
volume. Two knowledge bases with the same number of facts can differ by an
order of magnitude in epistemic value; the report must expose quality as a
separate, structurally-computed score with its own breakdown, not as a count.

quality(A) vs quality(B):
    A = many concepts but duplicated + few verified + few relations
    B = fewer concepts, zero duplicates, most verified, rich relations
    => quality(B) must rank strictly above quality(A) while volume(A)
       may still be >= volume(B).

The score is deterministic and recomputed on demand from the Knowledge
Graph, the candidate store and the trust registry. It never writes the KG.

Trust registry: per-source-type metadata (reliability, stability, last
observed, verification/contradiction counts) used to weight the provenance
and verification dimensions of the quality score and to expose a per-source
trust breakdown in reports.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, Optional

from core.candidate_knowledge import STATE_ACQUIRED, STATE_CONSOLIDATED, STATE_VALIDATED

# ── Trust registry ──────────────────────────────────────────────────────────

@dataclass
class SourceTrust:
    """Per-source-type trust metadata (R10). Persisted-friendly dataclass."""
    source_type: str
    reliability: float = 0.5
    stability: float = 0.5          # 0..1 consistency across observations
    verification_count: int = 0
    contradiction_count: int = 0
    last_observed: float = 0.0
    observations: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_type": self.source_type,
            "reliability": round(self.reliability, 3),
            "stability": round(self.stability, 3),
            "verification_count": self.verification_count,
            "contradiction_count": self.contradiction_count,
            "last_observed": self.last_observed,
            "observations": self.observations,
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "Optional[SourceTrust]":
        if not data or not data.get("source_type"):
            return None
        return cls(
            source_type=data["source_type"],
            reliability=float(data.get("reliability", 0.5)),
            stability=float(data.get("stability", 0.5)),
            verification_count=int(data.get("verification_count", 0)),
            contradiction_count=int(data.get("contradiction_count", 0)),
            last_observed=float(data.get("last_observed", 0.0)),
            observations=int(data.get("observations", 0)),
        )


class TrustRegistry:
    """Tracks per-source-type trust signals used by the quality score.

    Deterministic: observed/registered entries only, no generative model.
    Persisted by the caller via to_dict/from_dict if needed.
    """

    def __init__(self) -> None:
        self._sources: Dict[str, SourceTrust] = {}

    def observe(
        self,
        source_type: str,
        verified: bool = False,
        contradictory: bool = False,
    ) -> None:
        st = self._sources.setdefault(source_type, SourceTrust(source_type))
        st.observations += 1
        st.last_observed = time.time()
        if verified:
            st.verification_count += 1
        if contradictory:
            st.contradiction_count += 1
        # Stability: bounded blend preserving prior history.
        new_sig = 1.0 if (verified and not contradictory) else 0.0
        st.stability = st.stability * 0.9 + new_sig * 0.1

    def trust(self, source_type: str) -> float:
        st = self._sources.get(source_type or "")
        if st is None:
            return 0.5
        base = st.reliability
        if st.verification_count:
            base = base * 0.7 + 0.3 * min(1.0, st.verification_count / 5.0)
        if st.contradiction_count:
            base *= max(0.3, 1.0 - 0.15 * st.contradiction_count)
        return round(min(1.0, max(0.0, base)), 3)

    def breakdown(self) -> Dict[str, Dict[str, Any]]:
        return {
            name: st.to_dict() | {"trust": self.trust(name)}
            for name, st in sorted(self._sources.items())
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sources": [st.to_dict() for st in self._sources.values()],
        }

    def from_dict(self, data: Optional[Dict[str, Any]]) -> None:
        self._sources.clear()
        if not data:
            return
        for item in data.get("sources", []):
            st = SourceTrust.from_dict(item)
            if st:
                self._sources[st.source_type] = st


# ── Knowledge quality score ─────────────────────────────────────────────────

__ACQUIRING_STATES = {STATE_VALIDATED, STATE_ACQUIRED, STATE_CONSOLIDATED}


def knowledge_quality_score(
    kg: Optional[Any] = None,
    candidates: Optional[Any] = None,
    trust: Optional[TrustRegistry] = None,
) -> Dict[str, Any]:
    """Structural knowledge quality score (R10), computed on demand.

    Dimensions (each 0..1, computed deterministically, aggregated by a
    weighted mean):

      correctness           share of verified/acquiring facts over total
      semantic_significance avg out-degree ratio (relations spanning the
                            semantic space, bounded)
      non_duplication       share of non-duplicated candidates (dedup by
                            fingerprint/source hits)
      verification          weighted by the trust registry where available
      provenance            share of facts carrying sources/evidence
      reusability           share of concepts used in conversations/edges

    Returns a dict with the composite `quality` and each dimension plus the
    volume figures, so callers can always show quality != volume.
    """
    nodes = list((getattr(kg, "nodes", {}) or {}).values())
    all_cands = list(candidates.all()) if candidates is not None else []
    edges = list(getattr(kg, "edges", []) or [])

    num_nodes = len(nodes)
    num_edges = len(edges)
    num_cands = len(all_cands)

    verified_facts = sum(1 for n in nodes if getattr(n, "verified", False))
    acquiring = sum(1 for c in all_cands if c.state in __ACQUIRING_STATES)

    total_facts = num_nodes + num_cands
    correctness = (
        (verified_facts + acquiring) / total_facts
        if total_facts else 0.0
    )

    rel_ratio = (num_edges / num_nodes) / 4.0 if num_nodes else 0.0
    semantic_significance = min(1.0, rel_ratio)

    # Deduplication: candidates that hit their fingerprint more than once are
    # evidence of duplicate encounters (touch bumps source_hits/access_count).
    dup_cands = sum(1 for c in all_cands
                    if getattr(c, "source_hits", 1) > 1)
    non_duplication = 1.0 - (dup_cands / num_cands) if num_cands else 1.0

    with_sources = sum(1 for n in nodes if getattr(n, "sources", None) or
                       getattr(n, "evidence_ids", None))
    provenance = (with_sources / num_nodes) if num_nodes else 1.0

    # Reusability: nodes that carry conversation_uses or any edge.
    reused = sum(1 for n in nodes
                 if getattr(n, "conversation_uses", 0) > 0
                 or any(e.source_id == n.id or e.target_id == n.id for e in edges))
    reusability = (reused / num_nodes) if num_nodes else 0.0

    # Verification: blend structural + trust-signal.
    if trust is not None:
        brk = trust.breakdown()
        if brk:
            trust_avg = sum(v["trust"] for v in brk.values()) / len(brk)
        else:
            trust_avg = 0.5
        verification = 0.6 * (verified_facts / num_nodes if num_nodes else 0.0) \
            + 0.4 * trust_avg
    else:
        verification = (verified_facts / num_nodes) if num_nodes else 0.0

    dims = {
        "correctness": round(correctness, 3),
        "semantic_significance": round(semantic_significance, 3),
        "non_duplication": round(non_duplication, 3),
        "verification": round(verification, 3),
        "provenance": round(provenance, 3),
        "reusability": round(reusability, 3),
    }
    weights = {
        "correctness": 0.30,
        "semantic_significance": 0.15,
        "non_duplication": 0.15,
        "verification": 0.15,
        "provenance": 0.15,
        "reusability": 0.10,
    }
    composite = sum(dims[k] * weights[k] for k in dims) / sum(weights.values())
    return {
        "quality": round(composite, 3),
        "dimensions": dims,
        "volume": {
            "nodes": num_nodes,
            "edges": num_edges,
            "candidates": num_cands,
            "verified_nodes": verified_facts,
            "acquiring_candidates": acquiring,
        },
        "note": "quality is structural (R10) and independent from volume",
    }


def quality_of(kg: Optional[Any] = None,
               candidates: Optional[Any] = None,
               trust: Optional[TrustRegistry] = None) -> float:
    """Convenience: composite scalar quality (callers that only need a value)."""
    return float(knowledge_quality_score(kg, candidates, trust)["quality"])
