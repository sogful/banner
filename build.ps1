# builds index.py into a single windowless exe named twitterbanner.exe in the
# repo root. config.ini, .env and media/ stay external (read next to the exe),
# so they can be edited without rebuilding. intermediate artifacts go to build/.
#
# note: pyinstaller writes its INFO logs to stderr. do NOT use
# $ErrorActionPreference = "Stop" here: when this output is redirected (the tray
# relauncher pipes it to a log), Stop turns the first stderr line into a fatal
# NativeCommandError and kills the build. we check $LASTEXITCODE instead.

$ErrorActionPreference = "Continue"
$root = $PSScriptRoot
$verfile = Join-Path $root "version_info.txt"
$iconfile = Join-Path $root "media\icon.png"
$work = Join-Path $root "build"

Push-Location $root
try {
    python -m PyInstaller `
        --noconfirm `
        --onefile `
        --noconsole `
        --name "twitterbanner" `
        --collect-submodules x_client_transaction `
        --collect-all emoji `
        --icon "$iconfile" `
        --version-file "$verfile" `
        --distpath "$root" `
        --workpath "$work" `
        --specpath "$work" `
        "index.py"
    if ($LASTEXITCODE -ne 0) { throw "pyinstaller failed with exit code $LASTEXITCODE" }
    Write-Host "built: $(Join-Path $root 'twitterbanner.exe')"
}
finally {
    Pop-Location
}
