from core.cognitive.inference_engine import InferenceEngine


def _premises():
    return [
        {"id": "e1", "subject": "Socrate", "predicate": "is_a", "object": "uomo", "confidence": .95, "provenance": "p1"},
        {"id": "e2", "subject": "uomo", "predicate": "is_a", "object": "mortale", "confidence": .9, "provenance": "p2"},
    ]


def test_socrates_two_hop_is_inferred_with_proof():
    result = InferenceEngine.infer_transitive_relations(_premises(), "Socrate", "is_a", "mortale")
    assert result is not None
    assert result.type == "transitive_relation"
    assert result.metadata["evidence_type"] == "INFERRED_EVIDENCE"
    assert result.metadata["path"] == ["Socrate is_a uomo", "uomo is_a mortale"]
    assert result.metadata["depth"] == 2
    assert result.basis == ["e1", "e2"]
    assert result.confidence == .9


def test_unrelated_relation_remains_unknown():
    assert InferenceEngine.infer_transitive_relations(
        _premises(), "Socrate", "is_a", "pianeta"
    ) is None


def test_invalid_relation_cannot_create_inference():
    relations = _premises() + [{"id": "bad", "subject": "uomo", "predicate": "is_a", "object": None}]
    result = InferenceEngine.infer_transitive_relations(relations, "Socrate", "is_a", "pianeta")
    assert result is None


def test_non_transitive_predicate_does_not_get_invented():
    relations = [
        {"id": "e1", "subject": "A", "predicate": "related", "object": "B"},
        {"id": "e2", "subject": "B", "predicate": "related", "object": "C"},
    ]
    assert InferenceEngine.infer_transitive_relations(relations, "A", "is_a", "C") is None
