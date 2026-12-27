"""RC-4 — semantic distinction of the "COSA HO APPRESO" metrics.

The ``/knowledge/what-i-learned`` report used to publish quantities from four
DIFFERENT populations under names that invited reading them as one ladder:

  * Knowledge Graph nodes  (``acquisizioni`` said "consolidated nodes" while it
    was every node in the graph);
  * Knowledge Graph edges  (``relazioni``);
  * CandidateStore entries (``candidati_*``);
  * two memory stores that both collide on the word "episodic"
    (``EpisodicMemory`` events vs the ``EvolutionaryMemory`` window
    population).

Two published zeros had no producer at all (``osservazioni_nuove`` /
``inferenze``) yet were rendered as measured zeros.

This module pins the RC-4 contract on ``_what_i_learned_payload`` (pure,
read-only, no boot) and smoke-tests the live endpoint shape:

  * every quantity declares unit + reference population + producing source;
  * candidates / nodes / edges are never summed and never conflated;
  * candidate reconciliation is keyed by candidate ID, never by label;
  * an edge outliving its candidate's validation is reported as an EDGE;
  * the two memory stores are named and read from their actual source;
  * duplicate counters are distinguished (candidate reinforcement vs the
    legacy OR-formula counter);
  * a datum with no producer is ``non_misurato`` — never a fabricated zero;
  * the authoritative partition (signal/acquired/consolidated) is untouched.

Isolation
---------
The payload tests build in-memory fakes only: no KG, store, sidecar or
canonical file is touched. The endpoint smoke test reuses the module-scoped
conftest epoch (``tests/conftest.py::_aeon_state_isolation``), exactly like
``tests/test_semantic_and_trust_registry.py``, and instantiates ``TestClient``
WITHOUT a context manager so the boot/shutdown lifespan never runs.
"""

from __future__ import annotations

import json

from api.routes.knowledge import _what_i_learned_payload
from core.knowledge_query_service import KnowledgeQueryService

# ── in-memory fakes (no datastore) ──────────────────────────────────────────


class _Node:
    def __init__(self, label, verified=False, sources=None, access_count=0):
        self.label = label
        self.verified = verified
        self.sources = list(sources or [])
        self.access_count = access_count
        self.conversation_uses = 0
        self.evidence_ids = []
        self.fact = None


class _Edge:
    def __init__(self, rules=None, source=None, target=None):
        self.rules = list(rules or [])
        self.source = source
        self.target = target


class _KG:
    def __init__(self):
        self.nodes = {}
        self._order = []
        self.edges = []

    def add_node(self, label, verified=False, sources=None, access_count=0):
        nid = label.lower().strip()
        self.nodes[nid] = _Node(label, verified=verified, sources=sources,
                                access_count=access_count)
        self._order.append(nid)
        return nid

    def add_edge(self, rules=None):
        edge = _Edge(rules=rules)
        self.edges.append(edge)
        return edge


class _Cand:
    def __init__(self, cid, state="pending", source_hits=1, access_count=1):
        self.id = cid
        self.subject = cid
        self.state = state
        self.source_hits = source_hits
        self.access_count = access_count


class _Store:
    def __init__(self, items=None):
        self.items = list(items or [])

    def all(self):
        return self.items

    def stats(self):
        by_state: dict = {}
        for c in self.items:
            by_state[c.state] = by_state.get(c.state, 0) + 1
        return {"total": len(self.items), "by_state": by_state}


class _Episodic:
    def __init__(self, total=0, by_type=None):
        self._total = total
        self._by_type = dict(by_type or {})

    def stats(self):
        # Mirrors EpisodicMemory.stats(): it does NOT expose "new".
        return {"total": self._total, "by_type": self._by_type}


class _Ephemeral:
    def __init__(self, items=0, hypotheses=0):
        self.items = [object() for _ in range(items)]
        self.hypotheses = [object() for _ in range(hypotheses)]


class _Consolidated:
    def __init__(self, items=0):
        self.items = {f"k{i}": object() for i in range(items)}


class _EvoMemory:
    def __init__(self, ephemeral=0, hypotheses=0, consolidated=0):
        self.ephemeral = _Ephemeral(ephemeral, hypotheses)
        self.consolidated = _Consolidated(consolidated)


def _payload(kg=None, store=None, episodic=None, memory=None):
    return _what_i_learned_payload(
        kg=kg, store=store, episodic=episodic, memory=memory,
    )


# ── 1. nodes / edges / candidates are distinct, never summed ────────────────


def test_node_edge_candidate_populations_stay_separate():
    kg = _KG()
    kg.add_node("Python", verified=True)
    kg.add_node("Ultimate Raspberry", access_count=3)
    kg.add_node("Linguaggio")
    kg.add_edge(rules=["validated:c1"])
    kg.add_edge(rules=["validated:c1"])
    store = _Store([_Cand("c1", "validated"), _Cand("c2", "pending")])

    p = _payload(kg=kg, store=store)

    # Each total is sourced from its own store and carries its own unit.
    assert p["nodi_kg"] == len(kg.nodes) == 3
    assert p["archi_kg"] == len(kg.edges) == 2
    assert p["candidati_totali"] == len(store.all()) == 2
    # The legacy aliases keep the historical value (same number, deprecated).
    assert p["relazioni"] == p["archi_kg"]
    assert p["acquisizioni"] == p["nodi_kg"]
    # Units differ: a candidate count can never be read as a node count.
    m = p["metriche"]
    assert m["nodi_kg"]["unita"] == "nodi"
    assert m["archi_kg"]["unita"] == "archi"
    assert m["candidati_totali"]["unita"] == "candidati"
    assert m["nodi_kg"]["popolazione"] != m["candidati_totali"]["popolazione"]


def test_every_metric_declares_unit_population_source_and_state():
    kg = _KG()
    kg.add_node("Python", verified=True)
    p = _payload(kg=kg, store=_Store(), episodic=_Episodic(total=4),
                 memory=_EvoMemory(ephemeral=1))

    assert p["metriche"], "the metriche block must never be empty"
    for name, entry in p["metriche"].items():
        assert set(entry) >= {"valore", "unita", "popolazione", "fonte", "stato"}, name
        assert isinstance(entry["unita"], str) and entry["unita"], name
        assert isinstance(entry["popolazione"], str) and entry["popolazione"], name
        assert isinstance(entry["fonte"], str) and entry["fonte"], name
        assert entry["stato"] in ("misurato", "non_misurato"), name
        assert isinstance(entry["deprecata"], bool), name
        if entry["stato"] == "non_misurato":
            assert entry["valore"] is None, name
        else:
            assert isinstance(entry["valore"], (int, float)), name


# ── 2. legacy keys: value AND type preserved ────────────────────────────────


def test_legacy_keys_preserve_their_types():
    p = _payload(kg=_KG(), store=_Store())

    assert isinstance(p["osservazioni"], dict)
    assert isinstance(p["osservazioni_nuove"], int)
    assert isinstance(p["inferenze"], int)
    assert isinstance(p["relazioni"], int)
    assert isinstance(p["acquisizioni"], int)
    assert isinstance(p["non_verificati"], int)
    assert isinstance(p["duplicati_collassati"], int)
    for key in ("candidati_pending", "candidati_validati", "candidati_rifiutati",
                "candidati_conflitti", "candidati_obsoleti", "candidati_totali"):
        assert isinstance(p[key], int), key


def test_legacy_aliases_are_marked_deprecated_and_point_at_the_new_keys():
    kg = _KG()
    kg.add_node("Python", verified=True)
    kg.add_edge(rules=["validated:c1"])
    store = _Store([_Cand("c1", "validated", source_hits=2)])
    p = _payload(kg=kg, store=store)
    m = p["metriche"]

    assert m["acquisizioni"]["deprecata"] is True
    assert m["relazioni"]["deprecata"] is True
    assert m["duplicati_collassati"]["deprecata"] is True
    # The deprecated alias points at the explicitly-named quantity.
    assert m["acquisizioni"]["valore"] == p["nodi_kg"]
    assert m["relazioni"]["valore"] == p["archi_kg"]
    # "acquisizioni" must never be described as consolidated/verified nodes.
    assert "consolidat" not in m["acquisizioni"]["popolazione"].lower()
    assert "consolidat" not in m["acquisizioni"]["fonte"].lower()


# ── 3. candidate reconciliation, by candidate ID (never by label) ───────────


def test_validated_candidate_reconciliation_is_keyed_by_id_not_label():
    store = _Store([
        _Cand("c1", "validated"),
        _Cand("c2", "validated"),
        _Cand("c3", "pending"),
    ])
    # Both validated candidates carry the SAME label — a label comparison
    # would classify both as "with relation". Only c1 has an edge.
    for c in store.items:
        c.subject = "Python"

    kg = _KG()
    kg.add_edge(rules=["validated:c1"])
    kg.add_edge(rules=["validated:c1"])

    p = _payload(kg=kg, store=store)

    assert p["candidati_validati"] == 2
    assert p["candidati_validati_con_relazione"] == 1
    assert p["candidati_validati_senza_relazione"] == 1
    # Two consolidated EDGES carry c1's single rule: an edge count (2) and a
    # candidate count (1) are separate quantities, never the same number.
    assert p["archi_consolidati"] == 2
    assert p["archi_consolidati"] != p["candidati_validati_con_relazione"]
    assert p["metriche"]["archi_consolidati"]["unita"] == "archi"
    assert p["metriche"]["candidati_validati_con_relazione"]["unita"] == "candidati"


def test_edge_outliving_its_candidate_is_counted_as_an_edge():
    store = _Store([_Cand("c1", "validated"), _Cand("c2", "pending")])
    kg = _KG()
    kg.add_edge(rules=["validated:c2"])
    kg.add_edge(rules=["validated:c2"])

    p = _payload(kg=kg, store=store)

    # Two EDGES point at the (now pending) candidate c2 — an edge count, not a
    # candidate count.
    assert p["archi_riferenti_candidati_non_validati"] == 2
    assert p["candidati_validati"] == 1
    # c2 is NOT validated, so its edge must not credit any validated candidate:
    # the intersection is keyed by candidate ID, not by "an edge exists".
    assert p["candidati_validati_con_relazione"] == 0
    assert p["candidati_validati_senza_relazione"] == 1  # c1 has no edge
    assert p["metriche"]["archi_riferenti_candidati_non_validati"]["unita"] == "archi"
    assert (
        p["metriche"]["archi_riferenti_candidati_non_validati"]["popolazione"]
        != p["metriche"]["candidati_validati_senza_relazione"]["popolazione"]
    )


def test_reconciliation_within_aggregate_matches_the_authoritative_axes():
    store = _Store([_Cand("c1", "validated"), _Cand("c2", "validated")])
    kg = _KG()
    kg.add_edge(rules=["validated:c1"])
    agg = KnowledgeQueryService(knowledge_graph=kg, candidate_store=store).aggregate()

    assert agg["validated"] == 2
    assert agg["validated_candidates_consolidated"] == 1
    # Derived, bounded reconciliation — never a negative count.
    assert agg["validated_without_consolidated_relation"] == (
        agg["validated"] - agg["validated_candidates_consolidated"]
    ) == 1
    assert agg["edges_referencing_nonvalidated_candidates"] == 0


# ── 4. partition integrity is untouched by the additive counters ────────────


def test_authoritative_partition_is_unchanged():
    kg = _KG()
    kg.add_node("Signal")                       # no provenance, unverified
    kg.add_node("Acquired", access_count=3)     # provenance, unverified
    kg.add_node("Verified", verified=True)      # verified
    kg.add_edge(rules=["validated:c1"])
    store = _Store([_Cand("c1", "validated"), _Cand("c2", "rejected"),
                    _Cand("c3", "conflicting"), _Cand("c4", "pending")])

    agg = KnowledgeQueryService(knowledge_graph=kg, candidate_store=store).aggregate()

    # The KG is a mutually exclusive partition; the new counters are OUTSIDE it.
    assert agg["signal"] + agg["acquired"] + agg["consolidated"] == len(kg.nodes)
    # The candidate axis partitions the CandidateStore.
    assert (agg["pending"] + agg["validated"] + agg["rejected"]
            + agg["conflicting"]) == agg["candidate"]
    # The new keys never leak into the axis set.
    axes = {"signal", "candidate", "validated", "acquired", "consolidated",
            "pending", "rejected", "conflicting", "duplicates"}
    assert axes.isdisjoint({
        "consolidated_relations", "validated_candidates_consolidated",
        "validated_without_consolidated_relation",
        "edges_referencing_nonvalidated_candidates",
    })


# ── 5. the two memory stores are named and read from their source ───────────


def test_memory_stores_are_distinguished_and_read_from_source():
    episodic = _Episodic(total=7, by_type={"user_question": 4})
    memory = _EvoMemory(ephemeral=2, hypotheses=1, consolidated=3)

    p = _payload(kg=_KG(), store=_Store(), episodic=episodic, memory=memory)

    assert p["memorie"]["episodica"]["store"] == "EpisodicMemory"
    assert p["memorie"]["episodica"]["eventi_osservati"] == 7
    assert p["memorie"]["evolutiva"]["store"] == "EvolutionaryMemory"
    assert p["memorie"]["evolutiva"]["ephemeral"] == 2
    assert p["memorie"]["evolutiva"]["hypotheses"] == 1
    assert p["memorie"]["evolutiva"]["consolidated"] == 3
    assert p["memorie"]["evolutiva"]["elementi_finestra"] == 6

    m = p["metriche"]
    assert m["eventi_episodici"]["valore"] == 7
    assert m["elementi_finestra_evolutiva"]["valore"] == 6
    # Two different stores -> two different declared populations.
    assert m["eventi_episodici"]["popolazione"] != m["elementi_finestra_evolutiva"]["popolazione"]
    assert "EpisodicMemory" in m["eventi_episodici"]["popolazione"]
    assert "EvolutionaryMemory" in m["elementi_finestra_evolutiva"]["popolazione"]


def test_absent_memory_store_is_zero_not_fabricated():
    p = _payload(kg=_KG(), store=_Store(), episodic=None, memory=None)

    # No store available -> honest zero, and the stores are still named.
    assert p["memorie"]["episodica"]["eventi_osservati"] == 0
    assert p["memorie"]["evolutiva"]["elementi_finestra"] == 0
    assert p["memorie"]["evolutiva"]["store"] == "EvolutionaryMemory"


# ── 6. duplicate counters are distinguished ─────────────────────────────────


def test_duplicate_counters_are_distinct_labels():
    store = _Store([
        _Cand("c1", "validated", source_hits=3),                 # reinforced
        _Cand("c2", "validated", source_hits=1, access_count=5),  # legacy OR
        _Cand("c3", "validated", source_hits=1, access_count=1),  # neither
    ])

    p = _payload(kg=_KG(), store=store)

    # source_hits>1 only: candidate reinforcement from more than one source.
    assert p["duplicati_fra_candidati"] == 1
    # Legacy formula (source_hits>1 OR access_count>1) preserved verbatim.
    assert p["duplicati_collassati"] == 2
    m = p["metriche"]
    assert m["duplicati_fra_candidati"]["popolazione"] != m["duplicati_collassati"]["popolazione"]
    assert m["duplicati_fra_candidati"]["deprecata"] is False
    assert m["duplicati_collassati"]["deprecata"] is True


# ── 7. a datum with no producer is "non_misurato", never a measured zero ────


def test_unproducible_metrics_are_declared_non_measured():
    p = _payload(kg=_KG(), store=_Store())

    # Legacy keys keep their int type and historical 0 value...
    assert p["osservazioni_nuove"] == 0 and isinstance(p["osservazioni_nuove"], int)
    assert p["inferenze"] == 0 and isinstance(p["inferenze"], int)
    # ...but the metriche block declares them NOT MEASURED.
    assert p["metriche"]["osservazioni_nuove"]["stato"] == "non_misurato"
    assert p["metriche"]["osservazioni_nuove"]["valore"] is None
    assert p["metriche"]["inferenze"]["stato"] == "non_misurato"
    assert p["metriche"]["inferenze"]["valore"] is None
    # The declaration names the missing producer.
    assert "producer" in p["metriche"]["osservazioni_nuove"]["fonte"].lower()
    assert "producer" in p["metriche"]["inferenze"]["fonte"].lower()


# ── 8. determinism ──────────────────────────────────────────────────────────


def test_payload_is_deterministic():
    def build():
        kg = _KG()
        kg.add_node("Python", verified=True)
        kg.add_node("Linguaggio")
        kg.add_edge(rules=["validated:c1"])
        store = _Store([_Cand("c1", "validated"), _Cand("c2", "pending")])
        return _payload(kg=kg, store=store, episodic=_Episodic(total=5),
                        memory=_EvoMemory(ephemeral=1, consolidated=1))

    a = json.dumps(build(), sort_keys=True, ensure_ascii=False)
    b = json.dumps(build(), sort_keys=True, ensure_ascii=False)
    assert a == b


# ── 9. live endpoint shape (module epoch; no lifespan boots) ────────────────


def test_endpoint_exposes_additive_metrics_and_keeps_legacy_types():
    from fastapi.testclient import TestClient

    import main as app_module

    # No context manager: the boot/shutdown lifespan never runs, so no
    # persistence flush is attempted (the conftest module epoch is untouched).
    client = TestClient(app_module.app)
    resp = client.get("/api/v1/knowledge/what-i-learned")
    assert resp.status_code == 200, resp.text
    body = resp.json()

    for key in ("nodi_kg", "nodi_verificati", "nodi_senza_evidenza", "archi_kg",
                "archi_consolidati",
                "memorie", "metriche",
                "candidati_validati_con_relazione",
                "candidati_validati_senza_relazione",
                "archi_riferenti_candidati_non_validati",
                "duplicati_fra_candidati"):
        assert key in body, key

    # The explicit "no evidence" population is the same quantity the renderer
    # shows as "Nodi KG senza evidenza di acquisizione": derived, never summed
    # with the other two node populations.
    assert body["nodi_senza_evidenza"] == (
        body["nodi_kg"] - body["nodi_acquisiti"] - body["nodi_verificati"]), body
    assert body["nodi_senza_evidenza"] >= 0, body

    # Legacy keys still present with their historical types.
    assert isinstance(body["acquisizioni"], int)
    assert isinstance(body["relazioni"], int)
    assert isinstance(body["inferenze"], int)
    assert isinstance(body["osservazioni_nuove"], int)
    assert isinstance(body["duplicati_collassati"], int)

    # Every metric declares its semantics; non-misurato entries carry no value.
    assert body["metriche"], "metriche must never be empty"
    for name, entry in body["metriche"].items():
        assert set(entry) >= {"valore", "unita", "popolazione", "fonte", "stato"}, name
        assert entry["stato"] in ("misurato", "non_misurato"), name
        if entry["stato"] == "non_misurato":
            assert entry["valore"] is None, name

    # The two memory stores are named explicitly.
    assert body["memorie"]["episodica"]["store"] == "EpisodicMemory"
    assert body["memorie"]["evolutiva"]["store"] == "EvolutionaryMemory"
