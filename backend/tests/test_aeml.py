from __future__ import annotations

import os
import tempfile
import time

import pytest

from core.dcf.aeml.adapter import RuntimeAdapter
from core.dcf.aeml.aeri import EvolutionReadinessIndex
from core.dcf.aeml.audit import AuditService
from core.dcf.aeml.certificate import CertificateEngine
from core.dcf.aeml.compatibility import CompatibilityChecker
from core.dcf.aeml.config import AEMLConfig
from core.dcf.aeml.engine import AEMLEngine
from core.dcf.aeml.export_manager import ExportManager
from core.dcf.aeml.models import (
    AeonManifest,
    AuditEventType,
    CognitiveParameters,
    ExportStatus,
    TargetSystem,
)
from core.dcf.aeml.vault_manager import VaultManager

# ── Helpers ──

@pytest.fixture
def tmp_config():
    base = tempfile.mkdtemp()
    return AEMLConfig(
        data_dir=os.path.join(base, "data"),
        vault_dir=os.path.join(base, "vault"),
        exports_dir=os.path.join(base, "exports"),
        certs_dir=os.path.join(base, "certs"),
        audit_dir=os.path.join(base, "audit"),
        aeon_id="AEON-TEST",
        export_threshold=85.0,
        min_param_threshold=70.0,
    )


# ── CognitiveParameters ──

class TestCognitiveParameters:
    def test_defaults(self):
        p = CognitiveParameters()
        assert all(v == 0.0 for v in p.all_params.values())

    def test_min_param(self):
        p = CognitiveParameters(**{k: 100.0 for k in CognitiveParameters().all_params})
        p.learning = 50.0
        assert p.min_param == 50.0

    def test_check_threshold(self):
        p = CognitiveParameters(**{k: 100.0 for k in CognitiveParameters().all_params})
        p.learning = 50.0
        below = p.check_threshold(70.0)
        assert len(below) == 1
        assert "learning" in below[0]

    def test_all_above(self):
        p = CognitiveParameters(**{k: 90.0 for k in CognitiveParameters().all_params})
        assert p.check_threshold(70.0) == []


# ── AERI ──

class TestEvolutionReadinessIndex:
    def test_initial_score(self, tmp_config):
        aeri = EvolutionReadinessIndex(tmp_config)
        result = aeri.evaluate()
        assert result.evolution_score == 0.0
        assert result.export_status == ExportStatus.LOCKED

    def test_update_single_param(self, tmp_config):
        aeri = EvolutionReadinessIndex(tmp_config)
        aeri.update_param("reasoning", 90.0)
        assert aeri.get_parameters().reasoning == 90.0

    def test_update_params_dict(self, tmp_config):
        aeri = EvolutionReadinessIndex(tmp_config)
        aeri.update_params({"reasoning": 90, "learning": 88, "memory": 92})
        p = aeri.get_parameters()
        assert p.reasoning == 90
        assert p.learning == 88
        assert p.memory == 92

    def test_export_available(self, tmp_config):
        aeri = EvolutionReadinessIndex(tmp_config)
        aeri.update_params({
            "reasoning": 90, "learning": 88, "memory": 92, "knowledge": 91,
            "adaptation": 87, "self_reflection": 85, "autonomy": 89,
            "social_intelligence": 86, "decision_reliability": 90, "security_maturity": 93,
        })
        result = aeri.evaluate()
        assert result.evolution_score >= 85.0
        assert result.export_status == ExportStatus.AVAILABLE
        assert result.below_threshold_params == []

    def test_export_locked_low_score(self, tmp_config):
        aeri = EvolutionReadinessIndex(tmp_config)
        aeri.update_params({
            "reasoning": 50, "learning": 50, "memory": 50, "knowledge": 50,
            "adaptation": 50, "self_reflection": 50, "autonomy": 50,
            "social_intelligence": 50, "decision_reliability": 50, "security_maturity": 50,
        })
        result = aeri.evaluate()
        assert result.evolution_score < 85.0
        assert result.export_status == ExportStatus.LOCKED

    def test_export_locked_below_threshold(self, tmp_config):
        aeri = EvolutionReadinessIndex(tmp_config)
        aeri.update_params({
            "reasoning": 90, "learning": 88, "memory": 92, "knowledge": 91,
            "adaptation": 87, "self_reflection": 60, "autonomy": 89,
            "social_intelligence": 86, "decision_reliability": 90, "security_maturity": 93,
        })
        result = aeri.evaluate()
        assert result.evolution_score >= 85.0
        assert result.export_status == ExportStatus.LOCKED
        assert len(result.below_threshold_params) > 0

    def test_capabilities(self, tmp_config):
        aeri = EvolutionReadinessIndex(tmp_config)
        aeri.set_capabilities(["reasoning", "planning", "inference"])
        assert aeri.get_capabilities() == ["reasoning", "planning", "inference"]

    def test_clamp_values(self, tmp_config):
        aeri = EvolutionReadinessIndex(tmp_config)
        aeri.update_param("reasoning", 150.0)
        aeri.update_param("learning", -10.0)
        p = aeri.get_parameters()
        assert p.reasoning == 100.0
        assert p.learning == 0.0

    def test_load_params(self, tmp_config):
        aeri = EvolutionReadinessIndex(tmp_config)
        params = CognitiveParameters(reasoning=95, learning=90)
        aeri.load_params(params)
        assert aeri.get_parameters().reasoning == 95
        assert aeri.get_parameters().learning == 90

    def test_calculate_score_average(self, tmp_config):
        aeri = EvolutionReadinessIndex(tmp_config)
        aeri.update_params({k: 80.0 for k in CognitiveParameters().all_params})
        assert aeri.calculate_score() == 80.0


# ── Certificate Engine ──

class TestCertificateEngine:
    def test_generate(self, tmp_config):
        ce = CertificateEngine(tmp_config)
        cert = ce.generate_certificate(
            aeon_id="AEON-TEST", evolution_score=88.5,
            training_cycles=150, knowledge_size=5000, memory_size=3000,
            capabilities=["reasoning", "planning"],
        )
        assert cert.aeon_id == "AEON-TEST"
        assert cert.evolution_score == 88.5
        assert cert.integrity_hash
        assert cert.digital_signature

    def test_verify_valid(self, tmp_config):
        ce = CertificateEngine(tmp_config)
        cert = ce.generate_certificate(
            aeon_id="AEON-TEST", evolution_score=88.5,
            training_cycles=100, knowledge_size=5000, memory_size=3000,
            capabilities=[],
        )
        assert ce.verify_certificate(cert.certificate_id) is True

    def test_revoke(self, tmp_config):
        ce = CertificateEngine(tmp_config)
        cert = ce.generate_certificate(
            aeon_id="AEON-TEST", evolution_score=88.5,
            training_cycles=100, knowledge_size=5000, memory_size=3000,
            capabilities=[],
        )
        assert ce.revoke_certificate(cert.certificate_id) is True
        assert ce.verify_certificate(cert.certificate_id) is False

    def test_get_unknown(self, tmp_config):
        ce = CertificateEngine(tmp_config)
        assert ce.get_certificate("nonexistent") is None

    def test_list(self, tmp_config):
        ce = CertificateEngine(tmp_config)
        ce.generate_certificate("AEON-TEST", 90.0, 100, 5000, 3000, ["a"])
        ce.generate_certificate("AEON-TEST", 85.0, 100, 5000, 3000, ["b"])
        assert len(ce.list_certificates()) == 2


# ── Helpers for ExportManager tests ──

def _make_readiness(score=90.0, status=None, params=None):
    if params is None:
        params = CognitiveParameters(**{k: score for k in CognitiveParameters().all_params})
    return type("Readiness", (), {
        "export_status": status or (ExportStatus.AVAILABLE if score >= 85 else ExportStatus.LOCKED),
        "evolution_score": score,
        "parameters": params,
        "aeon_id": "AEON-TEST",
        "below_threshold_params": [],
        "timestamp": time.time(),
    })()


def _make_cert_caps():
    return ["reasoning"]


# ── Export Manager ──

class TestExportManager:
    def test_create_export_blocked(self, tmp_config):
        em = ExportManager(tmp_config)
        readiness = _make_readiness(50.0, ExportStatus.LOCKED)
        result = em.create_export("AEON-TEST", readiness, None, [], 0, 0, 0)
        assert result is None

    def _make_export(self, em, score=90.0):
        params = CognitiveParameters(**{k: score for k in CognitiveParameters().all_params})
        readiness = _make_readiness(score, params=params)
        ce = CertificateEngine(em._config)
        cert = ce.generate_certificate("AEON-TEST", score, 100, 5000, 3000, _make_cert_caps())
        return em.create_export("AEON-TEST", readiness, cert, _make_cert_caps(), 100, 5000, 3000)

    def test_create_and_read(self, tmp_config):
        em = ExportManager(tmp_config)
        export = self._make_export(em, 89.0)
        assert export is not None
        assert export.filename.endswith(".aeon")
        assert export.evolution_score == 89.0

        read = em.read_export(export.export_id)
        assert read is not None
        assert read.export_id == export.export_id

    def test_verify_export(self, tmp_config):
        em = ExportManager(tmp_config)
        export = self._make_export(em)
        assert export is not None

        valid, msg = em.verify_export(export.export_id)
        assert valid is True
        assert msg == "Integrity verified"

    def test_delete_export(self, tmp_config):
        em = ExportManager(tmp_config)
        export = self._make_export(em)
        assert export is not None
        assert em.delete_export(export.export_id) is True
        assert em.read_export(export.export_id) is None

    def test_list_exports(self, tmp_config):
        em = ExportManager(tmp_config)
        for _ in range(3):
            self._make_export(em)
        assert len(em.list_exports()) == 3

    def test_duplicate_export(self, tmp_config):
        em = ExportManager(tmp_config)
        export = self._make_export(em)
        assert export is not None
        dup = em.duplicate_export(export.export_id)
        assert dup is not None
        assert dup.export_id != export.export_id

    def test_verify_file_valid(self, tmp_config):
        em = ExportManager(tmp_config)
        export = self._make_export(em)
        assert export is not None
        valid, msg, meta = em.verify_export_file(export.filepath)
        assert valid is True
        assert "manifest" in meta

    def test_history(self, tmp_config):
        em = ExportManager(tmp_config)
        for _ in range(2):
            self._make_export(em)
        history = em.get_export_history("AEON-TEST")
        assert len(history) == 2


# ── Vault Manager ──

class TestVaultManager:
    def test_add_and_list(self, tmp_config):
        vm = VaultManager(tmp_config)
        entry = type("Entry", (), {
            "export_id": "e1", "aeon_id": "AEON-TEST",
            "filename": "test.aeon", "version": 1,
            "evolution_score": 90.0, "size_bytes": 1000,
            "created_at": time.time(), "integrity_hash": "abc",
            "digital_signature": "sig", "status": ExportStatus.AVAILABLE,
            "certificate_status": type("CS", (), {"value": "active"})(),
            "tags": [], "password_protected": False,
            "to_dict": lambda self: {
                "export_id": self.export_id, "aeon_id": self.aeon_id,
                "filename": self.filename, "version": self.version,
                "evolution_score": self.evolution_score, "size_bytes": self.size_bytes,
                "created_at": self.created_at, "integrity_hash": self.integrity_hash,
                "status": self.status.value if hasattr(self.status, "value") else self.status,
                "certificate_status": self.certificate_status.value if hasattr(self.certificate_status, "value") else self.certificate_status,
                "tags": self.tags, "password_protected": self.password_protected,
            },
        })()
        vm.add_entry(entry)
        assert len(vm.list_entries()) == 1
        assert vm.get_entry("e1") is not None

    def test_remove(self, tmp_config):
        vm = VaultManager(tmp_config)
        entry = type("Entry", (), {
            "export_id": "e1", "aeon_id": "AEON-TEST",
            "filename": "test.aeon", "version": 1,
            "evolution_score": 90.0, "size_bytes": 1000,
            "created_at": time.time(), "integrity_hash": "abc",
            "digital_signature": "sig", "status": ExportStatus.AVAILABLE,
            "certificate_status": type("CS", (), {"value": "active"})(),
            "tags": [], "password_protected": False,
            "to_dict": lambda self: {},
        })()
        vm.add_entry(entry)
        assert vm.remove_entry("e1") is True
        assert vm.get_entry("e1") is None

    def test_stats(self, tmp_config):
        vm = VaultManager(tmp_config)
        stats = vm.get_stats()
        assert "total_exports" in stats


# ── Audit Service ──

class TestAuditService:
    def test_log_and_retrieve(self, tmp_config):
        audit = AuditService(tmp_config)
        entry = audit.log(AuditEventType.EXPORT_CREATED, "tester", "AEON-TEST", "exp1", {"key": "val"})
        assert entry.event_type == AuditEventType.EXPORT_CREATED
        assert entry.user == "tester"
        assert entry.hash_value

        entries = audit.get_entries(limit=10)
        assert len(entries) >= 1

    def test_filter_by_type(self, tmp_config):
        audit = AuditService(tmp_config)
        audit.log(AuditEventType.EXPORT_CREATED, "u1", "AEON-TEST")
        audit.log(AuditEventType.EXPORT_VERIFIED, "u1", "AEON-TEST")
        filtered = audit.get_entries(event_type=AuditEventType.EXPORT_CREATED)
        assert all(e.event_type == AuditEventType.EXPORT_CREATED for e in filtered)

    def test_stats(self, tmp_config):
        audit = AuditService(tmp_config)
        stats = audit.get_stats()
        assert stats["total_entries"] >= 0


# ── Compatibility Checker ──

class TestCompatibilityChecker:
    @pytest.fixture
    def manifest(self):
        return AeonManifest(
            aeon_id="AEON-TEST", evolution_score=90.0,
            compatibility=["AEON", "LLM", "ROBOT", "DIGITAL_TWIN"],
        )

    def test_aeon_compatible(self, manifest):
        cc = CompatibilityChecker()
        result = cc.check(TargetSystem.AEON, manifest)
        assert result.compatible is True
        assert result.score > 0

    def test_unknown_target(self, manifest):
        cc = CompatibilityChecker()
        result = cc.check(TargetSystem.DIGITAL_TWIN, manifest)
        assert result.compatible is True

    def test_check_all(self, manifest):
        cc = CompatibilityChecker()
        results = cc.check_all(manifest)
        assert len(results) == 4

    def test_not_compatible(self):
        manifest = AeonManifest(aeon_id="T", evolution_score=50.0, compatibility=[])
        cc = CompatibilityChecker()
        result = cc.check(TargetSystem.AEON, manifest)
        assert result.compatible is False


# ── Runtime Adapter ──

class TestRuntimeAdapter:
    @pytest.fixture
    def export(self):
        params = CognitiveParameters(
            reasoning=90, learning=85, memory=88, knowledge=87,
            adaptation=82, self_reflection=80, autonomy=86,
            social_intelligence=84, decision_reliability=89, security_maturity=92,
        )
        return type("Export", (), {
            "aeon_id": "AEON-TEST",
            "evolution_score": 87.0,
            "version": 1,
            "parameters": params,
            "certificate": type("Cert", (), {
                "capabilities": ["reasoning", "planning"],
                "knowledge_size": 5000,
                "training_cycles": 100,
            })(),
        })()

    def test_to_aeon(self, export):
        adapter = RuntimeAdapter()
        result = adapter.convert(export, TargetSystem.AEON)
        assert result["target"] == "aeon"
        assert "parameters" in result

    def test_to_llm(self, export):
        adapter = RuntimeAdapter()
        result = adapter.convert(export, TargetSystem.LLM)
        assert result["target"] == "llm"
        assert "system_personality" in result

    def test_to_robot(self, export):
        adapter = RuntimeAdapter()
        result = adapter.convert(export, TargetSystem.ROBOT)
        assert result["target"] == "robot"

    def test_to_digital_twin(self, export):
        adapter = RuntimeAdapter()
        result = adapter.convert(export, TargetSystem.DIGITAL_TWIN)
        assert result["target"] == "digital_twin"


# ── Integration: AEML Engine ──

class TestAEMLEngine:
    def test_get_evolution_status_locked(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        status = engine.get_evolution_status()
        assert status["export_status"] == "locked"

    def test_get_evolution_status_ready(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        engine.update_parameters({k: 90.0 for k in CognitiveParameters().all_params})
        status = engine.get_evolution_status()
        assert status["export_status"] == "available"
        assert status["evolution_score"] >= 85.0

    def test_generate_certificate(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        engine.update_parameters({k: 90.0 for k in CognitiveParameters().all_params})
        cert = engine.generate_certificate()
        assert "certificate_id" in cert
        assert cert["evolution_score"] >= 85.0

    def test_create_export_blocked(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        result = engine.create_export()
        assert result is None

    def test_create_export_success(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        engine.update_parameters({k: 90.0 for k in CognitiveParameters().all_params})
        result = engine.create_export(user="test")
        assert result is not None
        assert "export_id" in result
        assert result["evolution_score"] >= 85.0

    def test_list_exports(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        engine.update_parameters({k: 90.0 for k in CognitiveParameters().all_params})
        engine.create_export()
        exports = engine.list_exports()
        assert len(exports) >= 1

    def test_delete_export(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        engine.update_parameters({k: 90.0 for k in CognitiveParameters().all_params})
        result = engine.create_export()
        assert result is not None
        assert engine.delete_export(result["export_id"]) is True

    def test_duplicate_export(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        engine.update_parameters({k: 90.0 for k in CognitiveParameters().all_params})
        result = engine.create_export()
        assert result is not None
        dup = engine.duplicate_export(result["export_id"])
        assert dup is not None

    def test_verify_export(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        engine.update_parameters({k: 90.0 for k in CognitiveParameters().all_params})
        result = engine.create_export()
        assert result is not None
        v = engine.verify_export(result["export_id"])
        assert v["valid"] is True

    def test_get_export_history(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        engine.update_parameters({k: 90.0 for k in CognitiveParameters().all_params})
        engine.create_export()
        history = engine.get_export_history()
        assert len(history) >= 1

    def test_vault_stats(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        engine.update_parameters({k: 90.0 for k in CognitiveParameters().all_params})
        engine.create_export()
        stats = engine.get_vault_stats()
        assert stats["total_exports"] >= 1

    def test_vault_entries(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        engine.update_parameters({k: 90.0 for k in CognitiveParameters().all_params})
        engine.create_export()
        entries = engine.get_vault_entries()
        assert len(entries) >= 1

    def test_audit_log(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        engine.update_parameters({k: 90.0 for k in CognitiveParameters().all_params})
        engine.create_export(user="test_user")
        log = engine.get_audit_log(limit=10)
        assert len(log) >= 1
        assert any("test_user" in str(e) for e in log)

    def test_full_status(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        engine.update_parameters({k: 90.0 for k in CognitiveParameters().all_params})
        engine.create_export()
        status = engine.get_full_status()
        assert "evolution" in status
        assert "vault" in status
        assert "exports" in status
        assert "history" in status

    def test_validate_import(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        engine.update_parameters({k: 90.0 for k in CognitiveParameters().all_params})
        result = engine.create_export()
        assert result is not None
        export = engine.export_mgr.read_export(result["export_id"])
        assert export is not None
        validation = engine.validate_import(export.filepath)
        assert validation["valid"] is True

    def test_import_aeon(self, tmp_config):
        engine = AEMLEngine(tmp_config)
        engine.update_parameters({k: 90.0 for k in CognitiveParameters().all_params})
        result = engine.create_export()
        assert result is not None
        export = engine.export_mgr.read_export(result["export_id"])
        assert export is not None

        import_result = engine.import_aeon(export.filepath, user="test")
        assert import_result is not None
        assert import_result["imported"] is True
        assert "cognitive seed" in import_result["message"]
