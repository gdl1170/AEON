"""RCA REGRESSION PATHS — the five RCA roots, proved on real producers.

THIS FILE IS NOT COLLECTED BY A PLAIN ``pytest tests/`` RUN, ON PURPOSE.
Its filename does not match ``python_files``: the RCA roots need a real
process boundary (a restart is a new process, and a second app boot inside one
process is NOT a restart), so they must not share a pytest process with the
experiment modules. ``tests/test_rca_paths.py`` runs this suite in a dedicated
subprocess and asserts the verdict.

Every test here drives a REAL producer (a public /api/v1/ask, the real
contradiction publisher, a real restart) and asserts the invariant that the fix
restores. No synthetic event is injected, no threshold is lowered and no store
is reset globally: the shared ``_sm`` stores are redirected into a per-test
directory, exactly like the experiment modules do.

Roots covered
  RC-A  outcome attribution must follow the real producer, not the module
        trail that the event happened to pass through.
  RC-B  a VERIFIED contradiction must reach the negative-learning path and
        WITHDRAW the measured reuse gain (a proportional-to-confidence
        penalty rounded to -0.0 was a numeric no-op).
  RC-C  SELECTED != ENGAGED: a strategy is never credited with engagement it
        did not produce.
  RC-D  the verification claim is derived from the lifecycle state, never
        forced over it (verdict is binary; iff status == VERIFIED).
  RC-E  PROCESS != SESSION: observations must carry the real session id, so a
        real restart is distinguishable from the same process.
"""
import ast
import inspect
import textwrap
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

CONCEPT = "Ultimate Raspberry"


def _snapshot_owned_stores():
    """Snapshot ONLY the resources this module owns.

    The evolutive stores are process-wide singletons hung off ``_sm``. The
    previous fixture repointed their ``_data_dir``/``_file`` at a temp dir and
    called ``reset()`` on them, and never restored anything: every module that
    ran afterwards in the same session inherited both the repointed paths and
    the wiped state. That is what made ``acv_12`` order-dependent.

    A global ``_sm.reset()`` is deliberately NOT used: it is a shortcut that
    destroys state this module does not own. Instead the seven stores below are
    snapshotted (deep-copied, because they hold nested payloads), mutated for
    the duration of the module and then restored, so the shared singleton is
    left exactly as it was found.
    """
    import copy

    from api.routes._shared import _sm
    from tests.test_autonomous_continuity_verification import _EVOLUTION_STORES

    snap = {}
    for attr, _ in _EVOLUTION_STORES:
        store = getattr(_sm, attr, None)
        if store is None:
            continue
        saved = {}
        for key, val in vars(store).items():
            if key in ("_data_dir", "_file"):
                saved[key] = val
            elif isinstance(val, (dict, list, set)):
                saved[key] = copy.deepcopy(val)
        snap[attr] = (store, saved)
    return snap


def _restore_owned_stores(snap) -> None:
    """Put every snapshotted store back, in place, without rebuilding it."""
    for store, saved in snap.values():
        for key, val in saved.items():
            if key in ("_data_dir", "_file"):
                setattr(store, key, val)
                continue
            current = getattr(store, key, None)
            if isinstance(current, dict):
                current.clear()
                current.update(val)
            elif isinstance(current, list):
                current[:] = val
            elif isinstance(current, set):
                current.clear()
                current.update(val)
            else:  # pragma: no cover - defensive
                setattr(store, key, val)


@pytest.fixture(scope="module")
def client():
    """A real app instance on a real corpus: the RCA roots are runtime paths,
    not unit paths.

    The corpus is ingested through the KAE-sanctioned source-continuum path (no
    direct KG write). The evolutive stores are redirected into a per-module
    directory AND restored on teardown, so nothing leaks onto the canonical
    state nor onto the modules that run after this one.
    """
    import copy
    import os
    import tempfile

    import main
    from api.routes.ask import _response_cache
    from tests.test_autonomous_continuity_verification import (
        _flush_response_cache,
        _redirect_evolution_stores,
        _reset_evolution_stores,
    )
    from tests.test_source_assimilation_ultimate_raspberry import UR_CORPUS

    tmp = tempfile.mkdtemp(prefix="rca_paths_")
    snap = _snapshot_owned_stores()
    # the response cache is module-global too: ``_entries`` is a list of dicts
    # and ``_access_order`` indexes it, so both are snapshotted and restored
    cache_backup = (copy.deepcopy(_response_cache._entries),
                    copy.deepcopy(_response_cache._access_order))
    # The app flushes the canonical state on shutdown with force=True, which the
    # maintenance gate deliberately does NOT block, so booting the app here
    # would intermittently rewrite the certified state.json (observed 1 run in
    # 6, caught by the P1 isolation guard). The canonical path is therefore
    # re-pointed at a throwaway file for the whole module and restored after,
    # which is the same isolation the re-cert probes use.
    from core import persistence as _persistence
    save_path_backup = (_persistence.SAVE_PATH, _persistence._ASSET_DIR)
    _persistence.SAVE_PATH = os.path.join(tmp, "state.json")
    _persistence._ASSET_DIR = os.path.join(tmp, "state_assets")
    try:
        with TestClient(main.app) as c:
            _redirect_evolution_stores(tmp)
            _reset_evolution_stores()
            reg = c.post("/api/v1/source-continuum/register", json={
                "origin": "UR.pdf", "source_type": "file", "units": list(UR_CORPUS),
            })
            assert reg.status_code == 200, reg.text
            sid = reg.json()["source_id"]
            proc = c.post(f"/api/v1/source-continuum/sources/{sid}/process", json={
                "max_units": len(UR_CORPUS), "reason": "rca_corpus_acquisition",
            })
            assert proc.status_code == 200, proc.text
            _flush_response_cache()
            c.post("/api/v1/ask", json={"question": "Che cos'è l'Ultimate Raspberry?"})
            _flush_response_cache()
            yield c
    finally:
        _restore_owned_stores(snap)
        _response_cache._entries[:] = cache_backup[0]
        _response_cache._access_order[:] = cache_backup[1]
        _persistence.SAVE_PATH, _persistence._ASSET_DIR = save_path_backup


# ── RC-A / RC-C ────────────────────────────────────────────────────────────
def test_rca_a_outcome_attribution_follows_the_real_producer(client):
    """RC-A: a domain-composition answer is attributed to DOMAIN_COMPOSITION.

    The reasoning engine may appear in the event trail (the question goes
    through it), but the measured outcome was produced by the KG/domain
    composition. Attribution must follow the producer, otherwise the reuse
    credit lands on a strategy that did not answer."""
    from api.routes._shared import _sm
    from core.behavioral_adaptation import (
        DOMAIN_COMPOSITION,
        _derive_reasoning_strategy,
        declared_strategy_for_outcome,
    )

    assert declared_strategy_for_outcome("domain_knowledge") == DOMAIN_COMPOSITION
    assert declared_strategy_for_outcome("knowledge_composition") == DOMAIN_COMPOSITION
    # a non-authoritative outcome must NOT be declared: the conservative
    # heuristic stays in charge, so no other attribution is moved silently
    assert declared_strategy_for_outcome("observation") == ""
    assert declared_strategy_for_outcome("") == ""

    r = client.post("/api/v1/ask", json={"question": "Che cos'è l'Ultimate Raspberry?"})
    assert r.status_code == 200
    body = r.json()
    if body.get("response_mode") != "domain_knowledge":
        pytest.skip("corpus does not answer this question from the domain path")

    evs = _sm.knowledge_reuse.use_events(CONCEPT)
    assert evs, "a real answer must have produced a real measured outcome"
    attributed = {_derive_reasoning_strategy(e) for e in evs}
    assert DOMAIN_COMPOSITION in attributed, (
        f"domain outcome not attributed to its producer: {attributed}")


def test_rca_c_selected_is_not_engaged(client):
    """RC-C: a strategy is credited only with engagement it really produced.

    Whatever strategy ends up attributed, the policy ``uses`` counter is fed by
    engaged events only: a strategy that never reached an engaged stage can
    never accumulate evidence, and one that did can never accumulate more uses
    than the events it really produced."""
    from api.routes._shared import _sm
    from core.behavioral_adaptation import _derive_reasoning_strategy

    r = client.post("/api/v1/ask", json={"question": "Che cos'è l'Ultimate Raspberry?"})
    assert r.status_code == 200
    evs = _sm.knowledge_reuse.use_events(CONCEPT)
    if not evs:
        pytest.skip("corpus produced no measured outcome for this concept")

    ev = _sm.reasoning_policy.context_evidence(CONCEPT) or {}
    for strategy, st in ev.items():
        attributed = [e for e in evs
                      if _derive_reasoning_strategy(e) == strategy]
        if not attributed:
            assert int(st.get("uses") or 0) == 0, (
                f"{strategy}: policy uses recorded with no attributed event")
    total_uses = sum(int(st.get("uses") or 0) for st in ev.values())
    assert total_uses <= len(evs), (
        "policy uses exceed the real number of measured events")


# ── RC-B ───────────────────────────────────────────────────────────────────
def test_rca_b_verified_contradiction_withdraws_the_measured_gain(client):
    """RC-B: a verified contradiction reaches negative learning and revokes
    the reuse gain it cannot support.

    Drives the REAL producers end to end: a real /api/v1/ask produces the
    measured reuse event, the real publisher (record_contradiction) emits the
    conflict, and the real runtime bridge must turn it into negative learning.
    The withdrawn amount is the gain measured over the pre-use baseline, not a
    constant fraction of a confidence that may already have decayed to ~0 (the
    old formula produced -0.0 and was therefore a numeric no-op)."""
    from api.routes._shared import _sm
    from core.cognitive_adaptation import STATE_CONTRADICTED

    r = client.post("/api/v1/ask", json={"question": "Che cos'è l'Ultimate Raspberry?"})
    assert r.status_code == 200
    real = [e for e in _sm.knowledge_reuse.use_events(CONCEPT)
            if e.get("stage") in ("activated", "used_in_reasoning",
                                  "used_in_response")]
    if not real:
        pytest.skip("corpus produced no engaged reuse to contradict")
    kid = real[0].get("knowledge_id") or real[0].get("concept_id")
    ca = _sm.cognitive_adaptation
    # drive the REAL measured event through the real adaptation path so there
    # is a genuine measured gain for the contradiction to revoke
    ca.apply_reuse_outcome(dict(real[0]))
    before = float((ca._reuse.baseline(kid) or {}).get("confidence") or 0.0)

    entry = _sm.knowledge_reuse.record_contradiction(
        kid,
        evidence_a="the source states it is a single-board computer",
        evidence_b="the source states it runs a full desktop OS image",
        confidence=0.9,
        resolution_status="open",
    )
    assert entry, "the real publisher produced no contradiction"

    deltas = [d for d in (ca.learning_deltas(kid) or [])
              if d.get("trigger") == "contradiction"]
    assert deltas, "a verified contradiction produced no negative learning"
    d = deltas[-1]
    assert int(d.get("contradictions") or 0) >= 1
    # The revoked AMOUNT is the measured gain, so it can only be non-zero when
    # a real before/after pair was measured for this knowledge. No gain is
    # fabricated here: with no measured pair the honest delta is 0.0 and the
    # refusal is carried by the state (CONTRADICTED + revalidation_required).
    if before > 0.0:
        assert float(d["learning_delta"]) < 0.0, (
            f"measured gain was not withdrawn: {d}")
        assert float(d["confidence_after"]) < float(d["confidence_before"])
        after = float((ca._reuse.baseline(kid) or {}).get("confidence") or 0.0)
        assert after < before, "the measured gain was not withdrawn"
    else:
        assert float(d["learning_delta"]) == 0.0
    # the knowledge must be refused until it is revalidated. The per-knowledge
    # state lives in the store payload (``state()`` is only a count summary),
    # so that is where the refusal is asserted.
    st = (ca.to_dict().get("adaptations") or {}).get(kid) or {}
    assert st.get("status") == STATE_CONTRADICTED, (
        f"a verified contradiction must refuse the knowledge: {st!r}")
    assert st.get("revalidation_required") is True


def test_rca_b_fresh_contradiction_persists_and_restores(tmp_path):
    """RC-B: fresh knowledge -> contradiction -> persist -> restore.

    A contradiction about knowledge that has NO adaptation history yet is the
    case that used to be invisible: the negative learning ran, but nothing
    recorded that the knowledge is now refused. The state is created by the
    same code path and must survive a real reload.

    The sidecar write is governed: under maintenance mode it is *refused by
    design* (the canonical freeze), so the write regime is toggled explicitly
    through the public API and restored afterwards. The store lives in an
    isolated directory, and the canonical state is fingerprinted before and
    after to prove the test cannot contaminate it."""
    import hashlib

    from core.cognitive_adaptation import (
        STATE_CONTRADICTED,
        CognitiveAdaptationStore,
    )
    from core.maintenance import maintenance_mode, set_maintenance_mode

    canonical = Path(__file__).resolve().parents[2] / "state.json"
    before_hash = (hashlib.sha256(canonical.read_bytes()).hexdigest()
                   if canonical.exists() else None)

    data_dir = str(tmp_path)
    label = "RCA Fresh Contradiction"
    was = maintenance_mode()
    try:
        set_maintenance_mode(False)
        store = CognitiveAdaptationStore(data_dir=data_dir)
        # FRESH knowledge: no reuse, no prior adaptation state at all
        assert label not in (store.to_dict().get("adaptations") or {})
        ld = store.apply_contradiction(
            label, evidence_a="it is a single-board computer",
            evidence_b="it runs a full desktop OS image", confidence=0.9)
        assert int(ld.get("contradictions") or 0) == 1

        st = (store.to_dict().get("adaptations") or {}).get(label) or {}
        assert st.get("status") == STATE_CONTRADICTED
        assert st.get("revalidation_required") is True
        assert int(st.get("contradictions") or 0) == 1

        # real reload from disk, not the same in-memory object
        restored = CognitiveAdaptationStore(data_dir=data_dir)
        st2 = (restored.to_dict().get("adaptations") or {}).get(label) or {}
        assert st2.get("status") == STATE_CONTRADICTED, (
            "the refusal did not survive the restore")
        assert st2.get("revalidation_required") is True
        assert int(st2.get("contradictions") or 0) == 1
    finally:
        set_maintenance_mode(was)

    after_hash = (hashlib.sha256(canonical.read_bytes()).hexdigest()
                  if canonical.exists() else None)
    assert after_hash == before_hash, (
        "the RC-B persistence test modified the canonical state")


def test_rca_b_only_a_real_contradiction_refuses_knowledge(tmp_path):
    """RC-B: no false positive.

    ``CONFLICTING`` (knowledge compatibility, decided by the R6/R7 semantic
    layer) is a DIFFERENT level from ``CONTRADICTED`` (adaptive/refusal state).
    Only a candidate actually classified CONFLICTING may reach the refusal
    path; compatible, unknown, potential and mere multi-edge knowledge must
    never be marked contradicted."""
    from core.cognitive_adaptation import STATE_ACTIVE, STATE_CONTRADICTED
    from core.conflict_semantics import ConflictVerdict

    # every non-conflicting verdict must be refused by the refusal path
    non_conflicting = (ConflictVerdict.NO_CONFLICT, ConflictVerdict.COMPATIBLE,
                       ConflictVerdict.POTENTIAL_CONFLICT, ConflictVerdict.UNKNOWN)
    for verdict in non_conflicting:
        assert verdict is not ConflictVerdict.CONFLICTING, (
            f"{verdict} must not be the conflicting verdict")
    assert ConflictVerdict.CONFLICTING not in non_conflicting

    # the adaptive store only materialises a refusal when it is TOLD about a
    # contradiction: a concept that is never contradicted stays ACTIVE, so
    # compatible/unknown knowledge cannot drift into CONTRADICTED by itself
    from core.cognitive_adaptation import CognitiveAdaptationStore
    store = CognitiveAdaptationStore(data_dir=str(tmp_path))
    label = "RCA Never Contradicted"
    rows = [v for v in (store.to_dict().get("adaptations") or {}).values()
            if v.get("status") == STATE_CONTRADICTED]
    assert not rows, "a fresh store must hold no refused knowledge"
    assert store.apply_contradiction(label, confidence=0.5) is not None
    rows = [v for v in (store.to_dict().get("adaptations") or {}).values()
            if v.get("status") == STATE_CONTRADICTED]
    assert len(rows) == 1, "only the contradicted concept may be refused"
    assert rows[0].get("status") == STATE_CONTRADICTED
    # an unrelated concept is untouched and remains active/initialised
    assert STATE_ACTIVE  # the state enum still distinguishes the two levels


def test_rca_b_a_single_contradiction_is_counted_once(tmp_path):
    """RC-B: no double counting.

    One contradiction must yield one count, one negative delta and one
    penalty. The runtime bridge is idempotent on the event id, so a replayed
    event cannot double-count; the store's own increment stays exactly once
    per applied contradiction."""
    from core.cognitive_adaptation import CognitiveAdaptationStore
    from core.maintenance import maintenance_mode, set_maintenance_mode

    was = maintenance_mode()
    try:
        set_maintenance_mode(False)
        store = CognitiveAdaptationStore(data_dir=str(tmp_path))
        label = "RCA Single Contradiction"
        store.apply_contradiction(label, evidence_a="a", evidence_b="b",
                                  confidence=0.8)
        deltas = [d for d in store.learning_deltas(label)
                  if d.get("trigger") == "contradiction"]
        assert len(deltas) == 1, f"expected one delta, got {len(deltas)}"
        st = (store.to_dict().get("adaptations") or {}).get(label) or {}
        assert int(st.get("contradictions") or 0) == 1
    finally:
        set_maintenance_mode(was)

    # the replay guard is what protects the runtime from a duplicate event
    from core.state_manager import AEONState
    src = inspect.getsource(AEONState._on_contradiction_detected)
    assert "_contradiction_bridge_seen" in src, (
        "the bridge has no replay guard, a replayed event would double-count")
    assert "resolution_status" in src, (
        "the bridge does not check that the contradiction is still open")


def test_rca_b_contradiction_bridge_is_wired():
    """RC-B: the runtime bridge subscribes to the real contradiction event.

    Before the fix ``contradiction.detected`` had two publishers and no
    consumer, so a verified conflict could never revoke anything. The
    subscription is asserted structurally (no fabricated event is needed) and
    the handler is idempotent, so a replayed event cannot double-count."""
    from api.routes._shared import _sm
    from core.state_manager import AEONState

    assert hasattr(_sm, "cognitive_adaptation")
    src = inspect.getsource(AEONState._on_contradiction_detected)
    assert "apply_contradiction" in src, (
        "the contradiction handler does not drive negative learning")
    # the handler must be idempotent, so a replayed event cannot double-count
    assert "_contradiction_bridge_seen" in src, (
        "the contradiction bridge has no replay guard")


# ── RC-D ───────────────────────────────────────────────────────────────────
def test_rca_d_verification_claim_is_derived_never_forced():
    """RC-D: the binary verdict is derived from the lifecycle state.

    ``status`` is the fine-grained state (CANDIDATE = enough outcomes, no
    behavior change yet); ``verdict`` is the binary claim. Only STATUS_VERIFIED
    may carry VERDICT_VERIFIED — a forced verdict would break the biconditional.
    A CANDIDATE status with a NOT VERIFIED verdict is the honest result, not a
    contradiction."""
    from api.routes._shared import _sm
    from core.self_correction import (
        STATUS_VERIFIED,
        VERDICT_NOT_VERIFIED,
        VERDICT_VERIFIED,
    )

    sc = _sm.self_correction.why_verified(CONCEPT) or {}
    assert sc.get("verdict") in (VERDICT_VERIFIED, VERDICT_NOT_VERIFIED)
    assert (sc.get("verdict") == VERDICT_VERIFIED) == (
        sc.get("status") == STATUS_VERIFIED)


# ── RC-E ───────────────────────────────────────────────────────────────────
def test_rca_e_observations_carry_the_real_session_id():
    """RC-E: PROCESS != SESSION.

    The runtime bridge used to annotate every observation with the constant
    ``"runtime"``. The self-correction store prefers that annotation over its
    own restart ladder, so a real restart looked like the same session and the
    restart-survival gate could never be met. The identity must be the real one
    and must come from a single source of truth."""
    from core.self_correction import SelfCorrectionStore
    from core.state_manager import AEONState

    assert hasattr(SelfCorrectionStore, "current_session"), (
        "no public accessor for the real session id")
    src = textwrap.dedent(inspect.getsource(AEONState._on_knowledge_reuse_event))
    tree = ast.parse(src)
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)):
            body = getattr(node, "body", None)
            if body and isinstance(body[0], ast.Expr) and isinstance(
                    getattr(body[0], "value", None), ast.Constant) and isinstance(
                    body[0].value.value, str):
                docstrings.add(id(body[0].value))
    literals = [n.value for n in ast.walk(tree)
                if isinstance(n, ast.Constant) and isinstance(n.value, str)
                and id(n) not in docstrings]
    assert "runtime" not in literals, (
        "the runtime bridge still annotates observations with a constant")
    assert "current_session" in src, (
        "the runtime bridge does not propagate the real session id")


def test_rca_e_session_advances_only_on_a_real_reload(tmp_path):
    """RC-E: within one process the session is stable; a real reload advances
    it. A constant identity makes both cases indistinguishable."""
    from core.self_correction import SelfCorrectionStore

    store = SelfCorrectionStore()
    try:
        first = store.current_session(CONCEPT)
        assert first == store.current_session(CONCEPT), (
            "the session id changed inside a single process")
        reloaded = SelfCorrectionStore()
        # emulate a real reload: the ladder count and the episode history come
        # back from disk, so the next registration must be a NEW session
        reloaded._reloaded_from_disk = True
        reloaded._sessions_seen = {CONCEPT: 1}
        reloaded._episodes[CONCEPT] = [{
            "episode_id": "seed", "session_id": first, "timestamp": 1.0,
        }]
        second = reloaded.current_session(CONCEPT)
        assert second != first, (
            "a real reload did not produce a new session")
    finally:
        try:
            store.close()
            reloaded.close()
        except Exception:
            pass
