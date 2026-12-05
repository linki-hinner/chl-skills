$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$skillsDir = Join-Path $root "skills"
$failed = New-Object System.Collections.Generic.List[string]
$dirs = @(Get-ChildItem -Path $skillsDir -Directory -ErrorAction SilentlyContinue)

if ($dirs.Count -eq 0) {
    Write-Host "[WARN] No skills found under $skillsDir"
    exit 0
}

foreach ($dir in $dirs) {
    $skillFile = Join-Path $dir.FullName "SKILL.md"

    if (-not (Test-Path $skillFile)) {
        $failed.Add("$($dir.Name): missing SKILL.md")
        continue
    }

    $raw = [System.IO.File]::ReadAllText($skillFile, [System.Text.Encoding]::UTF8)
    $fmMatch = [regex]::Match($raw, '(?s)\A---\s*\r?\n(.*?)\r?\n---')
    if (-not $fmMatch.Success) {
        $failed.Add("$($dir.Name): missing YAML frontmatter")
        continue
    }

    $fm = $fmMatch.Groups[1].Value

    $nameMatch = [regex]::Match($fm, '(?m)^name:\s*(\S+)\s*$')
    if (-not $nameMatch.Success) {
        $failed.Add("$($dir.Name): frontmatter missing 'name'")
    }
    elseif ($nameMatch.Groups[1].Value -ne $dir.Name) {
        $failed.Add("$($dir.Name): name '$($nameMatch.Groups[1].Value)' does not match directory")
    }

    $descMatch = [regex]::Match($fm, '(?m)^description:\s*(.+?)\s*$')
    if (-not $descMatch.Success) {
        $failed.Add("$($dir.Name): frontmatter missing 'description'")
    }
    elseif ($descMatch.Groups[1].Value.Length -lt 20) {
        $failed.Add("$($dir.Name): description too short (<20 chars); state what it does and when to trigger")
    }
}

if ($failed.Count -gt 0) {
    foreach ($msg in $failed) {
        Write-Host "[FAIL] $msg" -ForegroundColor Red
    }
    exit 1
}

Write-Host "[OK] Validated $($dirs.Count) skill(s)." -ForegroundColor Green
