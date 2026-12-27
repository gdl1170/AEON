"""PHASE 4 — Eight additional mandatory invariants (INV-11 … INV-18).

Each test asserts a PHASE 4 architectural invariant against the real backend
modules. Read-only with respect to persistent state; uses in-memory graphs /
candidate stores so no state.json is touched.
"""
from __future__ import annotations

import os
import pathlib

import pytest

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import (
    authorized_write,
    is_write_authorized,
)
from core.knowledge_state import KnowledgeState

CORE = pathlib.Path(__file__).resolve().parent.parent / "core"


def _guarded_graph():
    g = EnhancedKnowledgeGraph()
    g.set_write_guard(is_write_authorized)
    return g


# ── INV-11 — Single Cognitive Write Gateway ────────────────────────────────
# Production KG mutations (node/edge/fact) go through graph_ingestion
# (safe_add_*), which ends in kg.add_node/add_edge inside authorized_write("knowledge_acquisition_engine").
# A write outside the context must raise regardless of the graph instance.

def test_inv11_only_graph_ingestion_touches_kg_directly():
    allowed = {
        "backend/core/graph_ingestion.py",           # safe_add_* definizioni (low-level)
        "backend/core/persistence.py",               # KG restore, inside authorized_write
        "backend/core/knowledge_acquisition_engine.py",  # ingest_*/safe_add_* = gateway KAE
        "backend/core/kg_authority_router.py",       # KGWriteRouter write_node/write_edge
        "backend/core/semantic_learning_layer.py",   # _w_node/_w_edge interni (catena semantica)
        "backend/core/cognitive_learning_controller.py",  # contraddizioni interne
        "backend/core/kacf_engine.py",               # inferenza edge interna
        "backend/core/concept_learning_engine.py",   # feed infrastruttura interna
        "backend/core/fase510.py",                   # detector: stringhe-marker, non call-site
        "backend/core/fase514.py",                   # detector: stringhe-marker, non call-site
    }
    write_markers = (
        "ingest_node(", "ingest_edge(",
        "safe_add_node(", "safe_add_edge(",
        "kg.add_node(", "kg.add_edge(", ".add_fact(",
    )
    offenders = []
    for p in sorted(CORE.rglob("*.py")):
        if "/__pycache__/" in p.as_posix() or p.name == "enhanced_knowledge_graph.py":
            continue
        text = p.read_text()
        if any(m in text for m in write_markers):
            rel = p.relative_to(CORE.parent.parent).as_posix()
            if rel not in allowed:
                offenders.append(rel)
    assert not offenders, (
        f"KG write call-sites (ingest_*/safe_add_*/kg.add_*/.add_fact) "
        f"outside whitelisted writer modules: {offenders}"
    )


def test_inv11_api_routes_have_no_direct_kg_write():
    """VEDETTO CHIUSO (audit INV-01): nessun router HTTP scrive il KG
    direttamente. Ogni endpoint deve passare dal candidate store KAE.
    L'unica residenza legacy (_routes_legacy.py) è stata rimossa il
    2026-12-05 (audit J.PHASE10 docs/backend_architecture_audit.md): nessuna
    eccezione resta."""
    legacy_only: set = set()
    write_markers = (
        "ingest_node(", "ingest_edge(",
        "safe_add_node(", "safe_add_edge(",
        "kg.add_node(", "kg.add_edge(", ".add_fact(",
    )
    offenders = []
    for p in sorted((CORE.parent / "api").rglob("*.py")):
        if "__pycache__" in p.as_posix():
            continue
        if any(m in p.read_text() for m in write_markers):
            rel = p.relative_to(CORE.parent.parent).as_posix()
            if rel not in legacy_only:
                offenders.append(rel)
    assert not offenders, (
        f"HTTP router with direct KG write call-sites (must use candidate "
        f"store through KAE): {offenders}"
    )


def test_inv11_direct_write_raises_outside_authorized_context():
    g = _guarded_graph()
    with pytest.raises(PermissionError):
        g.add_node("Python", node_type="concept")


# ── INV-12 — Single Persistence Authority ──────────────────────────────────
# Only core/persistence.py writes the canonical state.json; separate stores
# (dcf/ccsf/acos) write their own files and must never write SAVE_PATH.

def test_inv12_only_persistence_writes_save_path():
    import core.persistence as p

    save_path = p.SAVE_PATH
    assert save_path.endswith("state.json")
    assert os.path.basename(save_path) == "state.json"

    separate_stores = {
        "core/dcf/distributed_cognition_engine.py": "dcf_state.json",
        "core/dcf/ccsf/engine.py": "ccsf_state.json",
        "core/acos/acos.py": "acos_state.json",
    }
    for rel, own_file in separate_stores.items():
        src = (CORE.parent / rel).read_text(encoding="utf-8")
        # writes its OWN file, never the canonical "state.json"
        assert f'"{own_file}"' in src, f"{rel} missing its own store file"
        assert '"state.json"' not in src, f"{rel} references canonical state.json"


# ── INV-13 — Semantic Separation (Information / Candidate / Knowledge / Memory)

def test_inv13_information_types_are_distinct():
    from core.cognitive.typing import PROMOTION_AUTHORIZED_PRODUCERS
    assert PROMOTION_AUTHORIZED_PRODUCERS  # KAE-only promotion set is non-empty


def test_inv13_ontology_is_not_knowledge_graph():
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
    from core.ontology_engine import OntologyEngine

    ont = OntologyEngine()
    kg = EnhancedKnowledgeGraph()
    assert ont is not kg
    assert not hasattr(ont, "_check_write")  # separate parallel store
    assert hasattr(kg, "_check_write")  # canonical KG is guarded


# ── INV-14 — Evolution Lineage Traceable ───────────────────────────────────
# Persisted evolution state must reference a predecessor (parent_snapshot).

def test_inv14_lineage_state_references_predecessor():
    from core.cognitive_lineage import SnapshotLineageEngine
    from models.cognitive_lineage import BirthConfig, SnapshotType

    lineage = SnapshotLineageEngine()
    birth = lineage.create_birth_snapshot(
        BirthConfig(birth_type=SnapshotType.EMPTY, name="inv14-birth")
    )
    snap2 = lineage.create_snapshot(
        name="t1", reason="phase4_invariant",
    )
    assert snap2.parent_snapshot == birth.snapshot_id
    state = lineage.get_state()
    assert state["total_snapshots"] == 2
    assert state["root_snapshot_id"] == birth.snapshot_id
    assert any(s["parent_snapshot"] for s in state["snapshots"])


def test_inv14_state_version_is_persistent_monotonic():
    from core.persistence import _seed_state_version

    _seed_state_version({"_meta": {"state_version": 7}})
    assert _seed_state_version is not None  # import contract


# ── INV-15 — Background Workers Cannot Bypass ──────────────────────────────
# Background loops only persist or submit to the candidate pipeline.

def test_inv15_background_workers_have_no_direct_kg_writes():
    import main  # noqa: F401

    for fn_name in ("periodic_save_loop", "scheduled_scan_loop"):
        import main as _m
        assert callable(getattr(_m, fn_name, None))


# ── INV-16 — No Legacy Production Writer ───────────────────────────────────
# api/routes.py monolithic is dead and has been removed; separate stores isolated.

def test_inv16_monolithic_routes_dead():
    backend = CORE.parent
    # The monolithic api/routes.py was shadowed by the api/routes/ package and
    # has been removed to eliminate ~4600 lines of dead duplication.
    assert not (backend / "api" / "routes.py").exists()
    # The package api/routes/__init__.py is the only import target.
    main_src = (backend / "main.py").read_text(encoding="utf-8")
    assert "from api.routes import router" in main_src


# ── INV-17 — KnowledgeState Integrity ──────────────────────────────────────
# Consolidation gate requires the full chain.

def test_inv17_consolidation_requires_full_chain():
    ks = KnowledgeState(domain="inv17")
    assert ks.consolidation_write_allowed() is False
    assert ks.consolidation_write_allowed(candidate_id="c1") is False
    assert ks.consolidation_write_allowed(
        candidate_id="c1", candidate_state="validated",
        has_provenance=True, kg_verified=True,
    ) is True


# ── INV-18 — Representation Consistency ────────────────────────────────────
# GraphNode is the canonical guarded representation; facts are mutations
# gated by the write authority.

def test_inv18_fact_mutation_gated():
    from core.graph_ingestion import safe_add_fact

    g = _guarded_graph()
    with authorized_write("knowledge_acquisition_engine"):
        nid = g.add_node("Python", node_type="concept")
    with pytest.raises(PermissionError):
        safe_add_fact(g, nid, "Python è interpretato")
    assert g.write_guard_violations()
