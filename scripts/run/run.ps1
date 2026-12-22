param([switch]$LocalMeta,[switch]$Glimmer,[switch]$Agent,[switch]$NoBrowser,[int]$Port = 18765)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '../..')
$baseUrl = "http://127.0.0.1:$Port"
$probeUrl = "$baseUrl/api/session"

function Test-Python312 {
    param([string]$Exe, [string[]]$PrefixArgs)
    try {
        & $Exe @PrefixArgs -c "import sys; assert sys.version_info >= (3, 12)" 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

function Resolve-Python {
    # Never the Microsoft Store stub (WindowsApps\python.exe opens the Store on a
    # clean PC) and never bare 'py -3' (may pick a 3.10 default over a 3.12).
    $bundled = Join-Path $env:LOCALAPPDATA 'Programs\OpenBridge\app\python\python.exe'
    if ((Test-Path $bundled) -and (Test-Python312 $bundled @())) { return @($bundled) }
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in @('3.14', '3.13', '3.12')) {
            if (Test-Python312 'py' @("-$v")) { return @('py', "-$v") }
        }
    }
    $knownRoot = Join-Path $env:LOCALAPPDATA 'Programs\Python'
    if (Test-Path $knownRoot) {
        foreach ($exe in (Get-ChildItem $knownRoot -Directory -Filter 'Python31*' -ErrorAction SilentlyContinue |
                Sort-Object Name -Descending | ForEach-Object { Join-Path $_.FullName 'python.exe' })) {
            if ((Test-Path $exe) -and (Test-Python312 $exe @())) { return @($exe) }
        }
    }
    $cand = Get-Command python -ErrorAction SilentlyContinue
    if ($cand -and $cand.Source -notlike '*\WindowsApps\*' -and (Test-Python312 'python' @())) { return @('python') }
    return $null
}

function Test-OpenBridgeSession {
    param([string]$Uri, [int]$TimeoutMs = 1500)
    # Bypass any Windows system proxy: a proxy that does not exempt 127.0.0.1 would
    # make a running server look dead (duplicate launch) and the browser never open.
    try {
        $req = [System.Net.HttpWebRequest]::Create($Uri)
        $req.Proxy = $null
        $req.Timeout = $TimeoutMs
        $req.Method = 'GET'
        $resp = $req.GetResponse()
        $resp.Close()
        return $true
    } catch {
        return $false
    }
}

if (Test-OpenBridgeSession -Uri $probeUrl) {
    Write-Host "OpenBridge is already running at $baseUrl"
    if (-not $NoBrowser) {
        Start-Process $baseUrl
    }
    exit 0
}

$resolved = Resolve-Python
if (-not $resolved) {
    Write-Host 'Python 3.12 or newer was not found.'
    Write-Host 'One-time fix: run scripts\setup\setup.ps1 once (it installs Python for you), or:'
    Write-Host '  winget install -e --id Python.Python.3.14 --scope user'
    Write-Host 'or https://www.python.org/downloads/ (tick "Add python.exe to PATH"), then launch OpenBridge again.'
    exit 1
}
$pyExe = $resolved[0]
$serverArgs = @()
if ($resolved.Count -gt 1) { $serverArgs += $resolved[1..($resolved.Count - 1)] }
$serverArgs += @('-m', 'src.server', '--port', "$Port")
if ($LocalMeta) { $serverArgs += '--local-meta' }
if ($Glimmer) { $serverArgs += '--glimmer' }
if ($Agent) { $serverArgs += '--agent' }

$proc = Start-Process -FilePath $pyExe -ArgumentList $serverArgs -NoNewWindow -PassThru
$null = $proc.Handle
try {
    $deadline = (Get-Date).AddSeconds(30)
    $ready = $false
    while ((Get-Date) -lt $deadline) {
        if ($proc.HasExited) { break }
        if (Test-OpenBridgeSession -Uri $probeUrl -TimeoutMs 1000) {
            $ready = $true
            break
        }
        Start-Sleep -Milliseconds 300
    }
    if (-not $ready) {
        if ($proc.HasExited) {
            Write-Host ''
            Write-Host "OpenBridge could not start (it stopped right away, exit code $($proc.ExitCode))."
            Write-Host "Common cause: another app is already using port $Port, or Python is missing. See the error above."
        } else {
            Write-Host ''
            Write-Host 'OpenBridge is taking longer than usual to start (first launch can be slow).'
            Write-Host "It will be ready at $baseUrl - keep this window open and refresh the page in a few seconds."
            $ready = $true  # still starting: do not kill it below
        }
        if ($proc.HasExited) { exit 1 }
    }
    if ($ready -and (-not $NoBrowser) -and (-not $proc.HasExited)) {
        Start-Process $baseUrl
    }
    if (-not $proc.HasExited) {
        Wait-Process -Id $proc.Id -ErrorAction SilentlyContinue
    }
    $proc.WaitForExit()
    exit $proc.ExitCode
} finally {
    # No orphan server: if this script is interrupted (Ctrl+C), stop the child too.
    if ($proc -and -not $proc.HasExited) {
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    }
}
