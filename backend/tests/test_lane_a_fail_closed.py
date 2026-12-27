"""Lane A fail-closed contract (epic ``lane-a-fail-closed``).

Lane A selects ``-m "not integration and not environmental"``: it therefore
selects *by absence* of the classification.  If the classification mechanism is
absent or only partially applied, the exclusion silently evaporates and the run
reports green over a strictly larger population.  These tests pin the fail-closed
contract that makes that impossible to miss.

Contract under test:

  A) Lane A with the classification applied      -> rc 0, classified items deselected
  B) Lane A with the classification absent       -> explicit failure, rc != 0
  C) Lane A with the classification partial      -> explicit failure, rc != 0
  D) Lane B / Lane C / lane-less / D (stress)    -> unchanged behaviour

No test hardcodes the size of the classified population: every expectation is
derived from ``tests/quality_matrix.json`` and from the items actually collected.
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

import pytest

BACKEND = pathlib.Path(__file__).resolve().parent.parent
LIVE_CONFTEST = BACKEND / "conftest.py"
LIVE_MATRIX = BACKEND / "tests" / "quality_matrix.json"

LANE_A = "not integration and not environmental"
GUARD_SIGNATURE = "Lane A"


# --------------------------------------------------------------------------- #
# harness
# --------------------------------------------------------------------------- #
def _hook_module():
    """Locate the live ``backend/conftest.py`` whatever name pytest gave it."""
    for mod in list(sys.modules.values()):
        f = getattr(mod, "__file__", None)
        if not f:
            continue
        try:
            if pathlib.Path(f).resolve() == LIVE_CONFTEST:
                return mod
        except OSError:
            continue
    raise AssertionError(f"{LIVE_CONFTEST} non importato in questa sessione")


def _class_cfg(markexpr=""):
    """Minimal stand-in for the pytest Config object."""

    class _Cfg:
        def getoption(self, name, default=None):
            return markexpr if name == "markexpr" else default

    return _Cfg()


class _Item:
    """Minimal stand-in for a collected pytest item."""

    def __init__(self, nodeid):
        self.nodeid = nodeid
        self.marks = []

    def add_marker(self, marker, append=True):
        self.marks.append(marker)

    def get_closest_marker(self, name):
        for m in self.marks:
            if getattr(m, "name", None) == name:
                return m
        return None


def _matrix():
    return json.loads(LIVE_MATRIX.read_text(encoding="utf-8"))


def _matrix_nodes():
    return [f["node"] for f in _matrix()["failures"]]


def _expected_marker(node):
    for f in _matrix()["failures"]:
        if f["node"] == node:
            return "environmental" if f["cat"] == "ENVIRONMENTAL" else "integration"
    raise KeyError(node)


def _collectible_matrix_nodes():
    """Matrix entries that name a real collectible test module.

    ``conftest.py`` is never collected as a test item, so an entry pointing at
    it names no collectible test.
    """
    out = []
    for n in _matrix_nodes():
        if "::" not in n or not n.startswith("tests/"):
            continue
        if pathlib.PurePath(n.split("::", 1)[0]).name.startswith("conftest"):
            continue
        out.append(n)
    return out


# --------------------------------------------------------------------------- #
# A) real role preserved: the classification is actually applied
# --------------------------------------------------------------------------- #
def test_classification_is_applied_to_every_collectible_matrix_entry():
    mod = _hook_module()
    nodes = _collectible_matrix_nodes()
    items = [_Item(n) for n in nodes]

    mod.pytest_collection_modifyitems(_class_cfg(LANE_A), items)

    for item in items:
        want = _expected_marker(item.nodeid)
        assert item.get_closest_marker(want) is not None, (
            f"{item.nodeid} non marcato come {want}"
        )


def test_classification_marker_counts_match_the_matrix():
    """Counts come from the matrix projected on the collected population."""
    mod = _hook_module()
    nodes = _collectible_matrix_nodes()
    items = [_Item(n) for n in nodes]

    mod.pytest_collection_modifyitems(_class_cfg(LANE_A), items)

    integration = sum(1 for i in items if i.get_closest_marker("integration"))
    environmental = sum(1 for i in items if i.get_closest_marker("environmental"))

    cats = [f["cat"] for f in _matrix()["failures"] if f["node"] in set(nodes)]
    assert integration == sum(1 for c in cats if c != "ENVIRONMENTAL")
    assert environmental == sum(1 for c in cats if c == "ENVIRONMENTAL")


# --------------------------------------------------------------------------- #
# B) classification absent -> explicit failure
# --------------------------------------------------------------------------- #
def test_lane_a_fails_closed_when_registry_is_unreadable(monkeypatch):
    mod = _hook_module()
    monkeypatch.setattr(mod, "_QUALITY_JSON", pathlib.Path("/nonexistent/q.json"))
    items = [_Item("tests/test_x.py::test_y"), _Item("tests/test_z.py::test_w")]

    with pytest.raises(pytest.UsageError) as exc:
        mod.pytest_collection_modifyitems(_class_cfg(LANE_A), items)

    assert GUARD_SIGNATURE in str(exc.value)


def test_lane_a_fails_closed_when_registry_is_empty_object(monkeypatch, tmp_path):
    """Valid JSON with no ``failures``: readable, but classifies nothing."""
    mod = _hook_module()
    empty = tmp_path / "quality_matrix.json"
    empty.write_text(json.dumps({"summary": {}}), encoding="utf-8")
    monkeypatch.setattr(mod, "_QUALITY_JSON", empty)
    items = [_Item("tests/test_x.py::test_y")]

    with pytest.raises(pytest.UsageError) as exc:
        mod.pytest_collection_modifyitems(_class_cfg(LANE_A), items)

    assert GUARD_SIGNATURE in str(exc.value)


# --------------------------------------------------------------------------- #
# C) classification partial -> explicit failure
# --------------------------------------------------------------------------- #
def test_lane_a_fails_closed_on_partial_classification(monkeypatch):
    """Every resolved item is classified; the guard notices when one is not."""
    mod = _hook_module()
    nodes = _collectible_matrix_nodes()
    assert len(nodes) >= 2, "serve almeno due voci per un caso parziale"
    items = [_Item(n) for n in nodes]

    reg = mod._registry()
    resolved = mod._classify(items, reg)
    assert len(resolved) == len(items), "la classificazione deve essere totale"

    # Fault injection: the marker of half of the classified items is dropped
    # after classification, exactly as a failing add_marker would leave things.
    for item, _name in resolved[: len(resolved) // 2]:
        item.marks.clear()

    with pytest.raises(pytest.UsageError) as exc:
        mod._guard_lane_a(_class_cfg(LANE_A), items, reg, resolved)

    assert GUARD_SIGNATURE in str(exc.value)


def test_lane_a_passes_when_classification_is_complete():
    mod = _hook_module()
    nodes = _collectible_matrix_nodes()
    items = [_Item(n) for n in nodes]

    reg = mod._registry()
    resolved = mod._classify(items, reg)

    assert mod._guard_lane_a(_class_cfg(LANE_A), items, reg, resolved) is None


# --------------------------------------------------------------------------- #
# D) other lanes and lane-less runs are untouched
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "markexpr",
    [
        pytest.param("integration", id="lane-B"),
        pytest.param("environmental", id="lane-C"),
        pytest.param("stress", id="lane-D-stress"),
        pytest.param("production_auth", id="production_auth"),
        pytest.param("", id="no-lane"),
    ],
)
def test_other_selections_never_trigger_the_guard(monkeypatch, markexpr):
    mod = _hook_module()
    monkeypatch.setattr(mod, "_QUALITY_JSON", pathlib.Path("/nonexistent/q.json"))
    items = [_Item("tests/test_x.py::test_y")]

    assert mod.pytest_collection_modifyitems(_class_cfg(markexpr), items) is None


def test_lane_a_recognised_from_reordered_and_parenthesised_expression():
    mod = _hook_module()
    for expr in (
        "not environmental and not integration",
        "not integration and not environmental",
        "not integration  and  not   environmental",
        "(not integration) and (not environmental)",
    ):
        assert mod._is_lane_a_selected(_class_cfg(expr)) is True, expr


def test_lane_a_not_recognised_from_positive_or_disjunctive_expressions():
    mod = _hook_module()
    for expr in ("integration", "environmental", "not integration", "core", ""):
        assert mod._is_lane_a_selected(_class_cfg(expr)) is False, expr


# --------------------------------------------------------------------------- #
# E) zero collected items is not "marker mechanism absent"
# --------------------------------------------------------------------------- #
def test_lane_a_with_zero_collected_items_does_not_raise():
    mod = _hook_module()
    assert mod.pytest_collection_modifyitems(_class_cfg(LANE_A), []) is None


def test_lane_a_subset_run_without_matrix_entries_does_not_raise(monkeypatch):
    """A legitimate subset whose items carry no matrix entry is not a fault."""
    mod = _hook_module()
    real = mod._registry()
    assert real, "il matrix reale deve essere popolato"
    items = [_Item("tests/test_never_listed.py::test_absent_from_matrix")]

    assert mod.pytest_collection_modifyitems(_class_cfg(LANE_A), items) is None
    assert items[0].marks == []


# --------------------------------------------------------------------------- #
# E8) a matrix entry that names no collectible test is not a fault
# --------------------------------------------------------------------------- #
def test_non_collectible_matrix_entry_is_not_an_error(monkeypatch):
    mod = _hook_module()
    nodes = _matrix_nodes()
    non_collectible = [n for n in nodes if n not in set(_collectible_matrix_nodes())]
    assert non_collectible, "il matrix reale deve contenere almeno una voce non raccoglibile"

    monkeypatch.setattr(
        mod,
        "_registry",
        lambda: {n: {"cat": "ENVIRONMENTAL"} for n in non_collectible},
    )
    items = [_Item("tests/test_x.py::test_y")]

    assert mod.pytest_collection_modifyitems(_class_cfg(LANE_A), items) is None


# --------------------------------------------------------------------------- #
# real command, end to end
# --------------------------------------------------------------------------- #
def _write_plugin(tmp_path, name, source):
    (tmp_path / f"{name}.py").write_text(textwrap_dedent(source), encoding="utf-8")
    return str(tmp_path)


def textwrap_dedent(src):
    import textwrap

    return textwrap.dedent(src)


def _run(cmd, extra_path=None):
    env = dict(**__import__("os").environ)
    env["PYTHONPATH"] = (
        f"{extra_path}{':' if extra_path else ''}{env.get('PYTHONPATH', '')}"
    ).rstrip(":")
    proc = subprocess.run(
        cmd, cwd=BACKEND, capture_output=True, text=True, env=env, timeout=1200
    )
    return proc


_BASE = [
    sys.executable,
    "-m",
    "pytest",
    "tests/",
    "--collect-only",
    "-q",
    "--no-header",
    "-p",
    "no:randomly",
    "-p",
    "no:cacheprovider",
]

_ABSENT_PLUGIN = '''
    import pathlib, sys

    def _target():
        for m in list(sys.modules.values()):
            f = getattr(m, "__file__", None)
            if not f:
                continue
            p = pathlib.Path(f).resolve()
            if p.name == "conftest.py" and p.parent.name == "backend":
                return m
        return None

    def pytest_collection(session):
        m = _target()
        assert m is not None, "backend/conftest.py non importato"
        m._QUALITY_JSON = pathlib.Path("/nonexistent/quality_matrix.json")
'''

_PARTIAL_PLUGIN = '''
    import pathlib, sys
    import pytest

    def _target():
        for m in list(sys.modules.values()):
            f = getattr(m, "__file__", None)
            if not f:
                continue
            p = pathlib.Path(f).resolve()
            if p.name == "conftest.py" and p.parent.name == "backend":
                return m
        return None

    def pytest_collection(session):
        m = _target()
        assert m is not None, "backend/conftest.py non importato"
        prefix = {prefix!r}
        _orig = pytest.Item.add_marker

        def patched(self, marker, append=True):
            if getattr(self, "nodeid", "").startswith(prefix):
                return None
            return _orig(self, marker, append=append)

        pytest.Item.add_marker = patched
'''


def _collected(proc):
    m = re.search(r"(\d+)/(\d+) tests collected \((\d+) deselected\)", proc.stdout)
    assert m, proc.stdout[-2000:] + proc.stderr[-2000:]
    return tuple(int(g) for g in m.groups())


def test_real_command_lane_a_with_classification_is_green_and_deselects():
    proc = _run(_BASE + ["-m", LANE_A])
    assert proc.returncode == 0, proc.stdout[-3000:]
    selected, total, deselected = _collected(proc)
    assert deselected == len(_collectible_matrix_nodes())
    assert selected + deselected == total


def test_real_command_lane_a_fails_closed_when_classification_absent(tmp_path):
    path = _write_plugin(tmp_path, "lane_absent", _ABSENT_PLUGIN)
    proc = _run(_BASE + ["-m", LANE_A, "-p", "lane_absent"], extra_path=path)

    assert proc.returncode != 0, "Lane A silenziosamente allargata: " + proc.stdout[-2000:]
    assert GUARD_SIGNATURE in proc.stdout + proc.stderr


def _busiest_matrix_module():
    """A module that owns several collectible matrix entries.

    Blocking its ``add_marker`` leaves the rest classified, which is a genuine
    partial classification rather than a total loss.
    """
    counts = {}
    for n in _collectible_matrix_nodes():
        counts[n.split("::", 1)[0]] = counts.get(n.split("::", 1)[0], 0) + 1
    best = max(counts, key=counts.get)
    assert 0 < counts[best] < len(_collectible_matrix_nodes())
    return best


def test_real_command_lane_a_fails_closed_on_partial_classification(tmp_path):
    prefix = _busiest_matrix_module()
    path = _write_plugin(
        tmp_path, "lane_partial", _PARTIAL_PLUGIN.format(prefix=prefix)
    )
    proc = _run(_BASE + ["-m", LANE_A, "-p", "lane_partial"], extra_path=path)

    assert proc.returncode != 0, "classificazione parziale non rilevata"
    assert GUARD_SIGNATURE in proc.stdout + proc.stderr


def test_real_command_lane_b_without_classification_keeps_rc5(tmp_path):
    path = _write_plugin(tmp_path, "lane_absent_b", _ABSENT_PLUGIN)
    proc = _run(_BASE + ["-m", "integration", "-p", "lane_absent_b"], extra_path=path)

    assert proc.returncode == 5, proc.stdout[-2000:]


def test_real_command_lane_c_without_classification_keeps_rc5(tmp_path):
    path = _write_plugin(tmp_path, "lane_absent_c", _ABSENT_PLUGIN)
    proc = _run(_BASE + ["-m", "environmental", "-p", "lane_absent_c"], extra_path=path)

    assert proc.returncode == 5, proc.stdout[-2000:]


def test_real_command_lane_d_is_unaffected(tmp_path):
    path = _write_plugin(tmp_path, "lane_absent_d", _ABSENT_PLUGIN)
    proc = _run(_BASE + ["-m", "stress", "-p", "lane_absent_d"], extra_path=path)

    assert proc.returncode in (0, 5), proc.stdout[-2000:]
    assert GUARD_SIGNATURE not in proc.stdout + proc.stderr
