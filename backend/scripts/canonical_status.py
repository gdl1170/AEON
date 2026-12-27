"""Read-only status and drift verification for the canonical state (F-09).

The live ``backend/state.json`` is not a deterministic test fixture: an
authorised dev runtime rewrites it every ~30 s. This script keeps the
certification visible without reading the live blob as a test oracle:

  * ``status`` reports the live sha256, the hash certified in
    ``.audit_p0_hashes.json``, whether the tracked manifest still matches its
    pin, and the state of every pinned hash found in ``backend/tests``;
  * ``verify`` exits non-zero when the live blob drifted from the certified
    hash or the manifest no longer matches its pin (use in pre-release gates
    with the stack stopped / read-only).

It never writes any file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA = "aeon-canonical-status/1"
HERE = Path(__file__).resolve().parent
BACKEND = HERE.parent
REPO = BACKEND.parent
DEFAULT_STATE = BACKEND / "state.json"
DEFAULT_MANIFEST = BACKEND / "state.json.manifest"
DEFAULT_REGISTRY = REPO / ".audit_p0_hashes.json"
DEFAULT_PINS = BACKEND / "tests"

_HEX64 = r"([0-9a-f]{64})"
_PIN_PATTERNS = {
    "CERTIFIED_STATE": re.compile(rf'CERTIFIED_STATE\s*=\s*"{_HEX64}"'),
    "CERTIFIED_MANIFEST": re.compile(rf'CERTIFIED_MANIFEST\s*=\s*"{_HEX64}"'),
    "PINNED_CANONICAL_SHA256": re.compile(
        r'PINNED_CANONICAL_SHA256\s*=\s*\((.*?)\)', re.DOTALL),
}


def _sha256(path: Optional[str]) -> Optional[str]:
    if not path or not os.path.isfile(path):
        return None
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_registry(path: str) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _iter_pin_files(pins_path: str) -> List[Path]:
    p = Path(pins_path)
    if p.is_file():
        return [p]
    if p.is_dir():
        return sorted(p.glob("*.py"))
    return []


def _strip_comments(text: str) -> str:
    return "\n".join(line.split("#", 1)[0] for line in text.splitlines())


def collect_pins(pins_path: str, state_sha: Optional[str],
                 manifest_sha: Optional[str]) -> List[Dict[str, Any]]:
    """Extract hardcoded canonical hashes from test files (read-only)."""
    pins: List[Dict[str, Any]] = []
    for file_path in _iter_pin_files(pins_path):
        try:
            text = _strip_comments(file_path.read_text(encoding="utf-8"))
        except OSError:
            continue
        for constant, pattern in _PIN_PATTERNS.items():
            if constant == "CERTIFIED_MANIFEST":
                values = pattern.findall(text)
            elif constant == "PINNED_CANONICAL_SHA256":
                values = [m for block in pattern.findall(text)
                          for m in re.findall(_HEX64, block)]
            else:
                values = pattern.findall(text)
            target = manifest_sha if constant == "CERTIFIED_MANIFEST" else state_sha
            for value in values:
                pins.append({
                    "file": str(file_path),
                    "constant": constant,
                    "value": value,
                    "expected_for": "manifest" if constant == "CERTIFIED_MANIFEST" else "state",
                    "matches_current": value == target,
                })
    return pins


def status_report(*, state_path: str = str(DEFAULT_STATE),
                  manifest_path: str = str(DEFAULT_MANIFEST),
                  registry_path: str = str(DEFAULT_REGISTRY),
                  pins_path: str = str(DEFAULT_PINS)) -> Dict[str, Any]:
    registry = _read_registry(registry_path)
    current_state = _sha256(state_path)
    current_manifest = _sha256(manifest_path)
    certified = registry.get("_p0_state")
    registry_state_pin = registry.get("backend/state.json")
    pins = collect_pins(pins_path, current_state, current_manifest)
    manifest_pins = [p["value"] for p in pins if p["constant"] == "CERTIFIED_MANIFEST"]
    expected_manifest = manifest_pins[0] if manifest_pins else None

    state_info: Dict[str, Any] = {
        "path": str(state_path),
        "exists": os.path.isfile(state_path),
        "sha256": current_state,
        "size": os.path.getsize(state_path) if os.path.isfile(state_path) else None,
    }
    drift = bool(certified) and current_state != certified
    manifest_matches = bool(expected_manifest) and current_manifest == expected_manifest
    return {
        "schema": SCHEMA,
        "state": state_info,
        "certified_sha256": certified,
        "registry_state_pin": registry_state_pin,
        "registry_consistent": (
            bool(certified) and registry_state_pin == certified),
        "drift": drift,
        "manifest": {
            "path": str(manifest_path),
            "exists": os.path.isfile(manifest_path),
            "sha256": current_manifest,
            "expected": expected_manifest,
            "matches": manifest_matches,
        },
        "pins": pins,
        "stale_pins": [
            {"file": p["file"], "constant": p["constant"], "value": p["value"]}
            for p in pins if not p["matches_current"]
        ],
    }


def verify(report: Dict[str, Any]) -> tuple[bool, List[str]]:
    """Return (ok, reasons); ok is False whenever a certified artifact moved."""
    reasons: List[str] = []
    if not report["state"]["exists"]:
        reasons.append(f"state missing: {report['state']['path']}")
    if not report.get("certified_sha256"):
        reasons.append("no certified state hash in registry (_p0_state)")
    if report.get("drift"):
        reasons.append(
            "canonical state drift: current "
            f"{report['state']['sha256']} != certified {report['certified_sha256']}")
    if not report.get("registry_consistent"):
        reasons.append(
            "registry inconsistent: backend/state.json "
            f"{report.get('registry_state_pin')} != _p0_state {report.get('certified_sha256')}")
    if not report["manifest"]["exists"]:
        reasons.append(f"manifest missing: {report['manifest']['path']}")
    if not report["manifest"]["matches"]:
        reasons.append(
            "manifest mismatch: current "
            f"{report['manifest']['sha256']} != pinned {report['manifest']['expected']}")
    return not reasons, reasons


def _render_human(report: Dict[str, Any]) -> str:
    state = report["state"]
    manifest = report["manifest"]
    lines = [
        f"canonical: {state['path']}",
        f"current sha256: {state['sha256']} ({state['size']} B)",
        f"certified sha256: {report['certified_sha256']}",
        f"drift: {report['drift']}",
        f"manifest: {manifest['sha256']} (matches pin: {manifest['matches']})",
        f"pins: {len(report['pins'])} (stale: {len(report['stale_pins'])})",
    ]
    for stale in report["stale_pins"]:
        lines.append(
            f"  stale pin: {stale['constant']} in {stale['file']} = {stale['value']}")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", choices=["status", "verify"],
                        default="status")
    parser.add_argument("--state", default=str(DEFAULT_STATE))
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    parser.add_argument("--pins", default=str(DEFAULT_PINS))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    report = status_report(
        state_path=args.state, manifest_path=args.manifest,
        registry_path=args.registry, pins_path=args.pins,
    )
    ok, reasons = verify(report)
    if args.json:
        payload = dict(report)
        payload["verify_ok"] = ok
        payload["verify_reasons"] = reasons
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(_render_human(report))
        if not ok:
            print("verify failed:")
            for reason in reasons:
                print(f"  - {reason}")
        else:
            print("verify ok")
    if args.command == "verify":
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
