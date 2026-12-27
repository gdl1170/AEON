"""RC-3 / F3-att — materialisation observability for `validate_candidate`.

Contract under test (RC-3 ADR, semantics A):

  * the epistemic verdict and the KG materialisation are SEPARATE steps.
    A candidate the validation pipeline accepts is `VALIDATED` whatever
    happens to the KG write — this is the certified orthogonal-metrics
    contract of FASE 5.3.E (`test_fase53_consolidation_chain.py`).
  * but no datum may CLAIM a consolidation that did not happen:
      - `consolidation_confidence` mirrors the REAL outcome (0.0 on failure);
      - a `log.warning` naming the candidate is emitted on failure;
      - the `consolidate` evolution event is recorded ONLY on a real write.

Everything here is in-memory: no server, no canonical, no sidecar. The KG is
driven through its real write guard (`is_write_authorized`) so the tests also
prove the fix does not open any new write path.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import sys

import numpy as np
import pytest

from core.candidate_knowledge import STATE_VALIDATED
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolution_history import StateTransitionLedger
from core.knowledge_acquisition_engine import (
    VALIDATED_RULE_PREFIX,
    KnowledgeAcquisitionEngine,
    is_write_authorized,
)

_SOURCE = "file:rc3_doc.txt"
_SUBJECT = "Vantora"
_OBJECT = "system"


def _embed(label):  # deterministic + cheap: no model load, no wall-clock
    return np.zeros(384)


def _guarded_kg(dim: int = 384):
    kg = EnhancedKnowledgeGraph()
    kg.set_write_guard(is_write_authorized)
    return kg


def _make(kg, *, with_ledger: bool = True):
    ledger = StateTransitionLedger() if with_ledger else None
    kae = KnowledgeAcquisitionEngine(
        knowledge_graph=kg, embed_fn=_embed, evolution_history=ledger,
    )
    return kae, ledger


def _submit(kae, subject: str = _SUBJECT, obj: str = _OBJECT):
    c = kae.submit_candidate(
        subject=subject, predicate="is_a", object=obj,
        source=_SOURCE, extraction_confidence=0.95,
        evidence=["rc3 evidence"], context="",
    )
    if c is None:
        pytest.skip("relation validator rejected the triple")
    return c


def _consolidated_edges(kg):
    return [
        e for e in kg.edges
        if any(str(r).startswith(VALIDATED_RULE_PREFIX) for r in (e.rules or []))
    ]


# ── ACC-1: KG absent -> validated, but consolidation_confidence == 0.0 ──────

def test_acc_1_kg_absent_yields_zero_consolidation_confidence():
    kae, ledger = _make(None)
    c = _submit(kae)
    assert kae.validate_candidate(c.id) == STATE_VALIDATED

    got = kae.candidates.get(c.id)
    assert got is not None
    assert got.state == STATE_VALIDATED
    assert got.consolidation_confidence == 0.0
    assert got.validation_confidence > 0.0
    assert ledger.count() == 0


# ── ACC-2: KG present, write refused -> same, and NO edge / NO event ────────

def test_acc_2_write_refused_yields_zero_and_no_edge_no_event():
    kg = EnhancedKnowledgeGraph()
    kae, ledger = _make(kg)
    # NOTE: the KAE constructor attaches is_write_authorized as the guard, so
    # the denial must be installed AFTER construction.
    kg.set_write_guard(lambda *a, **k: False)  # deny every KG write
    c = _submit(kae)
    assert kae.validate_candidate(c.id) == STATE_VALIDATED

    got = kae.candidates.get(c.id)
    assert got.state == STATE_VALIDATED
    assert got.consolidation_confidence == 0.0
    assert got.validation_confidence > 0.0
    assert len(kg.edges) == 0
    assert _consolidated_edges(kg) == []
    assert ledger.count() == 0, "a failed materialisation must not be an event"


# ── ACC-3: real consolidation -> confidence == validation, edge + event ─────

def test_acc_3_success_mirrors_validation_and_records_event():
    kg = _guarded_kg()
    kae, ledger = _make(kg)
    c = _submit(kae)
    assert kae.validate_candidate(c.id) == STATE_VALIDATED

    got = kae.candidates.get(c.id)
    assert got.state == STATE_VALIDATED
    assert got.consolidation_confidence == pytest.approx(
        got.validation_confidence, abs=0.01
    )
    edges = _consolidated_edges(kg)
    assert len(edges) == 1
    assert ledger.count() == 1
    assert ledger.history()[-1]["event_type"] == "consolidate"


# ── ACC-4: re-validation is idempotent (no new edge, no new event) ──────────

def test_acc_4_second_validation_is_idempotent():
    kg = _guarded_kg()
    kae, ledger = _make(kg)
    c = _submit(kae)
    assert kae.validate_candidate(c.id) == STATE_VALIDATED
    n_edges_1 = len(_consolidated_edges(kg))
    n_events_1 = ledger.count()

    # second call: candidate already VALIDATED -> early return, no mutation
    assert kae.validate_candidate(c.id) == STATE_VALIDATED
    assert len(_consolidated_edges(kg)) == n_edges_1 == 1
    assert ledger.count() == n_events_1 == 1


# ── ACC-5: failure warns with the candidate_id; success does not ────────────

def test_acc_5_failure_warning_names_candidate(caplog):
    kg = EnhancedKnowledgeGraph()
    kae, _ = _make(kg)
    kg.set_write_guard(lambda *a, **k: False)  # deny AFTER KAE construction
    c = _submit(kae)
    with caplog.at_level(logging.WARNING, logger="aeon"):
        assert kae.validate_candidate(c.id) == STATE_VALIDATED
    warnings = [r.getMessage() for r in caplog.records
                if r.levelno >= logging.WARNING]
    assert any(c.id in m for m in warnings), warnings
    assert any("not consolidated" in m for m in warnings), warnings


def test_acc_5_success_does_not_emit_failure_warning(caplog):
    kg = _guarded_kg()
    kae, _ = _make(kg)
    c = _submit(kae)
    with caplog.at_level(logging.WARNING, logger="aeon"):
        assert kae.validate_candidate(c.id) == STATE_VALIDATED
    warnings = [r.getMessage() for r in caplog.records
                if r.levelno >= logging.WARNING]
    assert not any("not consolidated" in m for m in warnings), warnings


# ── ACC-6: no authorization bypass; rules/provenance follow the contract ────

def test_acc_6_no_authorization_bypass_and_contract_on_edge():
    kg = _guarded_kg()

    # a direct write outside the KAE/authorized_write context is refused
    with pytest.raises(PermissionError):
        kg.add_node(label="Rogue")

    kae, _ = _make(kg)
    c = _submit(kae)
    assert kae.validate_candidate(c.id) == STATE_VALIDATED

    edges = _consolidated_edges(kg)
    assert len(edges) == 1
    edge = edges[0]
    assert any(str(r).startswith(VALIDATED_RULE_PREFIX) for r in edge.rules)
    assert edge.source == _SOURCE
    # node-level provenance is registered on both endpoints (RC1/RC2 block)
    for label in (_SUBJECT, _OBJECT):
        node = kg.find_node(label)
        assert node is not None, label
        assert getattr(node, "sources", None), f"{label} missing provenance"


# ── ACC-7: metric orthogonality preserved (validation > 0, consolidation 0) ─

def test_acc_7_metrics_remain_orthogonal_without_kg():
    from core.knowledge_state import KnowledgeStateBuilder

    kae, _ = _make(None)
    c = _submit(kae)
    assert kae.validate_candidate(c.id) == STATE_VALIDATED
    ks = KnowledgeStateBuilder.build(
        "vantora", candidate_store=kae.candidates, knowledge_graph=None,
    )
    assert ks.validation > 0.0
    assert ks.consolidation == 0.0


# ── ACC-8: determinism across six processes and six PYTHONHASHSEED ─────────

_DET_SCRIPT = r'''
import json
import numpy as np
from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.evolution_history import StateTransitionLedger
from core.knowledge_acquisition_engine import (
    VALIDATED_RULE_PREFIX, KnowledgeAcquisitionEngine, is_write_authorized,
)


def embed(label):
    return np.zeros(384)


def run(kg, ledger=None, deny=False):
    kae = KnowledgeAcquisitionEngine(
        knowledge_graph=kg, embed_fn=embed, evolution_history=ledger)
    if deny:
        # the KAE constructor attaches is_write_authorized; deny AFTER it
        kg.set_write_guard(lambda *a, **k: False)
    c = kae.submit_candidate(
        "Vantora", "is_a", "system", source="file:rc3_doc.txt",
        extraction_confidence=0.95, evidence=["rc3 evidence"], context="")
    if c is None:
        return {"submit": "rejected"}
    state = kae.validate_candidate(c.id)
    cand = kae.candidates.get(c.id)
    if kg is None:
        edges = None
    else:
        edges = len([
            e for e in kg.edges
            if any(str(r).startswith(VALIDATED_RULE_PREFIX) for r in (e.rules or []))
        ])
    return {
        "state": state,
        "consolidation_confidence": round(cand.consolidation_confidence, 6),
        "validation_confidence": round(cand.validation_confidence, 6),
        "edges": edges,
    }


kg_denied = EnhancedKnowledgeGraph()
kg_ok = EnhancedKnowledgeGraph()
ledger_ok = StateTransitionLedger()
ledger_denied = StateTransitionLedger()
allowed = run(kg_ok, ledger_ok)
allowed["ledger_events"] = ledger_ok.count()
denied = run(kg_denied, ledger_denied, deny=True)
denied["ledger_events"] = ledger_denied.count()
print(json.dumps({
    "kg_none": run(None),
    "denied": denied,
    "allowed": allowed,
}, sort_keys=True))
'''


def test_acc_8_determinism_six_processes_six_seeds():
    backend = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    repo_root = os.path.dirname(backend)
    base_env = dict(os.environ)
    base_env["PYTHONPATH"] = os.pathsep.join(
        p for p in (repo_root, backend, base_env.get("PYTHONPATH", "")) if p
    )
    base_env["PYTHONDONTWRITEBYTECODE"] = "1"
    base_env["AEON_PERSISTENCE_POLICY"] = "read_only"

    digests = []
    for seed in (0, 1, 42, 7, 123, 987654):
        env = dict(base_env)
        env["PYTHONHASHSEED"] = str(seed)
        out = subprocess.run(
            [sys.executable, "-c", _DET_SCRIPT],
            capture_output=True, text=True, cwd=backend, env=env, timeout=300,
        )
        assert out.returncode == 0, out.stderr[-2000:]
        line = [ln for ln in out.stdout.splitlines() if ln.startswith("{")][-1]
        payload = json.loads(line)
        assert payload["kg_none"]["consolidation_confidence"] == 0.0
        assert payload["denied"]["consolidation_confidence"] == 0.0
        assert payload["denied"]["edges"] == 0
        assert payload["denied"]["ledger_events"] == 0
        assert payload["allowed"]["edges"] == 1
        assert payload["allowed"]["ledger_events"] == 1
        digests.append(hashlib.sha256(line.encode()).hexdigest())

    assert len(set(digests)) == 1, digests
