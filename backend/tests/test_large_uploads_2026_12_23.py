"""A large upload must not take minutes nor starve the questions asked meanwhile.

Measured on a 45 MB PDF (1.3M characters): 5 minutes, 85% of them spent looking
for example sentences of concepts that are then dropped, and /ask from 0.1 s to
about 14 s while it ran.
"""
import sys

from aeon_core.import_engine.concept_extractor import ConceptExtractor

from core.concept_learning_engine import ConceptLearningEngine
from core.knowledge_extraction import _hint_is_nominal


class _Counted(str):
    lowered = 0

    def lower(self):
        _Counted.lowered += 1
        return str.lower(self)


def _book(n=300):
    alphabet = "abcdefghilmnopqrstuvz"
    names = [a + "ora" + b + "elo" for a in alphabet for b in alphabet][:n]
    raw = [f"Il modulo {x} usa il registro {x} e il modulo {x} controlla." for x in names]
    raw += ["Il registro centrale conserva i dati del registro centrale."] * 5
    return raw


def _expected(label, sentences):
    return [s for s in sentences if label.lower() in s.lower()][:3]


def test_import_extractor_reads_each_sentence_a_fixed_number_of_times():
    raw = _book()
    sentences = [_Counted(s) for s in raw]
    _Counted.lowered = 0
    concepts = ConceptExtractor()._extract_concepts(" ".join(raw), sentences)
    assert _Counted.lowered <= 2 * len(sentences)
    assert len(concepts) == 50
    assert [c.sentences for c in concepts] == [_expected(c.label, raw) for c in concepts]
    assert [c.frequency for c in concepts] == sorted((c.frequency for c in concepts), reverse=True)


def test_concept_learning_reads_each_sentence_a_fixed_number_of_times():
    raw = _book()
    sentences = [_Counted(s) for s in raw]
    engine = ConceptLearningEngine.__new__(ConceptLearningEngine)
    engine._extract_relations_from_sentences = lambda _s, _c: []
    _Counted.lowered = 0
    concepts, _ = engine._extract_concepts_and_relations(" ".join(raw), sentences, [], [])
    assert _Counted.lowered <= 2 * len(sentences)
    assert len(concepts) == 80
    assert [c["sentences"] for c in concepts] == [_expected(c["label"], raw) for c in concepts]


def test_hint_search_stays_inside_its_window():
    class Text(str):
        def rfind(self, sep, a, b):
            assert b - a <= 120
            return str.rfind(self, sep, a, b)

        def find(self, sep, a, b=None):
            assert b is not None and b - a <= 160
            return str.find(self, sep, a, b)

    text = Text("x" * 5000 + ". Nella regione cresce il grano " + "y" * 5000)
    pos = str.index(text, "regione")
    assert _hint_is_nominal(text, pos, "regione")
    # a separator between the hint and the position still closes the window
    text = Text("Nella regione. Milano cresce " + "y" * 5000)
    assert not _hint_is_nominal(text, str.index(text, "Milano"), "regione")


def test_questions_do_not_wait_a_full_turn_of_a_busy_thread():
    import main  # noqa: F401

    assert sys.getswitchinterval() <= 0.0005
