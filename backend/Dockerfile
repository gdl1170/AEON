FROM python:3.14-slim

WORKDIR /app

# Install full dependency set first (layer caching): this is the canonical
# contract in requirements.txt. The previous Dockerfile installed only a
# 5-package subset, silently dropping sentence-transformers, PyMuPDF,
# python-docx, SQLAlchemy, cryptography, PyNaCl, httpx and beautifulsoup4.
# FIX 1 (audit P0-6.1): pin via requirements.txt, not a hand-picked subset.
#
# BUILD CONTEXT = REPOSITORY ROOT (docker build -f backend/Dockerfile .).
# The runtime imports the `aeon_core` package (ethics core P3, formal protocol,
# import engine), which lives at the repository root, not under backend/. With
# the old context (backend/) the package was not in the image and state
# construction raised ModuleNotFoundError: the container could not boot.
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# aeon_core: installed as a real package, so every interpreter in the image
# (including subprocesses) resolves it without PYTHONPATH.
COPY pyproject.toml /opt/aeon_core_src/pyproject.toml
COPY aeon_core /opt/aeon_core_src/aeon_core
RUN pip install --no-cache-dir /opt/aeon_core_src

COPY backend/ .

# ── Non-root hardening (audit P0-6.2) ──
# The backend process writes state.json, data/ and state_assets/ at runtime.
# Create a dedicated "aeon" user and hand it ownership of the writable
# paths so the container never runs as root in production.
RUN useradd --create-home aeon && \
    mkdir -p /app/data /app/state_assets /app/logs && \
    chown -R aeon:aeon /app

USER aeon

EXPOSE 8000

# ── Launch contract (AEON_PERSISTENCE_POLICY) ──────────────────────────────
# Deliberately NOT defaulted to `authorised` here. A bare `docker run` starts a
# READ-ONLY runtime: the canonical is not rewritten, so a certified
# /app/state.json stays byte-stable. docker-compose.yml (the deployment
# launcher) declares `authorised` explicitly, because a deployed container is
# supposed to persist. Undefined and unrecognised both resolve to read_only in
# core.launch_policy — absent is not consent.
ENV AEON_PERSISTENCE_POLICY=read_only

# -m uvicorn, not the `uvicorn` script: same interpreter that runs the code,
# so the venv/base image resolution cannot silently differ.
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
