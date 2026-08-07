from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
import uuid
from typing import Any, Dict, Optional, Tuple

from core.dcf.ccsf.config import CCSFConfig
from core.dcf.ccsf.models import SecurityArtifact, AuditEntry, AuditEventType

log = logging.getLogger("aeon.ccsf.signing")


class SigningService:
    def __init__(self, config: CCSFConfig, identity_manager=None):
        self._config = config
        self._identity = identity_manager

    def sign_artifact(self, artifact: SecurityArtifact, private_key_hex: str) -> SecurityArtifact:
        payload = self._canonicalize(artifact)
        artifact.hash = hashlib.sha256(payload.encode()).hexdigest()
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from cryptography.hazmat.primitives import serialization

        priv_bytes = bytes.fromhex(private_key_hex)
        private_key = Ed25519PrivateKey.from_private_bytes(priv_bytes)
        sig = private_key.sign(payload.encode())
        artifact.signature = sig.hex()
        return artifact

    def verify_artifact(self, artifact: SecurityArtifact, public_key_hex: str) -> Tuple[bool, str]:
        payload = self._canonicalize(artifact)
        expected_hash = hashlib.sha256(payload.encode()).hexdigest()
        if artifact.hash and artifact.hash != expected_hash:
            return False, "Hash mismatch"

        if not artifact.signature:
            return False, "Missing signature"

        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature

        try:
            pub_bytes = bytes.fromhex(public_key_hex)
            public_key = Ed25519PublicKey.from_public_bytes(pub_bytes)
            public_key.verify(bytes.fromhex(artifact.signature), payload.encode())
            return True, "Signature valid"
        except InvalidSignature:
            return False, "Invalid signature"
        except Exception as exc:
            return False, f"Verification error: {exc}"

    def sign_data(self, data: Dict[str, Any], private_key_hex: str) -> Tuple[str, str]:
        canonical = json.dumps(data, sort_keys=True, default=str)
        content_hash = hashlib.sha256(canonical.encode()).hexdigest()
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

        priv_bytes = bytes.fromhex(private_key_hex)
        private_key = Ed25519PrivateKey.from_private_bytes(priv_bytes)
        sig = private_key.sign(canonical.encode())
        return content_hash, sig.hex()

    def verify_data(self, data: Dict[str, Any], signature_hex: str, public_key_hex: str) -> bool:
        canonical = json.dumps(data, sort_keys=True, default=str)
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from cryptography.exceptions import InvalidSignature

        try:
            pub_bytes = bytes.fromhex(public_key_hex)
            public_key = Ed25519PublicKey.from_public_bytes(pub_bytes)
            public_key.verify(bytes.fromhex(signature_hex), canonical.encode())
            return True
        except (InvalidSignature, Exception):
            return False

    def create_signed_artifact(self, sender_id: str, payload: Dict[str, Any], private_key_hex: str) -> SecurityArtifact:
        artifact = SecurityArtifact(
            sender_id=sender_id,
            nonce=str(uuid.uuid4()),
            confidence_score=payload.get("confidence", 0.5),
            payload=payload,
        )
        self.sign_artifact(artifact, private_key_hex)
        return artifact

    def _canonicalize(self, artifact: SecurityArtifact) -> str:
        parts = [
            artifact.artifact_id,
            artifact.sender_id,
            str(artifact.timestamp),
            artifact.version,
            artifact.nonce,
            json.dumps(artifact.payload, sort_keys=True, default=str),
        ]
        return "|".join(parts)


def hash_data(data: Dict[str, Any]) -> str:
    canonical = json.dumps(data, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()
