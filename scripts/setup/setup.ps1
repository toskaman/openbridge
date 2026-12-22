param([switch]$WithTuya, [switch]$WithVoice)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '../..')

# Resolve a real Python 3.12+: never the Microsoft Store stub
# (%LOCALAPPDATA%\Microsoft\WindowsApps\python.exe opens the Store instead of
# running), and never bare 'py -3' (it may pick a 3.10 default over a 3.12).
function Test-Python312 {
    param([string]$Exe, [string[]]$PrefixArgs)
    try {
        & $Exe @PrefixArgs -c "import sys; assert sys.version_info >= (3, 12)" 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

function Resolve-Python {
    # 1) Python bundled by a previous demo install.
    $bundled = Join-Path $env:LOCALAPPDATA 'Programs\OpenBridge\app\python\python.exe'
    if ((Test-Path $bundled) -and (Test-Python312 $bundled @())) { return @($bundled) }
    # 2) py launcher, pinned minor versions, newest first.
    if (Get-Command py -ErrorAction SilentlyContinue) {
        foreach ($v in @('3.14', '3.13', '3.12')) {
            if (Test-Python312 'py' @("-$v")) { return @('py', "-$v") }
        }
    }
    # 3) Well-known per-user install locations (Store installs land here too).
    $knownRoot = Join-Path $env:LOCALAPPDATA 'Programs\Python'
    if (Test-Path $knownRoot) {
        foreach ($exe in (Get-ChildItem $knownRoot -Directory -Filter 'Python31*' -ErrorAction SilentlyContinue |
                Sort-Object Name -Descending | ForEach-Object { Join-Path $_.FullName 'python.exe' })) {
            if ((Test-Path $exe) -and (Test-Python312 $exe @())) { return @($exe) }
        }
    }
    # 4) python on PATH, excluding the Microsoft Store stub alias.
    $cand = Get-Command python -ErrorAction SilentlyContinue
    if ($cand -and $cand.Source -notlike '*\WindowsApps\*' -and (Test-Python312 'python' @())) { return @('python') }
    return $null
}

function Install-PythonViaWinget {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { return $false }
    Write-Host 'Python 3.12 or newer was not found: installing it for you with winget (one time, user scope, no admin)...'
    & winget install -e --id Python.Python.3.14 --scope user --silent --accept-package-agreements --accept-source-agreements | Out-Null
    if ($LASTEXITCODE -ne 0) { return $false }
    # Refresh PATH in this session so the new Python resolves immediately.
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
                [Environment]::GetEnvironmentVariable('Path', 'User')
    return $true
}

$resolved = Resolve-Python
if (-not $resolved -and (Install-PythonViaWinget)) { $resolved = Resolve-Python }
if (-not $resolved) {
    throw 'Python 3.12 or newer was not found and could not be installed automatically. Install it from https://www.python.org/downloads/ (tick "Add python.exe to PATH"), or run: winget install -e --id Python.Python.3.14 --scope user'
}
$pyExe = $resolved[0]
$pyArgs = @()
if ($resolved.Count -gt 1) { $pyArgs += $resolved[1..($resolved.Count - 1)] }

$prevEAP = $ErrorActionPreference
$ErrorActionPreference = 'Continue'   # native stderr (pip warnings) must not kill the script under Stop
$versionOut = & $pyExe @pyArgs -c "import sys; print('.'.join(str(p) for p in sys.version_info[:3])); assert sys.version_info >= (3,12), 'Python 3.12+ required'" 2>&1
$verCode = $LASTEXITCODE
$ErrorActionPreference = $prevEAP
if ($verCode -ne 0) {
    throw "Python 3.12 or newer is required (found: $versionOut). Install it from https://www.python.org/downloads/ then run this script again."
}
Write-Host "Python $versionOut found."

if ($WithTuya) {
    $ErrorActionPreference = 'Continue'
    & $pyExe @pyArgs -m pip install 'tinytuya==1.21.2' 'tuya-device-sharing-sdk==0.2.15'
    $tuyaCode = $LASTEXITCODE
    $ErrorActionPreference = $prevEAP
    if ($tuyaCode -ne 0) { throw 'Optional Tuya dependency install failed' }
    Write-Host 'Ready (with optional Tuya local + QR linking packages installed).'
}

if ($WithVoice) {
    # faster-whisper needs the VC++ runtime DLLs, absent on clean Windows installs.
    $vcOk = $false
    try { $vcOk = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64' -ErrorAction Stop).Installed -eq 1 } catch { }
    if (-not $vcOk) {
        Write-Host 'Microsoft Visual C++ Redistributable missing: installing it (one time; Windows may ask for administrator rights)...'
        $vcExe = Join-Path $env:TEMP 'vc_redist.x64.exe'
        try {
            Invoke-WebRequest -UseBasicParsing 'https://aka.ms/vs/17/release/vc_redist.x64.exe' -OutFile $vcExe
            $vcProc = Start-Process -FilePath $vcExe -ArgumentList '/quiet', '/norestart' -Verb RunAs -Wait -PassThru
            if ($vcProc.ExitCode -eq 0) { Write-Host 'Visual C++ Redistributable installed.' }
            else { Write-Warning "VC++ installer exited $($vcProc.ExitCode); voice may fail. Manual install: https://aka.ms/vs/17/release/vc_redist.x64.exe" }
        } catch {
            Write-Warning "Could not install the VC++ Redistributable: $($_.Exception.Message). Voice may fail; install it manually from https://aka.ms/vs/17/release/vc_redist.x64.exe"
        }
    }
    Write-Host 'Installing voice recognition (faster-whisper, one time)...'
    $ErrorActionPreference = 'Continue'
    & $pyExe @pyArgs -m pip install 'faster-whisper==1.2.1'
    $voiceCode = $LASTEXITCODE
    if ($voiceCode -eq 0) {
        Write-Host 'Downloading the small voice model (about 40 MB, one time)...'
        & $pyExe @pyArgs -c "from faster_whisper import WhisperModel; WhisperModel('tiny')"
        $voiceCode = $LASTEXITCODE
    }
    $ErrorActionPreference = $prevEAP
    if ($voiceCode -ne 0) { throw 'Voice setup failed (check your internet connection, then retry).' }
    Write-Host 'Voice ready: use the microphone in the OpenBridge page.'
}

if (-not $WithTuya -and -not $WithVoice) {
    Write-Host 'Ready. No third-party runtime dependencies to install.'
    Write-Host 'Optional, one time only: -WithTuya for Tuya smart plugs/bulbs, -WithVoice for the microphone.'
} else {
    Write-Host 'Ready.'
}
