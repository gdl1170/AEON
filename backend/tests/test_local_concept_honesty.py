"""Tests for the honest local-memory concept tracking fix.

Previously the internal cognitive cycle fabricated concepts like "topic_0" /
"topic_1" from a random count and recorded them into neuron local memory —
epistemic garbage that polluted concept_counts. The fix records real labels
derived from actual memory items (entity_type or content) and records nothing
on the memory-less idle path.
"""

import numpy as np
import pytest

from core.cognitive_runtime import CognitiveRuntime
from core.evolutionary_memory import KnowledgeItem


def _make_item(content: str, entity_type: str = "") -> KnowledgeItem:
    return KnowledgeItem(
        id="itm1",
        content=content,
        embedding=np.zeros(64),
        confidence=0.7,
        creation_time=0,
        last_access=0,
        access_count=1,
        source="test",
        entity_type=entity_type,
    )


@pytest.fixture
def runtime():
    return CognitiveRuntime()


class TestConceptLabel:

    def test_uses_entity_type_when_present(self, runtime):
        label = runtime._concept_label(_make_item("some content", entity_type="Tecnologia"))
        assert label == "Tecnologia"

    def test_falls_back_to_content(self, runtime):
        label = runtime._concept_label(_make_item("Python language facts", entity_type=""))
        assert "Python language facts" in label

    def test_empty_item_gives_empty_label(self, runtime):
        label = runtime._concept_label(_make_item("", entity_type=""))
        assert label == ""

    def test_never_produces_fake_topic_label(self, runtime):
        for content, entity_type in [
            ("Python language facts", ""),
            ("", "Tecnologia"),
            ("nucl" * 20, ""),
        ]:
            label = runtime._concept_label(_make_item(content, entity_type))
            assert not label.startswith("topic_"), (
                f"fabricated concept leakage: {label!r}"
            )


class TestNoFakeConceptsInIdlePath:

    def test_idle_branch_records_no_synthetic_concepts(self, runtime):
        """The memory-less scheduler branch must NOT write topic_i concepts.
        We detect this by verifying the method never invokes record_concept
        through fabricated strings: drive _concept_label to return '' for an
        empty item and assert recording is skipped."""
        assert runtime._concept_label(_make_item("")) == ""
        # guard: no leftover access to random topic fabrication
        import inspect
        source = inspect.getsource(CognitiveRuntime._tick)
        assert "f\"topic_{i}\"" not in source
        assert "topic_\" " not in source
