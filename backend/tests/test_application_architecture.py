"""Architectural guards for the /ask pipeline.

These tests pin the shape of the refactor, not its output:

* ``core.application`` owns orchestration and never imports the API layer;
* ``_ask_sync`` is an adapter (cache, slash commands, computational
  short-circuit, HTTP mapping), not a second orchestrator;
* the single-owner service sequences the named stages.
"""

import inspect
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
APPLICATION = BACKEND / "core" / "application"
ASK_ROUTE = BACKEND / "api" / "routes" / "ask.py"


def test_application_layer_does_not_import_the_api_layer():
    offenders = []
    for path in APPLICATION.glob("*.py"):
        for line in path.read_text().splitlines():
            stripped = line.strip()
            if stripped.startswith(("from api.", "import api.")) or re.match(
                r"^from api import ", stripped
            ):
                offenders.append((path.name, stripped))
    assert offenders == []


def test_ask_sync_is_an_adapter_not_an_orchestrator():
    source = ASK_ROUTE.read_text()
    tree_source = source[source.index("def _ask_sync(") :]
    body = tree_source[: tree_source.index("\n@")] if "\n@" in tree_source else tree_source
    assert len(body.splitlines()) < 90
    # The pipeline itself does not run here anymore.
    assert "cognitive_router.process(" not in body
    assert "ThreadPoolExecutor" not in body
    assert "_ask_service.run(" in body


def test_service_sequences_the_named_stages():
    from core.application import ask_service

    source = inspect.getsource(ask_service)
    for stage in (
        "InteractionStage",
        "RetrievalStage",
        "CognitiveCoreStage",
        "ObservabilityStage",
        "ModuleOrchestrator",
        "ResponsePipeline",
        "ResponseAssembly",
        "AnswerComposer",
    ):
        assert stage in source, stage
