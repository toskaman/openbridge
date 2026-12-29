# OpenBridge uninstaller for Windows (demo edition installs).
#
#   irm https://raw.githubusercontent.com/toskaman/openbridge/main/scripts/install/uninstall.ps1 | iex
#
# What it does, and nothing else:
#   1. removes the installed application (%LOCALAPPDATA%\Programs\OpenBridge, or
#      $env:OB_HOME when set): the app subfolder and the launcher .cmd files the
#      installer writes next to it. Older installs without the app subfolder are
#      removed as a whole folder, as before;
#   2. removes the "OpenBridge" Start menu and Desktop shortcuts;
#   3. removes the application folder from your user PATH when it is there.
# Your data (%LOCALAPPDATA%\OpenBridge: pairings, settings, logs) is KEPT, so a
# reinstall picks up where you left off. Set OB_PURGE_DATA=1 to remove it too.
# An OpenBridge server started from that folder is stopped first.
# No administrator rights. Works in Windows PowerShell 5.1 and PowerShell 7.

& {
    $ErrorActionPreference = 'Stop'
    $Repo = 'toskaman/openbridge'
    $target = if ($env:OB_HOME) { $env:OB_HOME } else { Join-Path $env:LOCALAPPDATA 'Programs\OpenBridge' }
    $target = [IO.Path]::GetFullPath($target)
    $dataDir = Join-Path $env:LOCALAPPDATA 'OpenBridge'

    function Say($m) { Write-Host "OpenBridge uninstaller: $m" }
    function Fail($m) { throw "OpenBridge uninstaller: $m" }

    # Refuse anything that cannot be an OpenBridge install folder: a filesystem
    # root, the profile folder, or %LOCALAPPDATA% itself are never application folders.
    # The data folder is refused too: an old layout is removed as a whole folder.
    $unsafe = @([IO.Path]::GetPathRoot($target), $env:USERPROFILE, $env:LOCALAPPDATA, $dataDir)
    if ($unsafe -contains $target) { Fail "refusing to uninstall from unsafe path: $target" }
    $appPresent = Test-Path $target
    if (-not $appPresent) {
        # Application already gone: a purge-only run may still remove the data.
        if ($env:OB_PURGE_DATA -eq '1' -and (Test-Path $dataDir)) {
            Remove-Item -Recurse -Force $dataDir
            Say "removed your OpenBridge data: $dataDir (the application was already gone)"
            Say "done. Project: https://github.com/$Repo"
            return
        }
        Fail "no OpenBridge install found at $target (nothing to uninstall)"
    }
    # Current installer layout: application in $target\app, launchers in $target.
    # Legacy layout: application files directly in $target. Support both, and
    # never touch unrelated files sharing the container folder.
    $appDir = Join-Path $target 'app'
    $newLayout = (Test-Path (Join-Path $appDir 'src\cli.py')) -or (Test-Path (Join-Path $appDir 'EDITION'))
    $legacyLayout = (Test-Path (Join-Path $target 'src\cli.py')) -or (Test-Path (Join-Path $target 'Start OpenBridge.cmd')) -or (Test-Path (Join-Path $target 'EDITION'))
    if (-not $newLayout -and -not $legacyLayout) { Fail "$target does not look like an OpenBridge install (no app subfolder or legacy marker); refused" }

    # Windows locks the python.exe of a running server: stop the ones started from this folder, and only those.
    $escTarget = [regex]::Escape($target.TrimEnd('\') + '\')
    $running = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -match $escTarget })
    foreach ($process in $running) {
        Say "stopping the running OpenBridge (pid $($process.ProcessId))"
        Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
        Wait-Process -Id $process.ProcessId -Timeout 5 -ErrorAction SilentlyContinue
    }

    try {
        if ($newLayout) {
            Remove-Item -Recurse -Force $appDir
            foreach ($launcher in @('openbridge.cmd', 'openbridge-server.cmd', 'Start OpenBridge.cmd')) {
                $launcherPath = Join-Path $target $launcher
                if (Test-Path $launcherPath) { Remove-Item -Force $launcherPath }
            }
            Get-ChildItem -Force $target -Directory -Filter '.openbridge-install-*' -ErrorAction SilentlyContinue |
                Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
            if (@(Get-ChildItem -Force $target -ErrorAction SilentlyContinue).Count -eq 0) {
                Remove-Item -Force $target
            }
            Say "removed $appDir and its launchers"
        } else {
            Remove-Item -Recurse -Force $target
            Say "removed $target"
        }
    } catch {
        Fail "could not remove the OpenBridge install under $target - is OpenBridge still running? Close its window and run this again. ($($_.Exception.Message))"
    }

    foreach ($folder in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) {
        if (-not $folder) { continue }
        $lnk = Join-Path $folder 'OpenBridge.lnk'
        if (Test-Path $lnk) {
            Remove-Item -Force $lnk
            Say "removed shortcut: $lnk"
        }
    }

    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $parts = @($userPath -split ';' | Where-Object { $_ })
    $kept = @($parts | Where-Object { $_ -ne $target -and $_ -ne $appDir })
    if ($kept.Count -ne $parts.Count) {
        [Environment]::SetEnvironmentVariable('Path', ($kept -join ';'), 'User')
        Say "removed $target from your user PATH"
    }

    if ($env:OB_PURGE_DATA -eq '1') {
        if (Test-Path $dataDir) {
            Remove-Item -Recurse -Force $dataDir
            Say "removed your OpenBridge data too: $dataDir"
        }
    } else {
        Say "your data stays in $dataDir (set OB_PURGE_DATA=1 before running this to remove it too)"
    }
    Say "done. The full edition from source is removed by deleting its clone folder. Project: https://github.com/$Repo"
}
