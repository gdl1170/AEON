from core.adaptive.hardware_profiler import HardwareProfiler
from core.adaptive.profiles import (
    PROFILE_ULTRA_LOW_RESOURCE,
    PROFILE_STANDARD,
    PROFILE_HIGH_PERFORMANCE,
    RuntimeProfile,
    choose_profile,
)
from core.adaptive.engine import AdaptivePerformanceEngine
from core.adaptive.embedding import (
    AdaptiveEmbedding,
    LegacyEmbeddingFallback,
    hash_embed,
    project_embedding,
)
from core.adaptive.memory_tiers import MemoryTierManager
from core.adaptive.load_manager import CognitiveLoadManager
from core.adaptive.scheduler import CognitiveScheduler
from core.adaptive.cache import CognitiveCache
from core.adaptive.compat import EnvironmentCompatibilityLayer
from core.adaptive.benchmark import PerformanceBenchmark
from core.adaptive.auto_config import AutoConfigurator

__all__ = [
    "HardwareProfiler",
    "PROFILE_ULTRA_LOW_RESOURCE",
    "PROFILE_STANDARD",
    "PROFILE_HIGH_PERFORMANCE",
    "RuntimeProfile",
    "choose_profile",
    "AdaptivePerformanceEngine",
    "AdaptiveEmbedding",
    "LegacyEmbeddingFallback",
    "project_embedding",
    "MemoryTierManager",
    "CognitiveLoadManager",
    "CognitiveScheduler",
    "CognitiveCache",
    "EnvironmentCompatibilityLayer",
    "PerformanceBenchmark",
    "AutoConfigurator",
]
