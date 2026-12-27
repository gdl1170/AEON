from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.error_handling import log_silent_error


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
        self._lock = threading.Lock()

    def register_neuron(self, neuron_id: str) -> None:
        with self._lock:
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
        with self._lock:
            self._outbox.append(msg)
            if len(self._outbox) > self._max_queue:
                self._outbox = self._outbox[-(self._max_queue // 2):]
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
        with self._lock:
            messages = list(self._inbox.get(neuron_id, []))
            self._inbox[neuron_id] = []
            self._total_received += len(messages)
            for msg in messages:
                msg.ttl -= 1
        return messages

    def subscribe(self, message_type: str, handler: Callable) -> None:
        with self._lock:
            if message_type not in self._handlers:
                self._handlers[message_type] = []
            self._handlers[message_type].append(handler)

    def process_pending(self, neuron_id: str) -> List[NeuralMessage]:
        messages = self.receive(neuron_id)
        for msg in messages:
            with self._lock:
                handlers = list(self._handlers.get(msg.message_type, []))
            for handler in handlers:
                try:
                    handler(msg)
                except Exception as exc:
                    log_silent_error("neural_message_bus", "internal", exc=exc)
        return messages

    def get_stats(self) -> Dict:
        with self._lock:
            return {
                "total_sent": self._total_sent,
                "total_received": self._total_received,
                "pending_inboxes": sum(len(v) for v in self._inbox.values()),
                "registered_neurons": len(self._inbox),
                "history_size": len(self._history),
            }

    def recent(self, limit: int = 20) -> List[NeuralMessage]:
        """Return the most recent messages (read-only copy, thread-safe)."""
        with self._lock:
            if limit <= 0:
                return []
            return list(self._history[-limit:])

    def get_neuron_inbox_size(self, neuron_id: str) -> int:
        with self._lock:
            return len(self._inbox.get(neuron_id, []))
