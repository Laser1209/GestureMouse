@echo off
REM Latency validation standalone launcher (no user input, mode 5 includes overlay)
setlocal EnableExtensions EnableDelayedExpansion
REM dev/ subfolder: go up one level to project root
cd /d "%~dp0.."
set "PROJECT_ROOT=%CD%\"
set "SERVER_DIR=%PROJECT_ROOT%pc\server"
set "RUN_LOG=%PROJECT_ROOT%dev\logs\_lat_run.log"
set "PYTHON_EXE=python"

if exist "%RUN_LOG%" del /f /q "%RUN_LOG%" 2>nul

echo.
echo  STANDALONE LATENCY VALIDATION: mode2 (USB+video/status)
echo  ARGS=--source adb --show-window
echo.

where /q %PYTHON_EXE%
if errorlevel 1 ( echo PYTHON MISSING & goto :END )
%PYTHON_EXE% -V >nul 2>nul
if errorlevel 1 ( echo PYTHON STUB & goto :END )
if not exist "%SERVER_DIR%\main.py" ( echo MAIN.PY MISSING & goto :END )

cd /d "%SERVER_DIR%"
set PYTHONUNBUFFERED=1
powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference='SilentlyContinue';" ^
  "& '%PYTHON_EXE%' main.py --source adb --show-window 2>&1 | Tee-Object -FilePath '%RUN_LOG%';" ^
  " exit $LASTEXITCODE"

:END
echo.
echo  Press ENTER twice.
set /p _W1=1st ENTER: 
set /p _W2=2nd ENTER: 
endlocal
exit /b 0

