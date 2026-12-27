"""M6 — AD-6: snapshot semantics.

``CognitiveLineage.load_snapshot`` only activated a snapshot (set the active
id) instead of restoring cognitive state. It is renamed ``activate_snapshot``
to make the semantics explicit. ``CognitiveBootstrap.load_snapshot`` performs a
real restore and keeps its name.
"""


from core.cognitive_bootstrap import CognitiveBootstrapEngine
from core.cognitive_lineage import SnapshotLineageEngine


def test_lineage_has_activate_snapshot():
    assert hasattr(SnapshotLineageEngine, "activate_snapshot")


def test_lineage_load_snapshot_removed():
    assert not hasattr(SnapshotLineageEngine, "load_snapshot")


def test_bootstrap_keeps_load_snapshot():
    assert hasattr(CognitiveBootstrapEngine, "load_snapshot")


def test_activate_snapshot_sets_active_id():
    from core.cognitive_lineage import BirthConfig

    lineage = SnapshotLineageEngine()
    lineage.create_birth_snapshot(
        birth_config=BirthConfig(),
    )
    snap = lineage.create_snapshot(reason="test", description="AD-6 test")
    ok, activated = lineage.activate_snapshot(snap.snapshot_id)
    assert ok is True
    assert activated is not None
    assert lineage.active_snapshot_id == snap.snapshot_id


def test_activate_snapshot_missing_id():
    lineage = SnapshotLineageEngine()
    ok, snap = lineage.activate_snapshot("does-not-exist")
    assert ok is False
    assert snap is None
