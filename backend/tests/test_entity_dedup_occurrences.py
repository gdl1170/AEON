"""Merging two entity spellings must not crash extraction.

Recovery trial 2026-11-07: SourceContinuum answered 500 on the Alfabit book
(unit 6 of 224). SemanticNormalizer.deduplicate merged "Dall'Opera d'arte" and
"Opera d'arte" and stamped "occurrences" on the merged dict, a field only
concepts carry; ExtractedEntity(**dict) raised TypeError and the whole unit,
then the whole source, failed.
"""
from core.knowledge_extraction import ExtractedConcept, ExtractedEntity, SemanticNormalizer, extract_knowledge


def test_merged_entities_keep_only_entity_fields():
    merged = SemanticNormalizer().deduplicate(
        [ExtractedEntity("Dall’Opera d’arte").to_dict(), ExtractedEntity("Opera d’arte").to_dict()],
        "name")
    assert len(merged) == 1
    ExtractedEntity(**merged[0])


def test_merged_concepts_still_count_occurrences():
    a = ExtractedConcept(label="Python").to_dict()
    b = ExtractedConcept(label="python").to_dict()
    merged = SemanticNormalizer().deduplicate([a, b], "label")
    assert len(merged) == 1 and merged[0]["occurrences"] == 2


def test_a_text_naming_one_entity_two_ways_extracts():
    text = ("Dall’Opera d’arte nacque una scuola di pensiero sulla lingua. "
            "L’Opera d’arte fu studiata a lungo dagli studiosi italiani.")
    result = extract_knowledge(text, source="file:x")
    assert all(isinstance(e, ExtractedEntity) for e in result.entities)
