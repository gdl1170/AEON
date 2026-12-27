"""Semantic contract of the path-map in .audit_p0_hashes.json.

The registry mixes two value shapes under path-like keys, and they mean
different things. This module makes that distinction explicit and enforceable
instead of leaving it to be inferred from the raw JSON.

Contract A -- CURRENT PATH MAP
-----------------------------
A path key whose value is a 64-char hex STRING is a *pin*: the sha256 of the
certified blob for that path, i.e. the CURRENT certified state of the artifact.
It must equal `_p0_state` for the canonical, because there is exactly one
current certified canonical blob. A stale pin is not a harmless historical
record: it is a current claim about a superseded blob.

A path key whose value is an OBJECT is a *fingerprint*: an observation
(mtime + size + sha256) of the file at some past moment. It carries no
authority. It is not a pin and must never be read as one.

Explicit legacy entry
---------------------
`_p0_state` is the historical name for "the certified canonical blob". It is
retained as the authoritative key. A path-map pin is a duplicate expression of
the same fact, not an independent source of truth.

Precedence
----------
`_p0_state` wins. A path-map pin is a derived restatement that must agree; when
it disagrees, `_p0_state` is the authority and the pin is the defect. This
direction is deliberate: `_p0_state` is the key that every re-cert marker in the
registry has consistently updated, while the path-map pin was silently left
behind.

Why not the other readings
--------------------------
* HISTORICAL MAP -- rejected: it holds a single value, not a history, and that
  value tracked `_p0_state` for two consecutive commits after its introduction.
  Genuine history lives in dedicated `_p0_state_superseded_*` keys.
* LEGACY ALIAS -- rejected: an alias would be named as an alias. This key is the
  file's own path, and its value format is identical to `_p0_state`.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REGISTRY_PATH = os.path.join(REPO_ROOT, ".audit_p0_hashes.json")

CANONICAL_PATH_KEY = "backend/state.json"
AUTHORITATIVE_KEY = "_p0_state"

#: A pin is a bare 64-char lowercase hex sha256.
_PIN_RE = re.compile(r"\A[0-9a-f]{64}\Z")


def load_registry(path: str | None = None) -> dict:
    """Load the raw registry. Raises if the file is absent or malformed."""
    target = path or REGISTRY_PATH
    with open(target, encoding="utf-8") as handle:
        return json.load(handle)


@dataclass(frozen=True)
class RegistryVerdict:
    """Classification of the canonical path-map against `_p0_state`.

    Attributes
    ----------
    authority: the sha256 the registry declares as current certified canonical.
    pin: the value of the path-map key, or None if the key is absent.
    pin_kind: "pin" (bare hex), "fingerprint" (object), "absent", or
        "unexpected" (present but neither shape).
    consistent: True only when the pin is a hex string equal to the authority.
    detail: human-readable reason for the classification.
    """

    authority: str
    pin: str | None
    pin_kind: str
    consistent: bool
    detail: str


def classify_value(value: object) -> str:
    """Classify a registry value by shape.

    "pin"         -> bare 64-char hex sha256, an authority claim
    "fingerprint" -> object carrying an observation, no authority
    "absent"      -> None
    "unexpected"  -> any other shape
    """
    if value is None:
        return "absent"
    if isinstance(value, str):
        return "pin" if _PIN_RE.match(value) else "unexpected"
    if isinstance(value, dict):
        return "fingerprint"
    return "unexpected"


def classify(registry: dict | None = None, *, path: str | None = None) -> RegistryVerdict:
    """Classify the canonical path-map entry against `_p0_state`.

    Does not mutate its argument and does not write anything.
    """
    data = load_registry(path) if registry is None else registry

    if AUTHORITATIVE_KEY not in data:
        return RegistryVerdict(
            authority="",
            pin=None,
            pin_kind="absent",
            consistent=False,
            detail=f"{AUTHORITATIVE_KEY} missing: no authority declared in the registry",
        )

    authority = data[AUTHORITATIVE_KEY]
    if not _PIN_RE.match(authority):
        return RegistryVerdict(
            authority=authority,
            pin=None,
            pin_kind="absent",
            consistent=False,
            detail=f"{AUTHORITATIVE_KEY} is not a sha256 pin: {authority!r}",
        )

    raw = data.get(CANONICAL_PATH_KEY)
    kind = classify_value(raw)

    if kind == "absent":
        return RegistryVerdict(
            authority=authority,
            pin=None,
            pin_kind="absent",
            consistent=False,
            detail=(
                f"{CANONICAL_PATH_KEY} absent: the current path-map carries no pin, "
                f"so the certified canonical {authority[:16]} is not expressed per path"
            ),
        )

    if kind == "fingerprint":
        return RegistryVerdict(
            authority=authority,
            pin=None,
            pin_kind="fingerprint",
            consistent=False,
            detail=(
                f"{CANONICAL_PATH_KEY} holds a fingerprint object, not a pin: a "
                "fingerprint is an observation and never an authority claim"
            ),
        )

    if kind == "unexpected":
        return RegistryVerdict(
            authority=authority,
            pin=None,
            pin_kind="unexpected",
            consistent=False,
            detail=f"{CANONICAL_PATH_KEY} has an unrecognised value shape: {type(raw).__name__}",
        )

    pin = str(raw)
    if pin == authority:
        return RegistryVerdict(
            authority=authority,
            pin=pin,
            pin_kind="pin",
            consistent=True,
            detail=(
                f"path-map pin {pin[:16]} agrees with {AUTHORITATIVE_KEY} "
                f"{authority[:16]}: single current authority"
            ),
        )

    return RegistryVerdict(
        authority=authority,
        pin=pin,
        pin_kind="pin",
        consistent=False,
        detail=(
            f"AMBIGUOUS: {CANONICAL_PATH_KEY} pins {pin[:16]} as the current certified "
            f"blob, but {AUTHORITATIVE_KEY} declares {authority[:16]}. The pin is a "
            "current claim about a superseded blob; two implicit authorities disagree"
        ),
    )


@dataclass(frozen=True)
class RetentionCheck:
    """Whether a superseded blob remains recoverable in the registry."""

    digest: str
    recoverable: bool
    via: list[str] = field(default_factory=list)


def superseded_keys(registry: dict) -> dict[str, str]:
    """Every dedicated historical key, mapped to its digest."""
    out: dict[str, str] = {}
    for key, value in registry.items():
        if key.startswith("_p0_state_superseded") and isinstance(value, str) and _PIN_RE.match(value):
            out[key] = value
    return out


def retention(registry: dict, digest: str) -> RetentionCheck:
    """Check that `digest` is still recorded as a superseded record.

    Losing a superseded blob from the registry would silently rewrite history,
    so this must hold for every previously certified canonical.
    """
    found = sorted(k for k, v in superseded_keys(registry).items() if v == digest)
    if found:
        return RetentionCheck(digest=digest, recoverable=True, via=found)
    # It may still be named inside a re-cert marker even without its own key.
    for key, value in registry.items():
        if isinstance(value, str) and digest in value:
            found.append(key)
        elif isinstance(value, dict) and digest in json.dumps(value):
            found.append(key)
    found = sorted(set(found))
    if found:
        return RetentionCheck(digest=digest, recoverable=True, via=found)
    return RetentionCheck(digest=digest, recoverable=False, via=[])
