@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto deps
echo Setting up ReelKosha with Python 3.12 or 3.11...
py -3.12 -m venv .venv 2>nul
if not errorlevel 1 goto deps
py -3.11 -m venv .venv 2>nul
if not errorlevel 1 goto deps
python -m venv .venv
if errorlevel 1 goto failed
:deps
if exist ".venv\rk-v2-installed" goto launch
echo Installing local dependencies including automatic speech recognition...
".venv\Scripts\python.exe" -m pip install -r requirements-speech.txt
if not errorlevel 1 goto ready
echo Speech setup failed. Trying the base app with captions...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
goto launch
:ready
echo ready >".venv\rk-v2-installed"
:launch
if exist ".venv\rk-search-ready" goto run
echo Preparing the embedding model and reranker...
".venv\Scripts\python.exe" -m reelkosha.models
if errorlevel 1 goto fallback
echo ready >".venv\rk-search-ready"
goto run
:fallback
echo Could not download search models. Starting keyword search for this session.
set "REELKOSHA_SEARCH=keyword"
:run
".venv\Scripts\python.exe" run.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo Setup did not complete. Use Python 3.12 or 3.11 and check README.md.
pause
exit /b 1
