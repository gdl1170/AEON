@echo off
REM ===========================================================================
REM AEON — Setup Script (Windows)
REM ===========================================================================
REM Usage: setup.bat [--dev|--prod|--docker]
REM ===========================================================================

setlocal enabledelayedexpansion

echo.
echo   ╔═══════════════════════════════════════════╗
echo   ║        AEON — Setup                       ║
echo   ║  Adaptive Evolutionary Ontological Network ║
echo   ╚═══════════════════════════════════════════╝
echo.

set MODE=%1
if "%MODE%"=="" set MODE=--dev

REM ── Check prerequisites ────────────────────────────────────────────────────

echo Checking prerequisites...

where python >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo ✗ Python is not installed.
    echo   Download from: https://www.python.org/downloads/
    echo   Make sure to check "Add Python to PATH"
    pause
    exit /b 1
)
echo ✓ Python found

where node >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo ✗ Node.js is not installed.
    echo   Download from: https://nodejs.org/
    pause
    exit /b 1
)
echo ✓ Node.js found

where npm >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo ✗ npm is not installed.
    pause
    exit /b 1
)
echo ✓ npm found

if /I "%MODE%"=="--docker" (
    where docker >nul 2>&1
    if %ERRORLEVEL% neq 0 (
        echo ✗ Docker is not installed.
        echo   Download from: https://www.docker.com/products/docker-desktop/
        pause
        exit /b 1
    )
    echo ✓ Docker found
)

REM ── Copy .env if not exists ────────────────────────────────────────────────
if not exist .env (
    echo Creating .env from .env.example...
    copy .env.example .env >nul
    echo ✓ .env created
) else (
    echo ✓ .env already exists
)

REM ── Docker mode ────────────────────────────────────────────────────────────
if /I "%MODE%"=="--docker" (
    echo.
    echo Setting up with Docker...
    docker compose build
    echo.
    echo ✓ Docker images built
    echo.
    echo   Start with:    docker compose up -d
    echo   Stop with:     docker compose down
    echo   View logs:     docker compose logs -f
    echo.
    echo   Frontend: http://localhost:3000
    echo   Backend:  http://localhost:8000
    echo   API Docs: http://localhost:8000/docs
    pause
    exit /b 0
)

REM ── Backend setup ──────────────────────────────────────────────────────────
echo.
echo Setting up backend...

cd backend

if not exist .venv (
    python -m venv .venv
    echo ✓ Virtual environment created
)

call .venv\Scripts\activate.bat
python -m pip install --quiet --upgrade pip setuptools wheel
pip install --quiet -r requirements.txt

call deactivate
cd ..
echo ✓ Backend ready

REM ── Frontend setup ─────────────────────────────────────────────────────────
echo.
echo Setting up frontend...

cd frontend

if /I "%MODE%"=="--prod" (
    call npm ci
    call npm run build
    echo ✓ Frontend built for production
) else (
    call npm install
    echo ✓ Frontend dependencies installed
)

cd ..

REM ── Done ───────────────────────────────────────────────────────────────────
echo.
echo ╔═══════════════════════════════════════════╗
echo ║       AEON setup complete!                ║
echo ╚═══════════════════════════════════════════╝
echo.

if /I "%MODE%"=="--prod" (
    echo   Start production servers:
    echo     Terminal 1: cd backend ^&^& .venv\Scripts\uvicorn main:app --host 0.0.0.0 --port 8000
    echo     Terminal 2: cd frontend ^&^& npm run start
) else (
    echo   Start development servers:
    echo     Terminal 1: cd backend ^&^& .venv\Scripts\uvicorn main:app --host 0.0.0.0 --port 8000 --reload
    echo     Terminal 2: cd frontend ^&^& npm run dev
)

echo.
echo   Frontend: http://localhost:3000
echo   Backend:  http://localhost:8000
echo   API Docs: http://localhost:8000/docs
echo.

pause
