import numpy as np

from core.cognitive.cognitive_response_builder import CognitiveResponseBuilder


def test_builder_exposes_socrates_inferred_evidence():
    synthesis = CognitiveResponseBuilder().build(
        query="Socrate è mortale?",
        embedding=np.ones(4),
        memory_items=[],
        concepts=["Socrate", "mortale"],
        kg_result={
            "nodes": ["Socrate", "uomo", "mortale"],
            "edges": ["uomo"],
            "relations": [
                {"id": "e1", "subject": "Socrate", "predicate": "is_a", "object": "uomo", "provenance": "p1", "confidence": .95},
                {"id": "e2", "subject": "uomo", "predicate": "is_a", "object": "mortale", "provenance": "p2", "confidence": .9},
            ],
        },
    )
    inferred = [i for i in synthesis.inferences
    if i.get("type") == "transitive_relation"]
    assert inferred, synthesis.to_dict()
    assert inferred[0]["metadata"]["evidence_type"] == "INFERRED_EVIDENCE"
    assert inferred[0]["metadata"]["depth"] == 2
