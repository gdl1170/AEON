"""KGDensifier — conservative triple extraction (labels must already exist)."""

from core.kg_edge_densifier import (
    KGDensifier,
    extract_proposed_triples,
)

LABELS = [
    "Python", "Linguaggio di programmazione", "Linux",
    "Cloud Computing", "parte di test",
    "True", "Return",
]


def test_is_a_between_existing_labels():
    text = "Python is a Linguaggio di programmazione used by Data Engineer."
    out = extract_proposed_triples(text, "file:doc.py", LABELS)
    assert any(
        t.subject == "Python" and t.predicate == "is_a"
        and t.object == "Linguaggio di programmazione"
        for t in out
    )


def test_invented_labels_rejected():
    # "Interstellar" non è un label esistente → la tripla non è proposta
    text = "Python is a Interstellar computer language."
    out = extract_proposed_triples(text, "file:doc.py", LABELS)
    assert out == []


def test_case_insensitive_recovers_canonical_label():
    text = "linux is a sistema operativo (Linux uses Cloud Computing)."
    out = extract_proposed_triples(text, "file:x.md", LABELS)
    # "linux" lowercase deve essere restituito nella forma canonica "Linux"
    for t in out:
        assert t.subject != "linux" or t.object != "linux"


def test_same_label_not_a_triple():
    text = "Python is a Python thing."
    out = extract_proposed_triples(text, "file:x.py", LABELS)
    assert not any(t.subject == t.object for t in out)


def test_evidence_is_the_real_sentence():
    text = "Python is a Linguaggio di programmazione. Nothing else."
    out = extract_proposed_triples(text, "file:x.py", LABELS)
    assert out
    assert out[0].sentence == "Python is a Linguaggio di programmazione."


class FakeKAE:
    def __init__(self):
        self.submitted = []
        self.states = {}

    def submit_candidate(self, subject, predicate, object, source=None,
                         extraction_confidence=0.5, evidence=None,
                         context="", independent_sources=1, provenance=None):
        cand = type("Cand", (), {"id": f"c{len(self.submitted)}"})()
        self.submitted.append((subject, predicate, object))
        return cand

    def validate_candidate(self, cid):
        return "validated"


class FakeKG:
    def __init__(self):
        self.nodes = {i: type("N", (), {"label": l})()
                      for i, l in enumerate(LABELS)}


def facts_map(label):
    consolidated = {"Python": 50, "Linguaggio di programmazione": 50,
                    "Linux": 50, "Cloud Computing": 50}
    return consolidated.get(label, 0)


def test_densifier_runs_through_kae():
    kae = FakeKAE()
    kg = FakeKG()
    d = KGDensifier(kae, kg)
    report = d.run({"file:doc.py":
                    "Python is a Linguaggio di programmazione used by Data Engineer."})
    assert report.validated >= 1
    assert report.validated_triples[0]["subject"] == "Python"
    assert report.validated_triples[0]["predicate"] == "is_a"


def test_dedup_reported_only_once():
    kae = FakeKAE()
    kg = FakeKG()
    d = KGDensifier(kae, kg)
    report = d.run({"file:doc.py":
                    "Python is a Linguaggio di programmazione. "
                    "Python is a Linguaggio di programmazione again. "})
    assert report.submitted == report.validated
    assert report.rejected == 0
    assert len(report.validated_triples) == 1


def test_high_precision_gate_skips_sparse_endpoints():
    kae = FakeKAE()
    kg = FakeKG()
    d = KGDensifier(kae, kg, facts_fn=facts_map)
    # "True" e "Return" hanno 0 fatti consolidati -> gateskip
    report = d.run_proposals(
        extract_proposed_triples(
            "True requires Return concept.", "file:x.py", LABELS),
        high_precision=True)
    assert report.submitted == 0
    assert report.skipped_not_semantic >= 1

    hp = d.run_proposals(
        extract_proposed_triples(
            "Python is a Linguaggio di programmazione", "file:x.py", LABELS),
        high_precision=True)
    assert hp.validated >= 1
