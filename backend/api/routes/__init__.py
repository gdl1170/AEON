from fastapi import APIRouter

from api.routes._shared import _sm
from api.routes.auth import router as auth_router
from api.routes.ask import router as ask_router
from api.routes.language import router as language_router
from api.routes.evolution import router as evolution_router
from api.routes.kacf import router as kacf_router
from api.routes.ontology import router as ontology_router
from api.routes.state import router as state_router
from api.routes.advanced import router as advanced_router
from api.routes.web_files import router as web_files_router
from api.routes.education import router as education_router
from api.routes.fabric import router as fabric_router
from api.routes.observatory import router as observatory_router
from api.routes.observatory_v2 import router as observatory_v2_router
from api.routes.memory import router as memory_router
from api.routes.learning import router as learning_router
from api.routes.validation import router as validation_router
from api.routes.identity import router as identity_router
from api.routes.bootstrap import router as bootstrap_router
from api.routes.capabilities import router as capabilities_router
from api.routes.lineage import router as lineage_router
from api.routes.algebra import router as algebra_router
from api.routes.snapshots import router as snapshots_router
from api.routes.stream import router as stream_router
from api.routes.dcf import router as dcf_router
from api.routes.ccsf import router as ccsf_router
from api.routes.aeml import router as aeml_router
from api.routes.accf import router as accf_router
from api.routes.conversation import router as conversation_router
from api.routes.ethics import router as ethics_router
from api.routes.lil import router as lil_router
from api.routes.cognitive_cycle import router as cognitive_cycle_router
from api.routes.adaptive import router as adaptive_router
from api.routes.evolution_lens import router as evolution_lens_router
from api.routes.knowledge import router as knowledge_router
from api.routes.observatory_neural import router as observatory_neural_router

router = APIRouter()

from api._routes_legacy import router as legacy_router

routers = [
    ask_router,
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
    legacy_router,  # monolithic fallback — must stay LAST so modular routers win
]

for r in routers:
    router.include_router(r)
