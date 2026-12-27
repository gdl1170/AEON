"""ResponseAssembly: CRE identity + knowledge reuse, fail-open.

Extracted from _ask_sync (block 30). These tests pin that the response id is
returned on success, an empty string on failure (never raises), and that the
knowledge-reuse emitter receives the KG nodes resolved by the router.
"""

from core.application.response_assembly import ResponseAssembly


class _CRE:
    def __init__(self, rid="r-1"):
        self.rid = rid
        self.args = None

    def build(self, **kwargs):
        self.args = kwargs
        return type("R", (), {"response_id": self.rid})()


class _BoomCRE:
    def build(self, **kwargs):
        raise RuntimeError("boom")


class _Neuron:
    def __init__(self):
        self.connections = [1, 2]


class _Engine:
    neurons = {"a": _Neuron(), "b": _Neuron()}


class _Tier:
    items = [1, 2, 3]


class _Memory:
    consolidated = _Tier()
    ephemeral = _Tier()


class _Ontology:
    entities = [1, 2]
    relations = [1]


class _Identity:
    stability = 0.8


def _build(cre, reported=None):
    reported = reported if reported is not None else []
    stage = ResponseAssembly(lambda comp, exc, **kw: reported.append(comp))
    rid = stage.build_response_id(
        cre, question="q", answer="a", confidence=0.5, doubt=0.5,
        structured=object(), evaluator_output=object(), engine=_Engine(),
        memory=_Memory(), ontology=_Ontology(), identity=_Identity(),
        progression=None, autonomy=None, reasoning_output=None,
        simulation_result=None, curiosity_questions=[], total_questions=3,
    )
    return rid, reported


def test_response_id_returned_and_engine_state_built():
    cre = _CRE("r-9")
    rid, _ = _build(cre)
    assert rid == "r-9"
    assert cre.args["engine_state"]["neuron_count"] == 2
    assert cre.args["engine_state"]["connection_count"] == 4
    assert cre.args["memory_state"]["item_count"] == 6


def test_failing_cre_returns_empty_and_reports():
    rid, reported = _build(_BoomCRE())
    assert rid == ""
    assert "response_id" in reported


def test_knowledge_reuse_receives_kg_nodes():
    seen = {}

    def _emit(**kwargs):
        seen.update(kwargs)

    class _Router:
        def _last_kg_nodes(self):
            return [{"label": "Terra"}]

    stage = ResponseAssembly(lambda *a, **k: None)
    stage.emit_knowledge_reuse(
        _Router(), _emit, q="q", response_id="r", confidence=0.5,
        error=0.1, doubt=0.5, consistency=0.9, router_result={"x": 1},
    )
    assert seen["kg_nodes"] == [{"label": "Terra"}]
    assert seen["query_id"] == "r"


def test_failing_emitter_is_reported_not_raised():
    def _boom(**kwargs):
        raise RuntimeError("boom")

    reported = []
    stage = ResponseAssembly(lambda comp, exc, **kw: reported.append(comp))
    stage.emit_knowledge_reuse(
        object(), _boom, q="q", response_id="r", confidence=0.5,
        error=0.1, doubt=0.5, consistency=0.9, router_result={},
    )
    assert "knowledge_reuse_emission" in reported
