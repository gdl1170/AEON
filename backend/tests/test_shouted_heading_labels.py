"""An all-capitals multi-word phrase is a heading, never a concept.

Measured 2026-11-07 on the canonical: "COGNITIVE PROFILE ANALYSIS", "JWT MUST"
and "FUTURE REUSE" are validated candidates taken from comment headings in
ingested Python files.
"""
import pytest

from core.knowledge_extraction import extract_knowledge, is_noise_label


@pytest.mark.parametrize("label", ["COGNITIVE PROFILE ANALYSIS", "JWT MUST", "FUTURE REUSE",
                                   "NOTE BENE", "TODO FIX ASAP"])
def test_shouted_phrases_are_noise(label):
    assert is_noise_label(label)


@pytest.mark.parametrize("label", ["NATO", "USA", "AEON", "New York", "Python",
                                   "Ultimate Raspberry", "JavaScript", "OpenStreetMap"])
def test_names_and_acronyms_are_kept(label):
    assert not is_noise_label(label)


def test_a_heading_never_becomes_a_relation_subject():
    r = extract_knowledge("COGNITIVE PROFILE ANALYSIS è una sezione del report.", source="file:x.py")
    assert all(rel.subject != "COGNITIVE PROFILE ANALYSIS" for rel in r.relations)


def test_an_acronym_subject_still_extracts():
    r = extract_knowledge("La NATO ha sede a Bruxelles.", source="web:x")
    assert any(rel.subject == "NATO" and rel.object == "Bruxelles" for rel in r.relations)
