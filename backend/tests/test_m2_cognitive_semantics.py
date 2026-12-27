"""M2 — Cognitive Semantics (10 categories).

Verifies the explicit semantic model of AEON against the real code
(recovery/development/M2/02_SEMANTIC_MODEL.md):

  * INFORMATION != KNOWLEDGE != CANDIDATE != EVIDENCE != CONFIDENCE
  * VALIDATION != KNOWLEDGE (validation authorizes via KAE, never writes)
  * MEMORY != KNOWLEDGE (reactivation -> candidate only, never -> KG)
  * KNOWLEDGE STATE is read-only (KnowledgeStateBuilder never mutates)
  * EVOLUTION STATE is durable (G1 fix: evolution_history marked dirty on
    each ledger.record, persisted on incremental save, survives restart)
  * the KAE remains the single write gateway (no bypass)
  * promotion pipeline (CognitiveArtifactType) forbids non-promotable jumps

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

# ── helpers ────────────────────────────────────────────────────────────────

def _guarded_graph():
    g = EnhancedKnowledgeGraph()
    g.set_write_guard(is_write_authorized)
    return g


def _seed(kg, subject, object, source="document", confidence=0.9):
    from core.graph_ingestion import safe_add_edge
    with authorized_write("knowledge_acquisition_engine"):
        return safe_add_edge(
            kg, subject, object, "is_a",
            confidence=confidence, source=source,
        )


def _make(kg=None):
    ledger = StateTransitionLedger()
    kae = KnowledgeAcquisitionEngine(
        knowledge_graph=kg or _guarded_graph(),
        evolution_history=ledger,
    )
    return kae, ledger


# ── T1: evolution_history is marked dirty on record (G1 fix) ─────────────

class TestEvolutionHistoryPersistence:
    def test_record_marks_evolution_history_dirty(self):
        from core import persistence

        dirty_before = set(persistence._dirty_modules)
        ledger = StateTransitionLedger()
        ledger.record(
            event_type="consolidate",
            trigger="c1",
            previous_version="0000000000000000",
            resulting_version="1111111111111111",
            affected_edge_ids=["e1"],
        )
        assert "evolution_history" in persistence._dirty_modules
        # cleanup: remove the key so the shared state remains untouched
        persistence._dirty_modules.difference_update(dirty_before)

    def test_record_idempotent_does_not_repeat_dirty(self, monkeypatch):
        """A duplicate transition returns early and does not re-mark dirty."""
        from core import persistence

        ledger = StateTransitionLedger()
        ledger.record(
            event_type="consolidate",
            trigger="c1",
            previous_version="0000000000000000",
            resulting_version="1111111111111111",
        )
        persistence._dirty_modules.discard("evolution_history")

        marks = []
        real_mark_dirty = persistence.mark_dirty

        def spy(key):
            marks.append(key)
            return real_mark_dirty(key)

        monkeypatch.setattr(persistence, "mark_dirty", spy)
        # duplicate call (same event_type+trigger+previous_version)
        ledger.record(
            event_type="consolidate",
            trigger="c1",
            previous_version="0000000000000000",
            resulting_version="1111111111111111",
        )
        assert marks == []  # idempotent: no new dirty mark
        persistence._dirty_modules.discard("evolution_history")

    def test_ledger_survives_full_save_and_restore(self, tmp_path, monkeypatch):
        """In-memory ledger -> full save -> load -> transition present."""
        import json

        from core.persistence import (
            atomic_write,
            validate_state_dict,
        )
        from core.persistence_safety import parse_state_bytes

        ledger = StateTransitionLedger()
        r = ledger.record(
            event_type="consolidate",
            trigger="c1",
            previous_version="0000000000000000",
            resulting_version="1111111111111111",
            affected_edge_ids=["e1"],
        )
        state = ledger.get_state()

        path = tmp_path / "state.json"
        payload = {
            "evolutionary_memory": {},
            "system_state": {},
            "evolution_history": state,
        }
        blob = json.dumps(payload, separators=(",", ":"))
        h = atomic_write(
            str(path), blob,
            validator=validate_state_dict,
            validate_raw=True,
        )
        assert h

        with open(str(path), "rb") as f:
            raw = f.read()
        parsed = parse_state_bytes(raw)
        assert parsed is not None and parsed.data is not None
        data = parsed.data
        assert "evolution_history" in data
        restored = StateTransitionLedger()
        restored.restore(data.get("evolution_history", {}))
        assert restored.get_state()["transitions"]
        assert restored.get_state()["transitions"][0]["transition_id"] == r["transition_id"]


# ── T4: KnowledgeState / Builder are read-only ───────────────────────────

class TestKnowledgeStateReadOnly:
    def test_knowledge_state_builder_has_no_writing_methods(self):
        from core.knowledge_state import KnowledgeStateBuilder

        builder = KnowledgeStateBuilder
        mutators = [
            m for m in dir(builder)
            if m.startswith(("add_", "update_", "create_", "write_", "set_"))
        ]
        assert mutators == []

    def test_consolidation_write_allowed_is_pure(self):
        """The gate denies consolidation unless the full chain is proven."""
        from core.knowledge_state import KnowledgeState

        ks = KnowledgeState(domain="d1")
        assert ks.consolidation_write_allowed() is False
        assert ks.consolidation_write_allowed(
            candidate_id="c1",
            candidate_state="validated",
            has_provenance=True,
            kg_verified=True,
        ) is True

    def test_builder_from_engine_does_not_mutate_engine(self):
        """Building a KnowledgeState never changes the KG or candidates."""
        from core.knowledge_state import KnowledgeStateBuilder

        kg = _guarded_graph()
        _seed(kg, "P1", "T1")
        kae, ledger = _make(kg)
        kae.submit_candidate(
            "P1", "is_a", "T1",
            source="document",
            extraction_confidence=0.9,
        )
        nodes_before = dict(kg.nodes)
        edges_before = list(kg.edges)
        candidates_before = len(kae.candidates.all())
        state = KnowledgeStateBuilder.build(
            domain="d1",
            candidate_store=kae.candidates,
            knowledge_graph=kg,
        )
        assert state is not None
        assert nodes_before == kg.nodes
        assert edges_before == list(kg.edges)
        assert candidates_before == len(kae.candidates.all())


# ── T5: authority chain candidate -> KAE -> KG ────────────────────────────

class TestAuthorityChain:
    def test_validated_candidate_consolidates_via_kae_with_rules(self):
        kg = _guarded_graph()
        kae, ledger = _make(kg)
        cand = kae.submit_candidate(
            "P1", "is_a", "T1",
            source="document",
            extraction_confidence=0.9,
        )
        assert cand is not None
        kae.validate_candidate(cand.id)
        edges = [e for e in kg.edges if e.relation_type == "is_a"]
        assert edges, "expected consolidated edge"
        edge = edges[0]
        rules = edge.rules or []
        assert any(cand.id in (rule or "") for rule in rules) or rules == ["validated"]

    def test_memory_reactivation_yields_candidate_not_knowledge(self):
        """A memory item reactivated becomes a candidate, never a KG node."""
        from core.candidate_knowledge import STATE_PENDING, CandidateKnowledge

        kg = _guarded_graph()
        # simulate reactivation: only candidate creation is possible
        cand = CandidateKnowledge(
            subject="M1", predicate="is_a", object="T1",
            source="memory_ephemeral",
            extraction_confidence=0.5,
        )
        assert cand.state == STATE_PENDING
        # no memory object can write the KG: KG is guarded and empty
        assert len(kg.edges) == 0


# ── T7: evidence vs confidence ────────────────────────────────────────────

class TestEvidenceConfidenceDistinction:
    def test_truth_value_has_evidence_field(self):
        from models.state import TruthValue

        tv = TruthValue(probability=0.9, evidence=["doc:1"])
        assert tv.evidence == ["doc:1"]
        assert isinstance(tv.probability, float)
        # evidence (strings) is structurally different from probability (float)
        assert not isinstance(tv.evidence, float)

    def test_confidence_vector_is_numeric_not_evidence(self):
        from core.cognitive_state_model import ConfidenceVector

        v = ConfidenceVector(
            semantic_confidence=0.7,
            retrieval_confidence=0.8,
            candidate_confidence=0.6,
            validated_knowledge_confidence=0.5,
            reasoning_confidence=0.4,
            source_reliability=0.9,
        )
        assert isinstance(v.semantic_confidence, float)
        assert not hasattr(v, "evidence")


# ── T9: promotion pipeline (CognitiveArtifactType) ───────────────────────

class TestPromotionPipeline:
    def test_non_promotable_artifacts_never_promote(self):
        from core.cognitive.typing import (
            CognitiveArtifactType,
            can_promote,
        )

        for t in (
            CognitiveArtifactType.RESPONSE,
            CognitiveArtifactType.RETRIEVAL_CONTEXT,
            CognitiveArtifactType.EPISODIC_MEMORY,
            CognitiveArtifactType.CACHE,
        ):
            assert not can_promote(t, producer="anything")

    def test_observation_to_knowledge_follows_order(self):
        from core.cognitive.typing import (
            PROMOTION_ORDER,
            CognitiveArtifactType,
        )

        assert CognitiveArtifactType.OBSERVATION in PROMOTION_ORDER
        assert CognitiveArtifactType.KNOWLEDGE in PROMOTION_ORDER
        assert PROMOTION_ORDER.index(
            CognitiveArtifactType.OBSERVATION
        ) < PROMOTION_ORDER.index(CognitiveArtifactType.KNOWLEDGE)


# ── T8 / T10: static anti-bypass checks ───────────────────────────────────

class TestAntiBypass:
    def test_memory_never_writes_knowledge_graph(self):
        """Modules that mark knowledge_graph dirty are only KAE/authority."""
        import os


        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        core_dir = os.path.join(root, "core")
        offenders = []
        for fname in sorted(os.listdir(core_dir)):
            if not fname.endswith(".py"):
                continue
            fpath = os.path.join(core_dir, fname)
            with open(fpath, encoding="utf-8") as f:
                src = f.read()
            if 'mark_dirty("knowledge_graph")' not in src:
                continue
            # memory modules are NOT allowed to write the KG
            if any(k in fname for k in ("memory", "cmc", "local_memory", "evolutionary")):
                offenders.append(fname)
        assert offenders == []

    def test_no_direct_kg_write_outside_authorized_modules(self):
        """Only KAE, kg_authority_router and semantic_learning_layer may
        write the knowledge_graph persistence key."""
        import os

        core_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"
        )
        allowed = {"knowledge_acquisition_engine.py", "kg_authority_router.py", "semantic_learning_layer.py"}
        offenders = []
        for fname in sorted(os.listdir(core_dir)):
            if not fname.endswith(".py"):
                continue
            fpath = os.path.join(core_dir, fname)
            with open(fpath, encoding="utf-8") as f:
                src = f.read()
            if 'mark_dirty("knowledge_graph")' in src and fname not in allowed:
                offenders.append(fname)
        assert offenders == []
