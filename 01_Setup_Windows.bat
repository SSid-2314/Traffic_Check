@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto install
py -3.12 -m venv .venv
if not errorlevel 1 goto install
python -m venv .venv
if errorlevel 1 goto failed
:install
".venv\Scripts\python.exe" -m pip install -r requirements-live.txt
if errorlevel 1 goto failed
echo Ready. Run 02_Start_Dashboard.bat
pause
exit /b 0
:failed
echo Setup failed. Check the error above and use 64-bit Python 3.12 with internet access.
pause
exit /b 1
