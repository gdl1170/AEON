"""AEON keeps reading what it was given until nothing is left unread.

Before: ``process_source`` read a tenth of a document at upload and no loop
ever read the rest (3,800 of 4,900 units ``unseen`` on the live state).
"""
from __future__ import annotations

import asyncio
import threading

import pytest

from core.source_continuum import STATE_UNSEEN, SourceContinuum
from core.stable_dict import StableDict

TEXT = " ".join(f"Il fiume Vantora{i} attraversa la città di Norvalia{i}." for i in range(200))


def _unseen(sc):
    return sum(u.state == STATE_UNSEEN for r in sc._sources.values() for u in r.units)


def test_reading_goes_on_until_nothing_is_unread():
    sc = SourceContinuum()
    sc.register_source(content=TEXT, origin="a.txt", source_type="file")
    total = _unseen(sc)
    assert total > 3
    first = sc.read_next_unseen(2)
    assert first["units_processed"] == 2 and first["remaining"] == total - 2
    while sc.read_next_unseen(2)["units_processed"]:
        pass
    assert _unseen(sc) == 0
    assert sc.read_next_unseen(2) == {"units_processed": 0, "remaining": 0}


def test_the_same_book_under_two_names_is_read_once():
    sc = SourceContinuum()
    sc.register_source(content=TEXT, origin="a.txt", source_type="file")
    twin = sc.register_source(content=TEXT, origin="b.txt", source_type="file")
    while sc.read_next_unseen(5)["units_processed"]:
        pass
    assert all(u.state == STATE_UNSEEN for u in twin.units)


def test_archived_sources_are_not_read():
    sc = SourceContinuum()
    rec = sc.register_source(content=TEXT, origin="a.txt", source_type="file")
    sc.archive_source(rec.source_id)
    assert sc.read_next_unseen(5)["units_processed"] == 0


@pytest.mark.parametrize("writer,maintenance,expected", [
    (True, False, True), (False, False, False), (True, True, False)])
def test_the_loop_reads_only_when_what_it_learns_can_be_saved(monkeypatch, writer, maintenance, expected):
    import main

    calls = []
    monkeypatch.setattr(main, "_READ_PAUSE_SECONDS", 0.01)
    monkeypatch.setattr(main, "maintenance_mode", lambda: maintenance)
    monkeypatch.setattr(main, "is_canonical_writer", lambda: writer)
    monkeypatch.setattr(main.gs.source_continuum, "read_next_unseen",
                        lambda n: calls.append(n) or {"units_processed": 0, "remaining": 0})

    async def run():
        task = asyncio.create_task(main.background_reading_loop())
        await asyncio.sleep(0.15)
        task.cancel()

    asyncio.run(run())
    assert bool(calls) is expected


def test_a_dict_can_be_walked_while_a_thread_adds_to_it():
    d = StableDict((i, i) for i in range(500))
    stop = threading.Event()

    def add():
        i = 500
        while not stop.is_set() and i < 200_000:
            d[i] = i
            i += 1

    t = threading.Thread(target=add)
    t.start()
    try:
        for _ in range(200):
            assert sum(1 for _ in d.items()) >= 500
            assert sum(1 for _ in d) >= 500
    finally:
        stop.set()
        t.join()


def test_the_shared_containers_are_stable():
    from core.concept_formation_engine import ConceptFormationEngine
    from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
    from core.ontology_engine import OntologyEngine

    assert isinstance(EnhancedKnowledgeGraph().nodes, StableDict)
    assert isinstance(OntologyEngine().nodes, StableDict)
    assert isinstance(OntologyEngine().relations, StableDict)
    assert isinstance(ConceptFormationEngine().concepts, StableDict)
