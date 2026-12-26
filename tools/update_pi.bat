@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0update_pi.ps1" %*
pause
