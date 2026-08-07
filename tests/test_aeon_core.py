from __future__ import annotations

from typing import Any, Dict, List

import pytest

from aeon_core import create_default_core
from aeon_core.cognitive_object import CognitiveObject, ObjectType


class TestCreateDefaultCore:
    def test_creates_core(self):
        core = create_default_core()
        assert core is not None
        assert core.language is not None
        assert core.concepts is not None
        assert core.memory is not None
        assert core.graph is not None
        assert core.inference is not None
        assert core.evaluator is not None
        assert core.ethics is not None

    def test_process_text_acqua(self):
        core = create_default_core()
        text = (
            "L'acqua congela a 0 gradi C. "
            "L'acqua bolle a 100 gradi C. "
            "L'acqua è un liquido."
        )
        results = core.process_text(text)
        assert len(results) > 0

    def test_query_acqua(self):
        core = create_default_core()
        core.process_text("L'acqua congela a 0 gradi C.")
        result = core.query("acqua")
        assert result is not None
        assert "object" in result
        assert "evaluation" in result

    def test_query_unknown(self):
        core = create_default_core()
        result = core.query("inesistente")
        assert result is None

    def test_get_statistics(self):
        core = create_default_core()
        core.process_text("L'acqua bolle a 100 gradi C.")
        stats = core.get_statistics()
        assert "memory" in stats
        assert "graph" in stats
        assert "ethics" in stats

    def test_get_history(self):
        core = create_default_core()
        core.process_text("L'acqua congela a 0 gradi C.")
        history = core.get_history()
        assert len(history) > 0


class TestAcquaScenario:
    def test_acqua_extraction(self):
        core = create_default_core()
        text = (
            "L'acqua congela a 0 gradi C. "
            "L'acqua bolle a 100 gradi C. "
            "L'acqua è un liquido."
        )
        results = core.process_text(text)
        concepts = set()
        facts = set()
        for r in results:
            obj = r["object"]
            if obj.type == ObjectType.CONCEPT:
                concepts.add(obj.concept)
            elif obj.type == ObjectType.FACT:
                facts.add(obj.concept)
        assert "acqua" in concepts or "liquido" in concepts
        assert any("freezing_point" in f for f in facts) or any("boiling_point" in f for f in facts)

    def test_acqua_deduction(self):
        core = create_default_core()
        core.process_text(
            "L'acqua congela a 0 gradi C. "
            "L'acqua bolle a 100 gradi C."
        )
        obj = core.graph.find_by_concept("acqua")
        if obj:
            all_objects = core.graph.get_all()
            deductions = core.inference.deduce(all_objects)
            assert isinstance(deductions, list)

    def test_full_pipeline_roundtrip(self):
        core = create_default_core()
        text = (
            "L'acqua congela a 0 gradi C. "
            "L'acqua bolle a 100 gradi C. "
            "L'acqua è un liquido."
        )
        core.process_text(text)
        query = core.query("acqua")
        assert query is not None
        eval_result = query["evaluation"]
        assert "confidence" in eval_result
        assert "knowledge_level" in eval_result
        assert eval_result["confidence"] >= 0.0
