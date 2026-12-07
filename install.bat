@echo off
title Holo Island setup
cd /d "%~dp0"
echo.
echo  Holo Island setup
echo  -----------------
where python >nul 2>nul
if errorlevel 1 (
  echo  Python isn't installed. Get Python 3.12 from https://www.python.org/downloads/
  echo  and tick "Add python.exe to PATH" in the installer, then run this again.
  pause & exit /b 1
)
echo  Installing what Holo Island needs (one time, about a minute)...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements.txt
if errorlevel 1 ( echo  Install failed: see the messages above. & pause & exit /b 1 )
echo.
choice /c YN /m " Start Holo Island with Windows"
if errorlevel 2 goto skipstart
python add_to_startup.py
:skipstart
choice /c YN /m " Show Claude Code's status on the island (needs Claude Code)"
if errorlevel 2 goto skiphook
python setup_claude_hook.py
:skiphook
echo.
echo  Starting Holo Island... it asks for your city and finds your apps the first time.
start "" pythonw holo_island.pyw
timeout /t 3 >nul
