from __future__ import annotations

import json
import logging
import os
import time
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple

from core.dcf.ccsf.config import CCSFConfig
from core.dcf.ccsf.models import AuditEntry, AuditEventType

log = logging.getLogger("aeon.ccsf.policy")


class PolicyEnforcer:
    def __init__(self, config: CCSFConfig):
        self._config = config
        self._policies: Dict[str, Dict[str, Any]] = {}
        self._lock = Lock()

    def load_policies(self, path: str = "") -> int:
        filepath = path or self._config.policies_path
        if not filepath or not os.path.exists(filepath):
            log.info("No policy file at %s, using defaults", filepath)
            self._load_defaults()
            return 0

        try:
            with open(filepath) as f:
                policies = json.load(f)
            with self._lock:
                self._policies = policies
            log.info("Loaded %d policies from %s", len(policies), filepath)
            return len(policies)
        except Exception as exc:
            log.error("Failed to load policies: %s", exc)
            self._load_defaults()
            return 0

    def _load_defaults(self):
        self._policies = {
            "identity": {
                "rotation_interval": self._config.identity_rotation_interval,
                "certificate_validity_days": self._config.certificate_validity_days,
                "max_certificates_per_peer": self._config.max_certificates_per_peer,
                "allow_web_of_trust": self._config.allow_web_of_trust,
                "require_mtls": self._config.require_mtls,
            },
            "artifact": {
                "require_signature": self._config.require_artifact_signature,
                "require_hash": self._config.require_artifact_hash,
                "max_artifact_size": 10485760,
                "allowed_versions": ["1.0"],
            },
            "trust": {
                "initial_score": self._config.trust_initial_score,
                "min_score": self._config.trust_min_score,
                "max_score": self._config.trust_max_score,
                "learning_rate": self._config.trust_learning_rate,
                "decay_factor": self._config.trust_decay_factor,
                "decay_interval": self._config.trust_decay_interval,
            },
            "sandbox": {
                "enabled": self._config.sandbox_enabled,
                "duration": self._config.sandbox_duration,
                "min_peer_validations": self._config.sandbox_min_peer_validations,
                "min_tests_passed": self._config.sandbox_min_tests_passed,
            },
            "threat": {
                "detection_enabled": self._config.threat_detection_enabled,
                "auto_quarantine": self._config.threat_auto_quarantine,
                "reputation_penalty": self._config.threat_reputation_penalty,
                "confidence_threshold": self._config.threat_confidence_threshold,
            },
            "ids": {
                "enabled": self._config.ids_enabled,
                "window_minutes": self._config.ids_window_minutes,
                "deviation_threshold": self._config.ids_deviation_threshold,
                "max_messages_per_window": self._config.ids_max_messages_per_window,
                "artifact_rate_threshold": self._config.ids_artifact_rate_threshold,
            },
            "audit": {
                "enabled": self._config.audit_enabled,
                "max_entries": self._config.audit_max_entries,
                "require_hash": self._config.audit_require_hash,
            },
            "anti_replay": {
                "window": self._config.anti_replay_window,
                "cache_size": self._config.anti_replay_cache_size,
            },
        }

    def get_policy(self, domain: str) -> Dict[str, Any]:
        with self._lock:
            return dict(self._policies.get(domain, {}))

    def check_action(self, domain: str, action: str, context: Dict[str, Any]) -> Tuple[bool, str]:
        policy = self.get_policy(domain)
        if not policy:
            return True, "no_policy"

        if domain == "identity":
            if action == "rotate":
                if context.get("keys_count", 0) >= policy.get("max_certificates_per_peer", 5):
                    return False, "max_certificates_exceeded"

        if domain == "artifact":
            if action == "verify" and policy.get("require_signature"):
                if not context.get("has_signature"):
                    return False, "signature_required"

        return True, "allowed"

    def update_policy(self, domain: str, rules: Dict[str, Any]) -> bool:
        with self._lock:
            if domain in self._policies:
                self._policies[domain].update(rules)
                return True
            return False

    def get_all_policies(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return {k: dict(v) for k, v in self._policies.items()}

    def export_state(self) -> dict:
        with self._lock:
            return {"policies": dict(self._policies)}

    def import_state(self, data: dict):
        with self._lock:
            self._policies.update(data.get("policies", {}))
