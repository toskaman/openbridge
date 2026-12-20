param([switch]$LocalMeta,[switch]$Glimmer,[switch]$Agent,[switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '../..')
$baseUrl = 'http://127.0.0.1:18765'
$probeUrl = "$baseUrl/api/session"

function Test-OpenBridgeSession {
    param([string]$Uri, [int]$TimeoutSec = 2)
    $ProgressPreference = 'SilentlyContinue'
    try {
        $null = Invoke-WebRequest -UseBasicParsing -Uri $Uri -TimeoutSec $TimeoutSec -ErrorAction Stop
        return $true
    } catch {
        return $false
    }
}

if (Test-OpenBridgeSession -Uri $probeUrl -TimeoutSec 2) {
    Write-Host "OpenBridge is already running at $baseUrl"
    if (-not $NoBrowser) {
        Start-Process $baseUrl
    }
    exit 0
}

$a=@('-m','src.server')
if ($LocalMeta) { $a+='--local-meta' }
if ($Glimmer) { $a+='--glimmer' }
if ($Agent) { $a+='--agent' }

$proc = Start-Process -FilePath 'python' -ArgumentList $a -NoNewWindow -PassThru
$null = $proc.Handle
$deadline = (Get-Date).AddSeconds(15)
$ready = $false
while ((Get-Date) -lt $deadline) {
    if ($proc.HasExited) { break }
    if (Test-OpenBridgeSession -Uri $probeUrl -TimeoutSec 1) {
        $ready = $true
        break
    }
    Start-Sleep -Milliseconds 300
}
if ($ready -and (-not $NoBrowser)) {
    Start-Process $baseUrl
}
if (-not $proc.HasExited) {
    Wait-Process -Id $proc.Id -ErrorAction SilentlyContinue
}
$proc.WaitForExit()
exit $proc.ExitCode
