@echo off
rem Uruchomienie przez uv: przy pierwszym starcie uv sam pobiera Pythona i biblioteki (wersje z uv.lock).
where uv >nul 2>nul
if errorlevel 1 (
  echo Brak programu uv. Instalacja: https://docs.astral.sh/uv/getting-started/installation/ 1>&2
  exit /b 1
)
uv run --project "%~dp0." --no-dev --frozen --quiet sound-matcher %*
