from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional


@dataclass
class CommunicationMessage:
    sender_id: str
    receiver_id: str
    message_type: str
    content: str
    confidence: float
    knowledge_items: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)
    message_id: str = ""
    identity_info: Dict[str, Any] = field(default_factory=dict)
    experience_tags: List[str] = field(default_factory=list)
    history_context: Dict[str, Any] = field(default_factory=dict)


class CommunicationAPI:
    def __init__(self, entity_id: str) -> None:
        self.entity_id = entity_id
        self.inbox: List[CommunicationMessage] = []
        self.outbox: List[CommunicationMessage] = []
        self.known_entities: Dict[str, Dict[str, Any]] = {}
        self.message_handlers: Dict[str, Callable] = {}
        self.total_messages_sent = 0
        self.total_messages_received = 0

    def register_handler(self, message_type: str, handler: Callable) -> None:
        self.message_handlers[message_type] = handler

    def send_message(self, receiver_id: str, message_type: str,
                     content: str, confidence: float = 1.0,
                     knowledge_items: Optional[List[str]] = None,
                     identity_info: Optional[Dict[str, Any]] = None,
                     experience_tags: Optional[List[str]] = None,
                     history_context: Optional[Dict[str, Any]] = None) -> str:
        import uuid
        msg = CommunicationMessage(
            sender_id=self.entity_id,
            receiver_id=receiver_id,
            message_type=message_type,
            content=content,
            confidence=confidence,
            knowledge_items=knowledge_items or [],
            message_id=str(uuid.uuid4())[:12],
            identity_info=identity_info or {},
            experience_tags=experience_tags or [],
            history_context=history_context or {},
        )
        self.outbox.append(msg)
        self.total_messages_sent += 1
        return msg.message_id

    def receive_message(self, message: CommunicationMessage) -> Optional[Any]:
        self.inbox.append(message)
        self.total_messages_received += 1
        if message.sender_id not in self.known_entities:
            self.known_entities[message.sender_id] = {
                "first_seen": time.time(),
                "message_count": 0,
                "last_message": time.time(),
            }
        self.known_entities[message.sender_id]["message_count"] += 1
        self.known_entities[message.sender_id]["last_message"] = time.time()

        handler = self.message_handlers.get(message.message_type)
        if handler:
            return handler(message)
        return None

    def broadcast(self, message_type: str, content: str,
                  confidence: float = 1.0) -> List[str]:
        msg_ids = []
        for eid in self.known_entities:
            mid = self.send_message(eid, message_type, content, confidence)
            msg_ids.append(mid)
        return msg_ids

    def get_outgoing_messages(self, max_count: int = 10) -> List[CommunicationMessage]:
        return self.outbox[-max_count:]

    def get_incoming_messages(self, max_count: int = 10) -> List[CommunicationMessage]:
        return self.inbox[-max_count:]

    def get_state(self) -> Dict[str, Any]:
        return {
            "entity_id": self.entity_id,
            "known_entities": {
                eid: info for eid, info in list(self.known_entities.items())[:20]
            },
            "total_messages_sent": self.total_messages_sent,
            "total_messages_received": self.total_messages_received,
            "recent_outgoing": [
                {"id": m.message_id, "type": m.message_type,
                 "receiver": m.receiver_id, "content": m.content[:80]}
                for m in self.outbox[-5:]
            ],
            "recent_incoming": [
                {"id": m.message_id, "type": m.message_type,
                 "sender": m.sender_id, "content": m.content[:80]}
                for m in self.inbox[-5:]
            ],
        }
