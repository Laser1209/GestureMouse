@echo off
REM Test CRLF bat launcher (standalone, no user input) -- simulates mode 2
setlocal EnableExtensions EnableDelayedExpansion
REM dev/ subfolder: go up one level to project root
cd /d "%~dp0.."
set "PROJECT_ROOT=%CD%\"
set "SERVER_DIR=%PROJECT_ROOT%pc\server"
set "RUN_LOG=%PROJECT_ROOT%dev\logs\_test_crlf_v4_run.log"
set "PYTHON_EXE=python"

echo.
echo  STANDALONE TEST: CRLF bat parsing check
echo  Project root = %PROJECT_ROOT%
echo  Server dir   = %SERVER_DIR%
echo  Python exe   = %PYTHON_EXE%
echo.

echo  [P1] where python ...
where /q %PYTHON_EXE%
if errorlevel 1 ( echo  [P1] FAIL & goto :END )
echo  [P1] PASS

echo  [P2] python -V ...
%PYTHON_EXE% -V >nul 2>nul
if errorlevel 1 ( echo  [P2] FAIL & goto :END )
echo  [P2] PASS

echo  [P3] exist main.py ...
if not exist "%SERVER_DIR%\main.py" ( echo  [P3] FAIL & goto :END )
echo  [P3] PASS

echo.
echo  All 3 preflights PASSED = CRLF + parsing is 100%% correct
echo.
echo  Forcing mode 2 (USB + video/status): python main.py --source adb --show-window
echo.

cd /d "%SERVER_DIR%"
(
  echo RUNLOG START %DATE% %TIME%
  echo cwd  = %CD%
  echo exe  = %PYTHON_EXE%
  echo args = main.py --source adb --show-window
  echo ------------------------------------------------
) > "%RUN_LOG%"

set PYTHONUNBUFFERED=1
set "RUN_LOG_T=%RUN_LOG%"
powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference='SilentlyContinue';" ^
  "& '%PYTHON_EXE%' main.py --source adb --show-window 2>&1 | Tee-Object -FilePath '%RUN_LOG_T%' -Append;" ^
  " $ec=0; try { $ec=$LASTEXITCODE } catch {}; exit $ec"
set EXIT_CODE=%ERRORLEVEL%

(
  echo ------------------------------------------------
  echo RUNLOG END %DATE% %TIME%  exit_code = %EXIT_CODE%
) >> "%RUN_LOG%"

echo.
echo  Test finished. exit_code = %EXIT_CODE%
:END
echo.
echo  Press ENTER twice to close test.
set /p _W1=1st ENTER (test): 
set /p _W2=2nd ENTER (test): 
endlocal
exit /b 0

