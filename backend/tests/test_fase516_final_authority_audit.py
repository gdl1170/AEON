"""FASE 5.16 — Knowledge Authority Final Verification & Hidden Path Audit tests.

Verification-only phase: scans the whole backend to prove no hidden write path
can bypass the official knowledge chain:

    Document / Source → CandidateStore → ValidationPipeline →
    KnowledgeAcquisitionEngine → Knowledge Graph (verified) → KnowledgeState →
    Memory Consolidation

Under test:

  * RepositoryAuthorityScanner — finds every known path, classifies it
    (AUTHORIZED / LEGACY_ALLOWED / FALSE_POSITIVE) and flags any undocumented
    write as UNSAFE (hidden path).
  * KnowledgeAuthorityCoverageReport — coverage_percent, chain completeness,
    no side effects.
  * HiddenAuthorityDetector — helpers, wrappers, aliases, indirect imports,
    monkey patches, forgotten adapters, duplicate functions.
  * FinalAuthorityGate — LEGACY default, VERIFIED only with 0 unsafe / 0
    unknown / chains complete, BLOCKED otherwise.
  * KnowledgeAuthorityMetrics — counters.
  * KnowledgeAuthorityAuditLog — append-only, hash only (never document or
    memory content).
  * Final decision — READY_FOR_CUTOVER only with full proof.
"""
from __future__ import annotations

import pathlib

from core import fase516 as f

# ── helpers ────────────────────────────────────────────────────────────────


def _finding_in(findings, *, file_suffix, operation=None, level=None):
    return [
        x for x in findings
        if x.file.endswith(file_suffix)
        and (operation is None or x.operation == operation)
        and (level is None or x.authority_level == level)
    ]


def _write(root: pathlib.Path, name: str, content: str) -> pathlib.Path:
    target = root / name
    target.write_text(content, encoding="utf-8")
    return root


# ═════════════════════════════════════════════════════════════════════════════
# 5.16.A — Scanner: finds all known paths
# ═════════════════════════════════════════════════════════════════════════════

def test_scanner_finds_safe_add_node():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/graph_ingestion.py",
                       operation=f.FAMILY_KG_NODE)
    assert hits, "safe_add_node not found"


def test_scanner_finds_safe_add_edge():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/graph_ingestion.py",
                       operation=f.FAMILY_KG_EDGE)
    assert hits, "safe_add_edge not found"


def test_scanner_finds_safe_add_fact():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/graph_ingestion.py",
                       operation=f.FAMILY_KG_FACT)
    assert hits, "safe_add_fact not found"


def test_scanner_finds_kacf_kg_write():
    findings = f.RepositoryAuthorityScanner().scan()
    assert _finding_in(findings, file_suffix="core/kacf_engine.py",
                       operation=f.FAMILY_KG_EDGE)


def test_scanner_finds_consolidated_add_in_evolutionary_memory():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/evolutionary_memory.py",
                       operation=f.FAMILY_MEMORY_CONSOLIDATED)
    assert hits, "memory.consolidated.add not found"


def test_scanner_finds_consolidated_add_in_web_ingestion():
    findings = f.RepositoryAuthorityScanner().scan()
    assert _finding_in(findings, file_suffix="core/web_ingestion.py",
                       operation=f.FAMILY_MEMORY_CONSOLIDATED)


def test_scanner_finds_promote_to_consolidated():
    findings = f.RepositoryAuthorityScanner().scan()
    assert _finding_in(findings, file_suffix="core/evolutionary_memory.py",
                       operation=f.FAMILY_EXPLICIT_PROMOTION)


def test_scanner_does_not_invent_main_promote_path():
    findings = f.RepositoryAuthorityScanner().scan()
    assert not _finding_in(findings, file_suffix="main.py",
                           operation=f.FAMILY_EXPLICIT_PROMOTION)


def test_scanner_finds_knowledgeitem_constructor():
    findings = f.RepositoryAuthorityScanner().scan()
    assert _finding_in(findings, file_suffix="core/evolutionary_memory.py",
                       operation=f.FAMILY_KNOWLEDGEITEM_CTOR)


def test_scanner_finds_verified_flag():
    findings = f.RepositoryAuthorityScanner().scan()
    assert _finding_in(findings, file_suffix="core/evolutionary_memory.py",
                       operation=f.FAMILY_VERIFIED_FLAG)


def test_scanner_finds_verified_confidence_promotion():
    findings = f.RepositoryAuthorityScanner().scan()
    assert _finding_in(findings, file_suffix="core/web_ingestion.py",
                       operation=f.FAMILY_VERIFIED_CONFIDENCE)


def test_scanner_finds_confidence_promotion():
    findings = f.RepositoryAuthorityScanner().scan()
    assert _finding_in(findings, file_suffix="core/cognitive_memory_controller.py",
                       operation=f.FAMILY_CONFIDENCE_PROMOTION)


def test_scanner_finds_consolidation_call():
    findings = f.RepositoryAuthorityScanner().scan()
    assert _finding_in(findings, file_suffix="core/knowledge_acquisition_engine.py",
                       operation=f.FAMILY_CONSOLIDATION_CALL)


def test_scanner_finds_consolidated_flag():
    findings = f.RepositoryAuthorityScanner().scan()
    assert _finding_in(findings, file_suffix="core/conversation_learning.py",
                       operation=f.FAMILY_CONSOLIDATED_FLAG)


def test_scanner_scans_whole_backend():
    scanner = f.RepositoryAuthorityScanner()
    scanner.scan()
    assert len(scanner.files_scanned) > 300


def test_finding_fields_present():
    scanner = f.RepositoryAuthorityScanner()
    scanner.scan()
    finding = scanner.findings()[0]
    d = finding.to_dict()
    for key in ("file", "line", "component", "operation", "authority_level", "pattern"):
        assert key in d


def test_finding_component_is_module_stem():
    findings = f.RepositoryAuthorityScanner().scan()
    kacf = [x for x in findings if x.file.endswith("core/kacf_engine.py")]
    assert kacf and all(x.component == "kacf_engine" for x in kacf)


# ═════════════════════════════════════════════════════════════════════════════
# 5.16.A — Scanner: classifications
# ═════════════════════════════════════════════════════════════════════════════

def test_graph_ingestion_is_authorized():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/graph_ingestion.py")
    assert hits and all(x.authority_level == f.CLASS_AUTHORIZED for x in hits)


def test_kae_is_authorized():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/knowledge_acquisition_engine.py")
    assert hits and all(x.authority_level == f.CLASS_AUTHORIZED for x in hits)


def test_kg_authority_router_is_authorized():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/kg_authority_router.py")
    assert hits and all(x.authority_level == f.CLASS_AUTHORIZED for x in hits)


def test_cognitive_memory_router_is_authorized():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/cognitive_memory_router.py",
                       operation=f.FAMILY_MEMORY_CONSOLIDATED)
    assert hits and any(x.authority_level == f.CLASS_AUTHORIZED for x in hits)


def test_file_knowledge_router_is_authorized():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/file_knowledge_router.py",
                       operation=f.FAMILY_MEMORY_CONSOLIDATED)
    assert hits and all(x.authority_level == f.CLASS_AUTHORIZED for x in hits)


def test_memory_promotion_router_is_authorized():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/memory_promotion_router.py")
    assert hits and all(x.authority_level == f.CLASS_AUTHORIZED for x in hits)


def test_fase_audit_modules_are_authorized():
    findings = f.RepositoryAuthorityScanner().scan()
    for module in ("fase510.py", "fase514.py", "fase515.py", "fase516.py"):
        hits = _finding_in(findings, file_suffix=f"core/{module}")
        assert hits and all(x.authority_level == f.CLASS_AUTHORIZED for x in hits)


def test_main_has_no_unclassified_authority_findings():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="main.py")
    assert not hits


def test_web_ingestion_is_legacy_allowed():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/web_ingestion.py")
    assert hits and all(x.authority_level == f.CLASS_LEGACY_ALLOWED for x in hits)


def test_routes_file_removed_no_longer_a_legacy_entry():
    # api/routes.py was dead code (shadowed by the api/routes/ package) and has
    # been removed to eliminate the ~4600-line duplication with
    # api/_routes_legacy.py. The authority scanner must therefore NOT report
    # it as LEGACY_ALLOWED anymore.
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="api/routes.py")
    assert hits == []


def test_legacy_routes_file_removed_no_longer_a_legacy_entry():
    # api/_routes_legacy.py was removed on 2026-12-05: all 251 of its
    # operations were served by modular routers registered before it.
    findings = f.RepositoryAuthorityScanner().scan()
    assert _finding_in(findings, file_suffix="api/_routes_legacy.py") == []
    assert "backend/api/_routes_legacy.py" not in f._LEGACY_FILES


def test_cognitive_memory_controller_is_legacy_allowed():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/cognitive_memory_controller.py")
    assert hits and all(
        x.authority_level in (f.CLASS_LEGACY_ALLOWED, f.CLASS_FALSE_POSITIVE)
        for x in hits)
    assert any(x.authority_level == f.CLASS_LEGACY_ALLOWED for x in hits)


def test_conversation_learning_is_legacy_allowed():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/conversation_learning.py")
    assert hits and all(x.authority_level == f.CLASS_LEGACY_ALLOWED for x in hits)


def test_evolutionary_memory_is_legacy_allowed():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/evolutionary_memory.py",
                       operation=f.FAMILY_MEMORY_CONSOLIDATED)
    assert hits and all(x.authority_level == f.CLASS_LEGACY_ALLOWED for x in hits)


def test_kacf_engine_is_legacy_allowed():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/kacf_engine.py")
    assert hits and all(
        x.authority_level in (f.CLASS_LEGACY_ALLOWED, f.CLASS_FALSE_POSITIVE)
        for x in hits)
    assert any(x.authority_level == f.CLASS_LEGACY_ALLOWED for x in hits)


def test_concept_learning_engine_is_legacy_allowed():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/concept_learning_engine.py")
    assert hits and all(x.authority_level == f.CLASS_LEGACY_ALLOWED for x in hits)


def test_file_import_integration_has_no_direct_kg_write():
    """file_import_integration routes knowledge via the KAE candidate store:
    no safe_add_* / consolidated.add / KnowledgeItem / promote_* direct
    writes may remain (INV-11 candidate-store admission)."""
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/file_import_integration.py")
    assert not hits, f"hidden write path: {hits}"
    unsafe = [x for x in findings
              if x.file.endswith("core/file_import_integration.py")
              and x.authority_level == f.CLASS_UNSAFE]
    assert not unsafe


def test_error_evaluator_confidence_is_false_positive():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/error_evaluator.py",
                       operation=f.FAMILY_CONFIDENCE_PROMOTION)
    assert hits and all(x.authority_level == f.CLASS_FALSE_POSITIVE for x in hits)


def test_reasoning_memory_verified_is_false_positive():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/reasoning_memory.py",
                       operation=f.FAMILY_VERIFIED_FLAG)
    assert hits and all(x.authority_level == f.CLASS_FALSE_POSITIVE for x in hits)


def test_cognitive_response_engine_confidence_is_false_positive():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/cognitive_response_engine.py",
                       operation=f.FAMILY_CONFIDENCE_PROMOTION)
    assert hits and all(x.authority_level == f.CLASS_FALSE_POSITIVE for x in hits)


def test_definition_line_is_false_positive():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/evolutionary_memory.py",
                       operation=f.FAMILY_CONSOLIDATION_CALL)
    assert any(x.authority_level == f.CLASS_FALSE_POSITIVE for x in hits)


def test_docstring_line_is_false_positive(tmp_path):
    _write(tmp_path, "doc_sim.py", '"""\nmemory.consolidated.add(item)\n"""\n')
    scanner = f.RepositoryAuthorityScanner()
    findings = scanner.scan((str(tmp_path),))
    assert findings
    assert all(x.authority_level == f.CLASS_FALSE_POSITIVE for x in findings)


def test_persistence_knowledgeitem_is_false_positive():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/persistence.py",
                       operation=f.FAMILY_KNOWLEDGEITEM_CTOR)
    assert hits and all(x.authority_level == f.CLASS_FALSE_POSITIVE for x in hits)


def test_knowledge_validation_knowledgeitem_is_false_positive():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/knowledge_validation.py",
                       operation=f.FAMILY_KNOWLEDGEITEM_CTOR)
    assert hits and all(x.authority_level == f.CLASS_FALSE_POSITIVE for x in hits)


def test_memory_tiers_knowledgeitem_is_false_positive():
    findings = f.RepositoryAuthorityScanner().scan()
    hits = _finding_in(findings, file_suffix="core/adaptive/memory_tiers.py",
                       operation=f.FAMILY_KNOWLEDGEITEM_CTOR)
    assert hits and all(x.authority_level == f.CLASS_FALSE_POSITIVE for x in hits)


def test_real_repository_has_zero_unsafe_paths():
    findings = f.RepositoryAuthorityScanner().scan()
    assert not [x for x in findings if x.authority_level == f.CLASS_UNSAFE]


def test_real_repository_has_zero_unknown_paths():
    findings = f.RepositoryAuthorityScanner().scan()
    assert not [x for x in findings if x.authority_level == f.CLASS_UNKNOWN]


# ═════════════════════════════════════════════════════════════════════════════
# 5.16.A — Scanner: hidden / fixture classification
# ═════════════════════════════════════════════════════════════════════════════

def test_scanner_flags_undocumented_memory_write(tmp_path):
    _write(tmp_path, "hidden_bypass_sim.py",
           "def ingest():\n    memory.consolidated.add(item)\n")
    scanner = f.RepositoryAuthorityScanner()
    findings = scanner.scan((str(tmp_path),))
    assert findings
    assert all(x.authority_level == f.CLASS_UNSAFE for x in findings)
    assert findings[0].operation == f.FAMILY_MEMORY_CONSOLIDATED


def test_scanner_flags_undocumented_kg_write(tmp_path):
    _write(tmp_path, "hidden_kg_sim.py",
           "def ingest():\n    safe_add_node(kg, label)\n")
    scanner = f.RepositoryAuthorityScanner()
    findings = scanner.scan((str(tmp_path),))
    assert any(x.authority_level == f.CLASS_UNSAFE for x in findings)


def test_scanner_flags_undocumented_promotion(tmp_path):
    _write(tmp_path, "hidden_promote_sim.py",
           "def ingest():\n    memory.promote_to_consolidated(item.id)\n")
    scanner = f.RepositoryAuthorityScanner()
    findings = scanner.scan((str(tmp_path),))
    assert any(x.authority_level == f.CLASS_UNSAFE for x in findings)


def test_scanner_flags_undocumented_knowledgeitem(tmp_path):
    _write(tmp_path, "hidden_item_sim.py",
           "def ingest():\n    item = KnowledgeItem(id='x')\n")
    scanner = f.RepositoryAuthorityScanner()
    findings = scanner.scan((str(tmp_path),))
    assert any(x.authority_level == f.CLASS_UNSAFE for x in findings)


def test_scanner_unknown_for_ambiguous_signal(tmp_path):
    _write(tmp_path, "ambiguous_conf_sim.py", "if confidence > 0.6:\n    pass\n")
    scanner = f.RepositoryAuthorityScanner()
    findings = scanner.scan((str(tmp_path),))
    assert any(x.authority_level == f.CLASS_UNKNOWN for x in findings)


def test_scanner_excludes_test_files(tmp_path):
    _write(tmp_path, "test_hidden_bypass.py",
           "def ingest():\n    memory.consolidated.add(item)\n")
    scanner = f.RepositoryAuthorityScanner()
    scanner.scan((str(tmp_path),))
    assert scanner.files_scanned == []


def test_scanner_tolerates_missing_root(tmp_path):
    scanner = f.RepositoryAuthorityScanner()
    scanner.scan((str(tmp_path) + "_does_not_exist",))
    assert scanner.files_scanned == []


def test_scanner_no_findings_for_empty_file(tmp_path):
    _write(tmp_path, "empty_sim.py", "# nothing here\n")
    scanner = f.RepositoryAuthorityScanner()
    findings = scanner.scan((str(tmp_path),))
    assert findings == []


# ═════════════════════════════════════════════════════════════════════════════
# 5.16.B — Coverage report
# ═════════════════════════════════════════════════════════════════════════════

def test_coverage_report_fields():
    report = f.build_knowledge_authority_coverage_report()
    for key in ("repository_files_scanned", "authority_findings", "authorized_paths",
                "legacy_paths", "unsafe_paths", "unknown_paths", "false_positive_paths",
                "coverage_percent", "knowledge_chain_complete", "memory_chain_complete",
                "kg_chain_complete"):
        assert hasattr(report, key)


def test_coverage_report_files_scanned_positive():
    report = f.build_knowledge_authority_coverage_report()
    assert report.repository_files_scanned > 300


def test_coverage_report_counts_sum_to_findings():
    report = f.build_knowledge_authority_coverage_report()
    total = (report.authorized_paths + report.legacy_paths + report.unsafe_paths
             + report.unknown_paths + report.false_positive_paths)
    assert total == report.authority_findings


def test_coverage_report_full_coverage_on_real_repo():
    report = f.build_knowledge_authority_coverage_report()
    assert report.coverage_percent == 100.0


def test_coverage_report_zero_unsafe():
    report = f.build_knowledge_authority_coverage_report()
    assert report.unsafe_paths == 0


def test_coverage_report_zero_unknown():
    report = f.build_knowledge_authority_coverage_report()
    assert report.unknown_paths == 0


def test_coverage_report_knowledge_chain_complete():
    assert f.build_knowledge_authority_coverage_report().knowledge_chain_complete


def test_coverage_report_memory_chain_complete():
    assert f.build_knowledge_authority_coverage_report().memory_chain_complete


def test_coverage_report_kg_chain_complete():
    assert f.build_knowledge_authority_coverage_report().kg_chain_complete


def test_coverage_report_to_dict():
    report = f.build_knowledge_authority_coverage_report()
    d = report.to_dict()
    assert d["pipeline_version"] == f.PIPELINE_VERSION
    assert d["coverage_percent"] == 100.0


def test_coverage_report_build_from_explicit_findings():
    scanner = f.RepositoryAuthorityScanner()
    findings = scanner.scan()
    report = f.KnowledgeAuthorityCoverageReport.build(scanner=scanner, findings=findings)
    assert report.authority_findings == len(findings)


# ═════════════════════════════════════════════════════════════════════════════
# 5.16.C — Hidden path detector
# ═════════════════════════════════════════════════════════════════════════════

def test_hidden_detector_real_repo_no_suspicious():
    hidden = f.HiddenAuthorityDetector().scan()
    assert not [h for h in hidden if h.authority_level == f.CLASS_UNSAFE]


def test_hidden_detector_real_repo_no_unknown():
    hidden = f.HiddenAuthorityDetector().scan()
    assert not [h for h in hidden if h.authority_level == f.CLASS_UNKNOWN]


def test_hidden_detector_real_repo_has_benign_findings():
    hidden = f.HiddenAuthorityDetector().scan()
    assert hidden
    assert all(h.authority_level == f.CLASS_FALSE_POSITIVE for h in hidden)


def test_hidden_detector_dynamic_write(tmp_path):
    _write(tmp_path, "dyn_write_sim.py",
           "store = getattr(memory, 'consolidated').add(item)\n")
    hidden = f.HiddenAuthorityDetector().scan((str(tmp_path),))
    hits = [h for h in hidden if h.kind == f.KIND_DYNAMIC_WRITE]
    assert hits and all(h.authority_level == f.CLASS_UNSAFE for h in hits)


def test_hidden_detector_monkey_patch(tmp_path):
    _write(tmp_path, "monkey_sim.py",
           "monkeypatch.setattr(memory, 'consolidated', fake_store)\n")
    hidden = f.HiddenAuthorityDetector().scan((str(tmp_path),))
    hits = [h for h in hidden if h.kind == f.KIND_MONKEY_PATCH]
    assert hits and all(h.authority_level == f.CLASS_UNSAFE for h in hits)


def test_hidden_detector_exec_eval(tmp_path):
    _write(tmp_path, "eval_sim.py", "eval('memory.consolidated.add(item)')\n")
    hidden = f.HiddenAuthorityDetector().scan((str(tmp_path),))
    hits = [h for h in hidden if h.kind == f.KIND_EXEC_EVAL]
    assert hits and all(h.authority_level == f.CLASS_UNSAFE for h in hits)


def test_hidden_detector_dynamic_dispatch(tmp_path):
    _write(tmp_path, "dispatch_sim.py", "globals()['store'].add(item)\n")
    hidden = f.HiddenAuthorityDetector().scan((str(tmp_path),))
    hits = [h for h in hidden if h.kind == f.KIND_DYNAMIC_DISPATCH]
    assert hits and all(h.authority_level == f.CLASS_UNSAFE for h in hits)


def test_hidden_detector_wrapper_alias_unknown(tmp_path):
    _write(tmp_path, "wrapper_sim.py", "def _bypass_helper():\n    pass\n")
    hidden = f.HiddenAuthorityDetector().scan((str(tmp_path),))
    hits = [h for h in hidden if h.kind == f.KIND_WRAPPER_ALIAS]
    assert hits and all(h.authority_level == f.CLASS_UNKNOWN for h in hits)


def test_hidden_detector_indirect_import_known_file_is_benign():
    hidden = f.HiddenAuthorityDetector().scan()
    hits = [h for h in hidden if h.kind == f.KIND_INDIRECT_IMPORT]
    assert hits
    assert all(h.authority_level == f.CLASS_FALSE_POSITIVE for h in hits)


def test_hidden_detector_duplicate_function(tmp_path):
    content = (
        "def promote_to_consolidated(self, item_id):\n"
        "    pass\n"
        "def promote_to_consolidated(self, item_id):\n"
        "    pass\n"
    )
    _write(tmp_path, "dup_sim.py", content)
    hidden = f.HiddenAuthorityDetector().scan((str(tmp_path),))
    dups = [h for h in hidden if h.kind == f.KIND_DUPLICATE_FUNCTION]
    assert dups and all(h.authority_level == f.CLASS_UNSAFE for h in dups)


def test_hidden_detector_no_false_duplicate_across_classes():
    content = (
        "class A:\n"
        "    def add(self):\n"
        "        pass\n"
        "class B:\n"
        "    def add(self):\n"
        "        pass\n"
    )
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        _write(pathlib.Path(tmp), "classes_sim.py", content)
        hidden = f.HiddenAuthorityDetector().scan((tmp,))
        assert not [h for h in hidden if h.kind == f.KIND_DUPLICATE_FUNCTION]


def test_hidden_detector_read_only(tmp_path):
    _write(tmp_path, "ro_sim.py", "def x():\n    pass\n")
    before = {p.name: p.read_text() for p in tmp_path.iterdir() if p.suffix == ".py"}
    f.HiddenAuthorityDetector().scan((str(tmp_path),))
    after = {p.name: p.read_text() for p in tmp_path.iterdir() if p.suffix == ".py"}
    assert before == after


# ═════════════════════════════════════════════════════════════════════════════
# 5.16.D — Final authority gate
# ═════════════════════════════════════════════════════════════════════════════

def test_gate_default_is_legacy():
    gate = f.FinalAuthorityGate()
    assert gate.mode == f.MODE_LEGACY
    assert not gate.readiness()["verified"]


def test_gate_request_legacy():
    gate = f.FinalAuthorityGate()
    assert gate.request(f.MODE_LEGACY) == f.MODE_LEGACY


def test_gate_refuses_request_verified():
    gate = f.FinalAuthorityGate()
    assert gate.request(f.MODE_VERIFIED) == f.MODE_LEGACY
    assert gate.mode == f.MODE_LEGACY


def test_gate_refuses_request_blocked():
    gate = f.FinalAuthorityGate()
    assert gate.request(f.MODE_BLOCKED) == f.MODE_LEGACY
    assert gate.mode == f.MODE_LEGACY


def test_gate_verified_when_clean():
    gate = f.FinalAuthorityGate()
    mode = gate.evaluate(
        unsafe_paths=0, unknown_paths=0,
        knowledge_chain_complete=True, memory_chain_complete=True,
        kg_chain_complete=True,
    )
    assert mode == f.MODE_VERIFIED
    assert gate.blocking_reasons == []
    assert gate.readiness()["verified"]


def test_gate_blocked_with_unsafe_paths():
    gate = f.FinalAuthorityGate()
    mode = gate.evaluate(unsafe_paths=1, unknown_paths=0,
                         knowledge_chain_complete=True, memory_chain_complete=True,
                         kg_chain_complete=True)
    assert mode == f.MODE_BLOCKED
    assert "unsafe_paths_present" in gate.blocking_reasons


def test_gate_blocked_with_unknown_paths():
    gate = f.FinalAuthorityGate()
    mode = gate.evaluate(unsafe_paths=0, unknown_paths=1,
                         knowledge_chain_complete=True, memory_chain_complete=True,
                         kg_chain_complete=True)
    assert mode == f.MODE_BLOCKED
    assert "unknown_paths_present" in gate.blocking_reasons


def test_gate_blocked_with_incomplete_knowledge_chain():
    gate = f.FinalAuthorityGate()
    mode = gate.evaluate(unsafe_paths=0, unknown_paths=0,
                         knowledge_chain_complete=False, memory_chain_complete=True,
                         kg_chain_complete=True)
    assert mode == f.MODE_BLOCKED
    assert "knowledge_chain_incomplete" in gate.blocking_reasons


def test_gate_blocked_with_incomplete_memory_chain():
    gate = f.FinalAuthorityGate()
    mode = gate.evaluate(unsafe_paths=0, unknown_paths=0,
                         knowledge_chain_complete=True, memory_chain_complete=False,
                         kg_chain_complete=True)
    assert mode == f.MODE_BLOCKED
    assert "memory_chain_incomplete" in gate.blocking_reasons


def test_gate_blocked_with_incomplete_kg_chain():
    gate = f.FinalAuthorityGate()
    mode = gate.evaluate(unsafe_paths=0, unknown_paths=0,
                         knowledge_chain_complete=True, memory_chain_complete=True,
                         kg_chain_complete=False)
    assert mode == f.MODE_BLOCKED
    assert "kg_chain_incomplete" in gate.blocking_reasons


def test_gate_evaluate_records_evidence():
    gate = f.FinalAuthorityGate()
    gate.evaluate(unsafe_paths=2, unknown_paths=0, knowledge_chain_complete=True,
                  memory_chain_complete=True, kg_chain_complete=True)
    assert gate.evidence["unsafe_paths"] == 2
    assert len(gate.evaluations) == 1


def test_gate_evaluate_from_report_on_real_repo():
    report = f.build_knowledge_authority_coverage_report()
    mode, reasons = f.evaluate_final_gate_from_report(report)
    assert mode == f.MODE_VERIFIED
    assert reasons == []


def test_gate_readiness_snapshot():
    gate = f.FinalAuthorityGate()
    gate.evaluate(unsafe_paths=0, unknown_paths=0, knowledge_chain_complete=True,
                  memory_chain_complete=True, kg_chain_complete=True)
    readiness = gate.readiness()
    assert readiness["mode"] == f.MODE_VERIFIED
    assert readiness["pipeline_version"] == f.PIPELINE_VERSION


# ═════════════════════════════════════════════════════════════════════════════
# 5.16 — Final decision
# ═════════════════════════════════════════════════════════════════════════════

def test_decision_blocked():
    assert f.decide_final_authority(f.MODE_BLOCKED) == f.DECISION_BLOCKED


def test_decision_legacy_continue():
    assert f.decide_final_authority(f.MODE_LEGACY) == f.DECISION_CONTINUE


def test_decision_ready_for_cutover_full_proof():
    decision = f.decide_final_authority(
        f.MODE_VERIFIED, coverage_percent=100.0, rollback_proven=True,
        zero_new_failures=True, protected_files_unchanged=True)
    assert decision == f.DECISION_READY_FOR_CUTOVER


def test_decision_needs_review_without_rollback():
    decision = f.decide_final_authority(
        f.MODE_VERIFIED, coverage_percent=100.0, rollback_proven=False,
        zero_new_failures=True, protected_files_unchanged=True)
    assert decision == f.DECISION_NEEDS_REVIEW


def test_decision_needs_review_with_new_failures():
    decision = f.decide_final_authority(
        f.MODE_VERIFIED, coverage_percent=100.0, rollback_proven=True,
        zero_new_failures=False, protected_files_unchanged=True)
    assert decision == f.DECISION_NEEDS_REVIEW


def test_decision_needs_review_when_protected_modified():
    decision = f.decide_final_authority(
        f.MODE_VERIFIED, coverage_percent=100.0, rollback_proven=True,
        zero_new_failures=True, protected_files_unchanged=False)
    assert decision == f.DECISION_NEEDS_REVIEW


def test_decision_continue_with_sub_100_coverage():
    decision = f.decide_final_authority(
        f.MODE_VERIFIED, coverage_percent=95.0, rollback_proven=True,
        zero_new_failures=True, protected_files_unchanged=True)
    assert decision == f.DECISION_CONTINUE


def test_decision_real_repo():
    report = f.build_knowledge_authority_coverage_report()
    mode, _ = f.evaluate_final_gate_from_report(report)
    decision = f.decide_final_authority(
        mode, coverage_percent=report.coverage_percent,
        rollback_proven=f.rollback_proven(), zero_new_failures=True,
        protected_files_unchanged=True)
    assert decision == f.DECISION_READY_FOR_CUTOVER


# ═════════════════════════════════════════════════════════════════════════════
# 5.16.E — Authority metrics
# ═════════════════════════════════════════════════════════════════════════════

def test_metrics_initial_state():
    metrics = f.KnowledgeAuthorityMetrics()
    assert metrics.findings == 0
    assert metrics.coverage_percent == 100.0


def test_metrics_record_authorized():
    metrics = f.KnowledgeAuthorityMetrics()
    metrics.record_finding(f.AuthorityFinding("a.py", 1, "a", "x", f.CLASS_AUTHORIZED))
    assert metrics.findings == 1
    assert metrics.authorized == 1
    assert metrics.coverage_percent == 100.0


def test_metrics_record_legacy():
    metrics = f.KnowledgeAuthorityMetrics()
    metrics.record_finding(f.AuthorityFinding("a.py", 1, "a", "x", f.CLASS_LEGACY_ALLOWED))
    assert metrics.legacy == 1


def test_metrics_record_unsafe():
    metrics = f.KnowledgeAuthorityMetrics()
    metrics.record_finding(f.AuthorityFinding("a.py", 1, "a", "x", f.CLASS_UNSAFE))
    assert metrics.unsafe == 1
    assert metrics.coverage_percent == 0.0


def test_metrics_record_unknown():
    metrics = f.KnowledgeAuthorityMetrics()
    metrics.record_finding(f.AuthorityFinding("a.py", 1, "a", "x", f.CLASS_UNKNOWN))
    assert metrics.unknown == 1


def test_metrics_record_false_positive():
    metrics = f.KnowledgeAuthorityMetrics()
    metrics.record_finding(f.AuthorityFinding("a.py", 1, "a", "x", f.CLASS_FALSE_POSITIVE))
    assert metrics.false_positive == 1


def test_metrics_from_report():
    report = f.build_knowledge_authority_coverage_report()
    metrics = f.KnowledgeAuthorityMetrics().from_report(report)
    assert metrics.files_scanned == report.repository_files_scanned
    assert metrics.findings == report.authority_findings
    assert metrics.unsafe == 0
    assert metrics.coverage_percent == 100.0


def test_metrics_to_dict_keys():
    d = f.KnowledgeAuthorityMetrics().to_dict()
    for key in ("files_scanned", "findings", "authorized", "legacy", "unsafe",
                "unknown", "false_positive", "coverage_percent"):
        assert key in d


# ═════════════════════════════════════════════════════════════════════════════
# 5.16.F — Final audit log (append-only, hash only)
# ═════════════════════════════════════════════════════════════════════════════

def test_audit_log_append_only():
    audit = f.KnowledgeAuthorityAuditLog()
    audit.record(component="scanner", decision="verified")
    audit.record(component="gate", decision="verified")
    assert audit.count() == 2
    before = [e.to_dict() for e in audit.events()]
    audit.record(component="hidden", decision="clean")
    after = [e.to_dict() for e in audit.events()]
    assert after[:2] == before
    assert after[2]["component"] == "hidden"


def test_audit_event_fields():
    audit = f.KnowledgeAuthorityAuditLog()
    event = audit.record(component="gate", decision="verified",
                         reason="0 unsafe", mode=f.MODE_VERIFIED,
                         classification=f.CLASS_AUTHORIZED)
    assert event.scanner_version == f.SCANNER_VERSION
    assert event.component == "gate"
    assert event.decision == "verified"
    assert event.reason == "0 unsafe"
    assert event.mode == f.MODE_VERIFIED
    assert event.classification == f.CLASS_AUTHORIZED


def test_audit_log_never_stores_document_content():
    audit = f.KnowledgeAuthorityAuditLog()
    doc = "classified knowledge content that must never be persisted"
    audit.record(component="scanner", decision="verified", document=doc)
    serialized = str(audit.as_dicts())
    assert "classified knowledge content" not in serialized
    assert audit.events()[0].hash == f._content_hash(doc)


def test_audit_log_memory_object_only_hash():
    class FakeItem:
        content = "memory payload that must never be stored"

    audit = f.KnowledgeAuthorityAuditLog()
    audit.record(component="scanner", decision="verified", document=FakeItem())
    serialized = str(audit.as_dicts())
    assert "memory payload that must never be stored" not in serialized


def test_audit_log_as_dicts_shape():
    audit = f.KnowledgeAuthorityAuditLog()
    audit.record(component="gate", decision="blocked")
    d = audit.as_dicts()[0]
    for key in ("timestamp", "scanner_version", "component", "decision",
                "reason", "hash", "mode", "classification"):
        assert key in d


def test_audit_log_events_returns_copies():
    audit = f.KnowledgeAuthorityAuditLog()
    audit.record(component="scanner", decision="verified")
    events = audit.events()
    events.clear()
    assert audit.count() == 1


def test_audit_log_no_document_no_hash():
    audit = f.KnowledgeAuthorityAuditLog()
    event = audit.record(component="gate", decision="verified")
    assert event.hash == ""


# ═════════════════════════════════════════════════════════════════════════════
# Full report + regression / no side effects
# ═════════════════════════════════════════════════════════════════════════════

def test_full_report_structure():
    report = f.build_final_authority_report()
    for key in ("scanner_version", "pipeline_version", "coverage", "hidden_paths",
                "gate", "rollback_proven", "decision"):
        assert key in report


def test_full_report_scanner_version():
    report = f.build_final_authority_report()
    assert report["scanner_version"] == f.SCANNER_VERSION


def test_full_report_gate_verified_on_real_repo():
    report = f.build_final_authority_report()
    assert report["gate"]["mode"] == f.MODE_VERIFIED
    assert report["gate"]["blocking_reasons"] == []


def test_full_report_decision_on_real_repo():
    report = f.build_final_authority_report()
    assert report["decision"] == f.DECISION_READY_FOR_CUTOVER
    assert report["rollback_proven"] is True


def test_full_report_hidden_paths_clean():
    report = f.build_final_authority_report()
    assert report["hidden_paths"]["unsafe"] == 0
    assert report["hidden_paths"]["unknown"] == 0


def test_full_report_coverage_100():
    report = f.build_final_authority_report()
    assert report["coverage"]["coverage_percent"] == 100.0
    assert report["coverage"]["unsafe_paths"] == 0
    assert report["coverage"]["unknown_paths"] == 0


def test_scan_does_not_modify_protected_files():
    protected = [
        "backend/api/routes/web_files.py",
        "backend/core/cognitive_memory_controller.py",
        "backend/core/conversation_learning.py",
        "backend/core/semantic_learning_layer.py",
        "backend/core/cognitive_learning_controller.py",
        "backend/core/evolutionary_memory.py",
        "backend/core/candidate_knowledge.py",
        "backend/core/validation_pipeline.py",
        "backend/core/knowledge_acquisition_engine.py",
        "backend/core/knowledge_state.py",
        "backend/core/persistence.py",
    ]
    before = {rel: f._read_source(rel) for rel in protected}
    f.RepositoryAuthorityScanner().scan()
    f.HiddenAuthorityDetector().scan()
    f.build_final_authority_report()
    after = {rel: f._read_source(rel) for rel in protected}
    assert before == after


def test_chain_complete_functions():
    assert f.knowledge_chain_complete()
    assert f.memory_chain_complete()
    assert f.kg_chain_complete()


def test_rollback_proven_on_real_repo():
    assert f.rollback_proven() is True


def test_pipeline_version():
    assert f.PIPELINE_VERSION == "5.16"
    assert f.FASE_VERSION == "5.16"


def test_all_classifications_defined():
    for cls in (f.CLASS_AUTHORIZED, f.CLASS_LEGACY_ALLOWED, f.CLASS_UNKNOWN,
                f.CLASS_UNSAFE, f.CLASS_FALSE_POSITIVE):
        assert cls in f.ALL_CLASSIFICATIONS


def test_gate_modes_defined():
    for mode in (f.MODE_LEGACY, f.MODE_VERIFIED, f.MODE_BLOCKED):
        assert mode in f.ALL_GATE_MODES


def test_decisions_defined():
    for decision in (f.DECISION_CONTINUE, f.DECISION_NEEDS_REVIEW,
                     f.DECISION_READY_FOR_CUTOVER, f.DECISION_BLOCKED):
        assert decision in f.ALL_DECISIONS


def test_scan_repository_entry_point():
    findings = f.scan_repository()
    assert findings
    assert all(isinstance(x, f.AuthorityFinding) for x in findings)


def test_content_hash_deterministic():
    assert f._content_hash("hello") == f._content_hash("hello")
    assert f._content_hash("hello") != f._content_hash("world")
    assert len(f._content_hash("hello")) == 16
