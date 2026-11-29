@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3.11 -m venv .venv
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto fail
.venv\Scripts\python.exe -m pip install -r requirements-rag.txt
if errorlevel 1 goto fail
.venv\Scripts\python.exe launch_rag.py
if errorlevel 1 goto fail
exit /b
:fail
echo Advanced setup failed. Use START_WINDOWS.bat for the offline demo or send the error.
pause
