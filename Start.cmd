@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
if exist ".venv\Scripts\python.exe" goto ready
py -3.13 -c "import sys;assert sys.maxsize>2**32" >nul 2>&1
if not errorlevel 1 (
  py -3.13 -m venv .venv
) else (
  python -c "import sys;assert sys.version_info[:2]==(3,13) and sys.maxsize>2**32" >nul 2>&1
  if errorlevel 1 goto missing
  python -m venv .venv
)
if errorlevel 1 goto fail
:ready
".venv\Scripts\python.exe" -B tools\start.py %*
if errorlevel 1 goto fail
exit /b 0
:missing
echo Please install 64-bit Python 3.13 first. https://www.python.org/downloads/windows/
:fail
echo Check README.md and the error above.
pause
exit /b 1
