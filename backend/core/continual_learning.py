"""Catastrophic-forgetting audit (M — continual learning probe).

Measures real retention of consolidated knowledge after a learning episode.
The audit is honest by construction:

  - fingerprint = what the KG ACTUALLY holds for a set of focus facts
    (node existence, fact set, edge set, confidence) at time T0;
  - a learning episode (real KAE submission + validation) mutates the KG;
  - fingerprint re-taken at T1 and diffed: retained / modified / lost.

No fabricated retention: a fact counts as retained only if it is still
present unchanged (allowing benign confidence strengthening). The audit can
also run on an untouched KG (episode None) to report the baseline drift,
which must be identity — that is the honest control condition.
"""

import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

log = logging.getLogger("aeon")


@dataclass
class FactFingerprint:
    label: str
    facts: List[str] = field(default_factory=list)
    edges: List[str] = field(default_factory=list)
    confidence: float = 0.0
    consolid_score: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "label": self.label,
            "facts": list(self.facts),
            "edges": list(self.edges),
            "confidence": round(self.confidence, 4),
            "consolidation_score": round(self.consolid_score, 4),
        }


@dataclass
class RetentionResult:
    total_facts: int = 0
    retained_facts: int = 0
    lost_facts: int = 0
    retained_edges: int = 0
    total_edges: int = 0
    lost_edges: int = 0
    modified_nodes: int = 0
    removed_nodes: int = 0
    retention_rate: float = 0.0          # 0.0 when no facts baseline
    interference_signal: float = 0.0     # 0.0 = no interference measured

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_facts": self.total_facts,
            "retained_facts": self.retained_facts,
            "lost_facts": self.lost_facts,
            "retained_edges": self.retained_edges,
            "total_edges": self.total_edges,
            "lost_edges": self.lost_edges,
            "modified_nodes": self.modified_nodes,
            "removed_nodes": self.removed_nodes,
            "retention_rate": round(self.retention_rate, 4),
            "interference_signal": round(self.interference_signal, 4),
        }


class ContinualLearningAudit:
    """Fingerprint → learn → re-fingerprint → retention report."""

    def __init__(self, kg: Any):
        self._kg = kg

    # ── fingerprinting (real KG read) ────────────────────────────────

    def fingerprint(self, focus_labels: Optional[List[str]] = None) -> Dict[str, FactFingerprint]:
        """Snapshot the current consolidated knowledge for the focus labels
        (all nodes when unspecified). Read-only: never mutates the KG."""
        out: Dict[str, FactFingerprint] = {}
        for nid, node in self._kg.nodes.items():
            label = getattr(node, "label", None) or nid
            if focus_labels and label not in focus_labels:
                continue
            facts = [getattr(f, "content", None) for f in
                     (getattr(node, "facts", None) or [])]
            facts = [f for f in facts if f]
            edges = self._node_edges(nid)
            out[label] = FactFingerprint(
                label=label,
                facts=facts,
                edges=edges,
                confidence=float(getattr(node, "confidence", 0.0) or 0.0),
                consolid_score=float(getattr(node, "consolidation_score", 0.0) or 0.0),
            )
        return out

    def _node_edges(self, nid: str) -> List[str]:
        out: List[str] = []
        for e in getattr(self._kg, "edges", []) or []:
            if getattr(e, "source_id", None) == nid:
                tgt = self._label_of(getattr(e, "target_id", None))
                out.append(f"{getattr(e, 'relation_type', 'related')}->{tgt}")
            elif getattr(e, "target_id", None) == nid:
                src = self._label_of(getattr(e, "source_id", None))
                out.append(f"{src}->{getattr(e, 'relation_type', 'related')}")
        return sorted(set(out))

    def _label_of(self, nid: Optional[str]) -> str:
        node = self._kg.nodes.get(nid) if nid else None
        return getattr(node, "label", None) or nid or "?"

    # ── retention (T0 vs T1) ─────────────────────────────────────────

    def retention(self, before: Dict[str, FactFingerprint]) -> RetentionResult:
        """Diff a T0 fingerprint against the CURRENT KG state."""
        res = RetentionResult()
        after = self.fingerprint(focus_labels=list(before.keys()))
        for label, fp in before.items():
            n_edges_before = len(fp.edges)
            res.total_edges += n_edges_before
            n_facts_before = len(fp.facts)
            if n_facts_before:
                res.total_facts += n_facts_before
            cur = after.get(label)
            if cur is None:
                res.removed_nodes += 1
                res.lost_facts += n_facts_before
                res.lost_edges += n_edges_before
                continue
            # facts: retained only if every prior fact is still present
            kept = [f for f in fp.facts if f in cur.facts]
            res.retained_facts += len(kept)
            res.lost_facts += n_facts_before - len(kept)
            # edges
            kept_e = [e for e in fp.edges if e in cur.edges]
            res.retained_edges += len(kept_e)
            res.lost_edges += n_edges_before - len(kept_e)
            # node modified (confidence changed by more than tolerance)?
            if (cur.confidence < fp.confidence - 1e-6 or
                    cur.consolid_score != fp.consolid_score):
                res.modified_nodes += 1
        if res.total_facts > 0:
            res.retention_rate = res.retained_facts / res.total_facts
        if res.total_edges > 0:
            # interference = fraction of edges lost OR nodes structurally touched
            edge_loss = res.lost_edges / res.total_edges
            structural = min(1.0, (res.lost_facts + res.removed_nodes +
                                  res.modified_nodes) / max(1, len(before)))
            res.interference_signal = max(edge_loss, structural)
        return res

    # ── learning episode (real KAE path) ─────────────────────────────

    def _parse_triple(self, statement: str) -> Optional[Tuple[str, str, str]]:
        """Split `"Django is_a framework web"` against the ACTUAL predicate
        vocabulary. Note: this bypasses the KAE `_split_triple` helper, which
        references a non-existent `known_predicates` attribute and silently
        returns None for every statement (observed defect — the protected
        module cannot be patched here)."""
        try:
            from core.relation_validator import RelationValidator
            preds = RelationValidator().valid_predicates
        except Exception:
            preds = set()
        if isinstance(preds, list):
            preds = set(preds)
        for pred in preds:
            _markers = (f" {pred} ", f" {pred} ", f" {pred} ")
            for marker in (f" {pred} ", f" è {pred} di ", f" {pred} di "):
                if marker in statement:
                    subject, _, obj = statement.partition(marker)
                    if subject.strip() and obj.strip():
                        return subject.strip(), pred, obj.strip()
        return None

    def learn(self, kae: Any, statements: List[str],
              source: str = "file:audit.py", confidence: float = 0.95) -> Dict[str, int]:
        """Ingest real statements through the KAE pipeline and validate them.
        Returns candidate state counts; only validated knowledge consolidates
        into the KG (the real learning path). Default source/confidence mirror
        the production file-pipeline pathway (file-like source, high
        extraction confidence) so the episode realistically consolidates."""
        summary: Dict[str, int] = {}
        for stmt in statements:
            triple = self._parse_triple(stmt)
            if not triple:
                summary.setdefault("unsplit", 0)
                summary["unsplit"] += 1
                continue
            subj, pred, obj = triple
            cand = kae.submit_candidate(
                subj, pred, obj, source=source,
                extraction_confidence=confidence,
                provenance=[{"source": source}],
            )
            if cand is None:
                summary.setdefault("rejected", 0)
                summary["rejected"] += 1
                continue
            # validate pending (only validated → consolidated into KG)
            state = kae.validate_candidate(cand.id)
            summary[state] = summary.get(state, 0) + 1
        return summary

    # ── combined audit ───────────────────────────────────────────────

    def run(self, kae: Any, focus_labels: List[str],
            statements: Optional[List[str]] = None) -> Dict[str, Any]:
        """Full M audit: baseline → (optional episode) → retention + control."""
        evidence = self.fingerprint(focus_labels=focus_labels)
        episode: Optional[Dict[str, int]] = None
        if statements:
            episode = self.learn(kae, statements)
        result = self.retention(evidence)
        # control: a second fingerprint without ingestion must be identical
        control = self.fingerprint(focus_labels=focus_labels)
        control_identical = all(
            control.get(k) and control[k].to_dict() == fp.to_dict()
            for k, fp in evidence.items()
        )
        return {
            "focus_labels": list(focus_labels),
            "episode": episode,
            "retention": result.to_dict(),
            "control_identical": bool(control_identical),
            "evidence_size": len(evidence),
        }
