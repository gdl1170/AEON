from __future__ import annotations

import math
from typing import Any


def safe_confidence(value: Any, default: float = 0.0) -> float:
    """Safely coerce a value to a confidence float in [0.0, 1.0].

    Returns `default` when value is None, NaN, inf, or otherwise invalid.
    """
    if value is None:
        return default
    try:
        v = float(value)
    except (ValueError, TypeError):
        return default
    if math.isnan(v) or math.isinf(v):
        return default
    return max(0.0, min(1.0, v))
