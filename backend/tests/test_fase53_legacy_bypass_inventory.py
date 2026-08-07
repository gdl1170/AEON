"""FASE 5.3.D — Legacy bypass inventory (documentation, migration-tracked).

Classifies the legacy bypass points where memory/confidence can create a
"consolidated" impression without the validated chain:

  1. web_files.py                 — `memory.consolidated.add(item)` with
                                    confidence=0.8, verified=True
                                    → MIGRATED in FASE 5.11 (flag-protected
                                    FileKnowledgeRouter; marker removed)
  2. cognitive_memory_controller.py store() — confidence>0.6 -> consolidated
                                    (promotion by threshold, no chain)
                                    → MIGRATED in FASE 5.12 (flag-protected
                                    CognitiveMemoryRouter; marker removed)
  3. conversation_learning.py consolidate_knowledge() — direct
                                    `memory.consolidated.add(item)`
                                    → MIGRATED in FASE 5.13 (flag-protected
                                    ConversationKnowledgeRouter; marker removed)

All three documented consolidated-memory bypasses are now migrated. FASE 5.14
migrated the residual class — the KG writes outside the KAE (semantic_learning_layer
``_w_node`` / ``_w_edge`` and cognitive_learning_controller ``_update_ontology`` /
``_handle_contradiction``) — through the flag-protected KGWriteRouter.
"""
from __future__ import annotations

import pathlib

REPO = pathlib.Path(__file__).resolve().parents[2]

BY_PASS_POINTS = {}


def _read(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def test_cognitive_memory_controller_store_migrated_in_fase512():
    src = _read("backend/core/cognitive_memory_controller.py")
    # FASE 5.12 removed the confidence-threshold promotion: the legacy marker
    # is gone and the shared-memory write routes through the router.
    assert "consolidated.add(item) if confidence > 0.6" not in src
    assert "CognitiveMemoryRouter" in src


def test_web_files_bypass_migrated_in_fase511():
    src = _read("backend/api/routes/web_files.py")
    # FASE 5.11 removed the direct consolidated write: the legacy markers are
    # gone and the upload path now routes through the flag-protected router.
    assert "memory.consolidated.add(item)" not in src
    assert "verified=True" not in src
    assert "confidence=0.8" not in src
    assert "FileKnowledgeRouter" in src


def test_conversation_learning_migrated_in_fase513():
    src = _read("backend/core/conversation_learning.py")
    # FASE 5.13 removed the direct consolidated write: the legacy marker is
    # gone and the consolidation path now routes through the flag-protected
    # router (OFF reproduces the legacy behaviour, ON requires the chain).
    assert "self.memory.consolidated.add(item)" not in src
    assert "ConversationKnowledgeRouter" in src


def test_semantic_learning_layer_migrated_in_fase514():
    src = _read("backend/core/semantic_learning_layer.py")
    # FASE 5.14 removed the direct KG writes: the legacy markers are gone and
    # the write path routes through the flag-protected KG authority router.
    assert "return safe_add_node(" not in src
    assert "return safe_add_edge(" not in src
    assert "_kg_router" in src


def test_cognitive_learning_controller_migrated_in_fase514():
    src = _read("backend/core/cognitive_learning_controller.py")
    # FASE 5.14 removed the direct KG writes: the legacy markers are gone and
    # the write path routes through the flag-protected KG authority router.
    assert "safe_add_node(" not in src
    assert "safe_add_edge(" not in src
    assert "_kg_router" in src


def test_inventory_classifications_are_distinct_and_complete():
    # All documented consolidated-memory bypass points are migrated; the
    # KG-writes-outside-KAE class was migrated in FASE 5.14.
    assert BY_PASS_POINTS == {}


def test_bypass_points_are_only_documented_not_fixed():
    """5.3.D is documentation-only: no bypass remains to be documented as open.
    Each migrated point carries its router marker, never a 'fase53' fix tag."""
    for name, spec in BY_PASS_POINTS.items():
        src = _read(spec["path"])
        assert spec["target"] in src, f"{name} bypass still present"
        # No 'fase53' or 'fixed' markers may have been introduced there.
        assert "fase53" not in src
    # Sanity: the routers exist and are flag-protected.
    assert "ConversationKnowledgeRouter" in _read("backend/core/conversation_knowledge_router.py")
    assert "CognitiveMemoryRouter" in _read("backend/core/cognitive_memory_router.py")
    assert "FileKnowledgeRouter" in _read("backend/core/file_knowledge_router.py")
    assert "KGWriteRouter" in _read("backend/core/kg_authority_router.py")
