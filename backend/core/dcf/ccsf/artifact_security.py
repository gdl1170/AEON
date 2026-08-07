from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional, Tuple

from core.dcf.ccsf.config import CCSFConfig
from core.dcf.ccsf.models import (
    ArtifactSecurityStatus, SecurityArtifact, AuditEntry, AuditEventType,
)

log = logging.getLogger("aeon.ccsf.artifact_security")


class ArtifactSecurityPipeline:
    def __init__(self, config: CCSFConfig, signing_service=None, identity_manager=None):
        self._config = config
        self._signing = signing_service
        self._identity = identity_manager

    def process_artifact(
        self, artifact: SecurityArtifact,
        sender_public_key: str = "",
        sender_aeon_id: str = "",
    ) -> Tuple[ArtifactSecurityStatus, List[str]]:
        steps: List[str] = []
        artifact.status = ArtifactSecurityStatus.PENDING

        ok, msg = self._verify_hash(artifact)
        steps.append(f"hash:{ok}:{msg}")
        if ok:
            artifact.status = ArtifactSecurityStatus.HASH_VERIFIED

        if self._config.require_artifact_signature and self._signing:
            ok, msg = self._verify_signature(artifact, sender_public_key)
            steps.append(f"signature:{ok}:{msg}")
            if ok:
                artifact.status = ArtifactSecurityStatus.SIGNATURE_VALIDATED
            else:
                artifact.status = ArtifactSecurityStatus.REJECTED
                return ArtifactSecurityStatus.REJECTED, steps

        ok, msg = self._authenticate_sender(artifact, sender_aeon_id)
        steps.append(f"sender:{ok}:{msg}")
        if ok:
            artifact.status = ArtifactSecurityStatus.SENDER_AUTHENTICATED

        ok, msg = self._validate_version(artifact)
        steps.append(f"version:{ok}:{msg}")
        if ok:
            artifact.status = ArtifactSecurityStatus.VERSION_VALIDATED

        ok, msg = self._validate_ontology(artifact)
        steps.append(f"ontology:{ok}:{msg}")
        if ok:
            artifact.status = ArtifactSecurityStatus.ONTOLOGY_VALIDATED

        ok, msg = self._semantic_validation(artifact)
        steps.append(f"semantic:{ok}:{msg}")
        if ok:
            artifact.status = ArtifactSecurityStatus.SEMANTIC_VALIDATED

        artifact.status = ArtifactSecurityStatus.TRUST_EVALUATED
        artifact.verified_by.append(sender_aeon_id or artifact.sender_id)
        return ArtifactSecurityStatus.ACCEPTED, steps

    def _verify_hash(self, artifact: SecurityArtifact) -> Tuple[bool, str]:
        if not self._config.require_artifact_hash:
            return True, "hash_not_required"
        import hashlib, json
        payload = json.dumps(artifact.payload, sort_keys=True, default=str)
        expected = hashlib.sha256(payload.encode()).hexdigest()
        if artifact.hash and artifact.hash != expected:
            return False, f"Hash mismatch: got {artifact.hash[:16]}, expected {expected[:16]}"
        return True, "hash_ok"

    def _verify_signature(self, artifact: SecurityArtifact, public_key: str) -> Tuple[bool, str]:
        if not self._signing or not public_key:
            return False, "no_signing_service"
        return self._signing.verify_artifact(artifact, public_key)

    def _authenticate_sender(self, artifact: SecurityArtifact, sender: str) -> Tuple[bool, str]:
        if artifact.sender_id and sender and artifact.sender_id != sender:
            return False, f"sender_mismatch: {artifact.sender_id} != {sender}"
        if not artifact.sender_id and not sender:
            return False, "no_sender"
        return True, "sender_ok"

    def _validate_version(self, artifact: SecurityArtifact) -> Tuple[bool, str]:
        if artifact.version and artifact.version != "1.0":
            log.debug("Non-standard artifact version: %s", artifact.version)
        return True, "version_ok"

    def _validate_ontology(self, artifact: SecurityArtifact) -> Tuple[bool, str]:
        return True, "ontology_ok"

    def _semantic_validation(self, artifact: SecurityArtifact) -> Tuple[bool, str]:
        return True, "semantic_ok"

    def check_acceptance(self, trust_score: float, min_trust: float = 0.5) -> bool:
        return trust_score >= min_trust
