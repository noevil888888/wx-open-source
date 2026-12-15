@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  echo Python 3.10+ is required. Install from https://www.python.org/downloads/windows/
  pause
  exit /b 1
)
py -3 scanner.py desktop --out "%~dp0reports\onenote"
set "RC=%ERRORLEVEL%"
if exist "%~dp0reports\onenote\report.html" start "" "%~dp0reports\onenote\report.html"
echo Exit code: %RC% ^(0=complete, 2=partial^)
pause
exit /b %RC%
