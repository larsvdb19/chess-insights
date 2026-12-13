@echo off
rem Start the chess tool (Windows): double-click this file.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Eerste start: Python-omgeving aanmaken in .venv ...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist .venv\.installed (
  echo Afhankelijkheden installeren ...
  .venv\Scripts\python.exe -m pip install -q -e . && type nul > .venv\.installed
)
.venv\Scripts\chess-insights.exe serve %*
pause
