"""RC-10 FASE D — structured-record importer contract.

Two things are proven here, and they are different things:

* **§0.9 generality** (RC-10 FASE D §0.9): the CSV reader is a *general*
  reader. The proofs below use headers, delimiters and domains that do not
  exist in ``corpus_structured.csv`` (``entity/relation/target`` with ``;`` and
  a BOM, a wide ``regione/fiume_principale/mare`` table). Nothing is keyed to a
  benchmark column name, value or row.
* **§0.8 adversarial rows** (RC-10 FASE D §0.8): malformed rows, empty fields,
  numeric fields, in-file duplicates, duplicate headers, ambiguous wide
  mappings, missing columns, empty files and unopenable paths are **refused or
  deduplicated explicitly**. Every refusal increments exactly one counter and
  leaves exactly one entry in ``refused_rows``; nothing is silently dropped.

Evidence is exercised too: a structured row's evidence is a *reference* to the
row it came from (``[record:<origin>#row:<n>#sha256:<digest>]``), it survives
the KAE path into a consolidated edge, and it is parseable from the persisted
string.

Isolation: fresh in-memory ``EnhancedKnowledgeGraph`` + isolated
``KnowledgeAcquisitionEngine`` per test; CSVs live under ``tmp_path``. No
canonical write, no live KG, no threshold change, no new KG writer.
"""

from __future__ import annotations

import hashlib

from core.enhanced_knowledge_graph import EnhancedKnowledgeGraph
from core.knowledge_acquisition_engine import (
    KnowledgeAcquisitionEngine,
    is_write_authorized,
)
from core.knowledge_extraction import (
    RECORD_REFUSAL_AMBIGUOUS_PREDICATE,
    RECORD_REFUSAL_EMPTY,
    RECORD_REFUSAL_MALFORMED,
    RECORD_REFUSAL_NUMERIC,
    RECORD_REFUSAL_UNKNOWN_PREDICATE,
    GeneratedText,
    SourceRecordEvidence,
    StructuredRecord,
    parse_record_evidence,
    read_structured_csv,
    record_evidence,
    submit_structured_records,
)

# ── helpers ──────────────────────────────────────────────────────────────────

def _write(tmp_path, name: str, text: str, encoding: str = "utf-8"):
    path = tmp_path / name
    path.write_text(text, encoding=encoding)
    return str(path)


def _guarded_kg() -> EnhancedKnowledgeGraph:
    kg = EnhancedKnowledgeGraph()
    kg.set_write_guard(is_write_authorized)
    return kg


def _kae(kg: EnhancedKnowledgeGraph) -> KnowledgeAcquisitionEngine:
    return KnowledgeAcquisitionEngine(knowledge_graph=kg)


def _triples(records):
    return [(r.row, r.subject, r.predicate, r.object) for r in records]


def _record_edges(kg, origin: str):
    """Edges carrying a parseable record marker for ``origin``."""
    found = []
    for edge in kg.edges:
        for value in edge.evidence or []:
            parsed = parse_record_evidence(value)
            if parsed is not None and parsed["origin"] == origin:
                found.append((edge, parsed))
    return found


# ── §0.9 — the reader is general, not keyed to the benchmark ─────────────────

def test_long_reader_is_general_not_keyed_to_the_benchmark(tmp_path):
    """Custom headers, ``;`` delimiter and a BOM: none of this is benchmark."""
    path = _write(
        tmp_path,
        "vulcania.csv",
        "\ufeffentity;relation;target\n"
        "Vulcania;is a;isola vulcanica\n"
        "Vulcania;contains;cratere principale\n",
    )
    records, stats = read_structured_csv(
        path,
        subject_column="entity",
        predicate_column="relation",
        object_column="target",
        delimiter=";",
    )

    assert _triples(records) == [
        (1, "Vulcania", "is a", "isola vulcanica"),
        (2, "Vulcania", "contains", "cratere principale"),
    ]
    assert stats["rows_total"] == 2
    assert stats["records_yielded"] == 2
    assert stats["refused_rows"] == []
    # Nothing here knows the benchmark's file, columns or domain.
    assert "subject" not in {r.predicate for r in records}


def test_the_same_general_file_is_not_readable_with_default_headers(tmp_path):
    """Negative proof of generality: default names do not match this file."""
    path = _write(
        tmp_path,
        "vulcania.csv",
        "entity,relation,target\nVulcania,is a,isola vulcanica\n",
    )
    records, stats = read_structured_csv(path)

    assert records == []
    assert stats["missing_columns"] == 3
    # A header-level refusal is reported, not silently reinterpreted.
    assert stats["records_yielded"] == 0
    assert stats["refused_rows"] == []


def test_wide_reader_maps_columns_to_declared_predicates(tmp_path):
    """Wide shape: each declared column is a predicate, the cell its object."""
    path = _write(
        tmp_path,
        "bacini.csv",
        "regione,fiume_principale,mare\n"
        "Lombardia,Po,Adriatico\n"
        "Toscana,,Tirreno\n",
    )
    records, stats = read_structured_csv(
        path,
        subject_column="regione",
        wide_predicates={
            "fiume_principale": "crosses",
            "mare": "flows_into",
        },
    )

    assert _triples(records) == [
        (1, "Lombardia", "crosses", "Po"),
        (1, "Lombardia", "flows_into", "Adriatico"),
        (2, "Toscana", "flows_into", "Tirreno"),
    ]
    assert stats["records_yielded"] == 3
    assert stats["rows_total"] == 2
    # A blank cell asserts nothing: counted, never dropped in silence.
    assert stats["empty_cells"] == 1
    assert stats["refused_rows"] == []


def test_wide_row_with_every_cell_blank_is_refused_not_dropped(tmp_path):
    path = _write(
        tmp_path,
        "bacini.csv",
        "regione,fiume_principale,mare\nPuglia,,\n",
    )
    records, stats = read_structured_csv(
        path,
        subject_column="regione",
        wide_predicates={
            "fiume_principale": "crosses",
            "mare": "flows_into",
        },
    )

    assert records == []
    assert stats["empty_cells"] == 2
    assert stats["empty_field"] == 1
    assert stats["refused_rows"] == [
        {"row": 1, "reason": RECORD_REFUSAL_EMPTY}]


def test_malformed_row_with_extra_cells_is_refused(tmp_path):
    path = _write(
        tmp_path,
        "extra.csv",
        "subject,predicate,object\nMarte,is_a,pianeta,extra\n",
    )
    records, stats = read_structured_csv(path)

    assert records == []
    assert stats["malformed_rows"] == 1
    assert stats["refused_rows"] == [
        {"row": 1, "reason": RECORD_REFUSAL_MALFORMED}]


def test_empty_subject_predicate_or_object_is_refused(tmp_path):
    path = _write(
        tmp_path,
        "empty.csv",
        "subject,predicate,object\n"
        ",is_a,pianeta\n"
        "Marte,,pianeta\n"
        "Marte,is_a,\n",
    )
    records, stats = read_structured_csv(path)

    assert records == []
    assert stats["empty_field"] == 3
    assert len(stats["refused_rows"]) == 3


def test_numeric_subject_or_object_is_refused(tmp_path):
    path = _write(
        tmp_path,
        "numeri.csv",
        "subject,predicate,object\n"
        "2024,is_a,anno\n"
        "Marte,is_a,2\n",
    )
    records, stats = read_structured_csv(path)

    assert records == []
    assert stats["numeric_field"] == 2
    assert {r["reason"] for r in stats["refused_rows"]} == {
        RECORD_REFUSAL_NUMERIC}


def test_in_file_duplicate_is_read_once_and_counted(tmp_path):
    path = _write(
        tmp_path,
        "duplicati.csv",
        "subject,predicate,object\n"
        "Parigi,capital of,Francia\n"
        " parigi , Capital Of , francia \n",
    )
    records, stats = read_structured_csv(path)

    assert _triples(records) == [(1, "Parigi", "capital of", "Francia")]
    assert stats["rows_total"] == 2
    assert stats["records_yielded"] == 1
    assert stats["duplicate_records"] == 1
    assert stats["refused_rows"] == [{"row": 2, "reason": "duplicate_record"}]


def test_duplicate_header_columns_are_refused(tmp_path):
    path = _write(
        tmp_path,
        "header.csv",
        "subject,subject,object\nMarte,Venere,pianeta\n",
    )
    records, stats = read_structured_csv(path)

    assert records == []
    # csv keeps only the LAST repeated column; the file is refused instead of
    # silently reading half the header.
    assert stats["duplicate_header_columns"] == 1
    assert stats["rows_total"] == 0
    assert stats["refused_rows"] == []


def test_ambiguous_wide_mapping_is_refused(tmp_path):
    path = _write(
        tmp_path,
        "ambiguo.csv",
        "regione,a,b\nLombardia,Po,Adriatico\n",
    )
    records, stats = read_structured_csv(
        path,
        subject_column="regione",
        wide_predicates={"a": "crosses", "b": "crosses"},
    )

    assert records == []
    assert stats["ambiguous_column_mapping"] == 1
    assert stats["rows_total"] == 0


def test_missing_columns_long_format(tmp_path):
    path = _write(
        tmp_path,
        "mancanti.csv",
        "entity,relation,target\nVulcania,is a,isola\n",
    )
    records, stats = read_structured_csv(path)

    assert records == []
    assert stats["missing_columns"] == 3


def test_missing_columns_wide_format(tmp_path):
    path = _write(
        tmp_path,
        "mancanti_wide.csv",
        "regione,fiume_principale\nLombardia,Po\n",
    )
    records, stats = read_structured_csv(
        path,
        subject_column="regione",
        wide_predicates={
            "fiume_principale": "crosses",
            "mare": "flows_into",
        },
    )

    assert records == []
    assert stats["missing_columns"] == 1


def test_empty_file_is_reported_explicitly_not_silently_accepted(tmp_path):
    path = _write(tmp_path, "vuoto.csv", "")
    records, stats = read_structured_csv(path)

    assert records == []
    assert stats["rows_total"] == 0
    # No header at all is a missing-columns report, not a success and not a
    # per-row refusal (there are no rows).
    assert stats["missing_columns"] == 3
    assert stats["refused_rows"] == []
    assert "error" not in stats


def test_open_failure_is_reported_explicitly(tmp_path):
    records, stats = read_structured_csv(str(tmp_path / "assente.csv"))

    assert records == []
    assert stats["error"].startswith("open_failed:")
    assert stats["missing_columns"] == 1
    assert stats["refused_rows"] == []


def test_long_format_counter_identity(tmp_path):
    path = _write(
        tmp_path,
        "identita.csv",
        "subject,predicate,object\n"
        "Parigi,capital of,Francia\n"      # 1 record
        "Roma,,Italia\n"                    # empty → refused
        "Marte,is_a,2024\n"                 # numeric object → refused
        "parigi,CAPITAL OF,francia\n",      # in-file duplicate → refused
    )
    records, stats = read_structured_csv(path)

    assert stats["rows_total"] == 4
    assert stats["records_yielded"] == 1
    # In long format every row yields exactly one record or one refusal.
    assert stats["rows_total"] == (
        stats["records_yielded"] + len(stats["refused_rows"]))
    # ... and every refusal increments exactly one counter.
    assert len(stats["refused_rows"]) == (
        stats["malformed_rows"]
        + stats["empty_field"]
        + stats["numeric_field"]
        + stats["duplicate_records"]
    )


def test_reader_is_read_only_and_deterministic(tmp_path):
    path = _write(
        tmp_path,
        "stabile.csv",
        "subject,predicate,object\n"
        "Parigi,capital of,Francia\n"
        ",is_a,x\n"
        "Marte,is_a,2024\n",
    )
    before = hashlib.sha256(open(path, "rb").read()).hexdigest()

    first_records, first_stats = read_structured_csv(path)
    second_records, second_stats = read_structured_csv(path)
    after = hashlib.sha256(open(path, "rb").read()).hexdigest()

    assert before == after  # reading never rewrites the source
    assert _triples(first_records) == _triples(second_records)
    assert first_stats == second_stats


# ── evidence — a reference to the row, never fabricated prose ───────────────

def test_record_evidence_round_trip():
    value = record_evidence(
        "tabella.csv", 7, "Marte", "is_a", "pianeta",
        row_text="Marte | is_a | pianeta")

    assert isinstance(value, SourceRecordEvidence)
    assert isinstance(value, str)
    assert str(value).startswith("[record:")
    parsed = parse_record_evidence(value)
    assert parsed == {
        "origin": "tabella.csv",
        "row": 7,
        "sha256": value.digest,
    }
    assert len(value.digest) == 16
    assert all(c in "0123456789abcdef" for c in value.digest)
    # The persisted value (plain str on disk) parses identically.
    assert parse_record_evidence(str(value)) == parsed


def test_record_evidence_distinguishes_rows_and_detects_edits():
    row1 = record_evidence("t.csv", 1, "Marte", "is_a", "pianeta")
    row2 = record_evidence("t.csv", 2, "Marte", "is_a", "pianeta")

    assert parse_record_evidence(row1)["row"] == 1
    assert parse_record_evidence(row2)["row"] == 2
    # Different rows produce different references even when the content is
    # identical: the row number is part of the reference.
    assert str(row1) != str(row2)
    # Same row, edited content → different digest (edits are detectable).
    edited = record_evidence(
        "t.csv", 1, "Marte", "is_a", "pianeta", row_text="Marte | is_a | luna")
    assert edited.digest != row1.digest
    # Identical inputs → identical reference (content-addressed).
    assert str(record_evidence("t.csv", 1, "Marte", "is_a", "pianeta")) == str(row1)


def test_record_evidence_origin_is_sanitized_not_ambiguous():
    value = record_evidence("a#b].csv", 1, "Marte", "is_a", "pianeta")

    # ``#`` and ``]`` delimit the marker, so they are substituted (declared and
    # idempotent); the parsed origin is the sanitized token, not a guess.
    assert value.origin == "a_b_.csv"
    assert parse_record_evidence(value)["origin"] == "a_b_.csv"
    assert str(value).count("#") == 2  # only the two delimiters


def test_parse_record_evidence_rejects_non_references():
    assert parse_record_evidence(None) is None
    assert parse_record_evidence("") is None
    assert parse_record_evidence("Marte è un pianeta.") is None
    assert parse_record_evidence(GeneratedText("Marte è un pianeta.")) is None
    assert parse_record_evidence("[record:x#row:1#sha256:abcd]") is None  # short
    assert parse_record_evidence("[record:x#row:one#sha256:abcdefgh]") is None
    assert parse_record_evidence(12345) is None
    assert parse_record_evidence("[record:x#row:1#sha256:ABCDEF12]") is None


# ── strict predicate policy — refused, counted, never downgraded ────────────

def test_unknown_header_is_refused_by_the_strict_policy(tmp_path):
    path = _write(
        tmp_path,
        "sconosciuto.csv",
        "subject,predicate,object\nMarte,levitates,acqua\n",
    )
    records, _ = read_structured_csv(path)
    kg = _guarded_kg()
    kae = _kae(kg)

    summary = submit_structured_records(kae, records, "sconosciuto.csv")

    assert summary["records_total"] == 1
    assert summary["candidates_submitted"] == 0
    assert summary["records_refused"] == 1
    assert summary["refusal_reasons"] == {
        RECORD_REFUSAL_UNKNOWN_PREDICATE: 1}
    assert summary["refused"] == [
        {"row": 1, "reason": RECORD_REFUSAL_UNKNOWN_PREDICATE}]
    # No metric bypass: nothing reached the store or the graph.
    assert kae.candidates.count() == 0
    assert kg.edges == []


def test_ambiguous_header_is_refused_not_resolved_by_guess(tmp_path):
    path = _write(
        tmp_path,
        "ambiguo_pred.csv",
        "subject,predicate,object\nRoma,of,Italia\n",
    )
    records, _ = read_structured_csv(path)
    kg = _guarded_kg()
    kae = _kae(kg)

    summary = submit_structured_records(kae, records, "ambiguo_pred.csv")

    assert summary["candidates_submitted"] == 0
    assert summary["refusal_reasons"] == {
        RECORD_REFUSAL_AMBIGUOUS_PREDICATE: 1}
    assert kae.candidates.count() == 0
    assert kg.edges == []


def test_alias_headers_are_admitted_through_the_inventory(tmp_path):
    path = _write(
        tmp_path,
        "alias.csv",
        "subject,predicate,object\n"
        "Parigi,capital of,Francia\n"
        "Roma,fa parte di,Italia\n"
        "Europa,contains,Italia\n",
    )
    records, _ = read_structured_csv(path)
    kg = _guarded_kg()
    kae = _kae(kg)

    summary = submit_structured_records(kae, records, "alias.csv")

    assert summary["candidates_submitted"] == 3
    assert summary["records_refused"] == 0
    # The predicate stored is the inventory predicate, not the raw header.
    triples = {
        (c.subject, c.predicate, c.object) for c in kae.candidates.all()}
    assert triples == {
        ("Parigi", "capital_of", "Francia"),
        ("Roma", "part_of", "Italia"),
        ("Europa", "contains", "Italia"),
    }


# ── submission accounting — the counters have to add up ─────────────────────

def test_submission_refusals_are_counted_and_published():
    kg = _guarded_kg()
    kae = _kae(kg)
    records = [
        StructuredRecord(row=1, subject="Parigi", predicate="capital_of",
                         object="Francia", row_text="Parigi | capital_of | Francia"),
        StructuredRecord(row=2, subject="Marte", predicate="levitates",
                         object="acqua", row_text="Marte | levitates | acqua"),
        StructuredRecord(row=3, subject="Roma", predicate="is_a",
                         object="", row_text="Roma | is_a | "),
        StructuredRecord(row=4, subject="Marte", predicate="is_a",
                         object="2", row_text="Marte | is_a | 2"),
    ]

    summary = submit_structured_records(kae, records, "misto.csv")

    assert summary["records_total"] == 4
    assert summary["candidates_submitted"] == 1
    assert summary["candidates_duplicated"] == 0
    assert summary["records_refused"] == 3
    assert summary["refusal_reasons"] == {
        RECORD_REFUSAL_UNKNOWN_PREDICATE: 1,
        RECORD_REFUSAL_EMPTY: 1,
        RECORD_REFUSAL_NUMERIC: 1,
    }
    assert [r["row"] for r in summary["refused"]] == [2, 3, 4]
    assert summary["records_without_evidence"] == 0
    # The pre-registered accounting identity.
    assert summary["records_total"] == (
        summary["candidates_submitted"]
        + summary["candidates_duplicated"]
        + summary["records_refused"]
        + summary["submission_refusals"].get("candidate_refused", 0)
    )


def test_cross_call_duplicate_is_confirmed_not_resubmitted(tmp_path):
    path = _write(
        tmp_path,
        "ripetuto.csv",
        "subject,predicate,object\nParigi,capital of,Francia\n",
    )
    records, _ = read_structured_csv(path)
    kg = _guarded_kg()
    kae = _kae(kg)

    first = submit_structured_records(kae, records, "ripetuto.csv")
    second = submit_structured_records(kae, records, "ripetuto.csv")

    assert first["candidates_submitted"] == 1
    assert second["candidates_submitted"] == 0
    assert second["candidates_duplicated"] == 1
    assert len(second["duplicate_ids"]) == 1
    assert kae.candidates.count() == 1
    stored = kae.candidates.all()[0]
    assert stored.source_hits >= 2


def test_reader_stats_travel_with_the_submission_summary(tmp_path):
    path = _write(
        tmp_path,
        "report.csv",
        "subject,predicate,object\n"
        "Parigi,capital of,Francia\n"
        ",is_a,x\n",
    )
    records, reader_stats = read_structured_csv(path)
    kg = _guarded_kg()
    kae = _kae(kg)

    summary = submit_structured_records(
        kae, records, "report.csv", reader_stats=reader_stats)

    assert summary["reader"]["rows_total"] == 2
    assert summary["reader"]["empty_field"] == 1
    assert "refused_rows" not in summary["reader"]
    assert summary["reader_refused"] == [
        {"row": 2, "reason": RECORD_REFUSAL_EMPTY}]


# ── end to end — validation consolidates the row reference as evidence ──────

def test_structured_validation_consolidates_with_record_evidence(tmp_path):
    path = _write(
        tmp_path,
        "tripla.csv",
        "subject,predicate,object\nPy,is_a,lingua\n",
    )
    records, _ = read_structured_csv(path)
    kg = _guarded_kg()
    kae = _kae(kg)

    summary = submit_structured_records(
        kae, records, "tripla.csv", validate=True)

    assert summary["records_without_evidence"] == 0
    assert summary["validation_states"]["validated"] >= 1

    matches = _record_edges(kg, "tripla.csv")
    assert matches, "consolidated edge must carry the row reference"
    edge, parsed = matches[0]
    assert parsed["row"] == 1
    assert len(parsed["sha256"]) == 16
    assert any(str(r).startswith("validated:") for r in (edge.rules or []))
    # The evidence is the record reference — never generated prose.
    for value in edge.evidence or []:
        assert not isinstance(value, GeneratedText)
        parsed_value = parse_record_evidence(value)
        if parsed_value is not None:
            assert parsed_value["origin"] == "tripla.csv"
