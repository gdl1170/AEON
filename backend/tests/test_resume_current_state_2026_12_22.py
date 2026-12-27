"""'AEON Resume' enters on the state AEON really has."""
import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from api.routes import _shared, snapshots


def _resume(monkeypatch, nodes):
    monkeypatch.setattr(_shared, "_sm", SimpleNamespace(
        lineage=None, knowledge_graph=SimpleNamespace(nodes=nodes)))
    monkeypatch.setattr(snapshots._registry, "active_snapshot_id", None)
    return asyncio.run(snapshots.load_snapshot(
        snapshots.LoadSnapshotRequest(snapshot_id="snap_resume")))


def test_resume_enters_on_a_state_never_born_from_a_snapshot(monkeypatch):
    out = _resume(monkeypatch, {"a": 1})
    assert out["resumed"] is True
    assert snapshots._registry.active_snapshot_id is None  # nothing was initialised


def test_resume_without_any_state_is_refused(monkeypatch):
    with pytest.raises(HTTPException) as err:
        _resume(monkeypatch, {})
    assert err.value.status_code == 400
