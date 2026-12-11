# Copies desktop match data and team logos into the Android app assets.
# Development/release helper only; the app has no runtime dependency on Python.
param(
    [string]$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
)

$ErrorActionPreference = "Stop"

$sourceMatches = Join-Path $RepoRoot "data\matches"
$sourceLogos = Join-Path $RepoRoot "assets"
$sourceRegistry = Join-Path $RepoRoot "data\player_registry.json"
$assetsRoot = Join-Path $PSScriptRoot "..\app\src\main\assets"
$seedDir = Join-Path $assetsRoot "seed"
$logoDir = Join-Path $assetsRoot "logos"
$registryDest = Join-Path $assetsRoot "player_registry.json"

if (-not (Test-Path -LiteralPath $sourceMatches)) {
    throw "Missing desktop match directory: $sourceMatches"
}
if (-not (Test-Path -LiteralPath $sourceLogos)) {
    throw "Missing desktop logo directory: $sourceLogos"
}
if (-not (Test-Path -LiteralPath $sourceRegistry)) {
    throw "Missing player registry: $sourceRegistry. Run: python android\tools\build-player-registry.py"
}

New-Item -ItemType Directory -Force -Path $seedDir, $logoDir | Out-Null

$seedFiles = Get-ChildItem -LiteralPath $sourceMatches -Filter "*.json" -File
if ($seedFiles.Count -eq 0) {
    throw "No season JSON files found in $sourceMatches"
}

foreach ($file in $seedFiles) {
    Copy-Item -LiteralPath $file.FullName -Destination (Join-Path $seedDir $file.Name) -Force
}

# Team logos only; logo_cursed.png / logo_normal.png are app branding.
$logoFiles = Get-ChildItem -LiteralPath $sourceLogos -Filter "*.png" -File |
    Where-Object { $_.Name -notlike "logo_*" }
if ($logoFiles.Count -eq 0) {
    throw "No team logos found in $sourceLogos"
}

foreach ($file in $logoFiles) {
    Copy-Item -LiteralPath $file.FullName -Destination (Join-Path $logoDir $file.Name) -Force
}

Copy-Item -LiteralPath $sourceRegistry -Destination $registryDest -Force

# Remove stale files so the APK matches the desktop snapshot exactly.
$seedNames = @($seedFiles.Name)
Get-ChildItem -LiteralPath $seedDir -Filter "*.json" -File |
    Where-Object { $_.Name -notin $seedNames } |
    Remove-Item -Force

$logoNames = @($logoFiles.Name)
Get-ChildItem -LiteralPath $logoDir -Filter "*.png" -File |
    Where-Object { $_.Name -notin $logoNames } |
    Remove-Item -Force

Write-Host "Synced $($seedFiles.Count) seed file(s), $($logoFiles.Count) logo(s) and player_registry.json to $assetsRoot"
