"""Real answer-pipeline stages, published on the event bus as they happen.

Event ``answer.stage``, payload ``{qid, stage, status, order, detail}``, reaches
the frontend through SSE ``/api/v1/stream/cognitive``. ``qid`` is the FNV-1a
32-bit hex of the stripped question, so a client can match its own question
without the text ever being published. ``detail`` carries counts only.

A stage the pipeline passed without running is published as ``skipped`` when the
next one starts: the sequence is always complete and always in order. Publishing
can never break or change an answer.
"""
from __future__ import annotations

import threading
from typing import Any

from core.error_handling import log_silent_error

EVENT_TYPE = "answer.stage"
STAGES = ("comprensione", "retrieval", "multihop", "verifica", "confidenza", "composizione")
DONE = "done"
SKIPPED = "skipped"


def question_id(question: str) -> str:
    """FNV-1a 32-bit hex of ``question.strip()`` encoded as UTF-8."""
    value = 0x811C9DC5
    for byte in str(question or "").strip().encode("utf-8"):
        value = ((value ^ byte) * 0x01000193) & 0xFFFFFFFF
    return f"{value:08x}"


class StageEmitter:
    """Publishes each stage of one question once, in order."""

    def __init__(self, event_bus: Any, question: str) -> None:
        self._bus = event_bus
        self._qid = question_id(question)
        self._next = 0
        #: ``(stage, status)`` of every stage published for this question, in order.
        self.trail: list = []

    def emit(self, stage: str, status: str = DONE, detail: str = "") -> None:
        if stage not in STAGES:
            return
        index = STAGES.index(stage)
        if index < self._next:
            return
        for position in range(self._next, index):
            self._publish(position, SKIPPED, "")
        self._publish(index, status, detail)
        self._next = index + 1

    def _publish(self, index: int, status: str, detail: str) -> None:
        self.trail.append((STAGES[index], status))
        if self._bus is None:
            return
        try:
            self._bus.publish(
                EVENT_TYPE,
                {
                    "qid": self._qid,
                    "stage": STAGES[index],
                    "status": status,
                    "order": index + 1,
                    "detail": str(detail or ""),
                },
                source="cognitive_router",
            )
        except Exception as exc:
            log_silent_error("answer_stage_events", "publish", exc=exc)


class StageContext:
    """The emitter of the question this thread is processing.

    The router is one object serving concurrent requests, so the emitter cannot
    live on it. Outside ``process`` there is no emitter and ``emit`` does nothing.
    """

    def __init__(self) -> None:
        self._local = threading.local()

    def begin(self, event_bus: Any, question: str) -> None:
        self._local.emitter = StageEmitter(event_bus, question)

    def emit(self, stage: str, status: str = DONE, detail: str = "") -> None:
        emitter = getattr(self._local, "emitter", None)
        if emitter is not None:
            emitter.emit(stage, status, detail)

    def trail(self) -> list:
        """The stages this thread's question passed, as ``(stage, status)``."""
        emitter = getattr(self._local, "emitter", None)
        return list(emitter.trail) if emitter is not None else []
