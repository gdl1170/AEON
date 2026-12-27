"""P1.9 regression: a learned strategy reorder must survive an unclean restart.

Boot flow: each store loads its possibly-fresher sidecar at construction, then
``restore()`` overwrites it with the canonical snapshot. If the server was
terminated between a runtime outcome and the next canonical persist, a plain
restore would silently roll back the newer evidence — including a learned
strategy reorder (preferred_order flip). The restore path now snapshots the
sidecar state before ``restore()`` and merges back anything the canonical lacks
(canonical stays SSOT; only absent/newer evidence is kept).
"""

import tempfile

from core.behavioral_adaptation import (
    DEFAULT_STRATEGY_ORDER,
    ReasoningPolicyStore,
)
from core.strategy_comparison import (
    StrategyComparison,
    StrategyComparisonStore,
    StrategyOutcome,
)


def _winning(prefix: str, strat: str) -> StrategyOutcome:
    return StrategyOutcome(
        event_id=f"{prefix}_{strat}",
        strategy=strat,
        reasoning_path=[],
        outcome="ok",
        confidence_before=0.5,
        confidence_after=0.9,
        error_before=0.5,
        error_after=0.1,
        doubt_before=0.5,
        doubt_after=0.1,
        quality=0.9,
        evidence_units=[{"relation": "is_a", "certainty": 0.9}],
    )


def _losing(prefix: str, strat: str) -> StrategyOutcome:
    return StrategyOutcome(
        event_id=f"{prefix}_{strat}",
        strategy=strat,
        reasoning_path=[],
        outcome="ok",
        confidence_before=0.5,
        confidence_after=0.4,
        error_before=0.5,
        error_after=0.6,
        doubt_before=0.5,
        doubt_after=0.7,
        quality=0.3,
        evidence_units=[{"relation": "is_a", "certainty": 0.3}],
    )


def _boot_pattern(store, canonical_snapshot: dict) -> None:
    """Exact restore wiring used by persistence.restore_state (post-P1.9)."""
    runtime_before = store.to_dict() if hasattr(store, "merge_runtime_state") else None
    store.restore(canonical_snapshot)
    if runtime_before and hasattr(store, "merge_runtime_state"):
        store.merge_runtime_state(runtime_before)


def test_reorder_survives_stale_canonical_runtime():
    d = tempfile.mkdtemp(prefix="aeon_p1_9_")
    pred = ReasoningPolicyStore(data_dir=d)
    psc = StrategyComparisonStore(data_dir=d)
    psc.set_policy_store(pred)

    # canonico STALE: snapshot prima di ogni evidenza runtime
    stale = {
        "reasoning_policy": pred.to_dict(),
        "strategy_comparison_store": psc.to_dict(),
    }

    # runtime: due confronti decisivi favorevoli a MEMORY_DEDUCTION su UR
    rpol = ReasoningPolicyStore(data_dir=d)
    rsc = StrategyComparisonStore(data_dir=d)
    rsc.set_policy_store(rpol)
    for i in range(2):
        cmp = StrategyComparison(
            query_id=f"runq{i}",
            primary=_winning(f"ev_r{i}_m", "MEMORY_DEDUCTION"),
            alternative=_losing(f"ev_r{i}_r", "REASONING_ENGINE"),
            context="ultimate raspberry",
        )
        rsc.add(cmp)
    rpol.save()

    default = list(DEFAULT_STRATEGY_ORDER)
    assert rpol.preferred_order("ultimate raspberry") != default

    # riavvio: sidecar fresco (caricato a costruzione) + restore canonico STALE
    bpol = ReasoningPolicyStore(data_dir=d)
    bsc = StrategyComparisonStore(data_dir=d)
    bsc.set_policy_store(bpol)
    _boot_pattern(bpol, stale["reasoning_policy"])
    _boot_pattern(bsc, stale["strategy_comparison_store"])

    assert bpol.preferred_order("ultimate raspberry") != default
    assert bpol.preferred_order("ultimate raspberry") == rpol.preferred_order("ultimate raspberry")


def test_canonical_is_authority_when_no_newer_runtime_evidence():
    d = tempfile.mkdtemp(prefix="aeon_p1_9_")
    pred = ReasoningPolicyStore(data_dir=d)
    psc = StrategyComparisonStore(data_dir=d)
    psc.set_policy_store(pred)
    for i in range(2):
        cmp = StrategyComparison(
            query_id=f"canonq{i}",
            primary=_winning(f"canc{i}_m", "MEMORY_DEDUCTION"),
            alternative=_losing(f"canc{i}_r", "REASONING_ENGINE"),
            context="ultimate raspberry",
        )
        psc.add(cmp)
    pred.save()
    canon = {
        "reasoning_policy": pred.to_dict(),
        "strategy_comparison_store": psc.to_dict(),
    }

    # boot fresco SENZA sidecar runtime: il canonical resta la verità
    d2 = tempfile.mkdtemp(prefix="aeon_p1_9_")
    bpol = ReasoningPolicyStore(data_dir=d2)
    bsc = StrategyComparisonStore(data_dir=d2)
    bsc.set_policy_store(bpol)
    _boot_pattern(bpol, canon["reasoning_policy"])
    _boot_pattern(bsc, canon["strategy_comparison_store"])

    default = list(DEFAULT_STRATEGY_ORDER)
    assert bpol.preferred_order("ultimate raspberry") != default
    assert bpol.preferred_order("ultimate raspberry") == pred.preferred_order("ultimate raspberry")


def test_merge_never_downgrades_canonical_evidence():
    d = tempfile.mkdtemp(prefix="aeon_p1_9_")
    pred = ReasoningPolicyStore(data_dir=d)
    psc = StrategyComparisonStore(data_dir=d)
    psc.set_policy_store(pred)
    # canonical + runtime hanno ENTRAMBI evidenza: la più nuova vince, la vecchia non cancella nulla
    canon_ids = set()
    for i in range(2):
        cmp = StrategyComparison(
            query_id=f"cq{i}",
            primary=_winning(f"nc{i}_m", "MEMORY_DEDUCTION"),
            alternative=_losing(f"nc{i}_r", "REASONING_ENGINE"),
            context="ultimate raspberry",
        )
        canon_ids.add(cmp.comparison_id)
        psc.add(cmp)
    pred.save()
    canon = {"reasoning_policy": pred.to_dict(), "strategy_comparison_store": psc.to_dict()}

    # runtime successivo: cambia preferenza verso REASONING_ENGINE
    rpol = ReasoningPolicyStore(data_dir=d)
    rsc = StrategyComparisonStore(data_dir=d)
    rsc.set_policy_store(rpol)
    runtime_ids = set()
    for i in range(2):
        cmp = StrategyComparison(
            query_id=f"rq{i}",
            primary=_winning(f"rr{i}_r", "REASONING_ENGINE"),
            alternative=_losing(f"rr{i}_m", "MEMORY_DEDUCTION"),
            context="ultimate raspberry",
        )
        runtime_ids.add(cmp.comparison_id)
        rsc.add(cmp)
    rpol.save()

    bpol = ReasoningPolicyStore(data_dir=d)
    bsc = StrategyComparisonStore(data_dir=d)
    bsc.set_policy_store(bpol)
    _boot_pattern(bpol, canon["reasoning_policy"])
    _boot_pattern(bsc, canon["strategy_comparison_store"])

    # sees contano entrambi i vincitori nelle policy
    pref_re = bpol.strategy_preference("ultimate raspberry", "REASONING_ENGINE")
    pref_md = bpol.strategy_preference("ultimate raspberry", "MEMORY_DEDUCTION")
    assert pref_re >= 0.0 and pref_md >= 0.0
    assert bpol._comparison_seen >= (canon_ids | runtime_ids)
