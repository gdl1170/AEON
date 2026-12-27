"""RC-8 / FASE 2 — the attr-assignment detector's known limit, pinned.

The hidden-path authority detector (``core/fase516.py``,
``HiddenAuthorityDetector`` / ``KIND_ATTR_ASSIGNMENT``) is **textual**: its regex
``\\.verified\\s*=\\s*`` does not skip string literals. A *description string*
that embeds the token (for example a metric ``fonte`` field) is therefore
reported as an ``UNKNOWN`` hidden path, which drives ``unknown_paths > 0`` and
blocks the release-candidate gate (``fase518.RepositoryIntegrityAudit``).

The concrete occurrence was remediated by REWORDING the description in
``backend/api/routes/knowledge.py`` (remedy "c" of the registry cluster
``authority-detector-false-unknown``) — no threshold lowered, no detector
weakened, value computation unchanged. The **detector defect itself** (matching
inside string literals) stays OPEN: the principled remedy is to make the
detector ignore matches inside literals. Scope measured 2026-10-19: the detector
lives in ``core/fase516.py``, which is **not** in ``PROTECTED_FILES_BASELINE``,
so the principled fix is a governed change but not a baseline recert.

This module:

1. pins the CURRENT (imperfect) behaviour on a synthetic file — the tripwire:
   if the detector is fixed (literals skipped) it goes RED and forces the
   registry cluster to be re-reviewed and closed;
2. documents that the detector cannot distinguish an assignment from a string;
3. is the regression gate for remedy (c): the real tree reports zero UNKNOWN and
   the release integrity audit passes.

None of this writes inside the repository or touches the canonical.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

_BACKEND = Path(__file__).resolve().parents[1]
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from core import fase516  # noqa: E402

_ATTR_ASSIGNMENT_RX = re.compile(r"\.(?:consolidated|ephemeral)\s*=\s*|\.verified\s*=\s*")


def _scan(paths):
    return fase516.HiddenAuthorityDetector().scan(tuple(str(p) for p in paths))


def _attr(paths):
    return [f for f in _scan(paths) if f.kind == fase516.KIND_ATTR_ASSIGNMENT]


# ─────────────────────────────────────────────────────────────────────────────
# 1. Known limit — pinned, not hidden
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize(
    "source_line",
    [
        '        return {"fonte": "conteggio n.verified == False"},',
        '    note = "the field n.verified = False is a description, not a write"',
        "    label = 'the node.ephemeral = 0 means the window is empty'",
    ],
)
def test_detector_flags_a_match_inside_a_string_literal_known_limit(tmp_path, source_line):
    """KNOWN LIMIT (registry cluster ``authority-detector-false-unknown``, OPEN).

    A description string carrying the token is reported as an UNKNOWN hidden
    path. This documents the defect; it does NOT endorse it. When the detector
    is taught to skip string literals this test must become RED.
    """
    synthetic = tmp_path / "synthetic_metric_description.py"
    synthetic.write_text("def build():\n" + source_line + "\n", encoding="utf-8")

    attr = _attr([synthetic])

    assert attr, (
        "detector no longer matches the token inside a string literal — the "
        "known limit has been FIXED; re-review the registry cluster "
        "authority-detector-false-unknown and retire this tripwire"
    )
    assert attr[0].authority_level == fase516.CLASS_UNKNOWN
    assert attr[0].line == 2


def test_detector_is_still_textual_and_ignores_the_ast(tmp_path):
    """The classifier does not consult the AST: the same token inside a real
    assignment and inside a string are indistinguishable to it. This is the
    precise reason the defect exists."""
    a = tmp_path / "real_assignment.py"
    a.write_text("def f(node):\n    node.verified = True\n", encoding="utf-8")
    b = tmp_path / "inside_a_string.py"
    b.write_text('def f():\n    return "node.verified = True"\n', encoding="utf-8")

    fa, fb = _attr([a]), _attr([b])
    assert fa and fb, "both occurrences must be matched by the textual detector"
    assert fa[0].pattern == fb[0].pattern, (
        "the detector cannot tell the two apart — the string case is a false "
        "positive that the pattern alone cannot avoid"
    )


# ─────────────────────────────────────────────────────────────────────────────
# 2. Remedy (c) — scope and invariants
# ─────────────────────────────────────────────────────────────────────────────

def test_remedy_c_scope_is_outside_the_protected_baseline():
    """Honest scope: remedy (c) rewrote a description in a NON-protected route;
    the detector defect itself lives in ``core/fase516.py``, which is ALSO not
    in the protected baseline. Recorded so no reader assumes a protected-file
    change was needed (measured 2026-10-19)."""
    from core import fase518

    baseline = getattr(fase518, "PROTECTED_FILES_BASELINE", {})
    assert "backend/api/routes/knowledge.py" not in baseline
    assert "backend/core/fase516.py" not in baseline


def test_remedy_c_reworded_a_description_without_changing_the_metric_value():
    """The metric VALUE is still computed from ``node.verified``; only the
    description string was reworded. This is the separation the fix had to
    preserve: never derive the datum from the label, never derive the label from
    the datum. Tripwire: re-inserting the token turns this RED (as does the
    real-repo gate)."""
    src = (_BACKEND / "api/routes/knowledge.py").read_text(encoding="utf-8")

    assert "unverified = sum(1 for n in kg.nodes.values() if not n.verified)" in src, (
        "the non_verificati value must still come from node.verified"
    )
    assert "conteggio nodi con verified == False" in src, "reworded description missing"
    assert _ATTR_ASSIGNMENT_RX.search(src) is None, (
        "an attribute-assignment-looking token is back in knowledge.py; the "
        "release gate would go BLOCKED again"
    )


# ─────────────────────────────────────────────────────────────────────────────
# 3. Regression gate — the real repo is clean after remedy (c)
# ─────────────────────────────────────────────────────────────────────────────

def test_real_repo_has_no_unknown_hidden_paths_after_remedy_c():
    """The real tree must report zero UNKNOWN and zero UNSAFE. Positive gate:
    re-introducing the token anywhere in the scanned roots turns it RED."""
    findings = fase516.scan_hidden_paths()
    unknown = [f for f in findings if f.authority_level == fase516.CLASS_UNKNOWN]
    unsafe = [f for f in findings if f.authority_level == fase516.CLASS_UNSAFE]

    assert unsafe == [], f"real hidden write(s): {[f.to_dict() for f in unsafe]}"
    assert unknown == [], f"unclassified hidden path(s): {[f.to_dict() for f in unknown]}"


def test_release_integrity_gate_passes_on_the_real_repo():
    """The consequence of remedy (c): fase518's integrity audit passes."""
    from core import fase518

    report = fase518.RepositoryIntegrityAudit().run()
    assert report["unknown_paths"] == 0
    assert report["unsafe_paths"] == 0
    assert report["checks"]["no_direct_writes"] is True
    assert report["integrity_pass"] is True
