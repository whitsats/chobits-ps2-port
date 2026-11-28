param(
    [ValidateSet("zip", "direct")]
    [string]$Mode = "zip",
    [string]$Serial = "",
    [string]$ApkPath = "d:\Code\Chobits\local\android\Chobits_WebGAL_debug.apk",
    [string]$ZipPath = "d:\Code\Chobits\local\android\chobits_game.zip",
    [switch]$SkipAssets,
    [switch]$Launch
)

$ErrorActionPreference = "Stop"

$adbCandidates = @(
    "D:\SoftWares\AndroidSDK\platform-tools\adb.exe",
    $(if ($env:ANDROID_HOME) { Join-Path $env:ANDROID_HOME "platform-tools\adb.exe" }),
    $(if ($env:ANDROID_SDK_ROOT) { Join-Path $env:ANDROID_SDK_ROOT "platform-tools\adb.exe" })
) | Where-Object { $_ -and (Test-Path $_) }

$adb = if ($adbCandidates.Count -gt 0) { $adbCandidates[0] } else { "adb" }
Write-Host "Using ADB: $adb"

$devLines = & $adb devices | Where-Object { $_ -match '^\S+\s+device$' }
if (-not $devLines) {
    throw "No authorized ADB device detected."
}
if (-not $Serial) {
    $Serial = ($devLines[0] -split '\s+')[0]
}
Write-Host "Target device: $Serial"

if (-not (Test-Path $ApkPath)) {
    throw "APK not found: $ApkPath. Run tools/port/pack_android.py first."
}

Write-Host "Installing APK: $ApkPath"
& $adb -s $Serial install -r $ApkPath
if ($LASTEXITCODE -ne 0) { throw "adb install failed with exit code $LASTEXITCODE" }

if (-not $SkipAssets) {
    if ($Mode -eq "zip") {
        if (-not (Test-Path $ZipPath)) {
            throw "Resource archive not found: $ZipPath. Run tools/port/pack_android.py first."
        }
        $remoteZip = "/sdcard/Download/chobits_game.zip"
        Write-Host "Pushing $ZipPath -> $remoteZip"
        & $adb -s $Serial push $ZipPath $remoteZip
        if ($LASTEXITCODE -ne 0) { throw "adb push zip failed with exit code $LASTEXITCODE" }
    } else {
        $srcGame = "d:\Code\Chobits\port\webgal\game"
        $remoteSandbox = "/sdcard/Android/data/dev.chobits.webgal/files"
        Write-Host "Pushing game folder -> $remoteSandbox/game"
        & $adb -s $Serial shell "mkdir -p '$remoteSandbox'"
        & $adb -s $Serial push $srcGame "$remoteSandbox/"
        if ($LASTEXITCODE -ne 0) { throw "adb push folder failed with exit code $LASTEXITCODE" }
    }
}

if ($Launch) {
    Write-Host "Launching dev.chobits.webgal/.MainActivity"
    & $adb -s $Serial shell am start -n "dev.chobits.webgal/.MainActivity"
    if ($LASTEXITCODE -ne 0) { throw "adb am start failed" }
}
