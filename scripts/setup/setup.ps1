param([switch]$WithTuya)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '../..')
python -c "import sys; print(sys.version); assert sys.version_info >= (3,14), 'Python 3.14+ required'"
if ($LASTEXITCODE -ne 0) { throw 'Python check failed' }
if ($WithTuya) {
    python -m pip install 'tinytuya==1.21.2' 'tuya-device-sharing-sdk==0.2.15'
    if ($LASTEXITCODE -ne 0) { throw 'Optional Tuya dependency install failed' }
    Write-Host 'Ready (with optional Tuya local + QR linking packages installed).'
} else {
    Write-Host 'Ready. No third-party runtime dependencies to install.'
    Write-Host 'Optional: run .\scripts\setup\setup.ps1 -WithTuya to install local Tuya support.'
}
