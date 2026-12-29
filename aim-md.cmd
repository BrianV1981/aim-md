@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0aim-md.ps1" %*
exit /b %ERRORLEVEL%
