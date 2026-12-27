<p align="center">
  <img src="https://raw.githubusercontent.com/gdl1170/AEON/main/Logo.png" alt="AEON Logo" width="220"/>
</p>

# AEON — Adaptive Evolutionary Ontological Network

[![License: AGPL v3](https://img.shields.io/badge/License-AGPLv3-blue.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-linux%20%7C%20macOS%20%7C%20windows-lightgrey)
![Backend](https://img.shields.io/badge/backend-Python%203.14-%233776AB)
![Frontend](https://img.shields.io/badge/frontend-Next.js%2014-%23000)
![Docker](https://img.shields.io/badge/docker-ready-%232496ED)

A self-evolving cognitive **AI** platform that learns from conversations, builds an
ontological knowledge graph and improves itself over time.

> **AEON is an AI, not an LLM.** It does not rely on a large language model:
> cognition, memory, reasoning, evolution and language generation are implemented
> natively with deterministic symbolic engines, an ontological knowledge graph and
> local embedding models (with a TF-IDF fallback). No external AI/LLM API is
> required.

This repository contains **only the infrastructure**: source code, build
configuration and environment templates. No runtime data is committed or seeded.

---

## Quick Start

### Requirements

| Tool | Version | Check |
|---|---|---|
| Python | ≥ 3.11 (tested on 3.14) | `python3 --version` |
| Node.js | ≥ 20 | `node --version` |
| npm | ≥ 10 | `npm --version` |
| Docker | ≥ 24 *(optional)* | `docker --version` |

### Install the platform (infrastructure only)

```bash
bash install.sh            # development install
bash install.sh --prod     # production install (frontend build included)
bash install.sh --docker   # build Docker images instead
```

What `install.sh` does:

1. Verifies required tools.
2. Creates `.env` from `.env.example` (configuration template only).
3. Backend: Python virtualenv + `requirements.txt` + `aeon_core` (editable).
4. Frontend: `npm install` (dev) or `npm ci` + `next build` (prod).
5. Docker: `docker compose build`.

It never creates or seeds runtime data.

### Configure

```bash
cp .env.example .env   # done automatically by install.sh if missing
$EDITOR .env           # set AEON_API_KEY, AEON_ALLOWED_ORIGINS, ...
```

### Run

```bash
bash run.sh            # development servers (backend :8000 + frontend :3000)
# or
make dev               # same, via Makefile
# or, with Docker:
docker compose up -d
```

Open [http://localhost:3000](http://localhost:3000)

---

## Architecture

```
User ──→ Frontend (Next.js :3000) ──→ Backend (FastAPI :8000)
                                            │
                                      ┌─────┴─────┐
                                      │ api/routes│  modular routers + legacy
                                      └─────┬─────┘
                                            │
                              ┌─────────────┼─────────────┐
                              │             │             │
                        ┌─────┴─────┐ ┌─────┴─────┐ ┌─────┴─────┐
                        │   core/   │ │  models/  │ │ services/ │
                        │  engines  │ │ dataclass │ │ DI + proto│
                        └───────────┘ └───────────┘ └───────────┘
```

- **Backend**: Python 3.14 / FastAPI, modular API routes, cognitive engines
  (memory, reasoning, evolution, lineage, algebra, KACF knowledge pipeline).
- **Frontend**: Next.js 14 / React 18 / TypeScript, Zustand state, SSE
  real-time, Three.js 3D visualization.
- **Storage**: JSON state + SQLite (observatory, rate-limit). No external DB
  required.

---

## Pipelines

### Ask Pipeline (`POST /api/v1/ask`)

```
1. QUERY NORMALIZATION
   ├─ Tokenization + stemming
   ├─ Intent classification (10 types)
   └─ SemanticQueryPlan
        │
        ▼
2. COGNITIVE ROUTER
   ├─ Cache lookup (cosine similarity > 0.92)
   ├─ Multi-step plan:
   │   a) Semantic neuron search
   │   b) KACF pipeline (if new knowledge is needed)
   │   c) Reasoning (deduction / induction / analogy)
   │   d) Simulation ("what if")
   │   e) Algebra engine
   └─ Adaptive routing
        │
        ▼
3. COGNITIVE ENGINE
   ├─ Query embedding (sentence-transformers / TF-IDF fallback)
   ├─ ThreadPoolExecutor (async)
   ├─ Nearest-neighbor search (numpy dot product)
   └─ Top-K chunks with context
        │
        ▼
4. KNOWLEDGE GROUNDING
   ├─ Confidence gate
   ├─ Coherence checker
   └─ Relevance filter
        │
        ▼
5. RESPONSE BUILDER
   ├─ StructuredResponse (answer + evidence + gaps + trace)
   └─ global_confidence, doubt, consistency
        │
        ▼
6. MEMORY UPDATE (CMC)
   ├─ Working → Episodic → Semantic (consolidation)
   └─ Conflict detection
        │
        ▼
7. EVOLUTION TRIGGER
   └─ Auto-training on relevant dimensions
```

### Knowledge Pipeline (KACF)

```
ACQUIRED → ANALYZED → CONCEPTUALIZED → ONTOLOGIZED
   → VALIDATED → CONSOLIDATED → INTEGRATED → EXPERIENCED
        │
        ▼
Knowledge Graph → KnowledgeState (single consolidation authority)
        │
        ▼
Memory Promotion (flag-gated)
```

### Middleware stack (incoming requests)

```
catch_all_errors → auth_middleware → timing_middleware → rate_limit → router
     (500)            (X-API-Key)        (metrics)         (429)     (endpoint)
```

---

## Project Structure

```
aeon/
├── install.sh                  # Infrastructure installer (this repo)
├── setup.sh / setup.bat        # Setup scripts (Linux/macOS / Windows)
├── run.sh / run.bat            # Dev launcher
├── Makefile                    # Task runner (install, dev, build, test…)
├── docker-compose.yml          # Docker orchestration
├── docker-compose.prod.yml     # Production override (nginx, certbot, SSL)
├── nginx.conf                  # Reverse proxy (production)
├── .env.example                # Environment template
├── backend/                    # Python/FastAPI
│   ├── main.py                 # Entry point
│   ├── requirements.txt
│   ├── Dockerfile
│   ├── api/routes/             # Modular API routers
│   ├── core/                   # Cognitive engines
│   ├── models/                 # State & domain models
│   └── tests/
├── frontend/                   # Next.js/TypeScript
│   ├── package.json
│   ├── Dockerfile
│   ├── pages/
│   ├── components/
│   ├── stores/                 # Zustand
│   └── services/
├── aeon_core/                  # Core library (editable install)
├── docs/                       # Architecture & guides
└── tests/
```

---

## Configuration

Key environment variables (see `.env.example` for the full list):

| Variable | Default | Description |
|---|---|---|
| `AEON_API_KEY` | *(empty)* | API key auth (empty = disabled) |
| `AEON_ALLOWED_ORIGINS` | `http://localhost:3000` | CORS allowed origins |
| `AEON_MAX_UPLOAD_SIZE` | `52428800` (50 MB) | Max upload size (bytes) |
| `AEON_SCAN_TIMEOUT` | `15` | Web scanner timeout (s) |
| `AEON_LOG_LEVEL` | `INFO` | Log level |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Backend URL for the browser |
| `NEXT_PUBLIC_AEON_API_KEY` | *(empty)* | Browser-side API key |

---

## Development

```bash
make install        # install all dependencies
make dev            # start backend + frontend dev servers
make test           # run backend (pytest) + frontend (jest) tests
make lint           # ruff + tsc --noEmit
make build          # production build
```

---

## Production (Docker)

```bash
docker compose up -d                                    # no SSL
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d  # with nginx/SSL
```

For production ensure:

- `AEON_API_KEY` is set to a strong secret.
- `AEON_ALLOWED_ORIGINS` points to your real domain.
- SSL is configured (nginx + certbot).

---

## API

Once running:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **Metrics**: http://localhost:8000/metrics

Main endpoints: `GET /health`, `POST /api/v1/ask`, `GET /api/v1/state`,
`POST /api/v1/files/upload`, `GET /api/v1/kacf/items`,
`POST /api/v1/bootstrap/run`, and 650+ more under `/api/v1/*`.

---

## License

[GNU Affero General Public License v3.0](LICENSE)
