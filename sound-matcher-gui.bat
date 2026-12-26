@echo off
rem Okno programu. Przy pierwszym starcie uv pobiera Pythona i biblioteki (wersje z uv.lock), razem z Qt.
where uv >nul 2>nul
if errorlevel 1 (
  echo Brak programu uv. Instalacja: https://docs.astral.sh/uv/getting-started/installation/ 1>&2
  pause
  exit /b 1
)
uv sync --project "%~dp0." --inexact --extra gui --no-dev --frozen
if errorlevel 1 (
  pause
  exit /b 1
)
start "" "%~dp0.venv\Scripts\sound-matcher-gui.exe" %*
