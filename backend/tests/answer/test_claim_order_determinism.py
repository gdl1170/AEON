"""R12 — ordine dei claim determinista sotto jitter wall-clock (R12-I04).

Finding: ``claim_order_wallclock_nondeterminism`` (OPEN in
``tests/quality_matrix.json``).

Perche' esiste il jitter: ``core/confidence_model.dynamic_confidence`` mescola
``recency_factor(age_seconds)`` e ``core/validation_pipeline`` calcola
``age_seconds = time.time() - created_at``. Due evidence semanticamente uguali
possono quindi differire di ~1e-12 — sotto la granularita' CERTIFICATA dei 4
decimali con cui ``Evidence.to_dict()``/``Claim.to_dict()`` emettono.

Se l'ordinamento confronta il float grezzo, l'ordine dei claim dipende
dall'orologio: due run con lo stesso stato possono scambiarsi due claim adiacenti
(misurato in G.2: 1/15 run con ordine diverso). Questo modulo fissa il contratto:
l'ordine e' funzione dello stato osservabile (confidenza a 4 decimali + statement
+ tipo + id), MAI dell'orologio. Nessuna soglia, nessun valore emesso cambiato.
"""

from core.answer.claims import build, build_claims
from core.answer.models import Evidence

# Jitter wall-clock realistico: due valori indistinguibili a 4 decimali.
JITTER = 1e-12
BASE = 0.5


def _ev(claim_id: str, target: str, confidence: float) -> Evidence:
    return Evidence(
        claim_id=claim_id,
        source="Alfa",
        relation="uses",
        target=target,
        confidence=confidence,
        provenance=["kg:test"],
    )


def _ids(evidence) -> list:
    return [c.id for c in build_claims(evidence)]


def _legacy(conf_a: float, conf_b: float) -> list:
    rows = [
        {"source": "Alfa", "relation": "uses", "target": "uno",
         "confidence": conf_a, "provenance": []},
        {"source": "Alfa", "relation": "uses", "target": "due",
         "confidence": conf_b, "provenance": []},
    ]
    return [c["claim"] for c in build(rows, [], [])]


def test_order_is_a_function_of_the_certified_granularity_not_the_clock():
    """Due jitter opposti (che si annullano a 4 decimali) -> STESSO ordine.

    Con l'ordinamento sul float grezzo il claim con confidenza maggiore di 1e-12
    finisce davanti: invertendo il segno del jitter l'ordine si scambia (RED).
    Alla granularita' certificata i due valori sono pari e decide il tie-break
    deterministico -> l'ordine e' invariante (GREEN).
    """
    a = _ev("c1", "uno", BASE)
    b = _ev("c2", "due", BASE + JITTER)
    order_a = _ids([a, b])

    a2 = _ev("c1", "uno", BASE + JITTER)
    b2 = _ev("c2", "due", BASE)
    order_b = _ids([a2, b2])

    assert order_a == order_b


def test_tie_break_is_the_deterministic_key():
    """A parita' di confidenza (a 4 decimali) ordina statement, tipo, id."""
    order = _ids([_ev("c1", "uno", BASE), _ev("c2", "due", BASE + JITTER)])
    # "Alfa uses due" < "Alfa uses uno" -> c2 precede c1, qualunque sia l'ingresso.
    assert order == ["claim:c2", "claim:c1"]


def test_build_claims_order_is_input_order_invariant():
    a = _ev("c1", "uno", BASE)
    b = _ev("c2", "due", BASE + JITTER)
    assert _ids([a, b]) == _ids([b, a])


def test_legacy_build_order_is_input_order_invariant():
    assert _legacy(BASE, BASE + JITTER) == _legacy(BASE + JITTER, BASE)


def test_a_real_difference_above_the_granularity_still_dominates():
    """Il fix NON appiattisce le differenze reali: 0.50003 vs 0.50007 -> 0.5001
    prima di 0.5, indipendentemente dall'ordine di ingresso."""
    order = _ids([_ev("c1", "uno", 0.50003), _ev("c2", "due", 0.50007)])
    assert order == ["claim:c2", "claim:c1"]
    # stessa differenza, ingresso invertito: la confidenza resta legata alla
    # stessa claim, quindi l'ordine NON cambia (c2, che ha 0.5001, resta davanti).
    assert _ids([_ev("c2", "due", 0.50007), _ev("c1", "uno", 0.50003)]) == order
    # e il legacy api si comporta allo stesso modo
    assert _legacy(0.50003, 0.50007) == ["Alfa uses due", "Alfa uses uno"]


def test_emitted_confidence_is_not_quantized_by_the_ordering_key():
    """Il valore emesso resta quello osservato: si quantizza SOLO la chiave
    d'ordine. Nessun arrotondamento silenzioso dei dati."""
    raw = BASE + JITTER
    claims = build_claims([_ev("c1", "uno", raw)])
    assert claims[0].confidence == raw
    assert claims[0].to_dict()["confidence"] == round(raw, 4)

    rows = build([{"source": "Alfa", "relation": "uses", "target": "uno",
                   "confidence": raw, "provenance": []}], [], [])
    assert rows[0]["confidence"] == raw


def test_conflict_claims_are_ordered_on_the_same_rule():
    """Anche i claim di CONTRADDIZIONE usano la chiave quantizzata."""
    conflicts = [
        {"source": "Alfa", "target": "uno vs due", "confidence": BASE,
         "provenance": []},
        {"source": "Alfa", "target": "tre vs quattro", "confidence": BASE + JITTER,
         "provenance": []},
    ]
    first = [c["claim"] for c in build([], [], conflicts)]
    swapped = [c["claim"] for c in build([], [], list(reversed(conflicts)))]
    assert first == swapped
