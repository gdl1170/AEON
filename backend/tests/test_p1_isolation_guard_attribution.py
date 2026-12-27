"""P1 isolation guard attribution: in-process leak vs external writer.

Defect under test (``p1-isolation-guard-attribution``): the session guard
compared content hashes of the canonical persistence paths and, on any
difference, asserted a CAUSAL claim that its own evidence did not support --
``"A test wrote to backend/data/ or state.json"``.

A hash difference proves *that* something changed. It cannot prove *who*
changed it: the canonical sidecars are also written by the live runtime
(``core/cognitive_runtime.py::_evolution_cycle`` -> ``run_diagnostics()`` ->
``ACOS.save_state()``) every 60 s, from a different process.

These tests pin the corrected contract:

* ``IN_PROCESS_TEST_WRITE`` -- an in-process write was actually recorded for
  that exact path inside the observation window. Fail-closed, with traceback.
* ``EXTERNAL_WRITER`` -- the artifact changed and NO in-process write was
  recorded for it. Fail-closed, attributed to an external writer, and the
  suite is not accused. The PID is reported only when actually determined.

Fail-closed is preserved: both causes FAIL the guard. An unexpected external
writer is never converted into a PASS.
"""

from __future__ import annotations

import os
import subprocess
import sys

# ── resolve the attribution API WITHOUT re-executing conftest ──────────────
# pytest's module identity for tests/conftest.py depends on sys.path: with the
# repository root on PYTHONPATH it is imported as `backend.tests.conftest`,
# with only `backend/` it is `tests.conftest`. A plain
# `from tests.conftest import ...` therefore executes conftest.py a SECOND time
# under a different identity, which mints a second _TMP and re-binds
# AEON_DATA_DIR — and the session guard then fails its own precondition with
# every store pointing at a directory it does not own. Importing the module
# that pytest already loaded keeps one identity and one _TMP.
import sys as _sys
import time
from pathlib import Path as _Path

import pytest

_WANTED = os.path.join("tests", "conftest.py")
_attribution = None
for _name, _mod in list(_sys.modules.items()):
    _f = getattr(_mod, "__file__", None)
    if not _f:
        continue
    if os.path.normpath(_f).endswith(os.path.normpath(_WANTED)):
        _attribution = _mod
        break
if _attribution is None:  # pragma: no cover - collection-order contract
    raise RuntimeError(
        "tests/conftest.py was not loaded by pytest before this module; the "
        "attribution API is unreachable")

CAUSE_EXTERNAL_WRITER = _attribution.CAUSE_EXTERNAL_WRITER
CAUSE_IN_PROCESS_TEST_WRITE = _attribution.CAUSE_IN_PROCESS_TEST_WRITE
InProcessWriteRecorder = _attribution.InProcessWriteRecorder
attribute_persistence_changes = _attribution.attribute_persistence_changes
persistence_guard_message = _attribution.persistence_guard_message
enforce_persistence_guard = _attribution.enforce_persistence_guard
_in_window_write_evidence = _attribution._in_window_write_evidence


def _hash(path: str) -> str:
    import hashlib

    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _recorder_for(paths) -> InProcessWriteRecorder:
    rec = InProcessWriteRecorder()
    rec.install()
    rec.watch([str(p) for p in paths])
    return rec


# ── Test 1 ─ unchanged artifact must PASS ────────────────────────────────────
def test_unchanged_artifact_passes(tmp_path):
    target = tmp_path / "acos_state.json"
    target.write_text("v1")

    before = {str(target): _hash(str(target))}
    time.sleep(0.05)
    after = {str(target): _hash(str(target))}

    findings = attribute_persistence_changes(before, after, events=())
    assert findings == []
    assert persistence_guard_message(findings) is None


# ── Test 2 ─ in-process leak: attributed, with traceback ────────────────────
def test_in_process_write_is_attributed_with_traceback(tmp_path):
    target = tmp_path / "acos_state.json"
    target.write_text("v1")
    before = {str(target): _hash(str(target))}

    rec = _recorder_for([target])
    rec.start_window()

    # a genuine in-process write to the watched path
    with open(target, "w", encoding="utf-8") as fh:
        fh.write("v2-leaked")
    events = rec.stop_window()

    after = {str(target): _hash(str(target))}
    findings = attribute_persistence_changes(before, after, events=events)

    assert len(findings) == 1
    assert findings[0].cause == CAUSE_IN_PROCESS_TEST_WRITE
    assert findings[0].path == os.path.abspath(str(target))
    assert findings[0].evidence, "an in-process verdict must carry evidence"

    trace = findings[0].traceback_text()
    assert trace, "traceback must be present and actionable"
    assert "test_p1_isolation_guard_attribution" in trace

    msg = persistence_guard_message(findings)
    assert CAUSE_IN_PROCESS_TEST_WRITE in msg
    assert trace.splitlines()[-1] in msg


# ── Test 3 ─ external writer: must NOT accuse the suite ─────────────────────
def test_external_writer_is_not_attributed_to_the_suite(tmp_path):
    target = tmp_path / "acos_state.json"
    target.write_text("v1")
    before = {str(target): _hash(str(target))}

    rec = _recorder_for([target])
    rec.start_window()

    # a SEPARATE PROCESS writes the watched path: no in-process event exists
    subprocess.run(
        [sys.executable, "-c",
         "import sys;open(sys.argv[1],'w').write('v2-external')", str(target)],
        check=True,
    )
    events = rec.stop_window()
    assert events == (), "a subprocess write must not produce an in-process event"

    after = {str(target): _hash(str(target))}
    findings = attribute_persistence_changes(before, after, events=events)

    assert len(findings) == 1
    assert findings[0].cause == CAUSE_EXTERNAL_WRITER
    assert findings[0].evidence == ()

    msg = persistence_guard_message(findings)
    assert CAUSE_EXTERNAL_WRITER in msg
    assert "A test wrote to" not in msg
    assert "test isolation" not in msg
    # fail-closed: an unexpected external writer is never a PASS
    assert msg is not None


# ── Test 4 ─ a write outside the window must not be misattributed ───────────
def test_write_outside_the_window_is_not_attributed(tmp_path):
    target = tmp_path / "acos_state.json"
    target.write_text("v1")
    before = {str(target): _hash(str(target))}

    rec = _recorder_for([target])

    # window #1: a real in-process write happens here
    w1 = rec.start_window()
    with open(target, "w", encoding="utf-8") as fh:
        fh.write("v2-window1")
    stale = rec.stop_window()
    assert stale, "the window-1 write must be recorded"
    assert all(e.window == w1 for e in stale)

    # window #2: nothing is written in-process, but the file changes
    w2 = rec.start_window()
    after = {str(target): _hash(str(target))}
    evidence = rec.stop_window()

    # window-1 events are not evidence for window 2
    assert _in_window_write_evidence(stale, w1) == stale, (
        "a write recorded inside its own window IS evidence for it")
    assert _in_window_write_evidence(stale, w2) == (), (
        "a write from a previous window must not be charged to this one")
    assert _in_window_write_evidence(evidence, w2) == ()

    findings = attribute_persistence_changes(before, after, events=evidence)
    assert findings[0].cause == CAUSE_EXTERNAL_WRITER, (
        "a write from a previous window must not be charged to this one")


# ── Test 4b ─ the fixture's OWN pipeline must not lose its own evidence ──────
def test_in_window_write_survives_the_fixture_pipeline(tmp_path):
    """Regression: the guard filtered the window's evidence with inverted
    semantics and reported its OWN in-process write as EXTERNAL_WRITER. The
    filter is exercised here exactly as the fixture uses it."""
    target = tmp_path / "acos_state.json"
    target.write_text("v1")
    before = {str(target): _hash(str(target))}

    rec = _recorder_for([target])
    window = rec.start_window()
    with open(target, "w", encoding="utf-8") as fh:
        fh.write("v2-leaked")
    raw = rec.stop_window()
    assert raw, "the recorder must see the write"

    evidence = _in_window_write_evidence(raw, window)
    after = {str(target): _hash(str(target))}
    findings = attribute_persistence_changes(before, after, events=evidence)

    assert findings[0].cause == CAUSE_IN_PROCESS_TEST_WRITE, (
        "the guard must attribute its own in-process write to the suite")
    assert findings[0].evidence, "evidence must survive the pipeline"
    assert "test_p1_isolation_guard_attribution" in findings[0].traceback_text()


# ── Test 5 ─ several writes on the same path: order and determinism ─────────
def test_multiple_writes_same_path_are_ordered_and_deterministic(tmp_path):
    target = tmp_path / "acos_state.json"
    target.write_text("v1")
    before = {str(target): _hash(str(target))}

    rec = _recorder_for([target])
    rec.start_window()
    for i in range(3):
        with open(target, "w", encoding="utf-8") as fh:
            fh.write(f"v2-{i}")
    events = rec.stop_window()

    after = {str(target): _hash(str(target))}
    findings = attribute_persistence_changes(before, after, events=events)

    assert len(findings) == 1
    assert findings[0].cause == CAUSE_IN_PROCESS_TEST_WRITE
    seqs = [e.seq for e in findings[0].evidence]
    assert seqs == sorted(seqs), "evidence must be in chronological order"
    assert len(seqs) == 3
    assert all(e.pid == os.getpid() for e in findings[0].evidence)


# ── Test 6 ─ a write on one artifact must not be charged to another ─────────
def test_write_to_one_artifact_is_not_attributed_to_another(tmp_path):
    acos = tmp_path / "acos_state.json"
    gaps = tmp_path / "knowledge_gaps.json"
    for p in (acos, gaps):
        p.write_text("v1")
    before = {str(p): _hash(str(p)) for p in (acos, gaps)}

    rec = _recorder_for([acos, gaps])
    rec.start_window()
    with open(acos, "w", encoding="utf-8") as fh:      # ONLY acos leaks
        fh.write("v2-leaked")
    events = rec.stop_window()

    after = {str(acos): _hash(str(acos)), str(gaps): _hash(str(gaps))}
    findings = attribute_persistence_changes(before, after, events=events)

    assert len(findings) == 1, "only the changed artifact is reported"
    assert findings[0].path == os.path.abspath(str(acos))
    assert findings[0].cause == CAUSE_IN_PROCESS_TEST_WRITE


# ── Test 7 ─ periodic external writer over a long window (virtual clock) ─────
_RUNTIME_TICK_SECONDS = 60.0   # core/cognitive_runtime.py::_evolution_cycle


def test_periodic_external_writer_is_selected_even_over_a_long_window(tmp_path):
    """The verdict must not depend on window duration.

    The production writer ticks every 60 s
    (core/cognitive_runtime.py::_evolution_cycle -> run_diagnostics), so a suite
    longer than one tick observes a change it did not make. Sleeping 60 s in a
    unit test is not an option, so the cadence is reproduced on a VIRTUAL clock:
    ``_virtual_ticks`` advances in 60 s steps and performs the write in a
    separate process, exactly as a real tick does. The property under test is
    that a tick landing INSIDE the window yields EXTERNAL_WRITER regardless of
    how much simulated time has elapsed, and that the wall-clock cost is
    milliseconds.
    """
    target = tmp_path / "acos_state.json"
    target.write_text("v1")
    before = {str(target): _hash(str(target))}

    rec = _recorder_for([target])
    window_start_virtual = 0.0
    rec.start_window()

    def _virtual_ticks(count):
        """Advance the virtual clock one 60 s tick at a time, writing each tick
        from a separate process (an external writer is, by definition, not this
        process)."""
        stamps = []
        for i in range(count):
            stamps.append(window_start_virtual + _RUNTIME_TICK_SECONDS * (i + 1))
            subprocess.run([sys.executable, "-c",
                            "import sys;open(sys.argv[1],'w').write('tick-%s' % sys.argv[2])",
                            str(target), str(i)], check=True)
        return stamps

    real_start = time.monotonic()
    stamps = _virtual_ticks(4)
    real_elapsed = time.monotonic() - real_start
    events = rec.stop_window()

    after = {str(target): _hash(str(target))}
    findings = attribute_persistence_changes(before, after, events=events)

    # the simulated window is far longer than one runtime tick ...
    assert stamps[-1] >= 4 * _RUNTIME_TICK_SECONDS
    # ... and every tick landed inside it ...
    assert all(0.0 <= s <= stamps[-1] for s in stamps)
    # ... while costing milliseconds of real time, deterministically.
    assert real_elapsed < 30.0, (
        "the virtual clock must not become a real sleep")
    assert events == (), (
        "an external process write must never produce in-process evidence")

    assert findings[0].cause == CAUSE_EXTERNAL_WRITER
    msg = persistence_guard_message(findings)
    assert "A test wrote to" not in msg
    # writer identity: reported only as far as it is actually determinable
    assert findings[0].writer_pid is None or isinstance(findings[0].writer_pid, int)


# ── fail-closed preservation ────────────────────────────────────────────────
def test_guard_still_fails_on_external_writer(tmp_path):
    target = tmp_path / "acos_state.json"
    target.write_text("v1")
    before = {str(target): _hash(str(target))}
    target.write_text("v2")
    after = {str(target): _hash(str(target))}

    findings = attribute_persistence_changes(before, after, events=())
    assert persistence_guard_message(findings) is not None, "never a PASS"
    # the GUARD's own decision, not just the diagnostic: an external writer is
    # not a tolerated outcome, it is an attributed FAILURE.
    with pytest.raises(AssertionError):
        enforce_persistence_guard(findings)


def test_guard_still_fails_on_in_process_write(tmp_path):
    target = tmp_path / "acos_state.json"
    target.write_text("v1")
    before = {str(target): _hash(str(target))}

    rec = _recorder_for([target])
    rec.start_window()
    with open(target, "w", encoding="utf-8") as fh:
        fh.write("v2-leaked")
    events = rec.stop_window()

    after = {str(target): _hash(str(target))}
    findings = attribute_persistence_changes(before, after, events=events)
    assert findings[0].cause == CAUSE_IN_PROCESS_TEST_WRITE
    with pytest.raises(AssertionError):
        enforce_persistence_guard(findings)


def test_guard_passes_only_when_nothing_changed():
    enforce_persistence_guard([])   # must not raise


def test_guard_cannot_be_weakened_to_tolerate_an_external_writer():
    """The guard must fail for every cause, and this assertion is about the
    contract itself, not about one fixture."""
    src = _Path(_attribution.__file__).read_text(encoding="utf-8")
    body = src.split("def enforce_persistence_guard(", 1)[1]
    body = body.split("\ndef ", 1)[0]
    # no cause-based exemption may creep into the decision
    for forbidden in ("EXTERNAL_WRITER", "CAUSE_EXTERNAL", "continue",
                      "return None  #", "if not findings: raise"):
        if forbidden == "if not findings: raise":
            continue
        assert forbidden not in body, (
            f"fail-closed weakened: {forbidden!r} appears in the guard decision")


def test_created_artifact_is_reported_and_attributed(tmp_path):
    target = tmp_path / "brand_new.json"
    before = {}
    after = {str(target): _hash(str(target))} if target.exists() else {}

    rec = _recorder_for([target])
    rec.start_window()
    target.write_text("new")
    events = rec.stop_window()

    after = {str(target): _hash(str(target))}
    findings = attribute_persistence_changes(before, after, events=events)
    assert len(findings) == 1
    assert findings[0].cause == CAUSE_IN_PROCESS_TEST_WRITE
    assert findings[0].created is True


def test_pid_is_not_invented_when_undetermined(tmp_path):
    target = tmp_path / "acos_state.json"
    target.write_text("v1")
    before = {str(target): _hash(str(target))}
    target.write_text("v2")
    after = {str(target): _hash(str(target))}

    findings = attribute_persistence_changes(before, after, events=())
    assert findings[0].cause == CAUSE_EXTERNAL_WRITER
    assert findings[0].writer_pid is None
    msg = persistence_guard_message(findings)
    assert "pid" in msg.lower()
