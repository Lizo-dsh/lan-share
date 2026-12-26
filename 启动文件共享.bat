@echo off
setlocal
cd /d "%~dp0"
if not exist "shared" mkdir "shared"

set BIND=0.0.0.0
set PORT=10001

where python >nul 2>nul
if %errorlevel%==0 (
  python "%~dp0server.py" --bind %BIND% --port %PORT% --root "%~dp0shared"
  goto done
)
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 "%~dp0server.py" --bind %BIND% --port %PORT% --root "%~dp0shared"
  goto done
)
echo Python 3 was not found in PATH. Install Python 3 or add it to PATH.
pause
exit /b 1

:done
if errorlevel 1 pause
