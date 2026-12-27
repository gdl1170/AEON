"""Contratto componenti per l'Observatory (CEI / health).

Il route deve fornire a ``AEONObservatory.compute_cei()`` e
``compute_health()`` i nomi componente che il modello legge. Prima del fix il
route passava solo ``state.modules`` (``memory``, ``reasoning``, ``identity``…)
e il CEI risultava 0 su ogni dimensione per costruzione.
"""

from types import SimpleNamespace

from api.routes.observatory import _collect_component_states
from core.observatory import AEONObservatory


class _Module:
    def __init__(self, state):
        self._state = state

    def get_state(self):
        return self._state


class _FakeEvolutionaryMemory:
    def __init__(self, consolidated=902, ephemeral=50):
        self.consolidated = SimpleNamespace(
            items={str(i): object() for i in range(consolidated)}
        )
        self.ephemeral = SimpleNamespace(items=[object() for _ in range(ephemeral)])


def _stub_state():
    return SimpleNamespace(
        modules={"memory": _Module({"legacy": 1}), "reasoning": _Module({"trace": 2})},
        knowledge_graph=_Module({"total_nodes": 730, "total_edges": 466}),
        ontology=_Module({"total_nodes": 340, "total_relations": 0}),
        evolutionary_memory=_FakeEvolutionaryMemory(),
        reasoning_engine=_Module({"total_traces": 4, "avg_confidence": 0.5}),
        goal_generator=_Module({"active": 2, "total": 5}),
        narrative_identity=_Module({"narratives": 3}),
        procedural_memory=_Module({"total_procedures": 6}),
        attention=_Module({"active_foci": 4}),
    )


def test_collect_component_states_exposes_cei_contract_keys():
    comps = _collect_component_states(_stub_state())
    for key in (
        "knowledge_graph",
        "ontology",
        "evolutionary_memory",
        "reasoning_engine",
        "goal_generator",
        "narrative_identity",
        "procedural_memory",
        "attention",
    ):
        assert key in comps, key
    em = comps["evolutionary_memory"]
    assert em["total_items"] == 952
    assert em["consolidated"] == 902
    assert em["ephemeral"] == 50
    # I moduli preesistenti restano per snapshot/traiettorie.
    assert comps["memory"] == {"legacy": 1}


def test_collect_component_states_keeps_going_when_a_module_fails():
    class _Broken:
        def get_state(self):
            raise RuntimeError("boom")

    st = _stub_state()
    st.reasoning_engine = _Broken()
    comps = _collect_component_states(st)
    assert "reasoning_engine" not in comps
    assert comps["knowledge_graph"]["total_nodes"] == 730


def test_cei_is_nonzero_with_collected_components():
    obs = AEONObservatory()
    cei = obs.compute_cei({"components": _collect_component_states(_stub_state())})
    assert cei["value"] > 0
    for dim, info in cei["dimensions"].items():
        assert info["raw"] > 0, dim


def test_health_sees_live_component_metrics():
    obs = AEONObservatory()
    health = obs.compute_health({"components": _collect_component_states(_stub_state())})
    by_name = {h.name: h for h in health}
    assert by_name["knowledge_coherence"].status == "ok"
    assert by_name["attention_spread"].status == "ok"
    assert by_name["goal_engagement"].status == "ok"
    assert by_name["identity_development"].status == "ok"
