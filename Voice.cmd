@echo off
cd /d "%~dp0"
call Start.cmd --voice
if not errorlevel 1 pause
