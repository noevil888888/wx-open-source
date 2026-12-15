@echo off
cd /d "%~dp0"
set /p "ROOT=Enter the full folder path (without quotes): "
if not defined ROOT exit /b 1
py -3 scanner.py local --path "%ROOT%" --out "%~dp0reports\local"
set "RC=%ERRORLEVEL%"
if exist "%~dp0reports\local\report.html" start "" "%~dp0reports\local\report.html"
echo Exit code: %RC% ^(0=complete, 2=partial^)
pause
exit /b %RC%
