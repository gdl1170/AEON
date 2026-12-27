"""RC-10 FASE C — the validation gate must receive the text the fact came FROM.

Measured defect (before the remedy): ``SourceContinuum._extract_unit`` passed
``f"{rec.origin} [unit:{unit.index}]"`` to ``submit_extracted_knowledge(...,
context=...)``. ``concept_validation_layer._document_independence`` counts
occurrences of the label inside the context, so with the region label every
label scored 0.35 and a real noun fell under the 0.55 floor: a fact that is
verbatim in the source was dropped at submission time. Measured example:

    "Il Sole è una stella."      context = sentence -> accepted
    ("Sole", "is_a", "stella")   context = region label -> "oggetto 'stella'
                                 non valido" (0.537 < 0.55)

The remedy changes the CONTEXT only: no threshold, no score, no predicate, no
producer. These tests pin that, and they are written so that reverting the
context to the region label (or "fixing" the symptom by lowering ``min_score``)
turns them red.
"""

from __future__ import annotations

import ast
import inspect
from pathlib import Path

import pytest

from core import source_continuum as sc_mod
from core.source_continuum import SourceContinuum, SourceRecord, SourceUnit

REPO_BACKEND = Path(__file__).resolve().parents[1]
SOURCE_CONTINUUM_PATH = REPO_BACKEND / "core" / "source_continuum.py"


# ── fakes (only the surface ``_extract_unit`` touches) ─────────────────────

class _FakeExtraction:
    relations = ("Sole is_a stella",)
    concepts: tuple = ()
    entities: tuple = ()


class _FakeAcquisition:
    """Minimal KAE stand-in: has ``submit_candidate``, no candidates, no KG."""

    submit_candidate = staticmethod(lambda *a, **k: None)
    candidates = None
    _kg = None


class _Recorder:
    def __init__(self, summary=None):
        self.calls = []
        self.summary = summary or {"candidate_ids": [], "duplicate_ids": [],
                                   "candidates_duplicated": 0}

    def __call__(self, acquisition, result, **kwargs):
        self.calls.append(kwargs)
        return self.summary


def _record(origin="RC10 prose corpus (Italian free text)", source_type="file"):
    return SourceRecord(source_id="src_test", origin=origin, source_type=source_type)


def _run(monkeypatch, texts, origin=None):
    """Run ``_extract_unit`` for each text, capturing the context passed."""
    rec = _record() if origin is None else _record(origin=origin)
    recorder = _Recorder()
    monkeypatch.setattr(sc_mod, "extract_knowledge", lambda text, source=None: _FakeExtraction(),
                        raising=False)
    import core.knowledge_extraction as ke

    monkeypatch.setattr(ke, "extract_knowledge",
                        lambda text, source=None: _FakeExtraction(), raising=True)
    monkeypatch.setattr(ke, "submit_extracted_knowledge", recorder, raising=True)

    sc = SourceContinuum(acquisition=_FakeAcquisition())
    for i, text in enumerate(texts):
        unit = SourceUnit(index=i, text=text)
        sc._extract_unit(rec, unit, reason="test")
    return recorder.calls


def _region_label(rec, index):
    """The exact pre-remedy context format, reproduced for comparison only."""
    return f"{rec.origin} [unit:{index}]"


# ── the wiring ────────────────────────────────────────────────────────────

def test_context_passed_to_the_gate_is_the_unit_text(monkeypatch):
    sentence = "Il Sole è una stella."
    calls = _run(monkeypatch, [sentence])
    assert len(calls) == 1
    assert calls[0]["context"] == sentence


def test_context_is_not_the_region_label(monkeypatch):
    sentence = "Il Sole è una stella."
    calls = _run(monkeypatch, [sentence])
    rec = _record()
    context = calls[0]["context"]
    assert context != _region_label(rec, 0)
    assert "[unit:" not in context
    assert rec.origin not in context


def test_context_is_the_text_of_its_own_unit(monkeypatch):
    texts = ["Il Sole è una stella.", "La Luna è un satellite.", "Il cuore pompa il sangue."]
    calls = _run(monkeypatch, texts)
    assert [c["context"] for c in calls] == texts
    assert len(set(c["context"] for c in calls)) == 3


def test_context_is_not_truncated(monkeypatch):
    sentence = "Il Sole è una stella. " + ("parola " * 80) + "La Luna è un satellite."
    assert len(sentence) > 200
    calls = _run(monkeypatch, [sentence])
    assert calls[0]["context"] == sentence
    assert calls[0]["context"].endswith("La Luna è un satellite.")


def test_context_survives_an_origin_that_equals_the_text(monkeypatch):
    sentence = "Il Sole è una stella."
    calls = _run(monkeypatch, [sentence], origin=sentence)
    assert calls[0]["context"] == sentence


def test_empty_unit_is_never_submitted(monkeypatch):
    calls = _run(monkeypatch, ["", "   ", "Il Sole è una stella."])
    assert len(calls) == 1
    assert calls[0]["context"] == "Il Sole è una stella."


def test_the_remedy_changed_the_context_and_nothing_else(monkeypatch):
    calls = _run(monkeypatch, ["Il Sole è una stella."])
    kwargs = calls[0]
    # the keyword set is unchanged: no new validation input was invented
    assert set(kwargs) == {"source", "context", "confidence_bonus", "source_id"}
    assert kwargs["confidence_bonus"] == 0.2          # canonical file-pipeline value
    assert kwargs["source"] == "file:RC10 prose corpus (Italian free text)"
    assert kwargs["source_id"] == "src_test"


def test_context_is_deterministic(monkeypatch):
    texts = ["Il Sole è una stella."]
    first = _run(monkeypatch, texts)[0]["context"]
    second = _run(monkeypatch, texts)[0]["context"]
    assert first == second == texts[0]


# ── the measured reason the wire matters ──────────────────────────────────

def test_sentence_context_admits_a_fact_the_region_label_refuses():
    from core.relation_validator import RelationValidator

    rv = RelationValidator()
    sentence = "Il Sole è una stella."
    label = "RC10 prose corpus (Italian free text) [unit:0]"

    ok_sentence, reason_sentence, _canon = rv.validate_triple(
        "Sole", "is_a", "stella", context=sentence)
    ok_label, reason_label, _canon = rv.validate_triple(
        "Sole", "is_a", "stella", context=label)

    assert ok_sentence is True, reason_sentence
    assert ok_label is False, reason_label


def test_the_floor_was_not_lowered_to_make_the_fact_pass():
    from core.concept_validation_layer import ConceptValidationLayer

    layer = ConceptValidationLayer()
    assert float(getattr(layer, "min_score")) == pytest.approx(0.55)


# ── structural pins (a revert cannot pass silently) ───────────────────────

def _submit_calls(tree):
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            name = getattr(fn, "id", None) or getattr(fn, "attr", None)
            if name == "submit_extracted_knowledge":
                out.append(node)
    return out


def test_single_submit_call_site_and_context_is_not_a_formatted_label():
    tree = ast.parse(SOURCE_CONTINUUM_PATH.read_text(encoding="utf-8"))
    calls = _submit_calls(tree)
    assert len(calls) == 1
    kwargs = {kw.arg: kw.value for kw in calls[0].keywords}
    assert "context" in kwargs
    # an f-string / concatenation / .format() would mean the region label is back
    assert isinstance(kwargs["context"], (ast.Name, ast.Attribute)), ast.dump(kwargs["context"])


def _code_only(source: str) -> str:
    """Source with comments and string literals removed (tokenize-based).

    The remedy is a *code* property; a comment may legitimately mention the old
    format (this module does, to explain what was wrong) and must not count.
    """
    import io
    import tokenize

    out = []
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type in (tokenize.COMMENT, tokenize.STRING):
            continue
        out.append(tok.string)
    return " ".join(out)


def test_no_region_label_construction_remains_in_the_extraction_path():
    source = inspect.getsource(SourceContinuum._extract_unit)
    code = _code_only(source)
    assert "[unit:" not in code
    assert "region_context" not in code
