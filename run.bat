@echo off
REM ===========================================================================
REM AEON — Run Script (Windows)
REM ===========================================================================
REM Starts both backend and frontend in development mode.
REM Usage: run.bat
REM ===========================================================================

setlocal enabledelayedexpansion

echo.
echo   ╔═══════════════════════════════════════════╗
echo   ║        AEON is starting...                ║
echo   ║  Adaptive Evolutionary Ontological Network ║
echo   ╚═══════════════════════════════════════════╝
echo.

REM ── Check .env ───────────────────────────────────────────────────────────────
if not exist .env (
    echo No .env found. Copying from .env.example...
    copy .env.example .env >nul
)

REM ── Kill stale processes ─────────────────────────────────────────────────────
echo Checking ports...
for %%p in (8000 3000) do (
    netstat -ano | findstr :%%p >nul 2>&1
    if !ERRORLEVEL! equ 0 (
        echo Port %%p is in use. Close the other process or use a different port.
    )
)

REM ── Check venv ───────────────────────────────────────────────────────────────
if not exist backend\.venv (
    echo Virtual environment not found. Run setup.bat first.
    pause
    exit /b 1
)

REM ── Start backend ────────────────────────────────────────────────────────────
echo.
echo Starting backend on port 8000...

start "AEON-Backend" /B /MIN cmd /c "cd backend && .venv\Scripts\uvicorn main:app --host 0.0.0.0 --port 8000 --reload"

REM Wait for backend
echo Waiting for backend...
:wait_backend
timeout /t 2 /nobreak >nul
curl -s http://localhost:8000/health >nul 2>&1
if errorlevel 1 goto wait_backend
echo Backend is ready

REM ── Start frontend ───────────────────────────────────────────────────────────
echo.
echo Starting frontend on port 3000...

start "AEON-Frontend" /B /MIN cmd /c "cd frontend && npx next dev --port 3000"

REM ── Show info ────────────────────────────────────────────────────────────────
echo.
echo ╔═══════════════════════════════════════════╗
echo ║       AEON is running                     ║
echo ╚═══════════════════════════════════════════╝
echo.
echo   Frontend: http://localhost:3000
echo   Backend:  http://localhost:8000
echo   API Docs: http://localhost:8000/docs
echo   Metrics:  http://localhost:8000/metrics
echo.
echo   Close this window to stop both servers.
echo.

REM Keep window open
pause >nul
