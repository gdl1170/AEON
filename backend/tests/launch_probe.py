"""Launch probe — boots AEON in an isolated subprocess and reports the contract.

Invoked as a script by ``test_launch_governance.py`` (never collected by pytest:
the filename does not match ``python_files``). Same discipline as the certified
boot probes: **copy -> SAVE_PATH re-point -> import -> assert path**, with the
policy under test passed by the caller so the probe can run in BUG MODE (no
declaration at all) and FIXED MODE (explicitly declared).

Prints one JSON object on stdout, prefixed by ``LAUNCH_PROBE_JSON=`` so the log
noise of the boot cannot confuse the parse.
"""

import hashlib
import json
import os
import shutil
import sys
import tempfile
import time

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def stat_line(path: str) -> dict:
    return {"sha256": sha256(path), "size": os.path.getsize(path),
            "mtime": int(os.path.getmtime(path))}


def main() -> int:
    source = sys.argv[1]                      # canonical to copy
    policy_env = sys.argv[2] if len(sys.argv) > 2 else ""   # "" == declare nothing
    hold_seconds = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
    probe_second = len(sys.argv) > 4 and sys.argv[4] == "second"

    sys.path.insert(0, BACKEND)
    sys.path.insert(0, os.path.join(BACKEND, "tests"))

    # BUG MODE = the environment the operator gets from a plain launcher that
    # declares nothing. Set nothing at all, and actively clear any inherited
    # value so the probe cannot accidentally inherit the suite's declaration.
    os.environ.pop("AEON_PERSISTENCE_POLICY", None)
    if policy_env:
        os.environ["AEON_PERSISTENCE_POLICY"] = policy_env

    tmp = tempfile.mkdtemp(prefix="launch_probe_")
    copy = os.path.join(tmp, "state.json")
    shutil.copy2(source, copy)
    before = stat_line(copy)

    import m8_isolation

    m8_isolation.isolate(tmp)

    import core.persistence as persistence

    persistence.SAVE_PATH = copy
    persistence._ASSET_DIR = os.path.join(tmp, "state_assets")
    assert persistence.SAVE_PATH == copy, "SAVE_PATH was not re-pointed"
    assert sha256(copy) == before["sha256"], "copy is not byte-identical to the source"

    import core.launch_policy as lp

    report: dict = {
        "probe_second_writer": probe_second,
        "pid": os.getpid(),
        "policy_env": os.environ.get("AEON_PERSISTENCE_POLICY"),
        "save_path_is_copy": persistence.SAVE_PATH == copy,
        "before": before,
    }

    import main as aeon_main

    report["save_path_after_import"] = persistence.SAVE_PATH == copy
    report["policy_resolved"] = lp.persistence_policy()
    report["policy_recognised"] = lp.policy_recognised()

    if hold_seconds > 0:
        from fastapi.testclient import TestClient

        with TestClient(aeon_main.app) as client:
            health = client.get("/health").json()
            report["health"] = {
                k: health.get(k) for k in (
                    "persistence_policy", "canonical_write_capability",
                    "canonical_writer_lock", "canonical_write_incumbent_pid",
                    "canonical_write_refusals", "maintenance_mode")
            }
            # Optional second-runtime probe: while THIS process holds (or fails to
            # hold) the writer lock, a concurrent writer is attempted.
            if probe_second:
                report["second_writer"] = _second_writer(copy)
            time.sleep(hold_seconds)
    report["after"] = stat_line(copy)
    report["lock_file_exists"] = os.path.exists(copy + lp.WRITER_LOCK_SUFFIX)
    report["launch"] = lp.launch_report()
    report["drifted"] = report["after"]["sha256"] != before["sha256"]

    print("LAUNCH_PROBE_JSON=" + json.dumps(report, sort_keys=True))
    return 0


def _second_writer(save_path: str) -> dict:
    """A second, independent process attempts the same canonical writer role."""
    import subprocess

    script = (
        "import json,sys;sys.path.insert(0,%r);"
        "import core.launch_policy as lp;"
        "ok,reason=lp.acquire_canonical_writer_lock(%r,owner='second');"
        "print('SECOND='+json.dumps({'acquired':ok,'reason':reason}))"
        % (BACKEND, save_path)
    )
    env = dict(os.environ)
    env["AEON_PERSISTENCE_POLICY"] = "authorised"
    out = subprocess.run([sys.executable, "-c", script], env=env,
                         capture_output=True, text=True, timeout=120)
    for line in out.stdout.splitlines():
        if line.startswith("SECOND="):
            return json.loads(line[len("SECOND="):])
    return {"acquired": None, "reason": "probe_failed", "stderr": out.stderr[-400:]}


if __name__ == "__main__":
    raise SystemExit(main())
