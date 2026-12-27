"""Ontology_restore gate and relation-id remap.

Two defects closed in ``core.persistence._restore_ontology``:

* ontology nodes must pass the same quality gate as KG restore (the stored 730
  included 390 gate-rejected fragments);
* relations must be restored with remapped node ids (``_add_node`` mints a new
  id, so the saved-id endpoints were silently dropped by ``relate``).

No test touches ``backend/state.json``.
"""

from core.ontology_engine import EntityType, OntologyEngine
from core.persistence import _restore_ontology


def _engine():
    import numpy as np

    return OntologyEngine(embed_fn=lambda _x: np.zeros(4))


def _node(nid, name, confidence=0.9):
    return {
        "id": nid, "name": name, "node_type": "entity", "kind": "custom",
        "embedding": {}, "description": "", "confidence": confidence,
        "source": "test", "properties": {}, "aliases": [],
    }


def _relation(rid, src, dst, rtype="is_a"):
    return {
        "id": rid, "source_id": src, "target_id": dst,
        "relation_type": rtype, "weight": 0.8, "confidence": 0.8,
        "source": "file_import_pipeline", "evidence": ["prova"],
        "properties": {},
    }


def test_gate_skips_fragments_and_keeps_valid_nodes():
    engine = _engine()
    saved = {
        "nodes": [
            _node("old-1", "Internet"),
            _node("old-2", "della lingua"),
            _node("old-3", "Roma"),
            _node("old-4", "che non"),
        ],
        "relations": [],
    }

    stats = _restore_ontology(saved, engine)

    assert stats == {"nodes": 2, "dropped": 2, "relations": 0}
    assert {n.name for n in engine.nodes.values()} == {"Internet", "Roma"}


def test_relation_endpoints_are_remapped_to_new_node_ids():
    engine = _engine()
    saved = {
        "nodes": [_node("old-1", "Internet"), _node("old-3", "Roma")],
        "relations": [_relation("r-1", "old-1", "old-3", "associated_with")],
    }

    stats = _restore_ontology(saved, engine)

    assert stats["relations"] == 1
    assert len(engine.relations) == 1
    rel = next(iter(engine.relations.values()))
    assert rel.source_id != "old-1" and rel.target_id != "old-3"
    assert rel.source_id in engine.nodes and rel.target_id in engine.nodes
    assert engine.nodes[rel.source_id].name == "Internet"
    assert engine.nodes[rel.target_id].name == "Roma"
    assert rel.evidence == ["prova"]
    assert rel.relation_type == "associated_with"


def test_relation_to_a_dropped_or_unknown_node_is_skipped():
    engine = _engine()
    saved = {
        "nodes": [_node("old-1", "Internet"), _node("old-2", "che non")],
        "relations": [
            _relation("r-1", "old-1", "old-2"),
            _relation("r-2", "old-1", "missing"),
        ],
    }

    stats = _restore_ontology(saved, engine)

    assert stats == {"nodes": 1, "dropped": 1, "relations": 0}
    assert engine.relations == {}


def test_duplicate_name_maps_to_the_existing_node():
    engine = _engine()
    existing = engine.add_entity("Internet", EntityType.CUSTOM)
    saved = {
        "nodes": [_node("old-1", "Internet")],
        "relations": [],
    }

    stats = _restore_ontology(saved, engine)

    assert stats["nodes"] == 1
    assert len(engine.nodes) == 1
    assert existing in engine.nodes


def test_quality_gate_failure_fails_open(monkeypatch):
    import core.quality_contract as qc

    def _boom():
        raise RuntimeError("gate unavailable")

    monkeypatch.setattr(qc, "get_quality_contract_layer", _boom)
    engine = _engine()
    saved = {
        "nodes": [_node("old-1", "Internet"), _node("old-2", "che non")],
        "relations": [],
    }

    stats = _restore_ontology(saved, engine)

    assert stats["dropped"] == 0
    assert stats["nodes"] == 2
