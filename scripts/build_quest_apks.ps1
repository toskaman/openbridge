<#
.SYNOPSIS
    Automated headless build and optional ADB deployment for OpenBridge Spatial MR
    Meta Quest 2 and Meta Quest 3/3S APKs.

.DESCRIPTION
    PowerShell 5.1 compatible end-to-end build script that:
      1. Verifies Unity CLI authentication and active license via
         %LOCALAPPDATA%\Unity\bin\unity.exe (unless -SkipAuthCheck is set).
      2. Auto-detects Unity 6000.6.5f1 Editor executable (or falls back to unity run).
      3. Runs headless Android APK builds for Quest 2 and/or Quest 3/3S.
      4. Validates generated APK files and prints their sizes.
      5. Optionally installs the matching APK(s) onto connected Quest headsets via ADB.

.EXAMPLE
    .\scripts\build_quest_apks.ps1

.EXAMPLE
    .\scripts\build_quest_apks.ps1 -Target Quest3 -InstallAdb

.EXAMPLE
    .\scripts\build_quest_apks.ps1 -Target Quest2 -UnityExe "F:\Unity\Editors\6000.6.5f1\Editor\Unity.exe" -SkipAuthCheck
#>

[CmdletBinding()]
param(
    [ValidateSet("Both", "Quest2", "Quest3")]
    [string]$Target = "Both",

    [string]$UnityExe = "",

    [switch]$InstallAdb,

    [switch]$SkipAuthCheck
)

$ErrorActionPreference = "Stop"

$PackageId = "fr.openbridge.spatialmr"
$MainActivity = "com.unity3d.player.UnityPlayerGameActivity"
$Quest2Method = "OpenBridge.MR.Editor.OpenBridgeSceneBuilder.BuildQuest2ApkBatch"
$Quest3Method = "OpenBridge.MR.Editor.OpenBridgeSceneBuilder.BuildQuest3ApkBatch"

function Write-Step {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Message
    )
    Write-Host ""
    Write-Host ("==> {0}" -f $Message) -ForegroundColor Cyan
}

function Write-Info {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Message
    )
    Write-Host ("    {0}" -f $Message) -ForegroundColor Gray
}

function Write-Ok {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Message
    )
    Write-Host ("    [OK] {0}" -f $Message) -ForegroundColor Green
}

function Write-WarnLine {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Message
    )
    Write-Host ("    [WARN] {0}" -f $Message) -ForegroundColor Yellow
}

function Write-ErrLine {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Message
    )
    Write-Host ("    [ERROR] {0}" -f $Message) -ForegroundColor Red
}

function Stop-Build {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Message,

        [int]$ExitCode = 1
    )

    if ($ExitCode -eq 0) {
        $ExitCode = 1
    }

    $global:LASTEXITCODE = $ExitCode
    throw $Message
}

function Invoke-NativeCapture {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FilePath,

        [string[]]$Arguments = @()
    )

    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $raw = & $FilePath @Arguments 2>&1
        $code = $LASTEXITCODE
        $lines = @()
        foreach ($item in @($raw)) {
            if ($null -ne $item) {
                $lines += $item.ToString()
            }
        }
        return [PSCustomObject]@{
            ExitCode = $code
            Lines    = $lines
            Output   = ($lines -join [Environment]::NewLine)
        }
    }
    finally {
        $ErrorActionPreference = $prevEap
    }
}

function Invoke-NativeStreaming {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FilePath,

        [string[]]$Arguments = @()
    )

    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $FilePath @Arguments
        return $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $prevEap
    }
}

function Resolve-UnityCli {
    $candidates = @()
    if (-not [string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) {
        $candidates += (Join-Path $env:LOCALAPPDATA "Unity\bin\unity.exe")
    }

    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) {
            return (Resolve-Path -LiteralPath $candidate).Path
        }
    }

    $cmd = Get-Command "unity" -ErrorAction SilentlyContinue
    if ($null -ne $cmd -and -not [string]::IsNullOrWhiteSpace($cmd.Source)) {
        return $cmd.Source
    }

    return ""
}

function Resolve-UnityEditorExe {
    param(
        [string]$RequestedPath
    )

    if (-not [string]::IsNullOrWhiteSpace($RequestedPath)) {
        if (Test-Path -LiteralPath $RequestedPath) {
            return (Resolve-Path -LiteralPath $RequestedPath).Path
        }
        Write-ErrLine ("Specified UnityExe does not exist: {0}" -f $RequestedPath)
        Stop-Build -Message ("Specified UnityExe does not exist: {0}" -f $RequestedPath) -ExitCode 1
    }

    $defaultCandidates = @(
        "F:\Unity\Editors\6000.6.5f1\Editor\Unity.exe",
        "C:\Program Files\Unity\Hub\Editor\6000.6.5f1\Editor\Unity.exe"
    )

    foreach ($candidate in $defaultCandidates) {
        if (Test-Path -LiteralPath $candidate) {
            return (Resolve-Path -LiteralPath $candidate).Path
        }
    }

    return ""
}

function Test-UnityAuthenticated {
    param(
        [Parameter(Mandatory = $true)]
        [string]$UnityCliPath
    )

    $res = Invoke-NativeCapture -FilePath $UnityCliPath -Arguments @("auth", "status")
    $out = $res.Output
    $isLoggedOut = ($out -match "(?i)(not\s+logged\s+in|not\s+authenticated|logged\s+out|signed\s+out|no\s+user|unauthenticated)")
    $ok = ($res.ExitCode -eq 0) -and (-not $isLoggedOut)
    return [PSCustomObject]@{
        Authenticated = $ok
        ExitCode      = $res.ExitCode
        Output        = $out
    }
}

function Test-UnityLicenseActive {
    param(
        [Parameter(Mandatory = $true)]
        [string]$UnityCliPath
    )

    $res = Invoke-NativeCapture -FilePath $UnityCliPath -Arguments @("license", "status")
    $out = $res.Output
    $hasNoLicense = ($out -match "(?i)(no\s+active\s+license|no\s+license|not\s+licensed|not\s+activated|license\s+not\s+found|expired|inactive|\bnone\b)")
    $ok = ($res.ExitCode -eq 0) -and (-not [string]::IsNullOrWhiteSpace($out)) -and (-not $hasNoLicense)
    return [PSCustomObject]@{
        Active   = $ok
        ExitCode = $res.ExitCode
        Output   = $out
    }
}

function Ensure-UnityAuthAndLicense {
    param(
        [string]$UnityCliPath
    )

    Write-Step "Checking Unity CLI authentication and license"

    if ([string]::IsNullOrWhiteSpace($UnityCliPath)) {
        Write-ErrLine "Unity CLI not found at %LOCALAPPDATA%\Unity\bin\unity.exe (nor in PATH)."
        Write-ErrLine "Install Unity CLI or re-run with -SkipAuthCheck if your Unity Editor license is already active."
        Stop-Build -Message "Unity CLI not found at %LOCALAPPDATA%\Unity\bin\unity.exe (nor in PATH)." -ExitCode 1
    }

    Write-Info ("Using Unity CLI: {0}" -f $UnityCliPath)

    $authState = Test-UnityAuthenticated -UnityCliPath $UnityCliPath
    if (-not $authState.Authenticated) {
        Write-WarnLine "Unity account is not authenticated. Launching 'unity auth login' in browser..."
        $loginCode = Invoke-NativeStreaming -FilePath $UnityCliPath -Arguments @("auth", "login")
        if ($loginCode -ne 0) {
            Write-ErrLine ("'unity auth login' failed with exit code {0}." -f $loginCode)
            Stop-Build -Message ("'unity auth login' failed with exit code {0}." -f $loginCode) -ExitCode $loginCode
        }

        $authState = Test-UnityAuthenticated -UnityCliPath $UnityCliPath
        if (-not $authState.Authenticated) {
            Write-ErrLine "Unity authentication still inactive after 'unity auth login'."
            if (-not [string]::IsNullOrWhiteSpace($authState.Output)) {
                Write-Info $authState.Output
            }
            Stop-Build -Message "Unity authentication still inactive after 'unity auth login'." -ExitCode 1
        }
    }
    Write-Ok "Unity authentication verified."

    $licState = Test-UnityLicenseActive -UnityCliPath $UnityCliPath
    if (-not $licState.Active) {
        Write-WarnLine "No active Unity license detected. Activating Personal license..."
        $actCode = Invoke-NativeStreaming -FilePath $UnityCliPath -Arguments @("license", "activate", "--personal", "--accept-eula")
        if ($actCode -ne 0) {
            Write-WarnLine ("'unity license activate --personal --accept-eula' exited with code {0}. Re-checking license status..." -f $actCode)
        }

        $licState = Test-UnityLicenseActive -UnityCliPath $UnityCliPath
        if (-not $licState.Active) {
            Write-ErrLine "No active Unity license found after activation attempt."
            Write-ErrLine "Please sign in with an eligible Unity account or activate a license manually via Unity Hub / Unity CLI."
            if (-not [string]::IsNullOrWhiteSpace($licState.Output)) {
                Write-Info ("License status output: {0}" -f $licState.Output)
            }
            Stop-Build -Message "No active Unity license found after activation attempt." -ExitCode 1
        }
    }
    Write-Ok "Active Unity license verified."
}

function Invoke-UnityApkBuild {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Label,

        [Parameter(Mandatory = $true)]
        [string]$ExecuteMethod,

        [Parameter(Mandatory = $true)]
        [string]$ExpectedApkPath,

        [Parameter(Mandatory = $true)]
        [string]$ProjectPath,

        [string]$UnityExePath,

        [string]$UnityCliPath
    )

    Write-Step ("Building {0} APK (headless)" -f $Label)

    $apkDir = Split-Path -Parent $ExpectedApkPath
    if (-not (Test-Path -LiteralPath $apkDir)) {
        New-Item -ItemType Directory -Path $apkDir -Force | Out-Null
    }

    $logDir = Join-Path $apkDir "logs"
    if (-not (Test-Path -LiteralPath $logDir)) {
        New-Item -ItemType Directory -Path $logDir -Force | Out-Null
    }

    $timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
    $logFile = Join-Path $logDir ("build_{0}_{1}.log" -f $Label.ToLowerInvariant(), $timestamp)

    Write-Info ("Project : {0}" -f $ProjectPath)
    Write-Info ("Method  : {0}" -f $ExecuteMethod)
    Write-Info ("LogFile : {0}" -f $logFile)

    if (Test-Path -LiteralPath $ExpectedApkPath) {
        Write-Info ("Removing stale APK before build: {0}" -f $ExpectedApkPath)
        Remove-Item -LiteralPath $ExpectedApkPath -Force
    }

    $startTime = Get-Date
    $exitCode = 1

    if (-not [string]::IsNullOrWhiteSpace($UnityExePath)) {
        Write-Info ("Runner  : {0} -batchmode -nographics -quit" -f $UnityExePath)
        $quotedProject = '"{0}"' -f $ProjectPath
        $quotedLog = '"{0}"' -f $logFile
        $unityArgs = @(
            "-batchmode",
            "-nographics",
            "-quit",
            "-projectPath", $quotedProject,
            "-buildTarget", "Android",
            "-executeMethod", $ExecuteMethod,
            "-logFile", $quotedLog
        )

        $proc = Start-Process -FilePath $UnityExePath -ArgumentList $unityArgs -Wait -PassThru -NoNewWindow
        if ($null -eq $proc) {
            $exitCode = 1
        }
        else {
            $proc.WaitForExit()
            $exitCode = $proc.ExitCode
            if ($null -eq $exitCode) {
                $exitCode = 1
            }
        }
    }
    elseif (-not [string]::IsNullOrWhiteSpace($UnityCliPath)) {
        Write-Info ("Runner  : {0} run" -f $UnityCliPath)
        $cliArgs = @(
            "run",
            "--project", $ProjectPath,
            "--",
            "-batchmode",
            "-nographics",
            "-quit",
            "-buildTarget", "Android",
            "-executeMethod", $ExecuteMethod,
            "-logFile", $logFile
        )
        $exitCode = Invoke-NativeStreaming -FilePath $UnityCliPath -Arguments $cliArgs
        if ($null -eq $exitCode) {
            $exitCode = 1
        }
    }
    else {
        Write-ErrLine "Neither Unity.exe nor Unity CLI is available to execute the build."
        Stop-Build -Message "Neither Unity.exe nor Unity CLI is available to execute the build." -ExitCode 1
    }

    $elapsed = (Get-Date) - $startTime

    if ($exitCode -ne 0) {
        Write-ErrLine ("{0} build failed with exit code {1} after {2:mm\:ss}." -f $Label, $exitCode, $elapsed)
        Write-ErrLine ("Inspect full log: {0}" -f $logFile)
        if (Test-Path -LiteralPath $logFile) {
            Write-Host "    --- Last 40 lines of Unity log ---" -ForegroundColor DarkYellow
            Get-Content -LiteralPath $logFile -Tail 40 | ForEach-Object {
                Write-Host ("    {0}" -f $_) -ForegroundColor DarkGray
            }
        }
        Stop-Build -Message ("{0} build failed with exit code {1}." -f $Label, $exitCode) -ExitCode $exitCode
    }

    if (-not (Test-Path -LiteralPath $ExpectedApkPath)) {
        Write-ErrLine ("Unity exited with code 0, but expected APK was not found: {0}" -f $ExpectedApkPath)
        Write-ErrLine ("Inspect full log: {0}" -f $logFile)
        Stop-Build -Message ("{0} APK was not found after build: {1}" -f $Label, $ExpectedApkPath) -ExitCode 1
    }

    $apkItem = Get-Item -LiteralPath $ExpectedApkPath
    if ($apkItem.Length -le 0) {
        Write-ErrLine ("Generated APK is empty (0 bytes): {0}" -f $ExpectedApkPath)
        Stop-Build -Message ("Generated {0} APK is empty (0 bytes): {1}" -f $Label, $ExpectedApkPath) -ExitCode 1
    }

    $sizeMb = [Math]::Round($apkItem.Length / 1MB, 2)
    Write-Ok ("{0} APK built in {1:mm\:ss}: {2} ({3} MB / {4} bytes)" -f $Label, $elapsed, $apkItem.FullName, $sizeMb, $apkItem.Length)

    return $apkItem.FullName
}

function Resolve-AdbExecutable {
    param(
        [string]$UnityExePath
    )

    $cmd = Get-Command "adb" -ErrorAction SilentlyContinue
    if ($null -ne $cmd -and -not [string]::IsNullOrWhiteSpace($cmd.Source)) {
        return $cmd.Source
    }

    $candidates = @()
    if (-not [string]::IsNullOrWhiteSpace($UnityExePath)) {
        $editorDir = Split-Path -Parent $UnityExePath
        $candidates += (Join-Path $editorDir "Data\PlaybackEngines\AndroidPlayer\SDK\platform-tools\adb.exe")
    }
    if (-not [string]::IsNullOrWhiteSpace($env:ANDROID_HOME)) {
        $candidates += (Join-Path $env:ANDROID_HOME "platform-tools\adb.exe")
    }
    if (-not [string]::IsNullOrWhiteSpace($env:ANDROID_SDK_ROOT)) {
        $candidates += (Join-Path $env:ANDROID_SDK_ROOT "platform-tools\adb.exe")
    }
    if (-not [string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) {
        $candidates += (Join-Path $env:LOCALAPPDATA "Android\Sdk\platform-tools\adb.exe")
    }

    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) {
            return (Resolve-Path -LiteralPath $candidate).Path
        }
    }

    return ""
}

function Get-ConnectedAdbDevices {
    param(
        [Parameter(Mandatory = $true)]
        [string]$AdbPath
    )

    $res = Invoke-NativeCapture -FilePath $AdbPath -Arguments @("devices")
    if ($res.ExitCode -ne 0) {
        Write-ErrLine ("'adb devices' failed with exit code {0}." -f $res.ExitCode)
        if (-not [string]::IsNullOrWhiteSpace($res.Output)) {
            Write-Info $res.Output
        }
        Stop-Build -Message ("'adb devices' failed with exit code {0}." -f $res.ExitCode) -ExitCode $res.ExitCode
    }

    $devices = @()
    foreach ($line in @($res.Lines)) {
        $trimmed = $line.Trim()
        if ([string]::IsNullOrWhiteSpace($trimmed)) {
            continue
        }
        if ($trimmed -match "^List of devices attached") {
            continue
        }
        if ($trimmed -match "^\*") {
            continue
        }

        if ($trimmed -match "^(\S+)\s+device\b") {
            $serial = $Matches[1]
            $modelRes = Invoke-NativeCapture -FilePath $AdbPath -Arguments @("-s", $serial, "shell", "getprop", "ro.product.model")
            $devRes = Invoke-NativeCapture -FilePath $AdbPath -Arguments @("-s", $serial, "shell", "getprop", "ro.product.device")
            $mfgRes = Invoke-NativeCapture -FilePath $AdbPath -Arguments @("-s", $serial, "shell", "getprop", "ro.product.manufacturer")

            $model = $modelRes.Output.Trim()
            $devName = $devRes.Output.Trim()
            $mfg = $mfgRes.Output.Trim()
            $combined = "{0} {1} {2}" -f $mfg, $model, $devName

            $tier = "Unknown"
            if ($combined -match "(?i)(quest\s*2|hollywood)") {
                $tier = "Quest2"
            }
            elseif ($combined -match "(?i)(quest\s*3|eureka|panther|quest\s*pro|seacliff)") {
                $tier = "Quest3"
            }

            $devices += [PSCustomObject]@{
                Serial       = $serial
                Model        = $model
                Device       = $devName
                Manufacturer = $mfg
                QuestTier    = $tier
            }
        }
        elseif ($trimmed -match "^(\S+)\s+(unauthorized|offline)\b") {
            Write-WarnLine ("Device {0} is in '{1}' state. Accept USB debugging inside the headset." -f $Matches[1], $Matches[2])
        }
    }

    return ,$devices
}

function Install-ApksViaAdb {
    param(
        [Parameter(Mandatory = $true)]
        [string]$SelectedTarget,

        [string]$Quest2ApkPath,

        [string]$Quest3ApkPath,

        [string]$UnityExePath
    )

    Write-Step "Deploying APK(s) via ADB"

    $adbPath = Resolve-AdbExecutable -UnityExePath $UnityExePath
    if ([string]::IsNullOrWhiteSpace($adbPath)) {
        Write-ErrLine "adb.exe not found in PATH, Unity Android SDK, ANDROID_HOME, or LocalAppData Android SDK."
        Stop-Build -Message "adb.exe not found in PATH, Unity Android SDK, ANDROID_HOME, or LocalAppData Android SDK." -ExitCode 1
    }

    Write-Info ("Using ADB: {0}" -f $adbPath)

    $devices = Get-ConnectedAdbDevices -AdbPath $adbPath
    if (@($devices).Count -eq 0) {
        Write-ErrLine "No authorized Android/Quest device found via 'adb devices'."
        Write-ErrLine "Connect your Meta Quest via USB-C, enable Developer Mode, and accept USB debugging in the headset."
        Stop-Build -Message "No authorized Android/Quest device found via 'adb devices'." -ExitCode 1
    }

    foreach ($dev in @($devices)) {
        Write-Info ("Detected device: serial={0}, model='{1}', device='{2}', tier={3}" -f $dev.Serial, $dev.Model, $dev.Device, $dev.QuestTier)

        $apkToInstall = ""
        if ($SelectedTarget -eq "Quest2") {
            $apkToInstall = $Quest2ApkPath
        }
        elseif ($SelectedTarget -eq "Quest3") {
            $apkToInstall = $Quest3ApkPath
        }
        else {
            if ($dev.QuestTier -eq "Quest2") {
                $apkToInstall = $Quest2ApkPath
            }
            elseif ($dev.QuestTier -eq "Quest3") {
                $apkToInstall = $Quest3ApkPath
            }
            else {
                Write-WarnLine ("Device {0} ('{1}') did not match Quest 2 or Quest 3/3S; defaulting to Quest 3 APK." -f $dev.Serial, $dev.Model)
                $apkToInstall = $Quest3ApkPath
            }
        }

        if ([string]::IsNullOrWhiteSpace($apkToInstall) -or -not (Test-Path -LiteralPath $apkToInstall)) {
            Write-ErrLine ("No built APK available to install for device {0}." -f $dev.Serial)
            Stop-Build -Message ("No built APK available to install for device {0}." -f $dev.Serial) -ExitCode 1
        }

        Write-Info ("Installing {0} onto {1}..." -f (Split-Path -Leaf $apkToInstall), $dev.Serial)
        $installCode = Invoke-NativeStreaming -FilePath $adbPath -Arguments @("-s", $dev.Serial, "install", "-r", $apkToInstall)
        if ($installCode -ne 0) {
            Write-ErrLine ("'adb -s {0} install -r' failed with exit code {1}." -f $dev.Serial, $installCode)
            Stop-Build -Message ("'adb -s {0} install -r' failed with exit code {1}." -f $dev.Serial, $installCode) -ExitCode $installCode
        }

        Write-Ok ("Installed {0} on {1}." -f (Split-Path -Leaf $apkToInstall), $dev.Serial)
    }

    Write-Host ""
    Write-Host "Launch command on connected headset:" -ForegroundColor Cyan
    Write-Host ("    adb shell am start -n {0}/{1}" -f $PackageId, $MainActivity) -ForegroundColor White
    if (@($devices).Count -gt 1) {
        foreach ($dev in @($devices)) {
            Write-Host ("    adb -s {0} shell am start -n {1}/{2}" -f $dev.Serial, $PackageId, $MainActivity) -ForegroundColor Gray
        }
    }
}

# --- Main Execution ---

$RepoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$UnityProjectPath = Join-Path $RepoRoot "xr\unity-openbridge-mr"
$BuildDir = Join-Path $UnityProjectPath "build"
$Quest2ApkExpected = Join-Path $BuildDir "OpenBridgeSpatialMR-Quest2.apk"
$Quest3ApkExpected = Join-Path $BuildDir "OpenBridgeSpatialMR-Quest3.apk"

if (-not (Test-Path -LiteralPath $UnityProjectPath)) {
    Write-ErrLine ("Unity project folder not found: {0}" -f $UnityProjectPath)
    Stop-Build -Message ("Unity project folder not found: {0}" -f $UnityProjectPath) -ExitCode 1
}

$UnityCliPath = Resolve-UnityCli
$ResolvedUnityExe = Resolve-UnityEditorExe -RequestedPath $UnityExe

if ([string]::IsNullOrWhiteSpace($ResolvedUnityExe) -and [string]::IsNullOrWhiteSpace($UnityCliPath)) {
    Write-ErrLine "Could not find Unity 6000.6.5f1 Editor or Unity CLI."
    Write-ErrLine "Checked:"
    Write-ErrLine "  - F:\Unity\Editors\6000.6.5f1\Editor\Unity.exe"
    Write-ErrLine "  - C:\Program Files\Unity\Hub\Editor\6000.6.5f1\Editor\Unity.exe"
    Write-ErrLine "  - %LOCALAPPDATA%\Unity\bin\unity.exe"
    Write-ErrLine "Pass -UnityExe <path> to specify your Unity.exe explicitly."
    Stop-Build -Message "Could not find Unity 6000.6.5f1 Editor or Unity CLI." -ExitCode 1
}

Write-Step "OpenBridge Spatial MR - Quest APK Build Pipeline"
Write-Info ("RepoRoot  : {0}" -f $RepoRoot)
Write-Info ("Target    : {0}" -f $Target)
if (-not [string]::IsNullOrWhiteSpace($ResolvedUnityExe)) {
    Write-Info ("UnityExe  : {0}" -f $ResolvedUnityExe)
}
if (-not [string]::IsNullOrWhiteSpace($UnityCliPath)) {
    Write-Info ("UnityCLI  : {0}" -f $UnityCliPath)
}

if (-not $SkipAuthCheck) {
    Ensure-UnityAuthAndLicense -UnityCliPath $UnityCliPath
}
else {
    Write-WarnLine "Skipping Unity authentication and license checks (-SkipAuthCheck)."
}

$BuiltQuest2Apk = ""
$BuiltQuest3Apk = ""

if ($Target -in @("Both", "Quest2")) {
    $BuiltQuest2Apk = Invoke-UnityApkBuild `
        -Label "Quest2" `
        -ExecuteMethod $Quest2Method `
        -ExpectedApkPath $Quest2ApkExpected `
        -ProjectPath $UnityProjectPath `
        -UnityExePath $ResolvedUnityExe `
        -UnityCliPath $UnityCliPath
}

if ($Target -in @("Both", "Quest3")) {
    $BuiltQuest3Apk = Invoke-UnityApkBuild `
        -Label "Quest3" `
        -ExecuteMethod $Quest3Method `
        -ExpectedApkPath $Quest3ApkExpected `
        -ProjectPath $UnityProjectPath `
        -UnityExePath $ResolvedUnityExe `
        -UnityCliPath $UnityCliPath
}

if ($Target -in @("Both", "Quest2")) {
    if ([string]::IsNullOrWhiteSpace($BuiltQuest2Apk) -or -not (Test-Path -LiteralPath $BuiltQuest2Apk) -or ((Get-Item -LiteralPath $BuiltQuest2Apk).Length -le 0)) {
        Stop-Build -Message ("Quest2 target requested, but output APK is missing or empty: {0}" -f $Quest2ApkExpected) -ExitCode 1
    }
}

if ($Target -in @("Both", "Quest3")) {
    if ([string]::IsNullOrWhiteSpace($BuiltQuest3Apk) -or -not (Test-Path -LiteralPath $BuiltQuest3Apk) -or ((Get-Item -LiteralPath $BuiltQuest3Apk).Length -le 0)) {
        Stop-Build -Message ("Quest3 target requested, but output APK is missing or empty: {0}" -f $Quest3ApkExpected) -ExitCode 1
    }
}

if ($InstallAdb) {
    Install-ApksViaAdb `
        -SelectedTarget $Target `
        -Quest2ApkPath $BuiltQuest2Apk `
        -Quest3ApkPath $BuiltQuest3Apk `
        -UnityExePath $ResolvedUnityExe
}

Write-Step "Build pipeline completed successfully"
if (-not [string]::IsNullOrWhiteSpace($BuiltQuest2Apk)) {
    Write-Ok ("Quest 2 APK : {0}" -f $BuiltQuest2Apk)
}
if (-not [string]::IsNullOrWhiteSpace($BuiltQuest3Apk)) {
    Write-Ok ("Quest 3 APK : {0}" -f $BuiltQuest3Apk)
}

$global:LASTEXITCODE = 0
exit 0
