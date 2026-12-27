"""One EIG per unit per trigger evaluation, one gap match per distinct text.

Measured on the live state, one weak `/ask` request called
`_unit_eig_components` 9,815 times although the continuum holds 4,911 units,
and `knowledge_gap_store.match_document` 9,843 times: the same work was paid
twice (curiosity scan and EIG) and `expected_information_gain` was recomputed
for the same source in both the "fired" loop and the plan loop.

The fix is a per-evaluation cache, internal to `evaluate_triggers`, that cannot
outlive the call. These tests pin the cache and the fact that the plan it
produces is unchanged: the existing `test_source_evolution.py` suite stays the
behavioural oracle for the values themselves.
"""


from core.source_continuum import SourceContinuum


class _GapStore:
    """Counts every match and answers like a store with one matching gap."""

    def __init__(self):
        self.calls = 0
        self.texts = []

    def match_document(self, text, related_to="", min_tokens=2):
        self.calls += 1
        self.texts.append(text)
        return [object()] if "quantum" in (text or "").lower() else []


def _continuum(units_per_source=3, sources=2):
    sc = SourceContinuum()
    sc.gap_store = _GapStore()
    total = 0
    for s in range(sources):
        rec = sc.register_source(
            "", origin=f"doc{s}.pdf", source_type="file",
            units=[f"quantum unit {s}-{u} explanation text"
                   for u in range(units_per_source)])
        total += len(rec.units)
    return sc, total


def _count_eig_calls(sc, monkeypatch):
    calls = {"n": 0}
    original = SourceContinuum._unit_eig_components

    def counting(self, rec, unit, demand, gap_match=None):
        calls["n"] += 1
        return original(self, rec, unit, demand, gap_match)

    monkeypatch.setattr(SourceContinuum, "_unit_eig_components", counting)
    return calls


def test_each_unit_is_scored_at_most_once_per_evaluation(monkeypatch):
    sc, total_units = _continuum()
    calls = _count_eig_calls(sc, monkeypatch)

    sc.evaluate_triggers(demand_topics=["quantum"], budget_units=4)

    assert calls["n"] <= total_units, (
        f"EIG recomputed for the same units: {calls['n']} calls for "
        f"{total_units} units"
    )


def test_each_distinct_text_is_matched_at_most_once_per_evaluation():
    sc, total_units = _continuum()
    sc.evaluate_triggers(demand_topics=["quantum"], budget_units=4)

    assert sc.gap_store.calls <= total_units, (
        f"{sc.gap_store.calls} gap matches for {total_units} distinct units"
    )
    assert len(sc.gap_store.texts) == len(set(sc.gap_store.texts))


def test_the_cache_does_not_survive_the_call():
    sc, _ = _continuum()
    sc.evaluate_triggers(demand_topics=["quantum"], budget_units=4)
    first = sc.gap_store.calls

    sc.evaluate_triggers(demand_topics=["quantum"], budget_units=4)

    assert sc.gap_store.calls > first, (
        "a second evaluation must observe the store again, not a stale cache"
    )


def test_plan_and_triggers_keep_their_shape():
    sc, _ = _continuum()
    out = sc.evaluate_triggers(demand_topics=["quantum"], budget_units=4)
    assert set(out) == {"triggers_fired", "plan", "budget"}
    assert out["budget"] == 4
    assert out["plan"], "a fired source must still produce plan rows"
    for row in out["plan"]:
        assert set(row) >= {"source_id", "segment_id", "unit_index", "trigger",
                            "eig", "lifecycle"}
    for fired in out["triggers_fired"]:
        assert set(fired) >= {"source_id", "unit_index", "trigger", "reason",
                              "score", "eig", "lifecycle"}
