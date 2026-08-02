$bat_path = "d:\手势控制电脑demo\启动电脑端.bat"
$content = Get-Content -Raw -LiteralPath $bat_path
$lines = $content -split "`r?`n"
$sb = New-Object System.Text.StringBuilder
foreach ($l in $lines) { [void]$sb.Append($l); [void]$sb.Append("`r`n") }
[System.IO.File]::WriteAllBytes($bat_path, [System.Text.Encoding]::ASCII.GetBytes($sb.ToString()))
$b = [System.IO.File]::ReadAllBytes($bat_path)
$lone = 0
for ($i=0; $i -lt $b.Length; $i++) {
    if ($b[$i] -eq 0x0A) { if ($i -eq 0 -or $b[$i-1] -ne 0x0D) { $lone++ } }
}
Write-Host ("bat CRLF check: size={0} lone_LF={1} (must be 0)" -f $b.Length, $lone)

Write-Host ""
Write-Host "=== Syntax Check ==="
$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = $bat_path
$psi.UseShellExecute = $false
$psi.RedirectStandardInput = $true
$psi.RedirectStandardOutput = $true
$psi.RedirectStandardError = $true
$p = [System.Diagnostics.Process]::Start($psi)
$p.StandardInput.Close()
$outSb = New-Object System.Text.StringBuilder
$errSb = New-Object System.Text.StringBuilder
$evO = Register-ObjectEvent -In $p -EventName OutputDataReceived -Action {
    param($s,$e) if ($null -ne $e.Data) { [void]$outSb.AppendLine($e.Data) }
}
$evE = Register-ObjectEvent -In $p -EventName ErrorDataReceived -Action {
    param($s,$e) if ($null -ne $e.Data) { [void]$errSb.AppendLine($e.Data) }
}
$p.BeginOutputReadLine()
$p.BeginErrorReadLine()
$done = $p.WaitForExit(10000)
if (-not $done) { try { $p.Kill() } catch {} }
Start-Sleep -Milliseconds 400
Write-Host ("bat exit={0} wait_done={1}" -f $p.ExitCode, $done)
Write-Host ""
$outStr = $outSb.ToString()
Write-Host "--- bat output head 150 lines ---"
$oLines = $outStr -split "`r?`n"
for ($i=0; $i -lt [Math]::Min($oLines.Length,150); $i++) {
    Write-Host (" {0,4}| {1}" -f ($i+1), $oLines[$i])
}
Write-Host ""
Write-Host "--- Key checks ---"
$K=0
$bad_cmd = $outStr -match '不是内部或外部命令|系统找不到指定的路径|系统找不到指定的文件'
if ($bad_cmd) {
    Write-Host "FAIL: bat still has CMD-level parse errors"
} else {
    Write-Host "OK1: bat no CMD-level parse errors"
    $K++
}
$pyenc = $outStr -match 'PYTHONIOENCODING=ascii:backslashreplace'
if ($pyenc) {
    Write-Host "OK2: PYTHONIOENCODING printed"
    $K++
} else { Write-Host "PARTIAL: OK2 not matched" }
$mode2 = $outStr -match 'Starting mode 2'
if ($mode2) {
    Write-Host "OK3: fell back to default mode 2"
    $K++
} else { Write-Host "PARTIAL: OK3 not matched (python may still be running after 10s = normal)" }
Write-Host ("Checks = {0}/3" -f $K)
Write-Host ""
Write-Host "stderr (useful lines, top 25):"
$eLines = ($errSb.ToString() -split "`r?`n") | Where-Object { $_.Trim().Length -gt 0 } | Select-Object -First 25
foreach ($el in $eLines) { Write-Host ("  E | {0}" -f $el) }
try { Unregister-Event -SourceIdentifier $evO.Name -ErrorAction SilentlyContinue } catch {}
try { Unregister-Event -SourceIdentifier $evE.Name -ErrorAction SilentlyContinue } catch {}
