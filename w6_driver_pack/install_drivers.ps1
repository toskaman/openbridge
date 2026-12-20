#Requires -Version 5.1
[CmdletBinding()]
param(
    [string]$OfflineDir = '',
    [string]$ExportedInfDir = '',
    [bool]$DownloadIfMissing = $true,
    [switch]$DownloadOnly,
    [switch]$IncludeExportedInfs,
    [switch]$SkipAudio,
    [switch]$SkipTxei,
    [switch]$DryRun,
    [string]$LogPath = "$env:PUBLIC\w6_driver_pack_install_log.json"
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'

$ProgressPreference = 'SilentlyContinue'
[System.Net.ServicePointManager]::SecurityProtocol = [System.Net.ServicePointManager]::SecurityProtocol -bor [System.Net.SecurityProtocolType]::Tls12

$startedUtc = (Get-Date).ToUniversalTime()

$stopwatch = [System.Diagnostics.Stopwatch]::StartNew()

$scriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Definition }
if ([string]::IsNullOrWhiteSpace($OfflineDir)) { $OfflineDir = Join-Path $scriptDir 'official_packages' }
if ([string]::IsNullOrWhiteSpace($ExportedInfDir)) { $ExportedInfDir = Join-Path $scriptDir 'exported_infs' }
$manifestPath = Join-Path $scriptDir 'MANIFEST_SHA256.json'

function Test-IsAdministrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Get-Prop {
    param($Obj, [string]$Name)
    if ($null -ne $Obj -and @($Obj.PSObject.Properties.Match($Name)).Count -gt 0) {
        return $Obj.$Name
    }
    return $null
}

function Write-StatusLine {
    param(
        [string]$Tag,
        [string]$Message,
        [ConsoleColor]$Color = [ConsoleColor]::Gray
    )
    Write-Host ('[{0}] {1}' -f $Tag, $Message) -ForegroundColor $Color
}

function Invoke-Proc {
    param(
        [string]$FilePath,
        [string]$Arguments,
        [int]$TimeoutSec = 300,
        [switch]$CaptureOutput
    )
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $FilePath
        $psi.Arguments = $Arguments
        $psi.UseShellExecute = $false
        $psi.CreateNoWindow = $true
        $psi.RedirectStandardOutput = [bool]$CaptureOutput
        $psi.RedirectStandardError = [bool]$CaptureOutput

        $proc = New-Object System.Diagnostics.Process
        $proc.StartInfo = $psi
        [void]$proc.Start()

        $outTask = if ($CaptureOutput) { $proc.StandardOutput.ReadToEndAsync() } else { $null }
        $errTask = if ($CaptureOutput) { $proc.StandardError.ReadToEndAsync() } else { $null }

        if (-not $proc.WaitForExit($TimeoutSec * 1000)) {
            try { $proc.Kill() } catch {}
            return [ordered]@{
                exit_code = -2
                timed_out = $true
                stdout    = ''
                stderr    = "Timeout after ${TimeoutSec}s"
            }
        }
        $proc.WaitForExit()
        return [ordered]@{
            exit_code = $proc.ExitCode
            timed_out = $false
            stdout    = if ($null -ne $outTask) { ($outTask.Result -replace '[\r\n]+$', '') } else { '' }
            stderr    = if ($null -ne $errTask) { ($errTask.Result -replace '[\r\n]+$', '') } else { '' }
        }
    } catch {
        return [ordered]@{
            exit_code = -1
            timed_out = $false
            stdout    = ''
            stderr    = $_.Exception.Message
        }
    }
}

function Save-VerifiedDownload {
    param(
        [string]$Url,
        [string]$DestPath,
        [string]$Referer = ''
    )
    $parent = Split-Path -Parent $DestPath
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    $tempPart = $DestPath + '.part'
    if (Test-Path -LiteralPath $tempPart) {
        Remove-Item -LiteralPath $tempPart -Force -ErrorAction SilentlyContinue
    }
    $wc = New-Object System.Net.WebClient
    try {
        $wc.Headers.Add('User-Agent', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
        if (-not [string]::IsNullOrWhiteSpace($Referer)) {
            $wc.Headers.Add('Referer', $Referer)
        } elseif ($Url -match 'intel\.com') {
            $wc.Headers.Add('Referer', 'https://www.intel.com/')
        }
        $wc.DownloadFile($Url, $tempPart)
    } catch {
        if (Test-Path -LiteralPath $tempPart) {
            Remove-Item -LiteralPath $tempPart -Force -ErrorAction SilentlyContinue
        }
        throw
    } finally {
        $wc.Dispose()
    }
    return $tempPart
}

function Get-LowerSha256 {
    param([string]$Path)
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256 -ErrorAction Stop).Hash.ToLowerInvariant()
}

function Test-NameMatchesAnyPattern {
    param(
        [string]$Name,
        [string[]]$Patterns
    )
    foreach ($pat in @($Patterns)) {
        if (-not [string]::IsNullOrWhiteSpace($pat) -and ($Name -like $pat)) {
            return $true
        }
    }
    return $false
}

function Select-FilteredInfs {
    param(
        [System.IO.FileInfo[]]$AllInfs,
        [string[]]$InfFilter,
        [string[]]$ExcludeInfs
    )
    $selected = @()

    $seen = @{}

    if (@($InfFilter).Count -gt 0) {
        foreach ($pattern in @($InfFilter)) {
            if ([string]::IsNullOrWhiteSpace($pattern)) { continue }
            foreach ($inf in @($AllInfs)) {
                if (($inf.Name -like $pattern) -and (-not (Test-NameMatchesAnyPattern -Name $inf.Name -Patterns $ExcludeInfs))) {
                    $key = $inf.FullName.ToLowerInvariant()
                    if (-not $seen.ContainsKey($key)) {
                        $seen[$key] = $true
                        $selected += $inf
                    }
                }
            }
        }
    } else {
        foreach ($inf in @($AllInfs)) {
            if (-not (Test-NameMatchesAnyPattern -Name $inf.Name -Patterns $ExcludeInfs)) {
                $key = $inf.FullName.ToLowerInvariant()
                if (-not $seen.ContainsKey($key)) {
                    $seen[$key] = $true
                    $selected += $inf
                }
            }
        }
    }

    return @($selected)
}

function Write-JsonLog {
    param(
        [System.Collections.IDictionary]$Payload,
        [string]$Path
    )
    $parent = Split-Path -Parent $Path
    if ($parent -and -not (Test-Path -LiteralPath $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    $json = ConvertTo-Json -InputObject $Payload -Depth 8

    [System.IO.File]::WriteAllText( $Path, $json, (New-Object System.Text.UTF8Encoding($false)) )
}

# Pre-flight elevation check (not required for -DryRun or -DownloadOnly)
$isAdmin = Test-IsAdministrator
if ((-not $DryRun) -and (-not $DownloadOnly) -and (-not $isAdmin)) {
    Write-StatusLine -Tag 'ERROR' -Message 'Administrator privileges are required to install drivers. Re-run PowerShell as Administrator, or use -DryRun / -DownloadOnly.' -Color Red
    exit 1
}

if (-not (Test-Path -LiteralPath $manifestPath)) {
    Write-StatusLine -Tag 'ERROR' -Message ("Manifest not found: {0}" -f $manifestPath) -Color Red
    exit 1
}

$manifestRaw = [System.IO.File]::ReadAllText( $manifestPath, [System.Text.Encoding]::UTF8 )

$manifest = ConvertFrom-Json -InputObject $manifestRaw
$packages = @(Get-Prop $manifest 'packages')
if ($packages.Count -eq 0) {
    Write-StatusLine -Tag 'ERROR' -Message 'Manifest contains no packages.' -Color Red
    exit 1
}

$modeLabel = if ($DryRun) { 'DRY-RUN' } elseif ($DownloadOnly) { 'DOWNLOAD-ONLY' } else { 'INSTALL' }
Write-Host ''
Write-Host '========================================================================' -ForegroundColor Cyan
Write-Host ('  SZBOX W6 Driver Pack Installer (Win10 x64 Apollo Lake) - Mode: {0}' -f $modeLabel) -ForegroundColor Cyan
Write-Host '========================================================================' -ForegroundColor Cyan
Write-StatusLine -Tag 'INFO' -Message ("Manifest       : {0} ({1} packages)" -f $manifestPath, $packages.Count) -Color Gray
Write-StatusLine -Tag 'INFO' -Message ("OfflineDir     : {0}" -f $OfflineDir) -Color Gray
Write-StatusLine -Tag 'INFO' -Message ("ExportedInfDir : {0} (Include={1})" -f $ExportedInfDir, [bool]$IncludeExportedInfs) -Color Gray
Write-StatusLine -Tag 'INFO' -Message ("Flags          : DownloadIfMissing={0}, SkipAudio={1}, SkipTxei={2}, Admin={3}" -f $DownloadIfMissing, [bool]$SkipAudio, [bool]$SkipTxei, $isAdmin) -Color Gray
Write-Host ''

$packageResults = @()
$rebootRequired = $false
$failCount = 0

foreach ($pkg in $packages) {
    $nom = [string](Get-Prop $pkg 'nom')
    $composant = [string](Get-Prop $pkg 'composant')
    $category = [string](Get-Prop $pkg 'category')
    $filename = [string](Get-Prop $pkg 'filename')
    $version = [string](Get-Prop $pkg 'version')
    $sourceUrl = [string](Get-Prop $pkg 'source_url')
    $referer = [string](Get-Prop $pkg 'referer')
    $expectedSha = ([string](Get-Prop $pkg 'sha256')).ToLowerInvariant()
    $expectedBytes = Get-Prop $pkg 'taille_octets'
    $installMethod = [string](Get-Prop $pkg 'install_method')
    $installArgs = [string](Get-Prop $pkg 'install_args')
    $infFilter = @(Get-Prop $pkg 'inf_filter' | Where-Object { $null -ne $_ })
    $excludeInfs = @(Get-Prop $pkg 'exclude_infs' | Where-Object { $null -ne $_ })

    if ([string]::IsNullOrWhiteSpace($filename)) {
        $filename = [System.IO.Path]::GetFileName(([System.Uri]$sourceUrl).AbsolutePath)
    }
    $localPath = Join-Path $OfflineDir $filename

    $entry = [ordered]@{
        nom             = $nom
        composant       = $composant
        filename        = $filename
        version         = $version
        install_method  = $installMethod
        local_path      = $localPath
        source_used     = 'none'
        expected_sha256 = $expectedSha
        actual_sha256   = $null
        sha256_ok       = $false
        size_bytes      = $null
        expected_bytes  = $expectedBytes
        status          = 'pending'
        exit_code       = $null
        reboot_required = $false
        inf_results     = @()
        error           = $null
    }

    # Check skip flags
    $isAudioPkg = ($category -eq 'audio') -or ($nom -like '*ESAuDriver*') -or ($nom -like '*Audio*')
    $isTxeiPkg = ($category -eq 'txei') -or ($nom -like '*TXEI*')
    if ($SkipAudio -and $isAudioPkg) {
        $entry.status = 'skipped_by_flag'
        Write-StatusLine -Tag 'SKIP' -Message ("{0} ({1}) skipped via -SkipAudio" -f $nom, $version) -Color DarkYellow
        $packageResults += $entry
        continue
    }
    if ($SkipTxei -and $isTxeiPkg) {
        $entry.status = 'skipped_by_flag'
        Write-StatusLine -Tag 'SKIP' -Message ("{0} ({1}) skipped via -SkipTxei" -f $nom, $version) -Color DarkYellow
        $packageResults += $entry
        continue
    }

    # Step 1: Resolve local file & verify SHA-256 (or download if missing/corrupt)
    $fileReady = $false
    $needsDownload = $false

    if (Test-Path -LiteralPath $localPath) {
        try {
            $fi = Get-Item -LiteralPath $localPath -ErrorAction Stop
            $entry.size_bytes = $fi.Length
            $actualSha = Get-LowerSha256 -Path $localPath
            $entry.actual_sha256 = $actualSha
            if ($actualSha -eq $expectedSha) {
                $entry.sha256_ok = $true
                $entry.source_used = 'offline_cache'
                $fileReady = $true
                Write-StatusLine -Tag 'CACHE' -Message ("{0} -> SHA-256 verified ({1})" -f $nom, $filename) -Color Green
            } else {
                Write-StatusLine -Tag 'WARN' -Message ("{0} -> SHA-256 mismatch on cached file (actual={1})" -f $nom, $actualSha) -Color Yellow
                if ($DownloadIfMissing) {
                    $needsDownload = $true
                } else {
                    $entry.status = 'sha256_mismatch'
                    $entry.error = "Cached file SHA-256 mismatch: actual=$actualSha expected=$expectedSha"
                    $failCount++
                    Write-StatusLine -Tag 'FAIL' -Message ("{0} -> {1}" -f $nom, $entry.error) -Color Red
                    $packageResults += $entry
                    continue
                }
            }
        } catch {
            $entry.status = 'hash_error'
            $entry.error = $_.Exception.Message
            $failCount++
            Write-StatusLine -Tag 'FAIL' -Message ("{0} -> Hash error: {1}" -f $nom, $entry.error) -Color Red
            $packageResults += $entry
            continue
        }
    } else {
        if ($DownloadIfMissing) {
            $needsDownload = $true
        } else {
            $entry.status = 'missing_offline_file'
            $entry.error = "Missing file '$localPath' and -DownloadIfMissing is false"
            $failCount++
            Write-StatusLine -Tag 'FAIL' -Message ("{0} -> {1}" -f $nom, $entry.error) -Color Red
            $packageResults += $entry
            continue
        }
    }

    if ($needsDownload) {
        if ($DryRun) {
            $entry.source_used = 'would_download'
            $entry.status = if ($DownloadOnly) { 'dry_run_would_download' } else { 'dry_run_would_download_and_install' }
            Write-StatusLine -Tag 'DRY-RUN' -Message ("{0} -> Would download from {1} -> {2}" -f $nom, $sourceUrl, $localPath) -Color Cyan
            $packageResults += $entry
            continue
        }

        Write-StatusLine -Tag 'DL' -Message ("{0} -> Downloading {1} ..." -f $nom, $filename) -Color Cyan
        $tempPart = $null
        try {
            $tempPart = Save-VerifiedDownload -Url $sourceUrl -DestPath $localPath -Referer $referer
            $dlSha = Get-LowerSha256 -Path $tempPart
            $dlItem = Get-Item -LiteralPath $tempPart -ErrorAction Stop
            $entry.actual_sha256 = $dlSha
            $entry.size_bytes = $dlItem.Length
            if ($dlSha -ne $expectedSha) {
                Remove-Item -LiteralPath $tempPart -Force -ErrorAction SilentlyContinue
                $entry.status = 'sha256_mismatch'
                $entry.error = "Downloaded file SHA-256 mismatch: actual=$dlSha expected=$expectedSha"
                $failCount++
                Write-StatusLine -Tag 'FAIL' -Message ("{0} -> {1}" -f $nom, $entry.error) -Color Red
                $packageResults += $entry
                continue
            }
            if (Test-Path -LiteralPath $localPath) {
                Remove-Item -LiteralPath $localPath -Force -ErrorAction Stop
            }
            Move-Item -LiteralPath $tempPart -Destination $localPath -Force -ErrorAction Stop
            $entry.sha256_ok = $true
            $entry.source_used = 'downloaded'
            $fileReady = $true
            Write-StatusLine -Tag 'OK' -Message ("{0} -> Downloaded & SHA-256 verified ({1} bytes)" -f $nom, $entry.size_bytes) -Color Green
        } catch {
            if ($tempPart -and (Test-Path -LiteralPath $tempPart)) {
                Remove-Item -LiteralPath $tempPart -Force -ErrorAction SilentlyContinue
            }
            $entry.status = 'download_failed'
            $entry.error = $_.Exception.Message
            $failCount++
            Write-StatusLine -Tag 'FAIL' -Message ("{0} -> Download failed: {1}" -f $nom, $entry.error) -Color Red
            $packageResults += $entry
            continue
        }
    }

    if ($DownloadOnly) {
        $entry.status = if ($entry.source_used -eq 'downloaded') { 'downloaded_verified' } else { 'cached_verified' }
        $packageResults += $entry
        continue
    }

    if ($DryRun) {
        $entry.status = 'dry_run_would_install'
        Write-StatusLine -Tag 'DRY-RUN' -Message ("{0} -> Would install ({1}) from {2}" -f $nom, $installMethod, $localPath) -Color Cyan
        $packageResults += $entry
        continue
    }

    # Step 2: Silent installation
    if (-not $fileReady) {
        $entry.status = 'not_ready'
        $entry.error = 'Package file not ready for installation'
        $failCount++
        $packageResults += $entry
        continue
    }

    if ($installMethod -eq 'exe_silent') {
        $argsToUse = if ([string]::IsNullOrWhiteSpace($installArgs)) { '-s -norestart' } else { $installArgs }
        Write-StatusLine -Tag 'INSTALL' -Message ("{0} -> Running {1} {2}" -f $nom, $filename, $argsToUse) -Color White
        $procRes = Invoke-Proc -FilePath $localPath -Arguments $argsToUse -TimeoutSec 300
        $entry.exit_code = $procRes.exit_code
        if ($procRes.timed_out) {
            $entry.status = 'timed_out'
            $entry.error = $procRes.stderr
            $failCount++
            Write-StatusLine -Tag 'FAIL' -Message ("{0} -> Timed out" -f $nom) -Color Red
        } elseif ($procRes.exit_code -eq 0 -or $procRes.exit_code -eq 3010 -or $procRes.exit_code -eq 1641) {
            $entry.status = 'installed'
            if ($procRes.exit_code -eq 3010 -or $procRes.exit_code -eq 1641) {
                $entry.reboot_required = $true
                $rebootRequired = $true
            }
            Write-StatusLine -Tag 'OK' -Message ("{0} -> Installed (ExitCode={1}, Reboot={2})" -f $nom, $procRes.exit_code, $entry.reboot_required) -Color Green
        } else {
            $entry.status = 'install_failed'
            $entry.error = if ($procRes.stderr) { $procRes.stderr } else { "ExitCode=$($procRes.exit_code)" }
            $failCount++
            Write-StatusLine -Tag 'FAIL' -Message ("{0} -> Installer failed: {1}" -f $nom, $entry.error) -Color Red
        }
    } elseif ($installMethod -eq 'cab_pnputil') {
        $extractDir = Join-Path ([System.IO.Path]::GetTempPath()) ('w6_drv_' + $nom + '_' + [guid]::NewGuid().ToString('N').Substring(0, 8))
        try {
            New-Item -ItemType Directory -Path $extractDir -Force | Out-Null
            Write-StatusLine -Tag 'INSTALL' -Message ("{0} -> Extracting {1} ..." -f $nom, $filename) -Color White
            $expRes = Invoke-Proc -FilePath 'expand.exe' -Arguments ('-F:* "{0}" "{1}"' -f $localPath, $extractDir) -TimeoutSec 300 -CaptureOutput
            if ($expRes.timed_out -or $expRes.exit_code -ne 0) {
                $entry.status = 'extract_failed'
                $entry.exit_code = $expRes.exit_code
                $entry.error = if ($expRes.stderr) { $expRes.stderr } else { "expand.exe ExitCode=$($expRes.exit_code)" }
                $failCount++
                Write-StatusLine -Tag 'FAIL' -Message ("{0} -> Extract failed: {1}" -f $nom, $entry.error) -Color Red
                $packageResults += $entry
                continue
            }

            $allInfs = @(Get-ChildItem -LiteralPath $extractDir -Recurse -File -Filter '*.inf' -ErrorAction SilentlyContinue | Sort-Object FullName)
            $selectedInfs = @(Select-FilteredInfs -AllInfs $allInfs -InfFilter $infFilter -ExcludeInfs $excludeInfs)

            if ($selectedInfs.Count -eq 0) {
                $entry.status = 'no_matching_inf'
                $entry.error = 'No matching INF files found after CAB extraction'
                $failCount++
                Write-StatusLine -Tag 'FAIL' -Message ("{0} -> {1}" -f $nom, $entry.error) -Color Red
                $packageResults += $entry
                continue
            }

            $infResults = @()
            $okInfs = 0
            $badInfs = 0
            foreach ($inf in $selectedInfs) {
                $pnpRes = Invoke-Proc -FilePath 'pnputil.exe' -Arguments ('/add-driver "{0}" /install' -f $inf.FullName) -TimeoutSec 300 -CaptureOutput
                $infReboot = ($pnpRes.exit_code -eq 3010 -or $pnpRes.exit_code -eq 1641)
                $infOk = (-not $pnpRes.timed_out) -and ($pnpRes.exit_code -eq 0 -or $pnpRes.exit_code -eq 259 -or $infReboot)
                if ($infReboot) {
                    $entry.reboot_required = $true
                    $rebootRequired = $true
                }
                if ($infOk) { $okInfs++ } else { $badInfs++ }
                $infResults += [ordered]@{
                    inf             = $inf.Name
                    exit_code       = $pnpRes.exit_code
                    timed_out       = [bool]$pnpRes.timed_out
                    ok              = $infOk
                    reboot_required = $infReboot
                }
            }
            $entry.inf_results = @($infResults)
            $entry.exit_code = if ($badInfs -eq 0) { 0 } else { 1 }
            if ($badInfs -eq 0) {
                $entry.status = 'installed'
                Write-StatusLine -Tag 'OK' -Message ("{0} -> Installed {1} INF(s) (Reboot={2})" -f $nom, $okInfs, $entry.reboot_required) -Color Green
            } elseif ($okInfs -gt 0) {
                $entry.status = 'installed_with_warnings'
                $entry.error = "$badInfs/$($selectedInfs.Count) INF(s) returned non-zero"
                Write-StatusLine -Tag 'WARN' -Message ("{0} -> {1}" -f $nom, $entry.error) -Color Yellow
            } else {
                $entry.status = 'install_failed'
                $entry.error = "All $($selectedInfs.Count) INF(s) failed"
                $failCount++
                Write-StatusLine -Tag 'FAIL' -Message ("{0} -> {1}" -f $nom, $entry.error) -Color Red
            }
        } catch {
            $entry.status = 'error'
            $entry.error = $_.Exception.Message
            $failCount++
            Write-StatusLine -Tag 'FAIL' -Message ("{0} -> {1}" -f $nom, $entry.error) -Color Red
        } finally {
            if (Test-Path -LiteralPath $extractDir) {
                Remove-Item -LiteralPath $extractDir -Recurse -Force -ErrorAction SilentlyContinue
            }
        }
    } else {
        $entry.status = 'unsupported_method'
        $entry.error = "Unsupported install_method: $installMethod"
        $failCount++
        Write-StatusLine -Tag 'FAIL' -Message ("{0} -> {1}" -f $nom, $entry.error) -Color Red
    }

    $packageResults += $entry
}

# Step 3: Optional exported INFs installation (Intel AC 3165 Wi-Fi/BT EOL, Serial IO, Display Audio, etc.)
$exportedResult = [ordered]@{
    requested       = [bool]$IncludeExportedInfs
    directory       = $ExportedInfDir
    directory_found = (Test-Path -LiteralPath $ExportedInfDir)
    status          = 'not_requested'
    total_infs      = 0
    installed_ok    = 0
    failed          = 0
    skipped         = 0
    reboot_required = $false
    items           = @()
}

if ($IncludeExportedInfs -and (-not $DownloadOnly)) {
    Write-Host ''
    if (-not $exportedResult.directory_found) {
        $exportedResult.status = 'directory_not_found'
        Write-StatusLine -Tag 'WARN' -Message ("Exported INFs directory not found: {0}" -f $ExportedInfDir) -Color Yellow
    } else {
        $exportedInfs = @(Get-ChildItem -LiteralPath $ExportedInfDir -Recurse -File -Filter '*.inf' -ErrorAction SilentlyContinue | Sort-Object FullName)
        $exportedResult.total_infs = $exportedInfs.Count
        if ($exportedInfs.Count -eq 0) {
            $exportedResult.status = 'no_infs_found'
            Write-StatusLine -Tag 'WARN' -Message ("No .inf files found under: {0}" -f $ExportedInfDir) -Color Yellow
        } else {
            Write-StatusLine -Tag 'INFO' -Message ("Processing {0} exported INF(s) from {1}" -f $exportedInfs.Count, $ExportedInfDir) -Color Cyan
            $expItems = @()
            foreach ($inf in $exportedInfs) {
                $relPath = $inf.FullName.Substring($ExportedInfDir.Length).TrimStart('\', '/')
                if ($inf.Name -like 'ESAuDriver-Emdoor.inf') {
                    $exportedResult.skipped++
                    $expItems += [ordered]@{ inf = $relPath; status = 'excluded'; exit_code = $null; ok = $true; reboot_required = $false }
                    continue
                }
                if ($SkipAudio -and ($inf.Name -like '*esaudriver*')) {
                    $exportedResult.skipped++
                    $expItems += [ordered]@{ inf = $relPath; status = 'skipped_by_flag'; exit_code = $null; ok = $true; reboot_required = $false }
                    continue
                }
                if ($SkipTxei -and ($inf.Name -like '*txei*')) {
                    $exportedResult.skipped++
                    $expItems += [ordered]@{ inf = $relPath; status = 'skipped_by_flag'; exit_code = $null; ok = $true; reboot_required = $false }
                    continue
                }

                if ($DryRun) {
                    $expItems += [ordered]@{ inf = $relPath; status = 'dry_run_would_install'; exit_code = $null; ok = $true; reboot_required = $false }
                    Write-StatusLine -Tag 'DRY-RUN' -Message ("Exported INF -> Would install {0}" -f $relPath) -Color Cyan
                    continue
                }

                $pnpRes = Invoke-Proc -FilePath 'pnputil.exe' -Arguments ('/add-driver "{0}" /install' -f $inf.FullName) -TimeoutSec 300 -CaptureOutput
                $infReboot = ($pnpRes.exit_code -eq 3010 -or $pnpRes.exit_code -eq 1641)
                $infOk = (-not $pnpRes.timed_out) -and ($pnpRes.exit_code -eq 0 -or $pnpRes.exit_code -eq 259 -or $infReboot)
                if ($infReboot) {
                    $exportedResult.reboot_required = $true
                    $rebootRequired = $true
                }
                if ($infOk) {
                    $exportedResult.installed_ok++
                } else {
                    $exportedResult.failed++
                }
                $expItems += [ordered]@{
                    inf             = $relPath
                    status          = if ($infOk) { 'installed' } else { 'failed' }
                    exit_code       = $pnpRes.exit_code
                    ok              = $infOk
                    reboot_required = $infReboot
                }
            }
            $exportedResult.items = @($expItems)
            if ($DryRun) {
                $exportedResult.status = 'dry_run_complete'
            } elseif ($exportedResult.failed -eq 0) {
                $exportedResult.status = 'installed'
                Write-StatusLine -Tag 'OK' -Message ("Exported INFs -> {0} installed, {1} skipped, 0 failed" -f $exportedResult.installed_ok, $exportedResult.skipped) -Color Green
            } else {
                $exportedResult.status = 'installed_with_warnings'
                Write-StatusLine -Tag 'WARN' -Message ("Exported INFs -> {0} installed, {1} skipped, {2} failed" -f $exportedResult.installed_ok, $exportedResult.skipped, $exportedResult.failed) -Color Yellow
            }
        }
    }
} elseif ($IncludeExportedInfs -and $DownloadOnly) {
    $exportedResult.status = 'skipped_download_only'
}

$stopwatch.Stop()

# Step 4: Build structured JSON report
$report = [ordered]@{
    schema_version    = 'w6-driver-pack-log-v1'
    hostname          = $env:COMPUTERNAME
    mode              = $modeLabel
    is_admin          = $isAdmin
    started_utc       = $startedUtc.ToString('o')
    finished_utc      = (Get-Date).ToUniversalTime().ToString('o')
    duration_seconds  = [math]::Round($stopwatch.Elapsed.TotalSeconds, 2)
    parameters        = [ordered]@{
        offline_dir           = $OfflineDir
        exported_inf_dir      = $ExportedInfDir
        download_if_missing   = [bool]$DownloadIfMissing
        download_only         = [bool]$DownloadOnly
        include_exported_infs = [bool]$IncludeExportedInfs
        skip_audio            = [bool]$SkipAudio
        skip_txei             = [bool]$SkipTxei
        dry_run               = [bool]$DryRun
        log_path              = $LogPath
    }
    packages          = @($packageResults)
    exported_infs     = $exportedResult
    summary           = [ordered]@{
        total_packages   = $packageResults.Count
        failed_packages  = $failCount
        reboot_required  = [bool]$rebootRequired
    }
}

try {
    Write-JsonLog -Payload $report -Path $LogPath
} catch {
    Write-StatusLine -Tag 'WARN' -Message ("Could not write JSON log to {0}: {1}" -f $LogPath, $_.Exception.Message) -Color Yellow
}

# Step 5: Console summary
Write-Host ''
Write-Host '------------------------------------------------------------------------' -ForegroundColor Cyan
Write-Host '  SUMMARY / RESUME' -ForegroundColor Cyan
Write-Host '------------------------------------------------------------------------' -ForegroundColor Cyan
foreach ($r in $packageResults) {
    $color = switch ($r.status) {
        'installed'                         { [ConsoleColor]::Green }
        'cached_verified'                   { [ConsoleColor]::Green }
        'downloaded_verified'               { [ConsoleColor]::Green }
        'skipped_by_flag'                   { [ConsoleColor]::DarkYellow }
        'installed_with_warnings'           { [ConsoleColor]::Yellow }
        'dry_run_would_install'             { [ConsoleColor]::Cyan }
        'dry_run_would_download'            { [ConsoleColor]::Cyan }
        'dry_run_would_download_and_install'{ [ConsoleColor]::Cyan }
        default                             { [ConsoleColor]::Red }
    }
    Write-Host ('  {0,-35} | {1,-16} | {2,-14} | {3}' -f $r.nom, $r.version, $r.source_used, $r.status) -ForegroundColor $color
}
Write-Host '------------------------------------------------------------------------' -ForegroundColor Cyan
Write-Host ('  Duration        : {0}s' -f $report.duration_seconds) -ForegroundColor Gray
Write-Host ('  Failed packages : {0}' -f $failCount) -ForegroundColor $(if ($failCount -eq 0) { 'Green' } else { 'Red' })
Write-Host ('  Reboot required : {0}' -f $rebootRequired) -ForegroundColor $(if ($rebootRequired) { 'Yellow' } else { 'Green' })
Write-Host ('  JSON log        : {0}' -f $LogPath) -ForegroundColor Gray
Write-Host ''

if ($failCount -gt 0) {
    exit 1
}
exit 0
