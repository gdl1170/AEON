from __future__ import annotations

import json
import logging
import os
import time
from typing import Any, Dict, List, Optional

from core.dcf.models import PeerInfo, TrustRecord

log = logging.getLogger("aeon.dcf.persistence")


def save_peer_registry(peers: List[PeerInfo], filepath: str) -> bool:
    try:
        data = {
            "version": 1,
            "saved_at": time.time(),
            "peers": [p.to_dict() for p in peers],
        }
        _atomic_write(filepath, data)
        return True
    except Exception as exc:
        log.warning("Failed to save peer registry: %s", exc)
        return False


def load_peer_registry(filepath: str) -> List[PeerInfo]:
    data = _atomic_read(filepath)
    if not data:
        return []
    try:
        return [PeerInfo.from_dict(p) for p in data.get("peers", [])]
    except Exception as exc:
        log.warning("Failed to load peer registry: %s", exc)
        return []


def save_trust_data(trust_records: Dict[str, TrustRecord], filepath: str) -> bool:
    try:
        data = {
            "version": 1,
            "saved_at": time.time(),
            "trust": {pid: r.to_dict() for pid, r in trust_records.items()},
        }
        _atomic_write(filepath, data)
        return True
    except Exception as exc:
        log.warning("Failed to save trust data: %s", exc)
        return False


def load_trust_data(filepath: str) -> Dict[str, TrustRecord]:
    data = _atomic_read(filepath)
    if not data:
        return {}
    try:
        return {
            pid: TrustRecord(**tdata)
            for pid, tdata in data.get("trust", {}).items()
        }
    except Exception as exc:
        log.warning("Failed to load trust data: %s", exc)
        return {}


def save_artifact_history(artifacts: List[dict], filepath: str) -> bool:
    try:
        data = {
            "version": 1,
            "saved_at": time.time(),
            "artifacts": artifacts[-1000:],
        }
        _atomic_write(filepath, data)
        return True
    except Exception as exc:
        log.warning("Failed to save artifact history: %s", exc)
        return False


def load_artifact_history(filepath: str) -> List[dict]:
    data = _atomic_read(filepath)
    if not data:
        return []
    return data.get("artifacts", [])


def save_network_events(events: List[dict], filepath: str) -> bool:
    try:
        data = {
            "version": 1,
            "saved_at": time.time(),
            "events": events[-5000:],
        }
        _atomic_write(filepath, data)
        return True
    except Exception as exc:
        log.warning("Failed to save network events: %s", exc)
        return False


def load_network_events(filepath: str) -> List[dict]:
    data = _atomic_read(filepath)
    if not data:
        return []
    return data.get("events", [])


def save_dcf_statistics(stats: dict, filepath: str) -> bool:
    try:
        data = {
            "version": 1,
            "saved_at": time.time(),
            "statistics": stats,
        }
        _atomic_write(filepath, data)
        return True
    except Exception as exc:
        log.warning("Failed to save DCF statistics: %s", exc)
        return False


def _atomic_write(filepath: str, data: dict):
    tmp_path = filepath + ".tmp"
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(tmp_path, "w") as f:
        json.dump(data, f, indent=2, default=str)
    os.replace(tmp_path, filepath)


def _atomic_read(filepath: str) -> Optional[dict]:
    if not os.path.exists(filepath):
        return None
    try:
        with open(filepath) as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        log.warning("Failed to read %s: %s", filepath, exc)
        return None
