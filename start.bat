@echo off
rem Starts Holo Island with Python 3.12 (double-click this if it isn't running)
cd /d "%~dp0"
for /f "delims=" %%P in ('py -3.12 -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))"') do set "PYW=%%P"
if not defined PYW set "PYW=pythonw"
start "" "%PYW%" "%~dp0holo_island.pyw"
