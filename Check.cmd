@echo off
cd /d "%~dp0"
call Start.cmd --check
if not errorlevel 1 pause
