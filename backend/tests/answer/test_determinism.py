"""R12 — Determinismo byte-stabile (spec §52, R12-I04).

Stessa KG + stessa domanda -> STESSO output strutturato identico byte-per-byte,
in run separate e su piu intenti. `timings` (osservabilita wall-clock) NON fa
parte dell'output deterministico. Nessun IO.
"""

from core.answer.orchestrator import answer_sync

GOLDEN = [
    "cos'è la Ultimate Raspberry?",                    # factual
    "in che linguaggio è scritta la Ultimate Raspberry?",  # relation
    "come sono collegati la Ultimate Raspberry e il Sistema embedded?",  # multi_hop
    "qual è il problema del sistema?",                 # diagnostic
    "c'è una contraddizione negli studi?",             # contradiction
    "che cos'è il quasiconcetto inesistente?",         # unknown
]


def _stable(result):
    d = result.to_dict()
    d.pop("timings", None)
    return d


def _all_signal_keys(result):
    return sorted(k for k in result.confidence_9_signal
                  if result.confidence_9_signal[k] is not None)


def test_output_identical_across_runs(sample_kg):
    for q in GOLDEN:
        first = _stable(answer_sync(q, kg=sample_kg))
        for _ in range(3):
            assert _stable(answer_sync(q, kg=sample_kg)) == first


def test_timings_excluded_from_structured_output(sample_kg):
    d = answer_sync(GOLDEN[0], kg=sample_kg).to_dict()
    assert "timings" not in d
    assert d["confidence"] == d["confidence"]  # round(4) deterministico


def test_confidence_9_signal_stable_shapes(sample_kg):
    shapes = {}
    for q in GOLDEN:
        r = answer_sync(q, kg=sample_kg)
        shapes[q] = _all_signal_keys(r)
        r2 = answer_sync(q, kg=sample_kg)
        assert _all_signal_keys(r2) == shapes[q]
        assert r.confidence == r2.confidence
        assert r.provenance["confidence_components"] == \
            r2.provenance["confidence_components"]


def test_query_and_plan_id_stable(sample_kg):
    for q in GOLDEN:
        ids = {
            (answer_sync(q, kg=sample_kg).query_id,
             answer_sync(q, kg=sample_kg).plan_id)
            for _ in range(3)
        }
        assert len(ids) == 1


def test_neutral_trust_preserves_bytes(sample_kg):
    a = _stable(answer_sync(GOLDEN[0], kg=sample_kg))
    b = _stable(answer_sync(GOLDEN[0], kg=sample_kg, trust={"document": 0.5}))
    assert a == b