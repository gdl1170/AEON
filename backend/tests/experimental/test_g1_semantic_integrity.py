import os
import shutil
import tempfile

import pytest

from core import persistence as p
from core import state_manager as sm
from core.knowledge_extraction import extract_knowledge, submit_extracted_knowledge

BACKEND = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.mark.experimental
def test_semantic_integrity_unanchored_bare_tokens_not_promoted():
    epoch = tempfile.mkdtemp(prefix='aeon_epoch_')
    try:
        shutil.copy(os.path.join(BACKEND, 'state.json'), os.path.join(epoch, 'state.json'))
        p.SAVE_PATH = os.path.join(epoch, 'state.json')
        p.ASSET_DIR = os.path.join(epoch, 'assets')
        os.makedirs(p.ASSET_DIR, exist_ok=True)
        gs = sm.get_state()
        gs.restore()
        start = len(gs.knowledge_graph.nodes)
        text = "milioni elabora operazioni"
        res = extract_knowledge(text, source='t')
        sub = submit_extracted_knowledge(gs.acquisition, res, source='t')
        # validate, persist
        for cid in sub['candidate_ids']:
            gs.acquisition.validate_candidate(cid)
        gs.persist(force=True)
        end = len(gs.knowledge_graph.nodes)
        assert end == start  # unanchored single tokens not promoted
    finally:
        pass
