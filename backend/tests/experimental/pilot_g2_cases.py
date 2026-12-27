"""EPIC G.2 — FROZEN pilot case set (acquisition-quality chain).

Frozen BEFORE the pilot run, so the before/after comparison is reproducible.

Separate from EPIC G's benchmark set (`cases.py`, G1-G6), which is NOT touched:
these are PILOT cases (PA*), used only by `pilot_g2.py` and the G.2 chain tests.

Design constraints (from the G.2 perimeter):

* the pilot document is registered through the REAL source-continuum route with
  the DEFAULT ``source_type="document"`` — the exact label that the demonstrated
  root cause mis-classified (``document:<origin>`` was scored as the generic
  default reliability instead of the ``document`` class);
* the pilot concept ("Vantora") and its relation objects must NOT overlap the
  EPIC G benchmark's G4 fragment space (``programmazione``/``orientata``/
  ``oggetti``), so G4 stays a pristine negative control;
* PA4 IS the G4 question (kept verbatim): the experimental mode must abstain on
  it BEFORE and AFTER the acquisition (no fabricated consolidation);
* PA5 is a second negative control: a concept that is NEVER acquired anywhere,
  so it must stay abstaining (proves the pilot never fabricates knowledge).

`expect` is derived from the DATA, never from an answer mode.
"""

# The pilot document (well-formed declarative Italian, real relations).
PILOT_CORPUS = [
    "Vantora è un framework di orchestrazione distribuita.",
    "Vantora supporta l isolamento dei processi.",
    "Vantora usa il protocollo Raft.",
    "Vantora implementa la tolleranza ai guasti.",
    "Vantora espone un interprete deterministico.",
]

PILOT_ORIGIN = "Vantora technical manual 2026"
PILOT_SOURCE_TYPE = "document"  # the DEFAULT; the demonstrated defect's label

# Relations the canonical extractor MUST produce from PILOT_CORPUS (frozen).
PILOT_RELATIONS = [
    ("Vantora", "is_a", "framework di orchestrazione distribuita"),
    ("Vantora", "supports", "l isolamento dei processi"),
    ("Vantora", "uses", "protocollo Raft"),
]

# The concept that acquisition must create/consolidate in the KG.
PILOT_CONCEPT = "Vantora"

CASES = [
    {
        "id": "PA1",
        "question": "cos'è Vantora?",
        "expect": "knowledge_after",  # insufficient before, knowledge after
        "reference": (
            "Vantora is absent from the canonical; after the pilot document is "
            "processed it must be a verified KG node"
        ),
    },
    {
        "id": "PA2",
        "question": "Vantora supporta l isolamento dei processi?",
        "expect": "knowledge_after",
        "reference": (
            "relation Vantora -> 'l isolamento dei processi' (supports) is "
            "produced by extraction and validated by the pipeline"
        ),
    },
    {
        "id": "PA3",
        "question": "cos'è Ultimate Raspberry?",
        "expect": "knowledge",  # consolidated control: must not regress
        "reference": (
            "node 'Ultimate Raspberry' verified; relations to Linux and Python "
            "consolidated (unchanged before/after the pilot)"
        ),
    },
    {
        "id": "PA4",
        "question": "Python supporta la programmazione orientata agli oggetti?",
        "expect": "ambiguous",  # = EPIC G G4 negative control, verbatim
        "reference": (
            "only non-consolidated fragment nodes exist; the experimental mode "
            "must abstain BEFORE and AFTER the pilot"
        ),
    },
    {
        "id": "PA5",
        "question": "cos'è Orovane?",
        "expect": "insufficient",  # never acquired anywhere
        "reference": (
            "no entity/relation in the graph and never acquired by the pilot; "
            "must stay abstaining (no fabrication)"
        ),
    },
]

NEGATIVE_CONTROL_IDS = ("PA4", "PA5")
