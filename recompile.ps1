# launched in its own visible console by the tray's "recompile and reopen".
# waits for every running twitterbanner.exe (onefile = parent bootloader +
# child) to exit so the exe unlocks, rebuilds from index.py with live output,
# then relaunches. milestones go to build/recompile.log; full build output
# stays on screen so it is watchable.

param([string]$procName = "twitterbanner")

$root = $PSScriptRoot
$work = Join-Path $root "build"
$log  = Join-Path $work "recompile.log"
$exe  = Join-Path $root "$procName.exe"
if (-not (Test-Path $work)) { New-Item -ItemType Directory -Force $work | Out-Null }

function note($msg) {
    $line = "$(Get-Date -Format o)  $msg"
    Write-Host $line
    $line | Out-File -FilePath $log -Append -Encoding utf8
}

Write-Host "=== twitterbanner recompile ===" -ForegroundColor Cyan
note "recompile requested"

# wait until the exe is fully unlocked (all instances gone)
$tries = 0
while ((Get-Process -Name $procName -ErrorAction SilentlyContinue) -and $tries -lt 200) {
    Start-Sleep -Milliseconds 300
    $tries++
}
note "all '$procName' processes exited (after $tries checks)"

note "building (this can take a minute).."
try {
    & (Join-Path $root "build.ps1")   # prints straight to this console
    $code = $LASTEXITCODE
} catch {
    Write-Host $_ -ForegroundColor Red
    $code = 1
}
note "build finished, exit code $code"

if ((Test-Path $exe) -and $code -eq 0) {
    Start-Process $exe
    note "relaunched $exe"
    Write-Host "done - closing in 5s.." -ForegroundColor Green
    Start-Sleep -Seconds 5
} else {
    Write-Host "BUILD FAILED - not relaunched, see output above." -ForegroundColor Red
    Read-Host "press Enter to close"
}
