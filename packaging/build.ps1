# Build MSDS Generator (PyInstaller onedir) and the Inno Setup installer.
# Usage:
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -SkipInstaller

param(
    [switch]$SkipApp,
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$DistDir = Join-Path $Root "dist"
$BuildDir = Join-Path $Root "build"
$OutputDir = Join-Path $Root "packaging\output"

if (-not $SkipApp) {
    Write-Host "==> Building application with PyInstaller" -ForegroundColor Cyan
    if (Test-Path $BuildDir) { Remove-Item -LiteralPath $BuildDir -Recurse -Force }
    if (Test-Path $DistDir) { Remove-Item -LiteralPath $DistDir -Recurse -Force }

    python -m PyInstaller --noconfirm --clean `
        --distpath $DistDir `
        --workpath $BuildDir `
        "packaging\MSDSGenerator.spec"
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }
}

$AppDir = Join-Path $DistDir "MSDSGenerator"
$AppExe = Join-Path $AppDir "MSDSGenerator.exe"
if (-not (Test-Path $AppExe)) {
    throw "Application executable not found: $AppExe"
}
Write-Host ("==> Application: {0}" -f $AppExe) -ForegroundColor Green

Write-Host "==> Pruning unused optional runtimes" -ForegroundColor Cyan
python "packaging\prune_app.py" $AppDir
if ($LASTEXITCODE -ne 0) { throw "Application pruning failed." }

if (-not $SkipInstaller) {
    Write-Host "==> Building installer with Inno Setup" -ForegroundColor Cyan
    $isccCandidates = @(
        (Join-Path $Root "packaging\tools\innosetup\{app}\ISCC.exe"),
        (Join-Path $Root "packaging\tools\innosetup\ISCC.exe")
    )
    $iscc = $isccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $iscc) {
        $cmd = Get-Command iscc -ErrorAction SilentlyContinue
        if ($cmd) { $iscc = $cmd.Source }
    }
    if (-not $iscc) {
        throw "ISCC.exe not found. Put Inno Setup in packaging\tools\innosetup or install Inno Setup 6."
    }
    if (Test-Path $OutputDir) { Remove-Item -LiteralPath $OutputDir -Recurse -Force }
    New-Item -ItemType Directory -Force $OutputDir | Out-Null

    & $iscc "packaging\installer.iss"
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup build failed." }

    Get-ChildItem $OutputDir -Filter "*.exe" | ForEach-Object {
        Write-Host ("==> Installer: {0} ({1:N1} MB)" -f $_.FullName, ($_.Length / 1MB)) -ForegroundColor Green
    }
}

Write-Host "==> Build complete." -ForegroundColor Green
