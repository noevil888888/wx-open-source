@echo off
setlocal
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -File "%~dp0WX-MCP.ps1" -Mode Install
if errorlevel 1 echo Setup failed. Review the error above.
pause
