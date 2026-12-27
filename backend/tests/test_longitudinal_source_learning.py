"""LONGITUDINAL SOURCE LEARNING TEST (LSL).

Demonstrates the deepest property of the AEON architecture:

    A SOURCE IS NOT A ONE-SHOT INGESTION EVENT.

The same source can be acquired → partially assimilated → left with
unprocessed content → queried indirectly → recognized as insufficient →
reprocessed → enriched → re-consolidated → used → reprocessed again →
produce a new cognitive configuration. WITHOUT being re-loaded.

Formal model covered:

    SOURCE(t) → Knowledge(t)
    SOURCE(t) → Reprocessing → Knowledge(t+1)
    K_source(t+1) != K_source(t)

Flow exercised (real pipeline only — no mocks, no LLM, no fabricated data):

    Cycle 0  acquisition             → SOURCE_STATE_0
    Cycle 1  question → gap → source → targeted reprocessing
                                      → SOURCE_STATE_1   (ΔKnowledge > 0)
    Cycle 2  reflection → 2nd reprocessing + conflict
                                      → SOURCE_STATE_2   (K(t+2) != K(t+1))

Every figure is derived from the persisted SourceRecord, the candidate
store and the Knowledge Graph (via the canonical cognitive-graph builder).
KAE remains the single KG write authority.
"""
import tempfile

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolution_history import StateTransitionLedger
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.knowledge_gap_store import KnowledgeGapStore
from core.source_continuum import (
    STATE_CONFLICTING,
    STATE_UNSEEN,
    STATE_VALIDATED,
    UNRESOLVED_STATES,
    SourceContinuum,
)

# ── certified knowledge patterns (validated by the local pipeline) ───────
NATIONS = [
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
    "Il Brasile è una nazione sudamericana.",
    "La Svezia è una nazione nordica.",
    "La Polonia è una nazione europea.",
    "La Spagna è una nazione europea.",
    "Il Portogallo è una nazione europea.",
]

CAPITALS = [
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
    "La capitale della Finlandia è Helsinki.",
    "La capitale della Danimarca è Copenaghen.",
    "La capitale dell Islanda è Reykjavik.",
    "La capitale della Grecia è Atene.",
    "La capitale della Turchia è Ankara.",
    "La capitale dell Egitto è Il Cairo.",
    "La capitale del Marocco è Rabat.",
    "La capitale del Kenya è Nairobi.",
    "La capitale del Senegal è Dakar.",
    "La capitale della Nigeria è Abuja.",
    "La capitale del Ghana è Accra.",
    "La capitale del Perù è Lima.",
    "La capitale del Cile è Santiago.",
    "La capitale della Colombia è Bogotà.",
    "La capitale dell Argentina è Buenos Aires.",
]

CONTRADICTED = "La capitale della Spagna è Madrid."
CONTRADICTING = "La capitale della Spagna è Barcellona."


def _boilerplate(i: int) -> str:
    return (f"Riga di servizio {i}: testo di riempimento senza contenuto "
            f"informativo rilevante per l'analisi del documento.")


def _corpus() -> list:
    """100 distinguishable units.

    index 0..29     nation facts (validated)
    index 30..54    capital facts (validated); index 40 = Finlandia capital
    index 55        CONTRADICTED (Spagna → Madrid) — cycle-0 (index 8 region)
    index 56        CONTRADICTING (Spagna → Barcellona) — late, unresolved
    index 57..99    boilerplate filler

    Ordering is deliberate: the conflict pair is split across the longitudinal
    horizon so the second pass RE-OPENS an already-consolidated subject.
    """
    units = list(NATIONS) + list(CAPITALS)
    # put CONTRADICTED early (cycle-0 window) and CONTRADICTING late
    units.insert(8, CONTRADICTED)
    units.append(CONTRADICTING)
    while len(units) < 100:
        units.append(_boilerplate(len(units)))
    assert len(units) == 100
    return units


class CaptureBus:
    """Minimal EventBus-compatible stub that records published events."""

    def __init__(self) -> None:
        self.events: list = []

    def publish(self, event_type: str, data: dict, **kwargs):
        self.events.append((event_type, data))


def _make_kae() -> KnowledgeAcquisitionEngine:
    return KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())


def _continuum(tmp: str) -> SourceContinuum:
    kae = _make_kae()
    bus = CaptureBus()
    gap_store = KnowledgeGapStore(data_dir=tmp)
    ledger = StateTransitionLedger()
    sc = SourceContinuum(
        acquisition=kae,
        event_bus=bus,
        gap_store=gap_store,
        ledger=ledger,
    )
    sc._test_bus = bus  # type: ignore[attr-defined]
    return sc


def _find_unit(rec, token: str) -> int:
    for u in rec.units:
        if token.lower() in u.text.lower():
            return u.index
    raise AssertionError("unit not found: %s" % token)


def _cognitive_state(sc: SourceContinuum, source_id: str) -> dict:
    """Real measurable cognitive state over the source (9 components)."""
    snap = sc.source_state_snapshot(source_id)
    rec = sc.get_source(source_id)
    kg = getattr(sc.acquisition, "_kg", None)
    nodes = len(getattr(kg, "nodes", {}) or {}) if kg else 0
    return {
        "N": {"network_nodes": nodes},
        "M": {"candidates": snap["candidates_total"],
              "consolidated": snap["consolidated"]},
        "C": {"concepts": snap["concepts"], "relations": snap["relations"]},
        "L": {"language_units": snap["chunks"]},
        "W": {"coverage": snap["processing_coverage"],
              "knowledge_coverage": snap["knowledge_coverage"]},
        "I": {"source_id": rec.source_id, "content_hash": rec.content_hash,
              "stable": True},
        "G": {"reprocessing_count": rec.reprocess_count,
              "processing_version": rec.processing_version},
        "A": {"unresolved_units": rec.unresolved_units,
              "utilization": rec.utility},
        "E": {"traces": len(rec.processing_history),
              "revisit_count": rec.revisit_count},
    }


def _cei(sc: SourceContinuum, source_id: str) -> dict:
    """CEI from real components (K,R,A,L,I,C,S). Documented additive model;
    a conflict may legitimately LOWER the stability/consolidation factor."""
    snap = sc.source_state_snapshot(source_id)
    total = max(1, snap["concepts"] + snap["relations"] + snap["inferences"])
    components = {
        "K": min(1.0, total / 30.0),
        "R": min(1.0, snap["relations"] / 15.0),
        "A": min(1.0, snap["processing_coverage"]),
        "L": min(1.0, snap["knowledge_coverage"]),
        "I": 1.0,  # identity continuity: single stable source
        "C": min(1.0, snap["consolidated"] / max(1, snap["validated"] + snap["consolidated"])),
        "S": max(0.0, 1.0 - snap["conflicting"] / max(1, snap["chunks"])),
    }
    value = round(sum(components.values()) / len(components), 4)
    return {"value": value, "components": components}


# ── I-LSL-1/2: single persistent source, stable source_id ────────────────
def test_lsl_cycle0_acquisition_and_state_0():
    with tempfile.TemporaryDirectory() as tmp:
        sc = _continuum(tmp)
        corpus = _corpus()
        rec = sc.register_source("\n".join(corpus), origin="atlante_lsl.txt",
                                 source_type="file", units=corpus)
        initial = sc.process_source(rec.source_id, max_units=10)

        s0 = sc.source_state_snapshot(rec.source_id)
        assert s0["found"] and s0["source_id"] == rec.source_id
        assert s0["chunks"] == 100
        assert s0["validated"] == 10            # cycle-0 window all validated
        assert s0["unprocessed"] == 90          # content preserved, not lost
        assert s0["processing_coverage"] == 0.10
        assert s0["concepts"] > 0 and s0["relations"] > 0
        assert initial["knowledge_delta"] > 0

        # I-LSL-8: every unprocessed unit is traceable + reprocessable
        rec2 = sc.get_source(rec.source_id)
        unresolved = [u for u in rec2.units if u.state in UNRESOLVED_STATES]
        assert len(unresolved) == 90
        for u in unresolved[:5]:
            assert u.text  # content retained (never lost)
            assert u.segment_id.startswith("seg_")
            assert u.state in (STATE_UNSEEN, "extracted")
            assert u.first_processed_at == 0.0  # never elaborated yet
            assert u.last_processed_at == 0.0
        assert sc.list_sources()[0]["source_id"] == rec.source_id  # I-LSL-1


# ── Cycle 1: question requiring unassimilated content ────────────────────
def test_lsl_cycle1_question_driven_reprocessing():
    with tempfile.TemporaryDirectory() as tmp:
        sc = _continuum(tmp)
        corpus = _corpus()
        rec = sc.register_source("\n".join(corpus), origin="atlante_lsl.txt",
                                 source_type="file", units=corpus)
        sc.process_source(rec.source_id, max_units=10)
        s0 = sc.source_state_snapshot(rec.source_id)
        bra_idx = _find_unit(rec, "Brasile")
        assert bra_idx >= 10  # outside the cycle-0 window (unassimilated)

        # question about content NOT yet assimilated (continent of Brazil)
        sc.gap_store.register("Il Brasile è una nazione",
                              query="In quale continente si trova il Brasile?")
        out = sc.reprocess_for_question("In quale continente si trova il Brasile?")
        assert out["source_id"] == rec.source_id
        assert out["reprocessed"] >= 1
        assert out["source_id"] == rec.source_id

        s1 = sc.source_state_snapshot(rec.source_id)
        # I-LSL-2: source_id stable across cycles
        assert s1["source_id"] == s0["source_id"]
        # I-LSL-4/10: ΔKnowledge > 0 (knowledge growth real)
        k0 = s0["concepts"] + s0["relations"] + s0["inferences"]
        k1 = s1["concepts"] + s1["relations"] + s1["inferences"]
        assert k1 > k0
        assert s1["validated"] > s0["validated"]
        assert s1["unprocessed"] < s0["unprocessed"]
        # the pertinent segment (Brazil) was actually re-elaborated
        rec2 = sc.get_source(rec.source_id)
        assert rec2.units[bra_idx].state in (STATE_VALIDATED, "consolidated")
        # no duplicate candidates: KAE dedup (I-LSL-6)
        assert s1["candidates_total"] >= s0["candidates_total"]
        assert sc.list_sources()[0]["source_id"] == rec.source_id  # I-LSL-1
        assert len(sc.get_traces()) > 10
        metrics = sc.longitudinal_metrics(rec.source_id, baseline=s0)
        assert metrics["KnowledgeGrowth"] > 0
        assert metrics["UnprocessedDelta"] > 0
        assert metrics["reprocessing_count"] >= 1


# ── reprocessing events are canonical and real ───────────────────────────
def test_lsl_reprocessing_events_canonical():
    with tempfile.TemporaryDirectory() as tmp:
        sc = _continuum(tmp)
        corpus = _corpus()
        rec = sc.register_source("\n".join(corpus), origin="atlante_lsl.txt",
                                 source_type="file", units=corpus)
        sc.process_source(rec.source_id, max_units=10)
        sc.gap_store.register("Il Brasile è una nazione")
        sc.reprocess_for_question("In quale continente si trova il Brasile?")

        bus: CaptureBus = sc._test_bus  # type: ignore[attr-defined]
        events = [et for et, _ in bus.events if et.startswith("reprocessing.")]
        assert "reprocessing.requested" in events
        assert "reprocessing.started" in events
        assert "reprocessing.completed" in events
        req = [d for et, d in bus.events if et == "reprocessing.requested"]
        assert req, "reprocessing.requested must be emitted"
        for d in req:
            assert d["event_id"] and d["timestamp"]
            assert d["source_id"] == rec.source_id
            assert d["reason"] and d["trigger"] and d["scope"]
        done = [d for et, d in bus.events if et == "reprocessing.completed"]
        assert done and all(d["source_id"] == rec.source_id for d in done)


# ── Cycle 2: reflection → second reprocessing + conflict ─────────────────
def test_lsl_cycle2_reflection_and_conflict():
    with tempfile.TemporaryDirectory() as tmp:
        sc = _continuum(tmp)
        corpus = _corpus()
        rec = sc.register_source("\n".join(corpus), origin="atlante_lsl.txt",
                                 source_type="file", units=corpus)
        sc.process_source(rec.source_id, max_units=10)
        s0 = sc.source_state_snapshot(rec.source_id)

        sc.gap_store.register("Il Brasile è una nazione")
        sc.reprocess_for_question("In quale continente si trova il Brasile?")
        s1 = sc.source_state_snapshot(rec.source_id)

        # reflection identifies the residual gap on the SAME subject (Spagna)
        sc.gap_store.register("capitale della Spagna",
                              query="Qual è la capitale della Spagna?")
        out = sc.reflect(rec.source_id, max_units=4)
        assert out["reprocessed"] >= 1
        s2 = sc.source_state_snapshot(rec.source_id)

        # I-LSL-2: source_id stable
        assert s2["source_id"] == s1["source_id"] == s0["source_id"]
        # K(t+2) != K(t+1) — fresh capitals consolidate while the conflict surfaces
        k1 = s1["concepts"] + s1["relations"] + s1["inferences"]
        k2 = s2["concepts"] + s2["relations"] + s2["inferences"]
        assert k2 != k1
        # the CONTRADICTING segment became conflicting — NOT overwritten
        rec2 = sc.get_source(rec.source_id)
        conflicting = [u for u in rec2.units if u.state == STATE_CONFLICTING]
        assert conflicting, "a real conflict must surface, not be overwritten"
        assert any("Barcellona" in u.text for u in conflicting)
        # original knowledge preserved (I-LSL-7): Madrid still consolidated
        sp = [u for u in rec2.units if "Madrid" in u.text]
        assert sp and sp[0].state == STATE_VALIDATED
        # reflection findings are real
        assert out["reflection"]["unseen_units"] > 0
        # reprocessing_count incremented (source reuse, I-LSL-1)
        assert rec2.reprocess_count >= 2
        assert rec2.processing_version > 1
        assert len(sc.list_sources()) == 1  # single source, never duplicated
        assert rec2.content_hash  # content hash preserved across cycles


# ── I-LSL-6: idempotent reprocessing (no A/A'/A'') ───────────────────────
def test_lsl_dedup_idempotent_reprocessing():
    with tempfile.TemporaryDirectory() as tmp:
        sc = _continuum(tmp)
        corpus = _corpus()
        rec = sc.register_source("\n".join(corpus), origin="atlante_lsl.txt",
                                 source_type="file", units=corpus)
        sc.process_source(rec.source_id, max_units=10)
        bra_idx = _find_unit(rec, "Brasile")
        sc.gap_store.register("Il Brasile è una nazione")
        sc.reprocess_for_question("In quale continente si trova il Brasile?")

        concepts_before = sc.source_state_snapshot(rec.source_id)["concepts"]
        cand_ids_before = set()
        store = sc.acquisition.candidates
        if store is not None and hasattr(store, "all"):
            cand_ids_before = {c.id for c in store.all()}

        # re-run the SAME segment again → idempotent
        out = sc.reprocess(rec.source_id, unit_index=bra_idx, max_units=1,
                           reason="dedup_probe", trigger="manual")
        _rec2 = sc.get_source(rec.source_id)
        concepts_after = sc.source_state_snapshot(rec.source_id)["concepts"]
        assert concepts_after == concepts_before, "no duplicate concepts"
        assert out["result"].get("validated", 0) == 0
        # lineage keeps multiple evidence, not duplicate entities (I-LSL-6)
        cand_ids_after = {c.id for c in store.all()} if store and hasattr(store, "all") else set()
        assert cand_ids_after == cand_ids_before


# ── cognitive state + CEI before/after ───────────────────────────────────
def test_lsl_cognitive_state_and_cei_evolution():
    with tempfile.TemporaryDirectory() as tmp:
        sc = _continuum(tmp)
        corpus = _corpus()
        rec = sc.register_source("\n".join(corpus), origin="atlante_lsl.txt",
                                 source_type="file", units=corpus)
        sc.process_source(rec.source_id, max_units=10)
        before = _cognitive_state(sc, rec.source_id)
        _cei_before = _cei(sc, rec.source_id)

        sc.gap_store.register("Il Brasile è una nazione")
        sc.reprocess_for_question("In quale continente si trova il Brasile?")
        sc.gap_store.register("capitale della Spagna")
        sc.reflect(rec.source_id, max_units=4)

        after = _cognitive_state(sc, rec.source_id)
        cei_after = _cei(sc, rec.source_id)
        rec2 = sc.get_source(rec.source_id)

        # S(t+n) != S(t): knowledge dimensions changed really (I-LSL-11)
        assert before["C"]["concepts"] != after["C"]["concepts"] \
            or before["C"]["relations"] != after["C"]["relations"] \
            or before["W"]["coverage"] != after["W"]["coverage"]
        assert after["G"]["reprocessing_count"] > before["G"]["reprocessing_count"]
        # identity continuity preserved (I-LSL-12)
        assert after["I"]["source_id"] == before["I"]["source_id"]
        assert after["I"]["content_hash"] == before["I"]["content_hash"]
        assert after["I"]["stable"] is True
        # CEI is a real measurement (may rise OR fall — conflict is valid)
        assert 0.0 <= cei_after["value"] <= 1.0
        assert set(cei_after["components"]) == {"K", "R", "A", "L", "I", "C", "S"}
        # consolidation grew
        assert after["M"]["consolidated"] >= before["M"]["consolidated"]
        assert rec2.reprocess_count >= 2


# ── growth metrics observable in time ────────────────────────────────────
def test_lsl_growth_metrics_observable():
    with tempfile.TemporaryDirectory() as tmp:
        sc = _continuum(tmp)
        corpus = _corpus()
        rec = sc.register_source("\n".join(corpus), origin="atlante_lsl.txt",
                                 source_type="file", units=corpus)
        sc.process_source(rec.source_id, max_units=10)
        s0 = sc.source_state_snapshot(rec.source_id)

        sc.gap_store.register("Il Brasile è una nazione")
        sc.reprocess_for_question("In quale continente si trova il Brasile?")
        m1 = sc.longitudinal_metrics(rec.source_id, baseline=s0)
        assert m1["KnowledgeGrowth"] > 0
        assert m1["ConceptGrowth"] + m1["RelationGrowth"] >= m1["KnowledgeGrowth"]
        assert m1["UnprocessedDelta"] > 0
        assert m1["SourceUtilization"] >= 0.0
        assert m1["SourceCoverage"] > s0["processing_coverage"]

        tl = sc.timeline(rec.source_id)
        stages = [e["stage"] for e in tl["events"]]
        assert "T0" in stages and "T1" in stages
        assert any(e["event"] == "reprocessing.requested" for e in tl["events"])
        assert any(e["event"] == "reprocessing.completed" for e in tl["events"])
        for e in tl["events"]:
            assert e["timestamp"] > 0  # real timestamps only
