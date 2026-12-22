<#
.SYNOPSIS
    Launches OpenBridge with the Spatial MR/AR Gateway ready for Meta Quest Browser (WebXR).

.DESCRIPTION
    Auto-detects the active LAN IPv4 address (excluding loopback, APIPA, and common virtual adapters),
    enables HTTPS/WSS TLS by default (required by Meta Quest Browser for navigator.xr on LAN IPs),
    displays the WebXR URL, 6-digit pairing PIN, and optional `adb reverse` command, then runs OpenBridge.
#>
[CmdletBinding()]
param(
    [string]$BindIp = "",
    [int]$Port = 18766,
    [int]$ServerPort = 18765,
    [string]$Pin = "",
    [switch]$NoTls,
    [string]$CertFile = "",
    [string]$KeyFile = "",
    [switch]$Demo
)

$ErrorActionPreference = "Stop"

function Resolve-LanIpv4 {
    $virtualPattern = "(?i)loopback|vethernet|hyper-v|wsl|virtualbox|vmware|docker|tailscale|zerotier|wireguard|tun|tap|npcap|bluetooth|pseudo|teredo|isatap"

    try {
        $routes = Get-NetRoute -AddressFamily IPv4 -DestinationPrefix "0.0.0.0/0" -ErrorAction Stop |
            Sort-Object -Property RouteMetric, InterfaceMetric
        foreach ($route in $routes) {
            $adapter = Get-NetAdapter -InterfaceIndex $route.InterfaceIndex -ErrorAction SilentlyContinue
            if ($null -eq $adapter -or $adapter.Status -ne "Up") {
                continue
            }
            $nameCheck = "$($adapter.Name) $($adapter.InterfaceDescription)"
            if ($nameCheck -match $virtualPattern) {
                continue
            }
            $ipObj = Get-NetIPAddress -InterfaceIndex $route.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
                Where-Object {
                    $_.IPAddress -notlike "127.*" -and
                    $_.IPAddress -notlike "169.254.*" -and
                    $_.IPAddress -ne "0.0.0.0"
                } |
                Select-Object -First 1
            if ($null -ne $ipObj) {
                return $ipObj.IPAddress
            }
        }
    } catch {
        # Fall through to generic interface enumeration and UDP route probe.
    }

    try {
        $candidates = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
            Where-Object {
                $_.IPAddress -notlike "127.*" -and
                $_.IPAddress -notlike "169.254.*" -and
                $_.IPAddress -ne "0.0.0.0" -and
                $_.InterfaceAlias -notmatch $virtualPattern
            } |
            Sort-Object -Property InterfaceMetric
        if ($candidates) {
            return ($candidates | Select-Object -First 1).IPAddress
        }
    } catch {
        # Fall through to UDP route probe.
    }

    $udp = $null
    try {
        $udp = New-Object System.Net.Sockets.UdpClient
        $udp.Connect("192.0.2.1", 80)
        $localIp = $udp.Client.LocalEndPoint.Address.IPAddressToString
        if ($localIp -and $localIp -notlike "127.*" -and $localIp -notlike "169.254.*") {
            return $localIp
        }
    } catch {
        # Ignore probe failure.
    } finally {
        if ($null -ne $udp) {
            $udp.Dispose()
        }
    }

    throw "Could not auto-detect an active LAN IPv4 address. Pass -BindIp <your-lan-ip> explicitly."
}

function Resolve-PythonExe {
    param([string]$Root)
    $localVenvs = @(
        (Join-Path $Root ".venv\Scripts\python.exe"),
        (Join-Path $Root "venv\Scripts\python.exe")
    )
    foreach ($candidate in $localVenvs) {
        if (Test-Path $candidate) {
            return $candidate
        }
    }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($null -ne $cmd) {
        return $cmd.Source
    }
    $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($null -ne $pyLauncher) {
        return $pyLauncher.Source
    }
    throw "Python executable not found in .venv, venv, or PATH."
}

if ([string]::IsNullOrWhiteSpace($BindIp)) {
    $BindIp = Resolve-LanIpv4
} else {
    $BindIp = $BindIp.Trim()
}

if ([string]::IsNullOrWhiteSpace($Pin)) {
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $bytes = New-Object byte[] 4
    $rng.GetBytes($bytes)
    $rng.Dispose()
    $num = ([BitConverter]::ToUInt32($bytes, 0)) % 1000000
    $Pin = $num.ToString("000000")
} elseif ($Pin -notmatch '^\d{6}$') {
    throw "Parameter -Pin must be a 6-digit numeric string (e.g. 654321)."
}

$useTls = (-not $NoTls.IsPresent) -or (-not [string]::IsNullOrWhiteSpace($CertFile))
$scheme = if ($useTls) { "https" } else { "http" }
$wsScheme = if ($useTls) { "wss" } else { "ws" }
$hostUrlPart = if ($BindIp.Contains(":")) { "[$BindIp]" } else { $BindIp }
$baseUrl = "${scheme}://${hostUrlPart}:${Port}"
$xrUrl = "${baseUrl}/xr/"
$adbXrUrl = "${scheme}://127.0.0.1:${Port}/xr/"

$repoRoot = Split-Path -Parent $PSScriptRoot
$pythonExe = Resolve-PythonExe -Root $repoRoot

$serverArgs = @(
    "-m", "src.server",
    "--port", "$ServerPort",
    "--spatial-bind", $BindIp,
    "--spatial-port", "$Port",
    "--spatial-pin", $Pin
)

if ($useTls) {
    $serverArgs += "--spatial-tls"
    if (-not [string]::IsNullOrWhiteSpace($CertFile)) {
        $serverArgs += @("--spatial-cert", $CertFile)
    }
    if (-not [string]::IsNullOrWhiteSpace($KeyFile)) {
        $serverArgs += @("--spatial-key", $KeyFile)
    }
}

if ($Demo.IsPresent) {
    $serverArgs += "--windows-bridge"
}

Write-Host ""
Write-Host "==============================================================" -ForegroundColor Cyan
Write-Host "  OpenBridge Spatial MR/AR Gateway (Quest 3/3S & Meta Quest 2)" -ForegroundColor Cyan
Write-Host "==============================================================" -ForegroundColor Cyan
Write-Host "  Headsets      : Meta Quest 3/3S (Passthrough Couleur) & Meta Quest 2 (Passthrough NB)" -ForegroundColor Cyan
Write-Host ("  LAN Bind IP   : {0}" -f $BindIp)
Write-Host ("  TLS Mode      : {0}" -f $(if ($useTls) { "HTTPS / WSS (Quest 3/3S & Meta Quest 2 WebXR ready)" } else { "HTTP / WS (NoTls - Quest requires adb reverse)" }))
Write-Host ("  WebXR URL     : {0}  (Quest Browser LAN)" -f $xrUrl) -ForegroundColor Green
Write-Host ("  WebSocket URL : {0}://{1}:{2}/spatial/v1/ws" -f $wsScheme, $hostUrlPart, $Port)
Write-Host ("  Pairing PIN   : {0}" -f $Pin) -ForegroundColor Yellow
Write-Host ("  ADB Reverse   : adb reverse tcp:{0} tcp:{0}  (USB Meta Quest 2 / 3)" -f $Port) -ForegroundColor Magenta
Write-Host ("  USB Quest URL : {0}" -f $adbXrUrl)
if ($useTls) {
    Write-Host "  Quest Note    : Quest 2 / 3/3S Browser - on first HTTPS visit, tap Advanced -> Proceed for the local self-signed cert." -ForegroundColor DarkGray
}
if ($Demo.IsPresent) {
    Write-Host "  Demo Mode     : --windows-bridge enabled (optional: run 'python -m src.cli demo' in another shell)" -ForegroundColor DarkGray
}
Write-Host "==============================================================" -ForegroundColor Cyan
Write-Host ""

Push-Location $repoRoot
try {
    & $pythonExe @serverArgs
} finally {
    Pop-Location
}
