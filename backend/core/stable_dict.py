"""A dict that can be iterated while another thread adds to it.

Learning runs in a worker thread and the request handlers walk the same
containers: iterating a plain dict then raises "dictionary changed size during
iteration" (it made a book upload fail, 2026-11). ``list(dict view)`` is a
single C call, so every iteration here walks a consistent snapshot.
"""

from __future__ import annotations


class StableDict(dict):
    def __iter__(self):
        return iter(list(dict.keys(self)))

    def keys(self):
        return dict.fromkeys(list(dict.keys(self))).keys()

    def values(self):
        return list(dict.values(self))

    def items(self):
        return list(dict.items(self))
