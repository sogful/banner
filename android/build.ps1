param(
    [string]$sdk = "$env:LOCALAPPDATA\Android\Sdk",
    [string]$jdk = "C:\Program Files\Java\jdk-21.0.12"
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$build = Join-Path $root "build"
$tools = (Get-ChildItem -LiteralPath "$sdk\build-tools" -Directory | Sort-Object Name -Descending | Select-Object -First 1).FullName
$platform = (Get-ChildItem -LiteralPath "$sdk\platforms" -Directory | Sort-Object Name -Descending | Select-Object -First 1).FullName
$jar = Join-Path $platform "android.jar"
$previous = $env:JAVA_HOME
$env:JAVA_HOME = $jdk

function checked {
    param([string]$file, [string[]]$arguments)
    & $file @arguments
    if ($LASTEXITCODE -ne 0) {throw "$file failed: $LASTEXITCODE"}
}

try {
    New-Item -ItemType Directory -Force "$build\classes" | Out-Null
    checked "$tools\aapt2.exe" @("compile", "--dir", "$root\res", "-o", "$build\resources.zip")
    checked "$tools\aapt2.exe" @("link", "-o", "$build\unsigned.apk", "--manifest", "$root\AndroidManifest.xml", "-I", $jar, "--java", "$build\generated", "$build\resources.zip")
    $sources = @(Get-ChildItem -LiteralPath "$root\src", "$build\generated" -Recurse -Filter "*.java" | ForEach-Object {$_.FullName})
    checked "$jdk\bin\javac.exe" (@("-source", "8", "-target", "8", "-classpath", $jar, "-d", "$build\classes") + $sources)
    $classes = @(Get-ChildItem -LiteralPath "$build\classes" -Recurse -Filter "*.class" | ForEach-Object {$_.FullName})
    checked "$tools\d8.bat" (@("--lib", $jar, "--min-api", "26", "--output", "$build\classes.zip") + $classes)
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    Copy-Item -LiteralPath "$build\unsigned.apk" -Destination "$build\unaligned.apk" -Force
    $dex = [System.IO.Compression.ZipFile]::OpenRead("$build\classes.zip")
    $apk = [System.IO.Compression.ZipFile]::Open("$build\unaligned.apk", [System.IO.Compression.ZipArchiveMode]::Update)
    try {
        foreach ($entry in $dex.Entries) {
            $target = $apk.CreateEntry($entry.FullName)
            $inputstream = $entry.Open()
            $outputstream = $target.Open()
            try {$inputstream.CopyTo($outputstream)} finally {$inputstream.Dispose(); $outputstream.Dispose()}
        }
    } finally {$dex.Dispose(); $apk.Dispose()}
    if (-not (Test-Path -LiteralPath "$build\banner.jks")) {
        checked "$jdk\bin\keytool.exe" @("-genkeypair", "-keystore", "$build\banner.jks", "-storepass", "android", "-keypass", "android", "-alias", "banner", "-dname", "CN=banner", "-keyalg", "RSA", "-validity", "10000")
    }
    checked "$tools\zipalign.exe" @("-f", "4", "$build\unaligned.apk", "$build\aligned.apk")
    checked "$tools\apksigner.bat" @("sign", "--ks", "$build\banner.jks", "--ks-pass", "pass:android", "--key-pass", "pass:android", "--out", "$build\banner.apk", "$build\aligned.apk")
    checked "$tools\apksigner.bat" @("verify", "$build\banner.apk")
    Write-Output "$build\banner.apk"
} finally {$env:JAVA_HOME = $previous}
