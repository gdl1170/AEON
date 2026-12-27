"""Compact, lossless encoding of 1-D float arrays in the canonical state.

Arrays were stored as ``{"__numpy__": true, "data": [floats...]}`` and always
restored as float64. With ``AEON_COMPACT_STATE`` (default OFF) a 1-D array is
stored as the base64 of its little-endian float64 bytes
(``{"__numpy__": true, "b64f64": "..."}``): the restored array is bit-for-bit
the one the list format restores, and the decoder reads both formats
whatever the flag. Measured on a copy of the live state: 65.6 -> 48.2 MB,
json.dumps 0.58 -> 0.12 s (P1, 2026-12-05).

Rollback: a blob written with the flag on is not readable by code older than
this change; turn the flag off and re-save before downgrading.
"""
import json
import math

import numpy as np
import pytest

from core.persistence import _from_serializable, _to_serializable

FLAG = "AEON_COMPACT_STATE"


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(FLAG, "1")


@pytest.fixture
def off(monkeypatch):
    monkeypatch.delenv(FLAG, raising=False)


def _vectors():
    rng = np.random.default_rng(7)
    yield rng.standard_normal(384)
    yield np.tanh(rng.standard_normal(64)) * 1e-300
    yield np.array([0.0, -0.0, 1.0, -1.0, 1e308, -1e-308, math.pi])
    yield rng.standard_normal(384).astype(np.float32)
    yield np.array([], dtype=np.float64)


def _old_restore(arr):
    """What the list format restores: float64 of the JSON list."""
    return np.array(json.loads(json.dumps(arr.tolist())), dtype=np.float64)


def test_flag_off_keeps_the_list_format(off):
    a = np.arange(5, dtype=np.float64) / 3
    assert _to_serializable(a) == {"__numpy__": True, "data": a.tolist()}


def test_flag_on_uses_the_compact_key(on):
    enc = _to_serializable(np.arange(4, dtype=np.float64))
    assert set(enc) == {"__numpy__", "b64f64"}


@pytest.mark.parametrize("idx", range(5))
def test_flag_on_restores_bit_for_bit_what_the_list_format_restores(on, idx):
    arr = list(_vectors())[idx]
    enc = json.loads(json.dumps(_to_serializable(arr)))
    got = _from_serializable(enc)
    want = _old_restore(arr)
    assert got.dtype == np.float64 and got.shape == want.shape
    assert got.tobytes() == want.tobytes()
    assert got.flags.writeable


def test_nan_and_inf_survive(on):
    arr = np.array([np.nan, np.inf, -np.inf, 2.5])
    got = _from_serializable(json.loads(json.dumps(_to_serializable(arr))))
    assert np.array_equal(got, arr, equal_nan=True)


def test_two_dimensional_arrays_keep_the_list_format(on):
    a = np.ones((2, 3))
    assert _to_serializable(a) == {"__numpy__": True, "data": a.tolist()}


def test_decoder_reads_the_list_format_whatever_the_flag(on):
    assert _from_serializable({"__numpy__": True, "data": [1.0, 2.0]}).tolist() == [1.0, 2.0]


def test_decoder_reads_the_compact_format_with_the_flag_off(on, monkeypatch):
    enc = _to_serializable(np.array([1.5, -2.25]))
    monkeypatch.delenv(FLAG, raising=False)
    assert _from_serializable(enc).tolist() == [1.5, -2.25]


@pytest.mark.parametrize("value", ["", "0", "no", "off", "2"])
def test_unrecognised_values_leave_the_flag_off(monkeypatch, value):
    monkeypatch.setenv(FLAG, value)
    assert "data" in _to_serializable(np.zeros(3))


def test_json_default_hook_uses_the_same_encoding(on):
    blob = json.dumps({"v": np.array([0.1, 0.2])}, default=_to_serializable)
    assert "b64f64" in blob
    assert _from_serializable(json.loads(blob)["v"]).tolist() == [0.1, 0.2]
