from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Set

import numpy as np

from models.state import TruthValue


class TruthEngine:
    def __init__(self, max_statements: int = 500) -> None:
        self.statements: Dict[str, TruthValue] = {}
        self.max_statements = max_statements
        self.statement_domains: Dict[str, str] = {}
        self.statement_sources: Dict[str, Set[str]] = {}

    def register_statement(self, statement_id: str,
                            initial_probability: float = 0.5,
                            domain: str = "general",
                            source: str = "default") -> TruthValue:
        initial_conf = max(1, int(initial_probability * 10))
        initial_ref = max(1, int((1 - initial_probability) * 10))
        tv = TruthValue(
            probability=initial_probability,
            confirmations=initial_conf,
            refutations=initial_ref,
        )
        self.statements[statement_id] = tv
        self.statement_domains[statement_id] = domain
        if statement_id not in self.statement_sources:
            self.statement_sources[statement_id] = set()
        self.statement_sources[statement_id].add(source)
        return tv

    def add_evidence(self, statement_id: str, evidence: str,
                      supports: bool, source_weight: float = 1.0) -> Dict[str, Any]:
        tv = self.statements.get(statement_id)
        if not tv:
            tv = self.register_statement(statement_id)
        tv.update(evidence, supports, weight=source_weight)
        self._enforce_limit()
        return {
            "statement_id": statement_id,
            "probability": round(tv.probability, 4),
            "mode": round(tv.mode, 4),
            "uncertainty": round(tv.uncertainty, 4),
            "confirmations": tv.confirmations,
            "refutations": tv.refutations,
            "total_evidence": tv.total_evidence_weighted,
            "last_updated": tv.last_updated,
        }

    def add_evidence_batch(self, evidence_list: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        results = []
        for ev in evidence_list:
            r = self.add_evidence(
                ev["statement_id"],
                ev.get("evidence", ""),
                ev.get("supports", True),
                ev.get("source_weight", 1.0),
            )
            results.append(r)
        return results

    def _enforce_limit(self) -> None:
        if len(self.statements) <= self.max_statements:
            return
        # Remove lowest information statements first
        scored = [(sid, tv.total_evidence_weighted, tv.last_updated)
                   for sid, tv in self.statements.items()]
        scored.sort(key=lambda x: (x[1], x[2]))
        to_remove = len(scored) - self.max_statements
        for i in range(to_remove):
            del self.statements[scored[i][0]]
            self.statement_domains.pop(scored[i][0], None)
            self.statement_sources.pop(scored[i][0], None)

    def get_truth(self, statement_id: str) -> Optional[Dict[str, Any]]:
        tv = self.statements.get(statement_id)
        if not tv:
            return None
        return {
            "probability": round(tv.probability, 4),
            "mode": round(tv.mode, 4),
            "uncertainty": round(tv.uncertainty, 4),
            "confirmations": tv.confirmations,
            "refutations": tv.refutations,
            "total_evidence": tv.total_evidence_weighted,
            "last_updated": tv.last_updated,
        }

    def compare_statements(self, id_a: str, id_b: str) -> Dict[str, Any]:
        ta = self.statements.get(id_a)
        tb = self.statements.get(id_b)
        if not ta or not tb:
            return {"error": "One or both statements not found"}
        return {
            "prob_a": round(ta.probability, 4),
            "prob_b": round(tb.probability, 4),
            "uncertainty_a": round(ta.uncertainty, 4),
            "uncertainty_b": round(tb.uncertainty, 4),
            "difference": round(abs(ta.probability - tb.probability), 4),
            "overlap": self._beta_overlap(ta, tb),
            "total_evidence": ta.total_evidence_weighted + tb.total_evidence_weighted,
        }

    def _beta_overlap(self, a: TruthValue, b: TruthValue) -> float:
        """Approximate overlap coefficient of two Beta distributions."""
        m = min(a.mode, b.mode)
        diff = abs(a.probability - b.probability)
        combined_uncertainty = (a.uncertainty + b.uncertainty) / 2.0
        return max(0.0, 1.0 - diff * (2.0 - combined_uncertainty))

    def resolve_uncertainty(self, statement_id: str,
                              threshold: float = 0.1) -> str:
        tv = self.statements.get(statement_id)
        if not tv:
            return "unknown"
        if tv.probability > 1.0 - threshold:
            return "confirmed"
        if tv.probability < threshold:
            return "refuted"
        if tv.uncertainty > 0.3:
            return "insufficient_evidence"
        if tv.mode > 0.7:
            return "likely"
        if tv.mode < 0.3:
            return "unlikely"
        return "uncertain"

    def set_statement(self, statement_id: str, probability: float,
                       evidence: Optional[List[str]] = None,
                       domain: str = "general",
                       source: str = "default") -> None:
        initial_conf = max(1, int(probability * 20))
        initial_ref = max(1, int((1 - probability) * 20))
        tv = TruthValue(
            probability=probability,
            evidence=evidence or [],
            confirmations=initial_conf,
            refutations=initial_ref,
        )
        tv.probability = tv.mode
        self.statements[statement_id] = tv
        self.statement_domains[statement_id] = domain
        self.statement_sources[statement_id] = {source}

    def get_domain_confidence(self, domain: str) -> float:
        sids = [sid for sid, d in self.statement_domains.items() if d == domain]
        if not sids:
            return 0.5
        probs = [self.statements[sid].probability for sid in sids]
        return float(np.mean(probs)) if probs else 0.5

    def get_state(self) -> Dict[str, Any]:
        if not self.statements:
            return {"total_statements": 0}
        probs = [tv.probability for tv in self.statements.values()]
        uncertainties = [tv.uncertainty for tv in self.statements.values()]
        return {
            "total_statements": len(self.statements),
            "average_probability": round(float(np.mean(probs)), 4),
            "average_uncertainty": round(float(np.mean(uncertainties)), 4),
            "high_confidence": sum(1 for p in probs if p > 0.7),
            "low_confidence": sum(1 for p in probs if p < 0.3),
            "uncertain": sum(1 for p in probs if 0.3 <= p <= 0.7),
            "total_evidence_across_all": sum(
                tv.total_evidence_weighted for tv in self.statements.values()
            ),
            "unique_domains": len(set(self.statement_domains.values())),
            "domain_confidence": {
                d: round(self.get_domain_confidence(d), 4)
                for d in set(self.statement_domains.values())
            },
        }
