param(
    [string]$Name
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$skillsDir = Join-Path $root "skills"
$distDir = Join-Path $root "dist"

New-Item -ItemType Directory -Path $distDir -Force | Out-Null

if ($Name) {
    $skillDir = Join-Path $skillsDir $Name
    if (-not (Test-Path $skillDir)) {
        Write-Error "Skill not found: $skillDir"
        exit 1
    }
    $dirs = @(Get-Item $skillDir)
}
else {
    $dirs = @(Get-ChildItem -Path $skillsDir -Directory)
}

if ($dirs.Count -eq 0) {
    Write-Host "[WARN] No skills to package."
    exit 0
}

foreach ($dir in $dirs) {
    if (-not (Test-Path (Join-Path $dir.FullName "SKILL.md"))) {
        Write-Host "[SKIP] $($dir.Name): missing SKILL.md" -ForegroundColor Yellow
        continue
    }

    $zipPath = Join-Path $distDir "$($dir.Name).zip"
    if (Test-Path $zipPath) {
        Remove-Item $zipPath -Force
    }

    Compress-Archive -Path $dir.FullName -DestinationPath $zipPath -CompressionLevel Optimal
    Write-Host "[OK] $zipPath"
}
