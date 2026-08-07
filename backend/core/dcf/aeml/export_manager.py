from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import time
import zipfile
from io import BytesIO
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple

from core.dcf.aeml.config import AEMLConfig
from core.dcf.aeml.models import (
    AeonExport, AeonManifest, AuditEventType, CertificateStatus,
    CognitiveParameters, EvolutionCertificate, EvolutionReadinessResult,
    ExportStatus, SnapshotDelta, TargetSystem,
)

log = logging.getLogger("aeon.aeml.export")


class ExportManager:
    def __init__(self, config: AEMLConfig):
        self._config = config
        self._lock = Lock()
        self._exports: Dict[str, AeonExport] = {}
        self._version_counter: Dict[str, int] = {}
        os.makedirs(config.exports_dir, exist_ok=True)

    def _build_filename(self, aeon_id: str, version: int) -> str:
        safe_id = aeon_id.replace(" ", "_").replace("/", "_")
        return f"{safe_id}_v{version}.aeon"

    def _compute_hash(self, data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    def create_export(
        self,
        aeon_id: str,
        readiness: EvolutionReadinessResult,
        certificate: EvolutionCertificate,
        capabilities: List[str],
        training_cycles: int,
        knowledge_size: int,
        memory_size: int,
    ) -> Optional[AeonExport]:
        if readiness.export_status != ExportStatus.AVAILABLE:
            log.warning("Export blocked for %s — status is %s", aeon_id, readiness.export_status)
            return None

        with self._lock:
            version = self._version_counter.get(aeon_id, 0) + 1
            self._version_counter[aeon_id] = version

            filename = self._build_filename(aeon_id, version)

            manifest = AeonManifest(
                aeon_id=aeon_id,
                evolution_score=readiness.evolution_score,
                compatibility=["AEON", "LLM", "ROBOT", "DIGITAL_TWIN"],
            )

            export = AeonExport(
                aeon_id=aeon_id,
                version=version,
                filename=filename,
                manifest=manifest,
                certificate=certificate,
                parameters=readiness.parameters,
                evolution_score=readiness.evolution_score,
            )

            filepath = os.path.join(self._config.exports_dir, filename)
            export.digital_signature = certificate.digital_signature
            export.filepath = filepath

            manifest.signature = export.digital_signature
            export.manifest = manifest

            aeon_bytes = self._package_aeon_file(export, capabilities, training_cycles, knowledge_size, memory_size)

            export.size_bytes = len(aeon_bytes)
            manifest.size = export.size_bytes

            aeon_bytes = self._package_aeon_file(export, capabilities, training_cycles, knowledge_size, memory_size)

            export.integrity_hash = self._compute_hash(aeon_bytes)

            with open(filepath, "wb") as f:
                f.write(aeon_bytes)

            self._exports[export.export_id] = export
            log.info("Export %s created: %s (%.1f%%)", filename, aeon_id, readiness.evolution_score)
            return export

    def _package_aeon_file(
        self,
        export: AeonExport,
        capabilities: List[str],
        training_cycles: int,
        knowledge_size: int,
        memory_size: int,
    ) -> bytes:
        buf = BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            # manifest
            zf.writestr("manifest/manifest.json", json.dumps(export.manifest.to_dict(), indent=2))

            # identity
            cert_data = export.certificate.to_full_dict() if export.certificate else {}
            zf.writestr("identity/certificate.json", json.dumps(cert_data, indent=2))
            zf.writestr("identity/public_key.txt", cert_data.get("digital_signature", ""))

            # evolution
            evo_data = {
                "aeon_id": export.aeon_id,
                "evolution_score": export.evolution_score,
                "version": export.version,
                "training_cycles": training_cycles,
                "knowledge_size": knowledge_size,
                "memory_size": memory_size,
                "capabilities": capabilities,
                "created_at": export.created_at,
                "export_id": export.export_id,
            }
            zf.writestr("evolution/evolution_state.json", json.dumps(evo_data, indent=2))
            if export.certificate:
                zf.writestr("evolution/evolution_certificate.json", json.dumps(cert_data, indent=2))

            # cognition
            if export.parameters:
                cognition = {
                    "cognitive_parameters": export.parameters.to_dict(),
                    "reasoning_model": {"type": "probabilistic", "version": "1.0"},
                    "decision_model": {"type": "multi_criteria", "version": "1.0"},
                    "personality_model": {"type": "trait_based", "dimensions": ["openness", "conscientiousness", "extraversion", "agreeableness", "neuroticism"]},
                }
                zf.writestr("cognition/reasoning_model.json", json.dumps(cognition, indent=2))

            # memory
            memory = {
                "episodic_memory": {"entries": 0, "quality": 0.0},
                "semantic_memory": {"concepts": 0, "relations": 0},
                "procedural_memory": {"routines": 0, "efficiency": 0.0},
            }
            zf.writestr("memory/episodic_memory.json", json.dumps(memory, indent=2))
            zf.writestr("memory/semantic_memory.json", json.dumps(memory, indent=2))
            zf.writestr("memory/procedural_memory.json", json.dumps(memory, indent=2))

            # knowledge
            knowledge = {
                "knowledge_graph": {"nodes": knowledge_size, "edges": 0},
                "ontology": {"version": "1.0", "concepts": []},
            }
            zf.writestr("knowledge/knowledge_graph.json", json.dumps(knowledge, indent=2))
            zf.writestr("knowledge/ontology.json", json.dumps({"version": "1.0", "concepts": []}, indent=2))

            # security
            security = {
                "hashes": {"sha256": export.integrity_hash},
                "integrity_records": [{"timestamp": export.created_at, "hash": export.integrity_hash}],
            }
            zf.writestr("security/hashes.json", json.dumps(security, indent=2))
            zf.writestr("security/integrity_records.json", json.dumps(security, indent=2))

            # metadata
            metadata = {
                "version": export.manifest.version if export.manifest else "1.0",
                "compatibility": export.manifest.compatibility if export.manifest else ["AEON"],
                "created": export.created_at,
                "format": "AEON_COGNITIVE_STATE_EXPORT",
            }
            zf.writestr("metadata/version.json", json.dumps({"version": "1.0", "aep_version": "1.0"}, indent=2))
            zf.writestr("metadata/compatibility.json", json.dumps(metadata, indent=2))

        return buf.getvalue()

    def read_export(self, export_id: str) -> Optional[AeonExport]:
        with self._lock:
            return self._exports.get(export_id)

    def read_export_by_filename(self, filename: str) -> Optional[AeonExport]:
        with self._lock:
            for exp in self._exports.values():
                if exp.filename == filename:
                    return exp
        return None

    def read_export_data(self, export_id: str) -> Optional[bytes]:
        export = self.read_export(export_id)
        if not export or not export.filepath:
            return None
        try:
            with open(export.filepath, "rb") as f:
                return f.read()
        except FileNotFoundError:
            return None

    def verify_export(self, export_id: str) -> Tuple[bool, str]:
        export = self.read_export(export_id)
        if not export:
            return False, "Export not found"
        try:
            with open(export.filepath, "rb") as f:
                data = f.read()
            actual_hash = self._compute_hash(data)
            if actual_hash != export.integrity_hash:
                return False, f"Hash mismatch: expected {export.integrity_hash[:16]}, got {actual_hash[:16]}"
            return True, "Integrity verified"
        except FileNotFoundError:
            return False, "File not found on disk"
        except Exception as e:
            return False, str(e)

    def verify_export_file(self, filepath: str) -> Tuple[bool, str, Dict[str, Any]]:
        try:
            with open(filepath, "rb") as f:
                data = f.read()
            computed_hash = self._compute_hash(data)

            metadata = {}
            with zipfile.ZipFile(filepath, "r") as zf:
                if "manifest/manifest.json" in zf.namelist():
                    metadata = json.loads(zf.read("manifest/manifest.json"))

            return True, "File is valid", {
                "hash": computed_hash,
                "size_bytes": len(data),
                "manifest": metadata,
            }
        except zipfile.BadZipFile:
            return False, "Invalid .aeon file (bad zip)", {}
        except Exception as e:
            return False, str(e), {}

    def delete_export(self, export_id: str) -> bool:
        with self._lock:
            export = self._exports.pop(export_id, None)
            if not export:
                return False
            try:
                if export.filepath and os.path.exists(export.filepath):
                    os.remove(export.filepath)
                log.info("Export %s deleted", export_id)
                return True
            except OSError as e:
                log.error("Failed to delete %s: %s", export_id, e)
                return False

    def duplicate_export(self, export_id: str) -> Optional[AeonExport]:
        export = self.read_export(export_id)
        if not export:
            return None
        try:
            with open(export.filepath, "rb") as f:
                data = f.read()
        except (FileNotFoundError, TypeError):
            return None

        from copy import deepcopy
        import uuid

        new_export = deepcopy(export)
        new_export.export_id = str(uuid.uuid4())
        new_export.filename = export.filename.replace(".aeon", f"_copy.aeon")
        new_export.filepath = os.path.join(self._config.exports_dir, new_export.filename)
        new_export.created_at = time.time()
        new_export.status = ExportStatus.AVAILABLE

        with open(new_export.filepath, "wb") as f:
            f.write(data)

        with self._lock:
            self._exports[new_export.export_id] = new_export

        return new_export

    def list_exports(self, aeon_id: Optional[str] = None) -> List[AeonExport]:
        with self._lock:
            exports = list(self._exports.values())
        if aeon_id:
            exports = [e for e in exports if e.aeon_id == aeon_id]
        return sorted(exports, key=lambda e: e.created_at, reverse=True)

    def get_export_history(self, aeon_id: str) -> List[SnapshotDelta]:
        exports = self.list_exports(aeon_id)
        deltas = []
        prev_score = 0.0
        for exp in exports:
            change = exp.evolution_score - prev_score
            growth = "growth" if change >= 0 else "decline"
            growth_desc = f"{growth}: {abs(change):.1f}%"
            deltas.append(SnapshotDelta(
                version=exp.version,
                timestamp=exp.created_at,
                evolution_score=exp.evolution_score,
                score_change=change,
                cognitive_growth=growth_desc,
                size_bytes=exp.size_bytes,
            ))
            prev_score = exp.evolution_score
        return deltas

    def get_export_count(self, aeon_id: str) -> int:
        return len(self.list_exports(aeon_id))
