from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np

from models.state import TimeData


class TimeEngine:
    def __init__(self) -> None:
        self.tracked_items: Dict[str, TimeData] = {}
        self.global_time: float = time.time()
        self.time_step: float = 0.0

    def register(self, item_id: str, decay_lambda: float = 0.01) -> TimeData:
        td = TimeData(birth=time.time(), decay_lambda=decay_lambda)
        self.tracked_items[item_id] = td
        return td

    def access(self, item_id: str) -> None:
        td = self.tracked_items.get(item_id)
        if td:
            td.record_access()

    def get_value(self, item_id: str, at_time: Optional[float] = None) -> float:
        td = self.tracked_items.get(item_id)
        if not td:
            return 0.0
        t = at_time if at_time is not None else time.time()
        return td.value_at(t)

    def decay_knowledge(self, item_ids: List[str],
                         current_values: Dict[str, float],
                         threshold: float = 0.1) -> Dict[str, float]:
        now = time.time()
        updated = {}
        for iid in item_ids:
            td = self.tracked_items.get(iid)
            if not td:
                updated[iid] = current_values.get(iid, 0.0)
                continue
            if td.access_frequency > 0.5:
                factor = 1.0 + 0.1 * td.access_frequency
            else:
                factor = td.value_at(now)
            new_val = current_values.get(iid, 0.0) * factor
            if new_val < threshold:
                new_val = 0.0
            updated[iid] = new_val
        return updated

    def get_temporal_context(self, lookback: float = 3600.0) -> Dict[str, Any]:
        now = time.time()
        recent = {iid: td for iid, td in self.tracked_items.items()
                  if now - td.last_access < lookback}
        active = {iid: td for iid, td in self.tracked_items.items()
                  if td.access_frequency > 0.1}
        return {
            "total_tracked": len(self.tracked_items),
            "recent_count": len(recent),
            "active_count": len(active),
            "global_time": now,
        }

    def record_time_step(self, delta: float) -> None:
        self.global_time += delta
        self.time_step += delta

    def get_state(self) -> Dict[str, Any]:
        if not self.tracked_items:
            return {
                "total_tracked": 0,
                "active_count": 0,
                "global_time": time.time(),
            }
        freqs = [td.access_frequency for td in self.tracked_items.values()]
        avg_freq = float(np.mean(freqs)) if freqs else 0.0
        ages = [time.time() - td.birth for td in self.tracked_items.values()]
        avg_age = float(np.mean(ages)) if ages else 0.0
        return {
            "total_tracked": len(self.tracked_items),
            "active_count": sum(1 for td in self.tracked_items.values() if td.access_frequency > 0.1),
            "average_frequency": round(avg_freq, 4),
            "average_age_seconds": round(avg_age, 1),
            "global_time": time.time(),
        }
