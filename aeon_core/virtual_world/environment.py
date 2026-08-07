from __future__ import annotations
import uuid
import time
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class EnvironmentObject:
    object_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    label: str = ""
    properties: dict = field(default_factory=dict)
    state: str = "idle"


@dataclass
class EnvironmentState:
    objects: dict[str, EnvironmentObject] = field(default_factory=dict)
    rules: list[str] = field(default_factory=list)
    agents: list[str] = field(default_factory=list)
    feedback: list[str] = field(default_factory=list)


class VirtualWorld:

    def __init__(self):
        self.state = EnvironmentState()
        self.history: list[dict] = []
        self.current_time: float = 0.0

    def add_object(self, label: str, properties: dict = None) -> EnvironmentObject:
        obj = EnvironmentObject(label=label, properties=properties or {})
        self.state.objects[obj.object_id] = obj
        return obj

    def add_rule(self, rule: str):
        self.state.rules.append(rule)

    def act(self, action: str, target_id: str = "", params: dict = None) -> dict:
        params = params or {}
        result = {"action": action, "target": target_id, "success": False, "feedback": ""}

        if action == "observe" and target_id in self.state.objects:
            obj = self.state.objects[target_id]
            result["success"] = True
            result["feedback"] = f"Observed {obj.label}: {obj.properties}"
            result["observation"] = obj.properties

        elif action == "modify" and target_id in self.state.objects:
            obj = self.state.objects[target_id]
            for k, v in params.items():
                obj.properties[k] = v
            result["success"] = True
            result["feedback"] = f"Modified {obj.label}: {params}"

        elif action == "move":
            result["success"] = True
            result["feedback"] = f"Moved to {params.get('position', 'unknown')}"

        elif action == "interact":
            result["success"] = True
            result["feedback"] = f"Interacted with {params.get('target', 'environment')}"

        else:
            result["feedback"] = f"Action '{action}' failed or target not found"

        self.state.feedback.append(result["feedback"])
        self.history.append({
            "time": self.current_time,
            "action": action,
            "result": result,
        })
        self.current_time += 1.0
        return result

    def get_feedback(self) -> list[str]:
        return list(self.state.feedback)

    def reset(self):
        self.state = EnvironmentState()
        self.history = []
        self.current_time = 0.0

    def stats(self) -> dict:
        return {
            "objects": len(self.state.objects),
            "rules": len(self.state.rules),
            "actions_taken": len(self.history),
            "current_time": self.current_time,
        }
