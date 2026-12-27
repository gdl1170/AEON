"""The resume entry has no levels of its own: its preview says so instead of 0%."""
from core.snapshot_library import SnapshotLibrary


def test_resume_preview_is_not_a_measured_zero():
    preview = SnapshotLibrary.get_instance().get_preview("snap_resume")["preview"]
    assert preview["calibrated_at_load"] is True
    for key in ("knowledge_level_pct", "understanding_level_pct", "fitness_pct"):
        assert preview[key] is None
    assert preview["capability_profile"] == []


def test_other_templates_keep_their_declared_levels():
    lib = SnapshotLibrary.get_instance()
    other = next(e for e in lib._entries if e != "snap_resume")
    preview = lib.get_preview(other)["preview"]
    assert isinstance(preview["fitness_pct"], float)
    assert "calibrated_at_load" not in preview
