"""Explicit contract for the aeon_core dependency surface (S8).

backend/core consumes a tiny, fixed slice of the aeon_core package
(import-engine + ethics + the formal-protocol runtime). This module pins exactly that surface so a
divergence in the OTHER source tree fails a regression test loudly instead of
silently drifting — the dual-source hazard flagged in the component review.

No runtime path is changed: the pinned modules are resolved here in exactly
the same fashion the two callers use, so ``resolve_*`` returning None is an
early, test-detectable warning, not a behaviour switch.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

_IMPORT_ENGINE_SURFACE = (
    "ImportPipeline",
    "PipelineConfig",
    "PipelineResult",
)

_CONCEPT_EXTRACTOR_SURFACE = (
    "ExtractedConcept",
    "ExtractedRelation",
)

_COGNITIVE_EVENT_SURFACE = ("CognitiveEvent",)

_ETHICS_SURFACE = ("EthicalCore",)


def _try_import(module_path: str) -> Optional[Any]:
    try:
        import importlib
        return importlib.import_module(module_path)
    except Exception:
        return None


def resolve_import_engine() -> Dict[str, Optional[Any]]:
    """``aeon_core.import_engine`` + concept_extractor + cognitive_event
    surface used by ``core/file_import_integration.py``."""
    mod = _try_import("aeon_core.import_engine")
    extractor = _try_import("aeon_core.import_engine.concept_extractor")
    event = _try_import("aeon_core.import_engine.cognitive_event")

    def _get(src: Optional[Any], name: str) -> Optional[Any]:
        return getattr(src, name, None) if src is not None else None

    return {
        "module_available": mod is not None,
        **{n: _get(mod, n) for n in _IMPORT_ENGINE_SURFACE},
        **{n: _get(extractor, n) for n in _CONCEPT_EXTRACTOR_SURFACE},
        **{n: _get(event, n) for n in _COGNITIVE_EVENT_SURFACE},
    }


def resolve_ethics() -> Dict[str, Optional[Any]]:
    """``aeon_core.ethics.ethical_core.EthicalCore`` surface used by
    ``core/state_manager.py``."""
    mod = _try_import("aeon_core.ethics.ethical_core")
    return {
        "module_available": mod is not None,
        **{n: getattr(mod, n, None) for n in _ETHICS_SURFACE},
    }


_RUNTIME_PHASES = 30


def resolve_runtime() -> Dict[str, Optional[Any]]:
    """``aeon_core`` runtime surface used by ``core/formal_protocol.py`` on every
    question since 2026-11-06: ``CognitiveRuntime().process_experience(
    Experience(raw_input=...))`` returning ``PhaseResults`` (phase1..phase30),
    whose ``phase3`` carries ``action`` and ``warnings``."""
    rt_mod = _try_import("aeon_core.runtime.cognitive_runtime")
    exp_mod = _try_import("aeon_core.models.experience")
    ph_mod = _try_import("aeon_core.protocol.protocol_phases")
    return {
        "module_available": rt_mod is not None and exp_mod is not None and ph_mod is not None,
        "CognitiveRuntime": getattr(rt_mod, "CognitiveRuntime", None) if rt_mod else None,
        "Experience": getattr(exp_mod, "Experience", None) if exp_mod else None,
        "PhaseResults": getattr(ph_mod, "PhaseResults", None) if ph_mod else None,
        "Phase3Output": getattr(ph_mod, "Phase3Output", None) if ph_mod else None,
    }


def _runtime_members_missing(rt: Dict[str, Optional[Any]]) -> List[str]:
    """Members ``formal_protocol`` reads that the resolved classes lack."""
    missing: List[str] = []
    runtime = rt.get("CognitiveRuntime")
    if runtime is not None and not callable(getattr(runtime, "process_experience", None)):
        missing.append("CognitiveRuntime.process_experience")

    def fields(cls: Optional[Any]) -> Dict[str, Any]:
        return dict(getattr(cls, "__dataclass_fields__", None) or {})

    if rt.get("Experience") is not None and "raw_input" not in fields(rt["Experience"]):
        missing.append("Experience.raw_input")
    if rt.get("PhaseResults") is not None:
        have = fields(rt["PhaseResults"])
        missing += [f"PhaseResults.phase{i}" for i in range(1, _RUNTIME_PHASES + 1)
                    if f"phase{i}" not in have]
    if rt.get("Phase3Output") is not None:
        have = fields(rt["Phase3Output"])
        missing += [f"Phase3Output.{n}" for n in ("action", "warnings") if n not in have]
    return missing


def surface_report() -> Dict[str, Any]:
    """Aggregate availability report for the regression guard test."""
    ie = resolve_import_engine()
    eth = resolve_ethics()
    rt = resolve_runtime()
    missing: List[str] = []
    if not ie["module_available"]:
        missing.append("import_engine module unavailable")
    if not eth["module_available"]:
        missing.append("ethics.ethical_core module unavailable")
    if not rt["module_available"]:
        missing.append("runtime module unavailable")
    pinned = {
        k: v for m in (ie, eth, rt) for k, v in m.items()
        if k != "module_available"
    }
    missing += [n for n, v in pinned.items() if v is None]
    missing += _runtime_members_missing(rt)
    return {
        "import_engine": ie,
        "ethics": eth,
        "runtime": rt,
        "complete": not missing,
        "missing": missing,
    }
