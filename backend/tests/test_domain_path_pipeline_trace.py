"""The domain-knowledge path must be traceable like every other path.

Measured defect: "Di quale continente fa parte Norvalia?" was answered by the
DOMAIN_KNOWLEDGE early exit with a fully-formed result but ``pipeline_trace``
and ``stage_trail`` were null — the one path that produced the answer was the
only one a caller could not see. The answer itself was correct; the missing
trace made the pipeline look like it had not run at all.
"""

from core.knowledge_acquisition_engine import authorized_write
from core.state_manager import get_state


def _seed_graph():
    sm = get_state()
    kg = sm.knowledge_graph
    with authorized_write("knowledge_acquisition_engine"):
        norvalia = kg.add_node(
            "Norvalia",
            node_type="concept",
            description="Norvalia è un paese dell'Europa settentrionale.",
            confidence=0.6,
            source="test",
        )
        europa = kg.add_node(
            "Europa",
            node_type="concept",
            description="Europa è un continente.",
            confidence=0.6,
            source="test",
        )
        kg.add_edge(
            norvalia,
            europa,
            relation_type="part_of",
            confidence=0.6,
            source="test",
            evidence=["Norvalia è un paese dell'Europa settentrionale"],
        )
    return sm


def test_domain_answer_exposes_pipeline_trace():
    sm = _seed_graph()
    query = "Di quale continente fa parte Norvalia?"
    result = sm.cognitive_router.process(
        query=query,
        embedding=sm.engine.embed_text(query),
    )

    assert result.get("response_mode") == "domain_knowledge"
    assert "Europa" in (result.get("answer") or "")

    trace = result.get("pipeline_trace")
    assert trace is not None, "domain path returned no pipeline_trace"
    modules = [step.get("module") for step in trace.get("pipeline") or []]
    assert "domain_knowledge" in modules

    trail = result.get("stage_trail")
    assert trail, "domain path returned no stage_trail"
    assert any(entry[0] == "comprensione" for entry in trail)
