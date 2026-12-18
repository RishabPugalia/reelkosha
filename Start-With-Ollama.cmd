@echo off
setlocal
cd /d "%~dp0"
if not defined REELKOSHA_CHAT_MODEL set "REELKOSHA_CHAT_MODEL=qwen2.5:3b"
set "REELKOSHA_OLLAMA_URL=http://127.0.0.1:11434"
set "OLLAMA_HOST=127.0.0.1:11434"
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "PATH=%LOCALAPPDATA%\Programs\Ollama;%PATH%"
where ollama.exe >nul 2>&1
if errorlevel 1 goto missing
ollama.exe list >nul
if errorlevel 1 goto stopped
ollama.exe show "%REELKOSHA_CHAT_MODEL%" >nul 2>&1
if not errorlevel 1 goto ready
echo Downloading %REELKOSHA_CHAT_MODEL% for local answers...
ollama.exe pull "%REELKOSHA_CHAT_MODEL%"
if errorlevel 1 goto download
:ready
set "REELKOSHA_LLM=ollama"
call Start-ReelKosha.cmd
exit /b %errorlevel%
:missing
echo Cannot find ollama.exe. Install Ollama from https://ollama.com/download/windows then reopen VS Code.
goto offline
:stopped
echo Ollama is installed but the server at 127.0.0.1:11434 is unavailable.
echo Open Ollama from the Start menu or run "ollama serve" in another terminal, then retry.
goto offline
:download
echo Could not download %REELKOSHA_CHAT_MODEL%. Check the error above, connection and disk space.
echo Retry in PowerShell with "ollama pull %REELKOSHA_CHAT_MODEL%".
:offline
echo Continuing with visual search and source excerpts. Generated answers will be off.
set "REELKOSHA_LLM=extractive"
set "REELKOSHA_VISION_MODEL="
call Start-ReelKosha.cmd
exit /b %errorlevel%
