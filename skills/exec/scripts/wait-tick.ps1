param(
    [switch]$Reset,
    [switch]$Wait,
    [string[]]$Members = @(),
    [string[]]$ChangedFiles = @(),
    [ValidateRange(1, 86400)]
    [int]$IdleSeconds = 600,
    [ValidateRange(1, 3600)]
    [int]$RefreshGapSeconds = 40,
    [ValidatePattern('^[A-Za-z0-9_.-]*$')]
    [string]$SessionId = $env:DSH_SESSION_ID
)

$ErrorActionPreference = 'Stop'
$budgetSeconds = 420
$maximumIntervalSeconds = 180
$suffix = if ($SessionId) { ".$SessionId" } else { '' }
$preferredPath = if ($env:DSH_HOME) { Join-Path (Join-Path $env:DSH_HOME '.state') "wait-tick$suffix.json" } else { $null }
$fallbackPath = if ($env:TEMP) { Join-Path $env:TEMP "dsh-wait-tick$suffix.json" } else { $null }
$statePaths = @($preferredPath, $fallbackPath) | Where-Object { $_ } | Select-Object -Unique

function Format-StallDuration {
    param([int]$DurationSeconds)
    if ($DurationSeconds -ge 60) { return ('{0}分' -f [math]::Floor($DurationSeconds / 60)) }
    return ('{0}秒' -f $DurationSeconds)
}

function Get-StallDiffLines {
    param([string[]]$DiffPaths)
    if ($DiffPaths.Count -eq 0) { return @('DIFF | none') }

    $currentDirectory = (Get-Location).Path
    $gitRoot = $null
    if (Get-Command git -ErrorAction SilentlyContinue) {
        try {
            $rootOutput = & git -C $currentDirectory rev-parse --show-toplevel 2>$null
            if ($LASTEXITCODE -eq 0 -and $rootOutput) { $gitRoot = ([string]$rootOutput).Trim() }
        } catch { $gitRoot = $null }
    }
    if ($gitRoot) {
        $pathspecs = @()
        foreach ($diffPath in ($DiffPaths | Select-Object -Unique)) {
            try {
                if ([System.IO.Path]::IsPathRooted($diffPath)) {
                    $pathspecs += [System.IO.Path]::GetRelativePath($gitRoot, [System.IO.Path]::GetFullPath($diffPath)).Replace('\', '/')
                } else {
                    $pathspecs += $diffPath
                }
            } catch { }
        }
        if ($pathspecs.Count -gt 0) {
            try {
                $rows = @(& git -C $gitRoot diff --numstat -- $pathspecs 2>$null)
                if ($LASTEXITCODE -eq 0) {
                    $lines = @()
                    foreach ($row in $rows) {
                        $columns = ([string]$row) -split "`t", 3
                        if ($columns.Count -eq 3) { $lines += ('DIFF | 文件={0} (+{1}/-{2})' -f $columns[2], $columns[0], $columns[1]) }
                    }
                    if ($lines.Count -gt 0) { return $lines }
                    return @('DIFF | none')
                }
            } catch { }
        }
    }

    $mtimeLines = @()
    foreach ($diffPath in ($DiffPaths | Select-Object -Unique)) {
        $item = Get-Item -LiteralPath $diffPath -ErrorAction SilentlyContinue
        if ($item) { $mtimeLines += ('DIFF | 文件={0} (mtime={1})' -f $diffPath, $item.LastWriteTimeUtc.ToString('o')) }
    }
    if ($mtimeLines.Count -gt 0) { return $mtimeLines }
    return @('DIFF | none')
}

if ($Reset) {
    foreach ($path in $statePaths) { Remove-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue }
    return
}

$state = $null
$newestWriteTime = [datetime]::MinValue
foreach ($path in $statePaths) {
    try {
        if (Test-Path -LiteralPath $path -PathType Leaf) {
            $item = Get-Item -LiteralPath $path
            if ($item.LastWriteTimeUtc -gt $newestWriteTime) {
                $state = Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
                $newestWriteTime = $item.LastWriteTimeUtc
            }
        }
    } catch { }
}

$cycle = 0
$totalSeconds = 0
$intervalSeconds = 10
$lastReturnUtcTicks = 0L
$memberStartUtcTicks = @{}
$memberStallReported = @{}
if ($state) {
    try {
        $cycle = [math]::Max(0, [int]$state.cycle)
        $totalSeconds = [math]::Min($budgetSeconds, [math]::Max(0, [int]$state.totalSeconds))
        $intervalSeconds = [math]::Min($maximumIntervalSeconds, [math]::Max(10, [int]$state.nextSeconds))
        if ($state.PSObject.Properties.Name -contains 'lastReturnUtcTicks') {
            $lastReturnUtcTicks = [long]$state.lastReturnUtcTicks
        }
    } catch { }
    try {
        foreach ($property in $state.memberStartUtcTicks.PSObject.Properties) { $memberStartUtcTicks[$property.Name] = [long]$property.Value }
    } catch { $memberStartUtcTicks = @{} }
    try {
        foreach ($property in $state.memberStallReported.PSObject.Properties) { $memberStallReported[$property.Name] = [bool]$property.Value }
    } catch { $memberStallReported = @{} }
}

$activeMembers = @($Members | Where-Object { $_ } | Select-Object -Unique)
$entryTicks = [datetime]::UtcNow.Ticks
$gapSeconds = if ($lastReturnUtcTicks -gt 0) {
    [math]::Max(0, [int][math]::Floor(($entryTicks - $lastReturnUtcTicks) / [timespan]::TicksPerSecond))
} else {
    0
}
$refreshSeconds = $gapSeconds
$activeMemberStartUtcTicks = @{}
$activeMemberStallReported = @{}
foreach ($memberId in $activeMembers) {
    if ($memberStartUtcTicks.ContainsKey($memberId)) {
        $activeMemberStartUtcTicks[$memberId] = $memberStartUtcTicks[$memberId]
        $activeMemberStallReported[$memberId] = if ($memberStallReported.ContainsKey($memberId)) { $memberStallReported[$memberId] } else { $false }
    } else {
        $activeMemberStartUtcTicks[$memberId] = $entryTicks
        $activeMemberStallReported[$memberId] = $false
    }
}
$memberStartUtcTicks = $activeMemberStartUtcTicks
$memberStallReported = $activeMemberStallReported

$newestChangedFileTicks = 0L
foreach ($changedFile in ($ChangedFiles | Select-Object -Unique)) {
    $item = Get-Item -LiteralPath $changedFile -ErrorAction SilentlyContinue
    if ($item -and $item.LastWriteTimeUtc.Ticks -gt $newestChangedFileTicks) { $newestChangedFileTicks = $item.LastWriteTimeUtc.Ticks }
}
if ($newestChangedFileTicks -gt 0) {
    foreach ($memberId in $activeMembers) {
        if ($memberStartUtcTicks.ContainsKey($memberId) -and $newestChangedFileTicks -gt $memberStartUtcTicks[$memberId]) {
            $memberStartUtcTicks[$memberId] = $newestChangedFileTicks
            $memberStallReported[$memberId] = $false
        }
    }
}

$stallResults = @()
foreach ($memberId in $activeMembers) {
    $silentSeconds = [math]::Max(0, [int][math]::Floor(($entryTicks - $memberStartUtcTicks[$memberId]) / [timespan]::TicksPerSecond))
    if ($silentSeconds -ge $IdleSeconds -and -not $memberStallReported[$memberId]) {
        $stallResults += [pscustomobject]@{ Member = $memberId; SilentSeconds = $silentSeconds }
        $memberStallReported[$memberId] = $true
    }
}
$stallResults = @($stallResults | Sort-Object -Property @{ Expression = 'SilentSeconds'; Descending = $true }, @{ Expression = 'Member'; Descending = $false })
$diffLines = if ($stallResults.Count -gt 0) { @(Get-StallDiffLines -DiffPaths $ChangedFiles) } else { @() }

if ($totalSeconds -ge $budgetSeconds) {
    $sleepSeconds = 0
    $action = 'STOP'
    $nextSeconds = $intervalSeconds
    $outputNextSeconds = 0
} else {
    $sleepSeconds = [math]::Min($intervalSeconds, $budgetSeconds - $totalSeconds)
    Start-Sleep -Seconds $sleepSeconds
    $cycle++
    $totalSeconds += $sleepSeconds
    if ($totalSeconds -ge $budgetSeconds) {
        $action = 'STOP'
        $nextSeconds = $intervalSeconds
        $outputNextSeconds = 0
    } elseif ($gapSeconds -ge $RefreshGapSeconds) {
        $action = 'REFRESH_NOW'
        $nextSeconds = 10
        $outputNextSeconds = $nextSeconds
    } else {
        $action = 'WAIT'
        $nextSeconds = [math]::Min($intervalSeconds * 2, $maximumIntervalSeconds)
        $outputNextSeconds = $nextSeconds
    }
}

$displayCycle = $cycle
$displayTotal = $totalSeconds
if ($action -eq 'STOP') {
    $cycle = 0
    $totalSeconds = 0
    $nextSeconds = 10
}

$returnTicks = [datetime]::UtcNow.Ticks
$snapshot = [ordered]@{
    cycle = $cycle
    totalSeconds = $totalSeconds
    nextSeconds = $nextSeconds
    lastReturnUtcTicks = [long]$returnTicks
    memberStartUtcTicks = $memberStartUtcTicks
    memberStallReported = $memberStallReported
}
$json = ConvertTo-Json -InputObject $snapshot -Depth 4 -Compress
foreach ($path in $statePaths) {
    try {
        $parentPath = Split-Path -Parent $path
        if (-not (Test-Path -LiteralPath $parentPath -PathType Container)) { New-Item -ItemType Directory -Path $parentPath -Force | Out-Null }
        Set-Content -LiteralPath $path -Value $json -Encoding utf8
        if ($path -eq $preferredPath -and $fallbackPath -and $fallbackPath -ne $preferredPath) { Remove-Item -LiteralPath $fallbackPath -Force -ErrorAction SilentlyContinue }
        break
    } catch { }
}

Write-Output ('WAIT-TICK v1 | cycle={0} | slept={1}s | next={2}s | total={3}s | refresh={4}s | action={5}' -f $displayCycle, $sleepSeconds, $outputNextSeconds, $displayTotal, $refreshSeconds, $action)
if ($stallResults.Count -eq 0) {
    Write-Output 'STALL v1 | none'
} else {
    foreach ($stallResult in $stallResults) {
        $silentText = Format-StallDuration -DurationSeconds $stallResult.SilentSeconds
        $thresholdText = Format-StallDuration -DurationSeconds $IdleSeconds
        Write-Output ('STALL v1 | 成员={0} | 静默={1} ≥ {2} | 建议=唤回' -f $stallResult.Member, $silentText, $thresholdText)
    }
    foreach ($diffLine in $diffLines) { Write-Output $diffLine }
}
