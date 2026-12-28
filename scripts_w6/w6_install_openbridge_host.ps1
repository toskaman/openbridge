<#
.SYNOPSIS
    Reproducible Windows 10 Pro x64 host installer for OpenBridge + Mosquitto + Zigbee2MQTT
    validated on ChinaPC / SZBOX W6 (Celeron N3450, 5993 MB visible RAM, Sonoff ZBDongle-E CP2102N).

.PARAMETER ComPort
    Serial port for the Sonoff ZBDongle-E coordinator (default: COM3).

.PARAMETER ZigbeeChannel
    Zigbee 2.4 GHz channel (default: 25, avoids common Wi-Fi 1/6/11 overlap).

.PARAMETER DryRun
    Print planned actions without downloading, installing, or registering scheduled tasks.

.PARAMETER EnableWakeTrigger
    Attach an optional Task Scheduler event trigger on S3 wake (System log Microsoft-Windows-Power-Troubleshooter EventID 1).

.PARAMETER SkipMotionLightTask
    Skip registering and starting the OpenBridge_MotionLight_Boot scheduled task.

.PARAMETER SkipDeviceMonitorTask
    Skip registering and starting the OpenBridge_DeviceMonitor_Boot scheduled task.

.PARAMETER DataDir
    The one data folder shared by the server, the motion light and the device monitor. Default: the
    folder already in use on this PC, else C:\ProgramData\OpenBridge.

.PARAMETER ReplaceServerTask
    Remove the 'OpenBridge-Server' task created by harden-openbridge-host.ps1 (same port, second server)
    and register 'OpenBridgeServer_Boot' instead. Requires -DataDir. Without this switch the script stops.
#>
[CmdletBinding()]
param(
    [string]$ComPort = 'COM3',
    [int]$ZigbeeChannel = 25,
    [int]$OpenBridgePort = 18765,
    [int]$Z2mFrontendPort = 8080,
    [string]$OpenBridgeBranch = 'main',
    [switch]$DryRun,
    [switch]$EnableWakeTrigger,
    [switch]$SkipMotionLightTask,
    [switch]$SkipDeviceMonitorTask,
    [string]$DataDir = '',
    [switch]$ReplaceServerTask
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$GitUrl       = 'https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.2/Git-2.56.1.2-64-bit.exe'
$PythonUrl    = 'https://www.python.org/ftp/python/3.14.11/python-3.14.11-amd64.exe'
$NodeUrl      = 'https://nodejs.org/dist/v24.24.0/node-v24.24.0-win-x64.zip'
$MosquittoUrl = 'https://mosquitto.org/files/binary/win64/mosquitto-2.1.4-install-windows-x64.exe'
$Z2mZipUrl    = 'https://github.com/Koenkk/zigbee2mqtt/archive/refs/tags/2.14.4.zip'
$PnpmVersion  = '11.26.0'

$DlDir   = 'C:\ProgramData\OpenBridge\downloads'
$LogDir  = 'C:\ProgramData\OpenBridge\logs'
$MqData  = 'C:\ProgramData\OpenBridge\mosquitto'
$LockDir = 'C:\ProgramData\OpenBridge\locks'
$ObDir   = 'C:\OpenBridge'
$Z2mDir  = 'C:\Zigbee2MQTT'

if ($DryRun) {
    $bootTasksList = @('OpenBridgeServer_Boot', 'OpenBridge_Zigbee2MQTT_Boot')
    if (-not $SkipMotionLightTask) {
        $bootTasksList += 'OpenBridge_MotionLight_Boot'
    }
    if (-not $SkipDeviceMonitorTask) {
        $bootTasksList += 'OpenBridge_DeviceMonitor_Boot'
    }
    $bootTasks = $bootTasksList -join ', '
    $wakeSummary = if ($EnableWakeTrigger) {
        'AtStartup + S3 wake trigger (Microsoft-Windows-Power-Troubleshooter EventID 1)'
    } else {
        'AtStartup (pass -EnableWakeTrigger to also attach S3 wake EventID 1 trigger)'
    }
    Write-Output "[DRY-RUN] Target host setup: OpenBridge ($OpenBridgeBranch) + Mosquitto 2.1.4 + Zigbee2MQTT 2.14.4"
    Write-Output "[DRY-RUN] Directories: $DlDir, $LogDir, $MqData, $LockDir"
    Write-Output "[DRY-RUN] Coordinator: $ComPort (adapter=ember, baudrate=115200, rtscts=false, channel=$ZigbeeChannel)"
    Write-Output "[DRY-RUN] Loopback endpoints: OpenBridge=http://127.0.0.1:$OpenBridgePort, MQTT=mqtt://127.0.0.1:1883, Z2M=http://127.0.0.1:$Z2mFrontendPort"
    Write-Output "[DRY-RUN] Power hardening: disable USB Selective Suspend (AC/DC via powercfg) + CP210x (VID_10C4&PID_EA60) registry power-save disable + Fast Startup off (HiberbootEnabled=0)"
    Write-Output "[DRY-RUN] Mosquitto service recovery: depend=Tcpip/Dnscache, sc failure reset=86400 actions=restart/5000/restart/15000/restart/30000, failureflag=1"
    Write-Output "[DRY-RUN] Supervised wrappers (PYTHONUTF8=1, PYTHONIOENCODING=utf-8): start_openbridge.cmd, start_z2m.cmd, start_motion_light.cmd, and start_device_monitor.cmd invoking $ObDir\scripts_w6\z2m_supervisor.py (Python-owned log rotation)"
    Write-Output "[DRY-RUN] Boot tasks: $bootTasks (SYSTEM, $wakeSummary; StopOnIdleEnd=`$false, RestartOnIdle=`$false, RestartCount=999, ExecutionTimeLimit=0, MultipleInstances=IgnoreNew) + service mosquitto"
    Write-Output "[DRY-RUN] An existing mosquitto.conf is kept as it is; a second server task (OpenBridge-Server) stops the install unless -ReplaceServerTask -DataDir is passed"
    Write-Output "[DRY-RUN] Local helpers: C:\ProgramData\OpenBridge\pair_zigbee_on.cmd, pair_zigbee_off.cmd, openbridge_mqtt_discover.cmd"
    exit 0
}

function Resolve-DataDir([string]$Requested, [string]$LauncherPath, [string]$UserFolder) {
    # The server, the motion light and the device monitor must share one data folder.
    # Order: explicit choice, machine-wide setting, folder of the launcher already installed, default.
    if ($Requested) { return $Requested }
    $machine = [Environment]::GetEnvironmentVariable('OPENBRIDGE_DATA_DIR', 'Machine')
    if ($machine) { return $machine }
    if (Test-Path -LiteralPath $LauncherPath) {
        $found = [regex]::Match((Get-Content -LiteralPath $LauncherPath -Raw), 'OPENBRIDGE_DATA_DIR\s*=\s*''?([A-Za-z]:\\[^"''\r\n]+)')
        if ($found.Success) { return $found.Groups[1].Value }
    }
    if ($UserFolder -and (Get-ChildItem -LiteralPath $UserFolder -File -ErrorAction SilentlyContinue)) {
        throw "OpenBridge data already exists in $UserFolder. Choose the one folder to use: pass -DataDir '$UserFolder' to keep it, or -DataDir 'C:\ProgramData\OpenBridge' to start in the shared folder. Nothing was changed."
    }
    return 'C:\ProgramData\OpenBridge'
}

function Get-ConfigLines([string]$Path) {
    # Lines that configure something: the file shipped by the Mosquitto installer has only comments.
    if (-not (Test-Path -LiteralPath $Path)) { return }
    Get-Content -LiteralPath $Path | Where-Object { $_.Trim() -and -not $_.Trim().StartsWith('#') }
}

# Refuse before changing anything: two server tasks would fight for port $OpenBridgePort with different data.
$otherServerTask = 'OpenBridge-Server'
$hasOtherServerTask = $null -ne (Get-ScheduledTask -TaskName $otherServerTask -ErrorAction SilentlyContinue)
if ($hasOtherServerTask -and -not ($ReplaceServerTask -and $DataDir)) {
    throw "The task '$otherServerTask' (harden-openbridge-host.ps1) already starts an OpenBridge server. Keep it and do not run this installer, or pass -ReplaceServerTask -DataDir '<folder used by that server>' to replace it. Nothing was changed."
}
$DataDir = Resolve-DataDir $DataDir 'C:\ProgramData\OpenBridge\start_openbridge.cmd' (Join-Path $env:LOCALAPPDATA 'OpenBridge')
Write-Output "DATA_DIR $DataDir"

function Invoke-CheckedDownload([string]$Url, [string]$Dest) {
    if ((Test-Path $Dest) -and ((Get-Item $Dest).Length -gt 102400)) {
        Write-Output "SKIP_DL $Dest"
        return
    }
    Write-Output "DOWNLOADING $Url"
    Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $Dest -TimeoutSec 300
}

New-Item -ItemType Directory -Force -Path $DlDir, $LogDir, $MqData, $LockDir | Out-Null

# 1. Git
if (-not (Test-Path 'C:\Program Files\Git\cmd\git.exe')) {
    $gitExe = Join-Path $DlDir 'Git-2.56.1.2-64-bit.exe'
    Invoke-CheckedDownload $GitUrl $gitExe
    $p = Start-Process -FilePath $gitExe -ArgumentList '/VERYSILENT /NORESTART /NOCANCEL /SP-' -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw "Git install failed: $($p.ExitCode)" }
}

# 2. Python 3.14 x64
if (-not (Test-Path 'C:\Program Files\Python314\python.exe')) {
    $pyExe = Join-Path $DlDir 'python-3.14.11-amd64.exe'
    Invoke-CheckedDownload $PythonUrl $pyExe
    $p = Start-Process -FilePath $pyExe -ArgumentList '/quiet InstallAllUsers=1 PrependPath=1 Include_test=0 Include_doc=0 Include_tcltk=0 TargetDir="C:\Program Files\Python314"' -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw "Python install failed: $($p.ExitCode)" }
}

# 3. Node.js 24 LTS
if (-not (Test-Path 'C:\Program Files\nodejs\node.exe')) {
    $nodeZip = Join-Path $DlDir 'node-v24.24.0-win-x64.zip'
    Invoke-CheckedDownload $NodeUrl $nodeZip
    $stage = Join-Path $DlDir 'node_stage'
    if (Test-Path $stage) { Remove-Item $stage -Recurse -Force }
    Expand-Archive -Path $nodeZip -DestinationPath $stage -Force
    $dir = Get-ChildItem $stage -Directory | Select-Object -First 1
    Move-Item $dir.FullName 'C:\Program Files\nodejs'
    Remove-Item $stage -Recurse -Force
    $mPath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    if ($mPath -notlike '*C:\Program Files\nodejs*') {
        [Environment]::SetEnvironmentVariable('Path', ($mPath.TrimEnd(';') + ';C:\Program Files\nodejs'), 'Machine')
    }
}

# 4. Mosquitto (loopback-only 127.0.0.1:1883, unless this PC already has its own configuration)
$mqConfPath = 'C:\Program Files\mosquitto\mosquitto.conf'
$mqOwnConf = $null
if (Get-ConfigLines $mqConfPath) { $mqOwnConf = [IO.File]::ReadAllBytes($mqConfPath) }
if (-not (Test-Path 'C:\Program Files\mosquitto\mosquitto.exe')) {
    $mqExe = Join-Path $DlDir 'mosquitto-2.1.4-install-windows-x64.exe'
    Invoke-CheckedDownload $MosquittoUrl $mqExe
    $p = Start-Process -FilePath $mqExe -ArgumentList '/S' -Wait -PassThru
    if ($p.ExitCode -ne 0) { throw "Mosquitto install failed: $($p.ExitCode)" }
}

$mqConf = @"
listener 1883 127.0.0.1
allow_anonymous true
persistence true
persistence_location C:/ProgramData/OpenBridge/mosquitto/
log_dest file C:/ProgramData/OpenBridge/logs/mosquitto.log
log_type error
log_type warning
log_type notice
"@
if ($null -ne $mqOwnConf) {
    # Never overwrite it: it can hold an authenticated LAN listener (AirGradient), password file and ACL.
    [IO.File]::WriteAllBytes($mqConfPath, $mqOwnConf)   # same bytes, in case the Mosquitto setup replaced them
    Write-Output "KEEP $mqConfPath (existing configuration left as it is)"
    if (-not (Get-ConfigLines $mqConfPath | Where-Object { $_ -match '^\s*(listener|port)\s+1883\b' })) {
        Write-Warning "$mqConfPath declares no listener on port 1883: Zigbee2MQTT and the motion light expect mqtt://127.0.0.1:1883"
    }
} else {
    Set-Content -Path $mqConfPath -Value $mqConf -Encoding ascii
}
if (-not (Get-Service -Name 'mosquitto' -ErrorAction SilentlyContinue)) {
    & 'C:\Program Files\mosquitto\mosquitto.exe' install
}
Set-Service -Name 'mosquitto' -StartupType Automatic
try {
    & sc.exe config mosquitto depend= Tcpip/Dnscache
    if ($LASTEXITCODE -ne 0) { Write-Warning "sc.exe config mosquitto depend= Tcpip/Dnscache exited with code $LASTEXITCODE" }
    & sc.exe failure mosquitto reset= 86400 actions= restart/5000/restart/15000/restart/30000
    if ($LASTEXITCODE -ne 0) { Write-Warning "sc.exe failure mosquitto exited with code $LASTEXITCODE" }
    & sc.exe failureflag mosquitto 1
    if ($LASTEXITCODE -ne 0) { Write-Warning "sc.exe failureflag mosquitto 1 exited with code $LASTEXITCODE" }
} catch {
    Write-Warning "Mosquitto service recovery hardening via sc.exe failed: $_"
}
Restart-Service -Name 'mosquitto' -Force

# 5. OpenBridge editable install ([all], fallback [ble,tuya,hud,fast])
$git = 'C:\Program Files\Git\cmd\git.exe'
$py  = 'C:\Program Files\Python314\python.exe'
if (-not (Test-Path (Join-Path $ObDir '.git'))) {
    & $git clone --depth 1 --branch $OpenBridgeBranch https://github.com/toskaman/openbridge.git $ObDir
    if ($LASTEXITCODE -ne 0) { throw "OpenBridge clone failed: $LASTEXITCODE" }
}
& $py -m pip install --upgrade pip setuptools wheel
& $py -m pip install -e "${ObDir}[all]"
if ($LASTEXITCODE -ne 0) {
    & $py -m pip install -e "${ObDir}[ble,tuya,hud,fast]"
    if ($LASTEXITCODE -ne 0) { throw "OpenBridge pip install failed: $LASTEXITCODE" }
}

# 6. Zigbee2MQTT 2.14.4
$env:Path = 'C:\Program Files\Python314;C:\Program Files\Python314\Scripts;C:\Program Files\Git\cmd;C:\Program Files\nodejs;' + $env:Path
if (-not (Test-Path (Join-Path $Z2mDir 'index.js'))) {
    $zZip = Join-Path $DlDir 'zigbee2mqtt-2.14.4.zip'
    Invoke-CheckedDownload $Z2mZipUrl $zZip
    $zStage = Join-Path $DlDir 'z2m_stage'
    if (Test-Path $zStage) { Remove-Item $zStage -Recurse -Force }
    Expand-Archive -Path $zZip -DestinationPath $zStage -Force
    $dir = Get-ChildItem $zStage -Directory | Select-Object -First 1
    Move-Item $dir.FullName $Z2mDir
    Remove-Item $zStage -Recurse -Force
}
if (-not (Test-Path (Join-Path $Z2mDir 'dist\index.js'))) {
    & 'C:\Program Files\nodejs\npm.cmd' install -g --prefix 'C:\Program Files\nodejs' "pnpm@$PnpmVersion"
    Push-Location $Z2mDir
    try {
        & 'C:\Program Files\nodejs\pnpm.cmd' install --frozen-lockfile
        if ($LASTEXITCODE -ne 0) { throw "pnpm install failed: $LASTEXITCODE" }
        & 'C:\Program Files\nodejs\pnpm.cmd' run build
        if ($LASTEXITCODE -ne 0) { throw "pnpm build failed: $LASTEXITCODE" }
    } finally {
        Pop-Location
    }
}

New-Item -ItemType Directory -Force -Path (Join-Path $Z2mDir 'data') | Out-Null
$zConfPath = Join-Path $Z2mDir 'data\configuration.yaml'
if (-not (Test-Path $zConfPath)) {
    $zConf = @"
version: 5
homeassistant:
  enabled: false
frontend:
  enabled: true
  port: $Z2mFrontendPort
  host: 127.0.0.1
mqtt:
  base_topic: zigbee2mqtt
  server: "mqtt://127.0.0.1:1883"
serial:
  port: $ComPort
  adapter: ember
  baudrate: 115200
  rtscts: false
availability:
  enabled: true
advanced:
  channel: $ZigbeeChannel
  network_key: GENERATE
  pan_id: GENERATE
  ext_pan_id: GENERATE
  log_level: info
  log_output:
    - console
"@
    Set-Content -Path $zConfPath -Value $zConf -Encoding ascii
}

# 7. Power Management hardening (USB Selective Suspend + CP210x power-save)
try {
    & powercfg /SETACVALUEINDEX SCHEME_CURRENT 2a737441-1930-4402-8d77-b2bebba308a3 48e6b7a6-50f5-4782-a5d4-53bb8f07e226 0
    if ($LASTEXITCODE -ne 0) { Write-Warning "powercfg /SETACVALUEINDEX exited with code $LASTEXITCODE" }
    & powercfg /SETDCVALUEINDEX SCHEME_CURRENT 2a737441-1930-4402-8d77-b2bebba308a3 48e6b7a6-50f5-4782-a5d4-53bb8f07e226 0
    if ($LASTEXITCODE -ne 0) { Write-Warning "powercfg /SETDCVALUEINDEX exited with code $LASTEXITCODE" }
    & powercfg /SETACTIVE SCHEME_CURRENT
    if ($LASTEXITCODE -ne 0) { Write-Warning "powercfg /SETACTIVE exited with code $LASTEXITCODE" }
} catch {
    Write-Warning "USB Selective Suspend hardening via powercfg failed: $_"
}

$cp210xPattern = 'HKLM:\SYSTEM\CurrentControlSet\Enum\USB\VID_10C4&PID_EA60\*\Device Parameters'
$cp210xKeys = @()
try {
    if (Test-Path -Path $cp210xPattern -ErrorAction SilentlyContinue) {
        $cp210xKeys = @(Get-Item -Path $cp210xPattern -ErrorAction SilentlyContinue)
    }
} catch {
    Write-Warning "Unable to query CP210x registry path: $_"
}
if ($cp210xKeys.Count -eq 0) {
    Write-Output 'INFO: No CP210x (VID_10C4&PID_EA60) USB device instance found yet; skipping registry power-save keys.'
} else {
    $cp210xProps = @{
        AllowPowerDown                 = 0
        DisableDevicePowerSave         = 1
        DeviceSelectiveSuspended       = 0
        EnhancedPowerManagementEnabled = 0
    }
    foreach ($key in $cp210xKeys) {
        try {
            foreach ($propName in $cp210xProps.Keys) {
                New-ItemProperty -LiteralPath $key.PSPath -Name $propName -Value $cp210xProps[$propName] -PropertyType DWord -Force -ErrorAction Stop | Out-Null
            }
            Write-Output "Hardened CP210x power management: $($key.Name)"
        } catch {
            Write-Warning "Failed to update CP210x power-save keys at $($key.Name): $_"
        }
    }
}

$powerRegPath = 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager\Power'
try {
    if (Test-Path -Path $powerRegPath) {
        New-ItemProperty -Path $powerRegPath -Name 'HiberbootEnabled' -Value 0 -PropertyType DWord -Force -ErrorAction Stop | Out-Null
        Write-Output 'Disabled Windows Fast Startup (HiberbootEnabled=0)'
    } else {
        Write-Warning "Power registry path not found; skipping HiberbootEnabled=0: $powerRegPath"
    }
} catch {
    Write-Warning "Failed to disable Windows Fast Startup (HiberbootEnabled=0): $_"
}

# 8. Supervised wrappers, pairing helpers (no Android app needed), and resilient AtStartup tasks
$supervisorPy    = Join-Path $ObDir 'scripts_w6\z2m_supervisor.py'
$motionLightPy   = Join-Path $ObDir 'scripts_w6\motion_light.py'
$deviceMonitorPy = Join-Path $ObDir 'scripts_w6\device_monitor.py'

$startOpenBridgeCmd = @(
    '@echo off'
    "cd /d $ObDir"
    'set PYTHONUTF8=1'
    'set PYTHONIOENCODING=utf-8'
    "set `"OPENBRIDGE_DATA_DIR=$DataDir`""
    "`"$py`" `"$supervisorPy`" --mode exec --name openbridge_server --log-file `"$LogDir\server.log`" -- `"$py`" -m src.server --port $OpenBridgePort --local-meta --glimmer --agent --windows-bridge"
    'exit /b %ERRORLEVEL%'
) -join "`r`n"
Set-Content -Path 'C:\ProgramData\OpenBridge\start_openbridge.cmd' -Value $startOpenBridgeCmd -Encoding ascii

$startZ2mCmd = @(
    '@echo off'
    "cd /d $Z2mDir"
    'set PYTHONUTF8=1'
    'set PYTHONIOENCODING=utf-8'
    "set ZIGBEE2MQTT_DATA=$Z2mDir\data"
    "`"$py`" `"$supervisorPy`" --mode z2m --name z2m --z2m-dir `"$Z2mDir`" --config `"$Z2mDir\data\configuration.yaml`" --node-exe `"C:\Program Files\nodejs\node.exe`" --log-file `"$LogDir\z2m.log`""
    'exit /b %ERRORLEVEL%'
) -join "`r`n"
Set-Content -Path 'C:\ProgramData\OpenBridge\start_z2m.cmd' -Value $startZ2mCmd -Encoding ascii

$startMotionLightCmd = @(
    '@echo off'
    "cd /d $ObDir"
    'set PYTHONUTF8=1'
    'set PYTHONIOENCODING=utf-8'
    "set `"OPENBRIDGE_DATA_DIR=$DataDir`""
    'if not defined MOTION_OFF_DELAY_S set "MOTION_OFF_DELAY_S=10"'
    "`"$py`" `"$supervisorPy`" --mode exec --name motion_light --log-file `"$LogDir\motion_light.log`" -- `"$py`" `"$motionLightPy`""
    'exit /b %ERRORLEVEL%'
) -join "`r`n"
Set-Content -Path 'C:\ProgramData\OpenBridge\start_motion_light.cmd' -Value $startMotionLightCmd -Encoding ascii

$startDeviceMonitorCmd = @(
    '@echo off'
    "cd /d $ObDir"
    'set PYTHONUTF8=1'
    'set PYTHONIOENCODING=utf-8'
    "set `"OPENBRIDGE_DATA_DIR=$DataDir`""
    "`"$py`" `"$supervisorPy`" --mode exec --name device_monitor --log-file `"$LogDir\device_monitor.log`" -- `"$py`" `"$deviceMonitorPy`" --daemon --z2m-config `"$Z2mDir\data\configuration.yaml`""
    'exit /b %ERRORLEVEL%'
) -join "`r`n"
Set-Content -Path 'C:\ProgramData\OpenBridge\start_device_monitor.cmd' -Value $startDeviceMonitorCmd -Encoding ascii

Set-Content -Path 'C:\ProgramData\OpenBridge\pair_zigbee_on.cmd' -Value "@echo off`r`n`"C:\Program Files\mosquitto\mosquitto_pub.exe`" -h 127.0.0.1 -p 1883 -t zigbee2mqtt/bridge/request/permit_join -m `"{\`"time\`":254}`"`r`necho Permit join OPEN for 254s. Hold SNZB-03P button 5s until LED flashes 3x.`r`n" -Encoding ascii
Set-Content -Path 'C:\ProgramData\OpenBridge\pair_zigbee_off.cmd' -Value "@echo off`r`n`"C:\Program Files\mosquitto\mosquitto_pub.exe`" -h 127.0.0.1 -p 1883 -t zigbee2mqtt/bridge/request/permit_join -m `"{\`"time\`":0}`"`r`necho Permit join CLOSED.`r`n" -Encoding ascii
Set-Content -Path 'C:\ProgramData\OpenBridge\openbridge_mqtt_discover.cmd' -Value "@echo off`r`ncd /d $ObDir`r`n`"$py`" -m src.cli mqtt discover --host 127.0.0.1 --port 1883 --seconds 5`r`n" -Encoding ascii

$triggers = @(New-ScheduledTaskTrigger -AtStartup)
if ($EnableWakeTrigger) {
    try {
        $eventTriggerClass = Get-CimClass -ClassName 'MSFT_TaskEventTrigger' -Namespace 'Root/Microsoft/Windows/TaskScheduler'
        $wakeTrigger = New-CimInstance -CimClass $eventTriggerClass -ClientOnly
        $wakeTrigger.Enabled = $true
        $wakeTrigger.Subscription = '<QueryList><Query Id="0" Path="System"><Select Path="System">*[System[Provider[@Name=''Microsoft-Windows-Power-Troubleshooter''] and EventID=1]]</Select></Query></QueryList>'
        $triggers += $wakeTrigger
    } catch {
        Write-Warning "Failed to create optional S3 wake event trigger (Microsoft-Windows-Power-Troubleshooter EventID 1): $_"
    }
}

$settingsParams = @{
    AllowStartIfOnBatteries    = $true
    DontStopIfGoingOnBatteries = $true
    StartWhenAvailable         = $true
    MultipleInstances          = 'IgnoreNew'
    RestartCount               = 999
    RestartInterval            = (New-TimeSpan -Minutes 1)
    ExecutionTimeLimit         = ([TimeSpan]::Zero)
}
$settings = New-ScheduledTaskSettingsSet @settingsParams
$settings.IdleSettings.StopOnIdleEnd = $false
$settings.IdleSettings.RestartOnIdle = $false

$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
[Environment]::SetEnvironmentVariable('OPENBRIDGE_DATA_DIR', $DataDir, 'Machine')
if ($hasOtherServerTask) {
    Stop-ScheduledTask -TaskName $otherServerTask
    Unregister-ScheduledTask -TaskName $otherServerTask -Confirm:$false
    Write-Output "REPLACED task $otherServerTask with OpenBridgeServer_Boot"
}
Register-ScheduledTask -TaskName 'OpenBridgeServer_Boot' -Action (New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c "C:\ProgramData\OpenBridge\start_openbridge.cmd"') -Trigger $triggers -Settings $settings -Principal $principal -Force | Out-Null
Register-ScheduledTask -TaskName 'OpenBridge_Zigbee2MQTT_Boot' -Action (New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c "C:\ProgramData\OpenBridge\start_z2m.cmd"') -Trigger $triggers -Settings $settings -Principal $principal -Force | Out-Null
if (-not $SkipMotionLightTask) {
    Register-ScheduledTask -TaskName 'OpenBridge_MotionLight_Boot' -Action (New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c "C:\ProgramData\OpenBridge\start_motion_light.cmd"') -Trigger $triggers -Settings $settings -Principal $principal -Force | Out-Null
}
if (-not $SkipDeviceMonitorTask) {
    Register-ScheduledTask -TaskName 'OpenBridge_DeviceMonitor_Boot' -Action (New-ScheduledTaskAction -Execute 'cmd.exe' -Argument '/c "C:\ProgramData\OpenBridge\start_device_monitor.cmd"') -Trigger $triggers -Settings $settings -Principal $principal -Force | Out-Null
}

Start-ScheduledTask -TaskName 'OpenBridgeServer_Boot'
Start-ScheduledTask -TaskName 'OpenBridge_Zigbee2MQTT_Boot'
if (-not $SkipMotionLightTask) {
    Start-ScheduledTask -TaskName 'OpenBridge_MotionLight_Boot'
}
if (-not $SkipDeviceMonitorTask) {
    Start-ScheduledTask -TaskName 'OpenBridge_DeviceMonitor_Boot'
}
Write-Output 'OPENBRIDGE_HOST_READY'
