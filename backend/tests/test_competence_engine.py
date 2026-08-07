"""CompetenceEngine tests (spec v6.0 s.10-s.11).

A competence is derived from consolidation level + real evidence
(concepts, relations, procedures, examples), never from word matching.
"""

import pytest

from core.competence_engine import (
    COMPETENCE_CODE,
    COMPETENCE_DEBUG,
    COMPETENCE_DOCS,
    COMPETENCE_EXERCISES,
    COMPETENCE_EXPLAIN,
    COMPETENCE_TEACH,
    COMPETENCE_TUTORIAL,
    CompetenceEngine,
)
from core.domain_knowledge import KnowledgeProfile


def _profile(confidence=0.8, consolidation=None, concepts=5, relations=2,
             procedures=1, examples=2, definition=True):
    sources = [{"type": "procedura", "content": f"proc{i}", "confidence": 0.7}
               for i in range(procedures)]
    sources += [{"type": "memoria", "content": f"mem{i}", "confidence": 0.7}
                for i in range(max(0, 6 - procedures))]
    return KnowledgeProfile(
        name="Python",
        confidence=confidence,
        consolidation=consolidation if consolidation is not None else confidence * 100,
        related_concepts=[f"c{i}" for i in range(concepts)],
        relations=[{"source": "a", "relation": "r", "target": f"t{i}"}
                   for i in range(relations)],
        sources=sources,
        examples=[f"e{i}" for i in range(examples)],
        definition="def" if definition else "",
    )


class TestCompetenceEngine:
    def test_rich_domain_has_available_competences(self):
        engine = CompetenceEngine()
        records = engine.evaluate("Python", _profile(consolidation=78.0))
        by_name = {r.competence: r for r in records}
        assert set(by_name) == {
            COMPETENCE_EXPLAIN, COMPETENCE_CODE, COMPETENCE_DEBUG,
            COMPETENCE_TEACH, COMPETENCE_EXERCISES, COMPETENCE_DOCS,
            COMPETENCE_TUTORIAL,
        }
        assert by_name[COMPETENCE_EXPLAIN].available is True
        assert by_name[COMPETENCE_EXPLAIN].level >= 60.0

    def test_poor_domain_has_no_available_competences(self):
        engine = CompetenceEngine()
        records = engine.evaluate(
            "Sconosciuto",
            _profile(confidence=0.2, consolidation=15.0, concepts=1,
                     relations=0, procedures=0, examples=0, definition=False),
        )
        assert all(r.available is False for r in records)

    def test_can_do_teach_below_threshold(self):
        engine = CompetenceEngine(threshold=60.0)
        result = engine.can_do("Python", _profile(consolidation=40.0), COMPETENCE_TEACH)
        assert result["available"] is False
        assert result["level"] < result["threshold"]
        assert result["consolidation"] == 40.0

    def test_can_do_teach_above_threshold(self):
        engine = CompetenceEngine(threshold=60.0)
        result = engine.can_do("Python", _profile(consolidation=82.0), COMPETENCE_TEACH)
        assert result["available"] is True
        assert result["level"] >= 60.0

    def test_competence_not_just_word_presence(self):
        poor = _profile(consolidation=70.0, concepts=1, relations=0,
                        procedures=0, examples=0)
        rich = _profile(consolidation=70.0)
        engine = CompetenceEngine()
        poor_teach = engine.can_do("Python", poor, COMPETENCE_TEACH)
        rich_teach = engine.can_do("Python", rich, COMPETENCE_TEACH)
        assert rich_teach["level"] > poor_teach["level"]

    def test_record_to_dict(self):
        engine = CompetenceEngine()
        records = engine.evaluate("Python", _profile())
        data = records[0].to_dict()
        assert set(data) == {"domain", "competence", "level", "available", "evidence"}
