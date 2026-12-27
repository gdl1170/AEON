from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx

from core.dcf.config import DCFConfig
from core.dcf.models import CognitiveArtifact, MessageType, PeerInfo, PeerStatus
from core.dcf.security import sign_message, verify_message
from core.error_handling import log_silent_error

log = logging.getLogger("aeon.dcf.network")


class NetworkManager:
    def __init__(self, config: DCFConfig, registry: object, trust_engine: object):
        self._config = config
        self._registry = registry
        self._trust = trust_engine
        self._own_id = config.aeon_id
        self._http_client: Optional[httpx.AsyncClient] = None
        self._ws_connections: Dict[str, Any] = {}
        self._pending_responses: Dict[str, asyncio.Future] = {}
        self._message_handlers: Dict[str, List[Callable]] = {}
        self._on_message: List[Callable] = []
        self._artifact_receiver: Optional[Callable] = None
        self._artifact_provider: Optional[Callable] = None
        self._running = False

        self._stats = {"sent": 0, "received": 0, "errors": 0, "bytes_sent": 0, "bytes_received": 0}

    async def _ensure_client(self) -> httpx.AsyncClient:
        if self._http_client is None:
            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(
                    connect=self._config.message_timeout,
                    read=self._config.message_timeout * 2,
                    write=self._config.message_timeout,
                    pool=self._config.message_timeout,
                ),
                verify=self._config.tls_cert_path if self._config.tls_enabled else False,
            )
        return self._http_client

    async def start(self):
        await self._ensure_client()
        self._running = True
        log.info("NetworkManager started")

    async def stop(self):
        self._running = False
        if self._http_client:
            await self._http_client.aclose()
        for ws in self._ws_connections.values():
            try:
                await ws.aclose()
            except Exception as exc:
                log_silent_error("network_manager", "internal", exc=exc)
        self._ws_connections.clear()
        log.info("NetworkManager stopped")

    async def send_message(self, peer: PeerInfo, message: DCMessage) -> Optional[DCMessage]:
        if self._config.signing_enabled:
            message.signature = sign_message(message, self._config.signing_key)

        url = self._peer_url(peer)
        try:
            client = await self._ensure_client()
            response = await client.post(
                f"{url}/dcf/message",
                content=message.to_json(),
                headers={"Content-Type": "application/json"},
            )
            response.raise_for_status()
            data = response.json()
            self._stats["sent"] += 1
            self._stats["bytes_sent"] += len(message.to_json())
            self._registry.update_connection_activity(
                peer.aeon_id, sent=1, bytes_s=len(message.to_json())
            )
            if data:
                reply = DCMessage.from_dict(data)
                if self._config.signing_enabled and not verify_message(reply, self._config.signing_key):
                    log.warning("Invalid signature from %s", peer.aeon_id)
                    return None
                return reply
            return None
        except httpx.TimeoutException:
            log.warning("Timeout sending to %s", peer.aeon_id)
            self._stats["errors"] += 1
            self._registry.update_status(peer.aeon_id, PeerStatus.UNREACHABLE)
            return None
        except httpx.HTTPError as exc:
            log.warning("HTTP error sending to %s: %s", peer.aeon_id, exc)
            self._stats["errors"] += 1
            return None

    async def send_artifact(self, peer: PeerInfo, artifact: CognitiveArtifact) -> bool:
        message = DCMessage(
            message_type=MessageType.ARTIFACT_SHARE,
            source_id=self._own_id,
            target_id=peer.aeon_id,
            artifacts=[artifact],
            payload={"artifact_type": artifact.artifact_type.value, "artifact_id": artifact.artifact_id},
        )
        response = await self.send_message(peer, message)
        if response and response.message_type == MessageType.ARTIFACT_ACK:
            return True
        return False

    async def broadcast_artifact(self, peers: List[PeerInfo], artifact: CognitiveArtifact) -> Tuple[int, int]:
        success = 0
        failed = 0
        for peer in peers:
            if await self.send_artifact(peer, artifact):
                success += 1
            else:
                failed += 1
        return success, failed

    async def request_artifacts(
        self, peer: PeerInfo, artifact_types: Optional[List[str]] = None, domain: Optional[str] = None
    ) -> List[CognitiveArtifact]:
        message = DCMessage(
            message_type=MessageType.ARTIFACT_REQUEST,
            source_id=self._own_id,
            target_id=peer.aeon_id,
            payload={
                "artifact_types": artifact_types or [],
                "domain": domain or "",
                "limit": 100,
            },
        )
        response = await self.send_message(peer, message)
        if response:
            return response.artifacts
        return []

    def on_message(self, handler: Callable):
        self._on_message.append(handler)

    def set_artifact_receiver(self, receiver: Callable):
        self._artifact_receiver = receiver

    def set_artifact_provider(self, provider: Callable):
        self._artifact_provider = provider

    def _process_message(self, message: DCMessage) -> Optional[DCMessage]:
        """Core inbound processing: stats, signature verification and reply
        generation. Does NOT dispatch ``_on_message`` handlers (those are
        invoked by ``handle_received_message``); handler-callers must use
        this directly to avoid self-recursion."""
        self._stats["received"] += 1
        self._stats["bytes_received"] += len(message.to_json())

        if self._config.signing_enabled and message.signature:
            if not verify_message(message, self._config.signing_key):
                log.warning("Invalid message signature from %s", message.source_id)
                self._stats["errors"] += 1
                return DCMessage(
                    message_type=MessageType.ERROR,
                    source_id=self._own_id,
                    target_id=message.source_id,
                    payload={"error": "invalid_signature"},
                    correlation_id=message.message_id,
                )

        if message.message_type == MessageType.HEARTBEAT:
            return DCMessage(
                message_type=MessageType.HEARTBEAT_RESPONSE,
                source_id=self._own_id,
                target_id=message.source_id,
                payload={"status": "ok", "timestamp": time.time()},
                correlation_id=message.message_id,
            )

        if message.message_type == MessageType.ARTIFACT_SHARE:
            if self._artifact_receiver:
                for artifact in message.artifacts:
                    try:
                        self._artifact_receiver(artifact)
                    except Exception:
                        log.warning("Artifact receiver error for %s", getattr(artifact, "artifact_id", "?"),
                                    exc_info=True)
            return DCMessage(
                message_type=MessageType.ARTIFACT_ACK,
                source_id=self._own_id,
                target_id=message.source_id,
                correlation_id=message.message_id,
                payload={"artifact_id": message.payload.get("artifact_id", "")},
            )

        if message.message_type == MessageType.ARTIFACT_REQUEST:
            artifacts = []
            if self._artifact_provider:
                try:
                    artifacts = self._artifact_provider(message.payload)
                except Exception:
                    log.warning("Artifact provider error", exc_info=True)
            return DCMessage(
                message_type=MessageType.ARTIFACT_RESPONSE,
                source_id=self._own_id,
                target_id=message.source_id,
                artifacts=artifacts,
                correlation_id=message.message_id,
                payload={"count": len(artifacts)},
            )

        if message.message_type == MessageType.DISCOVERY_REQUEST:
            return DCMessage(
                message_type=MessageType.DISCOVERY_RESPONSE,
                source_id=self._own_id,
                target_id=message.source_id,
                payload={
                    "aeon_id": self._own_id,
                    "version": self._config.to_dict(),
                },
                correlation_id=message.message_id,
            )

        return None

    def handle_received_message(self, message: DCMessage) -> Optional[DCMessage]:
        reply = self._process_message(message)

        for handler in self._on_message:
            try:
                handler(message)
            except Exception:
                log.warning("Message handler error", exc_info=True)

        return reply

    async def heartbeat(self, peer: PeerInfo) -> bool:
        message = DCMessage(
            message_type=MessageType.HEARTBEAT,
            source_id=self._own_id,
            target_id=peer.aeon_id,
            payload={"timestamp": time.time()},
        )
        start = time.time()
        response = await self.send_message(peer, message)
        elapsed = time.time() - start
        if response:
            self._registry.update_latency(peer.aeon_id, elapsed)
            self._registry.update_status(peer.aeon_id, PeerStatus.ONLINE)
            return True
        self._registry.update_status(peer.aeon_id, PeerStatus.OFFLINE)
        return False

    def _peer_url(self, peer: PeerInfo) -> str:
        protocol = "https" if self._config.tls_enabled else "http"
        return f"{protocol}://{peer.ip_address}:{peer.port}"

    def get_statistics(self) -> dict:
        return dict(self._stats)


class DCMessage:
    def __init__(
        self,
        message_type: MessageType,
        source_id: str = "",
        target_id: str = "",
        payload: Optional[Dict[str, Any]] = None,
        artifacts: Optional[List[CognitiveArtifact]] = None,
        correlation_id: Optional[str] = None,
        reply_to: Optional[str] = None,
    ):
        self.message_id = str(uuid.uuid4())
        self.message_type = message_type
        self.source_id = source_id
        self.target_id = target_id
        self.version = "1.0"
        self.timestamp = time.time()
        self.payload = payload or {}
        self.artifacts = artifacts or []
        self.signature = ""
        self.ttl = 60
        self.correlation_id = correlation_id
        self.reply_to = reply_to

    def to_dict(self) -> Dict[str, Any]:
        return {
            "message_id": self.message_id,
            "message_type": self.message_type.value,
            "source_id": self.source_id,
            "target_id": self.target_id,
            "version": self.version,
            "timestamp": self.timestamp,
            "payload": self.payload,
            "artifacts": [a.to_dict() for a in self.artifacts],
            "signature": self.signature,
            "ttl": self.ttl,
            "correlation_id": self.correlation_id,
            "reply_to": self.reply_to,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), default=str)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> DCMessage:
        msg = cls(
            message_type=MessageType(data.get("message_type", "dcf.heartbeat")),
            source_id=data.get("source_id", ""),
            target_id=data.get("target_id", ""),
            payload=data.get("payload"),
            artifacts=[CognitiveArtifact.from_dict(a) for a in data.get("artifacts", [])],
            correlation_id=data.get("correlation_id"),
            reply_to=data.get("reply_to"),
        )
        msg.message_id = data.get("message_id", msg.message_id)
        msg.version = data.get("version", "1.0")
        msg.timestamp = data.get("timestamp", msg.timestamp)
        msg.signature = data.get("signature", "")
        msg.ttl = data.get("ttl", 60)
        return msg
