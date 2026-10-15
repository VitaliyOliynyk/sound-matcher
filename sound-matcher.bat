@echo off
setlocal
set "PYTHONPATH=%~dp0;%PYTHONPATH%"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -X utf8 -m sound_matcher %*
