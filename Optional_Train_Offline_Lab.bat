@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Run 01_Setup_Windows.bat first.
 pause
 exit /b 1
)
if "%~1"=="" (
 echo Drag your timestamp,count CSV onto this batch file to train a separate dashboard.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" train.py --csv "%~1" --out custom
if errorlevel 1 (
 echo Training failed. Check the CSV requirements in README.md.
 pause
 exit /b 1
)
start "" "custom\index.html"
pause
