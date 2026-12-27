"""M6 — AD-3: lazy import of the API package must not construct cognitive state.

Importing ``api.routes`` (and its shared module) must not instantiate the
global AEON state nor load the embedding model. State construction must happen
only on first attribute access (request runtime).

These checks run in a fresh interpreter (subprocess) so they are independent
of module-level resolution performed by other test modules during the suite
(e.g. test_fase511_webfiles_migration rebinds ``_shared._sm`` to the real
AEONState).
"""

import subprocess
import sys


def _fresh(code: str) -> bool:
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=".",
    )
    return proc.returncode == 0


def test_import_api_routes_does_not_build_state():
    """In a fresh interpreter, importing api.routes must not resolve aliases
    nor construct state."""
    code = (
        "from api.routes import _shared as s;"
        "import sys;"
        "sys.exit(0 if ('engine' not in s.__dict__ and 'memory' not in s.__dict__) else 1)"
    )
    assert _fresh(code)


def test_state_manager_lazy_construction():
    """In a fresh interpreter, importing state_manager alone must not build STATE."""
    code = (
        "import core.state_manager as sm;"
        "import sys;"
        "sys.exit(0 if sm._STATE is None else 1)"
    )
    assert _fresh(code)


def test_shared_sm_is_lazy_proxy():
    """In a fresh interpreter, _sm is the _LazyState proxy, not AEONState."""
    code = (
        "from api.routes import _shared as s;"
        "import sys;"
        "sys.exit(0 if type(s._sm).__name__ == '_LazyState' else 1)"
    )
    assert _fresh(code)


def test_cre_is_lazy_attr_in_fresh_import():
    """In a fresh interpreter, importing _shared leaves cre unresolved."""
    code = (
        "from api.routes import _shared as s;"
        "import sys;"
        "sys.exit(0 if s.cre._resolved is False else 1)"
    )
    assert _fresh(code)


def test_orchestrator_v2_is_lazy_attr_in_fresh_import():
    """In a fresh interpreter, importing _shared leaves orchestrator_v2 unresolved."""
    code = (
        "from api.routes import _shared as s;"
        "import sys;"
        "sys.exit(0 if s.orchestrator_v2._resolved is False else 1)"
    )
    assert _fresh(code)
