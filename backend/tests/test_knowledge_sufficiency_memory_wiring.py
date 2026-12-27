"""FASE 26.3 — KnowledgeSufficiencyEngine memory wiring verification.

Verifies that the KnowledgeSufficiencyEngine receives the real memory
instance through the StateManager initialization chain.
"""

import time

import pytest

from core.evolutionary_memory import KnowledgeItem
from core.knowledge_sufficiency_engine import KnowledgeSufficiencyEngine
from core.state_manager import get_state


@pytest.fixture(autouse=True)
def _reset_state():
    """Ensure a fresh state for each test."""
    get_state().reset()
    yield


class TestKnowledgeSufficiencyMemoryWiring:

    # ── KSW-01: same memory instance ───────────────────────────────────────
    def test_sufficiency_engine_receives_same_memory_instance(self):
        state = get_state()
        suff_engine = state.cognitive_router._sufficiency
        assert suff_engine is state.sufficiency_engine
        assert suff_engine._memory is state.memory

    # ── KSW-02: identity check ─────────────────────────────────────────────
    def test_sufficiency_memory_identity_matches_state_memory(self):
        state = get_state()
        assert state.sufficiency_engine._memory is state.memory

    # ── KSW-03: real memory item visible via sufficiency engine ────────────
    def test_real_memory_item_visible_to_sufficiency_engine(self):
        state = get_state()
        embed_fn = state.engine.embed_text

        content = "The capital of Spain is Madrid. Spain is a European country."
        emb = embed_fn(content)

        item = KnowledgeItem(
            id="ksw_03_test_item",
            content=content,
            embedding=emb,
            confidence=0.85,
            creation_time=time.time(),
            last_access=time.time(),
            access_count=1,
            source="test:ksw_03",
            verified=True,
            knowledge_state="validated",
        )
        state.memory.ephemeral.add(item)

        query = "What is the capital of Spain?"
        q_emb = embed_fn(query)

        results = state.sufficiency_engine._search_memory(q_emb, top_k=5)
        assert len(results) >= 1
        assert any("spain" in (getattr(r, "content", "") or "").lower() for r in results)

    # ── KSW-04: _search_memory returns non-empty when real match exists ────
    def test_search_memory_returns_nonempty_for_real_match(self):
        state = get_state()
        embed_fn = state.engine.embed_text

        content = "Norway is a Nordic country in Scandinavia."
        emb = embed_fn(content)

        item = KnowledgeItem(
            id="ksw_04_test_item",
            content=content,
            embedding=emb,
            confidence=0.9,
            creation_time=time.time(),
            last_access=time.time(),
            access_count=1,
            source="test:ksw_04",
            verified=True,
            knowledge_state="validated",
        )
        state.memory.ephemeral.add(item)

        q_emb = embed_fn("Tell me about Norway")
        results = state.sufficiency_engine._search_memory(q_emb, top_k=5)
        assert len(results) > 0

    # ── KSW-05: evaluate() can produce knowledge_available=True ────────────
    def test_evaluate_produces_knowledge_available_true(self):
        state = get_state()
        embed_fn = state.engine.embed_text

        content = "Italy is a Mediterranean country. Its capital is Rome."
        emb = embed_fn(content)

        item = KnowledgeItem(
            id="ksw_05_test_item",
            content=content,
            embedding=emb,
            confidence=0.8,
            creation_time=time.time(),
            last_access=time.time(),
            access_count=1,
            source="test:ksw_05",
            verified=True,
            knowledge_state="validated",
        )
        state.memory.ephemeral.add(item)

        q_emb = embed_fn("Tell me about Italy")
        result = state.sufficiency_engine.evaluate("Tell me about Italy", q_emb)

        assert result["knowledge_available"] is True
        assert result["confidence"] >= 0.0
        assert result["details"]["memory_matches"] >= 1

    # ── KSW-06: with genuinely insufficient memory, stays False ────────────
    def test_evaluate_returns_false_when_memory_genuinely_insufficient(self):
        state = get_state()
        embed_fn = state.engine.embed_text

        q_emb = embed_fn("Explain quantum chromodynamics in detail")
        result = state.sufficiency_engine.evaluate(
            "Explain quantum chromodynamics in detail", q_emb
        )

        assert result["knowledge_available"] is False
        assert result["details"]["memory_matches"] == 0

    # ── KSW-07: sufficiency gate blocks reasoning when knowledge insufficient
    def test_sufficiency_gate_blocks_when_knowledge_insufficient(self):
        state = get_state()
        embed_fn = state.engine.embed_text
        router = state.cognitive_router

        q_emb = embed_fn("Explain quantum chromodynamics in detail")
        suff = router._run_sufficiency(
            "Explain quantum chromodynamics in detail", q_emb,
            ["quantum", "chromodynamics"]
        )
        assert suff.get("knowledge_available") is False

    # ── KSW-08: no bypass — sufficiency engine must be real ────────────────
    def test_sufficiency_engine_is_not_mock_or_none(self):
        state = get_state()
        suff = state.cognitive_router._sufficiency
        assert suff is not None
        assert isinstance(suff, KnowledgeSufficiencyEngine)
        assert suff._memory is not None
