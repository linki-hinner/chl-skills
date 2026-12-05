param(
    [ValidateSet("opencode", "claude")]
    [string]$Target = "opencode"
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$skillsDir = Join-Path $root "skills"

$dest = if ($Target -eq "opencode") {
    Join-Path $env:USERPROFILE ".config\opencode\skills"
}
else {
    Join-Path $env:USERPROFILE ".claude\skills"
}

New-Item -ItemType Directory -Path $dest -Force | Out-Null

$dirs = @(Get-ChildItem -Path $skillsDir -Directory)
if ($dirs.Count -eq 0) {
    Write-Host "[WARN] No skills found under $skillsDir"
    exit 0
}

foreach ($dir in $dirs) {
    $link = Join-Path $dest $dir.Name

    if (Test-Path $link) {
        $item = Get-Item $link -Force
        Write-Host "[SKIP] $link already exists (LinkType=$($item.LinkType))" -ForegroundColor Yellow
        continue
    }

    New-Item -ItemType Junction -Path $link -Target $dir.FullName | Out-Null
    Write-Host "[OK] $link -> $($dir.FullName)"
}

Write-Host "Note: these junctions are for local development only. Use cc-switch for managed distribution."
