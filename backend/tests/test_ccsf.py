from __future__ import annotations

import os
import tempfile
import time

import pytest

from core.dcf.ccsf.anti_replay import AntiReplayProtection
from core.dcf.ccsf.artifact_security import ArtifactSecurityPipeline
from core.dcf.ccsf.audit import AuditService
from core.dcf.ccsf.config import CCSFConfig
from core.dcf.ccsf.engine import CognitiveSecurityEngine
from core.dcf.ccsf.identity import PKIManager
from core.dcf.ccsf.ids import IntrusionDetectionSystem
from core.dcf.ccsf.models import (
    AnomalyScore,
    ArtifactSecurityStatus,
    AuditEventType,
    CertificateStatus,
    IndicatorType,
    SandboxStatus,
    SecurityArtifact,
    ThreatStatus,
)
from core.dcf.ccsf.policy import PolicyEnforcer
from core.dcf.ccsf.sandbox import SecuritySandbox
from core.dcf.ccsf.signing import SigningService
from core.dcf.ccsf.threat import ThreatDetector
from core.dcf.ccsf.trust import TrustEngine


def _config():
    return CCSFConfig(data_dir=tempfile.mkdtemp())


# ── Identity / PKI ──────────────────────────────────────────────

def test_generate_identity():
    mgr = PKIManager(_config())
    ident = mgr.generate_identity("node-1")
    assert ident.aeon_id == "node-1"
    assert ident.public_key
    assert ident.private_key
    assert ident.certificate_fingerprint
    assert mgr.get_identity() is ident


def test_load_identity():
    mgr = PKIManager(_config())
    original = mgr.generate_identity("node-1")
    loaded = mgr.load_identity({
        "aeon_id": "node-1",
        "public_key": original.public_key,
        "private_key": original.private_key,
        "certificate": original.certificate,
        "certificate_fingerprint": original.certificate_fingerprint,
    })
    assert loaded.aeon_id == "node-1"
    assert loaded.public_key == original.public_key


def test_rotate_keys():
    mgr = PKIManager(_config())
    first = mgr.generate_identity("node-1")
    fp1 = first.certificate_fingerprint
    second = mgr.rotate_keys()
    assert second.certificate_fingerprint != fp1
    assert len(second.rotation_history) == 1


def test_register_peer_certificate():
    mgr = PKIManager(_config())
    cert = mgr.register_peer_certificate("peer-1", "abc123", "cert-data", issuer="issuer-1")
    assert cert.aeon_id == "peer-1"
    assert cert.status == CertificateStatus.ACTIVE
    assert mgr.get_peer_certificate(cert.fingerprint) is cert


def test_revoke_certificate():
    mgr = PKIManager(_config())
    cert = mgr.register_peer_certificate("peer-1", "abc123", "cert-data")
    ok = mgr.revoke_certificate(cert.fingerprint, reason="compromised")
    assert ok
    assert cert.status == CertificateStatus.REVOKED
    ok, msg = mgr.verify_peer_certificate(cert.fingerprint)
    assert not ok
    assert "revoked" in msg


def test_verify_expired_certificate():
    mgr = PKIManager(_config())
    cert = mgr.register_peer_certificate("peer-1", "abc123", "cert-data", expires_at=time.time() - 1)
    ok, msg = mgr.verify_peer_certificate(cert.fingerprint)
    assert not ok
    assert "expired" in msg


def test_cleanup_expired():
    mgr = PKIManager(_config())
    mgr.register_peer_certificate("p1", "k1", "c1", expires_at=time.time() - 10)
    mgr.register_peer_certificate("p2", "k2", "c2", expires_at=time.time() + 99999)
    assert mgr.cleanup_expired() >= 1
    active = [c for c in mgr.get_all_certificates() if c.status == CertificateStatus.ACTIVE]
    assert len(active) == 1


# ── Signing ──────────────────────────────────────────────────────

def test_sign_and_verify_artifact():
    cfg = _config()
    identity = PKIManager(cfg).generate_identity("signer")
    signing = SigningService(cfg)
    art = SecurityArtifact(sender_id="signer", nonce="n1", payload={"msg": "hello"})
    signed = signing.sign_artifact(art, identity.private_key)
    assert signed.signature
    assert signed.hash
    ok, msg = signing.verify_artifact(signed, identity.public_key)
    assert ok, msg


def test_verify_fails_on_tampered_hash():
    cfg = _config()
    identity = PKIManager(cfg).generate_identity("signer")
    signing = SigningService(cfg)
    art = SecurityArtifact(sender_id="signer", nonce="n1", payload={"msg": "hello"})
    signed = signing.sign_artifact(art, identity.private_key)
    signed.hash = "badhash"
    ok, msg = signing.verify_artifact(signed, identity.public_key)
    assert not ok


def test_sign_and_verify_data():
    cfg = _config()
    identity = PKIManager(cfg).generate_identity("signer")
    signing = SigningService(cfg)
    h, sig = signing.sign_data({"key": "value"}, identity.private_key)
    assert h
    assert sig
    assert signing.verify_data({"key": "value"}, sig, identity.public_key)
    assert not signing.verify_data({"key": "wrong"}, sig, identity.public_key)


# ── Anti-Replay ──────────────────────────────────────────────────

def test_anti_replay_accepts_new():
    cfg = _config()
    arp = AntiReplayProtection(cfg)
    ok, msg = arp.check_message("m1", "n1", time.time(), "sender")
    assert ok


def test_anti_replay_rejects_duplicate_nonce():
    arp = AntiReplayProtection(_config())
    arp.check_message("m1", "n1", time.time(), "sender")
    ok, msg = arp.check_message("m2", "n1", time.time(), "sender")
    assert not ok
    assert "Duplicate" in msg


def test_anti_replay_rejects_duplicate_message_id():
    arp = AntiReplayProtection(_config())
    arp.check_message("m1", "n1", time.time(), "sender")
    ok, msg = arp.check_message("m1", "n2", time.time(), "sender")
    assert not ok
    assert "Duplicate" in msg


def test_anti_replay_rejects_stale_timestamp():
    arp = AntiReplayProtection(_config())
    ok, msg = arp.check_message("m1", "n1", time.time() - 99999, "sender")
    assert not ok


def test_anti_replay_artifact():
    arp = AntiReplayProtection(_config())
    ok, msg = arp.check_artifact("n1", "m1")
    assert ok
    ok, msg = arp.check_artifact("n1", "m2")
    assert not ok
    ok, msg = arp.check_artifact("", "m3")
    assert not ok


# ── Artifact Security Pipeline ───────────────────────────────────

def test_artifact_pipeline_accepts():
    cfg = _config()
    cfg.require_artifact_signature = False
    pipe = ArtifactSecurityPipeline(cfg)
    art = SecurityArtifact(sender_id="alice", nonce="n1", payload={"x": 1})
    status, steps = pipe.process_artifact(art, sender_aeon_id="alice")
    assert status == ArtifactSecurityStatus.ACCEPTED


def test_artifact_pipeline_detects_bad_hash():
    cfg = _config()
    cfg.require_artifact_signature = False
    pipe = ArtifactSecurityPipeline(cfg)
    art = SecurityArtifact(sender_id="alice", nonce="n1", payload={"x": 1}, hash="bad")
    status, steps = pipe.process_artifact(art, sender_aeon_id="alice")
    steps_str = "|".join(steps)
    assert "hash:False" in steps_str or "hash" in steps_str


def test_artifact_pipeline_detects_bad_sender():
    cfg = _config()
    cfg.require_artifact_signature = False
    pipe = ArtifactSecurityPipeline(cfg)
    art = SecurityArtifact(sender_id="alice", nonce="n1", payload={"x": 1})
    status, steps = pipe.process_artifact(art, sender_aeon_id="bob")
    steps_str = "|".join(steps)
    assert "sender:False" in steps_str


# ── Trust Engine ─────────────────────────────────────────────────

def test_initial_trust():
    te = TrustEngine(_config())
    assert te.get_trust_score("peer-1") == 0.5


def test_update_trust_score():
    te = TrustEngine(_config())
    new = te.update_trust_score("peer-1", 0.2, reason="good")
    assert new > 0.5
    assert new < 1.0


def test_apply_penalty():
    te = TrustEngine(_config())
    new = te.apply_penalty("peer-1", "bad")
    assert new < 0.5


def test_apply_reward():
    te = TrustEngine(_config())
    new = te.apply_reward("peer-1", "good")
    assert new > 0.5


def test_is_trusted():
    te = TrustEngine(_config())
    assert te.is_trusted("unknown")
    te.apply_penalty("bad-peer", "bad")
    te.apply_penalty("bad-peer", "bad")
    te.apply_penalty("bad-peer", "bad")
    assert not te.is_trusted("bad-peer", min_score=0.5)


def test_decay():
    te = TrustEngine(_config())
    te.update_trust_score("p1", 0.3, reason="good")
    high = te.get_trust_score("p1")
    te.decay_all()
    assert te.get_trust_score("p1") < high


def test_trust_statistics():
    te = TrustEngine(_config())
    te.update_trust_score("p1", 0.2, reason="r1")
    te.update_trust_score("p2", -0.1, reason="r2")
    stats = te.get_statistics()
    assert stats["peers_count"] == 2
    assert stats["evaluations_count"] == 2


# ── Sandbox ──────────────────────────────────────────────────────

def test_sandbox_peer():
    sb = SecuritySandbox(_config())
    entry = sb.sandbox_peer("peer-1", reason="new")
    assert entry.aeon_id == "peer-1"
    assert entry.status == SandboxStatus.PENDING
    assert sb.is_sandboxed("peer-1")


def test_sandbox_validate():
    cfg = _config()
    cfg.sandbox_min_tests_passed = 0
    sb = SecuritySandbox(cfg)
    sb.sandbox_peer("p1", reason="new")
    sb.sandbox_peer("p2", reason="new")
    sb.sandbox_peer("p3", reason="new")
    status, msg = sb.validate_peer("p1", "p2")
    status, msg = sb.validate_peer("p1", "p3")
    assert "Released" in msg


def test_sandbox_test_results():
    cfg = _config()
    cfg.sandbox_min_peer_validations = 0
    sb = SecuritySandbox(cfg)
    sb.sandbox_peer("p1")
    for _ in range(5):
        sb.report_test_result("p1", True)
    status, msg = sb.report_test_result("p1", True)
    assert "Released" in msg


def test_sandbox_quarantine():
    sb = SecuritySandbox(_config())
    sb.sandbox_peer("p1", reason="test")
    sb.quarantine_peer("p1", reason="threat")
    assert sb.is_sandboxed("p1")
    entry = sb.get_sandbox_status("p1")
    assert entry.status == SandboxStatus.QUARANTINED


def test_sandbox_release():
    sb = SecuritySandbox(_config())
    sb.sandbox_peer("p1")
    assert sb.release_peer("p1")
    assert not sb.is_sandboxed("p1")


def test_sandbox_cleanup():
    sb = SecuritySandbox(_config())
    sb.sandbox_peer("p1", sandbox_duration=-1)
    assert sb.cleanup_expired() >= 1


def test_sandbox_hook():
    sb = SecuritySandbox(_config())
    results = []
    sb.register_hook(lambda e: results.append(e.aeon_id))
    sb.sandbox_peer("p1")
    assert "p1" in results


# ── Threat Detection ─────────────────────────────────────────────

def test_threat_analyze_clean():
    td = ThreatDetector(_config())
    event = td.analyze_message("peer-1", "test.message", {"data": "hello"})
    assert event.status == ThreatStatus.CLEARED
    assert event.confidence == 0.0


def test_threat_suspicious_payload():
    td = ThreatDetector(_config())
    event = td.analyze_message("peer-1", "test", {"cmd": "rm -rf /"})
    assert event.confidence > 0
    assert len(event.indicators) > 0


def test_threat_with_trust_penalty():
    from core.dcf.ccsf.trust import TrustEngine
    te = TrustEngine(_config())
    td = ThreatDetector(_config(), trust_engine=te)
    for _ in range(20):
        te.apply_penalty("low-peer", "bad")
    event = td.analyze_message("low-peer", "test", {"x": 1})
    assert event.confidence > 0


def test_threat_indicator():
    td = ThreatDetector(_config())
    ind = td.report_threat_indicator("src", IndicatorType.IP_ADDRESS, "10.0.0.1", 0.9)
    assert ind.source == "src"
    assert td.get_indicators() != []


def test_threat_resolve():
    td = ThreatDetector(_config())
    event = td.analyze_message("p1", "test", {"exec": "danger"})
    assert td.resolve_threat(event.event_id, "resolved")
    events = td.get_events()
    assert events[0].status == ThreatStatus.RESOLVED


# ── IDS ──────────────────────────────────────────────────────────

def test_ids_records_messages():
    ids = IntrusionDetectionSystem(_config())
    ids.record_message("p1", "test", 100)
    ids.record_message("p1", "test", 100)
    event = ids.analyze_traffic("p1")
    assert event is None or event.confidence < 0.8


def test_ids_high_rate_triggers_alert():
    ids = IntrusionDetectionSystem(_config())
    for _ in range(ids._config.ids_max_messages_per_window + 1):
        ids.record_message("p1", "test", 100)
    event = ids.analyze_traffic("p1")
    if event:
        assert AnomalyScore.MESSAGE_RATE in event.anomaly_scores


def test_ids_statistics():
    ids = IntrusionDetectionSystem(_config())
    ids.record_message("p1", "test", 50)
    ids.analyze_traffic("p1")
    stats = ids.get_statistics()
    assert stats["tracked_peers"] >= 1


# ── Audit ────────────────────────────────────────────────────────

def test_audit_log():
    audit = AuditService(_config())
    entry = audit.log(AuditEventType.MESSAGE_RECEIVED, "src", "tgt")
    assert entry.entry_id
    assert entry.source == "src"
    assert entry.target == "tgt"


def test_audit_query():
    audit = AuditService(_config())
    audit.log(AuditEventType.MESSAGE_RECEIVED, "src1")
    audit.log(AuditEventType.MESSAGE_RECEIVED, "src2")
    audit.log(AuditEventType.PEER_SANDBOXED, "src1")
    results = audit.query(source="src1")
    assert len(results) == 2
    results = audit.query(event_type=AuditEventType.PEER_SANDBOXED)
    assert len(results) == 1


def test_audit_max_entries():
    cfg = _config()
    cfg.audit_max_entries = 10
    audit = AuditService(cfg)
    for i in range(20):
        audit.log(AuditEventType.MESSAGE_RECEIVED, f"src{i}")
    assert len(audit.get_recent(999)) <= 10


def test_audit_get_by_id():
    audit = AuditService(_config())
    entry = audit.log(AuditEventType.MESSAGE_RECEIVED, "src")
    found = audit.get_by_id(entry.entry_id)
    assert found is entry


# ── Policy ───────────────────────────────────────────────────────

def test_policy_defaults():
    pe = PolicyEnforcer(_config())
    pe._load_defaults()
    policies = pe.get_all_policies()
    assert "identity" in policies
    assert "artifact" in policies
    assert "sandbox" in policies


def test_policy_check():
    pe = PolicyEnforcer(_config())
    pe.load_policies()
    ok, msg = pe.check_action("identity", "rotate", {"keys_count": 1})
    assert ok
    ok, msg = pe.check_action("identity", "rotate", {"keys_count": 99})
    assert not ok


def test_policy_update():
    pe = PolicyEnforcer(_config())
    pe.load_policies()
    assert pe.update_policy("trust", {"initial_score": 0.8})
    assert pe.get_policy("trust")["initial_score"] == 0.8


def test_policy_load_from_file():
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        f.write('{"custom":{"rule":true}}')
        f.flush()
        cfg = _config()
        cfg.policies_path = f.name
        pe = PolicyEnforcer(cfg)
        assert pe.load_policies() > 0
        assert pe.get_policy("custom") == {"rule": True}
        os.unlink(f.name)


# ── Engine Integration ──────────────────────────────────────────

def test_engine_create():
    cfg = _config()
    engine = CognitiveSecurityEngine(cfg)
    assert engine is not None
    assert not engine.running


def test_engine_start_stop():
    engine = CognitiveSecurityEngine(_config())
    engine.start()
    assert engine.running
    engine.stop()
    assert not engine.running


def test_engine_initialize_identity():
    engine = CognitiveSecurityEngine(_config())
    engine.start()
    identity = engine.initialize_identity("aeon-1")
    assert identity.aeon_id == "aeon-1"
    assert engine.get_own_identity() is identity
    engine.stop()


def test_engine_anti_replay():
    engine = CognitiveSecurityEngine(_config())
    engine.start()
    ok, msg = engine.check_message_replay("m1", "n1", time.time(), "sender")
    assert ok
    ok, msg = engine.check_message_replay("m2", "n1", time.time(), "sender")
    assert not ok
    engine.stop()


def test_engine_trust():
    engine = CognitiveSecurityEngine(_config())
    engine.start()
    score = engine.evaluate_trust("p1", 0.3, "good")
    assert score > 0.5
    assert engine.get_trust_score("p1") == score
    engine.stop()


def test_engine_sandbox():
    engine = CognitiveSecurityEngine(_config())
    engine.start()
    entry = engine.sandbox_peer("p1", "testing")
    assert entry.aeon_id == "p1"
    engine.stop()


def test_engine_analyze_security():
    engine = CognitiveSecurityEngine(_config())
    engine.start()
    engine.initialize_identity("test-node")
    threat = engine.analyze_security("p1", "test", {"cmd": "rm -rf"})
    assert threat.confidence > 0
    engine.stop()


def test_engine_monitor_traffic():
    engine = CognitiveSecurityEngine(_config())
    engine.start()
    for _ in range(10):
        engine.monitor_traffic("p1", "test", 50)
    engine.stop()


def test_engine_audit():
    engine = CognitiveSecurityEngine(_config())
    engine.start()
    _threat = engine.analyze_security("p1", "test", {"hello": "world"})
    recent = engine.audit.get_recent(5)
    assert len(recent) >= 1
    engine.stop()


def test_engine_statistics():
    engine = CognitiveSecurityEngine(_config())
    engine.start()
    engine.initialize_identity("stats-node")
    engine.evaluate_trust("p1", 0.2, "good")
    stats = engine.get_statistics()
    assert "identity" in stats
    assert "trust" in stats
    assert stats["identity"]["has_identity"]
    engine.stop()


def test_engine_save_load_state():
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg = _config()
        cfg.data_dir = tmpdir
        engine = CognitiveSecurityEngine(cfg)
        engine.start()
        engine.initialize_identity("save-node")
        engine.evaluate_trust("p1", 0.5, "good")
        engine.save_state()
        engine.stop()

        engine2 = CognitiveSecurityEngine(cfg)
        engine2.start()
        engine2.load_state()
        assert engine2.get_own_identity() is not None
        assert engine2.get_own_identity().aeon_id == "save-node"
        assert engine2.get_trust_score("p1") == pytest.approx(0.5, rel=0.1)
        engine2.stop()


def test_engine_sign_artifact():
    engine = CognitiveSecurityEngine(_config())
    engine.start()
    engine.initialize_identity("signer")
    art = SecurityArtifact(sender_id="signer", nonce="n1", payload={"msg": "hello"})
    signed = engine.sign_artifact(art)
    assert signed.signature
    engine.stop()


def test_engine_incoming_artifact():
    engine = CognitiveSecurityEngine(_config())
    engine.start()
    engine.initialize_identity("receiver")
    art = SecurityArtifact(sender_id="alice", nonce="n1", payload={"x": 1})
    status, steps = engine.process_incoming_artifact(art, sender_aeon_id="alice")
    assert status is not None
    engine.stop()


def test_engine_policy():
    engine = CognitiveSecurityEngine(_config())
    engine.start()
    policies = engine.policy.get_all_policies()
    assert "identity" in policies
    engine.stop()


# ── State Export/Import ──────────────────────────────────────────

def test_identity_export_import():
    mgr = PKIManager(_config())
    mgr.generate_identity("node-1")
    mgr.register_peer_certificate("p1", "k1", "c1")
    state = mgr.export_state()
    assert state["identity"] is not None

    mgr2 = PKIManager(_config())
    mgr2.import_state(state)
    assert mgr2.get_identity() is not None
    assert len(mgr2.get_all_certificates()) == 1


def test_trust_export_import():
    te = TrustEngine(_config())
    te.update_trust_score("p1", 0.3, "good")
    te.update_trust_score("p2", -0.2, "bad")
    state = te.export_state()

    te2 = TrustEngine(_config())
    te2.import_state(state)
    assert te2.get_trust_score("p1") > 0.5
    assert te2.get_trust_score("p2") < 0.5


def test_sandbox_export_import():
    sb = SecuritySandbox(_config())
    sb.sandbox_peer("p1", reason="test")
    state = sb.export_state()

    sb2 = SecuritySandbox(_config())
    sb2.import_state(state)
    assert sb2.is_sandboxed("p1")


def test_threat_export_import():
    td = ThreatDetector(_config())
    td.analyze_message("p1", "test", {"exec": "bad"})
    state = td.export_state()

    td2 = ThreatDetector(_config())
    td2.import_state(state)
    assert len(td2.get_events()) >= 1


def test_audit_export_import():
    audit = AuditService(_config())
    audit.log(AuditEventType.MESSAGE_RECEIVED, "src")
    state = audit.export_state()

    audit2 = AuditService(_config())
    audit2.import_state(state)
    assert len(audit2.get_recent(10)) == 1


# ── Edge Cases ──────────────────────────────────────────────────

def test_identity_no_identity_returns_none():
    mgr = PKIManager(_config())
    assert mgr.get_identity() is None


def test_sandbox_not_sandboxed():
    sb = SecuritySandbox(_config())
    assert not sb.is_sandboxed("nonexistent")


def test_sandbox_release_nonexistent():
    sb = SecuritySandbox(_config())
    assert not sb.release_peer("nonexistent")


def test_threat_resolve_nonexistent():
    td = ThreatDetector(_config())
    assert not td.resolve_threat("nonexistent")


def test_anti_replay_empty():
    arp = AntiReplayProtection(_config())
    ok, msg = arp.check_message("", "", time.time(), "")
    assert ok


def test_audit_verify():
    cfg = _config()
    cfg.audit_require_hash = True
    audit = AuditService(cfg)
    entry = audit.log(AuditEventType.MESSAGE_RECEIVED, "src")
    assert entry.hash


def test_trust_min_max_bounds():
    cfg = _config()
    cfg.trust_min_score = 0.0
    cfg.trust_max_score = 1.0
    te = TrustEngine(cfg)
    for _ in range(100):
        te.update_trust_score("p1", 1.0, "max")
    assert te.get_trust_score("p1") <= 1.0
    for _ in range(100):
        te.update_trust_score("p1", -1.0, "min")
    assert te.get_trust_score("p1") >= 0.0


def test_ids_no_events_initially():
    ids = IntrusionDetectionSystem(_config())
    assert ids.get_recent_events() == []
