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
where stockfish >nul 2>nul || if not defined STOCKFISH_PATH echo Let op: Stockfish niet gevonden. Download het via stockfishchess.org en start met: start.bat --stockfish C:\pad\naar\stockfish.exe
.venv\Scripts\chess-insights.exe serve %*
pause
