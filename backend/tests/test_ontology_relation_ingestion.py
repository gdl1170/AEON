"""Ontology relation ingestion — FASE 4 origin fix.

The canonical ontology holds 730 nodes and 0 relations: ``_feed_concepts_to_ontology``
created nodes but nothing linked them, so ``get_relations``/``find_path``/
``get_hierarchy`` always returned empty. These tests pin the two behaviours added
at the import boundary:

* extracted relations become ontology edges (closed predicate mapping);
* a label that the concept gate rejects never enters the ontology.

No test touches ``backend/state.json``.
"""

from core.file_import_integration import (
    _feed_concepts_to_ontology,
    _feed_relations_to_ontology,
    _relation_type_for,
)
from core.ontology_engine import EntityType, OntologyEngine


class _Concept:
    def __init__(self, label, confidence=0.9, domain="general"):
        self.label = label
        self.confidence = confidence
        self.domain = domain


class _Relation:
    def __init__(self, subject, predicate, obj, confidence=0.8, sentence=""):
        self.subject = subject
        self.predicate = predicate
        self.object = obj
        self.confidence = confidence
        self.source_sentence = sentence


def _engine():
    return OntologyEngine(embed_fn=lambda _x: None)


def _seed(engine, *names):
    ids = {}
    for name in names:
        ids[name] = engine.add_entity(name, EntityType.CUSTOM)
    return ids


def test_extracted_relation_becomes_an_ontology_edge():
    engine = _engine()
    ids = _seed(engine, "Internet", "rete di calcolatori")

    linked = _feed_relations_to_ontology(
        [_Relation(
            "Internet", "è", "rete di calcolatori",
            sentence="Internet è una rete di calcolatori.",
        )],
        engine,
    )

    assert linked == 1
    rels = engine.get_relations(ids["Internet"])
    assert len(rels) == 1
    assert rels[0].relation_type == "is_a"
    assert rels[0].source == "file_import_pipeline"
    assert rels[0].evidence == ["Internet è una rete di calcolatori."]
    # the edge is visible from both endpoints
    assert engine.get_relations(ids["rete di calcolatori"])


def test_unknown_endpoint_is_skipped_without_raising():
    engine = _engine()
    _seed(engine, "Internet")

    linked = _feed_relations_to_ontology(
        [_Relation("Internet", "è", "entità mai vista")],
        engine,
    )

    assert linked == 0
    assert engine.relations == {}


def test_self_relation_is_skipped():
    engine = _engine()
    _seed(engine, "Internet")

    assert _feed_relations_to_ontology(
        [_Relation("Internet", "è", "internet")], engine,
    ) == 0
    assert engine.relations == {}


def test_resolution_is_exact_not_substring():
    # ``OntologyEngine.find_node`` falls back to a substring scan. Ingestion must
    # not turn "Romano" into an edge to "Roma".
    engine = _engine()
    ids = _seed(engine, "Roma", "Romano")

    linked = _feed_relations_to_ontology(
        [_Relation("Romano", "è", "Roma")], engine,
    )

    assert linked == 1
    rels = engine.get_relations(ids["Romano"])
    assert len(rels) == 1
    assert rels[0].target_id == ids["Roma"]


def test_predicate_mapping_is_closed_class():
    assert _relation_type_for("è") == "is_a"
    assert _relation_type_for("causa") == "causes"
    assert _relation_type_for("parte di") == "part_of"
    assert _relation_type_for("dipende da") == "depends_on"
    # unknown predicates assert co-occurrence only, never causality
    assert _relation_type_for("scaturisce inopinatamente") == "related"
    assert _relation_type_for("") == "related"


def test_concept_gate_keeps_fragments_out_of_the_ontology():
    engine = _engine()

    added = _feed_concepts_to_ontology(
        [
            _Concept("Mancano"),
            _Concept("della lingua"),
            _Concept("che non"),
            _Concept("Python"),
            _Concept("Internet"),
        ],
        engine,
        embed_fn=lambda _x: None,
    )

    assert added == 2
    names = {n.name for n in engine.nodes.values()}
    assert names == {"Python", "Internet"}


def test_pipeline_result_reports_ontology_relations(monkeypatch):
    import core.file_import_integration as fim

    class _Config:
        def __init__(self, **_kwargs):
            pass

    class _Result:
        success = True
        concepts = []
        cognitive_events = []
        new_concepts = 0
        new_relations = 0
        total_events = 0
        coherence = 1.0
        contradiction_count = 0
        deductions = 0

        def __init__(self):
            self.relations = [
                _Relation("Internet", "è", "rete di calcolatori"),
            ]

    class _Pipeline:
        def __init__(self, config=None):
            pass

        def import_text(self, text, document_name=""):
            return _Result()

    class _Language:
        def learn_from_context(self, *args, **kwargs):
            return {"words_learned": []}

    monkeypatch.setattr(fim, "_ImportPipeline", _Pipeline)
    monkeypatch.setattr(fim, "_PipelineConfig", _Config)
    monkeypatch.setattr(fim, "_PipelineResult", object)
    monkeypatch.setattr(fim, "_ExtractedConcept", object)
    monkeypatch.setattr(fim, "_ExtractedRelation", object)
    monkeypatch.setattr(fim, "_CognitiveEvent", object)

    engine = _engine()
    _seed(engine, "Internet", "rete di calcolatori")

    out = fim.process_file_through_pipeline(
        text="Internet è una rete di calcolatori.",
        filename="manuale.txt",
        engine=None,
        memory=None,
        ontology_engine=engine,
        knowledge_graph=None,
        concept_formation=None,
        language_acquisition=_Language(),
        embed_fn=lambda _x: None,
        acquisition=None,
    )

    assert out["success"] is True
    assert out["relations_onto_added"] == 1
    assert len(engine.relations) == 1
