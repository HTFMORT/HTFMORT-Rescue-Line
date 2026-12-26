@echo off
echo Installs the speaker driver on the Pi (once). Connect the amplifier with the robot OFF, then switch it on.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0update_pi.ps1" -Speaker %*
pause
