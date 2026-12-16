@echo off
setlocal
cd /d "%~dp0"
set "OLLAMA_EXE=ollama.exe"
where "%OLLAMA_EXE%" >nul 2>&1
if not errorlevel 1 goto model
set "OLLAMA_EXE=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if not exist "%OLLAMA_EXE%" goto missing
:model
"%OLLAMA_EXE%" show qwen2.5:3b >nul 2>&1
if not errorlevel 1 goto ready
echo Downloading Qwen 2.5 3B for local answers...
"%OLLAMA_EXE%" pull qwen2.5:3b
if errorlevel 1 goto pull_failed
:ready
set "REELKOSHA_LLM=ollama"
set "REELKOSHA_CHAT_MODEL=qwen2.5:3b"
call "%~dp0Start-ReelKosha.cmd"
exit /b %errorlevel%
:missing
echo Install and open Ollama, then try again.
pause
exit /b 1
:pull_failed
echo Open Ollama and check the download error above, then try again.
pause
exit /b 1
