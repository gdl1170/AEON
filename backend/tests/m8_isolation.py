"""M8 — Subprocess isolation bootstrap (AD-10 / I-T4).

Da chiamare nei test subprocess PRIMA di ``import main``: un subprocess che
avvia AEON deve ereditare esclusivamente artifact path isolati. ``isolate()``
installa i redirect di tutti gli artifact runtime persistenti verso un tempdir
dedicato:

- ``persistence.SAVE_PATH`` / ``persistence._ASSET_DIR``
- ``persistence_safety.SAVE_PATH``
- ``auth.USERS_FILE``
- ``knowledge_gap_store.DEFAULT_DATA_DIR``
- ``error_handling.MetricsCollector._PERSIST_PATH``
- default ``FileParser.upload_dir``
- ``AEON_DATA_DIR`` env (default source di ``AEONState.data_dir``): senza questo
  redirect un subprocess production (es. M7 auth-role probe) costruisce gli
  store evolutivi (reasoning_policy, behavioral_adaptation, knowledge_reuse,
  self_correction, strategy_comparison, ...) su ``backend/data/`` live — g39.

Ritorna il tempdir usato. Nessuna modifica al comportamento production: i
patch valgono solo nel processo di test.
"""

import os
import tempfile
from pathlib import Path


def isolate(tmp: str | None = None) -> str:
    if tmp is None:
        tmp = tempfile.mkdtemp(prefix="aeon_subproc_")

    import core.auth as auth
    import core.error_handling as err
    import core.file_parser as fp
    import core.knowledge_gap_store as kgs
    import core.persistence as persistence
    import core.persistence_safety as safety

    persistence.SAVE_PATH = os.path.join(tmp, "state.json")
    persistence._ASSET_DIR = os.path.join(tmp, "state_assets")
    safety.SAVE_PATH = persistence.SAVE_PATH
    auth.USERS_FILE = os.path.join(tmp, "users.json")
    kgs.DEFAULT_DATA_DIR = tmp
    os.environ["AEON_DATA_DIR"] = tmp
    err.MetricsCollector._PERSIST_PATH = Path(os.path.join(tmp, "telemetry_cache.json"))

    _orig_init = fp.FileParser.__init__

    def _init(self, upload_dir=None):
        if upload_dir is None:
            upload_dir = os.path.join(tmp, "uploads")
        _orig_init(self, upload_dir)

    fp.FileParser.__init__ = _init
    os.makedirs(persistence._ASSET_DIR, exist_ok=True)
    return tmp
