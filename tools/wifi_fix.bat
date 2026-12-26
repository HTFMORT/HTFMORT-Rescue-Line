@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0wifi_fix.ps1" %*
pause
