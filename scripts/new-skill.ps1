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

if (Test-Path $skillDir) {
    Write-Error "Skill already exists: $skillDir"
    exit 1
}

New-Item -ItemType Directory -Path $skillDir | Out-Null

$templateContent = @'
---
name: my-skill
description: 用一句话说明这个 skill 做什么、什么时候触发，带上用户会说的关键词，例如「黄金」「PDF 提取」「周报」。
---

# My Skill

## 何时使用

- 用户问……
- 用户要……

## 前置

- 条件：
- 可选：

## 步骤

1. 先……
2. 再……
3. 最后……

## 输出

- 输出什么格式、写到哪个路径、需要标注哪些口径。

## 注意

- 不要……
- 失败/异常时的边界……
'@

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
