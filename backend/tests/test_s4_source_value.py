"""S4 — source_value: sources that won a strategy are counted and ranked.

Turns assimilation into source feedback: knowledge_reuse records per-source
usage and how often the source was *decisive* (confidence improved or error
decreased across the reuse), persisted with the store.
"""
import tempfile

import pytest

from core.knowledge_reuse import KnowledgeReuseStore


@pytest.fixture()
def store(tmp_path) -> KnowledgeReuseStore:
    return KnowledgeReuseStore(data_dir=str(tmp_path))


class TestSourceValue:
    def test_unknown_source_value_zero(self, store):
        v = store.source_value("nope://404")
        assert v["uses"] == 0 and v["decisive_wins"] == 0 and v["value"] == 0.0

    def test_decisive_source_accumulates_wins(self, store):
        store.record_usage(concept_label="python", source_id="file://a.py",
                           confidence_before=0.4, confidence_after=0.9)
        store.record_usage(concept_label="python", source_id="file://a.py",
                           error_before=0.7, error_after=0.3)
        store.record_usage(concept_label="python", source_id="file://a.py",
                           confidence_before=0.5, confidence_after=0.4)
        v = store.source_value("file://a.py")
        assert v["uses"] == 3
        assert v["decisive_wins"] == 2
        assert v["value"] == pytest.approx(2 / 3, abs=1e-3)

    def test_no_measurement_is_not_decisive(self, store):
        store.record_usage(concept_label="c", source_id="url://x")
        v = store.source_value("url://x")
        assert v["uses"] == 1 and v["decisive_wins"] == 0 and v["value"] == 0.0

    def test_ranked_top_sources(self, store):
        store.record_usage(concept_label="a", source_id="weak",
                           confidence_before=0.5, confidence_after=0.6)
        for _ in range(3):
            store.record_usage(concept_label="b", source_id="strong",
                               confidence_before=0.3, confidence_after=0.9)
        top = store.top_sources(n=5)
        assert top[0]["source_id"] == "strong"
        assert top[0]["decisive_wins"] == 3
        assert [t["source_id"] for t in top[:2]] == ["strong", "weak"]

    def test_persisted_across_reload(self, store, tmp_path):
        store.record_usage(concept_label="x", source_id="persisted://s1",
                           confidence_before=0.2, confidence_after=0.8)
        again = KnowledgeReuseStore(data_dir=str(tmp_path))
        v = again.source_value("persisted://s1")
        assert v["decisive_wins"] == 1
        assert v["uses"] == 1

    def test_roundtrip_restore(self, store):
        store.record_usage(concept_label="y", source_id="r://1",
                           confidence_before=0.1, confidence_after=0.9)
        d = store.to_dict()
        fresh = KnowledgeReuseStore(data_dir=tempfile.mkdtemp())
        fresh.restore(d)
        assert fresh.source_value("r://1")["decisive_wins"] == 1
        assert "source_stats" in d
