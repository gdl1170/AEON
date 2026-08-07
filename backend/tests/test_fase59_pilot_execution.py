"""FASE 5.9.G — First controlled pilot execution tests.

Covers the activation guard, single-domain router, the real pilot execution
chain, production metrics, automatic safety stop, and the append-only audit.
"""
from unittest import mock

from core import fase59 as fase5


# ── fixtures / helpers ──────────────────────────────────────────────────────
_REAL_DOC = (
    "Python is a high-level programming language. "
    "Python supports object-oriented programming. Python is used for data science. "
    "The framework Django is a web framework. Django is written in Python. "
    "Pandas is a library for data analysis in Python."
)


def real_kae():
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
    from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine
    return KnowledgeAcquisitionEngine(knowledge_graph=EnhancedKnowledgeGraph())


def fake_validation_kae(validated=True):
    kae = real_kae()
    state = "validated" if validated else "rejected"
    kae.validate_candidate = lambda _cid: state
    return kae


def run_pilot(document, domain, acquisition, *, metrics=None, audit=None):
    return fase5.execute_pilot_document(
        document, domain, acquisition, metrics=metrics, audit=audit)


def state_counts(store):
    counts = {}
    for c in store.all():
        counts[c.state] = counts.get(c.state, 0) + 1
    return counts


# ── 5.9.A Activation guard ──────────────────────────────────────────────────
def test_pilot_requires_safe_flag():
    g = fase5.PilotActivationGuard(safe_pilot=False, pilot_domains=["biz"],
                                   rollout_percent=5)
    assert not g.is_activated()
    assert g.pilot_domain() == ""
    # default from env → OFF
    assert not fase5.PilotActivationGuard.from_env().is_activated()


def test_pilot_requires_safe_flag_and_single_domain():
    ok = fase5.PilotActivationGuard(safe_pilot=True, pilot_domains=["biz"],
                                    rollout_percent=5)
    assert ok.is_activated()
    assert ok.pilot_domain() == "biz"
    # >1 domain → config error
    g = fase5.PilotActivationGuard(safe_pilot=True,
                                   pilot_domains=["biz", "tech"],
                                   rollout_percent=5)
    assert not g.is_activated()
    # rollout beyond 5% cap → OFF
    g2 = fase5.PilotActivationGuard(safe_pilot=True, pilot_domains=["biz"],
                                    rollout_percent=50)
    assert not g2.is_activated()


# ── 5.9.B Single-domain router ──────────────────────────────────────────────
def test_single_domain_only():
    router = fase5.SingleDomainPilotRouter(safe_pilot=True,
                                           pilot_domains=["biz"],
                                           rollout_percent=5)
    d = router.route("biz")
    assert d.mode == fase5.MODE_PILOT
    assert d.reason == "single_pilot_domain"
    assert d.to_dict()["pipeline_version"] == fase5.PIPELINE_VERSION


def test_second_domain_blocked():
    router = fase5.SingleDomainPilotRouter(safe_pilot=True,
                                           pilot_domains=["biz", "tech"],
                                           rollout_percent=5)
    assert router.route("tech").mode == fase5.MODE_BLOCK
    assert router.route("biz").mode == fase5.MODE_BLOCK
    assert router.route("tech").reason == "more_than_one_pilot_domain"


def test_legacy_other_domains_unchanged():
    router = fase5.SingleDomainPilotRouter(safe_pilot=True,
                                           pilot_domains=["biz"],
                                           rollout_percent=5)
    assert router.route("tech").mode == fase5.MODE_LEGACY
    assert router.route("tech").reason == "domain_not_pilot"
    off = fase5.SingleDomainPilotRouter(safe_pilot=False, rollout_percent=0)
    assert off.route("biz").mode == fase5.MODE_LEGACY


# ── 5.9.C Real pilot execution contract ─────────────────────────────────────
def test_pilot_real_document_validation_chain():
    kae = real_kae()
    m = fase5.KnowledgePilotProductionMetrics()
    result = run_pilot(_REAL_DOC, "biz", kae, metrics=m)

    assert result["success"] is True
    assert result["consolidation_allowed"] is True
    assert result["block_reason"] == ""
    assert result["audit_id"]

    from core.candidate_knowledge import STATE_VALIDATED
    assert state_counts(kae.candidates)[STATE_VALIDATED] > 0

    from core.knowledge_state import KnowledgeStateBuilder
    ks = KnowledgeStateBuilder.build("d", candidate_store=kae.candidates,
                                     knowledge_graph=kae._kg)
    assert ks.consolidation > 0.0  # ONLY via the verified chain


def test_pilot_blocks_missing_candidate():
    m = fase5.KnowledgePilotProductionMetrics()
    result = run_pilot(_REAL_DOC, "biz", None, metrics=m)
    assert result["success"] is False
    assert result["consolidation_allowed"] is False
    assert result["block_reason"] == "missing_candidate"


def test_pilot_blocks_missing_validation():
    kae = fake_validation_kae(validated=False)
    m = fase5.KnowledgePilotProductionMetrics()
    result = run_pilot(_REAL_DOC, "biz", kae, metrics=m)
    assert result["consolidation_allowed"] is False
    assert result["block_reason"] == "missing_validation"


def test_pilot_blocks_missing_provenance():
    kae = fake_validation_kae(validated=True)
    with mock.patch.object(fase5, "_extract",
                           return_value={"candidate_ids": ["x"],
                                         "provenance_count": 0}):
        result = run_pilot(_REAL_DOC, "biz", kae)
    assert result["block_reason"] == "missing_provenance"


def test_pilot_blocks_missing_kg_verification():
    kae = fake_validation_kae(validated=True)
    with mock.patch.object(fase5, "_kg_verified", return_value=False):
        result = run_pilot(_REAL_DOC, "biz", kae)
    assert result["block_reason"] == "missing_KG_verification"


def test_pilot_blocks_missing_knowledge_state_update():
    kae = fake_validation_kae(validated=True)
    with mock.patch.object(fase5, "_kg_verified", return_value=True), \
            mock.patch.object(fase5, "_knowledge_state_reflects",
                              return_value=False):
        result = run_pilot(_REAL_DOC, "biz", kae)
    assert result["block_reason"] == "missing_KnowledgeState_update"


# ── 5.9.D Production metrics ────────────────────────────────────────────────
def test_pilot_metrics_accuracy():
    kae = real_kae()
    m = fase5.KnowledgePilotProductionMetrics()
    result = run_pilot(_REAL_DOC, "biz", kae, metrics=m)
    assert result["success"] is True
    d = m.to_dict()
    assert d["documents_processed"] == 1
    assert d["pilot_documents"] == 1
    assert d["candidates_created"] > 0
    assert d["validated_candidates"] == d["candidates_created"]
    assert d["rejected_candidates"] == 0
    assert d["validation_rate"] == 1.0
    assert d["provenance_rate"] > 0.0
    assert d["KG_verified_writes"] >= 1
    assert d["knowledge_state_updates"] == 1
    assert d["blocked_operations"] == 0
    assert d["rollback_count"] == 0


# ── 5.9.E Automatic safety stop ─────────────────────────────────────────────
def test_safety_stop_on_low_validation_rate():
    m = fase5.KnowledgePilotProductionMetrics()
    m.candidates_created = 10
    m.validated_candidates = 2
    assert fase5.safety_stop_status(m) == fase5.PILOT_BLOCKED
    assert fase5.safety_stop_status(m, unsafe_write=0,
                                   knowledge_state_mismatch=False) == fase5.PILOT_BLOCKED


def test_safety_stop_on_unsafe_or_mismatch():
    m = fase5.KnowledgePilotProductionMetrics()
    assert fase5.safety_stop_status(m, unsafe_write=1) == fase5.PILOT_BLOCKED
    assert fase5.safety_stop_status(m, knowledge_state_mismatch=True) == fase5.PILOT_BLOCKED
    assert fase5.safety_stop_status(m) == fase5.PILOT_ACTIVE
    m2 = fase5.KnowledgePilotProductionMetrics()
    m2.candidates_created = 5
    m2.validated_candidates = 5
    assert fase5.safety_stop_status(m2) == fase5.PILOT_ACTIVE


# ── 5.9.F Pilot audit ───────────────────────────────────────────────────────
def test_pilot_audit_no_content():
    kae = real_kae()
    audit = fase5.PilotAuditLog()
    m = fase5.KnowledgePilotProductionMetrics()
    result = run_pilot(_REAL_DOC, "biz", kae, metrics=m, audit=audit)
    assert result["success"] is True
    assert audit.count() > 0
    ev = audit.events()[0]
    ser = str(ev.to_dict())
    assert "high-level programming language" not in ser
    assert ev.consolidation_result == "consolidated"
    assert ev.domain == "biz"
    assert ev.mode == fase5.MODE_PILOT
    assert ev.pipeline_version == fase5.PIPELINE_VERSION
    assert ev.document_id_hash


# ── rollback flag ───────────────────────────────────────────────────────────
def test_pilot_rollback_flag_off():
    router = fase5.SingleDomainPilotRouter(safe_pilot=False, rollout_percent=0)
    d = router.route("biz")
    assert d.mode == fase5.MODE_LEGACY
    assert fase5.PilotActivationGuard.from_env().is_activated() is False


# ── zero-unsafe consolidation ───────────────────────────────────────────────
def test_pilot_zero_unsafe_consolidation():
    kae = fake_validation_kae(validated=False)
    m = fase5.KnowledgePilotProductionMetrics()
    result = run_pilot(_REAL_DOC, "biz", kae, metrics=m)
    assert result["consolidation_allowed"] is False
    assert result["block_reason"] == "missing_validation"
    d = m.to_dict()
    assert d["knowledge_state_updates"] == 0
    assert d["validated_candidates"] == 0
    assert d["candidates_created"] > 0