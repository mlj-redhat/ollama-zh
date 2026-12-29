@echo off
setlocal
set "APP=%~dp0app_main.py"
where pythonw.exe >nul 2>nul
if not errorlevel 1 (
    start "" pythonw.exe "%APP%" --launch
    exit /b 0
)
where py.exe >nul 2>nul
if not errorlevel 1 (
    start "" py.exe -3 "%APP%" --launch
    exit /b 0
)
where python.exe >nul 2>nul
if not errorlevel 1 (
    start "" python.exe "%APP%" --launch
    exit /b 0
    exit /b 0
)
echo [ERROR] Python 3 was not found. Please install Python 3.10+ from https://www.python.org/downloads/
echo and enable "Add python.exe to PATH" during installation.
pause
exit /b 1
