from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from threading import Lock
from typing import Any, Dict, List, Optional

from core.dcf.aeml.config import AEMLConfig
from core.dcf.aeml.models import (
    CertificateStatus, CognitiveParameters, EvolutionCertificate,
)

log = logging.getLogger("aeon.aeml.certificate")

try:
    from nacl.signing import SigningKey, VerifyKey
    HAS_NACL = True
except ImportError:
    HAS_NACL = False
    log.warning(
        "PyNaCl is NOT installed — Ed25519 signing is unavailable "
        "(add PyNaCl>=1.5.0 to requirements.txt; no mock fallback exists)."
    )


def crypto_health_check() -> Dict[str, Any]:
    """Health check of the cryptographic (Ed25519) signing subsystem.

    Verifies that PyNaCl is present and that a real sign/verify round-trip
    succeeds. Never writes keys to disk. Pure read-only check: the Knowledge
    Graph provenance model is intentionally untouched.
    """
    result: Dict[str, Any] = {
        "status": "ok",
        "algorithm": "ed25519",
        "pynacl_available": HAS_NACL,
        "sign_roundtrip": False,
        "error": "",
    }
    if not HAS_NACL:
        result["status"] = "error"
        result["error"] = "PyNaCl is not installed (required dependency: PyNaCl>=1.5.0)."
        return result
    try:
        sk = SigningKey.generate()
        signed = sk.sign(b"aeon:crypto-health-check")
        sk.verify_key.verify(signed.message, signed.signature)
        result["sign_roundtrip"] = True
    except Exception as exc:  # pragma: no cover - depends on runtime environment
        result["status"] = "error"
        result["error"] = f"Ed25519 roundtrip failed: {exc}"
    return result


class CertificateEngine:
    def __init__(self, config: AEMLConfig):
        self._config = config
        self._lock = Lock()
        self._signing_key: Optional[bytes] = None
        self._verify_key: Optional[bytes] = None
        self._certs: Dict[str, EvolutionCertificate] = {}
        self._init_signing()

    def _init_signing(self) -> None:
        if not HAS_NACL:
            raise RuntimeError(
                "PyNaCl is required for Ed25519 certificate signing. "
                "Install PyNaCl>=1.5.0 (see requirements.txt); the mock "
                "signing fallback has been removed."
            )
        key_path = os.path.join(self._config.certs_dir, "aeml_signing.key")
        os.makedirs(self._config.certs_dir, exist_ok=True)
        seed: Optional[bytes] = None
        if os.path.exists(key_path):
            with open(key_path, "rb") as f:
                seed = f.read()
            # Ed25519 seeds are exactly 32 bytes; discard legacy/invalid files.
            if seed is None or len(seed) != 32:
                log.warning("Ignoring invalid signing key file %s", key_path)
                seed = None
        if seed is None:
            seed = bytes(SigningKey.generate())
            with open(key_path, "wb") as f:
                f.write(seed)
        self._signing_key = seed
        sk = SigningKey(seed)
        self._verify_key = bytes(sk.verify_key)

    def _sign(self, data: bytes) -> str:
        sk = SigningKey(self._signing_key)
        signed = sk.sign(data)
        return signed.signature.hex()

    def _verify_signature(self, data: bytes, signature: str) -> bool:
        try:
            vk = VerifyKey(self._verify_key)
            vk.verify(data, bytes.fromhex(signature))
            return True
        except Exception:
            return False

    def get_public_key(self) -> str:
        if self._verify_key:
            return self._verify_key.hex()
        return ""

    def _canonical_hash_data(self, cert: EvolutionCertificate) -> bytes:
        d = cert.to_full_dict()
        d.pop("integrity_hash", None)
        d.pop("digital_signature", None)
        return json.dumps(d, sort_keys=True).encode()

    def generate_certificate(
        self,
        aeon_id: str,
        evolution_score: float,
        training_cycles: int,
        knowledge_size: int,
        memory_size: int,
        capabilities: List[str],
    ) -> EvolutionCertificate:
        with self._lock:
            cert = EvolutionCertificate(
                aeon_id=aeon_id,
                evolution_score=evolution_score,
                training_cycles=training_cycles,
                knowledge_size=knowledge_size,
                memory_size=memory_size,
                capabilities=capabilities,
                security_validation="ed25519_signed",
            )

            payload = self._canonical_hash_data(cert)
            cert.integrity_hash = hashlib.sha256(payload).hexdigest()
            cert.digital_signature = self._sign(payload)

            self._certs[cert.certificate_id] = cert
            log.info("Certificate %s generated for %s (score=%.1f)", cert.certificate_id, aeon_id, evolution_score)
            return cert

    def get_certificate(self, certificate_id: str) -> Optional[EvolutionCertificate]:
        return self._certs.get(certificate_id)

    def revoke_certificate(self, certificate_id: str) -> bool:
        with self._lock:
            cert = self._certs.get(certificate_id)
            if cert and cert.status == CertificateStatus.ACTIVE:
                cert.status = CertificateStatus.REVOKED
                log.info("Certificate %s revoked", certificate_id)
                return True
            return False

    def verify_certificate(self, certificate_id: str) -> bool:
        cert = self._certs.get(certificate_id)
        if not cert or cert.status != CertificateStatus.ACTIVE:
            return False

        data = self._canonical_hash_data(cert)
        expected_hash = hashlib.sha256(data).hexdigest()
        if expected_hash != cert.integrity_hash:
            return False
        return self._verify_signature(data, cert.digital_signature)

    def list_certificates(self) -> List[EvolutionCertificate]:
        return list(self._certs.values())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "public_key": self.get_public_key(),
            "certificates_count": len(self._certs),
            "active_certs": sum(1 for c in self._certs.values() if c.status == CertificateStatus.ACTIVE),
        }
