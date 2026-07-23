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
    if ($LASTEXITCODE -ne 0) { throw "pyinstaller failed with exit code $LASTEXITCODE.." }
    Write-Host "built: $(Join-Path $root 'twitterbanner.exe')"
}
finally {
    Pop-Location
}
