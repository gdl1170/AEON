from __future__ import annotations

import hashlib
import logging
import time
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple

from core.dcf.ccsf.config import CCSFConfig
from core.dcf.ccsf.models import (
    CCSFIdentity, CertificateStatus, PeerCertificate, AuditEntry, AuditEventType,
)

log = logging.getLogger("aeon.ccsf.identity")


class PKIManager:
    def __init__(self, config: CCSFConfig):
        self._config = config
        self._own_identity: Optional[CCSFIdentity] = None
        self._peer_certificates: Dict[str, PeerCertificate] = {}
        self._lock = Lock()

    def generate_identity(self, aeon_id: str) -> CCSFIdentity:
        from cryptography.hazmat.primitives.asymmetric import ed25519
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.backends import default_backend

        private_key = ed25519.Ed25519PrivateKey.generate()
        public_key = private_key.public_key()

        pub_bytes = public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        priv_bytes = private_key.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption(),
        )

        pub_hex = pub_bytes.hex()
        priv_hex = priv_bytes.hex()
        fingerprint = hashlib.sha256(pub_bytes).hexdigest()

        cert_data = self._create_self_signed_cert(aeon_id, pub_hex, priv_hex)
        identity = CCSFIdentity(
            aeon_id=aeon_id,
            public_key=pub_hex,
            private_key=priv_hex,
            certificate=cert_data,
            certificate_fingerprint=fingerprint,
        )
        with self._lock:
            self._own_identity = identity
        log.info("Identity generated for %s (fp=%s)", aeon_id, fingerprint[:12])
        return identity

    def load_identity(self, identity_data: Dict[str, Any]) -> CCSFIdentity:
        identity = CCSFIdentity(
            aeon_id=identity_data["aeon_id"],
            public_key=identity_data["public_key"],
            private_key=identity_data["private_key"],
            certificate=identity_data.get("certificate", ""),
            certificate_fingerprint=identity_data.get("certificate_fingerprint", ""),
            protocol_version=identity_data.get("protocol_version", "1.0"),
            created_at=identity_data.get("created_at", time.time()),
            last_rotation=identity_data.get("last_rotation", time.time()),
            rotation_history=identity_data.get("rotation_history", []),
        )
        with self._lock:
            self._own_identity = identity
        return identity

    def get_identity(self) -> Optional[CCSFIdentity]:
        with self._lock:
            return self._own_identity

    def rotate_keys(self) -> Optional[CCSFIdentity]:
        with self._lock:
            if not self._own_identity:
                return None
            old_identity = self._own_identity
            rotation_record = {
                "timestamp": time.time(),
                "old_fingerprint": old_identity.certificate_fingerprint,
                "old_public_key": old_identity.public_key,
            }

        new_identity = self.generate_identity(self._own_identity.aeon_id)
        with self._lock:
            new_identity.rotation_history = old_identity.rotation_history + [rotation_record]
            self._own_identity = new_identity
        log.info("Keys rotated for %s (new fp=%s)", new_identity.aeon_id, new_identity.certificate_fingerprint[:12])
        return new_identity

    def register_peer_certificate(
        self, aeon_id: str, public_key: str, certificate: str,
        issuer: str = "", expires_at: float = 0.0,
    ) -> PeerCertificate:
        fingerprint = hashlib.sha256(public_key.encode()).hexdigest()
        cert = PeerCertificate(
            aeon_id=aeon_id,
            public_key=public_key,
            certificate=certificate,
            fingerprint=fingerprint,
            issuer=issuer or aeon_id,
            status=CertificateStatus.ACTIVE,
            created_at=time.time(),
            expires_at=expires_at or (time.time() + self._config.certificate_validity_days * 86400),
            signed_by=issuer,
        )
        with self._lock:
            self._peer_certificates[fingerprint] = cert
        log.info("Peer certificate registered: %s (fp=%s)", aeon_id, fingerprint[:12])
        return cert

    def get_peer_certificate(self, fingerprint: str) -> Optional[PeerCertificate]:
        with self._lock:
            return self._peer_certificates.get(fingerprint)

    def get_peer_certificates(self, aeon_id: str) -> List[PeerCertificate]:
        with self._lock:
            return [c for c in self._peer_certificates.values() if c.aeon_id == aeon_id]

    def revoke_certificate(self, fingerprint: str, reason: str = "") -> bool:
        with self._lock:
            cert = self._peer_certificates.get(fingerprint)
            if cert:
                cert.status = CertificateStatus.REVOKED
                cert.revoked_at = time.time()
                cert.revocation_reason = reason
                log.warning("Certificate revoked: %s (%s)", fingerprint[:12], reason)
                return True
            return False

    def verify_peer_certificate(self, fingerprint: str) -> Tuple[bool, str]:
        with self._lock:
            cert = self._peer_certificates.get(fingerprint)
            if not cert:
                return False, "Certificate not found"
            if cert.status == CertificateStatus.REVOKED:
                return False, f"Certificate revoked: {cert.revocation_reason}"
            if cert.status == CertificateStatus.EXPIRED or cert.is_expired():
                cert.status = CertificateStatus.EXPIRED
                return False, "Certificate expired"
            return True, "Certificate valid"

    def get_all_certificates(self) -> List[PeerCertificate]:
        with self._lock:
            return list(self._peer_certificates.values())

    def cleanup_expired(self) -> int:
        removed = 0
        with self._lock:
            expired = [fp for fp, c in self._peer_certificates.items() if c.is_expired()]
            for fp in expired:
                self._peer_certificates[fp].status = CertificateStatus.EXPIRED
                removed += 1
        return removed

    def _create_self_signed_cert(self, aeon_id: str, pub_hex: str, priv_hex: str) -> str:
        data = f"AEON-SELF:{aeon_id}:{pub_hex}:{int(time.time())}"
        sig = hashlib.sha256(data.encode()).hexdigest()
        return f"{data}:{sig}"

    def export_state(self) -> dict:
        with self._lock:
            return {
                "identity": self._own_identity.to_secure_dict() if self._own_identity else None,
                "peer_certificates": {fp: c.to_dict() for fp, c in self._peer_certificates.items()},
            }

    def import_state(self, data: dict):
        if data.get("identity"):
            self.load_identity(data["identity"])
        for fp, cdata in data.get("peer_certificates", {}).items():
            cert = PeerCertificate(
                aeon_id=cdata["aeon_id"],
                public_key=cdata.get("public_key", ""),
                certificate=cdata.get("certificate", ""),
                fingerprint=fp,
                issuer=cdata.get("issuer", ""),
                status=CertificateStatus(cdata.get("status", "active")),
                created_at=cdata.get("created_at", time.time()),
                expires_at=cdata.get("expires_at", 0.0),
                revoked_at=cdata.get("revoked_at", 0.0),
                revocation_reason=cdata.get("revocation_reason", ""),
                signed_by=cdata.get("signed_by", ""),
            )
            with self._lock:
                self._peer_certificates[fp] = cert
