"""S9 — versioned capability chronology in state metadata.

_meta.capability_history records the stato t -> t+1 diff of the capability
surface at each state version, and repeated saves with an unchanged capability
set never append (blob byte-stable). Mirrors the journal-manifest principle
applied to capabilities (report §7.9).
"""
from core import persistence as p


def test_diff_capabilities_added_removed_changed_same():
    prev = {"a": '"1"', "b": '"old"'}
    cur = {"b": '"new"', "c": '"1"'}
    diff = p._diff_capabilities(prev, cur)
    assert diff["added"] == ["c"]
    assert diff["removed"] == ["a"]
    assert diff["changed"] == ["b"]
    assert diff["same"] is False

    assert p._diff_capabilities({"a": '"1"'}, {"a": '"1"'} )["same"] is True


def test_first_update_records_initialization():
    p._capability_history = []
    p._last_capability_snapshot = None
    meta = {}
    p._update_capability_history(1, 1000.0, {"kg": True, "memory": True}, meta)
    assert meta["capability_history"][0]["added"] == ["kg", "memory"]
    assert meta["capability_history"][0]["state_version"] == 1


def test_unchanged_capabilities_add_no_entry():
    p._capability_history = []
    p._last_capability_snapshot = None
    meta = {}
    p._update_capability_history(1, 1000.0, {"kg": True}, meta)
    before = len(meta["capability_history"])
    # identical surface at state 2 -> NO new entry (byte-stable blob)
    p._update_capability_history(2, 1001.0, {"kg": True}, meta)
    assert len(meta["capability_history"]) == before


def test_capability_change_appends_chrono_entry():
    p._capability_history = []
    p._last_capability_snapshot = None
    meta = {}
    p._update_capability_history(1, 1000.0, {"kg": True}, meta)
    p._update_capability_history(2, 1001.0, {"kg": True, "reasoning": True}, meta)
    hist = meta["capability_history"]
    assert hist[-1]["added"] == ["reasoning"]
    assert hist[-1]["state_version"] == 2
    assert hist[-1]["ts"] == 1001.0


def test_history_seed_roundtrip():
    p._capability_history = [{"state_version": 3, "ts": 1.0, "added": ["x"], "removed": [], "changed": []}]
    p._last_capability_snapshot = None
    data = {"_meta": {"capability_history": p._capability_history}}
    p._seed_capability_history(data)
    assert p._capability_history == [{"state_version": 3, "ts": 1.0, "added": ["x"], "removed": [], "changed": []}]
    assert p._last_capability_snapshot is None


def test_history_capped_at_max():
    p._capability_history = []
    p._last_capability_snapshot = None
    meta = {}
    for i in range(1, p._CAPABILITY_HISTORY_MAX + 5):
        p._update_capability_history(i, float(i), {"cap": f"v{i}"}, meta)
    assert len(meta["capability_history"]) == p._CAPABILITY_HISTORY_MAX
    assert meta["capability_history"][-1]["state_version"] == p._CAPABILITY_HISTORY_MAX + 4
