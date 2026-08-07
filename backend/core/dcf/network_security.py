from __future__ import annotations

import ipaddress
import logging
import time
from collections import defaultdict
from threading import Lock
from typing import Dict, List, Optional, Set, Tuple

log = logging.getLogger("aeon.dcf.security")


class RateLimiter:
    def __init__(self, max_requests: int = 100, window: float = 60.0):
        self._max_requests = max_requests
        self._window = window
        self._buckets: Dict[str, List[float]] = defaultdict(list)
        self._lock = Lock()

    def check(self, key: str) -> Tuple[bool, int]:
        now = time.time()
        with self._lock:
            self._buckets[key] = [t for t in self._buckets[key] if now - t < self._window]
            count = len(self._buckets[key])
            if count >= self._max_requests:
                return False, count
            self._buckets[key].append(now)
            return True, count + 1

    def reset(self, key: str):
        with self._lock:
            self._buckets.pop(key, None)


class AccessController:
    def __init__(self, config: object):
        self._blacklist: Set[str] = set(getattr(config, "blacklist", set()))
        self._whitelist: Set[str] = set(getattr(config, "whitelist", set()))
        self._allowed_domains: Set[str] = set(getattr(config, "allowed_domains", set()))
        self._api_key = getattr(config, "api_key", "")
        self._api_key_required = getattr(config, "api_key_required", True)
        self._lock = Lock()

    def is_allowed(self, ip: str, aeon_id: str = "", api_key: str = "") -> bool:
        with self._lock:
            if self._whitelist:
                if ip in self._whitelist or aeon_id in self._whitelist:
                    return True
                return False
            if ip in self._blacklist or aeon_id in self._blacklist:
                return False
            if self._api_key_required and self._api_key:
                if api_key != self._api_key:
                    return False
        return True

    def blacklist_add(self, key: str) -> bool:
        with self._lock:
            self._blacklist.add(key)
            return True

    def blacklist_remove(self, key: str) -> bool:
        with self._lock:
            return key in self._blacklist and bool(self._blacklist.remove(key))

    def whitelist_add(self, key: str) -> bool:
        with self._lock:
            self._whitelist.add(key)
            return True

    def whitelist_remove(self, key: str) -> bool:
        with self._lock:
            return key in self._whitelist and bool(self._whitelist.remove(key))

    def get_blacklist(self) -> List[str]:
        with self._lock:
            return sorted(self._blacklist)

    def get_whitelist(self) -> List[str]:
        with self._lock:
            return sorted(self._whitelist)


class NonceManager:
    def __init__(self, max_size: int = 10000, ttl: float = 300.0):
        self._nonces: Dict[str, float] = {}
        self._max_size = max_size
        self._ttl = ttl
        self._lock = Lock()

    def check_and_store(self, nonce: str) -> bool:
        now = time.time()
        with self._lock:
            self._cleanup(now)
            if nonce in self._nonces:
                return False
            if len(self._nonces) >= self._max_size:
                oldest = min(self._nonces.keys(), key=lambda k: self._nonces[k])
                self._nonces.pop(oldest, None)
            self._nonces[nonce] = now
            return True

    def _cleanup(self, now: float):
        expired = [k for k, v in self._nonces.items() if now - v > self._ttl]
        for k in expired:
            self._nonces.pop(k, None)
