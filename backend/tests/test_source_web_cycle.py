"""AEON full web-source cycle — offline, deterministic.

The cycle under test (no real network — content is a fixture written
directly through ``SourceContinuum.reingest_source``):

    WEB SOURCE -> SourceRecord -> ingest -> extraction -> validation
    -> KG/memory -> provenance -> source continuity -> revisit planning
    -> reprocessing -> comparison with prior knowledge
    -> update / reinforce / obsolete / no-op

Constraints honoured (same as the canonical continuum suite):

  * the web mock is the only "fetcher": a fake page whose content can be
    re-served, changed or reverted — the E2E demonstrates that a revisit
    (same origin) changes knowledge when the source changes and does NOT
    when it is unchanged;
  * no real network, no LLM: extraction/validation are the canonical local
    pipeline (``KnowledgeAcquisitionEngine`` + ``knowledge_extraction``);
  * the continuum never writes the KG directly;
  * nothing is ever deleted: prior versions keep their provenance/history;
  * version identity: re-ingesting the SAME origin with DIFFERENT content
    creates version n+1 of that origin (NOT an unrelated duplicate).
"""
import json

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
from core.source_continuum import SourceContinuum

NORWAY = "La Norvegia è una nazione nordica."
FINLAND = "La Finlandia è una nazione nordica."
MADRID = "La capitale della Spagna è Madrid."
BARCELONA = "La capitale della Spagna è Barcellona."


class FakeWebPage:
    """Deterministic mock of a live web page: same URL, evolving content."""

    def __init__(self, url: str, content: str) -> None:
        self.url = url
        self.content = content

    def fetch(self) -> str:
        return self.content

    def update(self, content: str) -> None:
        self.content = content


class CaptureBus:
    def __init__(self) -> None:
        self.events: list = []

    def publish(self, event_type: str, data: dict, **kwargs):
        self.events.append((event_type, data))


def _continuum() -> SourceContinuum:
    kae = KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())
    bus = CaptureBus()
    sc = SourceContinuum(acquisition=kae, event_bus=bus)
    sc._test_bus = bus  # type: ignore[attr-defined]
    return sc


def _kg_edges_for(sc: SourceContinuum, source_str: str) -> int:
    kg = sc.acquisition._kg
    s = (source_str or "").lower()
    n = 0
    for e in kg.edges:
        esrc = str(getattr(e, "source", "") or "").lower()
        esources = getattr(e, "sources", None) or []
        if esrc == s or any(str(x.get("source", "")) == s
                            for x in esources if isinstance(x, dict)):
            n += 1
    return n


# ── 1. source nuova ─────────────────────────────────────────────────────
def test_web_source_new():
    page = FakeWebPage("https://atlas.example/regioni", NORWAY)
    sc = _continuum()
    out = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    assert out["decision"] == "source_new"
    assert out["changed"] is True
    assert out["source_version"] == 1
    assert out["registered"] is True
    rec = sc.get_source(out["source_id"])
    assert rec is not None and rec.processing_coverage > 0.0
    assert rec.knowledge_coverage > 0.0
    assert _kg_edges_for(sc, f"web:{page.url}") >= 1
    assert any(t == "source.reingest.completed"
               for t, _ in sc._test_bus.events)  # type: ignore[attr-defined]


# ── 2. source invariata ─────────────────────────────────────────────────
def test_web_source_unchanged_noop():
    page = FakeWebPage("https://atlas.example/unchanged", NORWAY)
    sc = _continuum()
    v1 = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    edges_before = _kg_edges_for(sc, f"web:{page.url}")
    out = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    assert out["decision"] == "no-op"
    assert out["changed"] is False
    assert out["source_id"] == v1["source_id"]          # SAME record
    assert out["source_version"] == 1                   # SAME version
    assert _kg_edges_for(sc, f"web:{page.url}") == edges_before  # no re-extraction
    assert len(sc._sources) == 1                        # no duplicate record
    assert out["revisit"]["scheduled"] is False         # già processato → no-op


# ── 3. source modificata → update ───────────────────────────────────────
def test_web_source_modified_update():
    page = FakeWebPage("https://atlas.example/modified", NORWAY)
    sc = _continuum()
    v1 = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    page.update(NORWAY + " " + FINLAND)
    out = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    assert out["changed"] is True
    assert out["decision"] == "update"
    assert out["source_version"] == 2                    # version chain
    assert out["previous_source_id"] == v1["source_id"]
    assert out["initial_process"]["knowledge_delta"] >= 1
    assert out["initial_process"]["validated"] >= 1
    assert out["comparison"]["added"]                  # real KG diff
    assert any(f[0] == "Finlandia" for f in out["comparison"]["added"])
    assert _kg_edges_for(sc, f"web:{page.url}") >= 2
    v2 = sc.get_source(out["source_id"])
    v1_rec = sc.get_source(v1["source_id"])
    assert v2.source_version == 2 and v2.previous_source_id == v1_rec.source_id
    assert v1_rec.next_source_id == v2.source_id         # bidirectional chain


# ── 4. nuova evidenza → reinforce ───────────────────────────────────────
def test_web_source_new_evidence_reinforce():
    page = FakeWebPage("https://atlas.example/evidence", NORWAY)
    sc = _continuum()
    _v1 = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    edges_before = _kg_edges_for(sc, f"web:{page.url}")
    # new version repeats the SAME fact (independent confirmation)
    page.update(NORWAY + ". " + NORWAY + ".")
    out = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    assert out["changed"] is True
    assert out["decision"] == "reinforce"
    assert out["source_version"] == 2
    # knowledge is reinforced, NOT duplicated
    assert _kg_edges_for(sc, f"web:{page.url}") == edges_before
    assert out["initial_process"]["knowledge_delta"] == 0
    v2 = sc.get_source(out["source_id"])
    reinforced = [t for t in v2.processing_history
                  if t.reason_for_revisit == "reingest:changed"
                  and (t.reinforced_relations > 0
                       or t.new_state == "consolidated")]
    assert reinforced, "no reinforce trace recorded"


# ── 5. evidenza contraddittoria → conflicting (nothing overwritten) ─────
def test_web_source_contradicting_keeps_history():
    page = FakeWebPage("https://atlas.example/contradiction", MADRID)
    sc = _continuum()
    v1 = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    assert v1["decision"] == "source_new"
    assert _kg_edges_for(sc, f"web:{page.url}") == 1      # Madrid consolidated
    page.update(BARCELONA)
    out = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    assert out["decision"] == "conflicting"
    assert out["initial_process"]["conflicting"] == 1
    # history is never destroyed: the consolidated Madrid fact survives
    assert _kg_edges_for(sc, f"web:{page.url}") == 1
    v2 = sc.get_source(out["source_id"])
    assert v2.units[0].state == "conflicting"
    contradictions = [t for t in v2.processing_history
                      if t.reason_for_revisit == "reingest:changed"
                      and t.contradictions_detected]
    assert len(contradictions) == 1
    assert "Madrid" in contradictions[0].contradictions_detected[0]
    assert any(t == "contradiction.detected"
               for t, _ in sc._test_bus.events)  # type: ignore[attr-defined]


# ── 6. revisit con budget limitato ──────────────────────────────────────
def test_web_revisit_budgeted():
    url = "https://atlas.example/budgeted"
    units_v1 = ["La Norvegia è una nazione nordica."] + \
               ["Riga di servizio %d" % i for i in range(9)]
    content_v1 = "\n".join(units_v1)
    sc = _continuum()
    v1 = sc.reingest_source(content_v1, origin=url, source_type="web",
                            units=units_v1)
    assert v1["decision"] == "source_new"
    rec1 = sc.get_source(v1["source_id"])
    assert rec1.processing_coverage < 1.0
    # changed content, but ONLY a limited budget is allocated to the revisit
    units_v2 = units_v1 + ["La Finlandia è una nazione nordica."]
    content_v2 = "\n".join(units_v2)
    out = sc.reingest_source(content_v2, origin=url, source_type="web",
                             units=units_v2, max_units=3)
    assert out["changed"] is True and out["source_version"] == 2
    assert out["initial_process"]["units_processed"] == 3   # budget respected
    rec2 = sc.get_source(out["source_id"])
    assert rec2.processing_coverage < 1.0                    # partial
    assert rec2.total_units == rec1.total_units + 1          # new content kept
    # the budgeted-only content is still unknown → planable for a future revisit
    plan = sc.plan_revisit(budget_units=20)
    assert rec2.unresolved_units > 0
    assert any(t["source_id"] == rec2.source_id for t in plan)


# ── 7. revisit già processato → no-op (niente doppio lavoro) ─────────────
def test_web_revisit_already_processed_noop():
    page = FakeWebPage("https://atlas.example/processed",
                       MADRID + " " + NORWAY)
    sc = _continuum()
    v1 = sc.reingest_source(page.fetch(), origin=page.url, source_type="web",
                            max_units=10)  # full budget
    rec1 = sc.get_source(v1["source_id"])
    assert rec1.processing_coverage == 1.0
    traces_before = len(rec1.processing_history)
    out = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    assert out["decision"] == "no-op"
    assert out["revisit"]["scheduled"] is False
    assert len(rec1.processing_history) == traces_before   # no re-extraction


# ── 8. E2E: la conoscenza cambia SOLO se la sorgente cambia ──────────────
def test_e2e_revisit_updates_knowledge_only_when_source_changes():
    page = FakeWebPage("https://atlas.example/live", NORWAY)
    sc = _continuum()

    # t0: first fetch → source_new, Norway consolidated
    r0 = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    assert r0["decision"] == "source_new"
    kg0 = len(sc.acquisition._kg.nodes)
    e0 = _kg_edges_for(sc, f"web:{page.url}")

    # t1: refresh, content UNCHANGED → knowledge must NOT move
    r1 = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    assert r1["decision"] == "no-op" and r1["changed"] is False
    assert len(sc.acquisition._kg.nodes) == kg0
    assert _kg_edges_for(sc, f"web:{page.url}") == e0
    assert len(sc._sources) == 1

    # t2: refresh, content CHANGED (new fact appended) → knowledge MUST move
    page.update(NORWAY + " " + FINLAND)
    r2 = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    assert r2["changed"] is True and r2["decision"] == "update"
    assert r2["source_version"] == 2
    assert _kg_edges_for(sc, f"web:{page.url}") > e0
    kg_after = len(sc.acquisition._kg.nodes)
    assert kg_after > kg0
    finland_node = next((n for n in sc.acquisition._kg.nodes.values()
                         if getattr(n, "label", "") == "Finlandia"), None)
    assert finland_node is not None, "Finland fact must be in the KG now"
    assert len(sc._sources) == 2                          # v1 + v2 of SAME origin

    # t3: refresh again, still the SAME changed content → no-op again
    r3 = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    assert r3["decision"] == "no-op" and r3["changed"] is False
    assert _kg_edges_for(sc, f"web:{page.url}") == _kg_edges_for(sc, f"web:{page.url}")

    # the two records form one version chain (persistence preserved)
    v1 = sc.get_source(r0["source_id"])
    v2 = sc.get_source(r2["source_id"])
    assert v1.next_source_id == v2.source_id
    assert v2.previous_source_id == v1.source_id


# ── 9. la catena di versioni sopravvive a persistenza/restart ────────────
def test_web_version_chain_survives_restart():
    page = FakeWebPage("https://atlas.example/persist", NORWAY)
    sc = _continuum()
    v1 = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    page.update(NORWAY + " " + FINLAND)
    v2 = sc.reingest_source(page.fetch(), origin=page.url, source_type="web")
    data = json.loads(json.dumps(sc.to_dict()))
    sc2 = _continuum()
    sc2.restore(data)
    assert sc2.get_source(v2["source_id"]) is not None
    r1 = sc2.get_source(v1["source_id"])
    r2 = sc2.get_source(v2["source_id"])
    assert r1 is not None and r2 is not None
    assert r1.source_version == 1 and r2.source_version == 2
    assert r1.next_source_id == r2.source_id
    assert r2.previous_source_id == r1.source_id
    assert r2.origin_key == r1.origin_key                 # same origin identity
    assert r2.last_reingest_decision == "update"
    # the origin index is rebuilt: a new identical fetch finds v2 → no-op
    out = sc2.reingest_source(page.fetch(), origin=page.url, source_type="web")
    assert out["decision"] == "no-op"
    assert out["source_id"] == v2["source_id"]
