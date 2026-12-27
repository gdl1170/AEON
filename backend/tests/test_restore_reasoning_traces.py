"""Restore must replace the persisted reasoning history, not append to it.

``restore_data`` appends every deserialized ``ReasoningTrace`` to
``reasoning_engine.traces``. With a single boot per process the in-memory list
starts empty, so the append looks harmless. In any process that restores more
than once (module test epochs, runtime reload, a second TestClient boot) the
list doubles each time (N -> 2N -> 4N) and the next persist writes the doubled
history back to state.json. This is the runaway 63 MB -> 4.3 GB growth that
stalled the full suite and OOMed it.
"""

from __future__ import annotations

from core.reasoning_engine import Inference, ReasoningTrace
from core.state_manager import get_state


def _trace(trace_id: str) -> ReasoningTrace:
    return ReasoningTrace(
        id=trace_id,
        query="che cos'è python",
        inferences=[
            Inference(
                id="inf-1",
                conclusion="Python è un linguaggio",
                reasoning_type="deductive",
                premises=["Python is a"],
                confidence=0.8,
                justification_level="plausible",
                source_ids=["n1"],
                explanation="test",
            )
        ],
        final_conclusion="Python è un linguaggio",
        overall_confidence=0.8,
        duration=0.01,
        inference_available=True,
        status="completed",
    )


def test_repeated_restore_does_not_duplicate_reasoning_traces():
    sm = get_state()
    sm.reasoning_engine.traces.clear()
    sm.reasoning_engine.traces.append(_trace("t-1"))
    sm.persist(force=True)
    assert sm.flush(30.0)

    sm.restore()
    assert [t.id for t in sm.reasoning_engine.traces] == ["t-1"]

    # second boot in the same process: the history must still be one trace
    sm.persist(force=True)
    assert sm.flush(30.0)

    sm.restore()
    assert [t.id for t in sm.reasoning_engine.traces] == ["t-1"]


def test_repeated_restore_does_not_duplicate_appended_stores():
    """load_state APPENDS several persisted lists; restore must replace them."""
    sm = get_state()
    pm = sm.procedural_memory
    pm.procedures.clear()
    pm.execution_history.clear()
    pid = pm.add_procedure(
        "restore-test",
        "procedural restore regression",
        "test",
        [{"description": "step one"}],
        tags=["test"],
        confidence=0.5,
    )
    eid = pm.record_execution(pid, True, steps_completed=1)
    assert eid
    assert len(pm.execution_history) == 1

    sm.persist(force=True)
    assert sm.flush(30.0)

    sm.restore()
    assert len(pm.execution_history) == 1

    sm.persist(force=True)
    assert sm.flush(30.0)
    sm.restore()
    assert len(pm.execution_history) == 1
    assert len(pm.procedures) == 1
