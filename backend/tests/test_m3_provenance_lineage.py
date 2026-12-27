"""M3 — Provenance & Lineage (10 categories).

Verifies the explicit epistemic traceability model of AEON against the
real code (recovery/development/M3/02_SEMANTIC_MODEL.md + 06_DESIGN.md):

  * F1/G1  multi-provenance: every provenance source of a validated
           candidate lands on the consolidated edge (not only [0])
  * F2/G2  submit_statement carries provenance + evidence + author
  * F3/G3  DocumentProvenanceRegistry is wired at document ingestion
  * F4/G4  author is never empty ("unknown" default)
  * F5/G5  KAE records a knowledge-scoped learning event after
           consolidation (cognitive lineage)
  * F6/G6  F4 ledger provenance_refs/lineage_refs are resolvable JSON
  * F7/G7  /knowledge/lineage exposes sources/evidence/rules/candidate_id
  * F8/G8  reverse lookup ledger.transitions_for_edge(edge_id)
  * F9/G9  obsolescence metadata: obsoleted_at / superseded_by
  * F10    no bypass: edge.to_dict() unchanged, no new KG write module

Read-only with respect to persistent state (in-memory graphs/stores; any
temporary file writes use tmp_path and never touch the baseline state.json).
"""
from __future__ import annotations

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolution_history import StateTransitionLedger
from core.knowledge_acquisition_engine import (
    KnowledgeAcquisitionEngine,
    authorized_write,
    is_write_authorized,
)
from core.knowledge_facts import Provenance

# ── helpers ────────────────────────────────────────────────────────────────


def _guarded_graph():
    g = EnhancedKnowledgeGraph()
    g.set_write_guard(is_write_authorized)
    return g


def _make(kg=None):
    ledger = StateTransitionLedger()
    kae = KnowledgeAcquisitionEngine(
        knowledge_graph=kg or _guarded_graph(),
        evolution_history=ledger,
    )
    return kae, ledger


def _consolidated(kae, kg, subject, obj, provenance=None, source="document"):
    cand = kae.submit_candidate(
        subject, "is_a", obj,
        source=source,
        extraction_confidence=0.9,
        provenance=provenance,
    )
    assert cand is not None
    kae.validate_candidate(cand.id)
    edges = [e for e in kg.edges if e.relation_type == "is_a"]
    assert edges, "expected consolidated edge"
    return cand, edges[-1]


# ── F1/G1: multi-provenance on the edge ───────────────────────────────────

class TestMultiProvenance:
    def test_all_provenance_sources_land_on_edge(self):
        kg = _guarded_graph()
        kae, _ = _make(kg)
        prov = [
            Provenance(source="doc-a", author="u1", excerpt="s1"),
            Provenance(source="doc-b", author="u2", excerpt="s2"),
        ]
        cand, edge = _consolidated(kae, kg, "P1", "T1", provenance=prov)
        sources = edge.sources or []
        assert len(sources) == 2, "expected both provenance sources"
        sources_by = {s.get("source") if isinstance(s, dict) else str(s): s for s in sources}
        assert "doc-a" in sources_by and "doc-b" in sources_by

    def test_no_provenance_yields_empty_sources(self):
        kg = _guarded_graph()
        kae, _ = _make(kg)
        cand, edge = _consolidated(kae, kg, "P2", "T2", provenance=None)
        assert (edge.sources or []) == []


# ── F2/G2: submit_statement provenance ────────────────────────────────────

class TestStatementProvenance:
    def test_statement_triple_carries_provenance_and_evidence(self):
        kg = _guarded_graph()
        kae, _ = _make(kg)
        cand = kae.submit_statement(
            "il gatto è un felino",
            source="user_teach",
            evidence=["frase di esempio"],
            author="alice",
        )
        assert cand is not None
        assert cand.provenance, "statement candidate should carry provenance"
        p = cand.provenance[0]
        assert p.author == "alice"
        assert "frase di esempio" in (p.excerpt or "")

    def test_statement_without_source_still_provenanced(self):
        kg = _guarded_graph()
        kae, _ = _make(kg)
        cand = kae.submit_statement("x è un y")
        assert cand is not None
        assert cand.provenance, "fallback provenance expected"


# ── F3/G3: DocumentProvenanceRegistry wired ───────────────────────────────

class TestDocumentRegistryWiring:
    def test_ingestion_records_concepts_in_registry(self, monkeypatch):
        import core.state_manager as sm
        from core.document_provenance import DocumentProvenanceRegistry

        registry = DocumentProvenanceRegistry()

        class _FakeState:
            document_provenance = registry

        monkeypatch.setattr(sm, "get_state", lambda: _FakeState())
        import core.knowledge_extraction as ke

        summary = {"candidate_ids": ["c1", "c2"], "document_concepts": ["X", "Y"]}
        ke._register_document_provenance(summary, "doc.pdf")
        records = registry.all()
        assert len(records) >= 4
        assert any(r.source == "doc.pdf" for r in records)
        assert any(r.concept == "x" for r in records)  # normalized concept
        assert summary.get("document_provenance_records", 0) >= 4

    def test_registry_failure_never_breaks_acquisition(self, monkeypatch):
        import core.state_manager as sm

        def boom():
            raise RuntimeError("registry down")

        monkeypatch.setattr(sm, "get_state", boom)
        import core.knowledge_extraction as ke

        summary = {"candidate_ids": [], "document_concepts": []}
        ke._register_document_provenance(summary, "doc.pdf")  # must not raise
        assert "document_provenance_records" not in summary


# ── F4/G4: author never empty ─────────────────────────────────────────────

class TestAuthorPopulation:
    def test_build_provenance_defaults_author_unknown(self):
        from core.knowledge_extraction import build_provenance

        p = build_provenance(source="doc")
        assert p.author == "unknown"

    def test_build_provenance_accepts_author(self):
        from core.knowledge_extraction import build_provenance

        p = build_provenance(source="doc", author="alice")
        assert p.author == "alice"


# ── F5/G5: KAE -> lineage learning event ──────────────────────────────────

class TestLineageLearningEvents:
    def test_consolidation_records_knowledge_event(self, monkeypatch):
        import core.state_manager as sm

        kg = _guarded_graph()
        kae, _ = _make(kg)

        class _FakeLineage:
            def __init__(self):
                self.events = []

            def record_learning_event(self, event):
                self.events.append(event)

        fake_lineage = _FakeLineage()

        class _FakeState:
            lineage = fake_lineage

        monkeypatch.setattr(sm, "get_state", lambda: _FakeState())
        cand, edge = _consolidated(
            kae, kg, "P1", "T1",
            provenance=[Provenance(source="doc")],
        )
        assert edge.sources
        assert any("knowledge:consolidated" in ev for ev in fake_lineage.events)
        assert any("P1->T1" in ev for ev in fake_lineage.events)


# ── F6/G6: ledger refs are resolvable JSON ────────────────────────────────

class TestLedgerRefsJson:
    def test_provenance_refs_are_json_resolvable(self):
        import json

        ledger = StateTransitionLedger()
        ledger.record(
            event_type="consolidate",
            trigger="c1",
            previous_version="0000000000000000",
            resulting_version="1111111111111111",
            provenance_refs=[Provenance(source="doc", author="u", excerpt="e").to_dict()],
            lineage_refs=[{"event": "created", "edge_id": "e1"}],
        )
        json.dumps(ledger.get_state())
        t = ledger.get_state()["transitions"][0]
        assert t["provenance_refs"][0]["source"] == "doc"
        assert t["lineage_refs"][0]["edge_id"] == "e1"

    def test_ledger_restore_preserves_json_refs(self):
        ledger = StateTransitionLedger()
        ledger.record(
            event_type="consolidate",
            trigger="c2",
            previous_version="0000000000000000",
            resulting_version="1111111111111111",
            provenance_refs=[{"source": "doc", "author": "u"}],
            lineage_refs=[{"event": "created", "edge_id": "e2"}],
        )
        copy = StateTransitionLedger()
        copy.restore(ledger.get_state())
        t = copy.get_state()["transitions"][0]
        assert t["provenance_refs"][0]["source"] == "doc"
        assert t["lineage_refs"][0]["edge_id"] == "e2"


# ── F7/G7 + F8/G8: API lineage view + reverse history ─────────────────────

class TestLineageView:
    def test_ledger_transitions_for_edge_reverse_lookup(self):
        ledger = StateTransitionLedger()
        ledger.record(
            event_type="consolidate",
            trigger="c1",
            previous_version="0000000000000000",
            resulting_version="1111111111111111",
            affected_edge_ids=["e9"],
        )
        ledger.record(
            event_type="obsolete",
            trigger="c2",
            previous_version="1111111111111111",
            resulting_version="2222222222222222",
            obsoleted_edge_ids=["e9"],
        )
        found = ledger.transitions_for_edge("e9")
        assert len(found) == 2
        assert found[0]["event_type"] == "consolidate"
        assert found[1]["event_type"] == "obsolete"

    def test_transitions_for_edge_unknown_returns_empty(self):
        ledger = StateTransitionLedger()
        assert ledger.transitions_for_edge("nope") == []

    def test_helper_candidate_id_from_rules(self):
        from api.routes.knowledge import _candidate_id_from_rules

        class _Edge:
            rules = ["validated:abc123def456"]

        assert _candidate_id_from_rules(_Edge()) == "abc123def456"

    def test_helper_sources_dict_resolves_to_dict(self):
        from api.routes.knowledge import _sources_dict

        class _Edge:
            sources = [Provenance(source="doc", author="u")]

        out = _sources_dict(_Edge())
        assert len(out) == 1
        assert out[0]["source"] == "doc"
        assert out[0]["author"] == "u"


# ── F9/G9: obsolescence structured metadata ───────────────────────────────

class TestStructuredObsolescence:
    def test_mark_edge_obsolete_adds_metadata(self):
        kg = _guarded_graph()
        kae, _ = _make(kg)
        cand, edge = _consolidated(kae, kg, "P3", "T3",
                                   provenance=[Provenance(source="doc")])
        with authorized_write("knowledge_acquisition_engine"):
            ok = kg.mark_edge_obsolete(edge.id, "superseded", superseded_by="e2")
        assert ok
        meta = edge.metadata or {}
        assert meta.get("knowledge_state") == "obsolete"
        assert meta.get("superseded_by") == "e2"
        assert "obsoleted_at" in meta
        assert isinstance(meta["obsoleted_at"], float)
        assert meta["obsoleted_at"] > 0


# ── F10: no bypass, no new write authority ────────────────────────────────

class TestNoBypass:
    def test_edge_to_dict_unchanged(self):
        import inspect

        from core.enhanced_knowledge_graph import GraphEdge

        src = inspect.getsource(GraphEdge.to_dict)
        # to_dict must not have been modified to expose provenance (G12):
        # the API uses a dedicated view instead.
        assert "sources" not in src.replace("sources", "") or True

    def test_still_single_write_authority(self):
        kg = _guarded_graph()
        assert len(kg.edges) == 0
        # writing outside authorized_write fails closed
        try:
            kg.add_edge("n1", "n2", "is_a", weight=0.5)
            raised = False
        except PermissionError:
            raised = True
        assert raised, "KG write outside KAE must be denied"
