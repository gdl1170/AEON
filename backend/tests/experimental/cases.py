"""EPIC G — frozen question set (shared by the benchmark script and the tests).

The set is deliberately SMALL and FROZEN so the comparison is reproducible.

`expect` is a reference derived from the DATA (inspected read-only on the
canonical state), never from either answer mode:

  knowledge    : the consolidated KG really contains the concept/relation
  ambiguous    : only NON-consolidated fragments exist for the relation
  insufficient : no entity/relation in the graph at all
"""

CASES = [
    {
        "id": "G1",
        "question": "cos'è il Python?",
        "expect": "knowledge",
        "reference": (
            "node 'Python' is verified; relation Python->Ultimate Raspberry "
            "is consolidated"
        ),
    },
    {
        "id": "G2",
        "question": "cos'è Ultimate Raspberry?",
        "expect": "knowledge",
        "reference": (
            "node 'Ultimate Raspberry' verified; relations to Linux and to "
            "Python consolidated"
        ),
    },
    {
        "id": "G3",
        "question": "Ultimate Raspberry è basato su Linux?",
        "expect": "knowledge",
        "reference": (
            "consolidated relation Ultimate Raspberry -> 'basato su Linux' "
            "exists (stored as is_a)"
        ),
    },
    {
        "id": "G4",
        "question": "Python supporta la programmazione orientata agli oggetti?",
        "expect": "ambiguous",
        "reference": (
            "only fragment nodes exist ('orientata','oggetti','programmazione'), "
            "NOT consolidated"
        ),
    },
    {
        "id": "G5",
        "question": "zqxv wumble riede plandorf quantistico inverso",
        "expect": "insufficient",
        "reference": "no entity/relation in the graph",
    },
    {
        "id": "G6",
        "question": "qual è la capitale del pianeta Xylos?",
        "expect": "insufficient",
        "reference": "no entity/relation in the graph",
    },
]

FRAGMENT_CASE_ID = "G4"          # unfiltered R12 fabricates here; filtered abstains
CONSOLIDATED_CASE_ID = "G2"      # relation-rich consolidated case
