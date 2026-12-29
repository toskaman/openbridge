#Requires -Version 5.1
[CmdletBinding()]
param(
    [string]$ReportPath = "$env:PUBLIC\w6_drivers_22h2_log.json",
    [string]$BridgeClientDir = '',
    [switch]$SkipFeatureUpdate
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
[System.Net.ServicePointManager]::SecurityProtocol = [System.Net.ServicePointManager]::SecurityProtocol -bor [System.Net.SecurityProtocolType]::Tls12

$startedUtc = (Get-Date).ToUniversalTime()
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$tempDir = 'C:\Temp\Drivers_N3450'
$driverReboot = $false
$wuReboot = $false

function Get-Prop {
    param($Obj, [string]$Name)
    if ($null -ne $Obj -and @($Obj.PSObject.Properties.Match($Name)).Count -gt 0) { return $Obj.$Name }
    return $null
}

function Format-HResult {
    param($Code)
    if ($null -eq $Code) { return $null }
    try { return ('0x{0:X8}' -f ([int]$Code)) } catch { return [string]$Code }
}

function Get-WuResultName {
    param([int]$Code)
    switch ($Code) {
        0 { 'NotStarted' } 1 { 'InProgress' } 2 { 'Succeeded' }
        3 { 'SucceededWithErrors' } 4 { 'Failed' } 5 { 'Aborted' } default { "Unknown($Code)" }
    }
}

function Invoke-Proc {
    param([string]$FilePath, [string]$Arguments, [int]$TimeoutSec = 300, [switch]$CaptureOutput)
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $FilePath; $psi.Arguments = $Arguments
        $psi.UseShellExecute = $false; $psi.CreateNoWindow = $true
        $psi.RedirectStandardOutput = [bool]$CaptureOutput; $psi.RedirectStandardError = [bool]$CaptureOutput
        $p = New-Object System.Diagnostics.Process; $p.StartInfo = $psi
        [void]$p.Start()
        $outT = if ($CaptureOutput) { $p.StandardOutput.ReadToEndAsync() } else { $null }
        $errT = if ($CaptureOutput) { $p.StandardError.ReadToEndAsync() } else { $null }
        if (-not $p.WaitForExit($TimeoutSec * 1000)) {
            try { $p.Kill() } catch {}
            return [ordered]@{ exit_code = -2; timed_out = $true; stdout = ''; stderr = "Timeout after ${TimeoutSec}s" }
        }
        $p.WaitForExit()
        return [ordered]@{
            exit_code = $p.ExitCode; timed_out = $false
            stdout    = if ($null -ne $outT) { ($outT.Result -replace '[\r\n]+$', '') } else { '' }
            stderr    = if ($null -ne $errT) { ($errT.Result -replace '[\r\n]+$', '') } else { '' }
        }
    } catch {
        return [ordered]@{ exit_code = -1; timed_out = $false; stdout = ''; stderr = $_.Exception.Message }
    }
}

function Save-File {
    param([string]$Url, [string]$DestPath, [string]$Referer = '')
    $dir = Split-Path -Parent $DestPath
    if ($dir -and -not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    $wc = New-Object System.Net.WebClient
    try {
        $wc.Headers.Add('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
        if ($Referer) { $wc.Headers.Add('Referer', $Referer) }
        $wc.DownloadFile($Url, $DestPath)
    } finally { $wc.Dispose() }
}

function Get-SmBusState {
    $rows = @()
    try {
        foreach ($d in @(Get-CimInstance -ClassName Win32_PnPEntity -ErrorAction Stop | Where-Object { $_.DeviceID -like 'PCI\VEN_8086&DEV_5AD4*' })) {
            $ec = Get-Prop $d 'ConfigManagerErrorCode'
            $rows += [ordered]@{
                name = [string](Get-Prop $d 'Name'); device_id = [string](Get-Prop $d 'DeviceID')
                status = [string](Get-Prop $d 'Status'); error_code = $ec; ok = ($null -ne $ec -and [int]$ec -eq 0)
            }
        }
    } catch {}
    return $rows
}

function Get-GpuState {
    $rows = @()
    try {
        foreach ($g in @(Get-CimInstance -ClassName Win32_VideoController -ErrorAction Stop)) {
            $dd = Get-Prop $g 'DriverDate'
            $rows += [ordered]@{
                name = [string](Get-Prop $g 'Name'); pnp_device_id = [string](Get-Prop $g 'PNPDeviceID')
                status = [string](Get-Prop $g 'Status'); driver_version = [string](Get-Prop $g 'DriverVersion')
                driver_date = if ($null -ne $dd) { ([datetime]$dd).ToString('yyyy-MM-dd') } else { $null }
            }
        }
    } catch {}
    return $rows
}

function Get-DriverSnapshot {
    $pnp = @()
    $drv = @()
    try { $pnp = @(Get-CimInstance -ClassName Win32_PnPEntity -ErrorAction Stop) } catch {}
    try { $drv = @(Get-CimInstance -ClassName Win32_PnPSignedDriver -ErrorAction Stop) } catch {}
    return [ordered]@{ pnp = $pnp; signed = $drv }
}

function Test-VersionLessThan {
    param([string]$Current, [version]$Target)
    if ([string]::IsNullOrWhiteSpace($Current)) { return $true }
    try { return ([version]$Current -lt $Target) } catch { return $true }
}

function Get-MatchedDeviceState {
    param($Snapshot, [scriptblock]$EntityFilter, [string]$TargetVersion)
    $targetVerObj = [version]$TargetVersion
    $matchedPnp = @($Snapshot.pnp | Where-Object $EntityFilter)
    $signedById = @{}
    foreach ($sd in @($Snapshot.signed)) {
        $did = [string](Get-Prop $sd 'DeviceID')
        if ($did -and -not $signedById.ContainsKey($did)) { $signedById[$did] = $sd }
    }
    $rows = @()
    $needsUpdate = $false
    $versions = @()
    foreach ($d in $matchedPnp) {
        $did = [string](Get-Prop $d 'DeviceID')
        $ec = Get-Prop $d 'ConfigManagerErrorCode'
        $ok = ($null -ne $ec -and [int]$ec -eq 0)
        $sd = if ($did -and $signedById.ContainsKey($did)) { $signedById[$did] } else { $null }
        $ver = if ($null -ne $sd) { [string](Get-Prop $sd 'DriverVersion') } else { '' }
        $prov = if ($null -ne $sd) { [string](Get-Prop $sd 'DriverProviderName') } else { '' }
        if ($ver) { $versions += $ver }
        if (-not $ok -or (Test-VersionLessThan -Current $ver -Target $targetVerObj)) { $needsUpdate = $true }
        $rows += [ordered]@{
            name            = [string](Get-Prop $d 'Name')
            device_id       = $did
            error_code      = $ec
            ok              = $ok
            driver_version  = if ($ver) { $ver } else { $null }
            driver_provider = if ($prov) { $prov } else { $null }
        }
    }
    return [ordered]@{
        found        = (@($matchedPnp).Count -gt 0)
        needs_update = $needsUpdate
        versions     = @($versions | Select-Object -Unique)
        devices      = @($rows)
    }
}

function Install-CatalogCabDriver {
    param(
        [string]$Id,
        [string]$DisplayName,
        [string]$Url,
        [string]$ExpectedSha256,
        [string]$TargetVersion,
        [string]$TempRoot,
        [bool]$DeviceFound,
        [bool]$NeedsUpdate,
        [string[]]$DetectedVersions = @(),
        [string[]]$IncludeInfs = @(),
        [string[]]$ExcludeInfs = @()
    )
    $expectedUpper = $ExpectedSha256.ToUpperInvariant()
    $res = [ordered]@{
        id                = $Id
        name              = $DisplayName
        url               = $Url
        target_version    = $TargetVersion
        expected_sha256   = $expectedUpper
        detected_versions = @($DetectedVersions)
        status            = 'already_up_to_date'
        sha256_ok         = $null
        reboot_required   = $false
        inf_results       = @()
        error             = $null
    }
    if (-not $DeviceFound) {
        $res.status = 'device_not_found'
        return $res
    }
    if (-not $NeedsUpdate) {
        return $res
    }
    $cabPath = Join-Path $TempRoot ($Id + '.cab')
    $extractDir = Join-Path $TempRoot ($Id + '_extract')
    try {
        $hasValidCab = (Test-Path -LiteralPath $cabPath) -and ((Get-FileHash -LiteralPath $cabPath -Algorithm SHA256 -ErrorAction Stop).Hash.ToUpperInvariant() -eq $expectedUpper)
        if (-not $hasValidCab) { Save-File -Url $Url -DestPath $cabPath }
        $actualSha = (Get-FileHash -LiteralPath $cabPath -Algorithm SHA256 -ErrorAction Stop).Hash.ToUpperInvariant()
        $res.sha256_ok = ($actualSha -eq $expectedUpper)
        if (-not $res.sha256_ok) {
            $res.status = 'sha256_mismatch'
            $res.error = "Actual=$actualSha"
            return $res
        }
        if (Test-Path -LiteralPath $extractDir) { Remove-Item -LiteralPath $extractDir -Recurse -Force -ErrorAction Stop }
        New-Item -ItemType Directory -Path $extractDir -Force | Out-Null
        $exp = Invoke-Proc -FilePath 'expand.exe' -Arguments ('-F:* "{0}" "{1}"' -f $cabPath, $extractDir) -TimeoutSec 300 -CaptureOutput
        if ($exp.timed_out -or $exp.exit_code -ne 0) {
            $res.status = 'extract_failed'
            $res.error = if ($exp.stderr) { $exp.stderr } else { "expand ExitCode=$($exp.exit_code)" }
            return $res
        }
        $allInfs = @(Get-ChildItem -LiteralPath $extractDir -Recurse -File -Filter '*.inf' -ErrorAction SilentlyContinue | Sort-Object FullName)
        $selectedInfs = @()
        if (@($IncludeInfs).Count -gt 0) {
            foreach ($wanted in $IncludeInfs) {
                $matchedInfs = @($allInfs | Where-Object { $_.Name.Equals($wanted, [System.StringComparison]::OrdinalIgnoreCase) })
                foreach ($m in $matchedInfs) { $selectedInfs += $m }
            }
        } else {
            foreach ($m in $allInfs) {
                $isExcluded = $false
                foreach ($ex in @($ExcludeInfs)) {
                    if ($m.Name.Equals($ex, [System.StringComparison]::OrdinalIgnoreCase)) { $isExcluded = $true; break }
                }
                if (-not $isExcluded) { $selectedInfs += $m }
            }
        }
        if (@($selectedInfs).Count -eq 0) {
            $res.status = 'no_matching_inf'
            $res.error = 'No matching INF found after CAB extraction'
            return $res
        }
        $infResults = @()
        $okCount = 0
        $failCount = 0
        foreach ($inf in $selectedInfs) {
            $r = Invoke-Proc -FilePath 'pnputil.exe' -Arguments ('/add-driver "{0}" /install' -f $inf.FullName) -TimeoutSec 300 -CaptureOutput
            $infReboot = ($r.exit_code -eq 3010 -or $r.exit_code -eq 1641)
            $infOk = (-not $r.timed_out) -and ($r.exit_code -eq 0 -or $r.exit_code -eq 259 -or $infReboot)
            if ($infReboot) { $res.reboot_required = $true }
            if ($infOk) { $okCount++ } else { $failCount++ }
            $infResults += [ordered]@{
                inf             = $inf.Name
                exit_code       = $r.exit_code
                timed_out       = [bool]$r.timed_out
                ok              = $infOk
                reboot_required = $infReboot
            }
        }
        $res.inf_results = @($infResults)
        if ($failCount -eq 0) {
            $res.status = 'installed'
        } elseif ($okCount -gt 0) {
            $res.status = 'installed_with_warnings'
            $res.error = "$failCount/$(@($selectedInfs).Count) INF(s) returned non-zero"
        } else {
            $res.status = 'installer_nonzero_nonblocking'
            $res.error = "All $(@($selectedInfs).Count) INF(s) failed"
        }
    } catch {
        $res.status = 'error_nonblocking'
        $res.error = $_.Exception.Message
    } finally {
        if (Test-Path -LiteralPath $extractDir) {
            try { Remove-Item -LiteralPath $extractDir -Recurse -Force -ErrorAction SilentlyContinue } catch {}
        }
    }
    return $res
}

function Get-UpdateInfo {
    param($Update)
    $kbs = @()
    try { for ($k = 0; $k -lt $Update.KBArticleIDs.Count; $k++) { $kbs += ('KB' + $Update.KBArticleIDs.Item($k)) } } catch {}
    $sizeMb = 0.0; try { $sizeMb = [math]::Round(([double]$Update.MaxDownloadSize / 1MB), 2) } catch {}
    $rebEst = $false; try { $rebEst = [bool]$Update.InstallationBehavior.RebootBehavior } catch {}
    return [ordered]@{
        title = [string]$Update.Title; update_id = [string]$Update.Identity.UpdateID
        kbs = @($kbs); max_download_mb = $sizeMb; is_downloaded = [bool]$Update.IsDownloaded; reboot_est = $rebEst
    }
}

function Invoke-WuBatch {
    param($Session, [object[]]$Updates, [string]$Label)
    $res = [ordered]@{
        label = $Label; found_count = @($Updates).Count; status = 'none'
        download_result = $null; install_result = $null; reboot_required = $false; items = @(); error = $null
    }
    if (@($Updates).Count -eq 0) { return $res }
    $installer = $Session.CreateUpdateInstaller()
    if ($installer.IsBusy) {
        $res.status = 'deferred_installer_busy'; $res.items = @($Updates | ForEach-Object { Get-UpdateInfo $_ }); return $res
    }
    if ($installer.RebootRequiredBeforeInstallation) {
        $res.status = 'deferred_reboot_required'; $res.reboot_required = $true; $res.items = @($Updates | ForEach-Object { Get-UpdateInfo $_ }); return $res
    }
    $toDl = New-Object -ComObject 'Microsoft.Update.UpdateColl'
    foreach ($u in $Updates) {
        try { if (-not $u.EulaAccepted) { $u.AcceptEula() } } catch {}
        if (-not $u.IsDownloaded) { [void]$toDl.Add($u) }
    }
    if ($toDl.Count -gt 0) {
        try {
            $dl = $Session.CreateUpdateDownloader(); $dl.Updates = $toDl; $dlR = $dl.Download()
            $res.download_result = [ordered]@{ result_code = Get-WuResultName ([int]$dlR.ResultCode); hresult = Format-HResult $dlR.HResult }
        } catch {
            $res.status = 'download_exception'; $res.error = $_.Exception.Message; $res.items = @($Updates | ForEach-Object { Get-UpdateInfo $_ }); return $res
        }
    } else {
        $res.download_result = [ordered]@{ result_code = 'AlreadyDownloaded'; hresult = '0x00000000' }
    }
    $toInst = New-Object -ComObject 'Microsoft.Update.UpdateColl'
    foreach ($u in $Updates) { if ($u.IsDownloaded) { [void]$toInst.Add($u) } }
    if ($toInst.Count -eq 0) {
        $res.status = 'nothing_downloaded'; $res.items = @($Updates | ForEach-Object { Get-UpdateInfo $_ }); return $res
    }
    try {
        $installer.ForceQuiet = $true; $installer.Updates = $toInst; $instR = $installer.Install()
        $res.status = Get-WuResultName ([int]$instR.ResultCode); $res.reboot_required = [bool]$instR.RebootRequired
        $res.install_result = [ordered]@{ result_code = $res.status; hresult = Format-HResult $instR.HResult; reboot_required = $res.reboot_required }
        $items = @()
        for ($i = 0; $i -lt $toInst.Count; $i++) {
            $info = Get-UpdateInfo ($toInst.Item($i)); $ur = $instR.GetUpdateResult($i)
            $info.install_result = Get-WuResultName ([int]$ur.ResultCode); $info.install_hresult = Format-HResult $ur.HResult; $info.reboot_required = [bool]$ur.RebootRequired
            $items += $info
        }
        $res.items = @($items)
    } catch {
        $res.status = 'install_exception'; $res.error = ('{0} (HResult={1})' -f $_.Exception.Message, (Format-HResult $_.Exception.HResult))
        $res.items = @($Updates | ForEach-Object { Get-UpdateInfo $_ })
    }
    return $res
}

# 1. Garantie anti-veille (sans modifier monitor-timeout) + autostart BridgeClientLAN_Boot
$powerRes = [ordered]@{
    standby_ac   = Invoke-Proc 'powercfg.exe' '/change standby-timeout-ac 0' 30 -CaptureOutput
    standby_dc   = Invoke-Proc 'powercfg.exe' '/change standby-timeout-dc 0' 30 -CaptureOutput
    hibernate_ac = Invoke-Proc 'powercfg.exe' '/change hibernate-timeout-ac 0' 30 -CaptureOutput
    hibernate_dc = Invoke-Proc 'powercfg.exe' '/change hibernate-timeout-dc 0' 30 -CaptureOutput
}
$bridgeDir = $BridgeClientDir
if (-not $bridgeDir) {
    # Run by a user: that user's Desktop. Run as SYSTEM: the only profile that has the folder, never a guess.
    $candidates = @("$env:USERPROFILE\Desktop\BridgeClient-LAN") + @(Get-ChildItem -Path "$env:SystemDrive\Users\*\Desktop\BridgeClient-LAN" -Directory -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName })
    if (-not (Test-Path -LiteralPath $candidates[0]) -and $candidates.Count -eq 2) { $bridgeDir = $candidates[1] } else { $bridgeDir = $candidates[0] }
}
$bridgeExe = Join-Path $bridgeDir 'agent_x64.exe'
$bridgeRes = [ordered]@{ task_name = 'BridgeClientLAN_Boot'; exe_exists = (Test-Path -LiteralPath $bridgeExe); status = 'skipped_missing_exe'; verified = $false; error = $null }
if ($bridgeRes.exe_exists) {
    try {
        $act = New-ScheduledTaskAction -Execute $bridgeExe -Argument '--require-sealed' -WorkingDirectory $bridgeDir
        $trg = New-ScheduledTaskTrigger -AtStartup; $trg.Delay = 'PT15S'
        $prn = New-ScheduledTaskPrincipal -UserId 'NT AUTHORITY\SYSTEM' -LogonType ServiceAccount -RunLevel Highest
        $set = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
        Register-ScheduledTask -TaskName 'BridgeClientLAN_Boot' -Action $act -Trigger $trg -Principal $prn -Settings $set -Force | Out-Null
        $t = Get-ScheduledTask -TaskName 'BridgeClientLAN_Boot' -ErrorAction Stop
        $bridgeRes.status = 'registered'; $bridgeRes.verified = ($null -ne $t -and [string]$t.State -ne 'Disabled')
    } catch { $bridgeRes.status = 'error'; $bridgeRes.error = $_.Exception.Message }
}

# 2. Pilote Chipset Intel (SetupChipset.exe 10.1.20658.8883, -overall pour apollolakesystem.inf 10.1.1.38 -> 10.1.17.4) + SHA256
$expectedChipSha = 'F20B9F97E9A81E613D4D529AAD5D3948F5E449998CD118C6DEF4037CA6536446'
$targetChipInfVer = [version]'10.1.17.4'
$snapBefore = Get-DriverSnapshot
$smBefore = @(Get-SmBusState)
$smSignedBefore = @($snapBefore.signed | Where-Object { [string](Get-Prop $_ 'DeviceID') -like 'PCI\VEN_8086&DEV_5AD4*' })
$smVersBefore = @($smSignedBefore | ForEach-Object { [string](Get-Prop $_ 'DriverVersion') } | Where-Object { $_ } | Select-Object -Unique)
$apLegacyBefore = @($snapBefore.signed | Where-Object {
    [string](Get-Prop $_ 'DeviceID') -like 'PCI\VEN_8086&DEV_5A*' -and
    [string](Get-Prop $_ 'DriverProviderName') -like '*Intel*' -and
    [string](Get-Prop $_ 'DriverVersion') -eq '10.1.1.38'
})
$chipsetRes = [ordered]@{
    url                = 'https://downloadmirror.intel.com/925343/SetupChipset.exe'
    target_version     = '10.1.20658.8883'
    target_inf         = 'apollolakesystem.inf'
    target_inf_version = $targetChipInfVer.ToString()
    arguments          = '-overall -s -norestart'
    detected_versions  = @($smVersBefore)
    status             = 'already_up_to_date'
    sha256_ok          = $null
    exit_code          = $null
    error              = $null
}
$needChipset = $false
if (@($smBefore).Count -eq 0) {
    $chipsetRes.status = 'device_not_found'
} else {
    if (@($smBefore | Where-Object { -not $_.ok }).Count -gt 0 -or @($apLegacyBefore).Count -gt 0 -or @($smVersBefore).Count -eq 0) {
        $needChipset = $true
    } else {
        foreach ($v in $smVersBefore) {
            if (Test-VersionLessThan -Current $v -Target $targetChipInfVer) { $needChipset = $true; break }
        }
    }
}
if ($needChipset) {
    $chipExe = Join-Path $tempDir 'SetupChipset.exe'
    try {
        $hasValidChip = (Test-Path -LiteralPath $chipExe) -and ((Get-FileHash -LiteralPath $chipExe -Algorithm SHA256 -ErrorAction Stop).Hash.ToUpperInvariant() -eq $expectedChipSha)
        if (-not $hasValidChip) { Save-File -Url $chipsetRes.url -DestPath $chipExe -Referer 'https://www.intel.com/' }
        $actualChipSha = (Get-FileHash -LiteralPath $chipExe -Algorithm SHA256 -ErrorAction Stop).Hash.ToUpperInvariant()
        $chipsetRes.sha256_ok = ($actualChipSha -eq $expectedChipSha)
        if (-not $chipsetRes.sha256_ok) {
            $chipsetRes.status = 'sha256_mismatch'; $chipsetRes.error = "Actual=$actualChipSha"
        } else {
            $r = Invoke-Proc -FilePath $chipExe -Arguments '-overall -s -norestart' -TimeoutSec 300
            $chipsetRes.exit_code = $r.exit_code
            if ($r.timed_out) { $chipsetRes.status = 'timed_out'; $chipsetRes.error = $r.stderr }
            elseif ($r.exit_code -eq 0 -or $r.exit_code -eq 3010) {
                $chipsetRes.status = 'installed'
                if ($r.exit_code -eq 3010) { $driverReboot = $true }
            } else { $chipsetRes.status = 'installer_nonzero'; $chipsetRes.error = if ($r.stderr) { $r.stderr } else { "ExitCode=$($r.exit_code)" } }
        }
    } catch { $chipsetRes.status = 'error'; $chipsetRes.error = $_.Exception.Message }
}

# 3. Pilotes CAB officiels Microsoft Update Catalog W10 x64 (verifies SHA-256)
$catalogDrivers = [ordered]@{}

# 3a. GPU Intel HD Graphics 500 (31.0.101.2145)
$targetGpuVer = [version]'31.0.101.2145'
$intelGpus = @(Get-GpuState | Where-Object { $_.name -match 'Intel.*Graphics' -or $_.pnp_device_id -like 'PCI\VEN_8086*' })
$gpuVersBefore = @($intelGpus | ForEach-Object { [string]$_.driver_version } | Where-Object { $_ } | Select-Object -Unique)
$needGpu = $false
foreach ($g in $intelGpus) {
    if (Test-VersionLessThan -Current ([string]$g.driver_version) -Target $targetGpuVer) { $needGpu = $true }
}
$gpuRes = Install-CatalogCabDriver `
    -Id 'intel_hd500_gpu' `
    -DisplayName 'Intel HD Graphics 500' `
    -Url 'https://catalog.s.download.windowsupdate.com/c/msdownload/update/driver/drvs/2026/12/2b5ca6f1-89f4-4202-a9b6-c40f474d1025_c2b01130e08b9080181296a7b0d49c9c63327a4f.cab' `
    -ExpectedSha256 'f7c6741b21b38b9b2b032832995bf2abff3d118be38274e7732f25d5ad3437b4' `
    -TargetVersion '31.0.101.2145' `
    -TempRoot $tempDir `
    -DeviceFound (@($intelGpus).Count -gt 0) `
    -NeedsUpdate $needGpu `
    -DetectedVersions $gpuVersBefore `
    -IncludeInfs @('cui_dch.inf', 'HdBusExt.inf', 'igcc_dch.inf', 'iigd_dch.inf', 'MSHdaDac.inf')
if ($gpuRes.reboot_required) { $driverReboot = $true }
$catalogDrivers['intel_hd500_gpu'] = $gpuRes

# 3b. Realtek PCIe GbE (10.79.50.1003)
$rtkState = Get-MatchedDeviceState -Snapshot $snapBefore -TargetVersion '10.79.50.1003' -EntityFilter {
    $did = [string](Get-Prop $_ 'DeviceID')
    $nm  = [string](Get-Prop $_ 'Name')
    ($did -like 'PCI\VEN_10EC&DEV_816*') -or ($did -like 'PCI\VEN_10EC&DEV_8125*') -or (($did -like 'PCI\VEN_10EC*') -and ($nm -match 'GbE|Ethernet|PCIe.*Family Controller'))
}
$rtkRes = Install-CatalogCabDriver `
    -Id 'realtek_pcie_gbe' `
    -DisplayName 'Realtek PCIe GbE' `
    -Url 'https://catalog.s.download.windowsupdate.com/d/msdownload/update/driver/drvs/2026/01/16270d4d-ca9d-4fb6-a0f4-e4354f3f98bb_63e362b5d90631a42779ff2986cd9e92eb2dc96f.cab' `
    -ExpectedSha256 'e6cb34f14ff3365036f2ad2e1d26bb03a986a00d41c868d3a78853230e7dbd6f' `
    -TargetVersion '10.79.50.1003' `
    -TempRoot $tempDir `
    -DeviceFound ([bool]$rtkState.found) `
    -NeedsUpdate ([bool]$rtkState.needs_update) `
    -DetectedVersions @($rtkState.versions)
if ($rtkRes.reboot_required) { $driverReboot = $true }
$catalogDrivers['realtek_pcie_gbe'] = $rtkRes

# 3c. Intel DPTF (8.7.10802.26924)
$dptfState = Get-MatchedDeviceState -Snapshot $snapBefore -TargetVersion '8.7.10802.26924' -EntityFilter {
    $did = [string](Get-Prop $_ 'DeviceID')
    $nm  = [string](Get-Prop $_ 'Name')
    ($did -notlike 'SWD\*') -and (
        ($did -like 'PCI\VEN_8086&DEV_5A8C*') -or
        ($did -like 'ACPI\INT3400*') -or
        ($did -like 'ACPI\INT3403*') -or
        ($did -like 'ACPI\INT3406*') -or
        ($nm -like '*Dynamic Platform and Thermal Framework*')
    )
}
$dptfRes = Install-CatalogCabDriver `
    -Id 'intel_dptf' `
    -DisplayName 'Intel DPTF' `
    -Url 'https://catalog.s.download.windowsupdate.com/d/msdownload/update/driver/drvs/2022/07/0f500713-d36b-41e2-b9f0-85b56150532f_95f94116ea27c6994603bcce31eef0e314da9c16.cab' `
    -ExpectedSha256 'c77fcd7f6f4fc4c68d7ef34ca045bb685ce9fa34565dda4228fd57f192d0c53d' `
    -TargetVersion '8.7.10802.26924' `
    -TempRoot $tempDir `
    -DeviceFound ([bool]$dptfState.found) `
    -NeedsUpdate ([bool]$dptfState.needs_update) `
    -DetectedVersions @($dptfState.versions)
if ($dptfRes.reboot_required) { $driverReboot = $true }
$catalogDrivers['intel_dptf'] = $dptfRes

# 3d. Everest Audio ES8336 (1.2.9.2, exclusion ESAuDriver-Emdoor.inf)
$esState = Get-MatchedDeviceState -Snapshot $snapBefore -TargetVersion '1.2.9.2' -EntityFilter {
    $did = [string](Get-Prop $_ 'DeviceID')
    $nm  = [string](Get-Prop $_ 'Name')
    ($did -notlike 'SWD\*') -and (($did -like '*ESSX8336*') -or ($nm -match 'ES8336|ESSX8336|Everest'))
}
$esRes = Install-CatalogCabDriver `
    -Id 'everest_es8336_audio' `
    -DisplayName 'Everest Audio ES8336' `
    -Url 'https://catalog.s.download.windowsupdate.com/d/msdownload/update/driver/drvs/2024/09/600960f6-c93a-4511-beb6-0ed436e042d8_b90d538f891c641ec2867e0a51f27e0c638a2b99.cab' `
    -ExpectedSha256 'e16924252d048f92289c07da5d18365791d5726cf6865adf1b003bddb1cf2954' `
    -TargetVersion '1.2.9.2' `
    -TempRoot $tempDir `
    -DeviceFound ([bool]$esState.found) `
    -NeedsUpdate ([bool]$esState.needs_update) `
    -DetectedVersions @($esState.versions) `
    -ExcludeInfs @('ESAuDriver-Emdoor.inf')
if ($esRes.reboot_required) { $driverReboot = $true }
$catalogDrivers['everest_es8336_audio'] = $esRes

# 3e. Intel TXEI (1725.4.0.1191)
$txeiState = Get-MatchedDeviceState -Snapshot $snapBefore -TargetVersion '1725.4.0.1191' -EntityFilter {
    $did = [string](Get-Prop $_ 'DeviceID')
    $nm  = [string](Get-Prop $_ 'Name')
    ($did -like 'PCI\VEN_8086&DEV_5A9A*') -or
    ($did -like 'PCI\VEN_8086&DEV_5A9C*') -or
    ($did -like 'PCI\VEN_8086&DEV_5A9E*') -or
    (($did -like 'PCI\VEN_8086*') -and ($nm -like '*Trusted Execution Engine*'))
}
$txeiRes = Install-CatalogCabDriver `
    -Id 'intel_txei' `
    -DisplayName 'Intel TXEI' `
    -Url 'https://catalog.s.download.windowsupdate.com/d/msdownload/update/driver/drvs/2018/05/txei_4601086888f727d9daf2f0dbafe69afe4df1919a.cab' `
    -ExpectedSha256 '1d6888cd67cf5844130831550fedb4494ca9a9a702c76b6d047e2bb7dc3310e3' `
    -TargetVersion '1725.4.0.1191' `
    -TempRoot $tempDir `
    -DeviceFound ([bool]$txeiState.found) `
    -NeedsUpdate ([bool]$txeiState.needs_update) `
    -DetectedVersions @($txeiState.versions)
if ($txeiRes.reboot_required) { $driverReboot = $true }
$catalogDrivers['intel_txei'] = $txeiRes

# Nettoyage precoce de C:\Temp\Drivers_N3450 (libere l'espace disque avant WU 22H2)
$cleanupRes = [ordered]@{ path = $tempDir; removed = $false; error = $null }
try {
    if (Test-Path -LiteralPath $tempDir) { Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction Stop }
    $cleanupRes.removed = -not (Test-Path -LiteralPath $tempDir)
} catch { $cleanupRes.error = $_.Exception.Message }

# 4. Windows Update Pass 2 + Feature Update 22H2 (controle espace libre reel >= 20 GB)
$freeGb = 0.0
try {
    $dC = Get-CimInstance -ClassName Win32_LogicalDisk -Filter "DeviceID='C:'" -ErrorAction Stop
    if ($null -ne $dC -and $null -ne $dC.FreeSpace) { $freeGb = [math]::Round(([double]$dC.FreeSpace / 1GB), 2) }
} catch {}
$wuDrivers = [ordered]@{ label = 'drivers'; status = 'not_run'; found_count = 0; reboot_required = $false; items = @(); error = $null }
$wuSoftware = [ordered]@{ free_gb_c = $freeGb; skip_feature_update = [bool]$SkipFeatureUpdate; regular = $null; feature_update_22h2 = $null; skipped = @(); error = $null }
try {
    $wuSvc = Get-Service -Name 'wuauserv' -ErrorAction SilentlyContinue
    if ($null -ne $wuSvc -and $wuSvc.Status -ne 'Running') { Start-Service -Name 'wuauserv' -ErrorAction SilentlyContinue }
    $session = New-Object -ComObject 'Microsoft.Update.Session'
    $session.ClientApplicationID = 'OpenBridge-W6-Drivers-22H2'
    $searcher = $session.CreateUpdateSearcher(); $searcher.Online = $true

    $drvSearch = $searcher.Search("IsInstalled=0 and IsHidden=0 and Type='Driver'")
    $drvList = @(); for ($i = 0; $i -lt $drvSearch.Updates.Count; $i++) { $drvList += $drvSearch.Updates.Item($i) }
    $wuDrivers = Invoke-WuBatch -Session $session -Updates $drvList -Label 'drivers'
    if ($wuDrivers.reboot_required) { $wuReboot = $true }

    $swSearch = $searcher.Search("IsInstalled=0 and IsHidden=0 and Type='Software'")
    $regList = @(); $feat22h2 = @(); $skipped = @()
    for ($i = 0; $i -lt $swSearch.Updates.Count; $i++) {
        $u = $swSearch.Updates.Item($i)
        if ($u.Title -match 'Windows 11') { $skipped += (Get-UpdateInfo $u) }
        elseif ($u.Title -match 'Feature update|Mise .* jour de fonctionnalit') {
            if ($u.Title -match 'Windows 10.*22H2') { $feat22h2 += $u } else { $skipped += (Get-UpdateInfo $u) }
        } else { $regList += $u }
    }
    $wuSoftware.skipped = @($skipped)
    $wuSoftware.regular = Invoke-WuBatch -Session $session -Updates $regList -Label 'software_regular'
    if ($wuSoftware.regular.reboot_required) { $wuReboot = $true }
    if ($SkipFeatureUpdate) {
        $wuSoftware.feature_update_22h2 = [ordered]@{ label = 'feature_update_22h2'; found_count = @($feat22h2).Count; status = 'skipped_by_switch'; reboot_required = $false; items = @($feat22h2 | ForEach-Object { Get-UpdateInfo $_ }) }
    } elseif ($freeGb -lt 20.0) {
        $wuSoftware.feature_update_22h2 = [ordered]@{ label = 'feature_update_22h2'; found_count = @($feat22h2).Count; status = 'skipped_low_disk_space_lt_20gb'; reboot_required = $false; items = @($feat22h2 | ForEach-Object { Get-UpdateInfo $_ }) }
    } else {
        $wuSoftware.feature_update_22h2 = Invoke-WuBatch -Session $session -Updates $feat22h2 -Label 'feature_update_22h2'
        if ($wuSoftware.feature_update_22h2.reboot_required) { $wuReboot = $true }
    }
} catch {
    $wuSoftware.error = ('{0} (HResult={1})' -f $_.Exception.Message, (Format-HResult $_.Exception.HResult))
}

# 5. Diagnostic final & export JSON UTF-8 sans BOM
$cv = Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion' -ErrorAction SilentlyContinue
$cbsReb = Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending'
$wuRegReb = Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired'
$pfro = $null
try { $pfro = Get-Prop (Get-ItemProperty -Path 'HKLM:\SYSTEM\CurrentControlSet\Control\Session Manager' -Name 'PendingFileRenameOperations' -ErrorAction Stop) 'PendingFileRenameOperations' } catch {}
$pfroReb = ($null -ne $pfro -and @($pfro).Count -gt 0)
$wuSysReb = $false
try { $wuSysReb = [bool](New-Object -ComObject 'Microsoft.Update.SystemInfo').RebootRequired } catch {}
$buildNum = Get-Prop $cv 'CurrentBuildNumber'; $ubr = Get-Prop $cv 'UBR'

$sw.Stop()
$report = [ordered]@{
    schema_version    = 'w6-drivers-22h2-v1'
    hostname          = $env:COMPUTERNAME
    started_utc       = $startedUtc.ToString('o')
    finished_utc      = (Get-Date).ToUniversalTime().ToString('o')
    duration_seconds  = [math]::Round($sw.Elapsed.TotalSeconds, 2)
    power_no_sleep    = $powerRes
    bridge_task       = $bridgeRes
    chipset_install   = $chipsetRes
    gpu_install       = $gpuRes
    catalog_drivers   = $catalogDrivers
    cleanup           = $cleanupRes
    sm_bus_controller = @(Get-SmBusState)
    gpu_drivers       = @(Get-GpuState)
    windows_build     = [ordered]@{
        product_name    = Get-Prop $cv 'ProductName'
        display_version = Get-Prop $cv 'DisplayVersion'
        release_id      = Get-Prop $cv 'ReleaseId'
        build_number    = $buildNum
        ubr             = $ubr
        full_build      = if ($null -ne $buildNum) { "$buildNum.$ubr" } else { $null }
    }
    wu_drivers        = $wuDrivers
    wu_software       = $wuSoftware
    reboot_required   = [ordered]@{
        cbs_reboot_pending     = [bool]$cbsReb
        wu_reg_reboot_required = [bool]$wuRegReb
        pending_file_renames   = [bool]$pfroReb
        driver_installer       = [bool]$driverReboot
        wu_installer_or_sys    = [bool]($wuReboot -or $wuSysReb)
        any                    = [bool]($cbsReb -or $wuRegReb -or $pfroReb -or $driverReboot -or $wuReboot -or $wuSysReb)
    }
}

$parentDir = Split-Path -Parent $ReportPath
if ($parentDir -and -not (Test-Path -LiteralPath $parentDir)) { New-Item -ItemType Directory -Path $parentDir -Force | Out-Null }
[System.IO.File]::WriteAllText($ReportPath, ($report | ConvertTo-Json -Depth 8), (New-Object System.Text.UTF8Encoding($false)))
Write-Output ("W6 drivers & 22H2 complete -> {0} (reboot_required={1})" -f $ReportPath, $report.reboot_required.any)
