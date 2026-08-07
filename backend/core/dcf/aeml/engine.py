from __future__ import annotations

import logging
import os
from threading import Lock
from typing import Any, Dict, List, Optional

from core.dcf.aeml.config import AEMLConfig
from core.dcf.aeml.aeri import EvolutionReadinessIndex
from core.dcf.aeml.certificate import CertificateEngine
from core.dcf.aeml.export_manager import ExportManager
from core.dcf.aeml.vault_manager import VaultManager
from core.dcf.aeml.audit import AuditService
from core.dcf.aeml.compatibility import CompatibilityChecker
from core.dcf.aeml.adapter import RuntimeAdapter
from core.dcf.aeml.models import (
    AeonExport, AeonManifest, AeonVaultEntry, AuditEventType,
    CognitiveParameters, CompatibilityResult, EvolutionCertificate,
    EvolutionReadinessResult, ExportStatus, SnapshotDelta,
    TargetSystem,
)

log = logging.getLogger("aeon.aeml.engine")


class AEMLEngine:
    def __init__(self, config: Optional[AEMLConfig] = None, dcf_engine=None):
        self._config = config or AEMLConfig()
        self._dcf_engine = dcf_engine
        self._lock = Lock()

        self.aeri = EvolutionReadinessIndex(self._config)
        self.certificate = CertificateEngine(self._config)
        self.export_mgr = ExportManager(self._config)
        self.vault = VaultManager(self._config)
        self.audit = AuditService(self._config)
        self.compatibility = CompatibilityChecker()
        self.adapter = RuntimeAdapter()

        os.makedirs(self._config.data_dir, exist_ok=True)
        log.info("AEML Engine initialized (data_dir: %s)", self._config.data_dir)

    def get_evolution_status(self) -> Dict[str, Any]:
        result = self.aeri.evaluate()
        return result.to_dict()

    def get_parameters(self) -> Dict[str, Any]:
        return self.aeri.get_parameters().to_dict()

    def update_parameters(self, params: Dict[str, float]) -> Dict[str, Any]:
        self.aeri.update_params(params)
        return self.get_evolution_status()

    def generate_certificate(self) -> Dict[str, Any]:
        result = self.aeri.evaluate()
        params = self.aeri.get_parameters()
        caps = self.aeri.get_capabilities()

        cert = self.certificate.generate_certificate(
            aeon_id=self._config.aeon_id,
            evolution_score=result.evolution_score,
            training_cycles=self.aeri.get_training_cycles(),
            knowledge_size=self.aeri.get_knowledge_size(),
            memory_size=self.aeri.get_memory_size(),
            capabilities=caps,
        )

        self.audit.log(
            AuditEventType.CERTIFICATE_GENERATED,
            user="system",
            aeon_id=self._config.aeon_id,
            details={"certificate_id": cert.certificate_id, "score": result.evolution_score},
        )

        return cert.to_full_dict()

    def create_export(self, user: str = "poweruser", aeon_id: str | None = None) -> Optional[Dict[str, Any]]:
        effective_aeon_id = aeon_id or self._config.aeon_id
        result = self.aeri.evaluate()
        if result.export_status != ExportStatus.AVAILABLE:
            return None

        cert = self.certificate.generate_certificate(
            aeon_id=effective_aeon_id,
            evolution_score=result.evolution_score,
            training_cycles=self.aeri.get_training_cycles(),
            knowledge_size=self.aeri.get_knowledge_size(),
            memory_size=self.aeri.get_memory_size(),
            capabilities=self.aeri.get_capabilities(),
        )

        export = self.export_mgr.create_export(
            aeon_id=effective_aeon_id,
            readiness=result,
            certificate=cert,
            capabilities=self.aeri.get_capabilities(),
            training_cycles=self.aeri.get_training_cycles(),
            knowledge_size=self.aeri.get_knowledge_size(),
            memory_size=self.aeri.get_memory_size(),
        )

        if not export:
            return None

        vault_entry = AeonVaultEntry(
            export_id=export.export_id,
            aeon_id=export.aeon_id,
            filename=export.filename,
            version=export.version,
            evolution_score=export.evolution_score,
            size_bytes=export.size_bytes,
            created_at=export.created_at,
            integrity_hash=export.integrity_hash,
            digital_signature=export.digital_signature,
            status=export.status,
            certificate_status=cert.status,
        )
        self.vault.add_entry(vault_entry)

        self.audit.log(
            AuditEventType.EXPORT_CREATED,
            user=user,
            aeon_id=effective_aeon_id,
            export_id=export.export_id,
            details={"filename": export.filename, "score": export.evolution_score, "version": export.version},
        )

        return export.to_full_dict()

    def read_export(self, export_id: str) -> Optional[Dict[str, Any]]:
        export = self.export_mgr.read_export(export_id)
        if export:
            self.audit.log(
                AuditEventType.EXPORT_READ,
                user="poweruser",
                aeon_id=self._config.aeon_id,
                export_id=export_id,
            )
            return export.to_full_dict()
        return None

    def read_export_data(self, export_id: str) -> Optional[bytes]:
        return self.export_mgr.read_export_data(export_id)

    def verify_export(self, export_id: str) -> Dict[str, Any]:
        valid, msg = self.export_mgr.verify_export(export_id)
        self.audit.log(
            AuditEventType.EXPORT_VERIFIED,
            user="poweruser",
            aeon_id=self._config.aeon_id,
            export_id=export_id,
            details={"valid": valid, "message": msg},
        )
        return {"valid": valid, "message": msg}

    def delete_export(self, export_id: str, user: str = "poweruser") -> bool:
        result = self.export_mgr.delete_export(export_id)
        if result:
            self.vault.remove_entry(export_id)
            self.audit.log(
                AuditEventType.EXPORT_DELETED,
                user=user,
                aeon_id=self._config.aeon_id,
                export_id=export_id,
            )
        return result

    def list_exports(self) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self.export_mgr.list_exports()]

    def get_export_history(self) -> List[Dict[str, Any]]:
        return [d.to_dict() for d in self.export_mgr.get_export_history(self._config.aeon_id)]

    def duplicate_export(self, export_id: str) -> Optional[Dict[str, Any]]:
        export = self.export_mgr.duplicate_export(export_id)
        if export:
            self.audit.log(
                AuditEventType.EXPORT_DUPLICATED,
                user="poweruser",
                aeon_id=self._config.aeon_id,
                export_id=export_id,
                details={"new_export_id": export.export_id},
            )
            return export.to_full_dict()
        return None

    def validate_import(self, filepath: str) -> Dict[str, Any]:
        valid, msg, metadata = self.export_mgr.verify_export_file(filepath)
        results = []
        if valid and metadata.get("manifest"):
            manifest = AeonManifest(**metadata["manifest"])
            results = [r.to_dict() for r in self.compatibility.check_all(manifest)]
        return {
            "valid": valid,
            "message": msg,
            "metadata": metadata,
            "compatibility": results,
        }

    def import_aeon(self, filepath: str, user: str = "poweruser") -> Optional[Dict[str, Any]]:
        valid, msg, metadata = self.export_mgr.verify_export_file(filepath)
        if not valid:
            return None

        manifest_data = metadata.get("manifest", {})
        manifest = AeonManifest(**manifest_data) if manifest_data else None

        result = {
            "imported": True,
            "source_aeon": manifest.aeon_id if manifest else "unknown",
            "evolution_score": manifest.evolution_score if manifest else 0.0,
            "compatibility": [r.to_dict() for r in self.compatibility.check_all(manifest)] if manifest else [],
            "adaptations": self.adapter.convert(
                AeonExport(aeon_id=manifest.aeon_id if manifest else "unknown", evolution_score=manifest.evolution_score if manifest else 0.0),
                TargetSystem.AEON,
            ) if manifest else {},
            "message": "Import successful — cognitive seed ready for adaptation and new evolution",
        }

        self.audit.log(
            AuditEventType.IMPORT_LOADED,
            user=user,
            aeon_id=self._config.aeon_id,
            details={"source": result["source_aeon"], "score": result["evolution_score"]},
        )

        self.aeri.load_params(CognitiveParameters(
            reasoning=min(result["evolution_score"], 100),
            learning=70.0,
            memory=80.0,
            knowledge=min(result["evolution_score"], 100),
            adaptation=75.0,
            self_reflection=70.0,
            autonomy=70.0,
            social_intelligence=65.0,
            decision_reliability=min(result["evolution_score"], 100),
            security_maturity=80.0,
        ))

        return result

    def get_vault_stats(self) -> Dict[str, Any]:
        return self.vault.get_stats()

    def get_vault_entries(self) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self.vault.list_entries()]

    def get_audit_log(self, limit: int = 50) -> List[Dict[str, Any]]:
        return [e.to_dict() for e in self.audit.get_entries(limit=limit)]

    def get_full_status(self) -> Dict[str, Any]:
        evolution = self.get_evolution_status()
        cert_info = self.certificate.to_dict()
        vault_stats = self.get_vault_stats()
        exports = self.list_exports()
        history = self.get_export_history()
        return {
            "evolution": evolution,
            "certificate": cert_info,
            "vault": vault_stats,
            "exports_count": len(exports),
            "exports": exports[:5],
            "history": history,
        }
