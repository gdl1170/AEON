"""Relative attribution for process-global observability traces.

Why this exists
---------------
``core.maintenance.capability_trace()`` is a *process-global* append-only list
(``core.maintenance._TRACE``) and is intentionally never reset: every authorised
maintenance write is traced for the life of the process. That is the correct
production behaviour — a test must not be able to wipe the audit trail.

The consequence for tests is that the trace belongs to the *process*, not to the
test. A test that asserts the absolute state of the trace therefore asserts on
events produced by whatever ran before it, and becomes order-dependent:

    launch_governance -> canonical_write_governance   -> FAIL
    canonical_write_governance -> launch_governance   -> PASS

The measured root cause was two absolute assertions
(``capability_trace() == []`` and ``len(capability_trace()) == 1``), not an
authorization defect: the refused write emitted nothing, and every capability in
the trace was legitimately issued by ``maintenance_admin``.

The contract
------------
Snapshot -> operation -> relative delta. Assert on the delta, never on the
absolute state. ``trace_delta`` gives back only the events produced *by the
current operation*:

- it does not modify, clear or reset any global state;
- it does not assume the trace is empty;
- it preserves order (no ``set()``, no length-only comparison);
- it is not a ``[-1]`` peek, so N events are all returned;
- it detects an unexpected capability, a missing capability, and a replaced or
  rewritten history.
"""

__all__ = ["TraceAttributionError", "trace_delta", "describe_trace"]


class TraceAttributionError(AssertionError):
    """The global trace is not an extension of the snapshot.

    Raised instead of silently returning a wrong delta: attribution would be
    unsound (the trace is a bounded ring buffer, so a snapshot older than
    ``_TRACE_LIMIT`` events can no longer be a prefix of it).
    """


def describe_trace(entries):
    """Readable one-entry-per-event rendering, for assertion messages."""
    return "[" + ", ".join(
        "{purpose!r}@{artifact}#{writer}".format(
            purpose=e.purpose, artifact=e.artifact, writer=e.writer)
        for e in entries
    ) + "]"


def trace_delta(before, after):
    """Return only the events appended between the two observations.

    ``before`` and ``after`` are snapshots (``tuple(capability_trace())``), not
    live views: pass copies, never the live list, so the helper cannot observe
    a mutation it did not make.

    Returns a ``list`` of the appended events, so the caller can compare it
    directly against ``[]`` for "this operation traced nothing".

    Raises ``TraceAttributionError`` if ``after`` is not ``before`` extended —
    that means history was truncated, rewritten or reordered, and no relative
    attribution is possible.
    """
    before = tuple(before)
    after = tuple(after)

    if len(after) < len(before):
        raise TraceAttributionError(
            "global trace shrank: {n_before} events before, {n_after} after "
            "({before} -> {after}). Attribution is unsound.".format(
                n_before=len(before), n_after=len(after),
                before=describe_trace(before[-3:]),
                after=describe_trace(after[-3:]),
            )
        )

    if after[:len(before)] != before:
        for index, (old, new) in enumerate(zip(before, after)):
            if old != new:
                raise TraceAttributionError(
                    "global trace diverged from the snapshot at index "
                    "{index}: expected {expected}, found {found}. "
                    "Attribution is unsound.".format(
                        index=index,
                        expected=describe_trace([old]),
                        found=describe_trace([new]),
                    )
                )
        raise TraceAttributionError(
            "global trace diverged from the snapshot: same length, different "
            "entries ({before} -> {after}). Attribution is unsound.".format(
                before=describe_trace(before[-3:]), after=describe_trace(after[-3:])
            )
        )

    return list(after[len(before):])
