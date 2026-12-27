"""Regression guard for platform weakness #5 (431 silent `except Exception`).

The 155 `except Exception ...: pass` swallow-points in backend/core/ have been
instrumented to log_silent_error(...). This test guarantees they never come back
so silent failures cannot silently corrupt cognitive output again.
"""

import pathlib
import re

CORE = pathlib.Path(__file__).resolve().parent.parent / "core"

# `except Exception:` (optionally `as <v>`) immediately followed (any whitespace)
# by `pass` -> a truly silent swallow. `\s*` matches the newline+indent, so both
# same-line and next-line forms are caught. A `# comment` inline after the colon
# is also tolerated (defensive pragmas) — any of them followed by `pass` is a
# silent swallow.
SILENT_PASS = re.compile(
    r"except Exception(?: as \w+)?:\s*(?:#[^\n]*\n\s*)?pass\b"
)


def test_no_silent_except_pass_remain():
    offenders = []
    for p in sorted(CORE.rglob("*.py")):
        if "/__pycache__/" in p.as_posix():
            continue
        text = p.read_text()
        if "except Exception" in text and SILENT_PASS.search(text):
            offenders.append(p.relative_to(CORE.parent.parent))
    assert not offenders, f"silent `except Exception: pass` reintroduced in: {offenders}"
