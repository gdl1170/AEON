from __future__ import annotations

import hashlib
import hmac
import json
import logging
import time
from typing import Any, Dict, Optional

from core.dcf.models import DCFMessage

log = logging.getLogger("aeon.dcf.security")


def generate_message_id() -> str:
    return hashlib.sha256(f"{time.time_ns()}{id({})}".encode()).hexdigest()[:16]


def sign_message(message: DCFMessage, key: str) -> str:
    payload = _message_payload(message)
    return hmac.new(
        key.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_message(message: DCFMessage, key: str) -> bool:
    expected = sign_message(message, key)
    return hmac.compare_digest(expected, message.signature)


def _message_payload(message: DCFMessage) -> str:
    parts = [
        message.message_type.value,
        message.source_id,
        message.target_id,
        message.version,
        str(message.timestamp),
    ]
    if message.correlation_id:
        parts.append(message.correlation_id)
    return "|".join(parts)


def hash_aeon_id(aeon_id: str) -> str:
    return hashlib.sha256(aeon_id.encode()).hexdigest()


def compute_artifact_hash(data: Dict[str, Any]) -> str:
    serialized = json.dumps(data, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode()).hexdigest()


def verify_artifact_integrity(data: Dict[str, Any], expected_hash: str) -> bool:
    return hmac.compare_digest(compute_artifact_hash(data), expected_hash)


def generate_api_token(aeon_id: str, secret: str) -> str:
    payload = f"{aeon_id}:{int(time.time())}"
    sig = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}:{sig}"


def verify_api_token(token: str, secret: str, max_age: float = 300.0) -> Optional[str]:
    try:
        parts = token.split(":")
        if len(parts) < 3:
            return None
        aeon_id = parts[0]
        ts = int(parts[1])
        sig = parts[2]
        if time.time() - ts > max_age:
            return None
        expected = hmac.new(
            secret.encode(), f"{aeon_id}:{ts}".encode(), hashlib.sha256
        ).hexdigest()
        return aeon_id if hmac.compare_digest(expected, sig) else None
    except (ValueError, IndexError):
        return None


def check_replay(nonce: str, seen_nonces: set, window: float = 60.0) -> bool:
    if nonce in seen_nonces:
        return False
    seen_nonces.add(nonce)
    return True
