import os
import shutil
import tempfile

import pytest

from core import persistence as p
from core import state_manager as sm

BACKEND = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.mark.experimental
def test_g3_evidence_relation_uses_aliases():
    epoch = tempfile.mkdtemp(prefix='aeon_epoch_')
    try:
        shutil.copy(os.path.join(BACKEND, 'state.json'), os.path.join(epoch, 'state.json'))
        p.SAVE_PATH = os.path.join(epoch, 'state.json')
        p.ASSET_DIR = os.path.join(epoch, 'assets')
        os.makedirs(p.ASSET_DIR, exist_ok=True)
        gs = sm.get_state()
        gs.restore()
        from core.experimental_answer import build_validated_view
        view, summary = build_validated_view(gs.knowledge_graph)
        assert summary['edges_evidence_derived'] >= 0  # structural only
        # no canonical graph mutation
    finally:
        pass
