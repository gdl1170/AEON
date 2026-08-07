from __future__ import annotations

import logging
import time
from collections import OrderedDict
from threading import Lock
from typing import Optional, Set, Tuple

from core.dcf.ccsf.config import CCSFConfig

log = logging.getLogger("aeon.ccsf.anti_replay")


class AntiReplayProtection:
    def __init__(self, config: CCSFConfig):
        self._config = config
        self._window = config.anti_replay_window
        self._max_size = config.anti_replay_cache_size
        self._seen_nonces: OrderedDict[str, float] = OrderedDict()
        self._seen_message_ids: OrderedDict[str, float] = OrderedDict()
        self._lock = Lock()

    def check_message(
        self, message_id: str, nonce: str, timestamp: float,
        sender_id: str, expiration_time: Optional[float] = None,
    ) -> Tuple[bool, str]:
        now = time.time()

        if expiration_time and now > expiration_time:
            return False, "Message expired"

        if abs(now - timestamp) > self._window:
            return False, f"Timestamp outside window ({self._window}s)"

        with self._lock:
            self._evict_expired()

            if message_id in self._seen_message_ids:
                return False, "Duplicate message_id"

            if nonce in self._seen_nonces:
                return False, "Duplicate nonce"

            self._seen_message_ids[message_id] = now
            self._seen_nonces[nonce] = now

            if len(self._seen_message_ids) > self._max_size:
                self._seen_message_ids.popitem(last=False)
            if len(self._seen_nonces) > self._max_size:
                self._seen_nonces.popitem(last=False)

        return True, "Message accepted"

    def check_artifact(self, nonce: str, message_id: str) -> Tuple[bool, str]:
        if not nonce:
            return False, "Missing nonce"
        if not message_id:
            return False, "Missing message_id"
        return self.check_message(message_id, nonce, time.time(), "", None)

    def _evict_expired(self):
        now = time.time()
        cutoff = now - self._window * 2
        while self._seen_message_ids and next(iter(self._seen_message_ids.values())) < cutoff:
            self._seen_message_ids.popitem(last=False)
        while self._seen_nonces and next(iter(self._seen_nonces.values())) < cutoff:
            self._seen_nonces.popitem(last=False)

    def clear(self):
        with self._lock:
            self._seen_nonces.clear()
            self._seen_message_ids.clear()

    def get_statistics(self) -> dict:
        with self._lock:
            return {
                "cache_size": len(self._seen_message_ids),
                "max_size": self._max_size,
                "window_seconds": self._window,
            }
