# Installation Guide

## Prerequisites

- Python 3.14+
- Node.js 20+
- npm 10+

## Backend Setup

```bash
cd backend
python3 -m venv venv
source venv/bin/activate       # Linux/macOS
# venv\Scripts\activate        # Windows
pip install -r requirements.txt
pip install -e ..              # aeon_core (repository root): required at boot
```

The backend imports the `aeon_core` package (ethics core, formal protocol,
import engine) from the repository root. Without the second command the
backend cannot construct its state (`ModuleNotFoundError: aeon_core`).
`make install` runs both commands.

### Requirements

```
fastapi
uvicorn
pydantic
numpy
python-multipart
httpx
PyMuPDF
python-docx
sentence-transformers
```

## Frontend Setup

```bash
cd frontend
npm install
```

### Key dependencies

- Next.js 14, React 18, TypeScript
- TailwindCSS, Recharts
- Three.js, @react-three/fiber, @react-three/drei
- react-markdown

## Running

### Development (two terminals)

```bash
# Terminal 1 — Backend
cd backend
source venv/bin/activate
uvicorn main:app --port 8000 --reload

# Terminal 2 — Frontend
cd frontend
npm run dev
```

### Using the launch script

```bash
./run.sh
```

### Docker

```bash
docker-compose up --build
```

## Configuration

| Variable | Default | Description |
|---|---|---|
| `ALLOWED_ORIGINS` | `*` | CORS origins (space-separated) |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Backend URL for frontend |

## Verification

1. Backend health: `curl http://localhost:8000/health` → `{"status":"alive"}`
2. API docs: http://localhost:8000/docs
3. Frontend: http://localhost:3000

## Troubleshooting

| Issue | Fix |
|---|---|
| Port 8000 in use | `lsof -ti :8000 \| xargs kill` |
| Port 3000 in use | `lsof -ti :3000 \| xargs kill` |
| Corrupted `.next` cache | `rm -rf frontend/.next && npm run dev` |
| Missing `state.json` | Created automatically on first run |
| SentenceTransformers slow | First run downloads model (~500MB) |
