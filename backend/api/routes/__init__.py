from fastapi import APIRouter

from api.routes.accf import router as accf_router
from api.routes.adaptive import router as adaptive_router
from api.routes.advanced import router as advanced_router
from api.routes.aeml import router as aeml_router
from api.routes.algebra import router as algebra_router
from api.routes.ask import router as ask_router
from api.routes.auth import router as auth_router
from api.routes.behavioral_adaptation import router as behavioral_adaptation_router
from api.routes.bootstrap import router as bootstrap_router
from api.routes.capabilities import router as capabilities_router
from api.routes.ccsf import router as ccsf_router
from api.routes.cognitive_adaptation import router as cognitive_adaptation_router
from api.routes.cognitive_continuity import router as cognitive_continuity_router
from api.routes.cognitive_cycle import router as cognitive_cycle_router
from api.routes.cognitive_graph import router as cognitive_graph_router
from api.routes.conversation import router as conversation_router
from api.routes.dcf import router as dcf_router
from api.routes.education import router as education_router
from api.routes.ethics import router as ethics_router
from api.routes.evolution import router as evolution_router
from api.routes.evolution_lens import router as evolution_lens_router
from api.routes.experimental import router as experimental_router
from api.routes.fabric import router as fabric_router
from api.routes.identity import router as identity_router
from api.routes.integrity import router as integrity_router
from api.routes.kacf import router as kacf_router
from api.routes.knowledge import router as knowledge_router
from api.routes.knowledge_reuse import router as knowledge_reuse_router
from api.routes.language import router as language_router
from api.routes.learning import router as learning_router
from api.routes.lil import router as lil_router
from api.routes.lineage import router as lineage_router
from api.routes.linguistic import router as linguistic_router
from api.routes.memory import router as memory_router
from api.routes.observatory import router as observatory_router
from api.routes.observatory_neural import router as observatory_neural_router
from api.routes.observatory_v2 import router as observatory_v2_router
from api.routes.ontology import router as ontology_router
from api.routes.planner import router as planner_router
from api.routes.quality import router as quality_router
from api.routes.self_correction import router as self_correction_router
from api.routes.snapshots import router as snapshots_router
from api.routes.source_continuum import router as source_continuum_router
from api.routes.source_evolution import router as source_evolution_router
from api.routes.state import router as state_router
from api.routes.stream import router as stream_router
from api.routes.validation import router as validation_router
from api.routes.web_files import router as web_files_router

router = APIRouter()


routers = [
    ask_router,
    experimental_router,
    web_files_router,
    learning_router,
    auth_router,
    state_router,
    language_router,
    evolution_router,
    kacf_router,
    ontology_router,
    advanced_router,
    education_router,
    fabric_router,
    observatory_router,
    observatory_v2_router,
    memory_router,
    validation_router,
    identity_router,
    bootstrap_router,
    lineage_router,
    capabilities_router,
    algebra_router,
    snapshots_router,
    stream_router,
    dcf_router,
    ccsf_router,
    aeml_router,
    accf_router,
    conversation_router,
    ethics_router,
    lil_router,
    cognitive_cycle_router,
    adaptive_router,
    evolution_lens_router,
    knowledge_router,
    observatory_neural_router,
    source_continuum_router,
    source_evolution_router,
    cognitive_graph_router,
    knowledge_reuse_router,
    cognitive_adaptation_router,
    behavioral_adaptation_router,
    self_correction_router,
    cognitive_continuity_router,
    planner_router,
    quality_router,
    linguistic_router,
    integrity_router,
]

for r in routers:
    router.include_router(r)

# The monolithic legacy router (api/_routes_legacy.py) was removed on
# 2026-12-05: every one of its 251 operations was served by a modular router
# registered before it (tests/test_legacy_routes_unreachable.py).
