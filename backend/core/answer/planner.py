"""Planner deterministico — decomposizione multi-hop (spec R12-I01).

Il planner decide la STRATEGIA di risposta (non la inventa): dato un
QueryPlan, produce una lista ordinata di step atomici che la pipeline deve
eseguire. Multi-hop = quando servono piu passi di retrieval/relazione.
Nessuna scelta casuale: stesso piano -> stessa sequenza byte-stabile.

Limiti di risorse (R12 §45): MAX_HOPS / MAX_BRANCHING / MAX_EVIDENCE /
MAX_INFERENCE_STEPS. Sono bound di esecuzione, NON soglie di confidence:
la pipeline resta deterministica e bounded anche su KG grandi.
"""

from dataclasses import dataclass, field
from hashlib import sha256
from typing import List, Optional

from .models import MAX_BRANCHING, MAX_EVIDENCE, MAX_HOPS, MAX_INFERENCE_STEPS
from .query_understanding import QueryPlan

STEP_UNKNOWN = ("abstain", "UNKNOWN")
STEP_DIRECT = ("direct", "single_hop")
STEP_RELATIONAL = ("relational", "relation_lookup")
STEP_MULTIHOP = ("multi_hop", "chain")


@dataclass
class SubQuery:
    """Sotto-query atomica della decomposizione multi-hop (R12 §4)."""

    query_id: str
    parent_query_id: str
    entities: List[str] = field(default_factory=list)
    relations: List[str] = field(default_factory=list)
    hops: int = 1
    purpose: str = ""

    def to_dict(self) -> dict:
        return {
            "query_id": self.query_id,
            "parent_query_id": self.parent_query_id,
            "entities": list(self.entities),
            "relations": list(self.relations),
            "hops": self.hops,
            "purpose": self.purpose,
        }


@dataclass
class Plan:
    steps: List[str] = field(default_factory=list)
    mode: str = "direct"
    needs_multi_hop: bool = False
    plan_id: str = ""
    query_id: str = ""
    parent_query_id: str = ""
    answer_mode: str = "direct"
    limits: dict = field(default_factory=dict)
    sub_queries: List[SubQuery] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "steps": list(self.steps),
            "mode": self.mode,
            "needs_multi_hop": self.needs_multi_hop,
            "plan_id": self.plan_id,
            "query_id": self.query_id,
            "parent_query_id": self.parent_query_id,
            "answer_mode": self.answer_mode,
            "limits": dict(self.limits),
            "sub_queries": [s.to_dict() for s in self.sub_queries],
        }


def _steps_for(intent: str, entities: List[str]) -> List[str]:
    if intent == "unknown" or not entities:
        return [STEP_UNKNOWN]
    if intent == "multi_hop":
        return [STEP_MULTIHOP, STEP_RELATIONAL]
    if intent == "relational":
        return [STEP_RELATIONAL]
    if intent == "contradiction":
        return [STEP_DIRECT, STEP_MULTIHOP]
    return [STEP_DIRECT]


def _limit_max(value, cap: int, default: int) -> int:
    if isinstance(value, int) and value > 0:
        return min(value, cap)
    return default


def _sub_queries(query: QueryPlan, parent: str) -> List[SubQuery]:
    """Decomposizione deterministica multi-hop in sotto-query atomiche.

    Per ogni entita sorgente, una sotto-query di esplorazione (hops <= limit).
    Ordered (stesso input -> stessa sequenza): sorting stabile su entita.
    """
    if not query.entities:
        return []
    hops = 2 if query.intent == "multi_hop" else 1
    sub = []
    for ent in sorted({e.lower() for e in query.entities}):
        sq_id = sha256((parent + "|" + ent).encode("utf-8")).hexdigest()[:12]
        sub.append(SubQuery(
            query_id=sq_id,
            parent_query_id=parent,
            entities=[ent],
            relations=list(query.relations),
            hops=hops,
            purpose="explore",
        ))
    return sub


def plan(query: QueryPlan, limit_overrides: Optional[dict] = None) -> Plan:
    steps = _steps_for(query.intent, query.entities)
    needs = any(s[0] == "multi_hop" for s in steps)
    mode = "multi_hop" if needs else (steps[0][0] if steps else "direct")
    query_id = sha256(query.raw.encode("utf-8")).hexdigest()[:12]
    identity = "%s|%s|%s" % (query.raw, query.intent, query.answer_mode)
    plan_id = sha256(identity.encode("utf-8")).hexdigest()[:12]
    limits = {
        "max_hops": _limit_max(
            (limit_overrides or {}).get("max_hops"), MAX_HOPS, MAX_HOPS
        ),
        "max_branching": _limit_max(
            (limit_overrides or {}).get("max_branching"), MAX_BRANCHING, MAX_BRANCHING
        ),
        "max_evidence": _limit_max(
            (limit_overrides or {}).get("max_evidence"), MAX_EVIDENCE, MAX_EVIDENCE
        ),
        "max_inference_steps": _limit_max(
            (limit_overrides or {}).get("max_inference_steps"),
            MAX_INFERENCE_STEPS,
            MAX_INFERENCE_STEPS,
        ),
    }
    sub = _sub_queries(query, query_id) if needs else []
    return Plan(
        steps=[s[1] for s in steps],
        mode=mode,
        needs_multi_hop=needs,
        plan_id=plan_id,
        query_id=query_id,
        parent_query_id="",
        answer_mode=query.answer_mode,
        limits=limits,
        sub_queries=sub,
    )