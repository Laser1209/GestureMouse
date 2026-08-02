# GestureMouse PC Server Launcher - PowerShell (ASCII safe)
# Right-click -> Run with PowerShell, or: powershell -NoProfile -File "D:\??????demo\?????.ps1"

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding       = [System.Text.Encoding]::UTF8

$RootDir   = Split-Path -Parent $MyInvocation.MyCommand.Path
$ServerDir = Join-Path $RootDir "pc\server"
$MainPy    = Join-Path $ServerDir "main.py"

if (-not $env:JAVA_HOME) {
    $env:JAVA_HOME = "C:\Program Files\Microsoft\jdk-17.0.8.101-hotspot"
}
if (-not $env:ANDROID_SDK) {
    $env:ANDROID_SDK = "$env:LOCALAPPDATA\Android\Sdk"
}
$tools = Join-Path $env:ANDROID_SDK "platform-tools"
$env:PATH = "$env:JAVA_HOME\bin;$tools;$env:PATH"

$Python = "python"

function Write-Section($msg) {
    Write-Host ""
    Write-Host ("=" * 60) -ForegroundColor Cyan
    Write-Host "  $msg" -ForegroundColor Cyan
    Write-Host ("=" * 60) -ForegroundColor Cyan
}
function Test-Critical($label, $path) {
    $ok = Test-Path $path
    if ($ok) { Write-Host "  [OK] $label  : $path" -ForegroundColor Green }
    else     { Write-Host "  [!!] $label  : $path  (NOT FOUND!)" -ForegroundColor Red }
    return $ok
}

Write-Section "GestureMouse PC Server - Preflight Checks"
$pyCmd = Get-Command $Python -ErrorAction SilentlyContinue
$pyPath = if ($pyCmd) { $pyCmd.Source } else { "NOT FOUND" }
$okPy   = Test-Critical "Python interpreter" $pyPath
$okAdb  = Test-Critical "adb.exe"          (Join-Path $tools "adb.exe")
$okMain = Test-Critical "main.py"          $MainPy

if (-not ($okPy -and $okMain)) {
    Write-Host ""
    Write-Host "  Missing critical dependencies, abort." -ForegroundColor Red
    Read-Host "Press Enter to exit"
    exit 1
}

Write-Host ""
Write-Host "  Project root : $RootDir"
Write-Host "  Server dir   : $ServerDir"
Write-Host "  JAVA_HOME    : $env:JAVA_HOME"
Write-Host "  Platform-tools: $tools"

Write-Section "Choose launch mode"
Write-Host "  1) USB phone stream (headless - control mouse only)"
Write-Host "  2) USB phone stream + video/status window (RECOMMENDED default)"
Write-Host "  3) Local webcam (headless)"
Write-Host "  4) Local webcam + video/status window"
Write-Host "  5) USB + video/status + BLUE OVERLAY RINGS (debug cursor offset only)"
Write-Host ""
$choice = Read-Host "Enter [1-5] (default 2)"
if ([string]::IsNullOrWhiteSpace($choice)) { $choice = "2" }

$modes = @{
    "1" = @("--source", "adb", "--headless")
    "2" = @("--source", "adb", "--show-window")
    "3" = @("--source", "webcam", "--headless")
    "4" = @("--source", "webcam", "--show-window")
    "5" = @("--source", "adb", "--overlay", "--show-window")
}
if (-not $modes.ContainsKey($choice)) {
    Write-Host "  Invalid choice, using mode 2." -ForegroundColor Yellow
    $choice = "2"
}
$CliArgs = $modes[$choice]

Write-Host ""
if ($choice -eq "5") {
    Write-Host "  Mode 5 note: draws blue overlay rings on top of real cursor for" -ForegroundColor Yellow
    Write-Host "  debug. For normal use choose mode 2 (no double-cursor offset)." -ForegroundColor Yellow
    Write-Host ""
}
Write-Host "  Command: $Python main.py $($CliArgs -join ' ')"
Write-Host "  Working directory: $ServerDir"
Write-Host "  Press Ctrl+C to stop" -ForegroundColor Gray
Write-Host ""

try {
    Push-Location $ServerDir
    & $Python $MainPy @CliArgs
} finally {
    Pop-Location
}
Write-Host ""
Write-Host "  Process exited. Press Enter to close..."
Read-Host
