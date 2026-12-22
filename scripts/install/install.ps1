# OpenBridge one-command installer for Windows (demo edition).
#
#   irm https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/install.ps1 | iex
#
# What it does, and nothing else:
#   1. downloads OpenBridge-Windows-x64.zip (Python included, nothing else to install) from the latest GitHub release
#      (or $env:OB_VERSION) and checks its SHA-256 against the .sha256 file published with it;
#   2. unpacks it into %LOCALAPPDATA%\Programs\OpenBridge (OB_HOME to change), marked as the demo edition;
#   3. adds an "OpenBridge" shortcut to your Start menu and the folder to your user PATH (OB_NO_PATH=1 to skip),
#      so `openbridge` works in a new terminal;
#   4. runs the offline demo once to check the install (no device, no model, no network needed).
# No administrator rights, no service, no change outside your user profile. Works in Windows PowerShell 5.1 and
# PowerShell 7. The script runs in its own scope, so it leaves no setting behind in your terminal.
#
# Options (environment variables): OB_VERSION=v0.7.0, OB_HOME=<folder>, OB_NO_PATH=1, OB_SKIP_DEMO=1, OB_NO_LAUNCH=1,
#   OB_SOURCE_ZIP=<local OpenBridge-Windows-x64.zip> (used by CI; no download, no hash file needed).
#
# Uninstall: irm https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/uninstall.ps1 | iex
# (removes the application folder, the Start menu shortcut and the PATH entry; your data in
# %LOCALAPPDATA%\OpenBridge stays unless OB_PURGE_DATA=1 is set before running the uninstaller).

& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $Repo = 'toskaman/openbridge'
    $Asset = 'OpenBridge-Windows-x64.zip'
    $target = if ($env:OB_HOME) { $env:OB_HOME } else { Join-Path $env:LOCALAPPDATA 'Programs\OpenBridge' }
    $target = [IO.Path]::GetFullPath($target)
    $appDir = Join-Path $target 'app'
    # Installer log outside the app folder, so upgrades never wipe the evidence.
    $logDir = Join-Path $env:LOCALAPPDATA 'OpenBridge\logs'
    New-Item -ItemType Directory -Force $logDir | Out-Null
    $logFile = Join-Path $logDir ('install-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log')
    try { Start-Transcript -Path $logFile -Force | Out-Null } catch { }

    function Say($m) { Write-Host "OpenBridge installer: $m" }
    function Fail($m) { throw "OpenBridge installer: $m" }

    function Download-WithRetry([string]$Url, [string]$OutFile) {
        # Visible progress + 3 attempts: a silent multi-minute download looks broken.
        $oldProgress = $ProgressPreference
        $ProgressPreference = 'Continue'
        try {
            for ($attempt = 1; $attempt -le 3; $attempt++) {
                try {
                    Invoke-WebRequest -UseBasicParsing $Url -OutFile $OutFile
                    return
                } catch {
                    if (Test-Path $OutFile) { Remove-Item $OutFile -Force -ErrorAction SilentlyContinue }
                    if ($attempt -eq 3) { throw }
                    Say "download failed (attempt $attempt/3), retrying in $attempt sec..."
                    Start-Sleep -Seconds $attempt
                }
            }
        } finally { $ProgressPreference = $oldProgress }
    }

    if ($env:PROCESSOR_ARCHITECTURE -eq 'ARM64') {
        Say 'Windows ARM64 detected: the x64 edition below runs through Windows emulation (slower, but works).'
    }
    New-Item -ItemType Directory -Force $target | Out-Null
    # Work inside the install folder (same volume), so the final moves never cross volumes
    # and cleanup never touches anything outside $stage.
    $stage = Join-Path $target ('.openbridge-install-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Force $stage | Out-Null
    $oldPyEnc = $env:PYTHONIOENCODING
    try {
        if ($env:OB_DRY_RUN -eq '1') {
            Say "dry run: target=$target asset=$Asset version=$($env:OB_VERSION) sourceZip=$($env:OB_SOURCE_ZIP) log=$logFile"
            Say 'dry run: would download, verify SHA-256, unpack, write launchers + Start menu/Desktop shortcuts + PATH, run the offline demo, then start and open the UI. Nothing was changed.'
            return
        }
        # 1. Download and verify
        if ($env:OB_SOURCE_ZIP) {
            if (-not (Test-Path $env:OB_SOURCE_ZIP)) { Fail "OB_SOURCE_ZIP not found: $($env:OB_SOURCE_ZIP)" }
            $zip = $env:OB_SOURCE_ZIP
            Say "installing from the local bundle $zip"
        } else {
            [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
            $tag = $env:OB_VERSION
            if (-not $tag) {
                # The web redirect to the latest release, never api.github.com: the
                # API rate-limits shared runner addresses with a 403.
                $resp = Invoke-WebRequest -UseBasicParsing "https://github.com/$Repo/releases/latest"
                $final = $resp.BaseResponse.ResponseUri.AbsoluteUri
                if (-not $final -and $resp.BaseResponse.RequestMessage) { $final = $resp.BaseResponse.RequestMessage.RequestUri.AbsoluteUri }
                if ($final -match '/tag/([^/]+)$') { $tag = $Matches[1] }
            }
            if (-not $tag -or $tag -notmatch '^v[0-9]+\.[0-9]+\.[0-9]+([-.][A-Za-z0-9.]+)?$') {
                Fail 'could not read the latest release from GitHub (set OB_VERSION=vX.Y.Z to choose one)'
            }
            $base = "https://github.com/$Repo/releases/download/$tag"
            $zip = Join-Path $stage $Asset
            Say "downloading OpenBridge $tag ($Asset, Python included)"
            Download-WithRetry "$base/$Asset" $zip
            $shaFile = Join-Path $stage "$Asset.sha256"
            Download-WithRetry "$base/$Asset.sha256" $shaFile
            $expected = ((Get-Content $shaFile -Raw).Trim() -split '\s+')[0].ToLower()
            $actual = (Get-FileHash -Algorithm SHA256 $zip).Hash.ToLower()
            if ($expected -ne $actual) { Fail "SHA-256 mismatch for $Asset (expected $expected, got $actual): refused" }
            Say "SHA-256 verified ($actual)"
        }

        # 2. Unpack, then swap strictly inside $appDir so arbitrary files in $target are never touched.
        $unpack = Join-Path $stage 'unpack'
        Expand-Archive -Path $zip -DestinationPath $unpack -Force
        $app = Join-Path $unpack 'OpenBridge'
        if (-not (Test-Path (Join-Path $app 'src\cli.py'))) { Fail 'the archive does not contain OpenBridge' }
        Set-Content -Path (Join-Path $app 'EDITION') -Value 'demo' -Encoding ascii
        # Stop a running install first: Windows locks its python.exe, so the swap below would fail.
        $escApp = [regex]::Escape($appDir)
        Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -match $escApp } |
            ForEach-Object { Say "stopping the running OpenBridge (pid $($_.ProcessId)) to update it"; Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        # Wait (up to 5 s) for python.exe to actually release its file locks.
        $waitDeadline = (Get-Date).AddSeconds(5)
        while ((Get-Date) -lt $waitDeadline) {
            $stillRunning = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match $escApp })
            if ($stillRunning.Count -eq 0) { break }
            Start-Sleep -Milliseconds 250
        }
        $previous = $null
        if (Test-Path $appDir) {
            $hasEntries = @(Get-ChildItem -Force $appDir).Count -gt 0
            $isOpenBridge = (Test-Path (Join-Path $appDir 'src\cli.py')) -and (Test-Path (Join-Path $appDir 'EDITION'))
            if ($hasEntries -and -not $isOpenBridge) {
                Fail "refusing to overwrite non-OpenBridge directory: $appDir"
            }
            $previous = Join-Path $stage 'previous'
            Move-Item $appDir $previous
        }
        try {
            Move-Item $app $appDir
        } catch {
            if ($previous) { Move-Item $previous $appDir }   # put the previous app install back
            throw
        }
        $cliCmd = "@echo off`r`nchcp 65001 >nul`r`nsetlocal`r`nset `"APP=%~dp0app`"`r`nif defined PYTHONPATH (set `"PYTHONPATH=%APP%;%PYTHONPATH%`") else (set `"PYTHONPATH=%APP%`")`r`n`"%APP%\python\python.exe`" -P -m src.cli %*`r`n"
        $srvCmd = "@echo off`r`nchcp 65001 >nul`r`nsetlocal`r`nset `"APP=%~dp0app`"`r`nif defined PYTHONPATH (set `"PYTHONPATH=%APP%;%PYTHONPATH%`") else (set `"PYTHONPATH=%APP%`")`r`n`"%APP%\python\python.exe`" -P -m src.server %*`r`n"
        $startCmd = @(
            '@echo off'
            'chcp 65001 >nul'
            'setlocal'
            'set "APP=%~dp0app"'
            'set "OB_URL=http://127.0.0.1:18765"'
            'set "OB_PROBE=%OB_URL%/api/session"'
            '"%APP%\python\python.exe" -P -c "import sys,urllib.request; urllib.request.build_opener(urllib.request.ProxyHandler({})).open(sys.argv[1], timeout=1.5).close()" "%OB_PROBE%" >nul 2>&1'
            'if not errorlevel 1 ('
            '    start "" "%OB_URL%"'
            '    exit /b 0'
            ')'
            'start "" /b "%APP%\python\python.exe" -P -c "import sys,time,urllib.request,webbrowser; o=urllib.request.build_opener(urllib.request.ProxyHandler({})); exec(''d=time.monotonic()+30.0\nwhile time.monotonic()<d:\n try:\n  o.open(sys.argv[1],timeout=1.0).close(); break\n except Exception:\n  time.sleep(0.3)\nwebbrowser.open(sys.argv[2])'')" "%OB_PROBE%" "%OB_URL%"'
            'if exist "%APP%\Start OpenBridge.cmd" ('
            '    call "%APP%\Start OpenBridge.cmd" %*'
            '    exit /b %ERRORLEVEL%'
            ')'
            'call "%~dp0openbridge-server.cmd" %*'
            ''
        ) -join "`r`n"
        # UTF-8 without BOM: accented usernames (in an accented user folder) survive cmd.exe + chcp 65001.
        $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
        [IO.File]::WriteAllText((Join-Path $target 'openbridge.cmd'), $cliCmd, $utf8NoBom)
        [IO.File]::WriteAllText((Join-Path $target 'openbridge-server.cmd'), $srvCmd, $utf8NoBom)
        [IO.File]::WriteAllText((Join-Path $target 'Start OpenBridge.cmd'), $startCmd, $utf8NoBom)
        Say "installed into $appDir"

        # 3. Start menu shortcut and user PATH
        $programs = [Environment]::GetFolderPath('Programs')
        $lnk = Join-Path $programs 'OpenBridge.lnk'
        $shell = New-Object -ComObject WScript.Shell
        $sc = $shell.CreateShortcut($lnk)
        $sc.TargetPath = Join-Path $target 'Start OpenBridge.cmd'
        $sc.WorkingDirectory = $appDir
        $sc.Description = 'OpenBridge (demo edition)'
        $sc.Save()
        Say "Start menu shortcut: $lnk"
        try {
            $desktopLnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'OpenBridge.lnk'
            $scDesk = $shell.CreateShortcut($desktopLnk)
            $scDesk.TargetPath = Join-Path $target 'Start OpenBridge.cmd'
            $scDesk.WorkingDirectory = $appDir
            $scDesk.Description = 'OpenBridge (demo edition)'
            $scDesk.Save()
            Say "Desktop shortcut: $desktopLnk"
        } catch { Say 'could not create the Desktop shortcut (the Start menu one still works)' }
        if ($env:OB_NO_PATH -ne '1') {
            $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
            $parts = @($userPath -split ';' | Where-Object { $_ })
            if ($parts -notcontains $target) {
                [Environment]::SetEnvironmentVariable('Path', (($parts + $target) -join ';'), 'User')
                Say "added $target to your user PATH (open a new terminal to use 'openbridge')"
            }
        }

        # 4. Check. Native stderr must not stop Windows PowerShell 5.1, so errors are judged by the exit code.
        if ($env:OB_SKIP_DEMO -ne '1') {
            Say 'running the offline demo (no device needed)'
            $py = Join-Path $appDir 'python\python.exe'
            $env:PYTHONIOENCODING = 'utf-8'
            $oldPyPath = $env:PYTHONPATH
            $env:PYTHONPATH = $appDir
            $ErrorActionPreference = 'Continue'
            Push-Location $appDir
            try { $out = & $py -P -m src.cli demo 2>&1 | Out-String; $code = $LASTEXITCODE } finally { Pop-Location; $env:PYTHONPATH = $oldPyPath }
            $ErrorActionPreference = 'Stop'
            if ($code -ne 0 -or $out -notmatch 'DEMO_COMPLETE') { Write-Host $out; Fail 'the offline demo did not complete' }
            Say 'offline demo: DEMO_COMPLETE'
        }
        Say 'done. OpenBridge is installed and starting now in your browser.'
        Say "  Later: launch 'OpenBridge' from the Start menu, or 'Start OpenBridge.cmd' in $target."
        Say '  This is the demo edition: public models only. For a local AI model: install Ollama (https://ollama.com), then'
        Say "  'ollama pull llama3.2:3b-instruct-q4_K_M'. The full edition runs from source: https://github.com/$Repo"
        if ($env:OB_NO_LAUNCH -ne '1') {
            Start-Process (Join-Path $target 'Start OpenBridge.cmd')
        }
    } catch {
        Write-Host ''
        Write-Host "Installation failed. Details were written to: $logFile"
        Write-Host "L'installation a échoué. Les détails ont été écrits dans : $logFile"
        Write-Host 'Check your internet connection, then re-run the installer. / Vérifiez votre connexion Internet, puis relancez l''installateur.'
        throw
    } finally {
        $env:PYTHONIOENCODING = $oldPyEnc
        Remove-Item -Recurse -Force $stage -ErrorAction SilentlyContinue
        try { Stop-Transcript | Out-Null } catch { }
    }
}
