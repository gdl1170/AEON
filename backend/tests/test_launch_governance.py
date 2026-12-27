"""Runtime launch governance — the canonical writer must be a declared role.

The historical incident was never "AEON writes". It was that *executing a script*
silently produced a canonical writer, so a plain ``./run.sh`` invalidated a
certification every 30 seconds. ``core.launch_policy`` closes that: an undeclared
runtime is READ-ONLY, and an authorised runtime proves it by holding an exclusive
``flock`` on the canonical for its whole lifetime.

What these tests pin
--------------------
* **fail-closed resolution** — absent, misspelled and hostile values all resolve
  to ``read_only``; a typo can never escalate to writer;
* **the gate is the single choke-point** — ``AEONState.persist`` consults the
  launch contract *before* maintenance, and neither gate can be bypassed by the
  other (``force=True`` still authorises nothing);
* **real behaviour, not a variable** — the launch canary boots AEON in a
  subprocess and asserts on the canonical's sha256+size, not on an env var;
* **single stack** — a second live runtime is refused with
  ``canonical_writer_contended``, and a killed writer leaves no stale lock, so a
  restart is safe;
* **no stale policy** — the policy is resolved at call time, so a toggle is
  observed immediately (the defect class this epic exists to remove).

Isolation: every test writes only under pytest's own tmp copy of the canonical
(conftest redirects ``SAVE_PATH``); the live blob is fingerprinted before and
after the module and asserted byte-identical.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys

import pytest

from core import launch_policy as lp
from core import state_artifacts
from core.state_manager import get_state
from tests.trace_delta import describe_trace, trace_delta

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE_CANONICAL = os.path.join(BACKEND, "state.json")
PROBE = os.path.join(BACKEND, "tests", "launch_probe.py")
REPO_ROOT = os.path.dirname(BACKEND)


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _fingerprint(path: str) -> tuple:
    return _sha256(path), os.path.getsize(path)


def _payload_marker(path: str):
    """The durable payload, not the digest.

    A digest cannot tell "the file was rewritten with identical content" from
    "the file was never touched", which is exactly the distinction these tests
    are about.
    """
    with open(path, encoding="utf-8") as fh:
        return json.load(fh).get("system_state", {}).get("neuron_count")


@pytest.fixture(autouse=True)
def _clean_launch_state(monkeypatch, tmp_path):
    """Every test starts from a declared role and no held lock."""
    from core.maintenance import set_maintenance_mode

    lp.reset_launch_policy()
    set_maintenance_mode(False)
    lp.reset_refusal_counts()
    import core.persistence as persistence

    persistence.SAVE_PATH = str(tmp_path / "state.json")
    persistence._ASSET_DIR = str(tmp_path / "state_assets")
    os.makedirs(persistence._ASSET_DIR, exist_ok=True)
    with open(persistence.SAVE_PATH, "w", encoding="utf-8") as fh:
        json.dump({"system_state": {"neuron_count": 7}, "_meta": {}}, fh)
    yield
    lp.reset_launch_policy()
    set_maintenance_mode(False)


def _persist(force: bool = False):
    get_state().persist(force=force)


# ── policy resolution: fail-closed ─────────────────────────────────────────


def test_undeclared_launch_is_not_a_writer(monkeypatch):
    """The regression this epic exists for: no declaration => no writer."""
    monkeypatch.delenv("AEON_PERSISTENCE_POLICY", raising=False)
    lp.reset_launch_policy()
    assert lp.persistence_policy() == lp.READ_ONLY
    assert lp.policy_recognised() is True
    assert lp.is_canonical_writer() is False


@pytest.mark.parametrize("hostile", [
    "authrised",       # the typo an operator actually types
    "AUTHORSIZED",     # ...and a misspelling of the US spelling
    "true",            # a plausible guess that is not the contract
    "1",
    "persist",         # the flag name, not the policy value
])
def test_unrecognised_value_never_escalates_to_writer(monkeypatch, hostile):
    monkeypatch.setenv("AEON_PERSISTENCE_POLICY", hostile)
    lp.reset_launch_policy()
    assert lp.is_canonical_writer() is False
    allowed, reason = lp.authorize_launch_write(writer="test")
    assert allowed is False
    assert reason == "launch_policy_unrecognised"
    assert lp.policy_recognised() is False


def test_blank_value_is_undeclared_not_unrecognised(monkeypatch):
    """``AEON_PERSISTENCE_POLICY=`` is absence of a declaration, not a mistake."""
    monkeypatch.setenv("AEON_PERSISTENCE_POLICY", "")
    lp.reset_launch_policy()
    assert lp.persistence_policy() == lp.READ_ONLY
    assert lp.policy_recognised() is True


@pytest.mark.parametrize("value,expected", [
    ("read_only", lp.READ_ONLY), ("readonly", lp.READ_ONLY),
    ("read-only", lp.READ_ONLY), ("ro", lp.READ_ONLY), ("off", lp.READ_ONLY),
    ("authorised", lp.AUTHORISED), ("authorized", lp.AUTHORISED),
    ("AUTHORIZED", lp.AUTHORISED), (" Authorised ", lp.AUTHORISED),
    ("writer", lp.AUTHORISED), ("write", lp.AUTHORISED),
])
def test_accepted_spellings_resolve(monkeypatch, value, expected):
    monkeypatch.setenv("AEON_PERSISTENCE_POLICY", value)
    lp.reset_launch_policy()
    assert lp.persistence_policy() == expected
    assert lp.policy_recognised() is True


def test_policy_is_read_at_call_time_so_it_cannot_go_stale(monkeypatch):
    """A module-level snapshot is the defect class being removed."""
    monkeypatch.delenv("AEON_PERSISTENCE_POLICY", raising=False)
    lp.reset_launch_policy()
    assert lp.is_canonical_writer() is False
    monkeypatch.setenv("AEON_PERSISTENCE_POLICY", "authorised")
    assert lp.is_canonical_writer() is True
    monkeypatch.setenv("AEON_PERSISTENCE_POLICY", "read_only")
    assert lp.is_canonical_writer() is False


def test_programmatic_override_is_explicit_and_validated():
    assert lp.set_persistence_policy("authorised") == lp.AUTHORISED
    assert lp.is_canonical_writer() is True
    with pytest.raises(ValueError):
        lp.set_persistence_policy("escritta")
    assert lp.set_persistence_policy(None) == lp.persistence_policy()


# ── the gate ───────────────────────────────────────────────────────────────


def test_authorised_runtime_claims_the_lock_on_first_write(monkeypatch):
    """The claim is lazy, so *every* write path is covered, not just the HTTP boot.

    The lock is taken inside ``persist`` itself rather than only at boot: a
    runtime that was authorised programmatically, or whose SAVE_PATH was
    re-pointed after boot, still has to prove it owns the canonical before a
    single byte is written.
    """
    monkeypatch.setenv("AEON_PERSISTENCE_POLICY", "authorised")
    lp.reset_launch_policy()
    import core.persistence as persistence

    assert lp.writer_lock_held() is False
    get_state().state.neuron_count += 1
    _persist(force=True)
    assert lp.writer_lock_held() is True
    get_state().flush(timeout=30)
    assert _payload_marker(persistence.SAVE_PATH) is not None


def test_authorised_runtime_contended_by_a_live_writer_never_writes(tmp_path,
                                                                    monkeypatch):
    """The decisive single-stack property: two authorised runtimes, one writer.

    The incumbent holds the flock in another live process; this runtime is
    declared authorised and still must not write, and the refusal must name the
    real cause instead of the benign "not claimed yet".
    """
    save_path = str(tmp_path / "state.json")
    incumbent = subprocess.Popen(
        [sys.executable, "-c",
         "import sys,time;sys.path.insert(0,%r);"
         "import core.launch_policy as lp;"
         "lp.acquire_canonical_writer_lock(%r);"
         "print('HELD', flush=True); time.sleep(120)" % (BACKEND, save_path)],
        stdout=subprocess.PIPE, text=True,
        env=dict(os.environ, AEON_PERSISTENCE_POLICY="authorised"))
    try:
        assert incumbent.stdout.readline().strip() == "HELD"
        monkeypatch.setenv("AEON_PERSISTENCE_POLICY", "authorised")
        lp.reset_launch_policy()
        import core.persistence as persistence

        persistence.SAVE_PATH = save_path
        with open(save_path, "w", encoding="utf-8") as fh:
            json.dump({"system_state": {"neuron_count": 7}}, fh)
        before = _fingerprint(save_path)

        _persist(force=True)

        assert _fingerprint(save_path) == before, "a second runtime wrote the canonical"
        assert lp.writer_lock_held() is False
        assert lp.refusal_counts().get("canonical_writer_contended") == 1
        assert lp.last_lock_refusal()["incumbent_pid"] == incumbent.pid
    finally:
        incumbent.kill()
        incumbent.wait(timeout=60)


def test_read_only_refuses_even_a_forced_shutdown_flush(monkeypatch):
    monkeypatch.delenv("AEON_PERSISTENCE_POLICY", raising=False)
    lp.reset_launch_policy()
    import core.persistence as persistence

    before = _fingerprint(persistence.SAVE_PATH)
    _persist(force=True)          # what main.py's shutdown loop does
    assert _fingerprint(persistence.SAVE_PATH) == before
    assert lp.refusal_counts().get("launch_read_only") == 1


def test_authorised_writer_actually_writes(monkeypatch):
    """The declared writer must still write: the contract is not a blanket freeze."""
    monkeypatch.setenv("AEON_PERSISTENCE_POLICY", "authorised")
    lp.reset_launch_policy()
    import core.persistence as persistence

    get_state().state.neuron_count = 4242   # payload, not just _meta
    _persist(force=True)
    get_state().flush(timeout=30)
    assert _payload_marker(persistence.SAVE_PATH) == 4242


@pytest.mark.parametrize("policy,maintenance,expect_write,expect_refusal", [
    ("read_only", False, False, "launch_read_only"),
    ("read_only", True, False, "launch_read_only"),
    ("authorised", False, True, None),
    ("authorised", True, False, None),   # maintenance_freeze, counted by maintenance
])
def test_launch_and_maintenance_gates_compose(monkeypatch, policy, maintenance,
                                              expect_write, expect_refusal):
    """Both gates hold; neither can be escalated through the other."""
    from core.maintenance import set_maintenance_mode

    monkeypatch.setenv("AEON_PERSISTENCE_POLICY", policy)
    lp.reset_launch_policy()
    set_maintenance_mode(maintenance)
    import core.persistence as persistence

    get_state().state.neuron_count = 99
    before = _fingerprint(persistence.SAVE_PATH)
    _persist(force=True)
    get_state().flush(timeout=30)
    wrote = _fingerprint(persistence.SAVE_PATH) != before
    assert wrote is expect_write, (
        f"policy={policy} maintenance={maintenance}: expected "
        f"write={expect_write}, got {wrote}")
    if expect_refusal:
        assert lp.refusal_counts().get(expect_refusal) == 1


def test_maintenance_capability_does_not_confer_a_launch_role(monkeypatch):
    """A maintenance capability is not a launch declaration.

    The two governance halves are independent on purpose: the capability answers
    "may this write *now*?", the launch policy answers "may this process write at
    all?". Holding one must not imply the other.

    The trace assertion is relative (snapshot -> operation -> delta): this test
    legitimately *emits* a capability — ``maintenance_admin`` traces every
    authorised use by design, and this one is refused by the launch policy, so
    nothing lands on disk. It must attribute that emission to itself and not to
    whatever ran before it in the process.
    """
    from core.maintenance import capability_trace, set_maintenance_mode
    from core.state_manager import maintenance_admin

    monkeypatch.delenv("AEON_PERSISTENCE_POLICY", raising=False)
    lp.reset_launch_policy()
    set_maintenance_mode(True)
    import core.persistence as persistence

    before = _fingerprint(persistence.SAVE_PATH)
    trace_before = tuple(capability_trace())
    with maintenance_admin("test: capability must not imply a writer"):
        _persist(force=True)
    traced = trace_delta(trace_before, tuple(capability_trace()))
    assert _fingerprint(persistence.SAVE_PATH) == before
    assert lp.refusal_counts().get("launch_read_only") == 1
    assert len(traced) == 1, (
        "this test issues exactly one capability; relative delta was "
        "{delta}".format(delta=describe_trace(traced))
    )
    assert traced[0].purpose == "test: capability must not imply a writer", (
        "the traced capability must be the one this test issued"
    )
    set_maintenance_mode(False)


# ── single stack ───────────────────────────────────────────────────────────


def test_second_runtime_is_refused_the_writer_role(tmp_path):
    """Two live runtimes, one canonical: the second must not become a writer."""

    save_path = str(tmp_path / "state.json")
    ok, reason = lp.acquire_canonical_writer_lock(save_path, owner="runtime-a")
    assert ok is True and reason == "ok"

    script = (
        "import json,sys;sys.path.insert(0,%r);"
        "import core.launch_policy as lp;"
        "ok,reason=lp.acquire_canonical_writer_lock(%r,owner='runtime-b');"
        "print('SECOND='+json.dumps({'acquired':ok,'reason':reason}))"
        % (BACKEND, save_path)
    )
    env = dict(os.environ, AEON_PERSISTENCE_POLICY="authorised")
    out = subprocess.run([sys.executable, "-c", script], env=env,
                         capture_output=True, text=True, timeout=180)
    line = next(l for l in out.stdout.splitlines() if l.startswith("SECOND="))
    second = json.loads(line[len("SECOND="):])
    assert second == {"acquired": False, "reason": "canonical_writer_contended"}
    assert lp.writer_lock_held() is True


def test_a_killed_writer_leaves_no_stale_lock(tmp_path):
    """Restart safety: flock dies with the process, so a restart takes over."""
    save_path = str(tmp_path / "state.json")
    script = (
        "import sys;sys.path.insert(0,%r);"
        "import core.launch_policy as lp;"
        "ok,reason=lp.acquire_canonical_writer_lock(%r,owner='runtime-a');"
        "print('ACQ=%%s' %% ok)" % (BACKEND, save_path)
    )
    env = dict(os.environ, AEON_PERSISTENCE_POLICY="authorised")
    first = subprocess.run([sys.executable, "-c", script], env=env,
                           capture_output=True, text=True, timeout=180)
    assert "ACQ=True" in first.stdout, first.stderr[-500:]
    second = subprocess.run([sys.executable, "-c", script], env=env,
                            capture_output=True, text=True, timeout=180)
    assert "ACQ=True" in second.stdout, second.stderr[-500:]


def test_releasing_the_lock_lets_a_successor_take_over(tmp_path):
    save_path = str(tmp_path / "state.json")
    assert lp.acquire_canonical_writer_lock(save_path)[0] is True
    assert lp.writer_lock_held() is True
    lp.release_canonical_writer_lock()
    assert lp.writer_lock_held() is False
    assert lp.acquire_canonical_writer_lock(save_path)[0] is True


def test_repointing_the_canonical_moves_the_claim(tmp_path):
    a, b = str(tmp_path / "a.json"), str(tmp_path / "b.json")
    assert lp.acquire_canonical_writer_lock(a)[0] is True
    assert lp.acquire_canonical_writer_lock(b)[0] is True
    assert lp.writer_lock_report()["path_basename"] == "b.json.writer.lock"


# ── the lock is a declared coordination primitive ──────────────────────────


def test_lock_file_is_not_an_undeclared_sidecar_artifact():
    assert lp.WRITER_LOCK_SUFFIX == ".writer.lock"
    assert lp.writer_lock_path("/x/state.json") == "/x/state.json.writer.lock"
    assert "state.json" not in state_artifacts.SIDECAR_REGISTRY
    assert lp.WRITER_LOCK_SUFFIX not in json.dumps(
        {k: v.__dict__ for k, v in state_artifacts.SIDECAR_REGISTRY.items()},
        default=str)


def test_writer_lock_is_gitignored():
    with open(os.path.join(REPO_ROOT, ".gitignore"), encoding="utf-8") as fh:
        assert "state.json.writer.lock" in fh.read()


# ── the launch contract is observable ──────────────────────────────────────


def test_health_exposes_the_launch_contract(monkeypatch):
    """The launch contract must be readable from /health, and never stale.

    No lifespan here on purpose: the values must be derived *per call* from the
    live policy, not snapshotted at boot. The test therefore flips the policy
    after the client exists and requires /health to follow it — which is the
    same property that keeps ``/health`` from lying about an operator's role.
    """
    from fastapi.testclient import TestClient

    monkeypatch.delenv("AEON_PERSISTENCE_POLICY", raising=False)
    lp.reset_launch_policy()
    import main as aeon_main

    # A TestClient without its context manager does not run the lifespan, so
    # this asserts the read path alone (restore behaviour is owned by the
    # certified boot probes).
    client = TestClient(aeon_main.app)
    try:
        health = client.get("/health").json()
        assert health["persistence_policy"] == lp.READ_ONLY
        assert health["canonical_write_capability"] is False
        assert health["canonical_writer_lock"] is False
        for key in ("persistence_policy", "canonical_write_capability",
                    "canonical_writer_lock", "canonical_write_refusals",
                    "last_lock_refusal"):
            assert key in health, f"/health does not expose {key}"

        # Staleness guard: the role is read at call time, both ways.
        monkeypatch.setenv("AEON_PERSISTENCE_POLICY", "authorised")
        assert client.get("/health").json()["canonical_write_capability"] is True
        monkeypatch.setenv("AEON_PERSISTENCE_POLICY", "read_only")
        assert client.get("/health").json()["canonical_write_capability"] is False
        monkeypatch.setenv("AEON_PERSISTENCE_POLICY", "authrised")
        unrecognised = client.get("/health").json()
        assert unrecognised["persistence_policy"] == lp.READ_ONLY
        assert unrecognised["persistence_policy_recognised"] is False
    finally:
        client.close()


def test_launch_report_is_self_describing(monkeypatch):
    monkeypatch.delenv("AEON_PERSISTENCE_POLICY", raising=False)
    lp.reset_launch_policy()
    report = lp.launch_report()
    assert report["policy"] == lp.READ_ONLY
    assert report["policy_env"] is None
    assert report["canonical_write_capability"] is False
    assert set(report["reasons"]) >= {
        "ok", "launch_read_only", "launch_policy_unrecognised",
        "canonical_writer_contended",
    }


# ── the launcher surface ───────────────────────────────────────────────────


def _run_sh(*args, env_policy=None, port=None):
    env = dict(os.environ)
    env.pop("AEON_PERSISTENCE_POLICY", None)
    env.pop("AEON_PORT", None)
    if env_policy is not None:
        env["AEON_PERSISTENCE_POLICY"] = env_policy
    if port is not None:
        env["AEON_PORT"] = str(port)
    return subprocess.run(["bash", os.path.join(REPO_ROOT, "run.sh"), *args],
                          capture_output=True, text=True, timeout=60, env=env)


@pytest.mark.parametrize("args,env_policy,expected", [
    ((), None, lp.READ_ONLY),            # plain ./run.sh: never a writer
    (("--read-only",), None, lp.READ_ONLY),
    (("--no-persist",), None, lp.READ_ONLY),
    (("--persist",), None, lp.AUTHORISED),
    (("--authorised-persistence",), None, lp.AUTHORISED),
    ((), "authorised", lp.AUTHORISED),           # inherited, honoured
    ((), "read_only", lp.READ_ONLY),
    ((), "authrised", "authrised"),              # passed through; runtime fails closed
    (("--read-only",), "authorised", lp.READ_ONLY),   # explicit flag WINS
    (("--persist",), "read_only", lp.AUTHORISED),     # ...in both directions
])
def test_run_sh_resolves_the_role_by_flag_then_environment(args, env_policy, expected):
    """The operator's typed flag decides; memory of a previous export does not.

    ``--print-policy`` resolves the contract and exits, so this asserts the real
    decision path of the real script without starting a server.
    """
    out = _run_sh("--print-policy", *args, env_policy=env_policy)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip().splitlines()[-1] == expected


def test_run_sh_does_not_kill_an_inhabited_port():
    """No SIGKILL of an unknown process: a second stack is refused, not murdered.

    Comments are stripped first: the script *documents* the removed behaviour, so
    a naive substring check would pass on a script that still does it.
    """
    with open(os.path.join(REPO_ROOT, "run.sh"), encoding="utf-8") as fh:
        code = [ln for ln in fh.read().splitlines() if not ln.strip().startswith("#")]
    executable = "\n".join(code)
    assert "kill -9" not in executable
    assert "kill -KILL" not in executable
    assert "xargs kill" not in executable
    # Its own children are still cleaned up: refusing to kill a stranger is not
    # a licence to leak the processes this script started.
    assert "kill $BACKEND_PID $FRONTEND_PID" in executable


def test_run_sh_refuses_an_occupied_port_without_killing_it():
    out = _run_sh("--check")
    occupied = _port_8000_in_use()
    assert out.returncode == (3 if occupied else 0)
    if occupied:
        assert "port 8000 is already in use" in out.stderr
        assert "Refusing to kill it" in out.stderr


def test_run_sh_checks_the_port_it_is_told_to_use():
    """AEON_PORT lets AEON run beside another program that owns 8000."""
    import socket
    with socket.socket() as srv:
        srv.bind(("127.0.0.1", 0))
        srv.listen()
        port = srv.getsockname()[1]
        busy = _run_sh("--check", port=port)
        assert busy.returncode == 3
        assert f"port {port} is already in use" in busy.stderr
        # a client left on the port is not a holder: a browser tab must not block a start
        with socket.create_connection(("127.0.0.1", port)):
            conn, _ = srv.accept()
            srv.close()
            free = _run_sh("--check", port=port)
            conn.close()
    assert free.returncode == 0, free.stderr
    assert "port_free=yes" in free.stdout


def test_run_sh_refuses_a_port_that_is_not_a_number():
    out = _run_sh("--check", port="80o1")
    assert out.returncode == 2
    assert "AEON_PORT" in out.stderr


def test_run_sh_points_backend_and_frontend_at_the_same_port():
    with open(os.path.join(REPO_ROOT, "run.sh"), encoding="utf-8") as fh:
        code = [line for line in fh if not line.lstrip().startswith("#")]
    assert [line for line in code if "8000" in line and "AEON_PORT:-8000" not in line
            and "default 8000" not in line] == []
    assert any("BACKEND_URL" in line and "$PORT" in line for line in code)


def _port_8000_in_use() -> bool:
    probe = subprocess.run(["lsof", "-nP", "-tiTCP:8000", "-sTCP:LISTEN"], capture_output=True, text=True)
    return bool(probe.stdout.strip())


def test_every_backend_launcher_declares_its_role():
    """No launcher may leave the role implicit, and none may bypass the policy."""
    with open(os.path.join(REPO_ROOT, "Makefile"), encoding="utf-8") as fh:
        makefile = fh.read()
    for target in ("dev-backend:", "start-backend:"):
        body = makefile.split(target, 1)[1].split("\n\n", 1)[0]
        assert "AEON_PERSISTENCE_POLICY=$(AEON_ROLE)" in body, (
            f"{target} does not route through the resolved role")
        assert ".venv/bin/python3 -m uvicorn" in body, (
            f"{target} does not use the mandated interpreter")
    with open(os.path.join(REPO_ROOT, "docker-compose.yml"), encoding="utf-8") as fh:
        compose = fh.read()
    assert "AEON_PERSISTENCE_POLICY=authorised" in compose
    with open(os.path.join(BACKEND, "Dockerfile"), encoding="utf-8") as fh:
        dockerfile = fh.read()
    # A bare `docker run` is read-only: the deployment, not the image, declares
    # the writer role.
    assert "ENV AEON_PERSISTENCE_POLICY=read_only" in dockerfile
    assert 'CMD ["python", "-m", "uvicorn"' in dockerfile


# ── FASE 9: determinism ────────────────────────────────────────────────────


@pytest.mark.parametrize("seed", ["0", "1", "42", "7", "123"])
def test_launch_contract_is_deterministic_across_subprocesses(seed):
    """Same environment => same effective contract, on any hash seed."""
    script = (
        "import json,sys;sys.path.insert(0,%r);"
        "import core.launch_policy as lp;"
        "r=lp.launch_report();"
        "r.pop('writer_lock');"
        "print('R='+json.dumps(r,sort_keys=True))" % BACKEND
    )
    for policy in ("", "authorised", "authrised"):
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = seed
        env.pop("AEON_PERSISTENCE_POLICY", None)
        if policy:
            env["AEON_PERSISTENCE_POLICY"] = policy
        out = subprocess.run([sys.executable, "-c", script], env=env,
                             capture_output=True, text=True, timeout=180)
        line = next(l for l in out.stdout.splitlines() if l.startswith("R="))
        report = json.loads(line[2:])
        # (effective policy, recognised, may write) — a typo is *unrecognised*,
        # which is a strictly different outcome from an absent declaration.
        expected = {
            "": (lp.READ_ONLY, True, False),
            "authorised": (lp.AUTHORISED, True, True),
            "authrised": (lp.READ_ONLY, False, False),
        }[policy]
        assert (report["policy"], report["policy_recognised"],
                report["canonical_write_capability"]) == expected, report


# ── frontend bind (2026-12-18) ──────────────────────────────────────────────
# The Next.js dev server proxies /api/v1 to the backend from 127.0.0.1, and the
# backend grants dev auth to loopback clients: a frontend bound to every
# interface let any LAN device use the authenticated API without a key
# (measured: GET /api/v1/state/formal answered 200 from a LAN address).
def test_local_frontend_launchers_bind_loopback_only():
    with open(os.path.join(REPO_ROOT, "run.sh"), encoding="utf-8") as f:
        run_sh = [line for line in f if "next dev" in line and not line.lstrip().startswith("#")]
    assert run_sh and all('--hostname "${AEON_BIND_HOST:-127.0.0.1}"' in line for line in run_sh), run_sh
    with open(os.path.join(REPO_ROOT, "frontend", "package.json"), encoding="utf-8") as f:
        scripts = json.load(f)["scripts"]
    for name in ("dev", "start"):
        assert scripts[name].split()[-2:] == ["-H", "127.0.0.1"], scripts[name]
