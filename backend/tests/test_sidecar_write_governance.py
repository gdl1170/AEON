"""Unified sidecar write governance — registry, authorisation and atomicity.

Every persistent sidecar/security/cache artifact is written through exactly one
choke-point, ``core.state_artifacts.write_state_artifact``. These tests pin the
properties that make that claim meaningful:

* the manifest classifies every writer (no UNKNOWN);
* the writer is the *calling module*, so nobody can claim to be authorised;
* a store built with a custom ``data_dir``/``file_name`` is still governed;
* security stores keep their own policy (0600, advisory lock, isolation);
* the rebuildable cache is written but never frozen;
* a write is atomic: a reader never observes a partial artifact;
* the canonical blob and its recovery family are refused by name.

The writer is deliberately not a function argument, so the tests that need to
stand in for a writer use ``state_artifacts._test_caller_override`` — an
explicit, greppable seam that is itself asserted to be unused by ``core/``.
"""

from __future__ import annotations

import ast
import json
import os
import stat
import threading
import time

import pytest

from core import state_artifacts
from core.state_artifacts import (
    CANONICAL_ARTIFACT,
    GOVERNED_ARTIFACTS,
    KNOWN_UNMIGRATED_SIDECARS,
    NON_SIDECAR_CLASSES,
    OUT_OF_RUNTIME_WRITERS,
    SIDECAR_REGISTRY,
    SidecarClass,
    default_data_dir,
    state_artifact_path,
    write_exported_artifact,
    write_state_artifact,
)

CORE_DIR = os.path.dirname(os.path.abspath(state_artifacts.__file__))
ACOS = "core.acos.acos"
SELF_CORRECTION = "core.self_correction"
BEHAVIORAL = "core.behavioral_adaptation"


@pytest.fixture(autouse=True)
def _isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("AEON_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ACOS_STATE_PATH", str(tmp_path / "data" / "acos_state.json"))
    from core.maintenance import set_maintenance_mode

    set_maintenance_mode(False)
    state_artifacts.reset_refusal_counts()
    state_artifacts.reset_write_trace()
    yield
    set_maintenance_mode(False)
    state_artifacts.reset_refusal_counts()
    state_artifacts.reset_write_trace()


def _as(module: str):
    return state_artifacts._test_caller_override(module)


# ── manifest ──────────────────────────────────────────────────────────────
def test_manifest_has_no_unclassified_artifact():
    """Every registered artifact carries a real class and a real owner."""
    assert SIDECAR_REGISTRY, "the manifest must not be empty"
    for name, spec in SIDECAR_REGISTRY.items():
        assert spec.cls is not SidecarClass.UNKNOWN, name
        assert spec.owner and spec.writers, name
        assert spec.is_writer(spec.owner), f"{name}: owner must be a writer"
        assert spec.sidecar_id and len(spec.sidecar_id) == 6, name


def test_reflection_registry_is_a_governed_sidecar():
    spec = SIDECAR_REGISTRY["reflection_registry.json"]
    assert spec.cls is SidecarClass.GOVERNED_SIDECAR
    assert spec.writers == ("core.reflection_registry_store",)
    assert spec.can_force("core.reflection_registry_store") is False


def test_every_class_is_accounted_for():
    """CANONICAL / EXPORT / HELPER are classified too, not silently absent."""
    report = state_artifacts.registry_report()
    declared = set(report["by_class"])
    expected = {c.value for c in SidecarClass
                if c not in (SidecarClass.CANONICAL, SidecarClass.EXPORT,
                             SidecarClass.HELPER, SidecarClass.UNKNOWN)}
    assert declared == expected
    assert CANONICAL_ARTIFACT in NON_SIDECAR_CLASSES
    for cls in (SidecarClass.CANONICAL, SidecarClass.EXPORT, SidecarClass.HELPER):
        assert any(cls.value in v for v in NON_SIDECAR_CLASSES.values()), cls


def test_migration_debt_is_closed():
    """The debt is emptied only because every classified writer was migrated."""
    assert KNOWN_UNMIGRATED_SIDECARS == ()
    assert not state_artifacts.NON_SIDECAR_CLASSES.get("unmigrated")


# ── authorisation ─────────────────────────────────────────────────────────
def test_unauthorized_writer_is_refused():
    """A module that is not the owner cannot write a governed artifact."""
    with _as("core.some_other_module"):
        out = write_state_artifact("self_correction.json", {"x": 1})
    assert out.written is False
    assert out.reason == "unauthorized_writer"
    assert state_artifacts.refusal_counts()["unauthorized_writer"] == 1


def test_writer_is_not_a_spoofable_parameter():
    """The writer comes from the call stack: there is no ``writer=`` escape."""
    import inspect

    params = inspect.signature(write_state_artifact).parameters
    assert "writer" not in params
    assert "internal" not in params and "legacy" not in params
    with _as("core.some_other_module"):
        assert write_state_artifact("self_correction.json", {"x": 1}).reason == \
            "unauthorized_writer"


def test_production_code_never_uses_the_test_seam():
    """``core/`` must not import the test-only caller override."""
    offenders = []
    for root, dirs, files in os.walk(CORE_DIR):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for fname in files:
            if not fname.endswith(".py"):
                continue
            path = os.path.join(root, fname)
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), path)
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and \
                        node.attr == "_test_caller_override":
                    offenders.append(os.path.relpath(path, CORE_DIR))
                if isinstance(node, ast.Name) and node.id == "_test_caller_override":
                    offenders.append(os.path.relpath(path, CORE_DIR))
    assert not offenders, f"production code uses the test seam: {sorted(set(offenders))}"


def test_canonical_and_recovery_family_are_reserved():
    for name in (CANONICAL_ARTIFACT, "state.json.bak", "state.json.manifest",
                 "state.json.journal"):
        with _as(ACOS):
            out = write_state_artifact(name, {"x": 1})
        assert out.written is False
        assert out.reason == "canonical_reserved", name


def test_unregistered_artifact_is_refused():
    with _as(ACOS):
        out = write_state_artifact("not_registered.json", {"x": 1})
    assert out.written is False
    assert out.reason == "unregistered_artifact"
    with pytest.raises(KeyError):
        state_artifact_path("not_registered.json")


def test_canonical_blob_is_not_in_the_sidecar_registry():
    assert CANONICAL_ARTIFACT not in SIDECAR_REGISTRY
    assert CANONICAL_ARTIFACT not in GOVERNED_ARTIFACTS


# ── custom path / variants ────────────────────────────────────────────────
def test_single_artifact_writer_keeps_its_custom_path(tmp_path):
    """A store built with a custom data_dir/file_name is still governed."""
    from core.self_correction import SelfCorrectionStore

    store = SelfCorrectionStore(data_dir=str(tmp_path / "iso"),
                                file_name="sc.json")
    store.observe("python", meta={"kind": "probe"})
    store.save()
    target = tmp_path / "iso" / "sc.json"
    assert target.exists(), "custom path must be honoured, not redirected"
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["episodes"] or payload["sessions_seen"]


def test_multi_artifact_writer_must_declare_its_artifact(tmp_path):
    """``core.behavioral_adaptation`` owns two artifacts: no guessing."""
    from core.behavioral_adaptation import ReasoningPolicyStore

    _store = ReasoningPolicyStore(data_dir=str(tmp_path / "iso"),
                                 file_name="policies.json")
    with _as(BEHAVIORAL):
        # Without the explicit selector the variant path cannot be classified.
        blind = write_state_artifact(str(tmp_path / "iso" / "policies.json"), {"x": 1})
        assert blind.written is False
        assert blind.reason == "unregistered_artifact"

        # With it, the same writer is authorised for that artifact only.
        ok = write_state_artifact(str(tmp_path / "iso" / "policies.json"), {"x": 1},
                                  artifact="reasoning_policy.json")
        assert ok.written is True
        other = write_state_artifact(str(tmp_path / "iso" / "policies.json"), {"x": 2},
                                     artifact="cognitive_adaptation.json")
        assert other.written is False
        assert other.reason == "unauthorized_writer"


def test_stores_actually_persist_through_the_gate(tmp_path):
    """End-to-end: two stores of the same module write two distinct artifacts."""
    from core.behavioral_adaptation import (
        BehavioralAdaptationEngine,
        ReasoningPolicyStore,
    )

    policy = ReasoningPolicyStore(data_dir=str(tmp_path / "iso"))
    engine = BehavioralAdaptationEngine(data_dir=str(tmp_path / "iso"))
    policy.save()
    engine.save()
    assert (tmp_path / "iso" / "reasoning_policy.json").exists()
    assert (tmp_path / "iso" / "behavioral_adaptation.json").exists()
    assert not (tmp_path / "iso" / "reasoning_policy.json.tmp").exists()


# ── security stores ───────────────────────────────────────────────────────
def test_security_store_keeps_strict_permissions_and_isolation(tmp_path):
    """users.json: 0600, atomic, and never written into the live data dir."""
    from core import auth

    # The suite redirects auth.USERS_FILE (the sanctioned override seam); what
    # the gate must guarantee is that the *default* resolution is isolated.
    assert "data/users.json" not in auth.USERS_FILE
    assert state_artifact_path("users.json").startswith(default_data_dir())
    assert auth._jwt_secret_file() == os.path.join(default_data_dir(), ".jwt_secret")

    target = tmp_path / "creds"
    target.mkdir()
    with _as("core.auth"):
        assert write_state_artifact(str(target / "users.json"),
                                    {"root": {"password_hash": "x"}},
                                    artifact="users.json").written is True
    users = target / "users.json"
    assert stat.S_IMODE(os.stat(users).st_mode) == 0o600
    assert json.loads(users.read_text(encoding="utf-8"))["root"]["password_hash"] == "x"


def test_jwt_secret_is_no_longer_world_readable(tmp_path):
    """The signing blob used to inherit the umask default (0644)."""
    from core import auth

    auth._write_secret_file("s3cr3t")
    secret = tmp_path / "data" / ".jwt_secret"
    assert secret.exists()
    assert stat.S_IMODE(os.stat(secret).st_mode) == 0o600
    assert secret.read_text(encoding="utf-8") == "s3cr3t"


def registry_spec(name):
    return SIDECAR_REGISTRY[name]


def test_security_store_is_not_maintenance_gated(tmp_path):
    """Auth bootstrap is an availability path, not state evolution.

    Refusing it would convert the audit-time freeze into a startup outage —
    reproduced by the isolated restore probe: lifespan -> ensure_admin_user ->
    RuntimeError: users.json write refused (maintenance_freeze). The freeze
    covers the canonical and the evolutionary sidecars, not the credential store.
    """
    from core.maintenance import set_maintenance_mode

    set_maintenance_mode(True)
    with _as("core.auth"):
        written = write_state_artifact(str(tmp_path / "data" / "users.json"),
                                       {"u": 1}, artifact="users.json")
    assert written.written is True
    assert (tmp_path / "data" / "users.json").exists()
    assert not registry_spec("users.json").maintenance_required
    assert not registry_spec(".jwt_secret").maintenance_required


def test_security_store_still_refuses_an_unauthorised_writer(tmp_path):
    """Not maintenance-gated is NOT open to everyone: authorisation is intact."""
    from core.maintenance import set_maintenance_mode

    set_maintenance_mode(True)
    with _as("core.hardening_stress"):          # not a registered writer
        refused = write_state_artifact(str(tmp_path / "data" / "users.json"),
                                       {"u": 1}, artifact="users.json")
    assert refused.written is False
    assert refused.reason in ("unauthorized_writer", "unknown_artifact")
    assert not (tmp_path / "data" / "users.json").exists()


# ── cache vs governance ───────────────────────────────────────────────────
def test_cache_is_written_even_while_governed_artifacts_are_frozen(tmp_path):
    """``maintenance_required=False``: a cache is not an audit record."""
    from core.maintenance import set_maintenance_mode

    set_maintenance_mode(True)
    with _as("core.knowledge_gap_store"):
        frozen = write_state_artifact("knowledge_gaps.json", {"a": 1})
    with _as("core.error_handling"):
        cache = write_state_artifact("telemetry_cache.json", {"hits": 1})
    assert frozen.written is False and frozen.reason == "maintenance_freeze"
    assert cache.written is True, "the telemetry cache must stay writable"
    payload = json.loads((tmp_path / "data" / "telemetry_cache.json")
                         .read_text(encoding="utf-8"))
    assert payload == {"hits": 1}


def test_telemetry_persist_uses_the_gate(tmp_path):
    from core.error_handling import MetricsCollector

    collector = MetricsCollector()
    collector._PERSIST_PATH = tmp_path / "data" / "telemetry_cache.json"
    collector.record_cache(hit=True)
    collector.record_cache(hit=False)
    collector._maybe_persist(time.time())
    assert (tmp_path / "data" / "telemetry_cache.json").exists()


# ── export ────────────────────────────────────────────────────────────────
def test_export_is_explicit_and_not_maintenance_gated(tmp_path):
    """An export is not a sidecar: no registry entry, but still traceable."""
    from core.maintenance import set_maintenance_mode

    target = tmp_path / "export" / "peers.json"
    set_maintenance_mode(True)
    with _as("core.dcf.peer_discovery"):
        out = write_exported_artifact(target, {"peers": []}, indent=2)
    assert out.written is True
    assert out.mode == "export"
    assert json.loads(target.read_text(encoding="utf-8")) == {"peers": []}
    # It is not a governed artifact, so it is not in the manifest at all.
    assert "peers.json" not in SIDECAR_REGISTRY


def test_export_creates_missing_directories(tmp_path):
    target = tmp_path / "a" / "b" / "peers.json"
    with _as("core.dcf.peer_discovery"):
        assert write_exported_artifact(target, {"peers": [1]}).written is True
    assert target.exists()


# ── atomicity & concurrency ───────────────────────────────────────────────
def test_failed_serialisation_leaves_previous_content_intact(tmp_path):
    """A payload that cannot be serialised must not truncate the artifact."""
    path = tmp_path / "data" / "self_correction.json"
    with _as(SELF_CORRECTION):
        assert write_state_artifact(path, {"good": 1}).written is True
        before = path.read_bytes()
        # A set is not JSON-serialisable and no ``default=`` is supplied.
        bad = write_state_artifact(path, {"bad": {1, 2}})
    assert bad.written is False
    assert bad.reason == "write_failed"
    assert path.read_bytes() == before, "artifact was corrupted by a failed write"
    assert [p for p in os.listdir(path.parent) if p.endswith(".tmp")] == []


def test_no_temp_file_is_left_behind_on_success(tmp_path):
    path = tmp_path / "data" / "self_correction.json"
    with _as(SELF_CORRECTION):
        write_state_artifact(path, {"a": 1})
    leftovers = [p for p in os.listdir(path.parent) if p.startswith(".") or
                 p.endswith(".tmp")]
    assert leftovers == []


def test_concurrent_writers_never_emit_a_partial_artifact(tmp_path):
    """writer+writer: every observed read is a complete payload."""
    path = tmp_path / "data" / "self_correction.json"
    stop = threading.Event()
    errors: list = []

    def writer(n: int):
        try:
            with _as(SELF_CORRECTION):
                for i in range(40):
                    write_state_artifact(path, {"writer": n, "i": i,
                                               "pad": "x" * 2000})
        except Exception as exc:  # pragma: no cover
            errors.append(exc)
        finally:
            stop.set()

    def reader():
        while not stop.is_set():
            try:
                if path.exists():
                    payload = json.loads(path.read_text(encoding="utf-8"))
                    assert "writer" in payload and "pad" in payload
            except (json.JSONDecodeError, AssertionError) as exc:
                errors.append(exc)
                return
            time.sleep(0)

    threads = [threading.Thread(target=writer, args=(n,)) for n in range(3)]
    threads.append(threading.Thread(target=reader))
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert not errors, errors


def test_different_artifacts_do_not_share_a_lock(tmp_path):
    """Two writers of two artifacts must not serialise on one global lock."""
    from core import state_artifacts as sa

    sa._LOCKS.clear()
    a = tmp_path / "data" / "self_correction.json"
    b = tmp_path / "data" / "knowledge_reuse.json"
    with _as(SELF_CORRECTION):
        write_state_artifact(a, {"a": 1})
    with _as("core.knowledge_reuse"):
        write_state_artifact(b, {"b": 1})
    assert sa._lock_for(str(a)) is not sa._lock_for(str(b))


def test_the_test_seam_does_not_leak_between_threads():
    """Regression: the override is thread-local, so concurrent users cannot
    leave a writer identity behind for the rest of the process (which would
    silently re-attribute every later governed write)."""
    observed = []
    barrier = threading.Barrier(3)

    def worker():
        with _as("core.tmp.worker"):
            barrier.wait(timeout=5)
            observed.append(state_artifacts.caller_module(1))
            barrier.wait(timeout=5)

    threads = [threading.Thread(target=worker) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    assert not [t for t in threads if t.is_alive()], "worker hung"
    assert observed == ["core.tmp.worker"] * 3
    # The main thread never entered the seam, so it must not see an override.
    assert state_artifacts._current_override() is None
    with _as(SELF_CORRECTION):
        assert state_artifacts._current_override() == SELF_CORRECTION
    assert state_artifacts._current_override() is None


# ── serialisation semantics preserved ──────────────────────────────────────
def test_non_ascii_and_custom_serialiser_are_preserved(tmp_path):
    """ensure_ascii / default / indent reach json.dump unchanged."""
    base = tmp_path / "data"
    with _as(SELF_CORRECTION):
        utf8 = write_state_artifact(base / "a.json", {"t": "caffè"},
                                     artifact="self_correction.json",
                                     ensure_ascii=False)
        custom = write_state_artifact(base / "b.json", {"when": datetime_stub()},
                                      artifact="self_correction.json", default=str)
        compact = write_state_artifact(base / "c.json", {"i": 1},
                                       artifact="self_correction.json", indent=None)
    assert utf8.written and custom.written and compact.written
    assert "caffè" in (base / "a.json").read_text(encoding="utf-8")
    assert "1970-01-01" in (base / "b.json").read_text(encoding="utf-8")
    assert "\n" not in (base / "c.json").read_text(encoding="utf-8")


class datetime_stub:
    def __repr__(self) -> str:
        return "1970-01-01"


# ── static raw-write guard ────────────────────────────────────────────────
def _write_sites(tree: ast.AST):
    """Yield (lineno, mode) for every file-opening call in a module."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
        if name not in ("open", "write_text"):
            continue
        mode = "r"
        if name == "open" and len(node.args) > 1 and \
                isinstance(node.args[1], ast.Constant):
            mode = node.args[1].value
        for kw in node.keywords:
            if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                mode = kw.value.value
        yield node.lineno, str(mode)


def test_no_module_writes_a_registered_artifact_behind_the_gate():
    """The choke-point claim is only meaningful if it is the *only* path.

    Static over all of ``core/``: a module that names a registered artifact (or
    a registered writer module) must not also open a file in write mode. This
    is the generalised g39 guard — ``acos_state.json`` is no longer a special
    case, it is one row of the manifest.
    """
    gate = os.path.abspath(state_artifacts.__file__)
    writers = {w for spec in SIDECAR_REGISTRY.values() for w in spec.writers}
    offenders = []
    for root, dirs, files in os.walk(CORE_DIR):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for fname in sorted(files):
            if not fname.endswith(".py"):
                continue
            path = os.path.join(root, fname)
            if os.path.abspath(path) == gate:
                continue  # the gate itself is the sanctioned writer
            with open(path, encoding="utf-8") as fh:
                source = fh.read()
            names_a_registered_artifact = any(a in source for a in SIDECAR_REGISTRY)
            is_a_registered_writer = writers & set(__import__("re").findall(
                r"core\.[a-z_.]+", source))
            if not (names_a_registered_artifact or is_a_registered_writer):
                continue
            for lineno, mode in _write_sites(ast.parse(source, path)):
                if any(m in mode for m in ("w", "a", "+")):
                    offenders.append(f"{os.path.relpath(path, CORE_DIR)}:{lineno}")
    assert not offenders, (
        "sidecar governance bypass: a governed artifact is written outside "
        f"core/state_artifacts.py -> {offenders}")


def test_dcf_helper_is_classified_not_silently_ignored():
    """``_atomic_write`` is a utility, not an artifact: it must be declared."""
    helper = os.path.join(CORE_DIR, "dcf", "persistence.py")
    with open(helper, encoding="utf-8") as fh:
        tree = ast.parse(fh.read(), helper)
    assert any(isinstance(n, ast.FunctionDef) and n.name == "_atomic_write"
               for n in ast.walk(tree)), "helper vanished"
    assert any("helper:core.dcf.persistence._atomic_write" in k
               for k in NON_SIDECAR_CLASSES)


# ── traceability ──────────────────────────────────────────────────────────
def test_write_trace_records_writer_and_mode(tmp_path):
    path = tmp_path / "data" / "self_correction.json"
    with _as(SELF_CORRECTION):
        write_state_artifact(path, {"a": 1}, operation="unit")
    trace = state_artifacts.write_trace()
    assert trace, "a governed write must be traceable"
    entry = trace[-1]
    assert entry["name"] == "self_correction.json"
    assert entry["writer"] == SELF_CORRECTION
    assert entry["operation"] == "unit"
    assert entry["cls"] == "GOVERNED_SIDECAR"
    assert "payload" not in entry, "the trace must not store payloads"


def test_refusal_is_observable(tmp_path):
    with _as("core.nope"):
        out = write_state_artifact("self_correction.json", {"a": 1})
    assert out.written is False
    counts = state_artifacts.refusal_counts()
    assert counts.get("unauthorized_writer", 0) >= 1
    assert not (tmp_path / "data" / "self_correction.json").exists()


# ── isolation: no artifact may default outside the resolved data dir ───────
def test_every_artifact_defaults_inside_the_data_dir(monkeypatch, tmp_path):
    """The g39 leak family, generalised: an isolated run must not escape."""
    monkeypatch.setenv("AEON_DATA_DIR", str(tmp_path / "iso"))
    for key in ("ACOS_STATE_PATH", "USERS_FILE", "JWT_SECRET_FILE"):
        monkeypatch.delenv(key, raising=False)
    root = default_data_dir()
    for name in SIDECAR_REGISTRY:
        assert state_artifact_path(name).startswith(root + os.sep), name


def test_env_override_is_honoured(monkeypatch, tmp_path):
    monkeypatch.setenv("AEON_DATA_DIR", str(tmp_path / "iso"))
    monkeypatch.setenv("ACOS_STATE_PATH", str(tmp_path / "custom.json"))
    assert state_artifact_path("acos_state.json") == str(tmp_path / "custom.json")


# ── static inventory outside the runtime ──────────────────────────────────
def test_every_runtime_writer_outside_core_is_declared():
    """The choke-point covers ``backend/core``; this closes the rest of the RUNTIME.

    Scope is deliberate: the importable runtime — ``backend/`` (minus ``core/``,
    ``tests/``, ``scripts/``, ``.venv``) and the root ``aeon_core`` package. A raw
    write there must be declared in ``OUT_OF_RUNTIME_WRITERS``; a new undeclared
    writer fails here instead of silently escaping the governance.

    Standalone one-shot tooling (top-level ``experiment_*.py``/``probe_*.py``,
    ``backend/scripts/``) is intentionally out of scope: it is not imported by the
    runtime and persists only its own report files.
    """
    repo = os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))          # → repo root
    skip = {"__pycache__", "tests", "scripts", ".venv", "data", "state_assets"}
    declared = set(OUT_OF_RUNTIME_WRITERS)
    offenders = []
    for top, subdirs in (("backend", {"core", "scripts", "tests", ".venv"}),
                         ("aeon_core", set())):
        base = os.path.join(repo, top)
        if not os.path.isdir(base):
            continue
        for root, dirs, files in os.walk(base):
            dirs[:] = [d for d in dirs if d not in skip and not d.startswith(".")]
            if os.path.relpath(root, base).split(os.sep)[0] in subdirs:
                dirs[:] = []
                continue
            for fname in sorted(files):
                if not fname.endswith(".py"):
                    continue
                path = os.path.join(root, fname)
                rel = os.path.relpath(path, repo)
                if rel in declared or rel.startswith("backend" + os.sep + "core" + os.sep):
                    continue
                with open(path, encoding="utf-8") as fh:
                    source = fh.read()
                try:
                    tree = ast.parse(source, path)
                except SyntaxError:
                    continue
                sites = [ln for ln, mode in _write_sites(tree)
                         if any(m in mode for m in ("w", "a", "+", "x"))]
                if sites:
                    offenders.append(f"{rel}:{sites}")
    assert not offenders, (
        "persistent writer in the runtime but outside core/ is not declared in "
        f"OUT_OF_RUNTIME_WRITERS -> {offenders}")
