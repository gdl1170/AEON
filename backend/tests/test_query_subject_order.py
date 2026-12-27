"""The concept a question names first is its subject."""
from core.semantic_query_understanding import ResolvedConcept, SemanticQueryUnderstanding


def _concept(label, score):
    return ResolvedConcept(query_term=label, label=label, node_id=label, match_quality="exact",
                           score=score, confidence=0.5, consolidation_score=0.0)


def _order(query, *concepts):
    ranked = sorted(concepts, key=lambda c: SemanticQueryUnderstanding._rank_key(c, query))
    return [c.label for c in ranked]


def test_first_named_concept_leads_whatever_the_score():
    assert _order("Perché Ultimate Raspberry usa Linux?",
                  _concept("Linux", 0.9), _concept("Ultimate Raspberry", 0.5)) == ["Ultimate Raspberry", "Linux"]


def test_named_concepts_precede_similar_ones():
    assert _order("cos'è Roma?", _concept("Romanità", 0.99), _concept("Roma", 0.2)) == ["Roma", "Romanità"]


def test_a_word_inside_another_is_not_a_naming():
    assert _order("cos'è la Romanità?", _concept("Roma", 0.9), _concept("Latino", 0.95)) == ["Latino", "Roma"]


def test_similar_concepts_keep_score_order():
    assert _order("una domanda", _concept("A", 0.3), _concept("B", 0.8)) == ["B", "A"]


def test_longer_label_wins_at_the_same_position():
    assert _order("cos'è Python 3?", _concept("Python", 0.9), _concept("Python 3", 0.5)) == ["Python 3", "Python"]


def test_order_ignores_case():
    assert _order("usa linux o windows?", _concept("Windows", 0.9), _concept("Linux", 0.1)) == ["Linux", "Windows"]
