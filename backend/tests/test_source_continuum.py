"""Source Continuum — cognitive revisit of acquired sources.

Invariants covered (I-SRC-1..15) + the PDF acceptance test (100 units,
initial ~10% acquisition, budgeted revisit producing new knowledge).

Constraints honoured: the continuum and these tests only use the public KAE
API and the canonical file-pipeline extraction path (``extract_knowledge`` +
``submit_extracted_knowledge`` + ``validate_candidate``). No Knowledge Graph
is ever written directly by the continuum; no LLM is used; rejected content
is never deleted.
"""
import inspect
import json

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.source_continuum import SourceContinuum

# Sentences that the certified local pipeline validates (verified against the
# real ValidationPipeline + QCL lexicon; no gate has been weakened).
KNOWLEDGE_POOL = [
    "La Norvegia è una nazione nordica.",
    "La Finlandia è una nazione nordica.",
    "La Danimarca è una nazione nordica.",
    "L Islanda è una nazione nordica.",
    "La Grecia è una nazione mediterranea.",
    "La Turchia è una nazione mediorientale.",
    "L Egitto è una nazione africana.",
    "Il Marocco è una nazione africana.",
    "Il Kenya è una nazione africana.",
    "Il Senegal è una nazione africana.",
    "La Nigeria è una nazione africana.",
    "Il Ghana è una nazione africana.",
    "Il Perù è una nazione sudamericana.",
    "Il Cile è una nazione sudamericana.",
    "La Colombia è una nazione sudamericana.",
    "L Argentina è una nazione sudamericana.",
    "Il Messico è una nazione nordamericana.",
    "Il Canada è una nazione nordamericana.",
    "L India è una nazione asiatica.",
    "La Cina è una nazione asiatica.",
    "La Corea è una nazione asiatica.",
    "L Indonesia è una nazione asiatica.",
    "La Thailandia è una nazione asiatica.",
    "Il Vietnam è una nazione asiatica.",
    "Il Pakistan è una nazione asiatica.",
    "La capitale del Canada è Ottawa.",
    "La capitale del Giappone è Tokyo.",
    "La capitale della Cina è Pechino.",
    "La capitale dell India è Nuova Delhi.",
    "La capitale della Russia è Mosca.",
    "La capitale dell Austria è Vienna.",
    "La capitale del Belgio è Bruxelles.",
    "La capitale dell Irlanda è Dublino.",
    "La capitale della Svezia è Stoccolma.",
    "La capitale della Norvegia è Oslo.",
]

CONTRADICTING = "La capitale della Spagna è Barcellona."
CONTRADICTED = "La capitale della Spagna è Madrid."


def _boilerplate(i: int) -> str:
    return (f"Riga di servizio {i}: testo di riempimento senza contenuto "
            f"informativo rilevante per l'analisi del documento.")


class CaptureBus:
    """Minimal EventBus-compatible stub that records published events."""

    def __init__(self) -> None:
        self.events: list = []

    def publish(self, event_type: str, data: dict, **kwargs):
        self.events.append((event_type, data))


def _make_kae() -> KnowledgeAcquisitionEngine:
    return KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())


def _continuum(**kw) -> SourceContinuum:
    kae = _make_kae()
    bus = CaptureBus()
    sink = []
    sc = SourceContinuum(acquisition=kae, event_bus=bus, **kw)
    sc._test_sink = sink  # type: ignore[attr-defined]
    sc._test_bus = bus  # type: ignore[attr-defined]
    return sc


def _pdf_corpus() -> list:
    """100 units: 30 knowledge-bearing + 70 boilerplate filler."""
    units = list(KNOWLEDGE_POOL[:30])
    units += [_boilerplate(i) for i in range(70)]
    return units


# ── I-SRC-1: the source persists even when only partially processed ──────
def test_i_src_1_source_persists_partially_processed():
    sc = _continuum()
    rec = sc.register_source(
        "\n".join(_pdf_corpus()), origin="rapporto.pdf",
        source_type="file", units=_pdf_corpus())
    out = sc.process_source(rec.source_id, max_units=10)
    assert rec.processing_coverage == 0.10
    assert rec.total_units == 100
    assert out["processing_coverage"] == 0.10
    assert sc.get_source(rec.source_id) is rec
    assert rec.status == "partially_processed"


# ── I-SRC-2: unprocessed content is never deleted ────────────────────────
def test_i_src_2_unprocessed_content_never_deleted():
    sc = _continuum()
    corpus = _pdf_corpus()
    rec = sc.register_source("\n".join(corpus), origin="r2.pdf",
                             source_type="file", units=corpus)
    sc.process_source(rec.source_id, max_units=10)
    sc.revisit_source(max_units=20)
    unseen = [u for u in rec.units if u.state == "unseen"]
    assert len(unseen) == 70
    for u in unseen:
        assert u.text == corpus[u.index], "unprocessed text was mutated/deleted"
    assert all(u.text for u in rec.units)


# ── I-SRC-3: low-coverage sources are selectable for revisit ─────────────
def test_i_src_3_low_coverage_source_selectable_for_revisit():
    sc = _continuum()
    rec = sc.register_source("\n".join(_pdf_corpus()), origin="r3.pdf",
                             source_type="file", units=_pdf_corpus())
    sc.process_source(rec.source_id, max_units=10)
    assert rec.revisit_priority > 0.0
    plan = sc.plan_revisit(budget_units=5)
    assert any(t["source_id"] == rec.source_id for t in plan)
    assert plan[0]["reason"] == "revisit"


# ── I-SRC-4: high-coverage/low-novelty sources are NOT re-processed ──────
def test_i_src_4_high_coverage_low_novelty_not_reprocessed():
    sc = _continuum()
    rec = sc.register_source("", origin="tiny.pdf", source_type="file",
                             units=[KNOWLEDGE_POOL[0]])
    sc.process_source(rec.source_id, max_units=1)
    assert rec.processing_coverage == 1.0
    assert rec.novelty == 0.0
    plan = sc.plan_revisit(budget_units=10)
    assert all(t["source_id"] != rec.source_id for t in plan)
    assert sc.revisit_source(source_id=rec.source_id,
                             max_units=5)["scheduled"] is False


# ── I-SRC-5: a revisit can produce new knowledge ─────────────────────────
def test_i_src_5_revisit_can_produce_new_knowledge():
    sc = _continuum()
    rec = sc.register_source("\n".join(_pdf_corpus()), origin="r5.pdf",
                             source_type="file", units=_pdf_corpus())
    initial = sc.process_source(rec.source_id, max_units=10)
    kc_before = rec.knowledge_coverage
    validated_before = initial["validated"]
    out = sc.revisit_source(max_units=20)
    assert out["scheduled"] is True
    assert rec.knowledge_coverage > kc_before
    assert out["sources"][0]["validated"] > 0
    assert out["sources"][0]["knowledge_delta"] > 0
    assert validated_before >= 0
    assert rec.knowledge_coverage > 0.0


# ── I-SRC-6: a revisit can refine (reinforce) existing knowledge ─────────
def test_i_src_6_revisit_can_refine_existing_knowledge():
    sc = _continuum()
    # The unit must carry a REAL extracted relation: refinement (reinforcement)
    # is a property of knowledge that the source actually asserts. A bare
    # concept sentence ("La capitale del Belgio è Bruxelles.") extracts no
    # relation, so its only "knowledge" was the system-inferred typing carried
    # by a generated description — no longer admissible evidence (RC-7 / P1).
    rec = sc.register_source("", origin="dup.pdf", source_type="file",
                             units=[KNOWLEDGE_POOL[34]] * 3)
    sc.process_source(rec.source_id, max_units=1)
    assert rec.units[0].state == "validated"
    assert [u.state for u in rec.units[1:]] == ["unseen", "unseen"]
    out = sc.revisit_source(max_units=2)
    assert out["scheduled"] is True
    assert [u.state for u in rec.units] == ["validated", "consolidated",
                                            "consolidated"]
    reinforced = [t.reinforced_relations for t in rec.processing_history]
    assert reinforced[1] > 0 and reinforced[2] > 0
    m = sc.metrics()
    assert m["knowledge_refinement_rate"] > 0.0


# ── I-SRC-7: a contradiction never destroys history ──────────────────────
def test_i_src_7_contradiction_preserves_history():
    sc = _continuum()
    rec = sc.register_source(
        "", origin="contr.pdf", source_type="file",
        units=[CONTRADICTED, CONTRADICTING])
    out = sc.process_source(rec.source_id, max_units=2)
    assert out["validated"] == 1
    assert out["conflicting"] == 1
    assert [u.state for u in rec.units] == ["validated", "conflicting"]
    conflicting_cands = sc.acquisition.candidates.list_by_state("conflicting")
    # The definite description is the canonical holder -> object fact
    # ("Barcellona capital_of Spagna"), not the old multi-valued
    # "Spagna has Barcellona" that could never conflict.
    assert any(c.subject == "Barcellona" and c.predicate == "capital_of"
               and c.object == "Spagna" for c in conflicting_cands)
    assert len(sc.acquisition._kg.edges) == 1, "history edge must survive"
    traces = [t for t in rec.processing_history if t.contradictions_detected]
    assert len(traces) == 1
    assert any("Madrid" in r for r in traces[0].contradictions_detected)
    assert ("knowledge.re_evaluated",) and any(
        t == "knowledge.re_evaluated" for t, _ in sc._test_bus.events)


# ── I-SRC-8: provenance knowledge → source → region ──────────────────────
def test_i_src_8_provenance_knowledge_to_source_to_region():
    sc = _continuum()
    rec = sc.register_source("\n".join(_pdf_corpus()), origin="prov.pdf",
                             source_type="file", units=_pdf_corpus())
    sc.process_source(rec.source_id, max_units=10)
    source_str = "file:prov.pdf"
    edges = [e for e in sc.acquisition._kg.edges if e.source == source_str]
    assert len(edges) >= 5
    assert all(any(str(r).startswith("validated:") for r in e.rules or [])
               for e in edges)
    region_trace = rec.processing_history[0]
    assert region_trace.region == 0
    prov = rec.units[0].provenance[0]
    assert prov["source"] == source_str
    assert prov["region"] == 0


# ── I-SRC-9: revisits go through the KAE only (no direct KG writes) ──────
def test_i_src_9_revisit_goes_through_kae_only():
    from core.source_continuum import SourceContinuum as Mod
    src = inspect.getsource(Mod)
    assert ".add_edge" not in src and ".add_node" not in src
    sc = _continuum()
    rec = sc.register_source("\n".join(_pdf_corpus()), origin="r9.pdf",
                             source_type="file", units=_pdf_corpus())
    sc.process_source(rec.source_id, max_units=10)
    edges_before = len(sc.acquisition._kg.edges)
    sc.revisit_source(max_units=20)
    for e in sc.acquisition._kg.edges[edges_before:]:
        assert any(str(r).startswith("validated:") for r in e.rules or [])


# ── I-SRC-10: revisit respects the budget ────────────────────────────────
def test_i_src_10_revisit_respects_budget():
    sc = _continuum()
    rec = sc.register_source("\n".join(_pdf_corpus()), origin="r10.pdf",
                             source_type="file", units=_pdf_corpus())
    sc.process_source(rec.source_id, max_units=10)
    before = rec.processed_units
    out = sc.process_source(rec.source_id, max_units=5)
    assert out["units_processed"] == 5
    assert rec.processing_coverage == 0.15
    plan = sc.plan_revisit(budget_units=8)
    assert len(plan) == 8
    res = sc.revisit_source(max_units=8)
    assert sum(s["units_processed"] for s in res["sources"]) == 8
    assert rec.processed_units == before + 5 + 8


# ── I-SRC-11: the continuum survives persistence + restart ──────────────
def test_i_src_11_source_continuum_survives_restart():
    sc = _continuum()
    rec = sc.register_source("\n".join(_pdf_corpus()), origin="r11.pdf",
                             source_type="file", units=_pdf_corpus())
    sc.process_source(rec.source_id, max_units=10)
    sc.revisit_source(max_units=20)
    data = json.loads(json.dumps(sc.to_dict()))
    sc2 = _continuum()
    sc2.restore(data)
    rec2 = sc2.get_source(rec.source_id)
    assert rec2 is not None
    assert rec2.processing_coverage == rec.processing_coverage
    assert rec2.knowledge_coverage == rec.knowledge_coverage
    assert [u.state for u in rec2.units] == [u.state for u in rec.units]
    assert len(rec2.units) == 100
    assert all(u.text for u in rec2.units)
    assert len(rec2.processing_history) == len(rec.processing_history)
    assert sc2.metrics()["source_coverage"] == sc.metrics()["source_coverage"]


# ── I-SRC-12: self-training can emit SOURCE_REVISIT ──────────────────────
def test_i_src_12_self_training_can_emit_source_revisit():
    sc = _continuum()
    rec = sc.register_source(
        "", origin="big.pdf", source_type="file",
        units=[KNOWLEDGE_POOL[0]] + [_boilerplate(i) for i in range(19)])
    sc.process_source(rec.source_id, max_units=1)
    activity = sc.self_train_activity()
    assert activity["activity"] == "SOURCE_REVISIT"
    assert activity["scheduled"] is True
    assert activity["source_id"] == rec.source_id
    assert "[0]" in activity["question"] or "regione" in activity["question"]
    out = sc.run_self_train(max_units=4)
    assert out[0]["activity"] == "SOURCE_REVISIT"
    assert out[0]["result"]["scheduled"] is True
    assert sc.metrics()["revisit_rate"] > 0.0


# ── I-SRC-13: revisits are observable ────────────────────────────────────
def test_i_src_13_revisit_is_observable():
    sc = _continuum()
    rec = sc.register_source("\n".join(_pdf_corpus()), origin="r13.pdf",
                             source_type="file", units=_pdf_corpus())
    sc.process_source(rec.source_id, max_units=10)
    sc.revisit_source(max_units=10)
    types = {t for t, _ in sc._test_bus.events}
    expected = {
        "source.acquired", "source.processed", "source.coverage.changed",
        "source.knowledge.changed", "source.revisit.scheduled",
        "source.revisit.completed",
    }
    assert expected <= types


# ── I-SRC-14: no LLM in the revisit path ─────────────────────────────────
def test_i_src_14_no_llm_in_revisit_path():
    import core.source_continuum as mod
    src = inspect.getsource(mod) + inspect.getsource(SourceContinuum)
    assert "openai" not in src.lower()
    assert "anthropic" not in src.lower()
    assert "chat.completions" not in src.lower()
    assert "httpx" not in src


# ── I-SRC-15: learning delta feeds the normal evolution cycle ────────────
def test_i_src_15_learning_delta_feeds_evolution_cycle():
    sc = _continuum(learning_sink=lambda payload: sc._test_sink.append(payload))
    rec = sc.register_source("\n".join(_pdf_corpus()), origin="r15.pdf",
                             source_type="file", units=_pdf_corpus())
    sc.process_source(rec.source_id, max_units=10)
    assert len(sc._test_sink) >= 1
    payload = sc._test_sink[0]
    assert payload["learning_delta"] > 0.0
    assert payload["knowledge_delta"] >= 0
    assert payload["units_processed"] == 10
    assert "error" in payload and "doubt" in payload
    assert payload["source_id"] == rec.source_id


# ── PDF acceptance test: 100 units, initial ≈10%, budgeted revisit ──────
def test_pdf_100_units_initial_ten_percent_and_revisit():
    corpus = _pdf_corpus()
    assert len(corpus) == 100
    sc = _continuum()
    rec = sc.register_source("\n".join(corpus), origin="atlante.pdf",
                             source_type="file", units=corpus)
    assert rec.total_units == 100

    initial = sc.process_source(rec.source_id, max_units=10)
    assert abs(rec.processing_coverage - 0.10) < 0.001
    assert rec.processing_coverage == 0.10
    assert initial["validated"] == 10
    assert rec.knowledge_coverage == 0.10
    assert sum(1 for u in rec.units if u.state == "unseen") == 90
    assert all(u.text for u in rec.units), "unseen content must be retained"

    plan = sc.plan_revisit(budget_units=20)
    assert len(plan) == 20
    assert plan[0]["unit_index"] == 10  # deterministic lowest-index unseen

    out = sc.revisit_source(max_units=20)
    assert out["scheduled"] is True
    s = out["sources"][0]
    assert s["units_processed"] == 20
    assert s["validated"] >= 10
    assert s["knowledge_delta"] >= 10
    assert s["learning_delta"] > 0.0
    assert s["processing_coverage"] == 0.30
    assert rec.knowledge_coverage > rec.processing_coverage * 0.8

    # provenance: knowledge → source → region survives the revisit
    source_str = "file:atlante.pdf"
    edges = [e for e in sc.acquisition._kg.edges if e.source == source_str]
    assert len(edges) >= 25
    assert all(any(str(r).startswith("validated:") for r in e.rules or [])
               for e in edges)
    revisits = [t for t in rec.processing_history
                if t.reason_for_revisit != "initial_acquisition"]
    assert len(revisits) == 20
    assert all(t.learning_delta >= 0.0 for t in revisits)
    assert all(u.text for u in rec.units), "no content deleted after revisit"
    assert len(sc.get_traces()) == 30


# ── planner is context-aware (adaptive revisit) ──────────────────────────
def test_revisit_planner_context_aware():
    sc = _continuum()
    units = list(KNOWLEDGE_POOL[:6])
    units.append("Il capitolo illustra la fotosintesi e il ruolo della "
                 "clorofilla nelle piante verdi.")  # index 6
    units += [_boilerplate(i) for i in range(13)]
    rec = sc.register_source("", origin="ctx.pdf", source_type="file",
                             units=units)
    sc.process_source(rec.source_id, max_units=3)
    plain = sc.plan_revisit(budget_units=5)
    assert plain[0]["unit_index"] != 6
    boosted = sc.plan_revisit(budget_units=5, context_concepts=["fotosintesi"])
    assert boosted[0]["unit_index"] == 6
    assert boosted[0]["context_relevance"] == 1.0


# ── budget is capped per plan (no infinite re-read loop) ─────────────────
def test_revisit_budget_caps_plan():
    sc = _continuum()
    corpus = _pdf_corpus()
    sc.register_source("\n".join(corpus), origin="cap.pdf",
                       source_type="file", units=corpus)
    plan = sc.plan_revisit(budget_units=0)
    assert plan == []
    plan = sc.plan_revisit(budget_units=7)
    assert len(plan) == 7
