@echo off
setlocal
title Holo Island setup
cd /d "%~dp0"
echo.
echo  Holo Island setup
echo  -----------------
rem Holo Island needs Python 3.12 (a Windows package it uses has no builds for 3.13+ yet). Other Pythons can stay installed.
set "PY="
py -3.12 -c "import sys" >nul 2>nul && set "PY=py -3.12"
if not defined PY (
  echo  Python 3.12 isn't installed. Installing it now, your other Python versions stay as they are...
  winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  py -3.12 -c "import sys" >nul 2>nul && set "PY=py -3.12"
)
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY (
  echo.
  echo  Couldn't set up Python 3.12 automatically.
  echo  Install it from https://www.python.org/downloads/release/python-3128/  ^(Windows installer 64-bit^),
  echo  then run install.bat again.
  pause & exit /b 1
)
echo  Using: %PY%
echo  Installing what Holo Island needs (one time, about a minute)...
%PY% -m pip install --upgrade pip >nul
%PY% -m pip install -r requirements.txt
if errorlevel 1 ( echo. & echo  Install failed: see the messages above. & pause & exit /b 1 )
echo.
choice /c YN /m " Start Holo Island with Windows"
if errorlevel 2 goto skipstart
%PY% add_to_startup.py
:skipstart
choice /c YN /m " Show Claude Code's status on the island (needs Claude Code)"
if errorlevel 2 goto skiphook
%PY% setup_claude_hook.py
:skiphook
echo.
echo  Starting Holo Island... the first time it finds your apps and asks for your city.
for /f "delims=" %%P in ('%PY% -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))"') do set "PYW=%%P"
start "" "%PYW%" "%~dp0holo_island.pyw"
timeout /t 3 >nul
