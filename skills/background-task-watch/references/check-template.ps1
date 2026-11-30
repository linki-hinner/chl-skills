#Requires -Version 5.1
<#
.SYNOPSIS
  只读探针：给「小时级后台任务」的定时检查用，输出事实 + 一个 STATE，不做任何写操作。

.DESCRIPTION
  输出键值行，agent 按 STATE 走 prompt 里的分支：
    DONE    日志出现结束标记（成功）
    GAPS    日志出现结束标记（有缺口）
    MISSING 日志不存在
    DEAD    主进程已退出但没看到结束标记
    STALE   日志与产物都超过阈值没更新（疑似卡死，需人工确认子进程/网络）
    RUNNING 其他

  本脚本绝不 kill、不重启、不清理、不拉代码，只读。

.EXAMPLE
  powershell -NoProfile -File .\check-template.ps1 `
    -Log F:\job\job.log -PidFile F:\job\job.pid `
    -ProgressDir F:\repo\.git\objects\pack -ProgressFilter 'tmp_*' `
    -DonePatterns 'ALL DONE' -GapPatterns 'FINISHED WITH GAPS'
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Log,
    [string]$PidFile,
    [string]$ProgressDir,
    [string]$ProgressFilter = 'tmp_*',
    [int]$StaleMinutes = 25,
    [string[]]$DonePatterns = @('ALL DONE'),
    [string[]]$GapPatterns = @('FINISHED WITH GAPS'),
    [int]$TailLines = 20,
    [int]$ScanLines = 4000
)

$ErrorActionPreference = 'SilentlyContinue'

function Write-Kv([string]$Key, $Value) {
    if ($null -eq $Value -or "$Value" -eq '') { $Value = 'NA' }
    '{0}={1}' -f $Key, $Value
}

# ---------- 日志 ----------
$logAge = 'NA'
$tailLinesOut = @()
$sawGap = $false
$sawDone = $false

if (Test-Path -LiteralPath $Log -PathType Leaf) {
    $logAge = [math]::Round(((Get-Date) - (Get-Item -LiteralPath $Log).LastWriteTime).TotalMinutes, 1)
    $scan = Get-Content -LiteralPath $Log -Tail $ScanLines -Encoding UTF8
    $tailLinesOut = @($scan | Select-Object -Last $TailLines)
    foreach ($p in $GapPatterns) {
        if ($p -and ($scan | Select-String -SimpleMatch $p -Quiet)) { $sawGap = $true }
    }
    foreach ($p in $DonePatterns) {
        if ($p -and ($scan | Select-String -SimpleMatch $p -Quiet)) { $sawDone = $true }
    }
}

# ---------- 主进程 ----------
$pidAlive = 'NA'
$pidValue = $null
if ($PidFile -and (Test-Path -LiteralPath $PidFile)) {
    $raw = (Get-Content -LiteralPath $PidFile -TotalCount 1).Trim()
    if ($raw -match '^\d+$') {
        $pidValue = [int]$raw
        $proc = Get-Process -Id $pidValue -ErrorAction SilentlyContinue
        $pidAlive = if ($proc) { 1 } else { 0 }
    }
}

# ---------- 子进程（主进程活着但没干活时，看它有没有下游）----------
$childCount = 0
$childNames = @()
if ($pidValue) {
    $kids = Get-CimInstance Win32_Process -Filter "ParentProcessId=$pidValue" -ErrorAction SilentlyContinue
    $childCount = @($kids).Count
    $childNames = @($kids | ForEach-Object { $_.Name } | Sort-Object -Unique)
}

# ---------- 产物是否在增长 ----------
$progCount = 0
$progLatestAge = 'NA'
$progMB = 'NA'
if ($ProgressDir -and (Test-Path -LiteralPath $ProgressDir)) {
    $files = @(Get-ChildItem -LiteralPath $ProgressDir -Filter $ProgressFilter -File -Force -ErrorAction SilentlyContinue)
    $progCount = $files.Count
    if ($progCount -gt 0) {
        $latest = ($files | Sort-Object LastWriteTime -Descending | Select-Object -First 1)
        $progLatestAge = [math]::Round(((Get-Date) - $latest.LastWriteTime).TotalMinutes, 1)
        $progMB = [math]::Round((($files | Measure-Object Length -Sum).Sum) / 1MB, 1)
    }
}

# ---------- 判定 ----------
if (-not (Test-Path -LiteralPath $Log -PathType Leaf)) {
    $state = 'MISSING'
}
elseif ($sawGap) {
    $state = 'GAPS'
}
elseif ($sawDone) {
    $state = 'DONE'
}
elseif ($pidAlive -eq 0) {
    $state = 'DEAD'
}
elseif ($logAge -ne 'NA' -and [double]$logAge -gt $StaleMinutes -and
        ($progLatestAge -eq 'NA' -or [double]$progLatestAge -gt $StaleMinutes)) {
    # 日志和产物同时静默才算 STALE；任一在动就是 RUNNING
    $state = 'STALE'
}
else {
    $state = 'RUNNING'
}

# ---------- 输出 ----------
Write-Kv 'STATE' $state
Write-Kv 'NOW' (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
Write-Kv 'LOG' $Log
Write-Kv 'LOG_AGE_MIN' $logAge
Write-Kv 'STALE_THRESHOLD_MIN' $StaleMinutes
Write-Kv 'PID' $pidValue
Write-Kv 'PID_ALIVE' $pidAlive
Write-Kv 'CHILD_PROCS' $childCount
Write-Kv 'CHILD_NAMES' ($childNames -join ',')
Write-Kv 'PROGRESS_FILES' $progCount
Write-Kv 'PROGRESS_LATEST_AGE_MIN' $progLatestAge
Write-Kv 'PROGRESS_TOTAL_MB' $progMB
'TAIL_START'
if ($tailLinesOut.Count -eq 0) { '(no log)' } else { $tailLinesOut }
'TAIL_END'

exit 0
