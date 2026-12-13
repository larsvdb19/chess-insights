@echo off
rem Start the chess tool (Windows): double-click this file.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Eerste start: Python-omgeving aanmaken in .venv ...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
rem (Re)install on every start: a no-op when nothing changed, picks up new dependencies after git pull.
echo Afhankelijkheden controleren ...
.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check -e .
.venv\Scripts\chess-insights.exe serve %*
pause
