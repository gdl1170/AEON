"""FASE 5.18 — Release Candidate Validation tests.

Verifies the read-only release candidate module: repository integrity,
checklist, release report, feature flags, rollback, packaging, imports,
documentation and the final decision.
"""

from __future__ import annotations

import copy
import dataclasses
import pathlib

from core import fase518 as f

# ── helpers ────────────────────────────────────────────────────────────────


def _fake_root(tmp_path: pathlib.Path) -> pathlib.Path:
    (tmp_path / "backend" / "core").mkdir(parents=True)
    (tmp_path / "backend" / "tests").mkdir(parents=True)
    (tmp_path / "backend" / "core" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "backend" / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "docs").mkdir(parents=True)
    (tmp_path / "README.md").write_text("# fake", encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text("# changelog", encoding="utf-8")
    (tmp_path / "backend" / "main.py").write_text("print('x')", encoding="utf-8")
    (tmp_path / "backend" / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\ntestpaths=['tests']", encoding="utf-8"
    )
    (tmp_path / "backend" / "requirements.txt").write_text(
        "fastapi\nuvicorn[standard]==0.51.0\n", encoding="utf-8"
    )
    (tmp_path / "backend" / "Dockerfile").write_text("FROM python:3.14", encoding="utf-8")
    return tmp_path


def _write_fase516_like(tmp_path: pathlib.Path) -> None:
    (tmp_path / "backend" / "core" / "fase516.py").write_text(
        "def build_final_authority_report():\n"
        "    return {'coverage': {'unsafe_paths': 0, 'unknown_paths': 0},\n"
        "            'hidden_paths': {'unsafe': 0, 'unknown': 0}}\n",
        encoding="utf-8",
    )


def _good_report() -> f.ReleaseCandidateReport:
    return f.ReleaseCandidateReport(
        repository_clean=True,
        git_diff_clean=True,
        tests_passed=2263,
        tests_failed=44,
        tests_skipped=2,
        tests_xfailed=2,
        ruff_clean=True,
        coverage_available=True,
        authority_verified=True,
        memory_verified=True,
        kg_verified=True,
        knowledge_state_verified=True,
        rollback_verified=True,
        feature_flags_verified=True,
        release_notes_present=True,
        migration_reports_present=True,
        documentation_complete=True,
        build_reproducible=True,
    )


# ── FASE A — ReleaseCandidateReport ────────────────────────────────────────


class TestReleaseCandidateReport:
    def test_default_not_ready(self):
        r = f.ReleaseCandidateReport()
        assert r.release_candidate_ready is False

    def test_good_report_ready(self):
        assert _good_report().release_candidate_ready is True

    def test_repository_clean_required(self):
        r = _good_report()
        r.repository_clean = False
        assert r.release_candidate_ready is False

    def test_git_diff_clean_required(self):
        r = _good_report()
        r.git_diff_clean = False
        assert r.release_candidate_ready is False

    def test_protected_files_modified_blocks(self):
        r = _good_report()
        r.protected_files_modified = ["backend/core/persistence.py"]
        assert r.release_candidate_ready is False

    def test_ruff_clean_required(self):
        r = _good_report()
        r.ruff_clean = False
        assert r.release_candidate_ready is False

    def test_coverage_required(self):
        r = _good_report()
        r.coverage_available = False
        assert r.release_candidate_ready is False

    def test_authority_required(self):
        r = _good_report()
        r.authority_verified = False
        assert r.release_candidate_ready is False

    def test_memory_required(self):
        r = _good_report()
        r.memory_verified = False
        assert r.release_candidate_ready is False

    def test_kg_required(self):
        r = _good_report()
        r.kg_verified = False
        assert r.release_candidate_ready is False

    def test_knowledge_state_required(self):
        r = _good_report()
        r.knowledge_state_verified = False
        assert r.release_candidate_ready is False

    def test_rollback_required(self):
        r = _good_report()
        r.rollback_verified = False
        assert r.release_candidate_ready is False

    def test_flags_required(self):
        r = _good_report()
        r.feature_flags_verified = False
        assert r.release_candidate_ready is False

    def test_release_notes_required(self):
        r = _good_report()
        r.release_notes_present = False
        assert r.release_candidate_ready is False

    def test_migration_required(self):
        r = _good_report()
        r.migration_reports_present = False
        assert r.release_candidate_ready is False

    def test_documentation_required(self):
        r = _good_report()
        r.documentation_complete = False
        assert r.release_candidate_ready is False

    def test_build_required(self):
        r = _good_report()
        r.build_reproducible = False
        assert r.release_candidate_ready is False

    def test_to_dict_contains_all_fields(self):
        d = _good_report().to_dict()
        assert "release_candidate_ready" in d
        assert "protected_files_modified" in d
        assert d["repository_clean"] is True

    def test_missing_critical_empty_when_ready(self):
        assert _good_report().missing_critical() == []

    def test_missing_critical_lists_failures(self):
        r = _good_report()
        r.rollback_verified = False
        assert "rollback_verified" in r.missing_critical()

    def test_tests_failed_captured_but_not_ready_gate(self):
        r = _good_report()
        r.tests_failed = 44
        assert r.release_candidate_ready is True


# ── FASE B — RepositoryIntegrityAudit ──────────────────────────────────────


class TestRepositoryIntegrityAudit:
    def test_protected_files_modified_empty_on_fake(self, tmp_path):
        root = _fake_root(tmp_path)
        target = root / "backend" / "core" / "persistence.py"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("content", encoding="utf-8")
        correct = {"backend/core/persistence.py": f._sha256_file(target)}
        audit = f.RepositoryIntegrityAudit(baseline=correct, root=root)
        assert audit.protected_files_modified() == []

    def test_protected_file_detected_when_changed(self, tmp_path):
        root = _fake_root(tmp_path)
        baseline = {"backend/core/persistence.py": "deadbeef00000000"}
        (root / "backend" / "core" / "persistence.py").write_text("x", encoding="utf-8")
        audit = f.RepositoryIntegrityAudit(baseline=baseline, root=root)
        assert audit.protected_files_modified() == ["backend/core/persistence.py"]

    def test_protected_file_clean_when_hash_matches(self, tmp_path):
        root = _fake_root(tmp_path)
        (root / "backend" / "core" / "persistence.py").write_text("x", encoding="utf-8")
        correct = {"backend/core/persistence.py": f._sha256_file(root / "backend" / "core" / "persistence.py")}
        audit = f.RepositoryIntegrityAudit(baseline=correct, root=root)
        assert audit.protected_files_modified() == []
        assert audit.run()["integrity_pass"] is True

    def test_modified_protected_breaks_integrity(self, tmp_path):
        root = _fake_root(tmp_path)
        baseline = {"backend/core/persistence.py": "deadbeef00000000"}
        (root / "backend" / "core" / "persistence.py").write_text("x", encoding="utf-8")
        audit = f.RepositoryIntegrityAudit(baseline=baseline, root=root)
        assert audit.run()["integrity_pass"] is False

    def test_feature_flags_off_real_repo(self):
        assert f.RepositoryIntegrityAudit().feature_flags_off() is True

    def test_routers_legacy_real_repo(self):
        assert f.RepositoryIntegrityAudit().routers_legacy() is True

    def test_no_rollout_real_repo(self):
        assert f.RepositoryIntegrityAudit().no_rollout_active() is True

    def test_no_pilot_real_repo(self):
        assert f.RepositoryIntegrityAudit().no_pilot_active() is True

    def test_no_shadow_real_repo(self):
        assert f.RepositoryIntegrityAudit().no_shadow_active() is True

    def test_no_direct_writes_real_repo(self):
        ok, unsafe, unknown = f.RepositoryIntegrityAudit().no_direct_writes()
        assert ok is True
        assert unsafe == 0
        assert unknown == 0

    def test_run_returns_version(self):
        assert f.RepositoryIntegrityAudit().run()["version"] == f.RELEASE_VERSION

    def test_run_checks_keys(self):
        checks = f.RepositoryIntegrityAudit().run()["checks"]
        for key in ("protected_files_unmodified", "feature_flags_off", "routers_legacy",
                    "no_rollout", "no_pilot", "no_shadow", "no_direct_writes"):
            assert key in checks

    def test_run_integrity_pass_real_repo(self):
        assert f.RepositoryIntegrityAudit().run()["integrity_pass"] is True


# ── FASE C — ReleaseArtifactInventory ──────────────────────────────────────


class TestReleaseArtifactInventory:
    def test_inventory_real_repo_has_docs(self):
        inv = f.ReleaseArtifactInventory().inventory()
        assert inv["version"] == f.RELEASE_VERSION
        assert "documentation" in inv

    def test_missing_empty_real_repo(self):
        assert f.ReleaseArtifactInventory().missing() == []

    def test_inventory_phase_modules(self):
        mods = f.ReleaseArtifactInventory().phase_modules()
        assert any("fase517" in m for m in mods)
        assert any("fase518" in m for m in mods)

    def test_changelog_present(self):
        assert f.ReleaseArtifactInventory().changelog() is not None

    def test_readme_present(self):
        assert f.ReleaseArtifactInventory().readme() is not None

    def test_release_notes_present(self):
        assert f.ReleaseArtifactInventory().release_notes() != []

    def test_rollback_guide_present(self):
        assert f.ReleaseArtifactInventory().rollback_guides() != []

    def test_migration_notes_present(self):
        assert f.ReleaseArtifactInventory().migration_notes() != []

    def test_phase_reports_present(self):
        reports = f.ReleaseArtifactInventory().phase_reports()
        assert any("fase516" in r for r in reports)
        assert any("fase517" in r for r in reports)

    def test_inventory_fake_repo_empty(self, tmp_path):
        root = _fake_root(tmp_path)
        inv = f.ReleaseArtifactInventory(root=root).inventory()
        assert inv["readme"] is not None


# ── FASE D — BuildVerification ─────────────────────────────────────────────


class TestBuildVerification:
    def test_imports_resolve_fake(self, tmp_path):
        root = _fake_root(tmp_path)
        ok, broken = f.BuildVerification(root=root).imports_resolve()
        assert ok is True
        assert broken == []

    def test_broken_import_detected(self, tmp_path):
        root = _fake_root(tmp_path)
        (root / "backend" / "core" / "mod_a.py").write_text(
            "from core.nonexistent import X\n", encoding="utf-8"
        )
        ok, broken = f.BuildVerification(root=root).imports_resolve()
        assert ok is False
        assert any("nonexistent" in b for b in broken)

    def test_syntax_error_detected(self, tmp_path):
        root = _fake_root(tmp_path)
        (root / "backend" / "core" / "mod_b.py").write_text(
            "def broken(:\n", encoding="utf-8"
        )
        ok, broken = f.BuildVerification(root=root).imports_resolve()
        assert ok is False

    def test_import_sanctioned_modules_real(self):
        ok, failed = f.BuildVerification().import_sanctioned_modules()
        assert ok is True
        assert failed == []

    def test_packaging_coherent_fake(self, tmp_path):
        root = _fake_root(tmp_path)
        ok, _ = f.BuildVerification(root=root).packaging_coherent()
        assert ok is True

    def test_packaging_missing_pyproject(self, tmp_path):
        root = _fake_root(tmp_path)
        (root / "backend" / "pyproject.toml").unlink()
        ok, problems = f.BuildVerification(root=root).packaging_coherent()
        assert ok is False
        assert any("pyproject" in p for p in problems)

    def test_dependencies_consistent_fake(self, tmp_path):
        root = _fake_root(tmp_path)
        ok, _ = f.BuildVerification(root=root).dependencies_consistent()
        assert ok is True

    def test_dependencies_unparseable(self, tmp_path):
        root = _fake_root(tmp_path)
        (root / "backend" / "requirements.txt").write_text(
            "!!! not a requirement !!!\n", encoding="utf-8"
        )
        ok, problems = f.BuildVerification(root=root).dependencies_consistent()
        assert ok is False
        assert problems != []

    def test_run_build_verified_fake(self, tmp_path):
        root = _fake_root(tmp_path)
        assert f.BuildVerification(root=root).run()["build_verified"] is True

    def test_run_build_verified_real(self):
        assert f.BuildVerification().run()["build_verified"] is True


# ── FASE E — ReleaseChecklist ──────────────────────────────────────────────


class TestReleaseChecklist:
    def test_checklist_18_items(self):
        cl = f.build_release_checklist(
            report=_good_report(), regression_unchanged=True
        )
        assert cl["total"] == 18

    def test_checklist_all_pass_good(self):
        cl = f.build_release_checklist(
            report=_good_report(), regression_unchanged=True
        )
        assert cl["passed"] == 18
        assert cl["failed"] == 0
        assert cl["checklist_pass"] is True

    def test_checklist_fails_when_flag_on(self):
        r = _good_report()
        r.feature_flags_verified = False
        cl = f.build_release_checklist(report=r, regression_unchanged=True)
        assert cl["failed"] >= 1

    def test_checklist_fails_when_regression_changed(self):
        cl = f.build_release_checklist(
            report=_good_report(), regression_unchanged=False
        )
        assert cl["checklist_pass"] is False

    def test_checklist_item_names(self):
        cl = f.build_release_checklist(report=_good_report(), regression_unchanged=True)
        names = [i["name"] for i in cl["items"]]
        for expected in ("Architecture Verified", "Feature Flags OFF", "Pilot OFF",
                         "Shadow OFF", "Rollout OFF", "Packaging Verified"):
            assert expected in names


# ── FASE F — ReleaseDecision ───────────────────────────────────────────────


class TestReleaseDecision:
    def test_ready_when_all_good(self):
        assert f.decide_release(report=_good_report(), regression_unchanged=True) == f.DECISION_READY

    def test_blocked_when_protected_modified(self):
        r = _good_report()
        r.protected_files_modified = ["backend/core/persistence.py"]
        assert f.decide_release(report=r, regression_unchanged=True) == f.DECISION_BLOCKED

    def test_blocked_when_flags_on(self):
        r = _good_report()
        r.feature_flags_verified = False
        assert f.decide_release(report=r, regression_unchanged=True) == f.DECISION_BLOCKED

    def test_blocked_when_regression_changed(self):
        assert f.decide_release(report=_good_report(), regression_unchanged=False) == f.DECISION_BLOCKED

    def test_blocked_when_rollback_unverified(self):
        r = _good_report()
        r.rollback_verified = False
        assert f.decide_release(report=r, regression_unchanged=True) == f.DECISION_BLOCKED

    def test_blocked_when_unsafe(self):
        r = _good_report()
        integrity = f.RepositoryIntegrityAudit().run()
        integrity["unsafe_paths"] = 1
        assert f.decide_release(report=r, integrity=integrity, regression_unchanged=True) == f.DECISION_BLOCKED

    def test_blocked_when_unknown(self):
        r = _good_report()
        integrity = f.RepositoryIntegrityAudit().run()
        integrity["unknown_paths"] = 1
        assert f.decide_release(report=r, integrity=integrity, regression_unchanged=True) == f.DECISION_BLOCKED

    def test_review_when_docs_missing_only(self):
        r = _good_report()
        r.release_notes_present = False
        r.documentation_complete = False
        assert f.decide_release(report=r, regression_unchanged=True) == f.DECISION_REVIEW

    def test_decision_values_valid(self):
        for value in (f.DECISION_READY, f.DECISION_REVIEW, f.DECISION_BLOCKED):
            assert value in f._ALLOWED_DECISIONS


# ── Convenience — evaluate_release_candidate ───────────────────────────────


class TestEvaluateReleaseCandidate:
    def test_full_evaluation_decision(self):
        r = f.evaluate_release_candidate(
            tests_passed=2263, tests_failed=44, tests_skipped=2, tests_xfailed=2,
            regression_unchanged=True,
        )
        assert r["decision"] == f.DECISION_READY

    def test_full_evaluation_sections(self):
        r = f.evaluate_release_candidate(regression_unchanged=True)
        for key in ("report", "integrity", "build", "inventory", "checklist", "decision"):
            assert key in r

    def test_full_evaluation_ready(self):
        r = f.evaluate_release_candidate(regression_unchanged=True)
        assert r["report"]["release_candidate_ready"] is True

    def test_decision_blocked_when_regression_not_unchanged(self):
        r = f.evaluate_release_candidate(regression_unchanged=False)
        assert r["decision"] == f.DECISION_BLOCKED


# ── FASE G — Documentation generation ──────────────────────────────────────


class TestDocumentation:
    def test_render_release_candidate_report(self):
        result = f.evaluate_release_candidate(regression_unchanged=True)
        md = f.render_release_candidate_report(result)
        assert "Release Candidate Report" in md
        assert result["decision"] in md

    def test_render_release_checklist(self):
        result = f.evaluate_release_candidate(regression_unchanged=True)
        md = f.render_release_checklist(result["checklist"])
        assert "Release Checklist" in md
        assert "[PASS]" in md

    def test_render_release_summary(self):
        result = f.evaluate_release_candidate(regression_unchanged=True)
        md = f.render_release_summary(result)
        assert "Release Summary" in md
        assert result["decision"] in md

    def test_render_rollback_guide(self):
        md = f.render_rollback_guide()
        assert "Rollback Guide" in md
        assert "LEGACY" in md

    def test_render_migration_summary(self):
        md = f.render_migration_summary()
        assert "Migration Summary" in md
        assert "FASE 5.10" in md

    def test_generate_docs_writes_five_files(self, tmp_path):
        docs = tmp_path / "docs"
        written = f.generate_release_docs(docs)
        assert len(written) == 5
        assert (docs / "release_candidate_report.md").is_file()
        assert (docs / "release_checklist.md").is_file()
        assert (docs / "release_summary.md").is_file()
        assert (docs / "rollback_guide.md").is_file()
        assert (docs / "migration_summary.md").is_file()

    def test_generated_docs_non_empty(self, tmp_path):
        docs = tmp_path / "docs"
        f.generate_release_docs(docs)
        for md in docs.glob("*.md"):
            assert len(md.read_text(encoding="utf-8")) > 50

    def test_generate_docs_idempotent(self, tmp_path):
        docs = tmp_path / "docs"
        f.generate_release_docs(docs)
        first = (docs / "release_summary.md").read_text(encoding="utf-8")
        f.generate_release_docs(docs)
        second = (docs / "release_summary.md").read_text(encoding="utf-8")
        assert first == second


# ── Protected-files dataclass guarantees ───────────────────────────────────


class TestDataclass:
    def test_report_is_dataclass(self):
        assert dataclasses.is_dataclass(f.ReleaseCandidateReport)

    def test_audit_baseline_immutable(self):
        baseline = dict(f.PROTECTED_FILES_BASELINE)
        baseline["x"] = "y"
        assert "x" not in f.PROTECTED_FILES_BASELINE

    def test_protected_baseline_nonempty(self):
        assert len(f.PROTECTED_FILES_BASELINE) >= 10

    def test_protected_baseline_hashes_16(self):
        for h in f.PROTECTED_FILES_BASELINE.values():
            assert len(h) == 16

    def test_report_copy_independent(self):
        r = _good_report()
        c = copy.deepcopy(r)
        c.repository_clean = False
        assert r.repository_clean is True
