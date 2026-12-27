from core.dcf.ccsf.config import CCSFConfig
from core.dcf.ccsf.engine import CognitiveSecurityEngine


def create_ccsf_engine(config: CCSFConfig, dcf_engine=None, event_bus=None) -> CognitiveSecurityEngine:
    return CognitiveSecurityEngine(config=config, dcf_engine=dcf_engine, event_bus=event_bus)

__all__ = ["CognitiveSecurityEngine", "CCSFConfig", "create_ccsf_engine"]
