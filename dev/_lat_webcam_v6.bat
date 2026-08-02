@echo off
REM Local webcam latency validation: no phone needed, immediately frames
setlocal EnableExtensions EnableDelayedExpansion
REM dev/ subfolder: go up one level to project root
cd /d "%~dp0.."
set "PROJECT_ROOT=%CD%\"
set "SERVER_DIR=%PROJECT_ROOT%pc\server"
set "RUN_LOG=%PROJECT_ROOT%dev\logs\_lat_webcam_run.log"
set "PYTHON_EXE=python"
if exist "%RUN_LOG%" del /f /q "%RUN_LOG%" 2>nul

echo.
echo  WEB-CAM LATENCY VALIDATION
echo  MODE = webcam headless (= no video window render, ???, ???)
echo  FRAMES LIMIT = 400 (= ~15-20?, ???? [LAT] 7 ???)
echo.

where /q %PYTHON_EXE%
if errorlevel 1 ( echo PYTHON MISSING & goto :END )
if not exist "%SERVER_DIR%\main.py" ( echo MAIN.PY MISSING & goto :END )

cd /d "%SERVER_DIR%"
set PYTHONUNBUFFERED=1
REM ?? headless ??? --frames 400 --no-mouse ???, ????????? pipeline
"%PYTHON_EXE%" main.py --source webcam --frames 400 --show-window --no-mouse > "%RUN_LOG%" 2>&1
set EX=%ERRORLEVEL%

echo.
echo  Process done, exit %EX%
:END
echo.
echo  Press ENTER twice to close.
set /p _W1=1st ENTER: 
set /p _W2=2nd ENTER: 
endlocal
exit /b 0

