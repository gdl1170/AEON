from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Protocol

from core.error_handling import log_silent_error


class CognitivePlugin(Protocol):
    name: str
    version: str
    description: str

    def initialize(self, context: Dict[str, Any]) -> None: ...
    def process(self, input_data: Dict[str, Any]) -> Dict[str, Any]: ...
    def get_state(self) -> Dict[str, Any]: ...
    def shutdown(self) -> None: ...


class PluginRegistry:
    def __init__(self) -> None:
        self._plugins: Dict[str, CognitivePlugin] = {}
        self._hooks: Dict[str, List[Callable]] = {}
        self._enabled_plugins: List[str] = []
        self._plugin_metadata: Dict[str, Dict[str, Any]] = {}

    def register(self, plugin: CognitivePlugin) -> bool:
        if plugin.name in self._plugins:
            return False
        self._plugins[plugin.name] = plugin
        self._plugin_metadata[plugin.name] = {
            "version": plugin.version,
            "description": plugin.description,
            "registered_at": __import__("time").time(),
            "enabled": False,
        }
        return True

    def enable(self, plugin_name: str) -> bool:
        if plugin_name not in self._plugins:
            return False
        if plugin_name not in self._enabled_plugins:
            self._plugins[plugin_name].initialize({})
            self._enabled_plugins.append(plugin_name)
            self._plugin_metadata[plugin_name]["enabled"] = True
        return True

    def disable(self, plugin_name: str) -> bool:
        if plugin_name in self._enabled_plugins:
            try:
                self._plugins[plugin_name].shutdown()
            except Exception as exc:
                log_silent_error("plugin_registry", "internal", exc=exc)
            self._enabled_plugins.remove(plugin_name)
            self._plugin_metadata[plugin_name]["enabled"] = False
            return True
        return False

    def register_hook(self, hook_name: str, callback: Callable) -> None:
        if hook_name not in self._hooks:
            self._hooks[hook_name] = []
        self._hooks[hook_name].append(callback)

    def trigger_hook(self, hook_name: str, **kwargs) -> List[Any]:
        results = []
        for callback in self._hooks.get(hook_name, []):
            try:
                result = callback(**kwargs)
                results.append(result)
            except Exception as exc:
                log_silent_error("plugin_registry", "internal", exc=exc)
        return results

    def get_plugin(self, name: str) -> Optional[CognitivePlugin]:
        return self._plugins.get(name)

    def process_all(self, input_data: Dict[str, Any]) -> Dict[str, Any]:
        result = dict(input_data)
        for plugin_name in self._enabled_plugins:
            try:
                plugin = self._plugins[plugin_name]
                plugin_result = plugin.process(result)
                result.update(plugin_result)
            except Exception as exc:
                log_silent_error("plugin_registry", "internal", exc=exc)
        return result

    def get_state(self) -> Dict[str, Any]:
        plugins_info = {}
        for name, meta in self._plugin_metadata.items():
            state = {}
            if name in self._enabled_plugins:
                try:
                    state = self._plugins[name].get_state()
                except Exception:
                    state = {}
            plugins_info[name] = {**meta, "state": state}

        return {
            "total_plugins": len(self._plugins),
            "enabled_count": len(self._enabled_plugins),
            "enabled_plugins": self._enabled_plugins,
            "available_plugins": list(self._plugins.keys()),
            "hooks": {
                name: len(callbacks) for name, callbacks in self._hooks.items()
            },
            "plugins": plugins_info,
        }
