"""Every supported setup path must install the root-level ``aeon_core`` package.

Root cause (measured 2026-11-14): the backend imports ``aeon_core`` while it
constructs its state (``AEONState._init_ethics``). The package lives at the
repository root, not under ``backend/``, and three of the four setup paths did
not install it:

- the Docker image was built with context ``backend/``, so the package was not
  in the image and the container could not boot (``ModuleNotFoundError``);
- ``make install`` called ``pip`` without the ``install`` subcommand;
- CI and INSTALL.md installed ``requirements.txt`` only.

Seven subprocess tests were registered ENVIRONMENTAL for this reason ("green
with PYTHONPATH=..."). They are green without PYTHONPATH wherever the package
is installed, which is what these checks pin.
"""
from __future__ import annotations

import os
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def _read(*parts: str) -> str:
    with open(os.path.join(REPO, *parts), encoding="utf-8") as fh:
        return fh.read()


def _code_lines(text: str):
    return [ln.strip() for ln in text.splitlines()
            if ln.strip() and not ln.strip().startswith("#")]


def test_a_fresh_interpreter_resolves_aeon_core_without_pythonpath():
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    r = subprocess.run(
        [sys.executable, "-c", "import aeon_core.ethics.ethical_core as m; print(m.__name__)"],
        cwd=os.path.join(REPO, "backend"), env=env,
        capture_output=True, text=True, timeout=120,
    )
    assert r.returncode == 0, r.stderr[-800:]
    assert "aeon_core.ethics.ethical_core" in r.stdout


def test_makefile_install_uses_pip_install_and_installs_the_root_package():
    lines = [ln for ln in _code_lines(_read("Makefile")) if " -m pip " in ln + " "]
    assert lines, "no pip invocation found in the Makefile"
    for ln in lines:
        assert " -m pip install " in ln + " ", f"pip called without `install`: {ln}"
    assert any(ln.endswith("pip install -e ..") for ln in lines), lines


def test_docker_image_is_built_from_the_root_and_installs_aeon_core():
    compose = _code_lines(_read("docker-compose.yml"))
    i = compose.index("backend:")
    block = compose[i:i + 8]
    assert "context: ." in block, block
    assert "dockerfile: backend/Dockerfile" in block, block

    docker = _code_lines(_read("backend", "Dockerfile"))
    assert "COPY aeon_core /opt/aeon_core_src/aeon_core" in docker
    assert "COPY pyproject.toml /opt/aeon_core_src/pyproject.toml" in docker
    assert "RUN pip install --no-cache-dir /opt/aeon_core_src" in docker
    assert "COPY backend/ ." in docker
    # the old context-relative copies would silently build a broken image
    assert "COPY . ." not in docker
    assert "COPY requirements.txt ." not in docker


def test_the_root_dockerignore_keeps_virtualenvs_out_of_the_root_context():
    patterns = _code_lines(_read(".dockerignore"))
    assert "**/.venv" in patterns
    assert "**/node_modules" in patterns


def test_ci_and_install_guide_install_the_root_package():
    ci = _code_lines(_read(".github", "workflows", "ci.yml"))
    assert "pip install -e .." in ci
    assert "pip install -e .." in _read("INSTALL.md")
