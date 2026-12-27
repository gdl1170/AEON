"""P1 provenance contract — main-pipeline KG attachment (runtime /ask path).

The /ask main process() pipeline answers domain_knowledge queries through the
answer builders (not the early-return domain branch). This suite verifies the
canonical provenance attached by _attach_kg_provenance to the main result:
real external_sources + provenance, no fabrication when KG view is absent.
"""

from core.cognitive_router import CognitiveRouter


class _FakeView:
    exists = True
    source_confidence = 0.7
    overall_confidence = 0.6
    inference_confidence = 0.5
    sources_detail = [{"source": "kg:python"}]
    known_facts = [{"content": "Python è un linguaggio di programmazione."}]
    derived_knowledge = []


class _EmptyView:
    exists = False


class _FakeSemanticMemory:
    def __init__(self, view):
        self._view = view

    def get(self, topic):
        return self._view


def _make_router(view):
    router = CognitiveRouter.__new__(CognitiveRouter)
    router._kg = None
    router._squ = None
    router._semantic_memory = _FakeSemanticMemory(view)
    return router


def test_attach_kg_provenance_sets_real_fields():
    router = _make_router(_FakeView())
    result = {"response_mode": "domain_knowledge", "external_sources": 0}
    router._attach_kg_provenance(result, ["python"], "cos'è il python?")
    assert result["external_sources"] == 1
    prov = result["provenance"]
    assert isinstance(prov, dict)
    assert prov.get("origin") == "knowledge_graph"
    assert prov.get("concept") == "python"
    assert "sources" in prov


def test_attach_kg_provenance_keeps_breakdown_untouched():
    router = _make_router(_FakeView())
    result = {"response_mode": "domain_knowledge", "confidence_breakdown": {"overall": 0.5}}
    router._attach_kg_provenance(result, ["python"], "cos'è il python?")
    assert result["confidence_breakdown"] == {"overall": 0.5}


def test_attach_kg_provenance_no_fabrication_when_view_empty():
    router = _make_router(_EmptyView())
    result = {"response_mode": "domain_knowledge"}
    router._attach_kg_provenance(result, ["python"], "cos'è il python?")
    assert "external_sources" not in result
    assert "provenance" not in result


def test_attach_kg_provenance_no_concept_noop():
    router = _make_router(_FakeView())
    result = {"response_mode": "domain_knowledge"}
    router._attach_kg_provenance(result, [], "cos'è il python?")
    assert "external_sources" not in result
    assert "provenance" not in result
