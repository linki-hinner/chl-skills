param(
    [string]$Start = (Get-Location).Path,
    [string]$StopAt = "D:\project"
)

$ErrorActionPreference = "Stop"

$current = (Resolve-Path $Start).Path
$found = New-Object System.Collections.Generic.List[string]

while ($true) {
    $candidate = Join-Path $current "AGENTS.md"
    if ((Test-Path $candidate) -and (-not $found.Contains($candidate))) {
        $found.Add($candidate)
    }

    if ($current -eq $StopAt) {
        break
    }

    $parent = Split-Path $current -Parent
    if (-not $parent -or $parent -eq $current) {
        break
    }
    $current = $parent
}

$rootFile = Join-Path $StopAt "AGENTS.md"
if ((Test-Path $rootFile) -and (-not $found.Contains($rootFile))) {
    $found.Add($rootFile)
}

if ($found.Count -eq 0) {
    Write-Output "[NONE] No AGENTS.md found from $Start up to $StopAt"
    exit 0
}

foreach ($file in $found) {
    if ($file -eq $rootFile) {
        Write-Output "[ROOT] $file"
    }
    else {
        Write-Output "[LOCAL] $file"
    }
}
