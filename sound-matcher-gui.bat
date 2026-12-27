@echo off
rem Okno uruchamiane z kodu: program okna z katalogu build, konsola z .venv (wersje bibliotek z uv.lock).
set "WINDOW=%~dp0build\window\sound-matcher-gui.exe"
if not exist "%WINDOW%" (
  echo Program okna nie jest jeszcze zbudowany. Polecenie ^(potrzebny Docker^): uv run --group app build_app.py 1>&2
  pause
  exit /b 1
)
uv sync --project "%~dp0." --inexact --no-dev --frozen
if errorlevel 1 (
  pause
  exit /b 1
)
set "SOUND_MATCHER_CONSOLE=%~dp0.venv\Scripts\sound-matcher.exe"
start "" "%WINDOW%"
