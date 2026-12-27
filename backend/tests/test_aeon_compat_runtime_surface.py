"""aeon_compat pins the aeon_core surface that backend/core really uses.

Since 2026-11-06 ``core/formal_protocol.py`` runs the aeon_core protocol on
every question: ``CognitiveRuntime().process_experience(Experience(raw_input=...))``
and reads ``PhaseResults.phase1..phase30`` and ``phase3.action``/``warnings``.
The S8 guard pinned only import_engine and ethics, so a divergence in that
part of the other tree would not fail any surface test
(ADR docs/plans/aeon_core_double_stack_adr_2026-12-05.md, §2.2).
"""
import core.aeon_compat as compat


def test_runtime_surface_is_reported_and_resolves():
    report = compat.surface_report()
    assert "runtime" in report
    rt = report["runtime"]
    assert rt["module_available"] is True
    for name in ("CognitiveRuntime", "Experience", "PhaseResults", "Phase3Output"):
        assert rt[name] is not None, name
    assert report["complete"] is True, report["missing"]


def test_runtime_surface_checks_the_members_formal_protocol_reads():
    rt = compat.resolve_runtime()
    assert callable(getattr(rt["CognitiveRuntime"], "process_experience", None))
    fields = rt["PhaseResults"].__dataclass_fields__
    assert all(f"phase{i}" in fields for i in range(1, 31))
    p3 = rt["Phase3Output"].__dataclass_fields__
    assert "action" in p3 and "warnings" in p3
    assert "raw_input" in rt["Experience"].__dataclass_fields__


def test_a_missing_runtime_member_makes_the_report_incomplete(monkeypatch):
    real = compat._try_import

    def without_runtime(path):
        if path == "aeon_core.runtime.cognitive_runtime":
            return None
        return real(path)

    monkeypatch.setattr(compat, "_try_import", without_runtime)
    report = compat.surface_report()
    assert report["complete"] is False
    assert any("runtime" in m or "CognitiveRuntime" in m for m in report["missing"])


def test_a_renamed_phase_field_makes_the_report_incomplete(monkeypatch):
    from aeon_core.protocol import protocol_phases

    fields = dict(protocol_phases.PhaseResults.__dataclass_fields__)
    fields.pop("phase30")
    monkeypatch.setattr(protocol_phases.PhaseResults, "__dataclass_fields__", fields)
    report = compat.surface_report()
    assert report["complete"] is False
    assert any("phase30" in m for m in report["missing"])
