@echo off
REM GestureMouse PC launcher - CMD safe, NEVER auto-closes
REM IMPORTANT: file MUST be saved with CRLF line endings, ANSI/ASCII encoding

cd /d "%~dp0"
set "PROJECT_ROOT=%CD%\"
set "SERVER_DIR=%PROJECT_ROOT%pc\server"
set "RUN_LOG=%PROJECT_ROOT%dev\logs\_last_run.log"
set "PYTHON_EXE=python"

echo.
echo     ______                __                  __  ___                    
echo    / ____/_  _____  _____/ /________  _____  /  ^|/  /___  __  __________ 
echo   / / __/ / / / _ \/ ___/ __/ ___/ / / / _ \/ /^|_/ / __ \/ / / / ___/ _ \ 
echo  / /_/ / /_/ /  __(__  ) /_/ /  / /_/ /  __/ /  / / /_/ / /_/ (__  )  __/ 
echo  \____/\__,_/\___/____/\__/_/   \__,_/\___/_/  /_/\____/\__,_/____/\___/
echo.
echo  Project root = %PROJECT_ROOT%
echo  Server dir   = %SERVER_DIR%
echo  Log file     = %RUN_LOG%
echo  Python exe   = %PYTHON_EXE%
echo.

if exist "%RUN_LOG%" del /f /q "%RUN_LOG%" 2>nul

where /q %PYTHON_EXE%
if errorlevel 1 goto :ERR_PY_MISSING

%PYTHON_EXE% -V >nul 2>nul
if errorlevel 1 goto :ERR_PY_STUB

if not exist "%SERVER_DIR%\main.py" goto :ERR_NO_MAIN


set "GM_LOGO_ICO=%PROJECT_ROOT%GM_LOGO.ico"
set "BUILD_ICON=%PROJECT_ROOT%dev\_build_console_icon.py"
set "SET_ICON=%PROJECT_ROOT%dev\_set_console_icon.py"
if exist "%BUILD_ICON%" (
  echo.
  echo  [LOGO] Build console ico: %GM_LOGO_ICO%
  %PYTHON_EXE% "%BUILD_ICON%"
)
if exist "%SET_ICON%" if exist "%GM_LOGO_ICO%" (
  echo  [LOGO] Apply console ico to this window: %GM_LOGO_ICO%
  %PYTHON_EXE% "%SET_ICON%" "%GM_LOGO_ICO%"
)
REM ====== END console icon ======

echo.

:ASK_MODE
echo.
echo  ------------------------------------------------------------
echo   Launch modes:
echo     1  USB (headless)        control mouse only, no window
echo     2  USB + video/status    default recommended
echo     3  Webcam (headless)     no window
echo     4  Webcam + video/status
echo     5  USB + video + overlay rings (debug cursor offset)
echo  ------------------------------------------------------------
echo.
set CHOICE=2
set /p CHOICE=Choose 1-5 or ENTER for default (2): 
if "%CHOICE%"=="" set CHOICE=2

set ARGS=
if "%CHOICE%"=="1" set ARGS=--source adb --headless
if "%CHOICE%"=="2" set ARGS=--source adb --show-window
if "%CHOICE%"=="3" set ARGS=--source webcam --headless
if "%CHOICE%"=="4" set ARGS=--source webcam --show-window
if "%CHOICE%"=="5" set ARGS=--source adb --overlay --show-window

if "%ARGS%"=="" (
  echo  WARN: "%CHOICE%" invalid, fallback to mode 2
  set CHOICE=2
  set ARGS=--source adb --show-window
)

echo.
echo  Starting mode %CHOICE% : %PYTHON_EXE% main.py %ARGS%
echo.

cd /d "%SERVER_DIR%"

(
  echo RUNLOG START %DATE% %TIME%
  echo cwd  = %CD%
  echo exe  = %PYTHON_EXE%
  echo args = main.py %ARGS%
  echo ------------------------------------------------
) > "%RUN_LOG%"

set PYTHONUNBUFFERED=1
REM ====== 乱码最小化修复 (2026-08-03 根因):
REM 乱码形态: 用户截图出现 U+FFFD + 乱拼中文 (写入→ 被 CMD 按 GBK 解释)
REM 根因层:
REM   1) Python print('写入→SetCursorPos') 输出 UTF-8 3字节 (E2 86 92)
REM   2) 外层 CMD 默认 CP936/GBK 按双字节组合 → 产生 GBK 错拼中文 (漩濊/浼斅欑...)
REM   3) 之前我们在 main.py 用 reconfigure(encoding=utf-8) 做了二次错码, 反而恶化
REM 最小化修复:
REM   1) bat 侧: PYTHONIOENCODING=ascii:backslashreplace  → Python 子进程 IO 层走 ASCII
REM      任何中文字符自动变成 \\uXXXX / \\xXX, 100% GBK安全 (而且是可还原的)
REM   2) main.py 侧: errors=backslashreplace + 所有 print 中的中文 → ASCII tags (上一节已完成)
REM   3) chcp 65001 尝试切 UTF-8, 失败就 fallback 不炸 (老 Win7 没有也没事)
chcp 65001 >nul 2>nul
set PYTHONIOENCODING=ascii:backslashreplace
echo  [IO] PYTHONIOENCODING=%PYTHONIOENCODING%
call :RUN_TEE
set EXIT_CODE=%ERRORLEVEL%

(
  echo ------------------------------------------------
  echo RUNLOG END %DATE% %TIME%  exit_code = %EXIT_CODE%
) >> "%RUN_LOG%"

echo.
if "%EXIT_CODE%"=="0" (
  echo  [OK] Python exit clean (code 0).
) else (
  echo  [ERR] Python crash exit_code = %EXIT_CODE%.
  echo  Last 40 lines of log = %RUN_LOG%:
  echo.
  powershell -NoProfile -NonInteractive -Command ^
    "$L=Get-Content -LiteralPath '%RUN_LOG%' -Tail 40;" ^
    "$i=0; foreach ($l in $L) { $i++; Write-Host ('  {0,3}: {1}' -f $i, $l) }"
  echo.
  echo  Full trace: %RUN_LOG%  (open in Notepad)
  echo.
  echo  Quick fixes by exit_code:
  echo   9009 = python not on PATH at exec time
  echo   2    = argparse error
  echo   1/-1 = ImportError / camera / ADB / runtime error
)
echo.
goto :FINISH_OK

:RUN_TEE
REM Native CMD tee: stdout/stderr append both to screen AND log file.
REM Uses a small temp ps pipe that behaves like Tee, but avoids the
REM full PowerShell process startup overhead on every Python line.
set "RUN_LOG_T=%RUN_LOG%"
powershell -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command ^
  "$ErrorActionPreference='SilentlyContinue';" ^
  "& '%PYTHON_EXE%' main.py %ARGS% 2>&1 | Tee-Object -FilePath '%RUN_LOG_T%' -Append;" ^
  " $ec=0; try { $ec=$LASTEXITCODE } catch {}; exit $ec"
exit /b %ERRORLEVEL%

:ERR_PY_MISSING
echo  [E1] Python NOT on PATH.
echo   Fix: reinstall Python 3.10+ with "Add Python to PATH" checked,
echo   or edit this bat: set PYTHON_EXE=D:\Python3XX\python.exe
goto :FINISH_FAIL

:ERR_PY_STUB
echo  [E2] "%PYTHON_EXE%" cannot run version check.
echo   99pct cause: 0KB Windows Store stub.
echo   Fix: Start Menu -^> Manage app execution aliases -^> OFF:
echo        [ ] python.exe   (App Installer)
echo        [ ] python3.exe  (App Installer)
goto :FINISH_FAIL

:ERR_NO_MAIN
echo  [E3] main.py not found at: %SERVER_DIR%\main.py
echo   PROJECT_ROOT = %PROJECT_ROOT%
goto :FINISH_FAIL

:FINISH_FAIL
echo.
echo  Launch aborted BEFORE starting Python. Fix the issue above.
:FINISH_OK
echo.
echo  DONE. This window will NOT close itself.
echo  Press ENTER twice to close, or click the X.
set /p _W1=1st ENTER: 
set /p _W2=2nd ENTER: 
exit /b 0
