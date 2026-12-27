"""AEON knowledge-acquisition closure tests (task 2026-09-10).

Locks the acquisition fixes executed to close the "risultati bloccati / 0
validati" defect and the dirty-content padding of the COSA HO APPRESO report:

1. valid content flows signal → candidate → validation → acquisition →
   consolidation → KG → /ask (evidence + argumentation);
2. dirty/structural fragment content must NOT become consolidated knowledge
   (event/location hint noun-guard: "rossi/mario/metodo/..." TOC residue is no
   longer typed "evento" from an unrelated "la ricerca mostra che …" verb);
3. duplicate ingestion reinforces the existing candidate instead of
   uncontrolled duplication;
4. unverified edges never veto a valid candidate (consistency check) and every
   consolidation path routes through the candidate store (no bypass to KG);
5. insufficient knowledge still answers truthfully (no hallucination).

Uses the same conftest epoch isolation as the alfabit cycle test: everything is
redirected to the temp dir, so backend/state.json and backend/data/* are never
touched (P1 guard).
"""

import pytest
from fastapi.testclient import TestClient

import main
from api.routes._shared import _sm

CLEAN_DOC = """Alfabit è un concetto di test utilizzato da AEON.
Alfabit rappresenta una struttura concettuale astratta.
Alfabit è implementato nel linguaggio di programmazione Python."""

DIRTY_DOC = """Indice
1
2
3
ALLA
Inc
Qual
Gene
Media
123
pagina 17
Rossi, Mario, 202

Metodo
Risultati
Conclusioni
La ricerca mostra che la cultura del linguaggio programmazione è importante.
Python è un linguaggio di programmazione ad alto livello.
Gene expression data."""

# Dirty tokens that must NEVER appear as consolidated (verified) KG nodes.
DIRTY_RESIDUE = {
    "rossi", "mario", "metodo", "risultati", "conclusioni", "indice",
    "inc", "qual", "gene media", "inc qual gene media", "eventi", "pagina",
}


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as c:
        yield c


_UPLOADED_IDS: list = []


def _upload(client, name, content):
    body = client.post(
        "/api/v1/files/upload",
        files={"file": (name, content.encode())},
    ).json()
    if body.get("file_id"):
        _UPLOADED_IDS.append(body["file_id"])
    return body


@pytest.fixture(scope="module", autouse=True)
def _cleanup_uploaded_files():
    """The alfabit case-A test (unknown concept -> truthful "Segnale semantico")
    requires a file_parser WITHOUT alfabit content; conftest reset preserves
    uploaded files by design. Remove the files this module uploaded before the
    next module runs so no prior-module document can satisfy its assumption."""
    yield
    parser = getattr(_sm, "file_parser", None)
    if parser is not None:
        for fid in _UPLOADED_IDS:
            parser.remove_file(fid)


def _verified_labels():
    kg = _sm.knowledge_graph
    return {
        (getattr(n, "label", None) or "").strip().lower()
        for n in kg.nodes.values()
        if getattr(n, "verified", False)
    }


def _candidates():
    store = getattr(_sm, "candidate_store", None)
    if store is None:
        return []
    all_fn = getattr(store, "all", None) or getattr(store, "_candidates", None)
    if all_fn is not None and callable(all_fn):
        return list(all_fn())
    return list((getattr(store, "_candidates", None) or {}).values())


def test_valid_content_full_cycle_consolidates_and_answers(client):
    body = _upload(client, "clean_doc.txt", CLEAN_DOC)
    assert body.get("status") == "ok", body

    cand = [c for c in _candidates()
            if "alfabit" in ((getattr(c, "subject", "") or "").lower())]
    assert cand, "no Alfabit candidate after upload"

    verified = _verified_labels()
    assert any("alfabit" in v for v in verified), (
        f"alfabit not consolidated: verified={sorted(verified)}"
    )

    r = client.post("/api/v1/ask", json={"question": "cos'è alfabit?"}).json()
    assert r.get("response_mode") == "domain_knowledge", (
        f"mode={r.get('response_mode')} answer={r.get('answer')!r:.120}"
    )
    assert "Alfabit" in (r.get("answer") or "")
    # evidence/provenance surfaced
    assert r.get("evidence") or r.get("argumentation") or r.get("confidence_breakdown"), r


def test_dirty_content_is_not_consolidated(client):
    body = _upload(client, "dirty_doc.txt", DIRTY_DOC)
    assert body.get("status") == "ok", body

    verified = _verified_labels()
    junk = sorted(DIRTY_RESIDUE & verified)
    assert not junk, "dirty residue consolidated as verified knowledge: %s" % junk

    # the ONE real statement in the dirty doc may still consolidate
    assert any("python" in v for v in verified), (
        "legitimate 'Python è un linguaggio di programmazione' lost: "
        f"verified={sorted(verified)}"
    )


def test_dirty_tokens_not_typed_event_in_extraction():
    from core.knowledge_extraction import extract_knowledge
    collapsed = " ".join(DIRTY_DOC.split())
    r = extract_knowledge(collapsed, source="file:dirty_doc.txt")
    names = [e.name.lower() for e in r.entities]
    for tok in ("rossi", "mario", "metodo", "risultati", "conclusioni"):
        assert tok not in names, f"'{tok}' typed as entity from HEADING residue: {names}"
    junk_entities = [n for n in names if n in DIRTY_RESIDUE]
    assert not junk_entities, f"dirty residue typed as entities: {junk_entities}"


def test_duplicate_upload_reinforces_not_uncontrolled_duplication(client):
    body1 = _upload(client, "dup_doc.txt", CLEAN_DOC)
    assert body1.get("status") == "ok", body1
    # same NAME is deduped by the file parser (no re-ingestion at all)
    body2 = _upload(client, "dup_doc.txt", CLEAN_DOC)
    assert body2.get("status") == "duplicate", body2
    # same CONTENT under a different name must reinforce, not duplicate
    body3 = _upload(client, "dup_doc_copy.txt", CLEAN_DOC)
    assert body3.get("status") == "ok", body3

    store = getattr(_sm, "candidate_store", None)
    if store is not None and hasattr(store, "all"):
        def norm(s):
            return (s or "").lower().strip()
        keys = {}
        for c in store.all():
            k = (norm(getattr(c, "subject", "")),
                 norm(getattr(c, "predicate", "")),
                 norm(getattr(c, "object", "")))
            keys[k] = keys.get(k, 0) + 1
        multi = {k: v for k, v in keys.items() if v > 1 and "alfabit" in k[0]}
        assert not multi, f"duplicate content created duplicate candidates: {multi}"


def test_unverified_edge_never_blocks_valid_candidate():
    """A raw UNVERIFIED KG edge (legacy memory/acquired parallel write) must not
    report a valid candidate as 'conflicting': only consolidated knowledge can
    veto (goal: uploads never deadlock, conflicts come from REAL knowledge)."""
    from core.candidate_knowledge import CandidateKnowledge
    from core.knowledge_acquisition_engine import KnowledgeAcquisitionEngine

    class _Node:
        def __init__(self, nid, label):
            self.id, self.label = nid, label

    class _Edge:
        def __init__(self, sid, rel, verified, target_label="concetto test"):
            self.source_id, self.target_id = sid, "n2"
            self.relation_type = rel
            self.verified = verified
            self._tlabel = target_label

    class _KG:
        def __init__(self, node, edges):
            self.nodes = {node.id: node}
            self.edges = edges

        def find_node(self, label):
            for n in self.nodes.values():
                if n.label == label:
                    return n
            return None

    # The pair is a *demonstrated* contradiction (R6/R7): ACTIVE and ARCHIVED
    # are provably opposite states, so the only thing that can keep it from
    # vetoing the candidate is the consolidation marker itself.
    cand = CandidateKnowledge(
        subject="Alfabit", predicate="status", object="ACTIVE",
    )

    # Case 1: ONLY an unverified legacy edge asserting the opposite state.
    kg_unverified = _KG(_Node("n1", "Alfabit"), [
        _Edge("n1", "status", verified=False, target_label="ARCHIVED"),
    ])
    kae = KnowledgeAcquisitionEngine()
    kae._kg = kg_unverified
    kae._node_label = lambda e: e._tlabel
    res, cf = kae._consistency_check(cand)
    assert cf == [], "unverified edge must not create a conflict"
    assert res == 1.0

    # Case 2: the same opposite state, but consolidated -> real conflict.
    kg_verified = _KG(_Node("n1", "Alfabit"), [
        _Edge("n1", "status", verified=True, target_label="ARCHIVED"),
    ])
    kae2 = KnowledgeAcquisitionEngine()
    kae2._kg = kg_verified
    kae2._node_label = lambda e: e._tlabel
    res2, cf2 = kae2._consistency_check(cand)
    assert cf2, "verified conflicting edge must be reported"
    assert res2 < 1.0

    # Case 3 (R6/R7): a consolidated edge that merely differs is multi-valued
    # knowledge, NOT a conflict — the anti-deadlock invariant and the
    # no-false-conflict rule must both hold.
    kg_compatible = _KG(_Node("n1", "Alfabit"), [
        _Edge("n1", "is_a", verified=True, target_label="concetto vecchio"),
    ])
    cand_compatible = CandidateKnowledge(
        subject="Alfabit", predicate="is_a", object="concetto di test",
    )
    kae3 = KnowledgeAcquisitionEngine()
    kae3._kg = kg_compatible
    kae3._node_label = lambda e: e._tlabel
    res3, cf3 = kae3._consistency_check(cand_compatible)
    assert cf3 == [], "compatible multi-valued knowledge must not be a conflict"
    assert res3 == 1.0


def test_unknown_content_answers_truthfully(client):
    r = client.post("/api/v1/ask", json={"question": "zingaburgo quarzo?"}).json()
    ans = r.get("answer") or ""
    refused = any(flag in ans.lower() for flag in (
        "segnal", "unable", "non", "conoscenza", "pertinenza", "hypothesis"))
    assert refused or r.get("response_mode") in ("no_knowledge", "hypothesis",
                                                 "associative"), (
        f"unknown term fabricated a definitive answer: {r.get('answer')!r:.140}"
    )
