@echo off
setlocal
cd /d "%~dp0"
if not defined REELKOSHA_VISION_MODEL set "REELKOSHA_VISION_MODEL=qwen2.5vl:3b"
set "REELKOSHA_CHAT_MODEL=%REELKOSHA_VISION_MODEL%"
echo Vision enabled. Visual questions will send selected frames to the local Ollama server.
call Start-With-Ollama.cmd
exit /b %errorlevel%
