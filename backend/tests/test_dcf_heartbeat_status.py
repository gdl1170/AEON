"""The DCF heartbeat records the peer status instead of raising.

``core/dcf/network_manager.py`` used ``PeerStatus`` at runtime (heartbeat
ONLINE/OFFLINE, send timeout UNREACHABLE) without importing it, so every
heartbeat raised ``NameError``. Found by ruff F821 during P3b (2026-12-05).
"""
import asyncio

import httpx

from core.dcf.config import DCFConfig
from core.dcf.models import PeerInfo, PeerStatus
from core.dcf.network_manager import NetworkManager


class _Registry:
    def __init__(self):
        self.status = []
        self.latency = []

    def update_status(self, aeon_id, status):
        self.status.append((aeon_id, status))
        return True

    def update_latency(self, aeon_id, latency):
        self.latency.append((aeon_id, latency))
        return True

    def update_connection_activity(self, *a, **k):
        return True


def _manager():
    reg = _Registry()
    return NetworkManager(DCFConfig(aeon_id="AEON-T"), reg, object()), reg


def _peer():
    return PeerInfo(aeon_id="AEON-P", hostname="p", ip_address="127.0.0.1", port=1)


def test_heartbeat_without_reply_marks_the_peer_offline(monkeypatch):
    nm, reg = _manager()

    async def no_reply(peer, message):
        return None

    monkeypatch.setattr(nm, "send_message", no_reply)
    assert asyncio.run(nm.heartbeat(_peer())) is False
    assert reg.status == [("AEON-P", PeerStatus.OFFLINE)]


def test_heartbeat_with_reply_marks_the_peer_online(monkeypatch):
    nm, reg = _manager()

    async def reply(peer, message):
        return message

    monkeypatch.setattr(nm, "send_message", reply)
    assert asyncio.run(nm.heartbeat(_peer())) is True
    assert reg.status == [("AEON-P", PeerStatus.ONLINE)]
    assert len(reg.latency) == 1


def test_send_timeout_marks_the_peer_unreachable(monkeypatch):
    nm, reg = _manager()

    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, *a, **k):
            raise httpx.TimeoutException("timeout")

    monkeypatch.setattr(httpx, "AsyncClient", lambda *a, **k: _Client())
    from core.dcf.models import MessageType
    from core.dcf.network_manager import DCMessage

    msg = DCMessage(message_type=MessageType.HEARTBEAT, source_id="AEON-T",
                    target_id="AEON-P", payload={})
    assert asyncio.run(nm.send_message(_peer(), msg)) is None
    assert ("AEON-P", PeerStatus.UNREACHABLE) in reg.status
