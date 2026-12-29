@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0aim-md-mcp.ps1" %*
exit /b %ERRORLEVEL%
