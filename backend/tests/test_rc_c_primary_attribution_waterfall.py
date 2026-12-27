"""RC-C ATTRIBUTION WATERFALL — PRIMARY-ONLY CREDITING (regression, versioned).

ROOT CAUSE (fixed 2026-10-10, ``api/routes/ask.py::_emit_knowledge_reuse``):
The `/ask` knowledge-reuse producer applied the ask-level produced outcome (the
reasoning strategy that actually built the answer) to EVERY matched Knowledge
Graph concept in ``kg_nodes[:8]``. A non-primary matched node — e.g. the value
``basato su Linux`` pulled in as a MEMORY_DEDUCTION premise — was therefore
credited with the produced strategy. Because ``ReasoningPolicyStore.record_outcome``
also mirrors every outcome into the ``general`` aggregate, a SINGLE real
deduction on the primary concept leaked as a SECOND use in ``general`` and could
cross the reorder gate under a context that never reasoned about it
(``psc_2``/``psc_3``/``vsc_r2`` residue).

FIX: only the PRIMARY matched concept receives the ask-level engaged stage; a
non-primary matched node is a plain retrieval observation (``stage ==
"retrieved"``) and is never credited.

This module proves the property end-to-end on the REAL public `/ask` path
(UR corpus ingested ONLY via the public source-continuum API), with a wired
negative control and a cross-process determinism gate. No mock, no LLM, no
synthetic events, no threshold changes, no KG bypass.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from typing import Any, Dict, List

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm
from core.behavioral_adaptation import (
    DOMAIN_COMPOSITION,
    EXECUTABLE_OUTPUT_STRATEGIES,
    _derive_reasoning_strategy,
)
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CANONICAL_LIVE = os.path.join(BACKEND, "state.json")

CONCEPT = "Ultimate Raspberry"
ENGAGED_STAGES = ("activated", "used_in_reasoning", "used_in_response")

_EVOLUTION_STORES = [
    ("knowledge_reuse", "knowledge_reuse.json"),
    ("cognitive_adaptation", "cognitive_adaptation.json"),
    ("reasoning_policy", "reasoning_policy.json"),
    ("behavioral_adaptation", "behavioral_adaptation.json"),
    ("evolutionary_continuity", "evolutionary_continuity.json"),
    ("self_correction", "self_correction.json"),
    ("cognitive_continuity", "cognitive_continuity.json"),
]

QUESTIONS = [
    "Che cos'\u00e8 Ultimate Raspberry?",
    "Spiega cos'\u00e8 Ultimate Raspberry.",
    "Quali sono le caratteristiche di Ultimate Raspberry?",
    "Perch\u00e9 Ultimate Raspberry usa Linux?",
    "Come gestisce il calcolo Ultimate Raspberry?",
]

_BASE_KG_NODES = dict(_sm.acquisition._kg.nodes)


def _flush_response_cache() -> None:
    from api.routes.ask import _response_cache

    _response_cache._entries.clear()
    _response_cache._access_order.clear()


def _memory_snapshot_ids() -> set:
    seen, ids = set(), set()
    for item in _sm.memory.get_all():
        if item.id in seen:
            continue
        seen.add(item.id)
        ids.add(item.id)
    return ids


def _restore_memory(snapshot_ids: set) -> None:
    mem = _sm.memory
    mem.ephemeral.items[:] = [i for i in mem.ephemeral.items if i.id in snapshot_ids]
    mem.ephemeral.hypotheses[:] = [i for i in mem.ephemeral.hypotheses if i.id in snapshot_ids]
    for iid in list(mem.consolidated.items.keys()):
        if iid not in snapshot_ids:
            mem.consolidated.items.pop(iid, None)
            mem.consolidated.stable_knowledge.pop(iid, None)
            mem.consolidated._index.remove(iid)
    mem._invalidate_retrieve_cache()
    proj = getattr(_sm, "knowledge_memory_projection", None)
    if proj is not None and hasattr(proj, "resync"):
        proj.resync()


def _ask(client: TestClient, q: str) -> Dict[str, Any]:
    _flush_response_cache()
    r = client.post("/api/v1/ask", json={"question": q})
    assert r.status_code == 200, r.text
    return r.json()


def _waterfall_projection() -> List[Dict[str, Any]]:
    """Every recorded reuse event as (concept, stage, strategy) — the projection
    whose SHAPE the waterfall fix constrains."""
    out = []
    for e in _sm.knowledge_reuse.use_events():
        out.append({
            "concept": e.get("concept_label"),
            "stage": e.get("stage"),
            "strategy": _derive_reasoning_strategy(e),
        })
    return out


@pytest.fixture(scope="module")
def waterfall_env():
    tmp = tempfile.mkdtemp(prefix="rc_c_waterfall_")
    with TestClient(main.app) as client:
        main._rate_hits.clear()
        pre_node_ids = set(_sm.acquisition._kg.nodes.keys())
        pre_candidate_ids = set(_sm.candidate_store._candidates.keys())
        mem_snapshot_ids = _memory_snapshot_ids()
        tmp_abs = os.path.abspath(tmp)
        orig_store_paths = {}
        for attr, file_name in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "_file"):
                orig_store_paths[attr] = (store._data_dir, store._file)
                store._data_dir = tmp_abs
                store._file = os.path.join(tmp_abs, file_name)
        for attr, _ in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "reset"):
                store.reset()
        kg_snapshot = dict(_sm.acquisition._kg.nodes)
        kg_edges_snapshot = list(_sm.acquisition._kg.edges)
        for nid in sorted(set(kg_snapshot) - set(_BASE_KG_NODES)):
            _sm.acquisition.remove_node(nid)

        reg = client.post(
            "/api/v1/source-continuum/register",
            json={
                "origin": "Ultimate Computing field manual - 2026.pdf",
                "source_type": "file",
                "units": list(UR_CORPUS),
            },
        )
        assert reg.status_code == 200, reg.text
        source_id = reg.json()["source_id"]
        proc = client.post(
            f"/api/v1/source-continuum/sources/{source_id}/process",
            json={"max_units": len(UR_CORPUS), "reason": "initial_acquisition"},
        )
        assert proc.status_code == 200, proc.text

        for q in QUESTIONS:
            _ask(client, q)

        yield {"client": client, "tmp": tmp_abs}

        kg = _sm.acquisition._kg
        for node_id in set(kg.nodes.keys()) - pre_node_ids:
            _sm.acquisition.remove_node(node_id)
        restored = {cid: c for cid, c in _sm.candidate_store._candidates.items()
                    if cid in pre_candidate_ids}
        _sm.candidate_store._candidates.clear()
        _sm.candidate_store._candidates.update(restored)
        kg.nodes.clear()
        kg.nodes.update(kg_snapshot)
        kg.edges[:] = kg_edges_snapshot
        kg._node_index = {n.label.lower().strip(): nid for nid, n in kg.nodes.items()}
        kg._type_index = {}
        for nid, n in kg.nodes.items():
            kg._type_index.setdefault(getattr(n, "node_type", "concept"), []).append(nid)
        kg._rebuild_edge_index()
        for attr, _ in _EVOLUTION_STORES:
            store = getattr(_sm, attr, None)
            if store is not None and hasattr(store, "_file"):
                orig_dir, orig_file = orig_store_paths.get(attr, (store._data_dir, store._file))
                store._data_dir = orig_dir
                store._file = orig_file
                if hasattr(store, "_load"):
                    store._load()
                if hasattr(store, "_process_seen"):
                    store._process_seen = set()
        _restore_memory(mem_snapshot_ids)


# ── positive: the primary concept carries the produced reasoning outcome ────
def test_primary_concept_receives_the_engaged_producer_outcome(waterfall_env):
    """The primary matched concept is credited with a REAL engaged outcome from
    the strategy that actually produced it (ADR Option A: the executable
    producer, DOMAIN_COMPOSITION, leads the reorder), measured from a real
    before→after pair."""
    engaged = []
    for e in _sm.knowledge_reuse.use_events(CONCEPT):
        if e.get("stage") in ENGAGED_STAGES:
            engaged.append((_derive_reasoning_strategy(e), e.get("confidence_before"),
                            e.get("confidence_after")))
    assert engaged, "the primary concept received no engaged outcome"
    produced = [(strat, cb, ca) for strat, cb, ca in engaged
                if strat in EXECUTABLE_OUTPUT_STRATEGIES]
    assert produced, (
        f"no engaged executable producer outcome for the primary concept: {engaged}")
    # the strategy that really produced the reorder is credited with a real
    # improvement, not a fabricated or flat outcome
    assert any(strat == DOMAIN_COMPOSITION and cb is not None and ca is not None
               and ca > cb for strat, cb, ca in produced), (
        f"the real producer (DOMAIN_COMPOSITION) was not credited with a real "
        f"improvement: {engaged}")


# ── negative control: non-primary matched nodes are NEVER credited ──────────
def test_non_primary_matched_nodes_are_never_credited(waterfall_env):
    """Only the primary matched concept may carry an engaged stage. A
    non-primary matched node (e.g. a deduction premise value) is a pure
    retrieval observation. FAILS if the waterfall is re-introduced."""
    credited = sorted({
        e.get("concept_label")
        for e in _sm.knowledge_reuse.use_events()
        if e.get("stage") in ENGAGED_STAGES
    })
    assert credited == [CONCEPT], (
        f"engaged outcomes were credited to non-primary nodes: {credited}"
    )
    # the premise value pulled into the deduction exists as a real observation
    # but is NOT engaged
    # RC-8 FASE C: the corpus now extracts "based_on Linux", so the value node is
    # Linux, no longer the phrase "basato su Linux".
    premise_events = _sm.knowledge_reuse.use_events("Linux")
    assert premise_events, "premise concept was not recorded at all (observation lost)"
    assert all(e.get("stage") not in ENGAGED_STAGES for e in premise_events), (
        f"premise concept was wrongly credited: {premise_events}"
    )


# ── no double-credit: the 'general' aggregate is not inflated ───────────────
def test_general_aggregate_is_not_double_credited(waterfall_env):
    """Because only the primary concept is credited, the mirrored 'general'
    aggregate must carry exactly the same number of engaged uses, for the
    producing (executable) strategies, as the primary context — never a second,
    phantom use."""
    policy = _sm.reasoning_policy
    primary = policy.context_evidence(CONCEPT)
    producers = [s for s in EXECUTABLE_OUTPUT_STRATEGIES if primary.get(s, {}).get("uses")]
    assert producers, f"no executable producer evidence in the primary context: {primary}"
    for s in producers:
        primary_uses = primary[s].get("uses")
        general_uses = policy.context_evidence("general").get(s, {}).get("uses")
        assert general_uses == primary_uses, (
            f"'{s}' 'general' aggregate inflated by the attribution waterfall: "
            f"primary uses={primary_uses} general uses={general_uses}"
        )


# ── determinism: identical projection across >=2 isolated processes ─────────
_CHILD = r'''
import os, sys, json, hashlib
BACKEND = r"%s"
STATE = os.environ["WF_STATE"]
DATA = os.environ["WF_DATA"]
sys.path.insert(0, BACKEND)
os.environ["AEON_PERSISTENCE_POLICY"] = "read_only"
os.environ["AEON_ALLOW_DEV_BYPASS"] = "1"
os.environ["AEON_DATA_DIR"] = DATA
import core.persistence as persistence
persistence.SAVE_PATH = STATE
persistence._ASSET_DIR = STATE + ".assets"
from fastapi.testclient import TestClient
import main as m
from api.routes._shared import _sm
from core.behavioral_adaptation import _derive_reasoning_strategy
from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS
ent = sys.modules["api.routes.ask"]
with TestClient(m.app) as c:
    reg = c.post("/api/v1/source-continuum/register", json={
        "origin": "Ultimate Computing field manual - 2026.pdf",
        "source_type": "file", "units": list(UR_CORPUS)})
    sid = reg.json()["source_id"]
    c.post(f"/api/v1/source-continuum/sources/{sid}/process",
           json={"max_units": len(UR_CORPUS), "reason": "initial_acquisition"})
    for q in %r:
        ent._response_cache._entries.clear()
        ent._response_cache._access_order.clear()
        c.post("/api/v1/ask", json={"question": q})
    proj = sorted(
        (e.get("concept_label"), e.get("stage"), _derive_reasoning_strategy(e))
        for e in _sm.knowledge_reuse.use_events()
    )
    digest = hashlib.sha256(json.dumps(proj, ensure_ascii=False).encode()).hexdigest()
    print(json.dumps({"digest": digest, "events": len(proj)}))
''' % (BACKEND, QUESTIONS)


def _run_child(seed, state_src, run_dir):
    data_dir = os.path.join(run_dir, f"wf_{seed}")
    os.makedirs(data_dir, exist_ok=True)
    cp = os.path.join(data_dir, "state.json")
    with open(state_src, "rb") as src, open(cp, "wb") as dst:
        dst.write(src.read())
    env = dict(os.environ)
    env["WF_STATE"] = cp
    env["WF_DATA"] = data_dir
    env["PYTHONHASHSEED"] = seed
    proc = subprocess.run([sys.executable, "-c", _CHILD], env=env,
                          capture_output=True, text=True, timeout=900)
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception:
        return {"parse_error": proc.stdout[-300:], "stderr": proc.stderr[-300:]}


def test_attribution_projection_is_deterministic_across_processes():
    """Two isolated fresh processes (distinct PYTHONHASHSEED) run the real ask
    sequence and must produce the SAME attribution projection digest."""
    run_dir = tempfile.mkdtemp(prefix="rc_c_waterfall_det_")
    outs = {seed: _run_child(seed, CANONICAL_LIVE, run_dir) for seed in ("0", "42")}
    digests = {seed: o.get("digest") for seed, o in outs.items()}
    assert all(digests.values()), f"child did not produce a digest: {outs}"
    assert len(set(digests.values())) == 1, f"non-deterministic attribution: {digests}"
    assert all(o.get("events") for o in outs.values()), f"empty projection: {outs}"
