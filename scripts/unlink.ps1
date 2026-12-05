param(
    [ValidateSet("opencode", "claude")]
    [string]$Target = "opencode",

    [string]$Name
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

foreach ($dir in $dirs) {
    $link = Join-Path $dest $dir.Name

    if (-not (Test-Path $link)) {
        Write-Host "[SKIP] $link does not exist" -ForegroundColor Yellow
        continue
    }

    $item = Get-Item $link -Force
    if ($item.LinkType -ne "Junction") {
        Write-Host "[SKIP] $link is not a junction (LinkType=$($item.LinkType))" -ForegroundColor Yellow
        continue
    }

    [System.IO.Directory]::Delete($link, $false)
    Write-Host "[OK] Removed junction $link"
}
