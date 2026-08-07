from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple


@dataclass
class NeuralMessage:
    message_id: str
    sender_id: str
    receiver_id: str
    message_type: str
    strength: float
    concept: str
    payload: Dict[str, Any] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    ttl: int = 3


class NeuralMessageBus:
    def __init__(self, max_queue: int = 500) -> None:
        self._inbox: Dict[str, List[NeuralMessage]] = {}
        self._outbox: List[NeuralMessage] = []
        self._history: List[NeuralMessage] = []
        self._max_queue = max_queue
        self._handlers: Dict[str, List[Callable]] = {}
        self._total_sent: int = 0
        self._total_received: int = 0

    def register_neuron(self, neuron_id: str) -> None:
        if neuron_id not in self._inbox:
            self._inbox[neuron_id] = []

    def send(self, sender: str, receiver: str, message_type: str,
             strength: float, concept: str = "",
             payload: Optional[Dict[str, Any]] = None) -> str:
        msg = NeuralMessage(
            message_id=str(uuid.uuid4())[:12],
            sender_id=sender,
            receiver_id=receiver,
            message_type=message_type,
            strength=strength,
            concept=concept,
            payload=payload or {},
        )
        self._outbox.append(msg)
        if receiver in self._inbox:
            self._inbox[receiver].append(msg)
            if len(self._inbox[receiver]) > self._max_queue:
                self._inbox[receiver] = self._inbox[receiver][-self._max_queue // 2:]
        self._history.append(msg)
        if len(self._history) > 500:
            self._history = self._history[-300:]
        self._total_sent += 1
        return msg.message_id

    def broadcast_to_connections(self, sender: str, connections: List[Tuple[str, float]],
                                  message_type: str, strength: float,
                                  concept: str = "",
                                  payload: Optional[Dict[str, Any]] = None) -> int:
        sent = 0
        for target_id, conn_weight in connections:
            if conn_weight > 0.1:
                self.send(sender, target_id, message_type,
                          strength * conn_weight, concept, payload)
                sent += 1
        return sent

    def receive(self, neuron_id: str) -> List[NeuralMessage]:
        messages = self._inbox.get(neuron_id, [])
        self._inbox[neuron_id] = []
        self._total_received += len(messages)
        for msg in messages:
            msg.ttl -= 1
        return messages

    def subscribe(self, message_type: str, handler: Callable) -> None:
        if message_type not in self._handlers:
            self._handlers[message_type] = []
        self._handlers[message_type].append(handler)

    def process_pending(self, neuron_id: str) -> List[NeuralMessage]:
        messages = self.receive(neuron_id)
        for msg in messages:
            handlers = self._handlers.get(msg.message_type, [])
            for handler in handlers:
                try:
                    handler(msg)
                except Exception:
                    pass
        return messages

    def get_stats(self) -> Dict:
        return {
            "total_sent": self._total_sent,
            "total_received": self._total_received,
            "pending_inboxes": sum(len(v) for v in self._inbox.values()),
            "registered_neurons": len(self._inbox),
            "history_size": len(self._history),
        }

    def get_neuron_inbox_size(self, neuron_id: str) -> int:
        return len(self._inbox.get(neuron_id, []))
