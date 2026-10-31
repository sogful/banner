param([switch]$clean)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$verfile = Join-Path $root "version_info.txt"
$iconfile = Join-Path $root "media\icon.png"
$work = Join-Path $root "build"

Push-Location $root
try {
    $cleanup = @()
    if ($clean) {$cleanup = @("--clean")}
    python -m PyInstaller `
        --noconfirm `
        @cleanup `
        --onefile `
        --noconsole `
        --name "twitterbanner" `
        --collect-submodules x_client_transaction `
        --hidden-import fontTools.ttLib.tables._c_m_a_p `
        --collect-submodules fontTools.ttLib.tables `
        --collect-data emoji `
        --collect-submodules emoji `
        --exclude-module numpy `
        --exclude-module IPython `
        --exclude-module matplotlib `
        --exclude-module black `
        --exclude-module jedi `
        --exclude-module nbformat `
        --exclude-module jsonschema `
        --exclude-module pytest `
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
