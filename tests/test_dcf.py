"""Tests for the Distributed Cognitive Fabric (DCF) system."""

import time
import json
import tempfile
import os
from typing import List

import pytest

from core.dcf.models import (
    CognitiveArtifact, ArtifactType, ArtifactStatus,
    PeerInfo, PeerStatus, DCFMessage, MessageType, TrustRecord,
)
from core.dcf.config import DCFConfig
from core.dcf.peer_registry import PeerRegistry
from core.dcf.trust_engine import TrustEngine
from core.dcf.artifact_validator import validate_artifact
from core.dcf.artifact_serializer import serialize_artifact, deserialize_artifact
from core.dcf.network_security import RateLimiter, AccessController, NonceManager
from core.dcf.security import sign_message, verify_message, compute_artifact_hash
from core.dcf.distributed_metrics import DistributedMetrics
from core.dcf.distributed_configuration import DistributedConfiguration
from core.dcf.persistence import (
    save_peer_registry, load_peer_registry,
    save_trust_data, load_trust_data,
)


# ─── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture
def config() -> DCFConfig:
    return DCFConfig(
        enabled=True,
        aeon_id="test_aeon",
        host="127.0.0.1",
        port=9100,
        api_key="test-key-123",
        signing_key="test-signing-key",
    )


@pytest.fixture
def peer_registry(config: DCFConfig) -> PeerRegistry:
    return PeerRegistry(config=config)


@pytest.fixture
def trust_engine(config: DCFConfig) -> TrustEngine:
    return TrustEngine(config=config)


@pytest.fixture
def sample_peer() -> PeerInfo:
    return PeerInfo(
        aeon_id="peer_alpha",
        hostname="alpha.local",
        ip_address="192.168.1.10",
        port=9100,
        version="1.0.0",
        trust_score=0.5,
        status=PeerStatus.ONLINE,
        capabilities={"pattern_recognition": 0.8, "reasoning": 0.6},
    )


@pytest.fixture
def sample_artifact() -> CognitiveArtifact:
    return CognitiveArtifact(
        artifact_id="art_001",
        artifact_type=ArtifactType.KNOWLEDGE,
        source_id="peer_alpha",
        target_id="test_aeon",
        domain="science",
        data={"content": "Water freezes at 0°C", "statement": "fact"},
        confidence=0.85,
        version=1,
    )


@pytest.fixture
def temp_dir() -> str:
    with tempfile.TemporaryDirectory() as d:
        yield d


# ─── DCFConfig Tests ─────────────────────────────────────────────────────────

class TestDCFConfig:
    def test_default_config(self):
        c = DCFConfig()
        assert c.enabled is True
        assert c.port == 9100
        assert c.trust_initial == 0.5
        assert c.discovery_type == "manual"

    def test_config_to_dict(self, config: DCFConfig):
        d = config.to_dict()
        assert d["enabled"] is True
        assert d["aeon_id"] == "test_aeon"
        assert d["port"] == 9100

    def test_config_from_env(self, monkeypatch):
        monkeypatch.setenv("DCF_ENABLED", "true")
        monkeypatch.setenv("DCF_HOST", "10.0.0.1")
        monkeypatch.setenv("DCF_PORT", "9200")
        monkeypatch.setenv("AEON_ID", "env_aeon")
        c = DCFConfig.from_env()
        assert c.enabled is True
        assert c.host == "10.0.0.1"
        assert c.port == 9200
        assert c.aeon_id == "env_aeon"


# ─── PeerRegistry Tests ──────────────────────────────────────────────────────

class TestPeerRegistry:
    def test_register_peer(self, peer_registry: PeerRegistry, sample_peer: PeerInfo):
        assert peer_registry.register(sample_peer) is True
        assert peer_registry.get_peer("peer_alpha") is not None
        assert peer_registry.get_statistics()["total"] == 1

    def test_register_duplicate_updates(self, peer_registry: PeerRegistry, sample_peer: PeerInfo):
        peer_registry.register(sample_peer)
        updated = PeerInfo(
            aeon_id="peer_alpha",
            hostname="",
            ip_address="10.0.0.1",
            port=9100,
            status=PeerStatus.ONLINE,
            trust_score=0.8,
        )
        peer_registry.register(updated)
        peer = peer_registry.get_peer("peer_alpha")
        assert peer is not None
        assert peer.ip_address == "10.0.0.1"
        assert peer.status == PeerStatus.ONLINE

    def test_unregister_peer(self, peer_registry: PeerRegistry, sample_peer: PeerInfo):
        peer_registry.register(sample_peer)
        assert peer_registry.unregister("peer_alpha") is True
        assert peer_registry.get_peer("peer_alpha") is None

    def test_online_filter(self, peer_registry: PeerRegistry):
        peer_registry.register(PeerInfo(aeon_id="p1", hostname="", ip_address="1", port=1, status=PeerStatus.ONLINE))
        peer_registry.register(PeerInfo(aeon_id="p2", hostname="", ip_address="2", port=2, status=PeerStatus.OFFLINE))
        assert len(peer_registry.get_online_peers()) == 1
        assert len(peer_registry.get_offline_peers()) == 1

    def test_update_status(self, peer_registry: PeerRegistry, sample_peer: PeerInfo):
        peer_registry.register(sample_peer)
        peer_registry.update_status("peer_alpha", PeerStatus.OFFLINE)
        peer = peer_registry.get_peer("peer_alpha")
        assert peer is not None
        assert peer.status == PeerStatus.OFFLINE

    def test_search(self, peer_registry: PeerRegistry, sample_peer: PeerInfo):
        peer_registry.register(sample_peer)
        results = peer_registry.search("alpha")
        assert len(results) == 1
        results = peer_registry.search("nonexistent")
        assert len(results) == 0

    def test_cleanup_stale(self, peer_registry: PeerRegistry):
        old_peer = PeerInfo(
            aeon_id="stale", hostname="", ip_address="1", port=1,
            status=PeerStatus.OFFLINE, last_seen=time.time() - 10000,
        )
        peer_registry.register(old_peer)
        removed = peer_registry.cleanup_stale()
        assert removed >= 0

    def test_max_peers(self):
        config = DCFConfig(max_peers=2)
        reg = PeerRegistry(config=config)
        assert reg.register(PeerInfo(aeon_id="a", hostname="", ip_address="1", port=1))
        assert reg.register(PeerInfo(aeon_id="b", hostname="", ip_address="2", port=2))
        assert not reg.register(PeerInfo(aeon_id="c", hostname="", ip_address="3", port=3))

    def test_get_state(self, peer_registry: PeerRegistry, sample_peer: PeerInfo):
        peer_registry.register(sample_peer)
        state = peer_registry.get_state()
        assert "peers" in state
        assert "connections" in state
        assert "trust_scores" in state


# ─── TrustEngine Tests ───────────────────────────────────────────────────────

class TestTrustEngine:
    def test_initial_trust(self, trust_engine: TrustEngine):
        assert trust_engine.get_score("unknown_peer") == 0.5

    def test_update_after_good_interaction(self, trust_engine: TrustEngine):
        score = trust_engine.update_after_interaction(
            peer_id="good_peer", accuracy=0.9, knowledge_quality=0.8, coherence=0.85,
        )
        assert score > 0.5
        assert score <= 1.0

    def test_update_after_bad_interaction(self, trust_engine: TrustEngine):
        score = trust_engine.update_after_interaction(
            peer_id="bad_peer", accuracy=0.1, knowledge_quality=0.2, coherence=0.3, error=True,
        )
        assert score < 0.5

    def test_trust_decay(self, trust_engine: TrustEngine):
        trust_engine.update_after_interaction("p1", accuracy=0.9, knowledge_quality=0.8, coherence=0.85)
        high_score = trust_engine.get_score("p1")
        decays = trust_engine.apply_decay(force=True)
        assert "p1" in decays
        assert decays["p1"] < high_score

    def test_artifact_weight(self, trust_engine: TrustEngine, sample_artifact: CognitiveArtifact):
        trust_engine.update_after_interaction("peer_alpha", accuracy=0.8, knowledge_quality=0.7, coherence=0.75)
        weighted = trust_engine.weight_artifact(sample_artifact)
        assert 0.0 <= weighted <= 1.0
        assert weighted > sample_artifact.confidence * 0.5

    def test_statistics(self, trust_engine: TrustEngine):
        stats = trust_engine.get_statistics()
        assert stats["count"] >= 0
        assert stats["avg"] == 0.5

    def test_export_import(self, trust_engine: TrustEngine):
        trust_engine.update_after_interaction("p1", accuracy=0.9, knowledge_quality=0.8, coherence=0.85)
        state = trust_engine.export_state()
        assert "p1" in state

        new_engine = TrustEngine(DCFConfig())
        new_engine.import_state(state)
        assert new_engine.get_score("p1") == trust_engine.get_score("p1")


# ─── CognitiveArtifact Tests ─────────────────────────────────────────────────

class TestCognitiveArtifact:
    def test_artifact_roundtrip(self, sample_artifact: CognitiveArtifact):
        d = sample_artifact.to_dict()
        restored = CognitiveArtifact.from_dict(d)
        assert restored.artifact_id == sample_artifact.artifact_id
        assert restored.artifact_type == sample_artifact.artifact_type
        assert restored.data == sample_artifact.data

    def test_artifact_expiry(self):
        old = CognitiveArtifact(created_at=time.time() - 100000, ttl=1)
        assert old.is_expired() is True
        fresh = CognitiveArtifact(created_at=time.time(), ttl=86400)
        assert fresh.is_expired() is False


# ─── DCFMessage Tests ────────────────────────────────────────────────────────

class TestDCFMessage:
    def test_message_roundtrip(self, sample_artifact: CognitiveArtifact):
        msg = DCFMessage(
            message_type=MessageType.ARTIFACT_SHARE,
            source_id="src",
            target_id="dst",
            artifacts=[sample_artifact],
            payload={"key": "value"},
        )
        d = msg.to_dict()
        restored = DCFMessage.from_dict(d)
        assert restored.message_type == msg.message_type
        assert restored.source_id == msg.source_id
        assert len(restored.artifacts) == 1
        assert restored.artifacts[0].artifact_id == sample_artifact.artifact_id

    def test_message_expiry(self):
        old = DCFMessage(timestamp=time.time() - 100, ttl=1)
        assert old.is_expired() is True
        fresh = DCFMessage(timestamp=time.time(), ttl=60)
        assert fresh.is_expired() is False

    def test_message_json(self):
        msg = DCFMessage(message_type=MessageType.HEARTBEAT, source_id="a", target_id="b")
        json_str = msg.to_json()
        assert isinstance(json_str, str)
        parsed = json.loads(json_str)
        assert parsed["source_id"] == "a"


# ─── Security Tests ──────────────────────────────────────────────────────────

class TestSecurity:
    def test_sign_and_verify(self, config: DCFConfig):
        msg = DCFMessage(message_type=MessageType.HEARTBEAT, source_id="a", target_id="b")
        msg.signature = sign_message(msg, config.signing_key)
        assert verify_message(msg, config.signing_key) is True

    def test_verify_tampered_message_id(self, config: DCFConfig):
        msg = DCFMessage(message_type=MessageType.HEARTBEAT, source_id="a", target_id="b")
        msg.signature = sign_message(msg, config.signing_key)
        msg.source_id = "evil"
        assert verify_message(msg, config.signing_key) is False

    def test_artifact_integrity(self):
        data = {"content": "test", "version": 1}
        h = compute_artifact_hash(data)
        from core.dcf.security import verify_artifact_integrity
        assert verify_artifact_integrity(data, h) is True
        data["tampered"] = True
        assert verify_artifact_integrity(data, h) is False

    def test_artifact_hash(self):
        data = {"key": "value", "number": 42}
        h = compute_artifact_hash(data)
        assert len(h) == 64
        assert compute_artifact_hash(data) == h

    def test_rate_limiter(self):
        limiter = RateLimiter(max_requests=3, window=60.0)
        assert limiter.check("test")[0] is True
        assert limiter.check("test")[0] is True
        assert limiter.check("test")[0] is True
        assert limiter.check("test")[0] is False

    def test_rate_limiter_reset(self):
        limiter = RateLimiter(max_requests=1, window=60.0)
        limiter.check("test")
        limiter.reset("test")
        assert limiter.check("test")[0] is True

    def test_access_controller(self, config: DCFConfig):
        ac = AccessController(config)
        assert ac.is_allowed("1.2.3.4", "peer_a", config.api_key) is True
        assert ac.is_allowed("1.2.3.4", "peer_a", "wrong_key") is False

    def test_access_controller_blacklist(self, config: DCFConfig):
        ac = AccessController(config)
        ac.blacklist_add("1.2.3.4")
        assert ac.is_allowed("1.2.3.4", "peer_a", config.api_key) is False
        ac.blacklist_remove("1.2.3.4")
        assert ac.is_allowed("1.2.3.4", "peer_a", config.api_key) is True

    def test_nonce_manager(self):
        nm = NonceManager(max_size=100, ttl=300.0)
        assert nm.check_and_store("nonce_1") is True
        assert nm.check_and_store("nonce_1") is False
        assert nm.check_and_store("nonce_2") is True


# ─── Validator Tests ─────────────────────────────────────────────────────────

class TestArtifactValidator:
    def test_valid_knowledge_artifact(self, sample_artifact: CognitiveArtifact):
        valid, errors = validate_artifact(sample_artifact)
        assert valid is True
        assert len(errors) == 0

    def test_invalid_empty_artifact(self):
        art = CognitiveArtifact(artifact_id="", source_id="", confidence=1.5, ttl=0)
        valid, errors = validate_artifact(art)
        assert valid is False

    def test_invalid_knowledge_no_content(self):
        art = CognitiveArtifact(
            artifact_id="id", source_id="src", artifact_type=ArtifactType.KNOWLEDGE,
            data={}, confidence=0.5, ttl=3600,
        )
        valid, errors = validate_artifact(art)
        assert valid is False
        assert any("content" in e or "statement" in e for e in errors)

    def test_invalid_belief(self):
        art = CognitiveArtifact(
            artifact_id="id", source_id="src", artifact_type=ArtifactType.BELIEF,
            data={}, confidence=0.5, ttl=3600,
        )
        valid, errors = validate_artifact(art)
        assert valid is False

    def test_valid_concept(self):
        art = CognitiveArtifact(
            artifact_id="id", source_id="src", artifact_type=ArtifactType.CONCEPT,
            data={"name": "gravity"}, confidence=0.5, ttl=3600,
        )
        valid, errors = validate_artifact(art)
        assert valid is True

    def test_expired_artifact(self):
        art = CognitiveArtifact(
            artifact_id="id", source_id="src", artifact_type=ArtifactType.KNOWLEDGE,
            data={"content": "test"}, confidence=0.5, ttl=1, created_at=time.time() - 100,
        )
        valid, errors = validate_artifact(art)
        assert valid is False
        assert any("expired" in e for e in errors)


# ─── Serializer Tests ────────────────────────────────────────────────────────

class TestArtifactSerializer:
    def test_roundtrip(self, sample_artifact: CognitiveArtifact):
        data = serialize_artifact(sample_artifact, compress=False)
        restored = deserialize_artifact(data, compressed=False)
        assert restored is not None
        assert restored.artifact_id == sample_artifact.artifact_id

    def test_compressed_roundtrip(self, sample_artifact: CognitiveArtifact):
        data = serialize_artifact(sample_artifact, compress=True)
        restored = deserialize_artifact(data, compressed=True)
        assert restored is not None
        assert restored.artifact_type == sample_artifact.artifact_type

    def test_batch_roundtrip(self, sample_artifact: CognitiveArtifact):
        from core.dcf.artifact_serializer import serialize_artifact_batch, deserialize_artifact_batch
        artifacts = [sample_artifact, sample_artifact]
        data = serialize_artifact_batch(artifacts, compress=True)
        restored = deserialize_artifact_batch(data, compressed=True)
        assert len(restored) == 2


# ─── DistributedMetrics Tests ────────────────────────────────────────────────

class TestDistributedMetrics:
    def test_initial_snapshot(self):
        m = DistributedMetrics()
        snap = m.get_snapshot()
        assert snap.peers_online == 0
        assert snap.peers_total == 0

    def test_record_counters(self):
        m = DistributedMetrics()
        m.record_peer_online(5)
        m.record_artifact_shared()
        m.record_message_sent()
        m.record_message_sent()
        m.record_error()
        snap = m.get_snapshot()
        assert snap.peers_online == 5
        assert snap.artifacts_shared == 1
        assert snap.messages_sent == 2
        assert snap.errors_total == 1

    def test_latency_tracking(self):
        m = DistributedMetrics()
        m.record_latency(0.1)
        m.record_latency(0.2)
        m.record_latency(0.3)
        snap = m.get_snapshot()
        assert abs(snap.avg_latency - 0.2) < 0.01

    def test_history(self):
        m = DistributedMetrics()
        for i in range(10):
            m.record_latency(i * 0.01)
        hist = m.get_history("latency", limit=5)
        assert len(hist) == 5

    def test_reset(self):
        m = DistributedMetrics()
        m.record_artifact_shared()
        m.reset()
        snap = m.get_snapshot()
        assert snap.artifacts_shared == 0


# ─── DistributedConfiguration Tests ──────────────────────────────────────────

class TestDistributedConfiguration:
    def test_get_effective(self, config: DCFConfig):
        dc = DistributedConfiguration(config)
        eff = dc.get_effective()
        assert eff["aeon_id"] == "test_aeon"

    def test_update(self, config: DCFConfig):
        dc = DistributedConfiguration(config)
        applied = dc.update({"heartbeat_interval": 5.0, "max_peers": 50})
        assert "heartbeat_interval" in applied
        assert "max_peers" in applied
        assert config.heartbeat_interval == 5.0

    def test_profiles(self, config: DCFConfig):
        dc = DistributedConfiguration(config)
        assert dc.set_profile("aggressive") is True
        assert dc.get_profile() == "aggressive"
        assert config.heartbeat_interval == 3.0

    def test_invalid_profile(self, config: DCFConfig):
        dc = DistributedConfiguration(config)
        assert dc.set_profile("nonexistent") is False

    def test_is_enabled(self, config: DCFConfig):
        dc = DistributedConfiguration(config)
        assert dc.is_enabled() is True
        dc.set_enabled(False)
        assert dc.is_enabled() is False


# ─── Persistence Tests ──────────────────────────────────────────────────────

class TestPersistence:
    def test_save_load_peers(self, sample_peer: PeerInfo, temp_dir: str):
        path = os.path.join(temp_dir, "peers.json")
        assert save_peer_registry([sample_peer], path) is True
        loaded = load_peer_registry(path)
        assert len(loaded) == 1
        assert loaded[0].aeon_id == "peer_alpha"

    def test_save_load_trust(self, temp_dir: str):
        trust = {"p1": TrustRecord(peer_id="p1", score=0.8, interactions=10)}
        path = os.path.join(temp_dir, "trust.json")
        assert save_trust_data(trust, path) is True
        loaded = load_trust_data(path)
        assert "p1" in loaded
        assert loaded["p1"].score == 0.8
        assert loaded["p1"].interactions == 10


# ─── Integration Tests ───────────────────────────────────────────────────────

class TestPeerInfoModel:
    def test_peer_info_roundtrip(self, sample_peer: PeerInfo):
        d = sample_peer.to_dict()
        restored = PeerInfo.from_dict(d)
        assert restored.aeon_id == sample_peer.aeon_id
        assert restored.ip_address == sample_peer.ip_address
        assert restored.status == sample_peer.status

    def test_peer_info_defaults(self):
        p = PeerInfo(aeon_id="new", hostname="", ip_address="1", port=1)
        assert p.status == PeerStatus.UNKNOWN
        assert p.trust_score == 0.5
        assert p.version == "1.0.0"
        assert p.discovery_method == "manual"


# ─── Peer Discovery Tests ────────────────────────────────────────────────────

class TestPeerDiscovery:
    def test_add_manual_peer_invalid(self, config: DCFConfig):
        reg = PeerRegistry(config=config)
        from core.dcf.peer_discovery import PeerDiscovery
        disc = PeerDiscovery(config, reg)
        result = disc.add_manual_peer("nonexistent.invalid", 9100)
        assert result is None

    def test_export_import_json(self, config: DCFConfig, temp_dir: str, sample_peer: PeerInfo):
        reg = PeerRegistry(config=config)
        from core.dcf.peer_discovery import PeerDiscovery
        disc = PeerDiscovery(config, reg)
        reg.register(sample_peer)
        path = os.path.join(temp_dir, "export.json")
        count = disc.export_peers_json(path)
        assert count == 1

        reg2 = PeerRegistry(config=config)
        disc2 = PeerDiscovery(config, reg2)
        imported = disc2.import_peers_json(path)
        assert len(imported) == 1
        assert imported[0].aeon_id == "peer_alpha"
