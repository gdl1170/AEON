"""EPIC G.2 — A/B instrument: run the SAME pilot with the producer fix neutralised.

Non-destructive: monkeypatches `core.knowledge_extraction._apply_source_class`
to a no-op BEFORE the app boots (the call sites resolve it as a module global at
call time), so the working tree is never modified. If the pilot then fails to
acquire, the fix is proven causal.
"""
import sys

sys.path.insert(0, "/Users/g_dl/AEON")
sys.path.insert(0, "/Users/g_dl/AEON/backend")

import core.knowledge_extraction as ke  # noqa: E402

ke._apply_source_class = lambda candidate, source: None

sys.path.insert(0, "/Users/g_dl/AEON/backend/tests/experimental")

import pilot_g2  # noqa: E402

pilot_g2.run()
