param(
    [Parameter(Mandatory = $true)]
    [string]$Name,

    [Parameter(Mandatory = $true)]
    [string]$Description
)

$ErrorActionPreference = "Stop"

if ($Name -notmatch '^[a-z0-9][a-z0-9-]*$') {
    Write-Error "Invalid skill name '$Name'. Use lowercase letters, digits and hyphens only."
    exit 1
}

$root = Split-Path -Parent $PSScriptRoot
$skillsDir = Join-Path $root "skills"
$skillDir = Join-Path $skillsDir $Name
$template = Join-Path $root "templates\SKILL.md"

if (Test-Path $skillDir) {
    Write-Error "Skill already exists: $skillDir"
    exit 1
}
if (-not (Test-Path $template)) {
    Write-Error "Template not found: $template"
    exit 1
}

New-Item -ItemType Directory -Path $skillDir | Out-Null

$templateContent = [System.IO.File]::ReadAllText($template, [System.Text.Encoding]::UTF8)
$lines = $templateContent -split "\r?\n"
$lines = $lines | ForEach-Object {
    if ($_ -match '^name:') {
        "name: $Name"
    }
    elseif ($_ -match '^description:') {
        "description: $Description"
    }
    else {
        $_
    }
}

$output = ($lines -join "`r`n") + "`r`n"
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText((Join-Path $skillDir "SKILL.md"), $output, $utf8NoBom)

Write-Host "[OK] Created $skillDir"
Write-Host "Next: edit $skillDir\SKILL.md, then run scripts\validate.ps1"
