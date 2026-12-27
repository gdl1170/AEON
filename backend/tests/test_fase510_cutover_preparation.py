"""FASE 5.10.F — Legacy consolidation cutover preparation tests.

Covers the legacy write inventory, the consolidation authority audit, the
read-only migration simulation, the cutover safety gate, the migration plan
and the append-only audit. All assertions are documentation of guarantees:
nothing in FASE 5.10 writes to the production KG / memory / CandidateStore /
KnowledgeState and no legacy consumer is modified.
"""
from __future__ import annotations

import copy

from core import fase510 as f

# ── fixtures / helpers ──────────────────────────────────────────────────────
_REAL_DOC = (
    "Python is a high-level programming language. "
    "Python supports object-oriented programming. "
    "The Django framework is a web framework. "
    "Pandas is a library for data analysis in Python. "
    "Python is used for data science and machine learning."
)

_PROTECTED_FILES = (
    "backend/api/routes/web_files.py",
    "backend/core/cognitive_memory_controller.py",
    "backend/core/conversation_learning.py",
    "backend/core/semantic_learning_layer.py",
    "backend/core/cognitive_learning_controller.py",
)


def _read_protected() -> dict:
    return {rel: (f._repo_root() / rel).read_text(encoding="utf-8") for rel in _PROTECTED_FILES}


def _prod_like_snapshot():
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
    from core.evolutionary_memory import EvolutionaryMemory
    from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine

    mem = EvolutionaryMemory()
    kg = EnhancedKnowledgeGraph()
    kae = KnowledgeAcquisitionEngine(knowledge_graph=kg)
    snap = {
        "consolidated": len(mem.consolidated.items),
        "ephemeral": len(mem.ephemeral.items),
        "kg_nodes": len(kg.nodes),
        "kg_edges": len(kg.edges),
        "candidates": kae.candidates.total(),
    }
    return snap


def _run_all_read_only_entries(doc: str):
    f.build_legacy_write_report()
    f.find_consolidation_consumers()
    f.audit_consolidation_authority()
    f.compute_legacy_knowledge_diff(doc)
    gate = f.CutoverSafetyGate()
    gate.evaluate()
    f.build_legacy_migration_plan()
    audit = f.CutoverPreparationAuditLog()
    audit.record(action="prep", mode=f.MODE_LEGACY, document=doc)


# ═════════════════════════════════════════════════════════════════════════════
# 5.10.A — Legacy write inventory
# ═════════════════════════════════════════════════════════════════════════════
def test_inventory_complete_all_known_bypasses_detected():
    report = f.build_legacy_write_report()
    # Every documented source must be present; markers verified per source.
    # FASE 5.11 migrated web_files, FASE 5.12 the cmc `store`, FASE 5.13 the
    # conversation_learning direct write and FASE 5.14 the KG writes outside
    # the KAE: their entries stay inventoried but are no longer detected.
    # Everything else is still detected.
    assert len(report) >= 14
    by_source = {r.source: r for r in report}
    assert "web_files" in by_source
    assert "cognitive_memory_controller" in by_source
    assert "conversation_learning" in by_source
    assert "semantic_learning_layer" in by_source
    assert "cognitive_learning_controller" in by_source

    def rec(source, function):
        return next(r for r in report if r.source == source and r.function == function)

    # Migrated shared-memory bypasses → not detected.
    assert rec("web_files", "_feed_file_to_memory").bypass_detected is False
    assert rec("cognitive_memory_controller", "store").bypass_detected is False
    assert rec("conversation_learning", "consolidate_knowledge").bypass_detected is False
    # FASE 5.14 migrated the KG writes outside the KAE → not detected.
    assert rec("semantic_learning_layer", "_w_node").bypass_detected is False
    assert rec("semantic_learning_layer", "_w_edge").bypass_detected is False
    assert rec("cognitive_learning_controller", "_handle_contradiction").bypass_detected is False
    assert rec("cognitive_learning_controller", "_update_ontology").bypass_detected is False
    # Still-detected: the cmc `consolidate` internal status promotion is out of
    # 5.12/5.13 scope (not a shared-memory write).
    assert rec("cognitive_memory_controller", "consolidate").bypass_detected is True
    # FASE 5.15 migrated the memory-store writes outside the KAE → not detected.
    assert rec("evolutionary_memory", "store_experience_raw").bypass_detected is False
    assert rec("evolutionary_memory", "store_experience").bypass_detected is False
    # 2026-12-05: api/_routes_legacy.py was removed (its 251 operations were
    # all served by modular routers), so its three bypasses no longer exist.
    for fn in ("_feed_file_to_memory", "_store_web_knowledge", "process_meta_learning"):
        assert rec("legacy_routes", fn).bypass_detected is False

    migrated = {
        ("legacy_routes", "_feed_file_to_memory"),
        ("legacy_routes", "_store_web_knowledge"),
        ("legacy_routes", "process_meta_learning"),
        ("web_files", "_feed_file_to_memory"),
        ("cognitive_memory_controller", "store"),
        ("conversation_learning", "consolidate_knowledge"),
        ("semantic_learning_layer", "_w_node"),
        ("semantic_learning_layer", "_w_edge"),
        ("cognitive_learning_controller", "_handle_contradiction"),
        ("cognitive_learning_controller", "_update_ontology"),
        ("evolutionary_memory", "store_experience_raw"),
        ("evolutionary_memory", "store_experience"),
    }
    remaining = [r for r in report if (r.source, r.function) not in migrated]
    assert remaining and all(r.bypass_detected for r in remaining)


def test_inventory_priority_mapping_matches_migration_order():
    report = f.build_legacy_write_report()
    by_source = {r.source: r.migration_priority for r in report}
    by_func = {r.function: r for r in report}
    # Priority 1 → web_files direct write; 2 → cmc confidence promotion;
    # 3 → conversation_learning direct write.
    assert by_source["web_files"] == 1
    assert by_source["cognitive_memory_controller"] == 2
    assert by_source["conversation_learning"] == 3
    assert by_func["_feed_file_to_memory"].write_type == f.WT_DIRECT_WRITE
    assert by_func["store"].write_type == f.WT_CONFIDENCE_PROMOTION
    assert by_func["consolidate_knowledge"].write_type == f.WT_DIRECT_WRITE


def test_inventory_kg_writes_outside_kae_migrated_in_fase514():
    report = f.build_legacy_write_report()
    outside = [r for r in report if r.write_type == f.WT_KG_OUTSIDE_KAE]
    assert outside, "no kg_outside_kae entries found"
    # FASE 5.14 routed the direct KG writes through the KG authority router:
    # the entries stay inventoried but are no longer detected as bypasses.
    assert all(not r.bypass_detected for r in outside)
    assert {r.source for r in outside} >= {"cognitive_learning_controller", "semantic_learning_layer"}


def test_inventory_report_contains_no_document_content():
    report = f.build_legacy_write_report()
    serialized = str([r.to_dict() for r in report])
    assert "high-level programming language" not in serialized


def test_inventory_read_only_never_modifies_source_files():
    before = _read_protected()
    f.build_legacy_write_report()
    f.find_consolidation_consumers()
    after = _read_protected()
    assert before == after
    # FASE 5.11 removed the direct consolidated write from web_files: the
    # router-based path is in place and the legacy marker is gone.
    assert "memory.consolidated.add(item)" not in before["backend/api/routes/web_files.py"]
    assert "FileKnowledgeRouter" in before["backend/api/routes/web_files.py"]
    # FASE 5.12 removed the confidence-threshold promotion from the cmc
    # `store` shared-memory write: the router-based path is in place and the
    # legacy marker is gone.
    cmc = before["backend/core/cognitive_memory_controller.py"]
    assert "consolidated.add(item) if confidence > 0.6" not in cmc
    assert "CognitiveMemoryRouter" in cmc
    # FASE 5.13 removed the direct consolidated write from conversation_learning:
    # the router-based path is in place and the legacy marker is gone.
    conv = before["backend/core/conversation_learning.py"]
    assert "self.memory.consolidated.add(item)" not in conv
    assert "ConversationKnowledgeRouter" in conv
    # FASE 5.14 routed the direct KG writes through the KG authority router:
    # the legacy markers are gone and the router surface is in place.
    sem = before["backend/core/semantic_learning_layer.py"]
    assert "return safe_add_node(" not in sem
    assert "return safe_add_edge(" not in sem
    assert "_kg_router" in sem
    cog = before["backend/core/cognitive_learning_controller.py"]
    assert "safe_add_node(" not in cog
    assert "safe_add_edge(" not in cog
    assert "_kg_router" in cog


def test_report_build_has_no_production_side_effects():
    before = _prod_like_snapshot()
    _run_all_read_only_entries(_REAL_DOC)
    after = _prod_like_snapshot()
    assert before == after


# ═════════════════════════════════════════════════════════════════════════════
# 5.10.B — Consolidation authority audit
# ═════════════════════════════════════════════════════════════════════════════
def test_authority_audit_detects_invalid_paths_and_unsafe_promotions():
    audit = f.audit_consolidation_authority()
    assert audit.invalid_paths, "every legacy bypass is an invalid path"
    assert audit.unsafe_promotions, "every legacy bypass is an unsafe promotion"
    assert audit.missing_validation
    assert audit.missing_provenance


def test_authority_single_authority_rule():
    # With a canonical valid path and NO unsafe promotions, the authority is
    # verified (KnowledgeState is the single consolidation authority).
    clean = f.audit_consolidation_authority(
        inventory=[], valid_paths=[f.CANONICAL_CHAIN])
    assert clean.authority_verified is True
    assert clean.valid_paths
    assert clean.unsafe_promotions == []
    # With the live legacy inventory the authority cannot be verified.
    live = f.audit_consolidation_authority()
    assert live.authority_verified is False


def test_authority_chain_validator_requires_ordered_complete_chain():
    assert f._chain_is_valid(f.CANONICAL_CHAIN) is True
    # A chain that reaches KnowledgeState without the middle steps is invalid.
    assert f._chain_is_valid(("document", "KnowledgeState")) is False
    # A chain that stops before KnowledgeState is invalid.
    assert f._chain_is_valid(f.CANONICAL_CHAIN[:-1]) is False


def test_authority_missing_validation_and_provenance_listed():
    audit = f.audit_consolidation_authority()
    missing_val = set(audit.missing_validation)
    # FASE 5.11 migrated web_files, FASE 5.13 migrated conversation_learning →
    # neither is reported as missing validation anymore.
    assert "web_files" not in missing_val
    assert "conversation_learning" not in missing_val
    assert "cognitive_memory_controller" in missing_val
    missing_prov = set(audit.missing_provenance)
    assert "web_files" not in missing_prov
    assert "conversation_learning" not in missing_prov
    assert "cognitive_memory_controller" in missing_prov


# ═════════════════════════════════════════════════════════════════════════════
# 5.10.C — Migration simulation (read-only diff)
# ═════════════════════════════════════════════════════════════════════════════
def test_diff_legacy_new_is_stable():
    d1 = f.compute_legacy_knowledge_diff(_REAL_DOC)
    d2 = f.compute_legacy_knowledge_diff(_REAL_DOC)
    s1, s2 = d1.to_dict(), d2.to_dict()
    for key in ("document_hash", "legacy_concepts", "knowledge_candidates",
                "validated_candidates", "KG_difference", "provenance_difference",
                "consolidation_difference"):
        assert s1[key] == s2[key], f"diff unstable on {key}"


def test_diff_produces_expected_output_shape():
    d = f.compute_legacy_knowledge_diff(_REAL_DOC)
    assert d.document_hash
    assert d.legacy_concepts >= 1
    assert d.knowledge_candidates >= 1
    assert d.validated_candidates >= 1
    assert d.KG_difference["legacy_kg_writes"] == 0
    assert d.provenance_difference["legacy_provenance_entries"] == 0
    assert d.consolidation_difference["chain_knowledge_state_consolidation"] > 0.0


def test_diff_report_never_contains_document_content():
    d = f.compute_legacy_knowledge_diff(_REAL_DOC)
    serialized = str(d.to_dict())
    assert "high-level programming language" not in serialized
    assert "Django framework" not in serialized
    assert d.document_hash == f._content_hash(_REAL_DOC)


def test_diff_is_read_only_no_production_writes():
    before = _prod_like_snapshot()
    d = f.compute_legacy_knowledge_diff(_REAL_DOC)
    assert d is not None
    after = _prod_like_snapshot()
    assert before == after


# ═════════════════════════════════════════════════════════════════════════════
# 5.10.D — Cutover safety gate
# ═════════════════════════════════════════════════════════════════════════════
def test_gate_default_mode_is_legacy():
    gate = f.CutoverSafetyGate()
    assert gate.mode == f.MODE_LEGACY
    assert gate.readiness()["mode"] == f.MODE_LEGACY
    assert gate.readiness()["cutover_ready"] is False


def test_gate_cutover_ready_blocked_without_evidence():
    gate = f.CutoverSafetyGate()
    mode = gate.evaluate()  # no evidence at all
    assert mode == f.MODE_LEGACY
    assert gate.blocking_reasons
    assert gate.readiness()["cutover_ready"] is False


def test_gate_cutover_ready_with_full_evidence():
    gate = f.CutoverSafetyGate()
    mode = gate.evaluate(
        validation_rate=0.9,
        provenance_rate=1.0,
        unsafe_writes=0,
        rollback_test_passed=True,
        knowledge_state_authority_verified=True,
        critical_bypass_open=False,
    )
    assert mode == f.MODE_CUTOVER_READY
    assert gate.blocking_reasons == []
    assert gate.readiness()["cutover_ready"] is True


def test_gate_provenance_rate_must_be_exactly_1():
    gate = f.CutoverSafetyGate()
    mode = gate.evaluate(
        validation_rate=0.9,
        provenance_rate=0.99,
        unsafe_writes=0,
        rollback_test_passed=True,
        knowledge_state_authority_verified=True,
        critical_bypass_open=False,
    )
    assert mode == f.MODE_LEGACY
    assert "provenance_rate_below_1" in gate.blocking_reasons


def test_gate_unsafe_writes_blocks():
    gate = f.CutoverSafetyGate()
    mode = gate.evaluate(
        validation_rate=0.9, provenance_rate=1.0, unsafe_writes=1,
        rollback_test_passed=True, knowledge_state_authority_verified=True,
        critical_bypass_open=False,
    )
    assert mode == f.MODE_BLOCK
    assert "unsafe_writes_present" in gate.blocking_reasons


def test_gate_rollback_test_required():
    gate = f.CutoverSafetyGate()
    mode = gate.evaluate(
        validation_rate=0.9, provenance_rate=1.0, unsafe_writes=0,
        rollback_test_passed=False, knowledge_state_authority_verified=True,
        critical_bypass_open=False,
    )
    assert mode == f.MODE_LEGACY
    assert "rollback_test_not_passed" in gate.blocking_reasons


def test_gate_knowledge_state_authority_required():
    gate = f.CutoverSafetyGate()
    mode = gate.evaluate(
        validation_rate=0.9, provenance_rate=1.0, unsafe_writes=0,
        rollback_test_passed=True, knowledge_state_authority_verified=False,
        critical_bypass_open=False,
    )
    assert mode == f.MODE_LEGACY
    assert "knowledge_state_authority_not_verified" in gate.blocking_reasons


def test_gate_critical_bypass_open_blocks():
    gate = f.CutoverSafetyGate()
    mode = gate.evaluate(
        validation_rate=0.9, provenance_rate=1.0, unsafe_writes=0,
        rollback_test_passed=True, knowledge_state_authority_verified=True,
        critical_bypass_open=True,
    )
    assert mode == f.MODE_BLOCK
    assert "critical_bypass_open" in gate.blocking_reasons


def test_gate_validation_threshold_is_configurable():
    gate = f.CutoverSafetyGate(validation_threshold=0.5)
    mode = gate.evaluate(
        validation_rate=0.6, provenance_rate=1.0, unsafe_writes=0,
        rollback_test_passed=True, knowledge_state_authority_verified=True,
        critical_bypass_open=False,
    )
    assert mode == f.MODE_CUTOVER_READY


def test_gate_rollback_to_legacy_is_always_possible():
    # The gate is a pure decision component: any instance can be discarded and
    # a fresh one is always LEGACY — the rollback path is invariant.
    gate = f.CutoverSafetyGate()
    gate.evaluate(validation_rate=1.0, provenance_rate=1.0, unsafe_writes=0,
                  rollback_test_passed=True,
                  knowledge_state_authority_verified=True,
                  critical_bypass_open=False)
    assert gate.mode == f.MODE_CUTOVER_READY
    fresh = f.CutoverSafetyGate()
    assert fresh.mode == f.MODE_LEGACY
    # request() can never force CUTOVER_READY — it is only awarded.
    assert fresh.request(f.MODE_CUTOVER_READY) == f.MODE_LEGACY


def test_gate_derived_from_live_inventory_after_migration():
    # FASE 5.14 migrated the last KG-write-outside-KAE class: with full
    # evidence the live-inventory gate can now reach CUTOVER_READY.
    mode, reasons = f.evaluate_cutover_gate_from_evidence(
        validation_rate=0.9, provenance_rate=1.0,
        rollback_test_passed=True, knowledge_state_authority_verified=True,
    )
    assert mode == f.MODE_CUTOVER_READY
    assert reasons == []


def test_no_promotion_without_validation():
    # Gate: validation below threshold → no consolidation readiness.
    gate = f.CutoverSafetyGate()
    mode = gate.evaluate(validation_rate=0.1, provenance_rate=1.0,
                         unsafe_writes=0, rollback_test_passed=True,
                         knowledge_state_authority_verified=True,
                         critical_bypass_open=False)
    assert mode == f.MODE_LEGACY
    assert "validation_rate_below_threshold" in gate.blocking_reasons
    # Audit: the same rule is reflected in the missing-validation report.
    # FASE 5.11 migrated web_files and FASE 5.13 migrated conversation_learning.
    audit = f.audit_consolidation_authority()
    assert "web_files" not in audit.missing_validation
    assert "conversation_learning" not in audit.missing_validation


def test_no_kg_write_outside_chain_allowed():
    report = f.build_legacy_write_report()
    outside = [r for r in report if r.write_type == f.WT_KG_OUTSIDE_KAE and r.bypass_detected]
    assert outside == [], "kg writes outside KAE must be migrated in FASE 5.14"
    # The scanner must not miss definition-site exclusions.
    hits = f.find_consolidation_consumers()
    assert "backend/core/fase510.py" not in hits.get("kg_outside_kae", [])
    assert "backend/core/fase514.py" not in hits.get("kg_outside_kae", [])
    assert "backend/core/graph_ingestion.py" not in hits.get("kg_outside_kae", [])
    assert "backend/core/kg_authority_router.py" not in hits.get("kg_outside_kae", [])


# ═════════════════════════════════════════════════════════════════════════════
# 5.10.E — Migration plan
# ═════════════════════════════════════════════════════════════════════════════
def test_migration_plan_order_and_fields():
    plan = f.build_legacy_migration_plan()
    components = [e.component for e in plan]
    assert components == ["web_files", "cognitive_memory_controller", "conversation_learning"]
    for entry in plan:
        d = entry.to_dict()
        for key in ("component", "current_behavior", "target_behavior",
                    "migration_risk", "rollback_strategy", "required_tests"):
            assert key in d
        assert entry.rollback_strategy
        assert entry.required_tests
    assert plan[0].migration_risk == "HIGH"


def test_migration_plan_is_read_only_copy():
    plan = f.build_legacy_migration_plan()
    plan[0].component = "MUTATED"
    plan[0].required_tests.append("mutated")
    plan2 = f.build_legacy_migration_plan()
    assert plan2[0].component == "web_files"
    assert "mutated" not in plan2[0].required_tests


# ═════════════════════════════════════════════════════════════════════════════
# 5.10.F — Audit log
# ═════════════════════════════════════════════════════════════════════════════
def test_audit_log_append_only():
    log = f.CutoverPreparationAuditLog()
    log.record(action="inventory", mode=f.MODE_LEGACY)
    log.record(action="diff", mode=f.MODE_LEGACY, document=_REAL_DOC)
    assert log.count() == 2
    events_before = copy.deepcopy([e.to_dict() for e in log.events()])
    log.record(action="gate", mode=f.MODE_LEGACY)
    assert log.count() == 3
    events_after = [e.to_dict() for e in log.events()]
    # Previously recorded events are never edited or re-ordered.
    assert events_after[:2] == events_before
    assert events_after[2]["action"] == "gate"


def test_audit_log_never_stores_document_content():
    log = f.CutoverPreparationAuditLog()
    log.record(action="diff", mode=f.MODE_LEGACY, document=_REAL_DOC)
    serialized = str(log.as_dicts())
    assert "high-level programming language" not in serialized
    assert "Django framework" not in serialized
    # Only the content hash is stored.
    event = log.events()[0]
    assert event.detail_hash == f._content_hash(_REAL_DOC)


def test_scanner_detects_new_consumers_beyond_known_inventory():
    hits = f.find_consolidation_consumers()
    # The scanner runs over core+api and reports unknown pattern hits; the
    # known inventory files themselves are never re-reported.
    for family, files in hits.items():
        for rel in files:
            assert rel not in {"backend/api/routes/web_files.py",
                               "backend/core/cognitive_memory_controller.py",
                               "backend/core/conversation_learning.py",
                               "backend/core/fase510.py"}
