"""Contract of the relative-snapshot helper used against the global capability trace.

The bug this locks down: ``core.maintenance.capability_trace()`` is a
process-global append-only list that is never reset, so an assertion on its
*absolute* state fails on events produced by earlier tests. The fix is relative
attribution — snapshot -> operation -> delta — and these tests make sure the
helper is not vacuous: an unexpected, an extra and a missing capability must all
be detected, in order, without touching any global state.

Every test here is self-contained: it does not depend on module ordering, and it
does not assert the absolute state of the production trace.
"""

import pytest

from core.maintenance import (
    CANONICAL_ARTIFACT,
    MaintenanceCapability,
    capability_trace,
    set_maintenance_mode,
)
from core.state_manager import maintenance_admin
from tests.trace_delta import TraceAttributionError, describe_trace, trace_delta


def _cap(purpose, artifact=CANONICAL_ARTIFACT, writer="core.state_manager",
         issued_at=0.0):
    return MaintenanceCapability(purpose=purpose, artifact=artifact,
                                writer=writer, issued_at=issued_at)


# ── arity: 0, 1, N ───────────────────────────────────────────────────────────

def test_delta_of_zero_events_is_empty():
    assert trace_delta((), ()) == []


def test_delta_of_one_event():
    before = (_cap("a"),)
    after = before + (_cap("b"),)
    assert [c.purpose for c in trace_delta(before, after)] == ["b"]


def test_delta_of_n_events_preserves_order():
    """N events must all be returned, in order: not a [-1] peek, not a set."""
    before = tuple(_cap(f"old-{i}") for i in range(5))
    emitted = tuple(_cap(f"new-{i}") for i in range(7))
    delta = trace_delta(before, before + emitted)
    assert len(delta) == 7
    assert [c.purpose for c in delta] == [f"new-{i}" for i in range(7)]


def test_delta_on_a_long_history_reports_only_the_new_tail():
    before = tuple(_cap(f"old-{i}") for i in range(500))
    delta = trace_delta(before, before + (_cap("new"),))
    assert [c.purpose for c in delta] == ["new"]


# ── detection strength: extra / unexpected / missing ─────────────────────────

def test_extra_capability_is_visible_in_the_delta():
    before = ()
    after = (_cap("expected"), _cap("unexpected extra"))
    delta = trace_delta(before, after)
    assert len(delta) == 2, "an extra capability must not be hidden"


def test_unexpected_capability_is_visible_in_the_delta():
    before = ()
    delta = trace_delta(before, (_cap("someone else's event"),))
    assert delta != [], "an unexpected capability must be reported"
    assert "someone else's event" in describe_trace(delta)


def test_missing_capability_is_visible_as_an_empty_delta():
    """A capability that should have been traced and was not shows up as empty."""
    before = ()
    delta = trace_delta(before, ())
    assert delta == [], "the caller must see the absence, not assume it"


def test_diverging_history_raises_instead_of_returning_a_wrong_delta():
    before = (_cap("a"), _cap("b"))
    after = (_cap("a"), _cap("REWRITTEN"))
    with pytest.raises(TraceAttributionError) as exc:
        trace_delta(before, after)
    assert "diverged" in str(exc.value)


def test_shrinking_history_raises_instead_of_returning_a_wrong_delta():
    """Ring-buffer truncation makes relative attribution unsound; say so loudly."""
    before = tuple(_cap(f"c-{i}") for i in range(10))
    after = before[-3:]
    with pytest.raises(TraceAttributionError) as exc:
        trace_delta(before, after)
    assert "shrank" in str(exc.value)


# ── purity: the helper must not touch global state ───────────────────────────

def test_helper_does_not_mutate_its_arguments():
    before = [_cap("a")]
    after = [_cap("a"), _cap("b")]
    snapshot_before, snapshot_after = list(before), list(after)
    trace_delta(before, after)
    assert before == snapshot_before
    assert after == snapshot_after


def test_helper_does_not_reset_the_production_trace():
    set_maintenance_mode(True)
    trace_before = tuple(capability_trace())
    try:
        with maintenance_admin("helper purity"):
            pass
        trace_after = tuple(capability_trace())
        delta = trace_delta(trace_before, trace_after)
        assert len(delta) == 1, "the real trace must still record the capability"
        assert tuple(capability_trace()) == trace_after, (
            "reading the trace through the helper must not clear it"
        )
    finally:
        set_maintenance_mode(False)


# ── end-to-end against the real global trace, order-independent ─────────────

def test_relative_attribution_ignores_prior_history_on_the_real_trace():
    """The exact historical failure: a prior capability must not fail a later test."""
    set_maintenance_mode(True)
    try:
        for i in range(3):
            with maintenance_admin(f"prior-{i}"):
                pass
        trace_before = tuple(capability_trace())
        with maintenance_admin("this operation's own capability"):
            pass
        delta = trace_delta(trace_before, tuple(capability_trace()))
        assert [c.purpose for c in delta] == ["this operation's own capability"], (
            "attribution must isolate this operation from all prior history"
        )
    finally:
        set_maintenance_mode(False)
