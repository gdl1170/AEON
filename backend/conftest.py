"""AEON test-lane hook: applies ``integration``/``environmental`` marks so the
three quality lanes are selectable with ``-m``. This file is infrastructure
only — it never modifies or patches test behaviour.

Lanes:
  - A  ``-m "not integration and not environmental"``  deterministic core
  - B  ``-m integration``          state/order/behavioral-contract cluster
  - C  ``-m environmental``        real repo/network/canonical

The mark registry mirrors `tests/quality_matrix.json` per entry `cat`
(ENVIRONMENTAL -> environmental; every other category, today OPEN -> integration).
That `cat -> marker` mapping is the single operational authority; the per-entry
`lane` field is presentation-only and read by no code.

Lane A is fail-closed. Unlike B and C it is not a positive marker selection: an
item carrying no lane marker satisfies it. So if the classification is missing
or only partly applied, Lane A silently absorbs the excluded population and
reports green over a larger set than it declares. When Lane A is selected, the
hook therefore verifies that every item the matrix classifies actually carries
its marker, and refuses to return a green run otherwise.
"""
from __future__ import annotations

import pathlib

_ROOT = pathlib.Path(__file__).parent
_QUALITY_JSON = _ROOT / "tests" / "quality_matrix.json"

_LANE_MARKERS = ("integration", "environmental")
_GUARD = "Lane A fail-closed guard:"


def _registry() -> dict:
    import json
    try:
        data = json.loads(_QUALITY_JSON.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    out = {}
    for f in data.get("failures", []):
        out[f["node"]] = f
    return out


def _is_lane_a_selected(config) -> bool:
    """True when the mark expression selects items *by absence* of both markers.

    The expression is read through pytest's own ``markexpr`` option rather than
    from ``sys.argv``, and matched structurally (both lane markers negated, no
    disjunction) so quoting, spacing, ordering and parenthesisation of the
    declared Lane A expression do not defeat the guard.
    """
    markexpr = config.getoption("markexpr", "") or ""
    normalized = " ".join(str(markexpr).split())
    if not normalized:
        return False
    if " or " in normalized:
        return False
    return all(f"not {m}" in normalized for m in _LANE_MARKERS)


def _marker_name(rec) -> str:
    return "environmental" if rec["cat"] == "ENVIRONMENTAL" else "integration"


def _lookup(reg: dict, nodeid: str):
    rec = reg.get(nodeid)
    if rec is None:
        # nodeid may be relative to tests/ root in some invocations
        rec = reg.get("tests/" + nodeid)
    return rec


def _classify(items, reg: dict):
    """Mark every collected item the matrix classifies; return (item, marker)."""
    import pytest
    resolved = []
    for item in items:
        rec = _lookup(reg, item.nodeid)
        if rec is None:
            continue
        name = _marker_name(rec)
        item.add_marker(getattr(pytest.mark, name))
        resolved.append((item, name))
    return resolved


def _guard_lane_a(config, items, reg: dict, resolved) -> None:
    """Refuse a green Lane A run unless the classification is verified complete.

    Three conditions are kept apart on purpose:

    - nothing collected: pytest's own "no tests ran" already says so, and it is
      not evidence of a missing classification;
    - a registry that yielded no entry at all: nothing can be verified, so Lane A
      cannot be reported green;
    - resolved items that do not actually carry their marker: the classification
      is incomplete and Lane A would absorb them.

    A registry whose entries simply do not intersect the collected population is
    a legitimate subset run, not a fault.
    """
    import pytest
    if not items or not _is_lane_a_selected(config):
        return None
    if not reg and not resolved:
        raise pytest.UsageError(
            f"{_GUARD} the classification produced 0 entries, so the collected "
            f"population cannot be verified. Lane A selects by absence of "
            f"{' and '.join(_LANE_MARKERS)}; refusing to report it green."
        )
    unclassified = [i.nodeid for i, n in resolved if i.get_closest_marker(n) is None]
    if unclassified:
        raise pytest.UsageError(
            f"{_GUARD} classification incomplete: {len(unclassified)} of "
            f"{len(resolved)} classified items carry no lane marker "
            f"(first: {unclassified[0]}); Lane A would absorb them silently."
        )
    return None


def pytest_collection_modifyitems(config, items):  # pragma: no cover - pytest hook
    reg = _registry()
    resolved = _classify(items, reg) if reg else []
    _guard_lane_a(config, items, reg, resolved)
