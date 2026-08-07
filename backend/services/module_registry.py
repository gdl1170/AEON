from __future__ import annotations

import logging
from typing import Any, Dict, List

log = logging.getLogger("aeon")


class ModuleRegistry:
    def __init__(self):
        self.modules: Dict[str, object] = {}

    def register(self, name: str, instance: object) -> None:
        self.modules[name] = instance

    def get(self, name: str) -> Any:
        return self.modules.get(name)

    def all(self) -> Dict[str, object]:
        return dict(self.modules)

    def keys(self) -> List[str]:
        return list(self.modules.keys())

    def __len__(self) -> int:
        return len(self.modules)

    def __contains__(self, name: str) -> bool:
        return name in self.modules
