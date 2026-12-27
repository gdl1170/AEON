"""Content-addressed randomness for the neural subsystem.

Why this module exists
----------------------
``CognitiveEngine`` and ``Neuron`` used to draw their numeric state from the
**process-global** NumPy legacy RNG (``np.random.randn`` / ``choice`` /
``uniform``) and ``uuid4``. Those draws were not cosmetic: a neuron's
``internal_state`` feeds ``ConfidenceEngine._compute_neuron_agreement``, which
feeds ``ConfidenceBreakdown.overall``, which becomes the answer confidence
emitted on the knowledge-reuse event and the confidence recorded for the
strategy outcome. The observable consequence was that identical canonical
state plus identical input produced **different** confidence in different
processes -- ACV5 flipped between pass and fail across runs, and
``PYTHONHASHSEED`` had no effect because it does not seed ``np.random``.

Design
------
Every draw is derived from a stable BLAKE2b digest of the draw's *context*
(embedding bytes, creation ordinal, specialization), so the same context always
yields the same stream. That removes three dependencies at once:

* the process-global RNG state (shared mutable state);
* how many draws other consumers happened to make earlier;
* the order in which unrelated consumers called into the subsystem.

When a caller has no natural context, :func:`next_ordinal` supplies a
monotonic ordinal. It is deterministic across processes for an identical call
sequence while still producing distinct values within a process, which is what
``Neuron.create()`` relies on to avoid symmetry between fresh neurons.

This module deliberately lives under ``models/`` rather than ``core/``:
``core`` already imports ``models``, so a ``models`` -> ``core`` import would
introduce an import cycle.
"""

from __future__ import annotations

import hashlib
import threading
from typing import Any

import numpy as np

_DOMAIN = b"aeon.neural.determinism.v1"

_ORDINAL_LOCK = threading.Lock()
_ORDINAL = 0


def next_ordinal() -> int:
    """Monotonic, process-independent-per-sequence ordinal.

    Deterministic for an identical sequence of calls in any process, and
    distinct within a process.
    """
    global _ORDINAL
    with _ORDINAL_LOCK:
        value = _ORDINAL
        _ORDINAL = value + 1
    return value


def seed_bytes(*parts: Any) -> bytes:
    """Stable, length-prefixed byte key for the given context parts."""
    digest = hashlib.blake2b(digest_size=16)
    digest.update(_DOMAIN)
    for part in parts:
        if isinstance(part, np.ndarray):
            payload = np.ascontiguousarray(part, dtype=np.float64).tobytes()
        elif isinstance(part, (bytes, bytearray, memoryview)):
            payload = bytes(part)
        else:
            payload = repr(part).encode("utf-8")
        digest.update(len(payload).to_bytes(8, "big"))
        digest.update(payload)
    return digest.digest()


def generator(*parts: Any) -> np.random.Generator:
    """Deterministic ``Generator`` bound to the given context parts."""
    return np.random.default_rng(int.from_bytes(seed_bytes(*parts), "big"))


def vector(size: int, *parts: Any) -> np.ndarray:
    """Deterministic standard-normal draw of the given size."""
    return generator(*parts).standard_normal(size)


def uniform(low: float, high: float, *parts: Any) -> float:
    """Deterministic uniform draw in ``[low, high)``."""
    return float(generator(*parts).uniform(low, high))
