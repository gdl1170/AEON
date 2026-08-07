import os
from dataclasses import dataclass, field


@dataclass
class ACCFConfig:
    enabled: bool = True
    thinking_tick_interval: float = 5.0
    telling_tick_interval: float = 15.0
    max_thinking_history: int = 5000
    max_telling_history: int = 2000
    max_event_bus_history: int = 10000
    narrative_enabled: bool = True
    narrative_language: str = "en"
    thinking_categories: set = field(default_factory=lambda: {
        "reflection", "curiosity", "hypothesis", "experiment",
        "conflict", "planning", "self_evaluation",
    })
    telling_categories: set = field(default_factory=lambda: {
        "learning", "discovery", "knowledge_update", "evolution",
        "security", "goal_completed",
    })
    notification_enabled: bool = True
    history_retention_days: int = 30
    persist_path: str = ""

    @classmethod
    def from_env(cls) -> "ACCFConfig":
        return cls(
            enabled=os.environ.get("ACCF_ENABLED", "true").lower() == "true",
            thinking_tick_interval=float(os.environ.get("ACCF_THINKING_TICK", "5.0")),
            telling_tick_interval=float(os.environ.get("ACCF_TELLING_TICK", "15.0")),
            max_thinking_history=int(os.environ.get("ACCF_MAX_THINKING", "5000")),
            max_telling_history=int(os.environ.get("ACCF_MAX_TELLING", "2000")),
            narrative_language=os.environ.get("ACCF_NARRATIVE_LANG", "en"),
            narrative_enabled=os.environ.get("ACCF_NARRATIVE_ENABLED", "true").lower() == "true",
            history_retention_days=int(os.environ.get("ACCF_RETENTION_DAYS", "30")),
            persist_path=os.environ.get("ACCF_PERSIST_PATH", ""),
        )
